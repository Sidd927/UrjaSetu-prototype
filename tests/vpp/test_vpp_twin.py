"""The simulated neighbourhood: energy balance, no export, fair comparison, stops and power cuts."""

from __future__ import annotations

from collections import Counter

import numpy as np
import pytest

from urjasetu.vpp.config import SCENARIOS, Route, RunConfig
from urjasetu.vpp.metrics import compare
from urjasetu.vpp.service import NOW_BLOCK, Demo
from urjasetu.vpp.telemetry import snapshot
from urjasetu.vpp.twin import baseline_day, run_day, state_at
from urjasetu.vpp.world import make_world


@pytest.fixture(params=[True, False], ids=["product", "engine alone"])
def demo(request) -> Demo:
    """The physics and the money have to hold with the grid check and without it."""
    return Demo("n40", 2026, grid_check=request.param)


@pytest.fixture
def ran(finished: Demo):
    ev = finished.event
    assert ev is not None and ev.result is not None and ev.base is not None and ev.metrics is not None
    return finished, ev


def test_energy_in_every_battery_balances(ran):
    """Charge at midnight = charge at the start - energy taken out + energy put in, home by home."""
    d, ev = ran
    f = d.setting.world.fleet
    for res in (ev.base, ev.result):
        start = d.state.energy
        end = res.soc[:, -1] * f.usable_kwh
        put_in = res.recharge_ac.sum(axis=1) * f.eta_chg
        has = f.has_inverter
        assert np.allclose(end[has], (start - res.battery_dc + put_in)[has], atol=1e-9)


def test_nothing_is_ever_exported(ran):
    d, ev = ran
    w, day = d.setting.world, d.setting.today
    f = w.fleet
    unbacked = w.total[day] - w.backed[day] * f.has_inverter[:, None]
    supplied = ~(ev.result.dt_out[f.dt] | w.home_cut[day])
    assert (ev.result.home_import >= 0).all()
    assert (ev.result.home_import[supplied] >= unbacked[supplied] - 1e-9).all()
    assert (ev.result.event_ac <= w.backed[day] * 0.25 + 1e-9).all()
    assert ev.metrics["export_kwh"] == 0.0 and ev.settlement["energy"]["exported_kwh"] == 0.0


def test_import_falls_by_exactly_what_the_batteries_served(ran):
    """Over the whole day the only differences are the energy served and the recharge."""
    _, ev = ran
    a, _b = ev.plan.window
    diff = (ev.base.home_import - ev.result.home_import).sum() * 0.25
    served = ev.result.event_ac.sum()
    extra = ev.result.recharge_ac.sum() - ev.base.recharge_ac.sum()
    assert diff == pytest.approx(served - extra, abs=1e-6)
    assert ev.result.event_ac[:, :a].sum() == 0


def test_recharge_costs_more_energy_than_was_served(ran):
    _, ev = ran
    m = ev.metrics
    assert m["recharge_total_kwh"] > m["delivered_kwh"] * 1.2
    assert m["loss_kwh"] > 0
    assert m["rebound_kw_max"] > 0


def test_a_day_without_an_event_is_the_same_twice(demo: Demo):
    w, st, day = demo.setting.world, demo.state, demo.setting.today
    x, y = baseline_day(w, st, day), run_day(w, st, day, [])[0]
    assert np.array_equal(x.home_import, y.home_import) and np.array_equal(x.soc, y.soc)


def test_homes_not_called_are_untouched_by_the_event(engine: Demo):
    """Without managed recharge, a home outside the event has the same day in both runs."""
    engine.create(rebound_aware=False)
    engine.notify()
    ev = engine.dispatch()
    assert ev.result is not None and ev.base is not None
    ran = {o.home for o in ev.result.outcomes if o.soc_start is not None}
    others = [i for i in range(engine.setting.world.fleet.n) if i not in ran]
    assert np.array_equal(ev.result.home_import[others], ev.base.home_import[others])


def test_only_homes_that_said_yes_take_part(ran):
    _, ev = ran
    for o in ev.result.outcomes:
        assert (o.delivered_kwh > 0) <= (ev.replies[o.household_id] == "accepted")
    assert Counter(o.reply for o in ev.result.outcomes)["accepted"] >= sum(
        o.soc_start is not None for o in ev.result.outcomes
    )


@pytest.mark.parametrize("scenario", ["n40", "n400"])
def test_no_battery_goes_below_its_reserve_in_the_demo(scenario):
    d = Demo(scenario, 2026)
    d.create()
    d.notify()
    ev = d.dispatch()
    assert ev.result is not None
    started = [o for o in ev.result.outcomes if o.soc_start is not None]
    assert started and not any(o.reserve_breach for o in started)
    for o in started:
        blocks = np.flatnonzero(ev.result.event_ac[o.home] > 0)
        assert ev.result.soc[o.home, blocks].min() >= o.floor_soc - 1e-9


def test_emergency_stop_ends_running_homes_and_blocks_new_starts(engine: Demo):
    engine.create()
    engine.notify()
    a, _ = engine.event.plan.window  # type: ignore[union-attr]
    ev = engine.dispatch(estop_block=a + 2)
    assert ev.result is not None
    route = engine.setting.world.fleet.route
    by_hand = [i for i, r in enumerate(route) if r == Route.HOUSEHOLD]
    remote = [i for i, r in enumerate(route) if r in (Route.PLUG, Route.MAKER)]
    assert ev.result.event_ac[remote, a + 2 :].sum() == 0
    # Nobody can end a hand-switched event from outside: the household is asked, and needs a quarter hour at best.
    assert ev.result.event_ac[by_hand, a + 2].sum() > 0
    assert ev.result.event_ac[:, ev.plan.window[1] + 8 :].sum() == 0
    stopped = [o for o in ev.result.outcomes if o.status == "stopped"]
    assert {o.end_block for o in stopped if o.home in remote and o.soc_start} == {a + 2}
    assert {o.end_block for o in stopped if o.home in by_hand and o.soc_start} == {a + 3}
    assert not any(o.slot.start_block >= a + 2 and o.soc_start for o in ev.result.outcomes)
    assert ev.result.log[0][1] == "emergency_stop" and "asked to switch back" in ev.result.log[0][2]


def test_a_power_cut_overtakes_the_event_and_the_home_stays_on_backup(demo: Demo):
    demo.create()
    demo.notify()
    ev = demo.event
    assert ev is not None
    w, day = demo.setting.world, demo.setting.today
    a, _ = ev.plan.window
    w.fault[day, 0, a + 1 : a + 5] = True
    try:
        res, _ = run_day(w, demo.state, day, ev.plan.slots, replies=ev.replies)
    finally:
        w.fault[day, 0, a + 1 : a + 5] = False  # the world is shared between tests
    cut = [o for o in res.outcomes if o.status == "power_cut"]
    assert cut
    for o in cut:
        assert res.home_import[o.home, a + 1 : a + 5].sum() == 0  # no supply
        assert res.essential_unserved_h[o.home] == 0  # and essential load still served
        assert "stayed on its battery" in o.detail


def test_missing_readings_stay_missing(demo: Demo):
    recs = demo.records()
    unseen = [r for r in recs if r.enrolled and r.soc is None]
    assert unseen, "the demo should contain homes with no charge reading"
    assert all(r.soc is None and r.soc != 0 for r in unseen)
    unsurveyed = [r for r in recs if r.enrolled and r.backed_profile_kw is None]
    assert all(r.circuit_rating_kw is None for r in unsurveyed)


def test_the_operator_never_sees_the_true_charge(demo: Demo):
    f, st = demo.setting.world.fleet, demo.state
    recs = snapshot(demo.setting.world, st, demo.setting.today, NOW_BLOCK)
    pairs = [(r.soc, st.energy[i] / f.usable_kwh[i]) for i, r in enumerate(recs) if r.soc is not None]
    assert np.mean([abs(a - b) for a, b in pairs]) > 0.005


def test_comparison_handles_a_day_with_no_event(demo: Demo):
    w, st, day = demo.setting.world, demo.state, demo.setting.today
    b = baseline_day(w, st, day)
    m = compare(w, b, b, None)
    assert m["delivered_kwh"] == 0 and m["gap_kwh_with"] == m["gap_kwh_without"] and m["backup_harm_h"] == 0


def test_the_plan_sees_the_state_at_1600_and_not_last_midnight(demo: Demo):
    """Engineering review, finding 1. A cut at 14:00 must be known at 16:00: less charge, and too soon to ask."""
    w, day = demo.setting.world, demo.setting.today
    ok = next(d.household_id for d in _plan_ids(demo) if d.status == "selected")
    i = w.fleet.household_id.index(ok)
    keep = w.home_cut[day, i].copy()
    w.home_cut[day, i, 54:60] = True  # 13:30 to 15:00
    try:
        demo.reset()
        now = state_at(w, demo.state, day, NOW_BLOCK)
        assert now.dc_today[i] > 0 and now.last_outage_end[i] == day * 96 + 60
        rec = next(r for r in demo.records() if r.household_id == ok)
        assert rec.minutes_since_outage == 60 and rec.efc_today > 0
        d = next(x for x in demo.create().plan.decisions if x.household_id == ok)
        assert d.status == "excluded" and "recovering" in d.codes
    finally:
        w.home_cut[day, i] = keep


def _plan_ids(demo: Demo):
    return demo.create().plan.decisions


def test_stopping_early_gives_the_same_day_up_to_that_point(demo: Demo):
    w, st, day = demo.setting.world, demo.state, demo.setting.today
    whole = baseline_day(w, st, day)
    now = state_at(w, st, day, NOW_BLOCK)
    has = w.fleet.has_inverter
    assert np.allclose((now.energy / np.maximum(w.fleet.usable_kwh, 1e-9))[has], whole.soc[has, NOW_BLOCK - 1])


def test_a_power_cut_can_run_past_midnight():
    cfg = RunConfig(scenario=SCENARIOS["n400"], seed=985001, season_days=28, stress_last_day=False)
    f = make_world(cfg).fault
    assert (f[:-1, :, -1] & f[1:, :, 0]).any()


def test_events_past_the_battery_limits_are_counted_not_hidden(demo: Demo):
    """The real load can pass what the survey said. The count goes into the metrics, so a page can show it."""
    demo.create()
    demo.notify()
    ev = demo.dispatch()
    m = compare(demo.setting.world, ev.base, ev.result, ev.plan.window)  # type: ignore[arg-type]
    assert m["over_battery_rate"] == sum(o.over_rate for o in ev.result.outcomes)  # type: ignore[union-attr]
    assert m["over_event_depth"] == sum(o.over_depth for o in ev.result.outcomes)  # type: ignore[union-attr]
    for o in ev.result.outcomes:  # type: ignore[union-attr]
        assert (o.max_load_kw > 0) == (o.delivered_kwh > 0)
