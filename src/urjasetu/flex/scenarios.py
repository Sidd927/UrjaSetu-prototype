"""Named scenarios (docs/prototype/03 §4). Each is the canonical scenario plus explicit overrides."""

from __future__ import annotations

from typing import Any

from .config import FlexScenario, scenario_with

CANONICAL = FlexScenario(name="S0_canonical", description="Context calibrated to MSLDC Sep-2026; quota allocation; "
                         "40% of inverter homes enrolled (programme-maturity assumption)")

_OVERRIDES: dict[str, tuple[str, dict[str, Any]]] = {
    "S1_today_fleet": ("5% of inverter homes enrolled (today's connected share)", {"fleet": {"enrolled_share": 0.05}}),
    "S2_roster_no_credit": ("Fixed-roster shedding: the group's own demand does not change how long it is shed",
                            {"feeder": {"allocation": "roster"}}),
    "S3_night_fault_stress": ("Night (22:00-06:00) fault outages x3 and twice as long",
                              {"feeder": {"night_fault_multiplier": 3.0, "night_fault_duration_multiplier": 2.0}}),
    "S4_cloudy_monsoon": ("Low, erratic solar and larger day-ahead forecast error",
                          {"context": {"solar_clear_mean": 0.45, "solar_clear_sd": 0.25, "forecast_clear_sd": 0.25,
                                       "forecast_unavail_sd": 0.03}}),
    "S5_weak_dt_midday": ("63 kVA transformers and 1.5x charger current (midday window-charging stress)",
                          {"feeder": {"transformer_rating_kva": 63.0}, "fleet": {"charger_multiplier": 1.5}}),
    "S6_comms_degraded": ("30% stale telemetry, 85% daily reachability and a 6-hour evening programme comms outage",
                          {"fleet": {"stale_block_prob": 0.30, "comm_availability": 0.85},
                           "policy": {"comms_outage_day": 12, "comms_outage_blocks": (68, 92)}}),
}

DOSE_SHARES = (0.05, 0.10, 0.20, 0.40, 0.60, 0.80, 1.00)

SENSITIVITIES: dict[str, dict[str, Any]] = {
    "exposure_0.05": {"context": {"exposure_share": 0.05}},
    "exposure_0.30": {"context": {"exposure_share": 0.30}},
    "ownership_low": {"fleet": {"inverter_ownership": (0.05, 0.15, 0.40)}},
    "ownership_high": {"fleet": {"inverter_ownership": (0.20, 0.50, 0.80)}},
    "readiness_2h": {"policy": {"readiness_hours": 2.0}},
    "readiness_6h": {"policy": {"readiness_hours": 6.0}},
    "charger_x1.5": {"fleet": {"charger_multiplier": 1.5}},
    "curtail_fraction_0.6": {"context": {"curtail_fraction": 0.6}},
    "curtail_fraction_1.0": {"context": {"curtail_fraction": 1.0}},
    # Added before any holdout run (amendment A-1, docs/prototype/03 §9):
    "advisory_compliance_0.10": {"policy": {"advisory_compliance": 0.10, "critical_first_compliance": 0.15}},
    "no_cold_load_pickup": {"feeder": {"cold_load_factor": 1.0}},
    "no_neutral_deferral": {"policy": {"defer_in_neutral": False}},
}


def named(name: str) -> FlexScenario:
    if name in ("S0", "S0_canonical", "canonical"):
        return CANONICAL
    for key, (desc, ov) in _OVERRIDES.items():
        if name in (key, key.split("_")[0]):
            return scenario_with(CANONICAL, {**ov, "name": key, "description": desc})
    if name.startswith("dose_"):
        share = float(name.split("_", 1)[1])
        return scenario_with(CANONICAL, {"fleet": {"enrolled_share": share}, "name": name,
                                         "description": f"enrolled share {share:.0%} of inverter homes"})
    if name.startswith("sens_") and name[5:] in SENSITIVITIES:
        return scenario_with(CANONICAL, {**SENSITIVITIES[name[5:]], "name": name,
                                         "description": f"one-at-a-time sensitivity: {name[5:]}"})
    raise KeyError(f"unknown scenario {name!r}")


def all_names() -> list[str]:
    return (["S0_canonical", *_OVERRIDES] + [f"dose_{s:.2f}" for s in DOSE_SHARES]
            + [f"sens_{k}" for k in SENSITIVITIES])
