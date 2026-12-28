"""Independent safety gate for the real-data pipeline's dispatch.

``dispatch_engine`` proposes which homes to call. This module re-checks every *selected* home from first principles,
using only the raw telemetry, the household profile and the safety configuration. It shares no code with the
dispatch engine on purpose: a bug or a future optimisation in the selection logic cannot also disable the check
that is meant to catch it. A tested mutation (tests/test_safety_gate.py) breaks the engine's eligibility rules and
shows the gate still blocks every unsafe call.

A veto never becomes a successful dispatch: the decision is rewritten as not selected, with zero energy and a
structured reason, and the veto is recorded. Everything here is SIMULATED; no household or device is contacted.

Every comparison is written so that a missing or NaN reading fails closed: "not value <= limit" is true for NaN.
Per-event consent is a rule here too, so a home that pressed 2 is blocked even if the engine forgot its reply.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from urjasetu.schemas import BatteryState, DispatchDecision, DispatchRoundResult, Household, SafetyConfig

GATE_VERSION = "pipeline-gate-2"
_EPS = 1e-9


@dataclass(frozen=True)
class Veto:
    """One blocked call, with every rule it broke."""

    household_id: str
    timestep: int
    rules: tuple[str, ...]
    detail: str
    proposed_kwh: float


@dataclass
class GateLedger:
    """The gate's own count of approved calls per home per day (independent of the engine's FairnessTracker)."""

    steps_per_day: int
    approved: dict[tuple[int, str], int] = field(default_factory=dict)
    vetoes: list[Veto] = field(default_factory=list)

    def events_on_day(self, timestep: int, household_id: str) -> int:
        return self.approved.get((timestep // self.steps_per_day, household_id), 0)

    def approve(self, timestep: int, household_id: str) -> None:
        key = (timestep // self.steps_per_day, household_id)
        self.approved[key] = self.approved.get(key, 0) + 1


def violations(household: Household, state: BatteryState, proposed_kwh: float, cfg: SafetyConfig, *,
               timestep: int, events_today: int, outage_risk: float | None,
               load_limit_kwh: float | None, declined: bool = False) -> list[tuple[str, str]]:
    """Every safety rule a proposed call breaks, as (rule, detail). Empty means the call is safe.
    declined: the household pressed 2 on this hour's call."""
    out: list[tuple[str, str]] = []
    if household.household_id != state.household_id:
        out.append(("state_mismatch", f"telemetry for {state.household_id} attached to {household.household_id}"))
    if state.timestep != timestep:
        out.append(("stale_state", f"telemetry timestep {state.timestep} used at round {timestep}"))
    if not math.isfinite(proposed_kwh) or proposed_kwh < 0:
        out.append(("invalid_energy", f"proposed {proposed_kwh!r} kWh"))
        return out  # nothing below is meaningful without a valid quantity
    if not household.opted_in:
        out.append(("not_consented", "household has opted out"))
    if declined:
        out.append(("declined_this_event", "the household pressed 2 on this hour's call"))
    if state.grid_outage_active:
        out.append(("outage_active", "the battery is already carrying the home through a cut"))
    if not state.telemetry_age_minutes <= cfg.max_telemetry_age_minutes:  # also catches NaN
        out.append(("telemetry_stale", f"{state.telemetry_age_minutes} min > {cfg.max_telemetry_age_minutes} min"))
    if not state.telemetry_confidence >= cfg.min_telemetry_confidence:
        out.append(("telemetry_uncertain", f"confidence {state.telemetry_confidence} < {cfg.min_telemetry_confidence}"))
    if outage_risk is not None and not outage_risk <= cfg.max_outage_risk:  # NaN fails closed
        out.append(("outage_risk", f"risk {outage_risk} > {cfg.max_outage_risk}"))
    if events_today >= cfg.max_events_per_household_per_day:
        out.append(("daily_cap", f"{events_today} approved today, cap {cfg.max_events_per_household_per_day}"))
    if load_limit_kwh is not None and not proposed_kwh <= load_limit_kwh + _EPS:
        out.append(("would_export", f"{proposed_kwh:.3f} kWh exceeds the home's own load {load_limit_kwh!r} kWh"))
    # Energy accounting from first principles: serving proposed_kwh of load drains proposed_kwh / efficiency.
    capacity = household.battery_capacity_kwh
    if not capacity > 0:  # also catches NaN; nothing below can be judged without a capacity
        out.append(("unknown_capacity", f"battery capacity {capacity!r} kWh"))
        return out
    drained_fraction = proposed_kwh / (cfg.inverter_efficiency * capacity)
    soc_low = state.soc_fraction - cfg.soc_estimate_margin
    if not soc_low - drained_fraction >= cfg.reserve_fraction - _EPS:  # a NaN charge fails closed
        out.append(("reserve_floor", f"lower-confidence SOC {soc_low:.3f} - {drained_fraction:.3f} drained "
                                     f"< reserve {cfg.reserve_fraction:.2f}"))
    if not drained_fraction <= cfg.max_dod_fraction + _EPS:
        out.append(("depth_of_discharge", f"{drained_fraction:.3f} of capacity > cap {cfg.max_dod_fraction:.2f}"))
    return out


def gate_round(households: list[Household], states: list[BatteryState], proposed: DispatchRoundResult,
               cfg: SafetyConfig, ledger: GateLedger, outage_risk: dict[str, float] | None = None,
               max_per_household_kwh: float | dict[str, float] | None = None,
               declined: set[str] | None = None) -> DispatchRoundResult:
    """Return the round with every unsafe selection vetoed. Approved calls are counted in the ledger.
    declined: homes that pressed 2 on this hour's call, passed separately from the engine's own copy."""
    by_id = {h.household_id: h for h in households}
    state_of = {s.household_id: s for s in states}
    decisions: list[DispatchDecision] = []
    for d in proposed.decisions:
        if not d.selected:
            decisions.append(d)
            continue
        household, state = by_id.get(d.household_id), state_of.get(d.household_id)
        if household is None or state is None:
            rules: list[tuple[str, str]] = [("unknown_household", "no profile or telemetry for this id")]
        else:
            limit = (max_per_household_kwh.get(d.household_id) if isinstance(max_per_household_kwh, dict)
                     else max_per_household_kwh)
            rules = violations(household, state, d.offered_kwh, cfg, timestep=proposed.timestep,
                               events_today=ledger.events_on_day(proposed.timestep, d.household_id),
                               outage_risk=(outage_risk or {}).get(d.household_id), load_limit_kwh=limit,
                               declined=d.household_id in (declined or ()))
        if rules:
            names = tuple(r for r, _ in rules)
            detail = "; ".join(f"{r}: {why}" for r, why in rules)
            ledger.vetoes.append(Veto(d.household_id, proposed.timestep, names, detail, d.offered_kwh))
            decisions.append(DispatchDecision(household_id=d.household_id, timestep=d.timestep, selected=False,
                                              reason=f"vetoed: {','.join(names)} ({detail})", offered_kwh=0.0))
        else:
            ledger.approve(proposed.timestep, d.household_id)
            decisions.append(d)
    return DispatchRoundResult(timestep=proposed.timestep, target_shift_kwh=proposed.target_shift_kwh, decisions=decisions)
