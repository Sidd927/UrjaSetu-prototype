"""The grid check: a fall in the total must not hide a phase that gets worse, and nothing unknown may look fine."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from urjasetu.vpp.contracts import Slot
from urjasetu.vpp.dispatch import expected_refill
from urjasetu.vpp.events import EventError
from urjasetu.vpp.ops import grid
from urjasetu.vpp.ops.grid import GridForecast, PhaseMap
from urjasetu.vpp.safety import check_all
from urjasetu.vpp.service import NOW_BLOCK, Demo

A, B, C = 0, 1, 2
STREET = 3.0
START, BLOCKS = 72, 4  # 18:00 to 19:00


@pytest.fixture(scope="module")
def world():
    return Demo("n40", 2026).setting.world


@pytest.fixture(scope="module")
def street(world) -> PhaseMap:
    found = grid.assumed_map(world)
    assert found is not None
    return found


def forecast(world, phases: PhaseMap | None, per_phase: tuple[float, float, float], **changes: Any) -> GridForecast:
    """A flat evening in which each phase carries the given share of its rating, by plain addition and losses left out."""
    rule = grid.assumed_map(world)
    assert rule is not None
    cap = world.cfg.scenario.rating_kw / 3
    ph = np.array(rule.phase)
    kw = np.zeros(40)
    for p in range(3):
        kw[ph == p] = (per_phase[p] * cap - STREET * (ph == p).sum() / 40) / (ph == p).sum()
    imports = np.repeat(kw[:, None], 96, axis=1)[None]
    total = np.full((1, 96), kw.sum() + STREET)
    fc = {"dt_p50": total, "dt_p90": total, "dt_p10": total}
    g = GridForecast(world, fc, imports, total[None], phases, 63.0)
    return replace(g, **changes)


def slots_on(world, homes: list[int]) -> list[Slot]:
    ids = world.fleet.household_id
    return [Slot(ids[i], 0, START, BLOCKS, (0.3,) * BLOCKS, 0.3 * BLOCKS / 4, NOW_BLOCK, NOW_BLOCK + 4) for i in homes]


def run(g: GridForecast, homes: list[int], refill_kw: float = 0.4) -> grid.GridCheck:
    after = np.zeros(96)
    after[START + BLOCKS : START + BLOCKS + 8] = refill_kw
    index = {h: i for i, h in enumerate(g.world.fleet.household_id)}
    return grid.check(slots_on(g.world, homes), g, index, lambda s, wait: after.copy())


def on(phases: PhaseMap, p: int) -> list[int]:
    return [i for i, x in enumerate(phases.phase) if x == p]


def test_balanced_phases_with_room_keep_every_home(world, street):
    g = forecast(world, street, (0.7, 0.7, 0.7))
    got = run(g, [0, 1, 2, 3, 4, 5])
    assert len(got.kept) == 6 and not got.held
    assert np.ptp(g.phase_high[:, 0]) < 3  # balanced load gives balanced loading


def test_unequal_phases_hold_back_only_the_home_on_the_full_one(world, street):
    g = forecast(world, street, (0.6, 1.05, 0.6))
    # The transformer as a whole has a quarter of its rating free. A check of the total would let both homes through.
    assert g.dt_high.max() < 80
    a, b = on(street, A)[0], on(street, B)[0]
    got = run(g, [a, b])
    ids = world.fleet.household_id
    assert [s.household_id for s in got.kept] == [ids[a]]
    (slot, why), *rest = got.held
    assert not rest and slot.household_id == ids[b]
    assert (why.where, why.phase) == ("phase", B)


def test_homes_that_fit_alone_do_not_all_fit_on_one_phase(world, street):
    g = forecast(world, street, (0.90, 0.6, 0.6))
    homes = on(street, A)[:8]
    assert all(run(g, [h]).kept for h in homes)
    together = run(g, homes)
    assert 0 < len(together.kept) < 8 and len(together.held) == 8 - len(together.kept)
    # The same eight homes spread over the phases fit.
    assert len(run(g, [*homes[:2], *on(street, B)[:3], *on(street, C)[:3]]).kept) == 8


def test_an_overload_that_is_already_there_may_not_be_added_to(world, street):
    got = run(forecast(world, street, (0.6, 1.10, 0.6)), [on(street, B)[0]])
    _, why = got.held[0]
    assert why.before > 100 and why.after > why.before
    text = grid.sentence(why, 0)
    assert "could already be at" in text and "would add to it" in text and "phase B" in text


def test_a_new_overload_is_refused_with_the_figures_before_and_after(world, street):
    got = run(forecast(world, street, (0.6, 0.945, 0.6)), [on(street, B)[0]], refill_kw=0.6)
    _, why = got.held[0]
    assert why.before <= 100 < why.after
    text = grid.sentence(why, 0)
    assert "could take phase B from" in text and "19:00" in text


def test_a_refill_too_small_to_count_that_still_crosses_the_line_is_said(world, street):
    """Below half a percent of the rating the check lets a home pass. The sentence may not then say that nothing crosses."""
    g = forecast(world, street, (0.6, 0.94, 0.6))
    top = float(g.phase_high[B].max())
    g = forecast(world, street, (0.6, 0.94 * 99.9 / top, 0.6))
    index = {h: i for i, h in enumerate(world.fleet.household_id)}
    after = np.zeros(96)
    after[START + BLOCKS : START + BLOCKS + 8] = 0.07
    refill = lambda s, wait: after.copy()  # noqa: E731
    got = grid.check(slots_on(world, [on(street, B)[0]]), g, index, refill)
    assert len(got.kept) == 1 and not got.held
    view = grid.plan_view(g, got, index, refill)
    b = view["phases"][B]
    assert b["high_forecast"]["new_over"] == 120 and view["status"] == "accepted"
    assert "tips phase B over the rating for 120 minutes, by less than half a percent" in view["summary"]
    assert "puts no" not in view["summary"]


@pytest.mark.parametrize("seed", [987002, 987071, 2026])
def test_the_plan_never_says_less_than_its_own_table(seed):
    """On the adverse evening the refill of Home 17 tips phase A over for 15 minutes. The table showed it, no sentence did."""
    d = Demo("n40", seed)
    g = d.create().grid
    assert g is not None
    tips = {p["phase"]: p["high_forecast"]["new_over"] for p in g["phases"] if p["high_forecast"]["new_over"]}
    assert tips == ({"A": 15} if seed == 987002 else {})
    assert ("still tips" in g["summary"]) == bool(tips)
    for p, m in tips.items():
        assert f"phase {p} over the rating for {m} minutes" in g["summary"]


def test_total_falls_while_a_phase_gets_worse_and_the_sentence_says_both(world, street):
    """The finding of the demonstration: 0.8 kW less in total, and one phase over its rating for longer."""
    g = forecast(world, street, (0.7, 0.93, 0.7))
    base = np.repeat(g.imports[0][:, :1], 96, axis=1)
    base[:, 76] *= 1.25  # one busy quarter hour
    ev = base.copy()
    ev[on(street, A), 76] *= 0.6  # homes on phase A help at the peak
    ev[on(street, B)[:3], 80:84] += 0.5  # homes on phase B refill afterwards
    day = lambda x: SimpleNamespace(home_import=x, total_load=x.sum(axis=0) + STREET, outcomes=[])  # noqa: E731
    out = grid.outcome_view(g, day(base), day(ev), {})  # type: ignore[arg-type]
    assert out is not None
    b = out["phases"][B]
    assert b["new_over"] == 60 and b["over_with"] == b["over_without"] + 60
    assert out["phases"][A]["new_over"] == 0
    assert out["busiest_phase"]["minutes_over_with"] > out["busiest_phase"]["minutes_over_without"]
    assert "The highest demand fell by" in out["summary"] and ", but at least one phase" in out["summary"]
    assert "phase B" in out["summary"]
    assert b["level"] == "over"


def test_a_home_whose_phase_is_missing_has_to_fit_on_every_phase(world, street):
    i = on(street, A)[0]
    lost = PhaseMap(tuple(None if j == i else p for j, p in enumerate(street.phase)), "TEST")
    # Its real phase, A, has room. B has none. Nobody knows which one it is on, so the answer is no.
    assert run(forecast(world, street, (0.6, 1.05, 0.6)), [i]).kept
    g = forecast(world, lost, (0.6, 1.05, 0.6))
    assert run(g, [i]).held[0][1].phase == B
    assert "phase of 1 home is not recorded" in g.problems[0]
    # Its load counts on all three, so no phase looks emptier than it could be.
    known = forecast(world, street, (0.6, 0.6, 0.6))
    unknown = forecast(world, lost, (0.6, 0.6, 0.6))
    assert (unknown._by_phase(unknown.home_kw("p90")) >= known._by_phase(known.home_kw("p90")) - 1e-9).all()
    assert unknown._by_phase(unknown.home_kw("p90"))[B, 0] > known._by_phase(known.home_kw("p90"))[B, 0]


@pytest.mark.parametrize("kva", [None, 0.0, -63.0, float("nan"), float("inf")])
def test_without_a_usable_rating_nothing_can_be_shown_to_fit(world, street, kva):
    g = forecast(world, street, (0.3, 0.3, 0.3), kva=kva)
    got = run(g, [0, 1])
    assert not got.kept and len(got.held) == 2
    view = grid.plan_view(g, got, {h: i for i, h in enumerate(world.fleet.household_id)}, lambda s, w: np.zeros(96))
    assert view["status"] == "refused" and not view["phases_checked"] and "rating" in view["missing"][0]
    assert "not known" in view["summary"] and view["held_back"][0]["before"] is None


@pytest.mark.parametrize("phases", [None, PhaseMap((0, 1, 2), "TEST: three phases for forty homes")])
def test_without_phase_data_the_result_never_says_that_phases_are_fine(world, phases):
    g = forecast(world, phases, (0.6, 1.2, 0.6))
    got = run(g, [0, 1, 2])
    view = grid.plan_view(g, got, {h: i for i, h in enumerate(world.fleet.household_id)}, lambda s, w: np.zeros(96))
    assert view["phases"] == [] and view["phases_checked"] is False and view["missing"]
    assert view["summary"].endswith("The phases could not be checked.")
    assert grid.outcome_view(g, None, None, {}) is None  # type: ignore[arg-type]


def test_larger_sizes_have_no_phase_map_and_say_so():
    d = Demo("n400", 2026)
    assert grid.assumed_map(d.setting.world) is None
    g = d.create().grid
    assert g is not None and not g["phases_checked"] and g["phases"] == []
    assert g["held_back"] and all(h["where"] == "transformer" for h in g["held_back"])
    d.notify()
    d.dispatch()
    n = d.network_view()
    assert n["phases"] == [] and n["busiest_phase"] is None and "not modelled at this size" in n["summary"]
    assert n["transformers"]["new_over"] == 0


def test_loading_uses_the_power_factor_of_the_rating(world, street):
    """At exactly the rated kilowatts, balanced, the winding is full: homes and line losses, at a voltage a little down."""
    rating = world.cfg.scenario.rating_kw
    full = np.zeros((40, 1))
    full[:39] = rating / 39  # 13 homes on each phase
    flow = grid.power_flow(world, full, [i % 3 for i in range(40)])
    assert np.ptp(flow.loading) < 0.01
    at_nominal_voltage = 100 * (rating + flow.losses_kw[0]) / rating
    assert 100 < at_nominal_voltage <= flow.loading.mean() + 1 < 1.04 * at_nominal_voltage + 1


def test_the_engine_alone_made_a_phase_worse_and_the_check_prevents_it():
    """Regression for the finding. Seed 2026: refilling homes on phase B added load while that phase was full."""

    def phases(check: bool) -> tuple[int, int]:
        d = Demo("n40", 2026, grid_check=check)
        d.create()
        d.notify()
        ev = d.dispatch()
        assert ev.base is not None and ev.result is not None
        out = grid.outcome_view(d._grid_forecast(), ev.base, ev.result, {})
        assert out is not None
        return tuple(sum(p[k] for p in out["phases"]) for k in ("new_over", "worse_while_over"))  # type: ignore[return-value]

    before, after = phases(False), phases(True)
    assert before[0] > 0 and before[1] > 0
    assert after == (0, 0)


@pytest.mark.parametrize("seed", [2026, 1, 12, 35])
def test_the_final_plan_passes_both_checks_and_only_ever_loses_homes(seed):
    plain, d = Demo("n40", seed, grid_check=False), Demo("n40", seed)
    ev = d.create()
    assert ev.grid is not None and d._grid is not None
    records = {r.household_id: r for r in d.records()}
    again = check_all(ev.plan.slots, records, d.setting.cfg.safety, now_block=NOW_BLOCK, estop=False)
    assert not again.refused
    pol = ev.policy.model_copy(update={"assumed_response": dict.fromkeys(ev.policy.assumed_response, 1.0)})
    index = {h: i for i, h in enumerate(records)}
    refill = lambda s, w: expected_refill([s], records, pol, d._refill_windows() if w else None, NOW_BLOCK)  # noqa: E731
    assert not grid.check(ev.plan.slots, d._grid, index, refill).held
    held = {h["id"] for h in ev.grid["held_back"]}
    assert held.isdisjoint(s.household_id for s in ev.plan.slots)
    by_id = {x.household_id: x for x in ev.plan.decisions}
    assert all(by_id[h].status == "held_back" and by_id[h].reason.startswith("Held back") for h in held)
    # Held homes are eligible homes. They are counted, never hidden among the ineligible.
    old = plain.create().plan
    assert ev.plan.summary["eligible"] == old.summary["eligible"]
    assert ev.plan.summary["held_back"] == len(held)


def test_a_plan_that_loses_every_home_cannot_be_sent(demo: Demo):
    assert demo._grid is not None
    demo._grid = replace(demo._grid, kva=None)
    ev = demo.create()
    assert ev.grid is not None and ev.grid["status"] == "refused" and not ev.plan.slots
    with pytest.raises(EventError, match="held back every home") as e:
        demo.notify()
    assert e.value.code == "grid_refused"
    demo.cancel()  # and the operator can start again


def test_the_audit_trail_names_every_home_held_back(demo: Demo):
    ev = demo.create()
    assert ev.grid is not None
    told = [e for e in demo.audit.export()["entries"] if e["actor"] == "grid check"]
    assert told[0]["detail"]["held_back"] == len(ev.grid["held_back"]) == len(told) - 1
    assert {e["detail"]["home"] for e in told[1:]} == {h["id"] for h in ev.grid["held_back"]}


# --- found by the red and green team of 27 December 2026 -----------------------------------------------------------------


def test_the_check_is_only_blamed_for_what_it_costs():
    """ "1.8 kWh is missing because the grid check held back 2 homes" was false: those two could have given 0.48 kWh."""
    d, plain = Demo("n40", 987071), Demo("n40", 987071, grid_check=False)
    d.create()
    plain.create()
    e, without = d.event_view()["event"], plain.event_view()["event"]
    missing, before = e["short_even_if_all_say_yes"]["kwh"], without["short_even_if_all_say_yes"]["kwh"]
    assert e["grid"]["costs_kwh"] == pytest.approx(missing - before)
    assert e["grid"]["costs_kwh"] == pytest.approx(0.48, abs=0.01) and missing > 1.8
    assert e["grid"]["costs_kwh"] == pytest.approx(sum(h["energy_kwh"] for h in e["grid"]["held_back"]), abs=0.01)


def test_a_home_left_over_in_a_refused_plan_is_not_told_that_others_cover_the_request():
    """Seed 987065: three homes held back, four left over, nobody asked."""
    ev = Demo("n40", 987065).create()
    left = [x for x in ev.plan.decisions if x.status == "standby"]
    assert ev.grid is not None and ev.grid["status"] == "refused" and not ev.plan.slots
    assert len(ev.grid["held_back"]) == 3 and len(left) == 4
    assert all(x.codes == ["no_useful_slot"] and "cover the request" not in x.reason for x in left)


def test_a_covered_request_keeps_the_planners_own_reason():
    ev = Demo("n40", 2026).create(start_block=76, minutes=30, target_kw=0.2)
    left = [x for x in ev.plan.decisions if x.status == "standby"]
    if float((ev.plan.requested_kw - ev.plan.expected_kw).max()) < 0.02:
        assert all(x.codes == ["need_covered"] for x in left)
    else:
        assert all(x.codes == ["no_useful_slot"] for x in left)


def test_relief_on_one_phase_is_said_even_when_the_total_time_stays():
    d = Demo("n40", 2026)
    d.create()
    d.notify()
    d.dispatch()
    n = d.network_view()
    b, a = n["busiest_phase"], next(p for p in n["phases"] if p["phase"] == "A")
    assert b["minutes_over_without"] == b["minutes_over_with"] == 180 and (a["over_without"], a["over_with"]) == (
        75,
        45,
    )
    assert "Phase A itself was over for 45 minutes instead of 75." in n["summary"]
    assert "Phase A was over its rating for 30 minutes less than without the event." in d.lessons_view()["worked"]


def test_a_plan_that_fits_promises_no_more_than_the_forecast_can():
    """The high end of a phase's forecast was passed in about one quarter hour in five, so it is no "even if"."""
    ev = Demo("n40", 987196).create()
    assert ev.grid is not None and ev.grid["status"] == "accepted"
    assert "even if demand" not in ev.grid["summary"] and "as long as demand stays inside" in ev.grid["summary"]


def test_the_homes_page_knows_who_would_be_held_back_before_anything_is_planned():
    d = Demo("n40", 987071)
    before = {r["id"]: r["grid_reason"] for r in d.fleet_view()["rows"] if r["grid_reason"]}
    ev = d.create()
    assert ev.grid is not None and before == {h["id"]: h["reason"] for h in ev.grid["held_back"]} != {}
    assert not any(r["grid_reason"] for r in d.fleet_view()["rows"])  # from here on the plan itself says it


def test_no_outlook_is_given_while_the_emergency_stop_is_on():
    """The operator page used to say that the grid check held every home back."""
    d = Demo("n40", 987071)
    d.set_estop(True)
    assert d.overview()["outlook"] is None and not any(r["grid_reason"] for r in d.fleet_view()["rows"])
    d.set_estop(False)
    assert d.overview()["outlook"] is not None
