"""The pipeline's independent safety gate, and the dispatch fixes it guards.

1. One negative test per rule: a proposal breaking exactly that rule is vetoed with that rule named.
2. Engine fail-closed behaviour: NaN risk, NaN or negative targets and unknown load never become calls.
3. Energy accounting: a call can never take the lower-confidence charge below the reserve after inverter losses.
4. Mutation test: with the engine's eligibility rules deliberately broken, the gate still blocks every unsafe call.
5. Property test: over random fleets and settings, every call that survives the gate satisfies an oracle written
   separately from both the engine and the gate.
6. End to end: a pipeline run ends no call below the reserve on the simulated TRUE charge.
"""

from __future__ import annotations

import math

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from urjasetu import dispatch_engine
from urjasetu.dispatch_engine import FairnessTracker, run_dispatch_round
from urjasetu.safety_gate import GateLedger, gate_round, violations
from urjasetu.schemas import (
    BatteryChemistry,
    BatteryState,
    DispatchDecision,
    DispatchRoundResult,
    Household,
    SafetyConfig,
)

CFG = SafetyConfig()


def home(hid: str = "h", capacity: float = 2.0, opted_in: bool = True) -> Household:
    return Household(household_id=hid, battery_capacity_kwh=capacity, battery_age_years=2.0,
                     chemistry=BatteryChemistry.LITHIUM, opted_in=opted_in)


def state(hid: str = "h", t: int = 0, soc: float = 0.95, age: float = 5.0, conf: float = 0.9, outage: bool = False) -> BatteryState:
    return BatteryState(household_id=hid, timestep=t, soc_fraction=soc, telemetry_age_minutes=age,
                        telemetry_confidence=conf, grid_outage_active=outage)


def propose(hid: str, kwh: float, t: int = 0) -> DispatchRoundResult:
    return DispatchRoundResult(timestep=t, target_shift_kwh=kwh, decisions=[
        DispatchDecision(household_id=hid, timestep=t, selected=True, reason="selected: test", offered_kwh=kwh)])


def rules_for(h: Household, s: BatteryState, kwh: float, **kw) -> set[str]:
    args = {"timestep": s.timestep, "events_today": 0, "outage_risk": 0.0, "load_limit_kwh": None} | kw
    return {r for r, _ in violations(h, s, kwh, CFG, **args)}


# 1. one rule at a time -----------------------------------------------------------------------------------------------
SAFE_KWH = 0.2  # well inside every limit for a 2 kWh battery at 95%


def test_a_safe_call_breaks_no_rule() -> None:
    assert rules_for(home(), state(), SAFE_KWH) == set()


@pytest.mark.parametrize(("h", "s", "kwh", "kw", "rule"), [
    (home(opted_in=False), state(), SAFE_KWH, {}, "not_consented"),
    (home(), state(outage=True), SAFE_KWH, {}, "outage_active"),
    (home(), state(age=45.0), SAFE_KWH, {}, "telemetry_stale"),
    (home(), state(conf=0.3), SAFE_KWH, {}, "telemetry_uncertain"),
    (home(), state(), SAFE_KWH, {"outage_risk": 0.9}, "outage_risk"),
    (home(), state(), SAFE_KWH, {"outage_risk": math.nan}, "outage_risk"),
    (home(), state(), SAFE_KWH, {"events_today": 1}, "daily_cap"),
    (home(), state(), SAFE_KWH, {"load_limit_kwh": 0.1}, "would_export"),
    (home(), state(), SAFE_KWH, {"load_limit_kwh": math.nan}, "would_export"),
    (home(), state(soc=0.56), SAFE_KWH, {}, "reserve_floor"),
    (home(capacity=10.0), state(), 3.5, {}, "depth_of_discharge"),
    (home(), state(), math.nan, {}, "invalid_energy"),
    (home(), state(), -0.1, {}, "invalid_energy"),
    (home("a"), state("b"), SAFE_KWH, {}, "state_mismatch"),
    (home(), state(t=3), SAFE_KWH, {"timestep": 4}, "stale_state"),
])
def test_each_rule_vetoes_on_its_own(h: Household, s: BatteryState, kwh: float, kw: dict, rule: str) -> None:
    assert rule in rules_for(h, s, kwh, **kw)


def test_a_nan_charge_set_after_validation_fails_closed() -> None:
    # The schema rejects NaN at construction but not on assignment, so the gate must not depend on it.
    s = state()
    object.__setattr__(s, "soc_fraction", math.nan)
    assert "reserve_floor" in rules_for(home(), s, SAFE_KWH)
    h = home()
    object.__setattr__(h, "battery_capacity_kwh", math.nan)
    assert "unknown_capacity" in rules_for(h, state(), SAFE_KWH)


def test_a_home_that_pressed_2_is_blocked_even_if_the_engine_forgot() -> None:
    assert "declined_this_event" in rules_for(home(), state(), SAFE_KWH, declined=True)
    ledger = GateLedger(steps_per_day=24)
    out = gate_round([home()], [state()], propose("h", SAFE_KWH), CFG, ledger, declined={"h"})
    assert not out.decisions[0].selected and "declined_this_event" in out.decisions[0].reason
    assert not ledger.approved


def test_a_vetoed_home_keeps_its_daily_event_in_the_engine() -> None:
    tracker = FairnessTracker(24)
    proposed = run_dispatch_round([home()], [state()], 0.3, CFG, tracker, record=False)
    assert proposed.selected_household_ids == ["h"]
    gated = gate_round([home()], [state()], proposed, CFG, GateLedger(24), declined={"h"})
    tracker.record_round(gated)
    assert not gated.selected_household_ids and tracker.events_today_for(0, "h") == 0


def test_a_veto_never_counts_as_a_call() -> None:
    ledger = GateLedger(steps_per_day=24)
    out = gate_round([home()], [state(soc=0.56)], propose("h", SAFE_KWH), CFG, ledger)
    d = out.decisions[0]
    assert not d.selected and d.offered_kwh == 0.0 and d.reason.startswith("vetoed: reserve_floor")
    assert out.total_offered_kwh == 0.0
    assert [v.rules for v in ledger.vetoes] == [("reserve_floor",)] and not ledger.approved


def test_unknown_household_is_vetoed() -> None:
    out = gate_round([home("a")], [state("a")], propose("ghost", SAFE_KWH), CFG, GateLedger(24))
    assert not out.decisions[0].selected and "unknown_household" in out.decisions[0].reason


def test_the_gate_keeps_its_own_daily_count() -> None:
    ledger = GateLedger(steps_per_day=24)
    assert gate_round([home()], [state(t=0)], propose("h", SAFE_KWH, t=0), CFG, ledger).decisions[0].selected
    second = gate_round([home()], [state(t=5)], propose("h", SAFE_KWH, t=5), CFG, ledger).decisions[0]
    assert not second.selected and "daily_cap" in second.reason
    assert gate_round([home()], [state(t=24)], propose("h", SAFE_KWH, t=24), CFG, ledger).decisions[0].selected


# 2. engine fails closed ----------------------------------------------------------------------------------------------
def test_engine_excludes_a_home_whose_risk_is_unknown() -> None:
    r = run_dispatch_round([home()], [state()], 1.0, CFG, FairnessTracker(24), outage_risk={"h": math.nan})
    assert not r.decisions[0].selected and "outage_risk_unknown" in r.decisions[0].reason


@pytest.mark.parametrize("target", [math.nan, math.inf, -1.0])
def test_engine_never_calls_on_an_invalid_target(target: float) -> None:
    homes = [home(f"h{i}") for i in range(5)]
    r = run_dispatch_round(homes, [state(h.household_id) for h in homes], target, CFG, FairnessTracker(24))
    assert not r.selected_household_ids and all("invalid_target" in d.reason for d in r.decisions)


def test_engine_excludes_a_home_whose_load_is_unknown() -> None:
    r = run_dispatch_round([home()], [state()], 1.0, CFG, FairnessTracker(24), max_per_household_kwh={"h": math.nan})
    assert not r.decisions[0].selected and "low_household_load" in r.decisions[0].reason


# 3. energy accounting ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("soc", [0.56, 0.6, 0.7, 0.8, 0.9, 0.98])
def test_a_call_keeps_the_lower_confidence_charge_above_reserve_after_losses(soc: float) -> None:
    h = home(capacity=2.0)
    r = run_dispatch_round([h], [state(soc=soc)], 10.0, CFG, FairnessTracker(24))
    d = r.decisions[0]
    drained = d.offered_kwh / (CFG.inverter_efficiency * h.battery_capacity_kwh)
    assert soc - CFG.soc_estimate_margin - drained >= CFG.reserve_fraction - 1e-9
    assert drained <= CFG.max_dod_fraction + 1e-9


# 4. mutation: break the engine, the gate still holds ------------------------------------------------------------------
def test_gate_blocks_everything_unsafe_when_engine_eligibility_is_broken(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dispatch_engine, "evaluate_household", lambda *a, **k: (True, "", 5.0))  # "everyone, 5 kWh"
    homes = [home("ok"), home("out", opted_in=False), home("cut"), home("low"), home("old")]
    states = [state("ok"), state("out"), state("cut", outage=True), state("low", soc=0.52), state("old", age=90)]
    proposed = run_dispatch_round(homes, states, 100.0, CFG, FairnessTracker(24), max_per_household_kwh=0.3)
    assert len(proposed.selected_household_ids) == 5  # the broken engine calls everyone
    gated = gate_round(homes, states, proposed, CFG, GateLedger(24), max_per_household_kwh=0.3)
    assert gated.selected_household_ids == ["ok"]
    for d in gated.decisions:
        if d.selected:
            assert not rules_for(homes[0], states[0], d.offered_kwh, load_limit_kwh=0.3)


# 5. property test against an independent oracle ---------------------------------------------------------------------
def oracle_safe(h: Household, s: BatteryState, kwh: float, cfg: SafetyConfig, risk: float, limit: float) -> bool:
    """Written from the safety rules in docs/SAFETY_AND_FAILURE_MODES.md, not from either implementation."""
    battery_left = (s.soc_fraction - cfg.soc_estimate_margin) * h.battery_capacity_kwh - kwh / cfg.inverter_efficiency
    return (h.opted_in and not s.grid_outage_active and kwh >= 0 and kwh <= limit + 1e-9
            and s.telemetry_age_minutes <= cfg.max_telemetry_age_minutes
            and s.telemetry_confidence >= cfg.min_telemetry_confidence
            and risk <= cfg.max_outage_risk
            and battery_left >= cfg.reserve_fraction * h.battery_capacity_kwh - 1e-9
            and kwh / cfg.inverter_efficiency <= cfg.max_dod_fraction * h.battery_capacity_kwh + 1e-9)


home_st = st.fixed_dictionaries({
    "cap": st.floats(0.5, 5.0), "opted": st.booleans(), "soc": st.floats(0.0, 1.0), "age": st.floats(0.0, 120.0),
    "conf": st.floats(0.0, 1.0), "outage": st.booleans(), "risk": st.one_of(st.floats(0.0, 1.0), st.just(math.nan)),
    "limit": st.one_of(st.floats(0.0, 1.0), st.just(math.nan)),
})
cfg_st = st.builds(SafetyConfig, reserve_fraction=st.floats(0.2, 0.8), max_dod_fraction=st.floats(0.1, 0.8),
                   soc_estimate_margin=st.floats(0.0, 0.15), inverter_efficiency=st.floats(0.6, 1.0))


@settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(fleet=st.lists(home_st, min_size=1, max_size=25), target=st.floats(0.0, 20.0), cfg=cfg_st,
       broken=st.booleans())
def test_every_call_that_survives_the_gate_satisfies_the_oracle(fleet: list[dict], target: float, cfg: SafetyConfig,
                                                               broken: bool) -> None:
    homes = [home(f"h{i}", capacity=x["cap"], opted_in=x["opted"]) for i, x in enumerate(fleet)]
    states = [state(f"h{i}", soc=x["soc"], age=x["age"], conf=x["conf"], outage=x["outage"]) for i, x in enumerate(fleet)]
    risk = {f"h{i}": x["risk"] for i, x in enumerate(fleet)}
    limit = {f"h{i}": x["limit"] for i, x in enumerate(fleet)}
    original = dispatch_engine.evaluate_household
    if broken:  # simulate a future engine bug: everyone looks eligible with a large offer
        dispatch_engine.evaluate_household = lambda *a, **k: (True, "", 3.0)  # type: ignore[assignment]
    try:
        proposed = run_dispatch_round(homes, states, target, cfg, FairnessTracker(24), outage_risk=risk,
                                      max_per_household_kwh=limit)
    finally:
        dispatch_engine.evaluate_household = original  # type: ignore[assignment]
    gated = gate_round(homes, states, proposed, cfg, GateLedger(24), outage_risk=risk, max_per_household_kwh=limit)
    assert set(gated.selected_household_ids) <= set(proposed.selected_household_ids)  # the gate only removes
    for i, d in enumerate(gated.decisions):
        if d.selected:
            r, lim = fleet[i]["risk"], fleet[i]["limit"]
            assert not math.isnan(r) and not math.isnan(lim)
            assert oracle_safe(homes[i], states[i], d.offered_kwh, cfg, r, lim), d
    if not broken:  # with a correct engine, the gate has nothing left to veto
        assert gated.selected_household_ids == proposed.selected_household_ids


# 6. end to end on true charge ----------------------------------------------------------------------------------------
def test_pipeline_run_ends_no_call_below_reserve_on_true_charge() -> None:
    from urjasetu.pipeline import run_pipeline

    r = run_pipeline(load="synthetic", outages="synthetic", prices="none")
    assert r.safety is not None and r.safety["approved_calls"] > 0
    assert r.safety["reserve_breaches"] == []
    # The gate approves every call; a called home that does not answer is kept as a call but not counted.
    from urjasetu.dispatch_engine import NO_ANSWER

    calls = sum(d.selected or d.reason == NO_ANSWER for x in r.rounds for d in x.decisions)
    assert calls == r.safety["approved_calls"]


def test_the_judge_demo_of_the_gate_still_blocks_every_unsafe_call() -> None:
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "demo_safety_gate.py"
    spec = importlib.util.spec_from_file_location("demo_safety_gate", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main() == 0  # only the safe home survives
    assert dispatch_engine.evaluate_household is not None and dispatch_engine.evaluate_household.__name__ == "evaluate_household"
