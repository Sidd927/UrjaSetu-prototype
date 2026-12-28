"""The operator's workflow: order of steps, repeats, opt-outs, stops, reset, records."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from urjasetu.lab import audit as chain_audit
from urjasetu.notify import ALLOWED_HOURS
from urjasetu.vpp import notifications
from urjasetu.vpp.events import EventError, State
from urjasetu.vpp.evidence import INTERFACES, Evidence, InterfaceStatus
from urjasetu.vpp.service import Demo, Sessions
from urjasetu.vpp.settlement import PRICE_BOOKS


def run(d: Demo) -> dict:
    d.create(operator="Asha", note="test")
    d.notify()
    d.dispatch()
    d.settle()
    return d.report()


def test_the_same_seed_gives_the_same_report_and_reset_restores_it():
    d = Demo("n40", 2026)
    first = run(d)
    d.reset()
    assert d.event is None and d.audit.export()["count"] == 1
    assert run(d)["content_sha256"] == first["content_sha256"]
    assert run(Demo("n40", 2026))["content_sha256"] == first["content_sha256"]


def test_another_seed_gives_another_result():
    assert run(Demo("n40", 2028))["results"] != run(Demo("n40", 2026))["results"]


def test_steps_only_work_in_order(demo: Demo):
    for step in (demo.notify, demo.dispatch, demo.settle):
        with pytest.raises(EventError) as e:
            step()
        assert e.value.code == "no_event"
    demo.create()
    with pytest.raises(EventError, match="Send the simulated notifications first"):
        demo.dispatch()
    demo.notify()
    with pytest.raises(EventError, match="Dispatch the event first"):
        demo.settle()


def test_dispatching_twice_changes_nothing(demo: Demo):
    demo.create()
    demo.notify()
    a = demo.dispatch()
    result, count = a.result, demo.audit.export()["count"]
    b = demo.dispatch()
    # The second request is written down, and it runs nothing.
    log = demo.audit.export()
    assert b.result is result and b.repeats == 1
    assert log["count"] == count + 1 and log["entries"][-1]["action"] == "repeated dispatch ignored"
    assert demo.notify().state == State.DISPATCHED


def test_one_event_a_day_unless_the_first_was_cancelled(demo: Demo):
    demo.create()
    with pytest.raises(EventError, match="already an event"):
        demo.create()
    demo.cancel()
    assert demo.create().state == State.PLANNED


def test_a_finished_event_cannot_be_cancelled(finished: Demo):
    with pytest.raises(EventError):
        finished.cancel()


def test_opting_out_takes_a_home_out_at_once(demo: Demo):
    hid = demo.create().plan.slots[0].household_id
    demo.opt_out(hid, True)
    assert hid not in {s.household_id for s in demo.event.plan.slots}  # type: ignore[union-attr]
    other = demo.event.plan.slots[0].household_id  # type: ignore[union-attr]
    demo.notify()
    demo.set_reply(other, "accepted")
    demo.opt_out(other, True)
    ev = demo.dispatch()
    o = next(o for o in ev.result.outcomes if o.household_id == other)  # type: ignore[union-attr]
    assert o.status == "declined" and o.delivered_kwh == 0


def test_changing_a_reply_to_no_is_honoured(demo: Demo):
    demo.create()
    ev = demo.notify()
    hid = next(h for h, r in ev.replies.items() if r == "accepted")
    demo.set_reply(hid, "declined")
    demo.dispatch()
    o = next(o for o in ev.result.outcomes if o.household_id == hid)  # type: ignore[union-attr]
    assert o.status == "declined" and o.delivered_kwh == 0


def test_nobody_can_turn_a_no_into_a_yes(demo: Demo):
    demo.create()
    ev = demo.notify()
    hid = next(h for h, r in ev.replies.items() if r == "accepted")
    demo.opt_out(hid, True)
    with pytest.raises(EventError) as e:
        demo.set_reply(hid, "accepted")
    assert e.value.code == "reply_final" and ev.replies[hid] == "declined"


def test_a_changed_reply_is_not_logged_as_the_household(demo: Demo):
    demo.create()
    ev = demo.notify()
    demo.set_reply(next(h for h, r in ev.replies.items() if r == "accepted"), "declined")
    last = demo.audit.export()["entries"][-1]
    assert last["action"] == "reply changed" and last["actor"].startswith("demo user")


@pytest.mark.parametrize("damage", ["edit", "remove", "insert", "reorder"])
def test_a_record_changed_behind_the_trail_is_found(damage: str):
    d = Demo("n40", 2026)
    run(d)
    assert d.audit.export()["verified"]
    e = d.audit.entries
    if damage == "edit":
        e[2]["detail"]["homes"] = 99
    elif damage == "remove":
        del e[-1]
    elif damage == "insert":
        e.insert(1, dict(e[1]))
    else:
        e[1], e[2] = e[2], e[1]
    assert not d.audit.export()["verified"]


def test_the_operator_is_warned_when_a_window_would_make_the_evening_worse(engine: Demo):
    """A short early window refills on top of the shortage. The warning has to come before anything runs."""
    engine.create(start_block=72, minutes=60, target_kw=3)
    planned = engine.event_view()["event"]["effect"]
    engine.notify()
    m = engine.dispatch().metrics
    assert m is not None and m["gap_kwh_with"] > m["gap_kwh_without"]
    assert planned["worse"] and planned["refill_kwh"] > 0
    engine.reset()
    engine.create()
    assert not engine.event_view()["event"]["effect"]["worse"]


def test_the_expected_refill_is_close_to_what_the_batteries_take(demo: Demo):
    demo.create()
    effect = demo.event_view()["event"]["effect"]
    demo.notify()
    m = demo.dispatch().metrics
    assert m is not None
    # Same energy per kWh given, within a fifth. The amounts differ because the plan allows for homes that say no.
    expected = effect["refill_kwh"] / demo.event.plan.summary["expected_kwh"]  # type: ignore[union-attr]
    assert expected == pytest.approx(m["recharge_extra_today_kwh"] / m["delivered_kwh"], rel=0.2)


def test_custom_prices_do_not_stick(engine: Demo):
    engine.create()
    engine.notify()
    engine.dispatch()
    base = engine.settle("base").settlement["value"]["whole_system_net_inr"]  # type: ignore[index]
    book = PRICE_BOOKS["base"].model_copy(update={"name": "Mine", "evening_inr_per_kwh": 50.0})
    custom = engine.settle(custom=book)
    # A higher evening price makes the loss larger, not smaller: most of the refill is bought in the evening too.
    assert custom.price_book == "custom" and custom.settlement["value"]["whole_system_net_inr"] < base  # type: ignore[index]
    again = engine.settle("base")
    assert again.price_book == "base" and again.settlement["value"]["whole_system_net_inr"] == base  # type: ignore[index]


def test_the_emergency_stop_cancels_and_blocks(demo: Demo):
    demo.create()
    demo.set_estop(True)
    assert demo.event.state == State.CANCELLED  # type: ignore[union-attr]
    with pytest.raises(EventError, match="emergency stop"):
        demo.create()
    demo.set_estop(False)
    assert demo.create().state == State.PLANNED


@pytest.mark.parametrize(
    ("args", "code"),
    [
        ({"start_block": 76}, "incomplete_request"),
        ({"start_block": 76, "minutes": 20, "target_kw": 2}, "bad_window"),
        ({"start_block": 40, "minutes": 60, "target_kw": 2}, "bad_window"),
        ({"start_block": 90, "minutes": 60, "target_kw": 2}, "bad_window"),
        ({"start_block": 76, "minutes": 60, "target_kw": 0}, "bad_target"),
        ({"start_block": 76, "minutes": 60, "target_kw": float("nan")}, "bad_target"),
        ({"start_block": 76, "minutes": 60, "target_kw": 1e6}, "bad_target"),
    ],
)
def test_bad_requests_are_explained(demo: Demo, args, code):
    with pytest.raises(EventError) as e:
        demo.create(**args)
    assert e.value.code == code and str(e.value).endswith(".")
    assert demo.event is None


def test_an_operator_can_set_their_own_window(demo: Demo):
    ev = demo.create(start_block=78, minutes=60, target_kw=1.0)
    assert ev.source == "operator" and ev.plan.window == (78, 82)
    assert all(s.start_block >= 78 and s.end_block <= 82 for s in ev.plan.slots)


def test_a_quiet_evening_can_still_be_planned_for_high_demand():
    """Seed 987142 runs 10.8 kWh short although the middle forecast shows nothing. Only the high end of the range sees it."""
    d = Demo("n40", 987142)
    f = d.forecast_view()
    assert not f["need"]["needed"] and f["need_high"]["needed"]
    with pytest.raises(EventError, match="shows no shortage"):
        d.create(operator="x", note="")
    d.create(operator="x", note="", quantile="p90")
    e = d.event_view()["event"]
    assert (e["source"], e["quantile"]) == ("forecast", "p90")
    assert e["summary"]["requested_kwh"] == pytest.approx(f["need_high"]["requested_kwh"])
    assert e["effect"]["short_kwh_without"] == 0.0  # the middle forecast still shows none, and the page says so
    high = e["effect"]["high"]  # judged on the forecast it was made for as well
    assert high["short_kwh_without"] == pytest.approx(f["need_high"]["gap_kwh"])
    assert high["short_kwh_with"] < high["short_kwh_without"] and not high["worse"]
    d.notify()
    d.dispatch()
    m = d.results_view()["metrics"]
    assert 0 < m["gap_kwh_with"] < m["gap_kwh_without"]


def test_a_plan_for_high_demand_keeps_refill_out_of_hours_that_run_short_if_demand_is_high():
    d = Demo("n40", 987036)
    middle, high = d._refill_windows(), d._refill_windows("p90")
    spare = d.fc["p90"] <= 0.97 * d.fc["supply"]
    assert not (high & ~spare).any() and not (high & ~middle).any()  # never more hours, only fewer
    window = d.need("p90").window
    assert window is not None and (middle & ~high)[:, window[1]].any()  # the first quarter hour after the event
    d.create(quantile="p50", start_block=73, minutes=60, target_kw=2)
    assert d.event_view()["event"]["effect"]["high"] is None  # an ordinary plan is judged on the middle forecast alone


def test_the_missing_power_is_told_apart_from_a_loaded_transformer():
    """Seed 987111: planning for high demand would ask for 1.1 kWh, and 0.06 kWh of that is power that is missing."""
    f = Demo("n40", 987111).forecast_view()["need_high"]
    assert f["drivers"] == ["supply gap", "transformer load"]
    assert f["gap_kwh"] == pytest.approx(0.06, abs=0.005) and f["requested_kwh"] == pytest.approx(1.1, abs=0.05)


def test_power_from_elsewhere_is_not_asked_for_where_the_transformer_is_the_limit():
    """Seed 987052: enough power all evening, and 1.4 kWh of load above the transformer's rating."""
    d = Demo("n40", 987052)
    o = d.overview()["outlook"]["still_short"]
    assert o["kwh"] > 0.5 and o["power"] == {"kwh": 0.0, "peak_kw": 0.0, "peak_time": None}
    d.create()
    assert d.event_view()["event"]["still_short"] == o and d.event_view()["event"]["open_after_answers"] is None
    d.notify()
    yes = [s for s in d.event.plan.slots if d.event.replies[s.household_id] == "accepted"]
    after = d.event_view()["event"]["open_after_answers"]
    assert (
        after["kwh"] >= d.need().total.sum() / 4 - sum(s.planned_kwh for s in yes) - 1e-9 and after["power"]["kwh"] == 0
    )


@pytest.mark.parametrize(("seed", "kw", "missing"), [(987052, 3, False), (987071, 0.5, True)])
def test_a_typed_request_is_a_target_and_the_forecast_stays_beside_it(seed, kw, missing):
    """A target says nothing about real need, so what the forecast lacks is named as well, however small the target."""
    d = Demo("n40", seed)
    d.create(start_block=74, minutes=60, target_kw=kw)
    o, real, given = d.event_view()["event"]["still_short"], d.need(), d.event.plan.expected_kw
    assert o["typed"] and o["kwh"] == pytest.approx(np.maximum(d.event.need.total - given, 0).sum() / 4)
    assert o["power"]["kwh"] == pytest.approx(np.maximum(real.gap - given, 0).sum() / 4)
    assert (o["power"]["kwh"] > 1) is missing and (o["over_rating"]["kwh"] > 0.5) is not missing


@pytest.mark.parametrize(
    ("scenario", "seed", "power", "over", "on"),
    [
        ("n40", 987071, 2.02, 0.0, []),  # only power is missing
        ("n40", 987002, 0.10, 0.56, [1]),
        ("n40", 987093, 1.25, 1.96, [1]),
        ("n40", 987194, 5.79, 4.81, [1]),  # the larger shortage must not hide the overload
        ("n400", 500031, 0.0, 1.86, [4]),  # homes on the other transformers cannot help transformer 4
    ],
)
def test_what_stays_above_a_rating_is_counted_on_its_own_transformer(scenario, seed, power, over, on):
    d = Demo(scenario, seed)
    d.create()
    p, need, o = d.event.plan, d.event.need, d.event_view()["event"]["still_short"]
    assert (round(o["power"]["kwh"], 2), round(o["over_rating"]["kwh"], 2), o["over_rating"]["on"]) == (power, over, on)
    assert o["overlap"] is bool(power and over)
    assert np.allclose(d._expected(p).sum(axis=0), p.expected_kw)
    usual = d.setting.cfg.dispatch.assumed_response
    route = {r.household_id: r.route.value for r in d.records() if r.route is not None}
    left = need.by_dt.copy()  # the same again, home by home
    for s in p.slots:
        for i, b in enumerate(range(s.start_block, s.end_block)):
            left[s.transformer][b] -= s.planned_kw[i] * usual[route[s.household_id]]
    assert o["over_rating"]["kwh"] == pytest.approx(np.maximum(left, 0).sum() / 4)


def test_after_the_answers_only_the_homes_that_said_yes_count():
    """Seed 987135: the transformer is the limit. With every home refusing, the whole overload stays."""
    d = Demo("n40", 987135)
    d.create()
    d.notify()
    before = d.event_view()["event"]["still_short"]["over_rating"]["kwh"]
    d.event.replies = {k: "declined" for k in d.event.replies}
    after = d.event_view()["event"]["open_after_answers"]
    assert (
        after["over_rating"]["kwh"] == pytest.approx(d.event.need.by_dt.sum() / 4) and before < 1.2 < 1.4 < after["kwh"]
    )


def test_nothing_is_ever_sent(finished: Demo):
    v = finished.messages_view()
    assert v["sent_for_real"] == 0 and v["messages"]
    assert {m["status"] for m in v["messages"]} == {"simulated"}
    source = Path(notifications.__file__).read_text(encoding="utf-8")
    assert not any(x in source for x in ("import requests", "httpx", "urllib", "socket", "twilio", "exotel"))


def test_messages_keep_to_the_hours_of_the_earlier_call_flow(finished: Demo):
    assert notifications.ALLOWED_HOURS == ALLOWED_HOURS
    assert all(
        notifications.in_hours(m["block"]) for m in finished.messages_view()["messages"] if m["direction"] == "out"
    )


def test_the_audit_trail_shows_tampering(finished: Demo):
    a = finished.audit.export()
    assert a["verified"] and a["count"] >= 6
    rows = json.loads(json.dumps(a["entries"]))
    actions = [r["action"] for r in finished.audit.entries]
    assert (
        actions[:2] == ["demo ready", "event planned"]
        and "simulated dispatch" in actions
        and "settlement calculated" in actions
    )
    key = next(k for k in rows[2] if k not in ("hash", "prev", "prev_hash"))
    rows[2][key] = "changed"
    ok, _ = chain_audit.verify(rows, a["head"], a["count"])
    assert not ok


def test_the_actual_curve_is_hidden_until_the_event_has_run(demo: Demo):
    assert demo.forecast_view()["actual"] is None
    demo.create()
    demo.notify()
    demo.dispatch()
    assert demo.forecast_view()["actual"] is not None


def test_every_view_is_plain_json_and_says_what_kind_of_evidence_it_is(finished: Demo):
    allowed = {e.value for e in Evidence}
    for view in ("overview", "forecast_view", "fleet_view", "messages_view", "results_view"):
        body = getattr(finished, view)()
        json.dumps(body, allow_nan=False)
        assert body["evidence"] in allowed, view
    for body in (
        finished.meta(),
        finished.event_view(),
        finished.settlement_view(),
        finished.economics_view(),
        finished.network_view(),
    ):
        json.dumps(body, allow_nan=False)
    assert "SIMULATION" in finished.meta()["label"] and "SIMULATION" in finished.report()["label"]


def test_one_home_can_be_followed_through_the_whole_event(finished: Demo):
    hid = finished.event.plan.slots[0].household_id  # type: ignore[union-attr]
    v = finished.home_view(hid)
    assert v["decision"]["status"] == "selected" and v["outcome"] is not None
    assert {f["evidence"] for f in v["fields"]} <= {e.value for e in Evidence}
    with pytest.raises(EventError):
        finished.home_view("nobody")


def test_no_interface_claims_to_be_connected():
    assert not any(i.status == InterfaceStatus.CONFIRMED for i in INTERFACES)
    relay = next(i for i in INTERFACES if i.key == "home_relay")
    export = next(i for i in INTERFACES if i.key == "grid_export")
    assert relay.status == export.status == InterfaceStatus.REJECTED


def test_sessions_do_not_disturb_each_other():
    s = Sessions(limit=2)
    a, b = s.get("a"), s.get("b")
    a.create()
    assert b.event is None and s.get("a") is a
    s.get("c")
    assert len(s.items) == 2 and "b" not in s.items


def test_relief_on_one_transformer_is_not_counted_for_another():
    """400 homes, seed 500031: only transformer 4 is over its rating. 35 homes are asked, 5 of them on it."""
    d = Demo("n400", 500031)
    outlook = d.overview()["outlook"]["still_short"]
    d.create()
    e = d.event_view()["event"]
    o, need, p = e["still_short"], d.event.need, d.event.plan
    assert o == outlook and need.gap.max() == 0 and p.expected_kw.sum() > need.total.sum()  # pooled, it looks covered
    assert o["kwh"] == pytest.approx(o["over_rating"]["kwh"]) and o["kwh"] > 0.5 * need.total.sum() / 4
    assert (o["chosen"], o["chosen_on"], o["no_use"]) == (35, 5, 30)
    waiting = [x for x in p.decisions if x.status == "standby"]
    assert waiting and not any("cover the request" in x.reason for x in waiting)
    assert e["short_even_if_all_say_yes"]["kwh"] > 1.5  # so no page may say that a yes from every home covers it
    current = next(a for a in e["alternatives"] if a["current"])
    assert current["expected_unserved_kwh"] == pytest.approx(o["kwh"])
    d.notify()
    d.event.replies = {k: "declined" for k in d.event.replies}
    assert d.event_view()["event"]["open_after_answers"]["kwh"] == pytest.approx(need.by_dt.sum() / 4)


@pytest.mark.parametrize("seed", [987071, 987002, 987194])
def test_with_one_transformer_what_stays_open_is_the_plans_own_figure(seed):
    d = Demo("n40", seed)
    d.create()
    e, p = d.event_view()["event"], d.event.plan
    assert e["still_short"]["kwh"] == pytest.approx(p.summary["expected_unserved_kwh"])
    even = np.maximum(p.requested_kw - p.planned_kw, 0).sum() / 4
    assert e["short_even_if_all_say_yes"]["kwh"] == pytest.approx(even) and e["still_short"]["no_use"] == 0


@pytest.mark.parametrize(("rule", "stopped"), [("forecast", False), ("fair", True)])
def test_a_home_not_asked_is_told_the_real_reason(rule, stopped):
    """400 homes, seed 500009: transformer 4 stays over its rating. Only the forecast-led rule tries its homes for it."""
    d = Demo("n400", 500009)
    d.create(rule=rule)
    over = d._parts(d.event.need, d._expected(d.event.plan))[2]
    waiting = {x.household_id: x.reason for x in d.event.plan.decisions if x.status == "standby"}
    assert over.sum() / 4 > 0.1 and waiting
    pooled = [h for h, why in waiting.items() if "counts all transformers together" in why]
    assert bool(pooled) is stopped and all(h.startswith("T04") for h in pooled)
    assert not any("request as covered" in why for why in waiting.values())  # by that count it can still be open
    assert all(
        "The planner asks a home only for 0.05 kWh or more" in why for h, why in waiting.items() if h not in pooled
    )


def test_the_event_report_does_not_call_help_elsewhere_cover():
    """400 homes, seed 500136: the homes gave nearly all the energy requested, much of it away from transformer 4."""
    d = Demo("n400", 500136)
    d.create()
    d.notify()
    d.dispatch()
    d.settle()
    text = " ".join(d.lessons_view()["did_not"])
    assert "That does not show how much was covered" in text and "The rest was not covered" not in text
