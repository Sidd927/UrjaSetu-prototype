"""Explainable, safety-constrained dispatch selection.

Dispatch here means a SIMULATED behind-the-meter load-substitution event: the
household's own backup battery covers more of its own load for a short window,
reducing grid import for that household. This module does not model, and must
never be extended to imply, export to the grid or remote control of live mains
wiring without qualified electrical engineering review.

Every exclusion carries a human-readable reason so the product can show
"why this household was/was not selected" to a judge or operator.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from urjasetu.schemas import BatteryState, DispatchDecision, DispatchRoundResult, Household, SafetyConfig

DECLINED_BY_PHONE = "excluded: declined_by_phone"
NO_ANSWER = "excluded: no_answer (called, but no key pressed, so not counted)"


@dataclass
class FairnessTracker:
    """Tracks dispatch history to enforce the daily cap and fairness rotation."""

    steps_per_day: int
    events_today: dict[str, int] = field(default_factory=dict)
    last_dispatched_timestep: dict[str, int] = field(default_factory=dict)
    _current_day: int | None = field(default=None, repr=False)

    def _day_of(self, timestep: int) -> int:
        return timestep // self.steps_per_day

    def _roll_day_if_needed(self, timestep: int) -> None:
        day = self._day_of(timestep)
        if self._current_day != day:
            self._current_day = day
            self.events_today = {}

    def events_today_for(self, timestep: int, household_id: str) -> int:
        self._roll_day_if_needed(timestep)
        return self.events_today.get(household_id, 0)

    def timesteps_since_last_dispatch(self, timestep: int, household_id: str) -> float:
        last = self.last_dispatched_timestep.get(household_id)
        if last is None:
            return float("inf")
        return float(timestep - last)

    def record_dispatch(self, timestep: int, household_id: str) -> None:
        self._roll_day_if_needed(timestep)
        self.events_today[household_id] = self.events_today.get(household_id, 0) + 1
        self.last_dispatched_timestep[household_id] = timestep

    def record_round(self, round_: DispatchRoundResult) -> None:
        """Count every home a round finally calls. Run it on the gated round, so a vetoed home keeps its daily
        event and its place in the rotation."""
        for household_id in round_.selected_household_ids:
            self.record_dispatch(round_.timestep, household_id)


def _dispatchable_kwh(state: BatteryState, household: Household, cfg: SafetyConfig) -> float:
    """Load a household can safely serve from its battery without breaching its reserve or DoD cap.

    Judged on a lower-confidence SOC (reported minus cfg.soc_estimate_margin), and returned as load-side energy:
    serving x kWh drains x / inverter_efficiency from the battery, so the battery-side margin is scaled down.
    """
    soc_low = state.soc_fraction - cfg.soc_estimate_margin
    above_reserve = max(0.0, soc_low - cfg.reserve_fraction) * household.battery_capacity_kwh
    dod_limit = cfg.max_dod_fraction * household.battery_capacity_kwh
    return max(0.0, min(above_reserve, dod_limit)) * cfg.inverter_efficiency


def evaluate_household(
    household: Household,
    state: BatteryState,
    cfg: SafetyConfig,
    tracker: FairnessTracker,
    outage_risk: float | None = None,
) -> tuple[bool, str, float]:
    """Return (eligible, reason_if_excluded_or_empty, dispatchable_kwh)."""
    if not household.opted_in:
        return False, "excluded: opted_out", 0.0
    if state.grid_outage_active:
        return False, "excluded: grid_outage_active (backup-first priority)", 0.0
    if state.telemetry_age_minutes > cfg.max_telemetry_age_minutes:
        return (
            False,
            f"excluded: stale_telemetry ({state.telemetry_age_minutes:.0f}min > {cfg.max_telemetry_age_minutes:.0f}min)",
            0.0,
        )
    if state.telemetry_confidence < cfg.min_telemetry_confidence:
        return (
            False,
            f"excluded: low_confidence ({state.telemetry_confidence:.2f} < {cfg.min_telemetry_confidence:.2f})",
            0.0,
        )
    if outage_risk is not None and not math.isfinite(outage_risk):
        return False, "excluded: outage_risk_unknown (risk model returned no value; fail closed)", 0.0
    if outage_risk is not None and outage_risk > cfg.max_outage_risk:
        return (
            False,
            f"excluded: high_outage_risk ({outage_risk:.2f} > {cfg.max_outage_risk:.2f}, backup-first)",
            0.0,
        )
    events_today = tracker.events_today_for(state.timestep, household.household_id)
    if events_today >= cfg.max_events_per_household_per_day:
        return False, f"excluded: daily_event_cap_reached ({events_today}/{cfg.max_events_per_household_per_day})", 0.0

    offered = _dispatchable_kwh(state, household, cfg)
    if offered < cfg.min_dispatchable_kwh:
        return False, f"excluded: insufficient_reserve_margin (offer={offered:.3f}kWh)", 0.0

    return True, "", offered


def run_dispatch_round(
    households: list[Household],
    states: list[BatteryState],
    target_shift_kwh: float,
    cfg: SafetyConfig,
    tracker: FairnessTracker,
    outage_risk: dict[str, float] | None = None,
    max_per_household_kwh: float | dict[str, float] | None = None,
    rng: np.random.Generator | None = None,
    declined: set[str] | None = None,
    record: bool = True,
) -> DispatchRoundResult:
    """Select a safety-eligible, fairness-ranked subset to meet target_shift_kwh.

    Fairness rule: among eligible households, prefer those dispatched longest ago
    (or never dispatched), so no household gets picked on consecutive rounds while
    untouched alternatives remain.

    max_per_household_kwh is the household's expected load over the round. A battery can only replace load that
    exists; going past it would mean grid export, which this project rules out. A dict gives each home its own limit.

    rng randomises the order among equally ranked homes. Without it ties fall in list order, and uncalled homes
    are then not a fair control group for measuring savings.

    declined holds homes that pressed 2 on this hour's call. They keep their place in the ranking and are skipped at
    selection, so the next ready home fills in and a round with no replies is exactly what it was without them.

    No call is smaller than cfg.min_dispatchable_kwh: once less than that remains, the round counts as met.

    record=True counts each selection in the tracker at once. A caller that runs the independent safety gate should
    pass record=False and call tracker.record_round on the gated round, so a vetoed home is not counted.
    """
    if len(households) != len(states):
        raise ValueError("households and states must be the same length and aligned by index")

    timestep = states[0].timestep if states else 0
    if not math.isfinite(target_shift_kwh) or target_shift_kwh < 0:
        # Fail closed: a missing or negative target never turns into "call everyone".
        decisions_invalid = [
            DispatchDecision(household_id=h.household_id, timestep=timestep, selected=False,
                             reason=f"excluded: invalid_target ({target_shift_kwh!r})", offered_kwh=0.0)
            for h in households
        ]
        return DispatchRoundResult(timestep=timestep, target_shift_kwh=0.0, decisions=decisions_invalid)

    eligible: list[tuple[Household, BatteryState, float]] = []
    decisions: dict[str, DispatchDecision] = {}

    for household, state in zip(households, states, strict=True):
        if household.household_id != state.household_id:
            raise ValueError("households and states must be aligned by household_id")
        ok, reason, offered = evaluate_household(
            household, state, cfg, tracker, (outage_risk or {}).get(household.household_id)
        )
        if ok:
            eligible.append((household, state, offered))
        else:
            decisions[household.household_id] = DispatchDecision(
                household_id=household.household_id,
                timestep=timestep,
                selected=False,
                reason=reason,
                offered_kwh=0.0,
            )

    if rng is not None:
        eligible = [eligible[i] for i in rng.permutation(len(eligible))]

    # Fairness-rank: longest-since-last-dispatch first; never-dispatched (inf) first of all.
    eligible.sort(key=lambda triple: tracker.timesteps_since_last_dispatch(timestep, triple[0].household_id), reverse=True)

    remaining = target_shift_kwh
    for rank, (household, _state, offered) in enumerate(eligible):
        if household.household_id in (declined or ()):
            decisions[household.household_id] = DispatchDecision(
                household_id=household.household_id,
                timestep=timestep,
                selected=False,
                reason=DECLINED_BY_PHONE,
                offered_kwh=0.0,
            )
            continue
        if remaining < cfg.min_dispatchable_kwh:  # what is left is too small to be worth a call
            decisions[household.household_id] = DispatchDecision(
                household_id=household.household_id,
                timestep=timestep,
                selected=False,
                reason=f"excluded: target_shift_already_met (fairness_rank={rank})",
                offered_kwh=0.0,
            )
            continue

        contribution = min(offered, remaining)
        if isinstance(max_per_household_kwh, dict):
            limit = max_per_household_kwh.get(household.household_id)
        else:
            limit = max_per_household_kwh
        if limit is not None:
            if not math.isfinite(limit) or limit < cfg.min_dispatchable_kwh:
                decisions[household.household_id] = DispatchDecision(
                    household_id=household.household_id,
                    timestep=timestep,
                    selected=False,
                    reason=f"excluded: low_household_load (usual {limit:.3f}kWh this hour)",
                    offered_kwh=0.0,
                )
                continue
            contribution = min(contribution, limit)
        if record:
            tracker.record_dispatch(timestep, household.household_id)
        decisions[household.household_id] = DispatchDecision(
            household_id=household.household_id,
            timestep=timestep,
            selected=True,
            reason=f"selected: fairness_rank={rank}, offered={offered:.3f}kWh, used={contribution:.3f}kWh",
            offered_kwh=contribution,
        )
        remaining -= contribution

    ordered_decisions = [decisions[h.household_id] for h in households]
    return DispatchRoundResult(timestep=timestep, target_shift_kwh=target_shift_kwh, decisions=ordered_decisions)
