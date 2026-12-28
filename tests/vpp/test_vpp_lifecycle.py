"""Two safety checks, two readings: what was known at planning is never mixed up with what stopped a home at its start."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

import numpy as np
import pytest

from urjasetu.vpp import twin
from urjasetu.vpp.config import SafetyPolicy, SensorTruth
from urjasetu.vpp.contracts import HomeRecord, Slot
from urjasetu.vpp.ops import lifecycle
from urjasetu.vpp.safety import check_slot
from urjasetu.vpp.service import Demo

POL = SafetyPolicy()


@contextmanager
def changed(array: np.ndarray) -> Iterator[np.ndarray]:
    """The world is shared between tests, so every change to it is taken back."""
    keep = array.copy()
    try:
        yield array
    finally:
        array[...] = keep


def run(d: Demo) -> dict[str, dict[str, Any]]:
    if d.event is None:
        d.create()
    d.notify()
    d.dispatch()
    return {o["id"]: o for o in d.results_view()["outcomes"]}


def codes(r: HomeRecord, s: Slot, now: int = 64) -> list[str]:
    return [v.code for v in check_slot(s, r, POL, now_block=now, estop=False).violations]


def test_the_numbers_shown_are_the_numbers_of_the_rule(home, slot):
    """The explanation is worked out apart from the safety check, so the two are tied here over many records."""
    rng = np.random.default_rng(7)
    said_no = 0
    for _ in range(400):
        kw = float(rng.uniform(0.05, 0.3))
        r = home(
            soc=float(rng.uniform(0.6, 1.0)),
            nominal_kwh=float(rng.uniform(1.0, 2.6)),
            soh=float(rng.uniform(0.65, 1.0)),
            backed_profile_kw=(kw,) * 96,
            reserve_pref=float(rng.uniform(0.4, 0.8)),
            route=rng.choice(["HOUSEHOLD_ACTION", "CERTIFIED_PLUG"]),
        )
        s = slot(kw=kw, blocks=int(rng.integers(2, 9)))
        p = lifecycle.project(r, s, POL)
        assert p is not None
        assert (p.margin < -1e-6) == ("reserve" in codes(r, s))
        said_no += p.margin < 0
    assert 50 < said_no < 350


def test_a_home_that_passes_both_checks_completes(engine: Demo):
    o = run(engine)["T01-H027"]
    assert o["state"] == "COMPLETED" and o["delivered_kwh"] > 0
    assert [s["state"] for s in o["steps"]] == [
        "ELIGIBILITY_APPROVED", "SAFETY_PRECHECK_PASSED", "DISPATCH_REQUESTED", "RUNTIME_RECHECK", "COMPLETED",
    ]  # fmt: skip
    assert all(s["passed"] for s in o["steps"])


def test_home_1_passes_at_planning_and_is_stopped_at_its_start(engine: Demo):
    """The finding: 53% against 59% was read as a measured charge. It is a projection from a second, lower reading."""
    o = run(engine)["T01-H001"]
    before, now = o["at_planning"], o["at_start"]
    assert o["state"] == "PROTECTIVE_STOP" and o["codes"] == ["reserve"]
    assert before["margin"] > 0 > now["margin"]
    assert before["floor"] == pytest.approx(now["floor"])  # the bar did not move; the reading did
    assert before["use"] == pytest.approx(now["use"])
    assert now["reading"] < before["reading"] - 0.05
    assert (round(now["end"], 2), round(now["floor"], 2)) == (0.53, 0.59)
    assert o["delivered_kwh"] == 0 and o["soc_start"] is None
    text = o["explanation"]
    assert "read 89% at the start, against 100% at planning" in text
    assert "could have ended at 53%" in text and "gave nothing" in text
    # Planning steps stay passed. The stop belongs to the start.
    by = {s["state"]: s for s in o["steps"]}
    assert by["SAFETY_PRECHECK_PASSED"]["passed"] and by["SAFETY_PRECHECK_PASSED"]["phase"] == "planning"
    assert not by["RUNTIME_RECHECK"]["passed"] and by["PROTECTIVE_STOP"]["phase"] == "start"
    # Its true charge never moved: the battery was not used.
    ev = engine.event
    assert ev is not None and ev.result is not None and ev.base is not None
    assert np.array_equal(ev.result.soc[0], ev.base.soc[0])


def test_a_home_that_may_be_stopped_is_marked_before_approval(engine: Demo):
    engine.create()
    chosen = {d["id"]: d for d in engine.event_view()["event"]["decisions"] if d["status"] == "selected"}
    assert chosen["T01-H001"]["close_to_reserve"] is True
    assert not all(d["close_to_reserve"] for d in chosen.values())
    assert all(d["precheck"]["margin"] >= 0 for d in chosen.values())


def test_the_recheck_shown_is_the_one_the_simulator_made():
    seen = 0
    for seed in (1, 5, 12, 2026):
        d = Demo("n40", seed, grid_check=False)
        if d.need().window is None:
            continue
        for o in run(d).values():
            assert (o["status"] == "refused_at_start") == bool(o["codes"])
            seen += 1
    assert seen > 10


@pytest.mark.parametrize(
    ("change", "code", "state"),
    [
        ({"reading_age_min": 45.0}, "reading_old", "INSUFFICIENT_TELEMETRY"),
        ({"reading_age_min": None}, "reading_old", "INSUFFICIENT_TELEMETRY"),
        ({"soc": None}, "unknown_equipment", "INSUFFICIENT_TELEMETRY"),
        ({"soc_sigma": 0.2}, "charge_uncertain", "INSUFFICIENT_TELEMETRY"),
        ({"quality": 0.3}, "quality_low", "INSUFFICIENT_TELEMETRY"),
        ({"soc": 0.70}, "reserve", "PROTECTIVE_STOP"),
        ({"essential_kw": 0.45}, "reserve", "PROTECTIVE_STOP"),
        ({"on_outage": True}, "on_outage", "PROTECTIVE_STOP"),
        ({"backed_profile_kw": (0.9,) * 96}, "inverter_rating", "PROTECTIVE_STOP"),
        ({"fault": True}, "fault", "PROTECTIVE_STOP"),
    ],
)
def test_what_changed_since_planning_decides_the_state(home, slot, change, code, state):
    """Stale charge, lost telemetry, a drained battery, more load to back up, a cut, a fault: each stops the home, and
    'we do not know' is told apart from 'we know, and it is too low'."""
    assert codes(home(), slot()) == []
    found = codes(home(**change), slot())
    assert code in found
    assert lifecycle.end_state("refused_at_start", "", found) == state


def test_a_reading_that_vanishes_before_the_start_stops_the_home(engine: Demo, monkeypatch):
    engine.create()
    real: Callable[..., list[HomeRecord]] = twin.snapshot

    def lost(*a: Any, at_start: bool = False, **k: Any) -> list[HomeRecord]:
        return [replace(r, soc=None, reading_age_min=None) if at_start else r for r in real(*a, at_start=at_start, **k)]

    monkeypatch.setattr(twin, "snapshot", lost)
    monkeypatch.setattr(lifecycle, "snapshot", lost)
    out = run(engine)
    asked = [o for o in out.values() if o["state"] not in ("DECLINED", "NO_ANSWER")]
    assert asked and all(o["state"] == "INSUFFICIENT_TELEMETRY" for o in asked)
    assert all(o["delivered_kwh"] == 0 and o["at_start"] is None for o in asked)


def test_a_power_cut_between_planning_and_start_stops_the_home(engine: Demo):
    engine.create()
    w, day = engine.setting.world, engine.setting.today
    with changed(w.fault):
        w.fault[day, 0, 66:69] = True  # 16:30 to 17:15, after the plan was made
        out = run(engine)
    stopped = [o for o in out.values() if o["status"] == "refused_at_start"]
    assert stopped and all("recovering" in o["codes"] and o["state"] == "PROTECTIVE_STOP" for o in stopped)


def test_unexpected_load_ends_the_event_at_the_reserve(engine: Demo):
    """Four times the surveyed load. The reading reaches the floor and the device gives the home back to the mains."""
    engine.create()
    w, day = engine.setting.world, engine.setting.today
    with changed(w.backed), changed(w.total):
        extra = 3.0 * w.backed[day, :, 72:90]
        w.backed[day, :, 72:90] += extra
        w.total[day, :, 72:90] += extra
        out = run(engine)
    ended = [o for o in out.values() if o["status"] == "ended_early" and o["state"] == "PROTECTIVE_STOP"]
    assert ended
    for o in ended:
        assert o["steps"][-1]["phase"] == "event" and "protected reserve" in o["explanation"]
        assert o["codes"] == []  # it did pass the check at its start


def test_a_monitor_that_reads_too_high_fools_both_checks_and_the_breach_is_still_shown(engine: Demo):
    """Neither check can see a constant error. The simulation knows the truth and reports the breach (KNOWN_LIMITATIONS)."""
    s = engine.setting
    w = replace(s.world, cfg=s.world.cfg.model_copy(update={"sensor": SensorTruth(charge_bias=0.25)}))
    engine.setting = replace(s, world=w)
    engine.state.energy[:] = 0.78 * w.fleet.usable_kwh
    with changed(w.fleet.charge_kw):
        w.fleet.charge_kw[:] = 0.0  # so that the batteries are still at 78% in the evening
        engine._now = None
        engine.create()
        out = run(engine)
    ran = [o for o in out.values() if o["soc_start"] is not None]
    assert ran and all(o["at_start"]["reading"] > o["soc_start"] for o in ran)
    assert any(o["breach"] for o in ran)


@pytest.mark.parametrize("at", [0, 2])
def test_the_emergency_stop_has_its_own_state(engine: Demo, at):
    engine.create()
    engine.notify()
    assert engine.event is not None
    engine.dispatch(estop_block=engine.event.plan.window[0] + at)
    out = {o["id"]: o for o in engine.results_view()["outcomes"]}
    stopped = [o for o in out.values() if o["status"] == "stopped"]
    assert stopped and all(o["state"] == "EMERGENCY_STOP" for o in stopped)
    never = [o for o in stopped if o["soc_start"] is None]
    assert never and all(o["delivered_kwh"] == 0 and o["steps"][-1]["phase"] == "start" for o in never)
    if at:
        assert any(o["soc_start"] is not None and o["steps"][-1]["phase"] == "event" for o in stopped)


def test_every_status_the_simulator_can_give_has_a_state():
    states = {
        s: lifecycle.end_state(s, "", ["reserve"])
        for s in ("completed", "ended_early", "refused_at_start", "declined", "no_answer", "device_failed", "stopped",
                  "power_cut")
    }  # fmt: skip
    assert states["device_failed"] == "FAILED" and states["ended_early"] == "ENDED_BY_HOUSEHOLD"
    assert len(set(states.values())) == len(states)


def test_the_reserve_comes_from_the_load_of_the_home(home, slot):
    """Two hours of backup is worked out from what is on the circuit, not a fixed share of the battery."""
    s = slot()
    light, heavy = home(reserve_pref=0.4), home(reserve_pref=0.4, essential_kw=0.40)
    a, b = lifecycle.project(light, s, POL), lifecycle.project(heavy, s, POL)
    assert a is not None and b is not None
    assert b.floor > a.floor and b.floor_from.startswith("2 hours of the whole")
    c = lifecycle.project(home(reserve_pref=0.9), s, POL)
    assert c is not None and c.floor == 0.9 and c.floor_from == "the reserve the household chose"


@pytest.mark.parametrize(("scenario", "seed", "phases"), [("n40", 2026, True), ("n400", 987071, False)])
def test_the_grid_step_claims_only_what_was_checked(scenario, seed, phases):
    """Larger neighbourhoods have no known phases. Until 27 December 2026 their homes were said to fit on 'its phase'."""
    out = run(Demo(scenario, seed))
    steps = [s for o in out.values() for s in o["steps"] if s["state"] == "GRID_CHECK_PASSED"]
    assert len(steps) == len(out) > 0
    want = "phase and transformer" if phases else "transformer. The phases were not checked"
    assert {s["text"] for s in steps} == {f"Its refill fits on its {want}"}


def test_without_the_grid_check_no_step_says_it_was_made(engine: Demo):
    assert not [s for o in run(engine).values() for s in o["steps"] if s["state"] == "GRID_CHECK_PASSED"]


# --- numbers that differ never read the same ------------------------------------------------------------------------------


def test_two_shares_that_differ_are_shown_apart():
    assert lifecycle.apart(0.42, 0.5) == ("42%", "50%")
    assert lifecycle.apart(0.7061, 0.7093) == ("70.6%", "70.9%") != lifecycle.apart(0.7061, 0.71)
    assert lifecycle.apart(0.70612, 0.70638) == ("70.61%", "70.64%")
    assert lifecycle.apart(0.5, 0.5) == ("50.00%", "50.00%")


def test_a_limit_passed_by_a_hair_gets_another_digit():
    """The first row of the homes page said "0.36 kW, above the ... of 0.36 kW"."""
    rows = [
        r for s in (987071, 2026, 987002) for r in Demo("n40", s).fleet_view()["rows"] if "kW, above the" in r["reason"]
    ]
    assert rows
    for r in rows:
        part = next(x for x in r["reason"].split("; ") if "kW, above the" in x)
        high, limit = part.split("reach ")[1].split(" kW")[0], part.rsplit(" of ", 1)[1].split(" kW")[0]
        assert high != limit and float(high) > float(limit), part
    d = Demo("n40", 987071)
    d.create()
    for x in d.event_view()["event"]["decisions"]:
        if "circuit_too_large" in x["codes"]:
            part = next(y for y in x["reason"].split("; ") if "kW, above the" in y)
            assert part.split("reach ")[1].split(" kW")[0] != part.rsplit(" of ", 1)[1].split(" kW")[0]


def test_a_stop_by_a_hair_is_explained_with_enough_digits():
    p = lifecycle.Projection(0.80, 0.03, 0.75, 0.041, 0.7061, 0.7093, "x", -0.0032)
    text = lifecycle.why_stopped(None, p, [lifecycle.Reason("reserve", "Could fall to 71%, below the protected 71%")])
    assert "ended at 70.6%, below its protected 70.9%" in text
    both = [lifecycle.Reason("reserve", "Could fall to 71%, below the protected 71%"), lifecycle.Reason("x", "Other")]
    assert "fall to 70.6%, below the protected 70.9%" in lifecycle.why_stopped(None, p, both)
