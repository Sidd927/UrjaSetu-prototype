"""Safety: unsafe or ineligible homes are never dispatched (T-SAF-*, T-PBT-01, T-MUT-01).

Each negative test changes exactly one condition on an otherwise eligible home and asserts that
(a) eligibility excludes it with the right reason code and (b) the independent SafetyGate vetoes a
hand-crafted plan that includes it anyway.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import make_snapshot
from urjasetu.lab import dispatch as dispatch_mod
from urjasetu.lab.config import DT_H, SafetyPolicy, ScenarioConfig
from urjasetu.lab.domain import HomePlan
from urjasetu.lab.eligibility import assess, max_feasible_blocks
from urjasetu.lab.safety import check_home, validate_plan

POL = SafetyPolicy()


def plan_for(s: Any, h: int = 0, blocks: int = 4, kw: float | None = None) -> HomePlan:
    kw = float(s.est_backed_kw[h]) if kw is None else kw
    return HomePlan(h=h, start_block=72, end_block=72 + blocks, planned_kw=kw,
                    planned_dc_kwh=kw * blocks * DT_H / float(s.eta_inv[h]), expected_kw=kw,
                    reserve_kwh=0.0, reserve_soc=0.3)


def test_baseline_home_is_eligible_and_approved() -> None:
    s = make_snapshot()
    a = assess(s, 0, 1.0, POL)
    assert a.eligible, a.reasons
    assert check_home(plan_for(s), s, POL, estop_active=False) == []


CASES = [
    ("EXCL_NO_CONSENT", {"participant": [False]}, "SI-01"),
    ("EXCL_CRITICAL_LOAD", {"medical": [True]}, "SI-01"),
    ("EXCL_DAILY_CAP", {"events_today": [1]}, "SI-04"),
    ("EXCL_EVENT_BUDGET", {"events_week": [3]}, "SI-12"),
    ("EXCL_EVENT_BUDGET", {"events_year": [60]}, "SI-12"),
    ("EXCL_TELEMETRY_STALE", {"telemetry_fresh": [False]}, "SI-07"),
    ("EXCL_ON_OUTAGE", {"on_outage": [True]}, "SI-08"),
    ("EXCL_RECOVERING", {"recovering": [True]}, "SI-08"),
    ("EXCL_SOC_UNCERTAIN", {"soc_sigma": [0.25]}, "SI-05"),
    ("EXCL_BATTERY_DEGRADED", {"soh_est": [0.5]}, "SI-06"),
    ("EXCL_SOC_FLOOR", {"soc_est": [0.35]}, "SI-02"),
    ("EXCL_BACKUP_FLOOR", {"critical_kw": [0.5]}, "SI-03"),
    ("EXCL_DOD_CAP", {"est_backed_kw": [0.6], "inverter_kw": [1.0]}, "SI-02"),
]


@pytest.mark.parametrize("field,rule", [
    ("soc_sigma", "SI-05"), ("soh_est", "SI-06"), ("soc_est", "SI-02"), ("emax_est_kwh", "SI-02"), ("critical_kw", "SI-03"),
    ("inverter_kw", "SI-17"), ("eta_inv", "SI-02"),
])
def test_a_nan_reading_fails_closed_in_the_gate(field: str, rule: str) -> None:
    s = make_snapshot(**{field: [float("nan")]})
    assert rule in {v.rule for v in check_home(plan_for(s, kw=0.2), s, POL, estop_active=False)}


@pytest.mark.parametrize("code,over,rule", CASES)
def test_single_violation_excluded_and_vetoed(code: str, over: dict, rule: str) -> None:
    s = make_snapshot(**over)
    a = assess(s, 0, 2.0, POL)
    assert not a.eligible
    assert code in [r["code"] for r in a.reasons], a.reasons
    viol = check_home(plan_for(s, blocks=8), s, POL, estop_active=False)
    assert rule in [v.rule for v in viol], viol


def test_no_inverter_short_circuits() -> None:
    s = make_snapshot(has_inverter=[False], participant=[False])
    assert assess(s, 0, 1.0, POL).reasons[0]["code"] == "EXCL_NO_INVERTER"


def test_estop_vetoes_everything() -> None:
    s = make_snapshot()
    assert [v.rule for v in check_home(plan_for(s), s, POL, estop_active=True)] == ["SI-15"]


def test_gate_rejects_overlong_and_overcapacity_plans() -> None:
    s = make_snapshot()
    assert "SI-02" in [v.rule for v in check_home(plan_for(s, blocks=12), s, POL, False)]
    assert "SI-17" in [v.rule for v in check_home(plan_for(s, kw=5.0), s, POL, False)]


def test_lower_confidence_bound_is_used_not_mean() -> None:
    # Mean SOC would pass; the lower bound (mean - 1.645 sigma) must fail the floor.
    s = make_snapshot(soc_est=[0.62], soc_sigma=[0.19])
    assert not assess(s, 0, 2.0, POL).eligible


def test_max_feasible_blocks_shrinks_with_less_energy() -> None:
    full, _ = max_feasible_blocks(make_snapshot(), 0, 8, POL)
    low, code = max_feasible_blocks(make_snapshot(soc_est=[0.55]), 0, 8, POL)
    assert full >= low
    assert low < 8 and code is not None


def test_mutation_gate_catches_a_broken_eligibility(monkeypatch: pytest.MonkeyPatch) -> None:
    """T-MUT-01: if eligibility were broken (everything passes), the independent gate still vetoes."""
    from urjasetu.lab.eligibility import Assessment

    def broken(s: Any, h: int, duration_h: float, policy: SafetyPolicy) -> Assessment:
        return Assessment(True, [], float(s.est_backed_kw[h]), 0.1, 0.0, 0.3, 1.0, 9.0, 1.0)

    monkeypatch.setattr(dispatch_mod, "assess", broken)
    monkeypatch.setattr(dispatch_mod, "max_feasible_blocks", lambda s, h, L, p: (L, None))
    H = 6
    s = make_snapshot(H, medical=[True, False, False, False, False, False],
                      telemetry_fresh=[True, False, True, True, True, True],
                      soc_est=[1.0, 1.0, 0.3, 1.0, 1.0, 1.0], events_today=[0, 0, 0, 1, 0, 0],
                      soh_est=[0.9, 0.9, 0.9, 0.9, 0.4, 0.9])
    cfg = ScenarioConfig()
    fc = np.full((1, 96), 100.0)
    plan = dispatch_mod.plan_day(cfg, s, fc, 80.0, 0.0, False, np.full(H, 0.2), np.arange(H))
    approved = {p.h for p in plan.selected}
    assert approved <= {5}, f"unsafe homes slipped through: {approved}"
    assert len(plan.vetoes) >= 5


def _oracle_ok(p: HomePlan, s: Any, pol: SafetyPolicy) -> bool:
    """Independent restatement of the hard rules, written separately from safety.py."""
    h = p.h
    if not (s.participant[h] and s.has_inverter[h]) or s.medical[h] or not s.telemetry_fresh[h]:
        return False
    if s.on_outage[h] or s.recovering[h] or s.events_today[h] > 0:
        return False
    if s.events_week[h] >= pol.max_events_per_week or s.soc_sigma[h] > pol.soc_sigma_max or s.soh_est[h] < pol.soh_min:
        return False
    hours = (p.end_block - p.start_block) * 0.25
    if hours > pol.max_event_hours:
        return False
    cap = s.emax_est_kwh[h]
    draw = p.planned_kw * hours / s.eta_inv[h]
    left = (s.soc_est[h] - pol.confidence_z * s.soc_sigma[h]) * cap - draw
    dod = pol.max_dod_lfp if s.lfp[h] else pol.max_dod_lead_acid
    backup = max(0.0, left - s.cutoff_frac[h] * cap) * s.eta_inv[h] / s.critical_kw[h]
    return draw / cap <= dod + 1e-9 and left / cap >= pol.min_soc_floor - 1e-9 and backup >= pol.backup_floor_hours - 1e-9


home = st.fixed_dictionaries({
    "participant": st.booleans(), "medical": st.booleans(), "telemetry_fresh": st.booleans(),
    "on_outage": st.booleans(), "recovering": st.booleans(), "lfp": st.booleans(),
    "events_today": st.integers(0, 1), "events_week": st.integers(0, 4),
    "soc_est": st.floats(0.0, 1.0), "soc_sigma": st.floats(0.0, 0.4), "soh_est": st.floats(0.3, 1.0),
    "emax": st.floats(0.5, 5.0), "critical_kw": st.floats(0.03, 0.3), "kw": st.floats(0.0, 0.65),
    "blocks": st.integers(1, 10),
})


@settings(max_examples=400, deadline=None)
@given(st.lists(home, min_size=1, max_size=8))
def test_property_gate_never_approves_unsafe(homes: list[dict]) -> None:
    """T-PBT-01: for random homes and random proposed plans, every approved plan satisfies the oracle."""
    H = len(homes)
    s = make_snapshot(
        H, **{k: [x[k] for x in homes] for k in ("participant", "medical", "telemetry_fresh", "on_outage",
                                                   "recovering", "lfp", "events_today", "events_week",
                                                   "soc_est", "soc_sigma", "soh_est", "critical_kw")},
        emax_est_kwh=[x["emax"] for x in homes], est_backed_kw=[x["kw"] for x in homes])
    plans = [plan_for(s, h, blocks=homes[h]["blocks"]) for h in range(H)]
    approved, _ = validate_plan(plans, s, POL, estop_active=False)
    for p in approved:
        assert _oracle_ok(p, s, POL)


@settings(max_examples=60, deadline=None)
@given(st.lists(home, min_size=1, max_size=10), st.floats(80.0, 140.0))
def test_property_planner_output_always_safe(homes: list[dict], fc_kw: float) -> None:
    """Every home in a full planner output satisfies the oracle (no SafetyGate bypass)."""
    H = len(homes)
    s = make_snapshot(
        H, **{k: [x[k] for x in homes] for k in ("participant", "medical", "telemetry_fresh", "on_outage",
                                                   "recovering", "lfp", "events_today", "events_week",
                                                   "soc_est", "soc_sigma", "soh_est", "critical_kw")},
        emax_est_kwh=[x["emax"] for x in homes], backed_profile_kw=np.array([[x["kw"]] * 96 for x in homes]))
    plan = dispatch_mod.plan_day(ScenarioConfig(), s, np.full((1, 96), fc_kw), 80.0, 0.0, False,
                                 np.full(H, 0.2), np.arange(H))
    for p in plan.selected:
        assert _oracle_ok(p, s, POL)
