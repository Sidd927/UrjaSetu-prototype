"""Shared records. Units are in the names: kw is power, kwh is energy, soc is a share of usable capacity.

``None`` means "not known". It is never replaced by zero or by a default. AC is energy at the home's sockets; DC is
energy at the battery terminals.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import Chemistry, Route, Sensing


@dataclass(frozen=True, slots=True)
class HomeRecord:
    """What the operator knows about one home at one moment."""

    household_id: str
    transformer: int
    neighbourhood: str
    feeder: str
    # static, from enrolment
    chemistry: Chemistry | None
    nominal_kwh: float | None
    inverter_kw: float | None  # continuous rating
    circuit_rating_kw: float | None  # protective device on the backed-up circuit
    route: Route | None
    sensing: Sensing
    enrolled: bool
    opted_out: bool
    medical: bool
    available: bool
    reserve_pref: float | None  # share of usable capacity the household wants kept
    essential_kw: float | None  # load the household must be able to run in a cut
    language: str
    # estimated load on the backed-up circuit, by 15-minute block, and its relative error
    backed_profile_kw: tuple[float, ...] | None
    backed_error: float | None
    # latest reading
    soc: float | None
    soc_sigma: float | None
    soh: float | None
    temp_c: float | None
    fault: bool
    reading_age_min: float | None
    quality: float | None
    # supply state
    on_outage: bool
    minutes_since_outage: float | None  # None when no cut is on record
    outage_risk: float | None
    # programme history
    events_today: int
    events_7d: int
    events_365d: int
    consecutive_days: int
    days_since_event: int | None
    efc_today: float  # battery throughput so far today, full-cycle equivalents


@dataclass(frozen=True, slots=True)
class Slot:
    """One home's part in an event. The whole backed-up circuit moves, so kW follows the load, not a command."""

    household_id: str
    transformer: int
    start_block: int
    blocks: int
    planned_kw: tuple[float, ...]  # expected backed-up load in each block, AC
    planned_kwh: float  # sum(planned_kw) * 0.25, AC
    approved_at_block: int
    valid_until_block: int

    @property
    def end_block(self) -> int:
        return self.start_block + self.blocks

    @property
    def minutes(self) -> int:
        return self.blocks * 15


@dataclass(frozen=True, slots=True)
class Reason:
    code: str
    text: str


@dataclass(slots=True)
class Verdict:
    """The independent check's answer for one slot."""

    household_id: str
    approved: bool
    violations: list[Reason] = field(default_factory=list)
    checks_run: int = 0
