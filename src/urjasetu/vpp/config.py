"""Every parameter of the VPP engine, with its unit and its basis.

``basis`` strings start with SOURCED, DERIVED or ASSUMED. A SOURCED value cites docs/vpp/SOURCES.md. Nothing here was
measured on an UrjaSetu home, because there is none.
"""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

BLOCKS_PER_DAY = 96
BLOCK_MINUTES = 15
BLOCK_HOURS = 0.25


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Chemistry(StrEnum):
    TUBULAR = "LEAD_ACID_TUBULAR"
    FLAT = "LEAD_ACID_FLAT_PLATE"
    LFP = "LFP"


class Route(StrEnum):
    """How an event reaches the inverter. See evidence.INTERFACES. All three are simulated here."""

    HOUSEHOLD = "HOUSEHOLD_ACTION"
    PLUG = "CERTIFIED_PLUG"
    MAKER = "MAKER_MODE"


class Sensing(StrEnum):
    MONITOR = "BATTERY_MONITOR"
    MAKER_APP = "MAKER_APP"
    NONE = "NONE"


class ChemistrySpec(Strict):
    label: str
    max_event_depth: float = Field(gt=0, le=0.5, description="Largest share of usable capacity one event may take")
    cutoff_soc: float = Field(ge=0, lt=0.5, description="Inverter low-voltage cut-off, share of usable capacity")
    max_discharge_c: float = Field(gt=0, le=1, description="Battery-side kW per nominal kWh")
    max_charge_c: float = Field(gt=0, le=1, description="Grid-side charging kW per nominal kWh")
    eta_discharge: float = Field(gt=0.3, le=1, description="Battery to load, through the inverter")
    eta_charge: float = Field(gt=0.3, le=1, description="Grid to stored energy, charger and battery together")
    peukert_k: float = Field(ge=1, le=1.5, description="Extra drain above the 10-hour rate; 1 means none")
    cycle_life: tuple[tuple[float, float], ...] = Field(description="(depth of discharge, cycles)")
    replacement_inr_per_kwh: float = Field(gt=0, description="₹ per nominal kWh")
    basis: dict[str, str]

    @property
    def round_trip(self) -> float:
        return self.eta_discharge * self.eta_charge


CHEMISTRY: dict[Chemistry, ChemistrySpec] = {
    Chemistry.TUBULAR: ChemistrySpec(
        label="Tubular lead-acid",
        max_event_depth=0.30,
        cutoff_soc=0.20,
        max_discharge_c=0.25,
        max_charge_c=0.13,
        eta_discharge=0.80,
        eta_charge=0.72,
        peukert_k=1.20,
        cycle_life=((0.2, 5000.0), (0.5, 3000.0), (0.8, 1200.0)),
        replacement_inr_per_kwh=8000.0,
        basis={
            "max_event_depth": "ASSUMED. Kept below the 40% in the Round 1 deck because no manufacturer curve was found",
            "cutoff_soc": "ASSUMED. Typical 10.5 V cut-off under load",
            "max_discharge_c": "ASSUMED. Four-hour rate",
            "max_charge_c": "DERIVED from S-21, S-22: 17 A at 12 V for a 150 Ah battery, with charger loss",
            "eta_discharge": "ASSUMED. Inverter and battery together; no test found",
            "eta_charge": "ASSUMED. Charger and lead-acid acceptance together; no test found",
            "peukert_k": "ASSUMED. Common textbook range 1.1 to 1.3",
            "cycle_life": "S-26, reseller copies of laboratory figures. Not a manufacturer datasheet",
            "replacement_inr_per_kwh": "ASSUMED from about ₹14,000 to ₹15,000 for 1.8 kWh",
        },
    ),
    Chemistry.FLAT: ChemistrySpec(
        label="Flat-plate lead-acid",
        max_event_depth=0.20,
        cutoff_soc=0.25,
        max_discharge_c=0.20,
        max_charge_c=0.12,
        eta_discharge=0.78,
        eta_charge=0.68,
        peukert_k=1.25,
        cycle_life=((0.2, 1500.0), (0.5, 700.0), (0.8, 400.0)),
        replacement_inr_per_kwh=6500.0,
        basis=dict.fromkeys(
            (
                "max_event_depth",
                "cutoff_soc",
                "max_discharge_c",
                "max_charge_c",
                "eta_discharge",
                "eta_charge",
                "peukert_k",
                "cycle_life",
                "replacement_inr_per_kwh",
            ),
            "ASSUMED. No source found; set worse than tubular on every count",
        ),
    ),
    Chemistry.LFP: ChemistrySpec(
        label="Lithium iron phosphate",
        max_event_depth=0.40,
        cutoff_soc=0.10,
        max_discharge_c=0.50,
        max_charge_c=0.25,
        eta_discharge=0.88,
        eta_charge=0.92,
        peukert_k=1.0,
        cycle_life=((0.2, 9000.0), (0.5, 5000.0), (0.8, 3000.0)),
        replacement_inr_per_kwh=15600.0,
        basis={
            "max_event_depth": "ASSUMED. Same 40% as the Round 1 deck",
            "cutoff_soc": "ASSUMED. Battery-management cut-off",
            "max_discharge_c": "ASSUMED. Two-hour rate, inside usual seller limits",
            "max_charge_c": "ASSUMED",
            "eta_discharge": "ASSUMED",
            "eta_charge": "ASSUMED",
            "peukert_k": "ASSUMED. Rate effect ignored",
            "cycle_life": "S-27 for 80% depth (seller claim); the other two points are ASSUMED",
            "replacement_inr_per_kwh": "S-27: ₹19,990 for 1.28 kWh",
        },
    ),
}


class SafetyPolicy(Strict):
    """Hard limits. The dispatcher plans inside them and the independent check enforces them again."""

    min_floor_soc: float = Field(
        0.50, ge=0.30, le=0.95, description="No event may take a battery below this share of usable capacity"
    )
    min_backup_hours: float = Field(
        2.0, ge=1.0, le=12, description="Hours the battery must still carry the whole backed-up circuit after an event"
    )
    soc_z: float = Field(1.645, ge=0, le=4, description="Standard errors taken off the reported charge (one-sided 95%)")
    load_z: float = Field(
        1.0, ge=0, le=4, description="Standard errors added to the backed-up load when judging drain and overload"
    )
    max_soc_sigma: float = Field(
        0.10, gt=0, le=0.3, description="Largest acceptable error of the charge reading, share of capacity"
    )
    max_reading_age_min: float = Field(30.0, gt=0, le=240)
    min_quality: float = Field(0.60, ge=0, le=1, description="Lowest acceptable telemetry quality score")
    min_soh: float = Field(0.60, ge=0.3, le=1, description="Lowest acceptable health, share of nominal capacity")
    min_temp_c: float = 5.0
    max_temp_c: float = 45.0
    min_event_minutes: int = Field(30, ge=15, le=240)
    max_event_minutes: int = Field(120, ge=15, le=240)
    late_return_minutes: int = Field(
        60, ge=0, le=240, description="Extra battery time kept for homes that must switch back by hand and may be late"
    )
    max_events_per_day: int = Field(1, ge=0, le=1)
    max_events_per_week: int = Field(3, ge=0, le=7)
    max_consecutive_days: int = Field(2, ge=1, le=7)
    max_events_per_year: int = Field(60, ge=0, le=365)
    max_daily_efc: float = Field(
        0.40, gt=0, le=1, description="Battery throughput allowed in a day, outages included, in full-cycle equivalents"
    )
    recovery_minutes: int = Field(240, ge=0, le=1440, description="Wait after a power cut before a home may be asked")
    max_outage_risk: float = Field(
        0.05, ge=0, le=1, description="Highest acceptable chance of a transformer fault in the next four hours. ASSUMED"
    )
    approval_valid_minutes: int = Field(60, ge=15, le=240, description="A safety approval lapses after this long")

    @model_validator(mode="after")
    def _order(self) -> SafetyPolicy:
        if self.min_event_minutes > self.max_event_minutes:
            raise ValueError("min_event_minutes must not exceed max_event_minutes")
        return self


SelectionRule = Literal["none", "fixed", "random", "fair", "forecast"]


class DispatchPolicy(Strict):
    rule: SelectionRule = "forecast"
    rebound_aware: bool = Field(
        True, description="Stagger reconnection and delay recharge where the maker's firmware could"
    )
    use_forecast_window: bool = Field(True, description="False uses the fixed window below")
    fixed_start_block: int = Field(76, ge=0, le=95, description="19:00")
    fixed_blocks: int = Field(8, ge=1, le=16, description="Two hours")
    requirement_quantile: Literal["p50", "p90"] = "p50"
    window_first_block: int = Field(70, ge=0, le=95, description="17:30")
    window_last_block: int = Field(92, ge=1, le=96, description="23:00, exclusive")
    max_window_blocks: int = Field(16, ge=2, le=24, description="Four hours")
    target_loading: float = Field(
        1.0, gt=0.5, le=1.5, description="Transformer loading the plan tries to stay under, share of rating"
    )
    min_need_kw: float = Field(0.3, ge=0, description="Smaller needs do not justify calling anyone")
    min_slot_kwh: float = Field(0.05, ge=0, description="Smaller contributions do not justify calling a home")
    assumed_response: dict[str, float] = Field(
        default_factory=lambda: {"HOUSEHOLD_ACTION": 0.45, "CERTIFIED_PLUG": 0.85, "MAKER_MODE": 0.88},
        description="Planning value for the share of called homes that take part. ASSUMED; no measured rate exists",
    )
    weight_rotation: float = Field(40.0, ge=0)
    weight_backup: float = Field(20.0, ge=0)
    weight_wear: float = Field(15.0, ge=0)
    weight_energy: float = Field(15.0, ge=0)
    weight_quality: float = Field(10.0, ge=0)
    recharge_ramp: float = Field(
        0.5, gt=0, le=1, description="Charging rate during the managed time, share of normal. Needs maker firmware"
    )
    recharge_wait_blocks: int = Field(
        8,
        ge=0,
        le=16,
        description="Longest managed time after a slot, two hours. Then normal charging, whatever the load",
    )


class ResponseModel(Strict):
    """How simulated homes really behave. Kept apart from the planner's assumption so the two can differ."""

    accept: dict[str, float] = Field(
        default_factory=lambda: {"HOUSEHOLD_ACTION": 0.45, "CERTIFIED_PLUG": 0.88, "MAKER_MODE": 0.90}
    )
    decline: dict[str, float] = Field(
        default_factory=lambda: {"HOUSEHOLD_ACTION": 0.20, "CERTIFIED_PLUG": 0.08, "MAKER_MODE": 0.07}
    )
    execute: dict[str, float] = Field(
        default_factory=lambda: {"HOUSEHOLD_ACTION": 0.96, "CERTIFIED_PLUG": 0.97, "MAKER_MODE": 0.98}
    )
    forget_reconnect: float = Field(0.08, ge=0, le=1, description="Phone homes that switch back late")
    forget_blocks: int = Field(4, ge=0, le=32, description="How late, one hour")
    forget_long: float = Field(0.005, ge=0, le=1, description="Phone homes that forget completely for a while")
    forget_long_blocks: int = Field(16, ge=0, le=48, description="Four hours")
    early_exit_per_block: float = Field(0.004, ge=0, le=0.2)


class SensorTruth(Strict):
    """How wrong the readings really are, compared with what the operator is told. Neutral values in the product; the
    sensitivity runs change them to ask what happens when a monitor is worse than its label."""

    error_scale: float = Field(1.0, ge=0, le=5, description="True charge error as a multiple of the stated error")
    charge_bias: float = Field(0.0, ge=-0.3, le=0.3, description="Constant over-reading of charge, share of capacity")
    circuit_scale: float = Field(1.0, gt=0, le=3, description="True backed-up load as a multiple of the surveyed load")


class Scenario(Strict):
    key: str
    title: str
    n_transformers: int = Field(ge=1, le=40)
    homes_per_transformer: int = Field(ge=5, le=400)
    transformer_kva: float = Field(gt=0, le=1000)
    power_factor: float = Field(0.90, gt=0.5, le=1)
    non_residential_kw: float = Field(3.0, ge=0, description="Street lights and small shops per transformer")
    inverter_share: float = Field(0.80, ge=0, le=1, description="Homes with an inverter or UPS")
    consent_share: float = Field(0.80, ge=0, le=1, description="Inverter homes that enrol")
    route_mix: dict[str, float] = Field(
        default_factory=lambda: {"HOUSEHOLD_ACTION": 0.50, "CERTIFIED_PLUG": 0.30, "MAKER_MODE": 0.20}
    )
    local_solar_kwp: float = Field(ge=0, description="Rooftop solar serving the neighbourhood")
    firm_supply_ratio: float = Field(
        1.06, gt=0, le=2, description="Firm evening supply as a share of the usual evening peak"
    )
    wind_supply_ratio: float = Field(0.07, ge=0, le=1, description="Wind supply on an average evening, same base")
    shed_tolerance: float = Field(
        0.02, ge=0, le=0.5, description="Gap the operator tolerates before shedding a transformer"
    )
    fault_rate_per_dt_day: float = Field(0.08, ge=0, le=3)
    fault_mean_blocks: float = Field(5.0, gt=0, le=48)
    purpose: str = ""

    @property
    def n_homes(self) -> int:
        return self.n_transformers * self.homes_per_transformer

    @property
    def rating_kw(self) -> float:
        return self.transformer_kva * self.power_factor


SCENARIOS: dict[str, Scenario] = {
    "n40": Scenario(
        key="n40",
        title="40 homes, one transformer",
        n_transformers=1,
        homes_per_transformer=40,
        transformer_kva=63.0,
        non_residential_kw=2.0,
        local_solar_kwp=12.0,
        purpose="Demonstration. Small enough to follow each home",
    ),
    "n400": Scenario(
        key="n400",
        title="400 homes, four transformers",
        n_transformers=4,
        homes_per_transformer=100,
        transformer_kva=160.0,
        non_residential_kw=5.0,
        local_solar_kwp=120.0,
        purpose="Several transformers with different stress",
    ),
    "n2000": Scenario(
        key="n2000",
        title="2,000 homes, twenty transformers",
        n_transformers=20,
        homes_per_transformer=100,
        transformer_kva=160.0,
        non_residential_kw=5.0,
        local_solar_kwp=600.0,
        purpose="Scale check, one 11 kV feeder",
    ),
}


class RunConfig(Strict):
    """Everything that decides a run. Same configuration and seed give the same numbers."""

    scenario: Scenario
    seed: int = Field(ge=0, le=2**32 - 1)
    history_days: int = Field(98, ge=63, le=400, description="Days of synthetic history for forecasting")
    season_days: int = Field(
        15, ge=1, le=120, description="Days simulated home by home; the last one is the event day in the demo"
    )
    stress_last_day: bool = Field(
        True, description="Make the last day hot with weak wind, so the demo has something to show"
    )
    safety: SafetyPolicy = Field(default_factory=SafetyPolicy)
    dispatch: DispatchPolicy = Field(default_factory=DispatchPolicy)
    response: ResponseModel = Field(default_factory=ResponseModel)
    sensor: SensorTruth = Field(default_factory=SensorTruth)

    def config_hash(self) -> str:
        body: dict[str, Any] = self.model_dump(mode="json")
        return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


DEMO_SEED = 2026
