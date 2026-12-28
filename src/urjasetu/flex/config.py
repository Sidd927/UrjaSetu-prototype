"""Scenario configuration for the flex lab. Every parameter states its evidence class in its description:
SOURCED (with the claim id of docs/research/06 or docs/prototype/06), CALIBRATED (fitted to a published summary
statistic), ASSUMPTION (planning value) or POLICY (a design choice of the coordination rules)."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

BLOCKS_PER_DAY = 96
DT_H = 0.25
SEGMENTS = ("LOW", "MIDDLE", "HIGHER")
ARMS = ("baseline", "stagger", "solar_window", "coordinated", "advisory", "hybrid", "substitution")
Arm = Literal["baseline", "stagger", "solar_window", "coordinated", "advisory", "hybrid", "substitution"]

# Approximate hourly shape of Maharashtra state demand, September 2026, read from MSLDC System Overview Report
# Fig. 2.2 (average hourly state demand, Sep 2026). Digitised by eye: +/- ~0.5 GW per point. Normalised to mean 1.
_MH_SEP26_DEMAND_GW = (25.0, 24.8, 24.5, 24.4, 24.6, 25.3, 26.3, 26.6, 26.6, 27.8, 27.8, 27.4,
                       26.9, 26.5, 27.3, 28.3, 27.8, 26.6, 26.9, 27.2, 26.3, 26.0, 25.9, 25.4)
_MEAN = sum(_MH_SEP26_DEMAND_GW) / 24
MH_SEP26_DEMAND_SHAPE = tuple(round(x / _MEAN, 4) for x in _MH_SEP26_DEMAND_GW)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ContextConfig(_Strict):
    """System (DISCOM/state) context, in per-unit of the DISCOM's mean demand. CALIBRATED synthetic model."""

    demand_shape: tuple[float, ...] = Field(MH_SEP26_DEMAND_SHAPE, min_length=24, max_length=24,
                                            description="Hourly demand shape (SOURCED-approx: MSLDC Sep-2026 Fig 2.2)")
    demand_day_sd: float = Field(0.015, ge=0, le=0.2, description="Day-to-day demand variation, sd (CALIBRATED with unavail/wind sd: 64% short)")
    solar_peak_pu: float = Field(0.21, ge=0, le=1.0,
                                 description="Clear-sky solar at noon / mean demand (SOURCED: 5,643 MW max / 26,383 MW avg)")
    solar_clear_mean: float = Field(0.80, gt=0, le=1.0,
                                    description="Mean daily clearness (CALIBRATED: month solar energy 944 MU)")
    solar_clear_sd: float = Field(0.16, ge=0, le=0.5, description="Daily clearness sd (ASSUMPTION)")
    wind_mean_pu: float = Field(0.036, ge=0, le=0.5, description="Mean wind / mean demand (SOURCED: 689 MU in Sep 2026)")
    wind_day_sd: float = Field(0.45, ge=0, le=2, description="Daily wind log-sd (CALIBRATED; max 3,233, min 70 MW)")
    firm_pu: float = Field(1.119, gt=0, le=2, description="Firm + contracted non-RE supply before outages (CALIBRATED: Table 3.8)")
    unavail_mean_pu: float = Field(0.15, ge=0, le=0.5,
                                   description="Mean non-solar thermal unavailability (CALIBRATED; MSLDC 4,074 MW ~ 15%)")
    unavail_sd_pu: float = Field(0.015, ge=0, le=0.3, description="Daily sd of unavailability (CALIBRATED)")
    night_firm_offset_pu: float = Field(-0.0325, ge=-0.5, le=0.5,
                                        description="Firm supply offset 00:00-06:15 (CALIBRATED: Table 3.5 night share)")
    solar_hour_market_pu: float = Field(0.05, ge=0, le=0.5,
                                        description="Extra exchange supply at solar noon (ASSUMPTION; R-E-003 midday surplus)")
    must_run_share: float = Field(0.80, gt=0, le=1, description="Thermal must-run share in solar hours (ASSUMPTION)")
    surplus_absorb_pu: float = Field(0.032, ge=0, le=1,
                                     description="Midday surplus absorbable before solar curtailment (CALIBRATED: 4 of 30 days)")
    curtail_trigger_pu: float = Field(0.011, ge=0, le=0.5,
                                      description="Deficit above which SLDC curtailment is instructed (CALIBRATED: 17 of 30 days)")
    curtail_fraction: float = Field(0.89, ge=0, le=1.5,
                                    description="Share of the deficit curtailed when instructed (CALIBRATED: 43.4 MU; rest = overdrawal)")
    exposure_share: float = Field(0.15, gt=0, le=1,
                                  description="Share of DISCOM load in the rotational-curtailment pool (ASSUMPTION)")
    forecast_clear_sd: float = Field(0.10, ge=0, le=1, description="Day-ahead clearness forecast error sd (ASSUMPTION)")
    forecast_unavail_sd: float = Field(0.015, ge=0, le=0.3, description="Day-ahead unavailability forecast error sd (ASSUMPTION)")
    risk_margin_pu: float = Field(0.012, ge=0, le=0.2,
                                  description="Forecast margin: a block is 'gap-risk' if forecast deficit > -margin (POLICY)")
    preferred_min_solar_share: float = Field(0.09, ge=0, le=1,
                                             description="Forecast solar share of demand for the 'solar window' (POLICY)")


class FeederConfig(_Strict):
    n_transformers: int = Field(4, ge=1, le=12, description="Shedding units (DTs) in the curtailment-pool scale model")
    homes_per_transformer: int = Field(100, ge=10, le=400, description="Homes per DT (ASSUMPTION)")
    transformer_rating_kva: float = Field(100.0, gt=0, description="DT rating, kVA (ASSUMPTION)")
    power_factor: float = Field(0.9, gt=0, le=1, description="Load power factor (ASSUMPTION)")
    non_residential_kw: float = Field(4.0, ge=0, description="Small shops/streetlights per DT, kW (ASSUMPTION)")
    overload_trip_ratio: float = Field(1.50, gt=1, description="Instantaneous trip x rating (ASSUMPTION; as lab)")
    sustained_overload_ratio: float = Field(1.25, gt=1, description="Sustained trip threshold x rating (ASSUMPTION)")
    sustained_overload_blocks: int = Field(4, ge=1, description="Blocks above sustained threshold before trip")
    trip_restore_blocks: int = Field(4, ge=1, description="Blocks a tripped DT stays out")
    fault_rate_per_dt_day: float = Field(0.10, ge=0, le=3, description="Random fault outages per DT-day (ASSUMPTION)")
    fault_mean_blocks: float = Field(4.0, gt=0, le=48, description="Mean fault duration, blocks (ASSUMPTION)")
    night_fault_multiplier: float = Field(1.0, ge=0, le=5, description="Fault-rate multiplier 22:00-06:00 (scenario)")
    night_fault_duration_multiplier: float = Field(1.0, ge=0.1, le=10, description="Night fault duration multiplier")
    allocation: Literal["quota", "roster"] = Field(
        "quota", description="quota: group demand reduction counts against its curtailment quota; roster: it does not (ASSUMPTION)")
    loss_at_rated_share: float = Field(0.055, ge=0, le=0.3,
                                       description="DT load loss + LT line loss at rated kW, share of kW (ASSUMPTION)")
    dt_no_load_kw: float = Field(0.26, ge=0, le=5, description="DT core loss while energised, kW (ASSUMPTION)")
    cold_load_factor: float = Field(1.15, ge=1, le=2,
                                    description="Household load multiplier in the first block after a >=30 min outage (ASSUMPTION; cold-load pickup)")
    cold_load_blocks: int = Field(4, ge=1, le=16, description="Blocks over which cold-load pickup decays to 1 (ASSUMPTION)")


class FleetConfig(_Strict):
    segment_mix: tuple[float, float, float] = Field((0.50, 0.35, 0.15), description="LOW/MIDDLE/HIGHER (ASSUMPTION)")
    inverter_ownership: tuple[float, float, float] = Field(
        (0.10, 0.30, 0.60), description="Inverter ownership by segment (ASSUMPTION; MH rural <5% R-D-004, urban unknown)")
    enrolled_share: float = Field(0.40, ge=0, le=1,
                                  description="Share of inverter homes enrolled with a commandable (OEM-connected) inverter (ASSUMPTION; KT-1/KT-3)")
    reachable_share: float = Field(0.85, ge=0, le=1, description="Homes reachable by SMS/IVR for advisory (ASSUMPTION)")
    medical_share: float = Field(0.02, ge=0, le=1, description="Medical/critical exemption, never deferred (POLICY)")
    lfp_share: float = Field(0.10, ge=0, le=1, description="LFP share among inverter homes (ASSUMPTION)")
    soh_mean: float = Field(0.80, gt=0, le=1, description="True battery state of health mean (ASSUMPTION; as lab)")
    soh_sd: float = Field(0.12, ge=0, le=0.5, description="SOH sd (ASSUMPTION)")
    charger_multiplier: float = Field(1.0, gt=0, le=3, description="Charger current multiplier (scenario)")
    soc_sigma: float = Field(0.06, ge=0, le=0.5, description="Reported-SOC error sd for connected devices (ASSUMPTION; R-B-007)")
    comm_availability: float = Field(0.97, ge=0, le=1, description="P(device reachable on a day) (ASSUMPTION)")
    stale_block_prob: float = Field(0.02, ge=0, le=1, description="P(telemetry stale in a block) (ASSUMPTION)")
    override_prob_per_day: float = Field(0.03, ge=0, le=1, description="P(household overrides deferral on a day) (ASSUMPTION)")


class PolicyConfig(_Strict):
    readiness_hours: float = Field(3.0, ge=0.5, le=12, description="Backup hours kept charged before any deferral (POLICY)")
    readiness_margin: float = Field(1.25, ge=1, le=3, description="Multiplier on the backed-load estimate (POLICY)")
    readiness_min_soc: float = Field(0.40, ge=0.1, le=1, description="Never defer below this SOC (POLICY)")
    assumed_soh: float = Field(0.65, gt=0, le=1, description="SOH used for readiness when the device does not report it (POLICY)")
    confidence_z: float = Field(1.645, ge=0, le=4, description="Lower-confidence multiplier on reported SOC (POLICY)")
    max_soc_sigma: float = Field(0.15, gt=0, le=1, description="Fail safe if reported SOC sd exceeds this (POLICY)")
    defer_in_neutral: bool = Field(True, description="Also defer in neutral blocks when a solar window is reachable within the limit (POLICY)")
    max_deferral_hours: float = Field(18.0, ge=1, le=36, description="Longest a deferral may last (POLICY)")
    dt_headroom: float = Field(0.85, gt=0, le=1.5, description="Window charging keeps DT load <= this x rating (POLICY)")
    stagger_max_blocks: int = Field(6, ge=1, le=24, description="Max randomised restart delay after restoration (POLICY)")
    stagger_ramp_blocks: int = Field(4, ge=0, le=24, description="Blocks at reduced charge rate after restart (POLICY)")
    stagger_ramp_fraction: float = Field(0.5, gt=0, le=1, description="Charge-rate fraction during the ramp (POLICY)")
    advisory_compliance: float = Field(0.30, ge=0, le=1, description="Share of reached homes acting on an SMS/IVR request (ASSUMPTION)")
    advisory_reduction: float = Field(0.15, ge=0, le=1, description="Cut in discretionary load by compliant homes (ASSUMPTION)")
    advisory_start_hour: float = Field(18.0, ge=0, le=24, description="Evening request window start (POLICY)")
    advisory_end_hour: float = Field(23.0, ge=0, le=24, description="Evening request window end (POLICY)")
    critical_first_compliance: float = Field(0.40, ge=0, le=1,
                                             description="Inverter homes limiting battery use to critical load during cuts after advice (ASSUMPTION)")
    substitution_floor_soc: float = Field(0.85, ge=0.3, le=1, description="Comparator: min SOC to substitute (POLICY)")
    substitution_stop_soc: float = Field(0.60, ge=0.2, le=1, description="Comparator: stop at this SOC (POLICY)")
    substitution_blocks: int = Field(4, ge=1, le=8, description="Comparator: blocks of substitution at the gap peak")
    estop_day: int | None = Field(None, description="Operator e-stop day (fault-injection scenarios)")
    estop_block: int = Field(0, ge=0, lt=BLOCKS_PER_DAY)
    comms_outage_day: int | None = Field(None, description="Day of a programme-wide comms outage (scenario)")
    comms_outage_blocks: tuple[int, int] = Field((0, 0), description="[start, end) blocks of the comms outage")


class FlexScenario(_Strict):
    name: str = "canonical"
    description: str = ""
    seed: int = 910001
    season_days: int = Field(30, ge=2, le=120)
    history_days: int = Field(14, ge=7, le=60)
    context: ContextConfig = ContextConfig()
    feeder: FeederConfig = FeederConfig()
    fleet: FleetConfig = FleetConfig()
    policy: PolicyConfig = PolicyConfig()

    def with_seed(self, seed: int) -> FlexScenario:
        return self.model_copy(update={"seed": int(seed)})

    def config_hash(self) -> str:
        body = self.model_dump(mode="json", exclude={"seed", "name", "description"})
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]


def deep_update(base: dict[str, Any], upd: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in upd.items():
        out[k] = deep_update(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def scenario_with(base: FlexScenario, overrides: dict[str, Any]) -> FlexScenario:
    """Validated copy of ``base`` with nested overrides (unknown keys are rejected)."""
    return FlexScenario.model_validate(deep_update(base.model_dump(mode="python"), overrides))
