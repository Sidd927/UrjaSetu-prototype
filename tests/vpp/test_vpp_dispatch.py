"""Choosing homes: limits first, rotation, explanations, and the comparison rules."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from urjasetu.vpp.config import DispatchPolicy, SafetyPolicy
from urjasetu.vpp.dispatch import make_plan
from urjasetu.vpp.forecast import Requirement
from urjasetu.vpp.safety import check_slot
from urjasetu.vpp.service import NOW_BLOCK, Demo

from .vpp_records import GOOD

SAFETY = SafetyPolicy()


def need(kw: float, a: int = 76, n: int = 8, dts: int = 1) -> Requirement:
    total = np.zeros(96)
    total[a : a + n] = kw
    return Requirement(total, total, np.zeros((dts, 96)), (a, a + n), ["supply gap"])


def homes(n: int, **changes):
    return [replace(GOOD, household_id=f"T01-H{i:03d}", **changes) for i in range(n)]


def plan(records, req, **policy):
    return make_plan(records, req, SAFETY, DispatchPolicy(**policy), now_block=NOW_BLOCK, rng=np.random.default_rng(1))


@pytest.mark.parametrize("rule", ["forecast", "fair", "random", "fixed"])
def test_no_rule_ever_selects_an_unsafe_home(rule):
    recs = homes(4) + [
        replace(GOOD, household_id="opted", opted_out=True),
        replace(GOOD, household_id="unknown", soc=None),
        replace(GOOD, household_id="nocircuit", backed_profile_kw=None),
        replace(GOOD, household_id="used", events_today=1),
        replace(GOOD, household_id="tired", consecutive_days=2),
        replace(GOOD, household_id="low", soc=0.5),
    ]
    p = plan(recs, need(50.0), rule=rule)
    assert {s.household_id for s in p.slots} == {f"T01-H{i:03d}" for i in range(4)}
    for s in p.slots:
        assert check_slot(s, GOOD if False else next(r for r in recs if r.household_id == s.household_id), SAFETY,
                          now_block=NOW_BLOCK, estop=False).approved  # fmt: skip


def test_the_weights_cannot_buy_a_way_past_a_limit():
    recs = [replace(GOOD, household_id="best on every score but opted out", opted_out=True), *homes(1, soc=0.95)]
    p = plan(recs, need(5.0), weight_rotation=1e9, weight_backup=1e9, weight_wear=1e9, weight_energy=1e9)
    assert [s.household_id for s in p.slots] == ["T01-H000"]


def test_the_plan_stops_when_the_need_is_covered():
    p = plan(homes(30), need(0.4), rule="fair")
    assert 2 <= len(p.slots) < 10
    standby = [d for d in p.decisions if d.status == "standby"]
    assert standby and all("not needed" in d.reason for d in standby)


def test_planned_energy_never_exceeds_what_is_feasible():
    for kw in (0.4, 2.0, 50.0):
        s = plan(homes(12), need(kw)).summary
        assert s["planned_kwh"] <= s["feasible_kwh"] + 1e-9
        assert s["expected_kwh"] <= s["planned_kwh"] + 1e-9
        assert s["expected_unserved_kwh"] >= 0


def test_rotation_prefers_homes_not_asked_lately():
    recs = homes(3, days_since_event=1, events_7d=1, events_365d=5) + [
        replace(GOOD, household_id="Z-rested", days_since_event=None)
    ]
    assert plan(recs, need(0.15), rule="fair").slots[0].household_id == "Z-rested"
    assert (
        plan(recs, need(0.15), rule="fixed").slots[0].household_id == "T01-H000"
    )  # a fixed list keeps asking the same


def test_rotation_spreads_calls_over_days():
    """Twelve equal homes, a need of about three a day: over eight days nobody is asked more than one time above anyone else."""
    state = {r.household_id: [] for r in homes(12)}
    for day in range(8):
        recs = [
            replace(r, days_since_event=(day - state[r.household_id][-1]) if state[r.household_id] else None,
                    events_365d=len(state[r.household_id]), events_7d=sum(day - x < 7 for x in state[r.household_id]))
            for r in homes(12)
        ]  # fmt: skip
        for s in plan(recs, need(0.35), rule="fair").slots:
            state[s.household_id].append(day)
    counts = [len(v) for v in state.values()]
    assert sum(counts) > 0 and max(counts) - min(counts) <= 1


def test_every_home_gets_a_reason_an_operator_can_read(demo: Demo):
    ev = demo.create()
    assert len(ev.plan.decisions) == demo.setting.world.fleet.n
    for d in ev.plan.decisions:
        assert d.reason and d.codes and d.status in ("selected", "standby", "excluded", "refused", "held_back")
    chosen = [d for d in ev.plan.decisions if d.status == "selected"]
    assert all("reserve" in d.reason and "kW" in d.reason for d in chosen)
    assert all(sum(d.score_parts.values()) == pytest.approx(d.score) for d in chosen if d.score_parts)


def test_a_home_that_said_no_is_skipped():
    recs = homes(3)
    p = make_plan(recs, need(5.0), SAFETY, DispatchPolicy(), now_block=NOW_BLOCK, skip=frozenset({"T01-H001"}))
    assert "T01-H001" not in {s.household_id for s in p.slots}
    assert next(d for d in p.decisions if d.household_id == "T01-H001").codes == ["declined_event"]


def test_the_emergency_stop_refuses_every_slot():
    p = make_plan(homes(3), need(5.0), SAFETY, DispatchPolicy(), now_block=NOW_BLOCK, estop=True)
    assert not p.slots and len(p.safety.refused) == 3


def test_homes_on_an_overloaded_transformer_come_first():
    recs = [replace(r, transformer=i % 2) for i, r in enumerate(homes(10))]
    req = need(0.5, dts=2)
    req.by_dt[1, 76:84] = 0.5
    chosen = {s.transformer for s in plan(recs, req, assumed_response={"HOUSEHOLD_ACTION": 1, "CERTIFIED_PLUG": 1, "MAKER_MODE": 1}).slots}  # fmt: skip
    assert chosen == {1}
