"""Typed data models for the UrjaSetu simulated fleet and dispatch engine.

Scope note: this models a behind-the-meter load-substitution scenario — a selected
household reduces grid import by drawing more from its own existing battery for a
short window. Nothing here models, or implies, grid export or remote control of
live mains wiring. That remains out of scope pending qualified electrical review.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class BatteryChemistry(str, Enum):
    LEAD_ACID = "lead_acid"
    LITHIUM = "lithium"


class Household(BaseModel):
    """Static profile of a simulated household. Pseudonymous ID only."""

    household_id: str
    battery_capacity_kwh: float = Field(gt=0)
    battery_age_years: float = Field(ge=0)
    chemistry: BatteryChemistry
    opted_in: bool = True


class BatteryState(BaseModel):
    """Time-varying telemetry snapshot for one household at one simulated timestep."""

    household_id: str
    timestep: int
    soc_fraction: float = Field(ge=0, le=1, description="State of charge, 0-1. SIMULATED, not sensor-measured.")
    telemetry_age_minutes: float = Field(ge=0, description="Minutes since last telemetry update.")
    telemetry_confidence: float = Field(ge=0, le=1, description="SOC estimate confidence, 0-1.")
    grid_outage_active: bool = False


class SafetyConfig(BaseModel):
    """Non-negotiable safety/fairness invariants. Enforced in dispatch_engine, not UI."""

    max_dod_fraction: float = Field(default=0.40, gt=0, le=1)
    reserve_fraction: float = Field(default=0.50, ge=0, lt=1, description="Backup floor as a fraction of capacity.")
    max_events_per_household_per_day: int = Field(default=1, ge=0)
    max_telemetry_age_minutes: float = Field(default=30.0, gt=0)
    min_telemetry_confidence: float = Field(default=0.6, ge=0, le=1)
    max_outage_risk: float = Field(
        default=0.30, ge=0, le=1, description="Exclude households whose forecast 3h outage risk exceeds this."
    )
    min_dispatchable_kwh: float = Field(
        default=0.05, ge=0, description="Below this, dispatching a household isn't worth the event."
    )
    inverter_efficiency: float = Field(
        default=0.85, gt=0, le=1,
        description="ASSUMPTION, matching the fleet model: serving x kWh of load drains x / efficiency from the battery.",
    )
    soc_estimate_margin: float = Field(
        default=0.05, ge=0, lt=1,
        description="Subtracted from reported SOC before checking the reserve, so a home is judged on a lower-confidence "
        "estimate. Simulated telemetry error is 0.02 (1 sigma), so this is a 2.5-sigma margin.",
    )


class DispatchDecision(BaseModel):
    """Explainable outcome for one household at one dispatch round."""

    household_id: str
    timestep: int
    selected: bool
    reason: str
    offered_kwh: float = Field(ge=0, default=0.0)


class DispatchRoundResult(BaseModel):
    """Aggregate outcome of one dispatch round across the fleet."""

    timestep: int
    target_shift_kwh: float
    decisions: list[DispatchDecision]

    @property
    def selected_household_ids(self) -> list[str]:
        return [d.household_id for d in self.decisions if d.selected]

    @property
    def total_offered_kwh(self) -> float:
        return sum(d.offered_kwh for d in self.decisions if d.selected)


class HourlyTarget(BaseModel):
    """Planned shift for one hour, with the signals that asked for it."""

    timestamp: datetime
    target_kwh: float = Field(ge=0)
    drivers: list[str] = Field(description='Any of "grid_stress" and "feeder_peak".')
    p50_kw: float
    p90_kw: float
    price_rs_kwh: float | None = None
