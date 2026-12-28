"""Safety invariant tests for the dispatch engine.

These encode the non-negotiable constraints from docs/URJASETU_MASTER_CONTEXT.md:
DoD/reserve cap, one event per household per day, fairness rotation, opt-out,
stale telemetry, low confidence, and outage priority (backup-first).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu.dispatch_engine import DECLINED_BY_PHONE, FairnessTracker, run_dispatch_round
from urjasetu.schemas import BatteryChemistry, BatteryState, Household, SafetyConfig


def make_household(hh_id: str, capacity: float = 2.0, opted_in: bool = True) -> Household:
    return Household(
        household_id=hh_id,
        battery_capacity_kwh=capacity,
        battery_age_years=2.0,
        chemistry=BatteryChemistry.LITHIUM,
        opted_in=opted_in,
    )


def make_state(
    hh_id: str,
    timestep: int = 0,
    soc: float = 0.95,
    telemetry_age: float = 5.0,
    confidence: float = 0.9,
    outage: bool = False,
) -> BatteryState:
    return BatteryState(
        household_id=hh_id,
        timestep=timestep,
        soc_fraction=soc,
        telemetry_age_minutes=telemetry_age,
        telemetry_confidence=confidence,
        grid_outage_active=outage,
    )


def test_dispatch_never_exceeds_dod_or_reserve_cap():
    cfg = SafetyConfig(max_dod_fraction=0.40, reserve_fraction=0.50)
    hh = make_household("hh_000", capacity=2.0)
    state = make_state("hh_000", soc=0.98)  # plenty of charge
    tracker = FairnessTracker(steps_per_day=24)

    result = run_dispatch_round([hh], [state], target_shift_kwh=10.0, cfg=cfg, tracker=tracker)

    decision = result.decisions[0]
    assert decision.selected
    # Even with a huge target and near-full SOC, offered energy can't exceed the DoD cap.
    assert decision.offered_kwh <= cfg.max_dod_fraction * hh.battery_capacity_kwh + 1e-9
    # And it can't dip the household below its reserve floor.
    min_allowed_soc_kwh = cfg.reserve_fraction * hh.battery_capacity_kwh
    remaining_kwh = state.soc_fraction * hh.battery_capacity_kwh - decision.offered_kwh
    assert remaining_kwh >= min_allowed_soc_kwh - 1e-9


def test_max_one_event_per_household_per_day():
    cfg = SafetyConfig()
    hh = make_household("hh_000")
    tracker = FairnessTracker(steps_per_day=24)

    first = run_dispatch_round([hh], [make_state("hh_000", timestep=0)], target_shift_kwh=0.5, cfg=cfg, tracker=tracker)
    assert first.decisions[0].selected

    second = run_dispatch_round([hh], [make_state("hh_000", timestep=1)], target_shift_kwh=0.5, cfg=cfg, tracker=tracker)
    assert not second.decisions[0].selected
    assert "daily_event_cap_reached" in second.decisions[0].reason


def test_daily_cap_resets_on_new_day():
    cfg = SafetyConfig()
    hh = make_household("hh_000")
    tracker = FairnessTracker(steps_per_day=24)

    run_dispatch_round([hh], [make_state("hh_000", timestep=0)], target_shift_kwh=0.5, cfg=cfg, tracker=tracker)
    next_day = run_dispatch_round([hh], [make_state("hh_000", timestep=24)], target_shift_kwh=0.5, cfg=cfg, tracker=tracker)
    assert next_day.decisions[0].selected


def test_fairness_prefers_least_recently_dispatched():
    cfg = SafetyConfig()
    hh_a = make_household("hh_a")
    hh_b = make_household("hh_b")
    tracker = FairnessTracker(steps_per_day=24)

    # Timestep 0: both eligible, only enough target for one -> some household selected.
    r0 = run_dispatch_round(
        [hh_a, hh_b],
        [make_state("hh_a", timestep=0), make_state("hh_b", timestep=0)],
        target_shift_kwh=0.3,
        cfg=cfg,
        tracker=tracker,
    )
    first_selected = {d.household_id for d in r0.decisions if d.selected}
    assert len(first_selected) == 1

    # Timestep 1 (still within the same day — note this requires a per-round cap
    # bypass; instead advance to a context where both are eligible again): to avoid
    # relying on the daily cap, verify fairness ordering directly via the tracker.
    recently_dispatched = next(iter(first_selected))
    not_dispatched = ({"hh_a", "hh_b"} - first_selected).pop()

    since_recent = tracker.timesteps_since_last_dispatch(10, recently_dispatched)
    since_other = tracker.timesteps_since_last_dispatch(10, not_dispatched)
    assert since_other > since_recent


def test_opted_out_household_never_selected():
    cfg = SafetyConfig()
    hh = make_household("hh_000", opted_in=False)
    tracker = FairnessTracker(steps_per_day=24)

    result = run_dispatch_round([hh], [make_state("hh_000")], target_shift_kwh=1.0, cfg=cfg, tracker=tracker)

    assert not result.decisions[0].selected
    assert "opted_out" in result.decisions[0].reason


def test_stale_telemetry_household_never_selected():
    cfg = SafetyConfig(max_telemetry_age_minutes=30.0)
    hh = make_household("hh_000")
    tracker = FairnessTracker(steps_per_day=24)

    result = run_dispatch_round(
        [hh], [make_state("hh_000", telemetry_age=45.0)], target_shift_kwh=1.0, cfg=cfg, tracker=tracker
    )

    assert not result.decisions[0].selected
    assert "stale_telemetry" in result.decisions[0].reason


def test_low_confidence_household_never_selected():
    cfg = SafetyConfig(min_telemetry_confidence=0.6)
    hh = make_household("hh_000")
    tracker = FairnessTracker(steps_per_day=24)

    result = run_dispatch_round(
        [hh], [make_state("hh_000", confidence=0.3)], target_shift_kwh=1.0, cfg=cfg, tracker=tracker
    )

    assert not result.decisions[0].selected
    assert "low_confidence" in result.decisions[0].reason


def test_outage_household_never_selected_backup_first():
    cfg = SafetyConfig()
    hh = make_household("hh_000")
    tracker = FairnessTracker(steps_per_day=24)

    result = run_dispatch_round(
        [hh], [make_state("hh_000", outage=True)], target_shift_kwh=1.0, cfg=cfg, tracker=tracker
    )

    assert not result.decisions[0].selected
    assert "grid_outage_active" in result.decisions[0].reason


def test_insufficient_reserve_margin_excluded():
    cfg = SafetyConfig(reserve_fraction=0.5, max_dod_fraction=0.4)
    hh = make_household("hh_000", capacity=2.0)
    tracker = FairnessTracker(steps_per_day=24)

    # SOC barely above the reserve floor -> negligible dispatchable energy.
    result = run_dispatch_round(
        [hh], [make_state("hh_000", soc=0.505)], target_shift_kwh=1.0, cfg=cfg, tracker=tracker
    )

    assert not result.decisions[0].selected
    assert "insufficient_reserve_margin" in result.decisions[0].reason


def test_target_met_stops_further_selection():
    cfg = SafetyConfig()
    hh_a = make_household("hh_a", capacity=2.0)
    hh_b = make_household("hh_b", capacity=2.0)
    tracker = FairnessTracker(steps_per_day=24)

    result = run_dispatch_round(
        [hh_a, hh_b],
        [make_state("hh_a", soc=0.95), make_state("hh_b", soc=0.95)],
        target_shift_kwh=0.1,  # small target, one household should cover it
        cfg=cfg,
        tracker=tracker,
    )

    selected = [d for d in result.decisions if d.selected]
    assert len(selected) == 1
    assert abs(result.total_offered_kwh - 0.1) < 1e-9


def test_random_tiebreak_varies_who_is_called_but_keeps_the_fairness_order():
    import numpy as np

    households = [make_household(f"H{i}") for i in range(20)]
    states = [make_state(h.household_id) for h in households]
    cfg = SafetyConfig()

    def called(seed, tracker):
        result = run_dispatch_round(households, states, target_shift_kwh=1.0, cfg=cfg, tracker=tracker, rng=np.random.default_rng(seed))
        return result.selected_household_ids

    first = called(1, FairnessTracker(steps_per_day=24))
    assert first != called(2, FairnessTracker(steps_per_day=24))

    tracker = FairnessTracker(steps_per_day=24)
    tracker.record_dispatch(0, "H0")
    assert "H0" not in called(3, tracker)


def test_a_home_with_too_little_usual_load_is_left_out_with_a_reason():
    households = [make_household("small"), make_household("big")]
    states = [make_state("small"), make_state("big")]
    cfg = SafetyConfig()
    result = run_dispatch_round(
        households, states, target_shift_kwh=0.2, cfg=cfg, tracker=FairnessTracker(steps_per_day=24),
        max_per_household_kwh={"small": 0.0, "big": 0.3},
    )
    by_id = {d.household_id: d for d in result.decisions}
    assert not by_id["small"].selected and "low_household_load" in by_id["small"].reason
    assert by_id["big"].selected and by_id["big"].offered_kwh <= 0.3


def test_a_home_that_declines_by_phone_is_skipped_and_the_next_ready_home_fills_in():
    import numpy as np

    households = [make_household(f"H{i}") for i in range(10)]
    states = [make_state(h.household_id) for h in households]
    cfg = SafetyConfig()

    def round_(declined=None):
        return run_dispatch_round(households, states, target_shift_kwh=0.3, cfg=cfg, tracker=FairnessTracker(steps_per_day=24), rng=np.random.default_rng(7), declined=declined)

    before = round_()
    assert round_(set()) == before  # no replies: the round is unchanged
    first, *rest = before.selected_household_ids
    after = round_({first})
    by_id = {d.household_id: d for d in after.decisions}
    assert not by_id[first].selected and by_id[first].reason == DECLINED_BY_PHONE
    assert after.selected_household_ids[: len(rest)] == rest  # everyone else keeps their place
    assert len(after.selected_household_ids) == len(before.selected_household_ids)
    assert abs(after.total_offered_kwh - before.total_offered_kwh) < 1e-9


def test_no_call_is_smaller_than_the_minimum():
    cfg = SafetyConfig()
    homes = [make_household(f"hh_{i}") for i in range(3)]
    states = [make_state(f"hh_{i}") for i in range(3)]
    load = 0.5  # each home can shift at most this much in the hour
    # Two homes cover 1.0 kWh; the 0.03 kWh left over is below the minimum, so a third home is not called for it.
    result = run_dispatch_round(homes, states, 1.03, cfg, FairnessTracker(24), max_per_household_kwh=load)
    used = [d.offered_kwh for d in result.decisions if d.selected]
    assert len(used) == 2 and min(used) >= cfg.min_dispatchable_kwh
    assert any("target_shift_already_met" in d.reason for d in result.decisions if not d.selected)


def test_record_false_leaves_the_tracker_to_the_caller():
    tracker = FairnessTracker(steps_per_day=24)
    result = run_dispatch_round([make_household("hh_0")], [make_state("hh_0")], 0.5, SafetyConfig(), tracker, record=False)
    assert result.selected_household_ids == ["hh_0"] and tracker.events_today_for(0, "hh_0") == 0
    tracker.record_round(result)
    assert tracker.events_today_for(0, "hh_0") == 1
