"""Scenario configuration: the single source of every tunable parameter.

Every numeric default is an ASSUMPTION unless stated otherwise. The ``description``
of each field names the assumption ID in docs/planning/CLAIM_SOURCE_ASSUMPTION_LEDGER.md
(EA- engineering, FA- financial) or the safety invariant in
docs/planning/PHYSICAL_FEASIBILITY_AND_SAFETY.md (SI-).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

BLOCKS_PER_DAY = 96
DT_H = 0.25  # hours per 15-minute block

Mechanism = Literal["EP1", "EP2", "EP3", "EP4"]
MECHANISMS: tuple[Mechanism, ...] = ("EP1", "EP2", "EP3", "EP4")
Segment = Literal["LOW", "MIDDLE", "HIGHER"]
SEGMENTS: tuple[Segment, ...] = ("LOW", "MIDDLE", "HIGHER")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _check_keys(v: dict[str, object], allowed: tuple[str, ...], name: str) -> None:
    if set(v) != set(allowed):
        raise ValueError(f"{name} must have exactly the keys {list(allowed)} (got {sorted(v)})")


def _shares_sum_to_one(v: dict[str, float], name: str) -> dict[str, float]:
    total = sum(v.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"{name} shares must sum to 1.0 (got {total:.4f})")
    if any(x < 0 for x in v.values()):
        raise ValueError(f"{name} shares must be non-negative")
    return v


class FleetConfig(_Strict):
    n_transformers: int = Field(4, ge=1, le=12, description="Distribution transformers (DTs) on the feeder (EA-18)")
    homes_per_transformer: int = Field(100, ge=1, le=500, description="Homes per DT (EA-18)")
    transformer_rating_kva: float = Field(100.0, gt=0, le=1000, description="DT nameplate kVA (EA-18)")
    power_factor: float = Field(0.9, gt=0.5, le=1.0, description="Load power factor to convert kVA to kW (assumption)")
    segment_mix: dict[str, float] = Field(
        default_factory=lambda: {"LOW": 0.5, "MIDDLE": 0.35, "HIGHER": 0.15},
        description="Synthetic income-segment shares (EA-14)",
    )
    inverter_ownership: dict[str, float] = Field(
        default_factory=lambda: {"LOW": 0.35, "MIDDLE": 0.65, "HIGHER": 0.80},
        description="Share of homes owning an inverter/UPS, by segment. No representative source exists (C-038)",
    )
    participation_rate: float = Field(0.6, ge=0, le=1, description="Share of inverter owners who consent (assumption; S-2)")
    mechanism_mix: dict[str, float] = Field(
        default_factory=lambda: {"EP1": 0.45, "EP2": 0.35, "EP3": 0.10, "EP4": 0.10},
        description="Actuation profile shares among participants (PHYSICAL §4)",
    )
    plug_connected_share: float = Field(
        0.6, ge=0, le=1, description="Inverters whose AC input is plug-connected, required for EP-2/EP-3 (EA-11)"
    )
    lfp_share_oem: float = Field(0.6, ge=0, le=1, description="LFP share among EP-4 (OEM) homes (EA-20)")
    lfp_share_other: float = Field(0.03, ge=0, le=1, description="LFP share among other inverter homes (EA-20)")
    soh_mean: float = Field(0.80, gt=0.3, le=1.0, description="Battery state-of-health mean (EA-03)")
    soh_sd: float = Field(0.12, ge=0, le=0.4, description="Battery state-of-health spread (EA-03)")
    medical_critical_share: float = Field(0.02, ge=0, le=0.5, description="Homes flagged with critical/medical load (HZ-10)")
    battery_energy_scale: float = Field(1.0, gt=0.1, le=3.0, description="Scenario-lab multiplier on battery capacity")
    non_residential_kw: float = Field(4.0, ge=0, le=200, description="Street-light/shop load per DT, kW (assumption)")

    @field_validator("segment_mix")
    @classmethod
    def _v_seg(cls, v: dict[str, float]) -> dict[str, float]:
        _check_keys(v, SEGMENTS, "segment_mix")  # type: ignore[arg-type]
        return _shares_sum_to_one(v, "segment_mix")

    @field_validator("inverter_ownership")
    @classmethod
    def _v_own(cls, v: dict[str, float]) -> dict[str, float]:
        _check_keys(v, SEGMENTS, "inverter_ownership")  # type: ignore[arg-type]
        return v

    @field_validator("mechanism_mix")
    @classmethod
    def _v_mech(cls, v: dict[str, float]) -> dict[str, float]:
        _check_keys(v, MECHANISMS, "mechanism_mix")  # type: ignore[arg-type]
        return _shares_sum_to_one(v, "mechanism_mix")


class DeviceConfig(_Strict):
    """Behaviour of each actuation profile (EP-1..EP-4). All values are assumptions (EA-12, EA-15, EA-16)."""

    ep1_compliance: float = Field(0.45, ge=0, le=1, description="P(household acts on a behavioural request) (EA-12)")
    ep1_forget_reconnect: float = Field(0.10, ge=0, le=1, description="P(EP-1 household forgets to reconnect) (HZ-05)")
    ep1_forget_blocks: int = Field(8, ge=0, le=48, description="Extra blocks before a forgetful EP-1 home reconnects")
    device_reliability: float = Field(0.98, ge=0, le=1, description="P(EP-2/3/4 device executes a delivered command)")
    comm_availability: float = Field(0.95, ge=0, le=1, description="P(device/phone reachable on a given day) (EA-15)")
    midevent_optout_per_block: float = Field(0.005, ge=0, le=0.2, description="P(household overrides per active block)")
    soc_sigma: dict[str, float] = Field(
        default_factory=lambda: {"EP1": 0.18, "EP2": 0.12, "EP3": 0.07, "EP4": 0.05},
        description="1-sigma error of the SOC estimate by telemetry method (EA-16). EP-1 has no telemetry: model prior only",
    )
    soc_sigma_unknown_state: float = Field(
        0.30, ge=0, le=1, description="SOC sigma when recent outage/charging state is unknown (EA-16)"
    )
    knows_soh: dict[str, bool] = Field(
        default_factory=lambda: {"EP1": False, "EP2": False, "EP3": True, "EP4": True},
        description="Whether the profile can estimate battery health (only battery-side sensing can)",
    )
    assumed_soh_when_unknown: float = Field(0.65, gt=0, le=1, description="Conservative SOH prior when unmeasured (SI-06)")
    backed_load_estimate_sd: dict[str, float] = Field(
        default_factory=lambda: {"EP1": 0.40, "EP2": 0.10, "EP3": 0.10, "EP4": 0.08},
        description="Relative error of the per-home backed-load estimate (EP-1 uses segment averages)",
    )


class GridConfig(_Strict):
    overload_trip_ratio: float = Field(1.50, gt=1.0, le=3.0, description="Instantaneous DT protection trip, x rating (assumption)")
    sustained_overload_ratio: float = Field(1.25, gt=1.0, le=2.0, description="Sustained-overload trip threshold (assumption)")
    sustained_overload_blocks: int = Field(4, ge=1, le=16, description="Consecutive blocks above sustained ratio before trip")
    trip_restore_blocks: int = Field(4, ge=1, le=32, description="Blocks a tripped DT stays out (assumption: 1 h)")
    exogenous_outage_rate_per_dt_day: float = Field(0.12, ge=0, le=3, description="Random fault outages per DT per day (EA-13)")
    exogenous_outage_mean_blocks: float = Field(6.0, gt=0, le=48, description="Mean fault-outage duration, blocks (EA-13)")
    shortfall_enabled: bool = Field(True, description="Simulate evening supply shortfall (renewable/supply deficit) days")
    shortfall_renewable_threshold: float = Field(0.32, ge=0, le=1, description="Renewable index below which a shortfall occurs")
    shortfall_max_depth: float = Field(0.18, ge=0, le=0.6, description="Max fractional cut of feeder supply allocation")
    supply_allocation: float = Field(0.92, gt=0, le=1.5, description="Feeder evening allocation as share of DT kW rating sum")
    shortfall_announced_prob: float = Field(0.8, ge=0, le=1, description="P(shortfall known day-ahead to the planner)")
    renewable_mean: float = Field(0.55, ge=0, le=1, description="Mean evening renewable-availability index (stylised)")


class SafetyPolicy(_Strict):
    """Hard dispatch constraints (SI-*). Candidate defaults from D-14, labelled ASSUMPTION pending S-1/OEM data."""

    min_soc_floor: float = Field(0.30, ge=0.05, le=0.95, description="Post-event SOC must stay >= this (SI-02)")
    backup_floor_hours: float = Field(2.0, ge=0, le=12, description="Post-event critical-load backup hours (SI-03)")
    max_event_hours: float = Field(2.0, gt=0, le=4, description="Maximum event duration (SI-02)")
    max_events_per_day: int = Field(1, ge=1, le=1, description="At most one event per home per day (SI-04)")
    max_events_per_week: int = Field(3, ge=1, le=7, description="Rolling 7-day cap (SI-12)")
    max_events_per_year: int = Field(60, ge=1, le=365, description="Annual budget (SI-12)")
    telemetry_max_age_blocks: int = Field(2, ge=0, le=96, description="Max telemetry age (SI-07)")
    soc_sigma_max: float = Field(0.20, gt=0, le=1, description="Exclude if SOC estimate sigma above this (SI-05)")
    confidence_z: float = Field(1.645, ge=0, le=4, description="Lower-confidence multiplier on SOC estimate (SI-05)")
    soh_min: float = Field(0.60, ge=0, le=1, description="Exclude batteries with estimated SOH below this (SI-06)")
    recovery_blocks_after_outage: int = Field(16, ge=0, le=96, description="Exclude homes recovering from outage (SI-08)")
    max_dod_lead_acid: float = Field(0.30, gt=0, le=0.8, description="Max event depth of discharge, lead-acid (SI-02)")
    max_dod_lfp: float = Field(0.50, gt=0, le=0.9, description="Max event depth of discharge, LFP (SI-02)")

    @model_validator(mode="after")
    def _hard_ceilings(self) -> SafetyPolicy:
        # TM-15: config cannot weaken safety beyond a hard ceiling.
        if self.max_dod_lead_acid > 0.5:
            raise ValueError("max_dod_lead_acid above hard ceiling 0.5 is not allowed")
        if self.min_soc_floor < 0.2:
            raise ValueError("min_soc_floor below hard floor 0.2 is not allowed")
        return self


class DispatchConfig(_Strict):
    enabled: bool = Field(True, description="False = baseline (no coordination)")
    fairness_mode: Literal["rotation", "max_contribution"] = Field("rotation", description="Selection ordering (SI-11)")
    equity_weighting: bool = Field(False, description="Down-weight LOW segment selection (FR-FAIR-02)")
    risk_quantile: Literal["p50", "p90"] = Field("p50", description="Forecast quantile used to size events")
    trigger_loading: float = Field(1.15, gt=0.5, le=2.0, description="Call an event only if forecast DT loading exceeds this (x rating) or a shortfall is announced")
    target_loading: float = Field(1.05, gt=0.5, le=1.5, description="DT loading the planner tries to bring the evening peak down to")
    min_event_kw: float = Field(1.0, ge=0, description="Skip events with smaller total requirement")
    procurement_margin: float = Field(1.2, ge=1.0, le=3.0, description="Over-select to cover expected non-response")
    window_start_block: int = Field(68, ge=0, le=95, description="Earliest event block (17:00)")
    window_end_block: int = Field(94, ge=1, le=96, description="Event window end, exclusive (23:30)")
    decision_block: int = Field(64, ge=0, le=95, description="Day-of confirmation block (16:00)")
    reconnect_stagger_blocks: int = Field(4, ge=1, le=16, description="Spread reconnections over this many blocks (SI-19)")
    restoration_stagger: bool = Field(True, description="Stagger participant recharge after any outage restoration")
    ep4_charge_defer_to_solar: bool = Field(False, description="EP-4 defers post-event recharge to next solar window")
    ep4_ramp_fraction: float = Field(0.5, gt=0, le=1, description="EP-4 post-event charge-rate limit")
    ep4_ramp_blocks: int = Field(12, ge=0, le=96, description="Blocks the EP-4 ramp applies")
    solar_window_start_block: int = Field(36, ge=0, le=95, description="09:00")
    solar_window_end_block: int = Field(64, ge=1, le=96, description="16:00")


class FaultConfig(_Strict):
    comms_outage_day: int | None = Field(None, ge=0, description="Day of a feeder-wide communications outage")
    comms_outage_start_block: int = Field(60, ge=0, le=95)
    comms_outage_blocks: int = Field(24, ge=1, le=96)
    estop_day: int | None = Field(None, ge=0, description="Day an operator emergency stop is triggered (SI-15)")
    estop_block: int = Field(78, ge=0, le=95, description="Block of the e-stop (19:30)")
    soc_estimate_bias: float = Field(0.0, ge=-0.5, le=0.5, description="Systematic SOC over-estimate (low-SOC fault)")
    forced_outages: list[tuple[int, int, int, int]] = Field(
        default_factory=list, description="(dt_index, day, start_block, n_blocks) forced DT outages"
    )
    charger_current_multiplier: float = Field(1.0, gt=0, le=3, description="Rebound severity (EA-09)")


ForecastModel = Literal["persistence_d2", "seasonal_d7", "same_block_mean_4w", "ridge", "gbm"]
FORECAST_MODELS: tuple[ForecastModel, ...] = ("persistence_d2", "seasonal_d7", "same_block_mean_4w", "ridge", "gbm")


HarmonicFeatures = Literal["tod-harmonics-libm-v1", "tod-harmonics-canonical-v2"]
# The historical feature version (time_features.HISTORICAL_VERSION; asserted equal in the tests). Since Stage 5M it is
# an explicit legacy mode: it runs only when a configuration names it.
HISTORICAL_HARMONIC_FEATURES: HarmonicFeatures = "tod-harmonics-libm-v1"
# The version every NEW run uses unless its configuration requests another (time_features.DEFAULT_VERSION; asserted
# equal in the tests). Stage 5M owner decision: the canonical table, identical on every platform.
DEFAULT_HARMONIC_FEATURES: HarmonicFeatures = "tod-harmonics-canonical-v2"


class ForecastConfig(_Strict):
    temp_forecast_error_sd_c: float = Field(1.5, ge=0, le=10, description="Day-ahead temperature forecast error (°C)")
    temp_forecast_bias_c: float = Field(0.0, ge=-10, le=10, description="Systematic forecast bias (°C)")
    models: list[ForecastModel] = Field(default_factory=lambda: list(FORECAST_MODELS))
    force_model: str | None = Field(None, description="Override validation-based model selection")
    harmonic_features: HarmonicFeatures = Field(
        DEFAULT_HARMONIC_FEATURES,
        description="Version of the six time-of-day sin/cos forecast features (lab/time_features.py). "
                    "tod-harmonics-canonical-v2 (the default for new runs since Stage 5M) = fixed binary64 table, "
                    "identical on every platform; tod-harmonics-libm-v1 (explicit legacy mode) = historical run-time "
                    "libm values (platform-dependent last bits). v1 is omitted when serialised, so historical "
                    "configurations and their config_hash are unchanged; a serialised configuration without the key "
                    "is v1 and must be loaded with ScenarioConfig.from_record")

    @model_serializer(mode="wrap")
    def _omit_historical_feature_version(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """A SERIALISED configuration without ``harmonic_features`` is a historical (v1) configuration: every
        configuration written before Stage 5L lacks the key. Serialising v1 without it keeps those configurations and
        their ``config_hash`` byte-identical; any other version is always written out, so it can never be mistaken for
        v1. This rule is unchanged by Stage 5M: v2 configurations serialise exactly as in Stage 5L, so their
        ``config_hash`` is unchanged too.

        Because the field's default (for NEW runs) is v2 since Stage 5M, ``model_validate`` of a serialised v1
        configuration would give v2. Serialised configurations are therefore loaded with
        ``ScenarioConfig.from_record`` (or ``ForecastConfig.from_record``), which restores v1 for a missing key."""
        data: dict[str, Any] = handler(self)
        if data.get("harmonic_features") == HISTORICAL_HARMONIC_FEATURES:
            del data["harmonic_features"]
        return data

    @classmethod
    def from_record(cls, data: dict[str, Any]) -> ForecastConfig:
        """Load a SERIALISED forecast section: a missing ``harmonic_features`` is the historical v1 (never the default
        for new runs)."""
        return cls.model_validate(_record_forecast(data))


def _record_forecast(forecast: Any) -> Any:
    if isinstance(forecast, dict) and "harmonic_features" not in forecast:
        return {**forecast, "harmonic_features": HISTORICAL_HARMONIC_FEATURES}
    return forecast


class EconomicsConfig(_Strict):
    """All values ASSUMPTION unless noted. Currency INR (₹). See docs/ECONOMICS.md."""

    price_profile_inr_per_kwh: list[tuple[int, float]] = Field(
        default_factory=lambda: [(0, 8.0), (24, 5.0), (32, 2.0), (64, 6.0), (74, 10.0)],
        description="(start_block, ₹/kWh) step profile; stylised from IEX DAM shape (C-003, C-008, FA-07)",
    )
    transmission_loss: float = Field(0.035, ge=0, le=0.2, description="TL (FA-08)")
    distribution_loss: float = Field(0.15, ge=0, le=0.4, description="DL (FA-08)")
    capex_inr: dict[str, float] = Field(
        default_factory=lambda: {"EP1": 150.0, "EP2": 1300.0, "EP3": 3800.0, "EP4": 700.0},
        description="One-time cost per participant incl. installation/onboarding (FA-01..03; EP-4 = OEM increment placeholder, Q-04)",
    )
    opex_inr_per_year: dict[str, float] = Field(
        default_factory=lambda: {"EP1": 320.0, "EP2": 270.0, "EP3": 290.0, "EP4": 220.0},
        description="Comms + platform + support per participant-year (FA-04, FA-10)",
    )
    device_life_years: float = Field(5.0, gt=0, le=20, description="Measure life (FA-13)")
    wacc: float = Field(0.10, ge=0, le=0.3, description="Discount rate (FA-11)")
    battery_price_inr_per_kwh: dict[str, float] = Field(
        default_factory=lambda: {"LEAD_ACID": 7200.0, "LFP": 25000.0},
        description="Replacement cost per nominal kWh (C-037 → ₹13,000/1.8 kWh; LFP placeholder)",
    )
    cycle_life_lead_acid: list[tuple[float, float]] = Field(
        default_factory=lambda: [(0.2, 5000.0), (0.5, 3000.0), (0.8, 1200.0)],
        description="(DoD, cycles) vendor claims (C-035, EA-07)",
    )
    cycle_life_lfp: list[tuple[float, float]] = Field(
        default_factory=lambda: [(0.2, 9000.0), (0.5, 6000.0), (0.8, 3000.0)], description="LFP placeholder (EA-07)"
    )
    cycle_life_derate: float = Field(0.6, gt=0, le=1.5, description="Heat / partial-state-of-charge derate on vendor curves")
    credit_inr_per_event: float = Field(10.0, ge=0, description="Participant flat credit (transfer, FA-09)")
    credit_inr_per_kwh: float = Field(5.0, ge=0, description="Participant per-kWh credit (transfer)")
    retail_tariff_inr_per_kwh: float = Field(
        8.0, ge=0, le=30,
        description="Household retail tariff, paid on the extra energy that refills the battery (ASSUMPTION; "
                    "the real-data settlement uses the same value)")
    voll_inr_per_kwh: float = Field(60.0, ge=0, description="Value of lost load for societal test only (ASSUMPTION)")
    critical_voll_multiplier: float = Field(3.0, ge=1, description="Extra weight on critical-load unserved energy")
    dfpo_inr_per_kw_year: float = Field(2000.0, ge=0, description="RERC ₹0.20 Cr/MW; DISCOM-side only (C-010, C-011)")
    avoided_capacity_inr_per_kw_year: float = Field(0.0, ge=0, description="Network/capacity deferral; 0 unless DISCOM data")
    stress_days_per_year: float = Field(120.0, gt=0, le=365, description="Annualisation: stress-season days per year")


class ScenarioConfig(_Strict):
    name: str = Field("custom", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_\-. ]+$")
    description: str = Field("", max_length=500)
    seed: int = Field(20261121, ge=0, le=2**32 - 1)
    season_days: int = Field(30, ge=3, le=120, description="Simulated stress-season days")
    history_days: int = Field(420, ge=150, le=800, description="Synthetic history for forecast training")
    season_start_doy: int = Field(130, ge=1, le=365, description="Day-of-year of season start (130 ≈ 10 May)")
    fleet: FleetConfig = Field(default_factory=FleetConfig)
    devices: DeviceConfig = Field(default_factory=DeviceConfig)
    grid: GridConfig = Field(default_factory=GridConfig)
    safety: SafetyPolicy = Field(default_factory=SafetyPolicy)
    dispatch: DispatchConfig = Field(default_factory=DispatchConfig)
    faults: FaultConfig = Field(default_factory=FaultConfig)
    forecast: ForecastConfig = Field(default_factory=ForecastConfig)
    economics: EconomicsConfig = Field(default_factory=EconomicsConfig)

    @model_validator(mode="after")
    def _cross_checks(self) -> ScenarioConfig:
        d = self.dispatch
        if d.window_end_block <= d.window_start_block:
            raise ValueError("dispatch.window_end_block must exceed window_start_block")
        if d.decision_block >= d.window_start_block:
            raise ValueError("dispatch.decision_block must precede the event window")
        for dt, day, _start, _n in self.faults.forced_outages:
            if dt >= self.fleet.n_transformers or day >= self.season_days:
                raise ValueError("faults.forced_outages references a DT or day outside the scenario")
        if self.faults.estop_day is not None and self.faults.estop_day >= self.season_days:
            raise ValueError("faults.estop_day outside the season")
        if self.faults.comms_outage_day is not None and self.faults.comms_outage_day >= self.season_days:
            raise ValueError("faults.comms_outage_day outside the season")
        return self

    @property
    def n_homes(self) -> int:
        return self.fleet.n_transformers * self.fleet.homes_per_transformer

    def canonical_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_record(cls, data: dict[str, Any]) -> ScenarioConfig:
        """Load a SERIALISED configuration (``model_dump``/``canonical_json`` output: a bundle's ``config``, a stored or
        archived configuration). Such a record without ``forecast.harmonic_features`` is, by the serialisation rule, a
        historical v1 configuration, so it is restored as v1, never reinterpreted as the Stage 5M default.

        A scenario SPECIFICATION for a new run (a preset, a ``--config`` file, an API request) is loaded with
        ``load_preset``/``model_validate`` instead; there a missing key means the default for new runs (v2).
        ``from_record(cfg.model_dump(mode="json")) == cfg`` for every version."""
        if not isinstance(data, dict):
            return cls.model_validate(data)
        rec = dict(data)
        rec["forecast"] = _record_forecast(rec.get("forecast", {}))
        return cls.model_validate(rec)

    def config_hash(self) -> str:
        return hashlib.sha256(self.canonical_json().encode()).hexdigest()


SCENARIO_DIR = Path(__file__).resolve().parents[3] / "scenarios"


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def list_presets(directory: Path = SCENARIO_DIR) -> list[str]:
    return sorted(p.stem for p in directory.glob("*.yaml"))


def load_preset(name: str, directory: Path = SCENARIO_DIR, overrides: dict[str, Any] | None = None) -> ScenarioConfig:
    """A preset is a scenario SPECIFICATION for a new run: without ``forecast.harmonic_features`` (no shipped preset
    names one) it runs with ``DEFAULT_HARMONIC_FEATURES``; a legacy run requests ``tod-harmonics-libm-v1`` explicitly,
    in the preset file or through ``overrides``."""
    if not name.replace("_", "").replace("-", "").isalnum():
        raise ValueError(f"invalid preset name {name!r}")
    path = (directory / f"{name}.yaml").resolve()
    if path.parent != directory.resolve() or not path.exists():
        raise FileNotFoundError(f"unknown scenario preset {name!r}; available: {list_presets(directory)}")
    raw = yaml.safe_load(path.read_text()) or {}
    raw.setdefault("name", name)
    if overrides:
        raw = deep_merge(raw, overrides)
    return ScenarioConfig.model_validate(raw)
