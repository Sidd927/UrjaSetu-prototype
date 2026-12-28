"""protocol-v2 scenario suite (docs/prototype/03 Part II §B5; mission §7.5). Each scenario is the canonical
scenario plus explicit overrides. Scenario physics (e.g. DT ratings that make a DT genuinely overloaded) were chosen
from *baseline* loading only, never from an arm's effect."""

from __future__ import annotations

from typing import Any

from .config import Flex2Scenario, scenario2_with

CANONICAL2 = Flex2Scenario(
    name="V0_canonical_fixed_roster",
    description="Calibrated v2 system context; 4 DTs x 100 homes at 100 kVA; fixed-roster (exogenous) shedding; "
                "advisory-v2 central assumptions (30% compliance among homes that understand the message)")

_STRESS = {"feeder": {"transformer_rating_kva": 63.0, "night_fault_multiplier": 3.0,
                      "night_fault_duration_multiplier": 2.0},
           "fleet": {"soh_mean": 0.60}, "advisory": {"compliance": 0.15},
           "context": {"forecast_clear_sd": 0.25, "forecast_unavail_sd": 0.03}}

SUITE: dict[str, tuple[str, dict[str, Any]]] = {
    "V1_quota_credit_hypothetical": (
        "Arm D context: SLDC curtailment allocated by the v1 quota-credit rule (HYPOTHETICAL; not in Circular 56)",
        {"regime": {"mode": "quota_credit"}}),
    "V2_dcl_slots_G1": (
        "Fixed Circular-56 G1 clock slots (G1-A 02:30-04:30 + 18:45-21:00; G1-B 04:30-06:30 + 21:45-24:00) on "
        "every curtailment day", {"regime": {"mode": "dcl_slots", "dcl_group": "G1"}}),
    "V3_no_event_control": (
        "Normal days / no-event control: no system deficit, no faults, no shedding, adequately rated DTs",
        {"context": {"firm_pu": 1.40}, "feeder": {"fault_rate_per_dt_day": 0.0}, "regime": {"mode": "none"}}),
    "V4_midday_surplus": (
        "High renewable surplus: strong clear-sky solar (midday surplus / curtailment proxy)",
        {"context": {"solar_peak_pu": 0.30, "solar_clear_mean": 0.90, "solar_clear_sd": 0.08}}),
    "V5_steep_evening_ramp": (
        "Steep evening renewable drop and high demand: little wind, higher thermal unavailability",
        {"context": {"wind_mean_pu": 0.015, "unavail_mean_pu": 0.17}}),
    "V6_local_overload_no_deficit": (
        "Local DT overload without system deficit: 70 kVA DTs (about 2 protection trips per DT-month in the baseline), "
        "no system shortfall, no utility shedding",
        {"context": {"firm_pu": 1.40}, "feeder": {"transformer_rating_kva": 70.0}, "regime": {"mode": "none"}}),
    "V7_deficit_no_local_overload": (
        "System deficit under the fixed roster with generously rated 160 kVA DTs (no local constraint)",
        {"feeder": {"transformer_rating_kva": 160.0}}),
    "V8_weak_dt_fixed_roster": (
        "Weak 63 kVA DTs under the fixed roster (system and local stress together)",
        {"feeder": {"transformer_rating_kva": 63.0}}),
    "V9_low_inverter": ("Low inverter penetration (5/15/40% by segment)",
                        {"fleet": {"inverter_ownership": (0.05, 0.15, 0.40)}}),
    "V10_high_inverter": ("High inverter penetration (20/50/80% by segment)",
                          {"fleet": {"inverter_ownership": (0.20, 0.50, 0.80)}}),
    "V11_low_compliance": ("Low compliance: 10% of homes that understand the message act",
                           {"advisory": {"compliance": 0.10}}),
    "V12_failed_delivery": ("Message delivery failure: SMS 50% delivered, IVR 35% answered",
                            {"advisory": {"p_sms_delivered": 0.50, "p_ivr_answered": 0.35}}),
    "V13_delayed_response": ("Delayed response: up to 2 h after the window opens",
                             {"advisory": {"delay_probs": (0.10, 0.10, 0.15, 0.15, 0.15, 0.10, 0.10, 0.10, 0.05)}}),
    "V14_high_optout": ("High opt-out: 5% after any message plus 3% per message in the last 7 days",
                        {"advisory": {"optout_base": 0.05, "optout_per_recent": 0.03}}),
    "V15_medical_heavy": ("Critical / medical exemption: 10% of homes never asked to curtail",
                          {"fleet": {"medical_share": 0.10}}),
    "V16_night_fault_stress": ("Night faults x3 and twice as long (fault during a charging deferral)",
                               {"feeder": {"night_fault_multiplier": 3.0, "night_fault_duration_multiplier": 2.0}}),
    "V17_poor_battery_health": ("Poor / unknown battery health: true SOH 0.55 +/- 0.15",
                                {"fleet": {"soh_mean": 0.55, "soh_sd": 0.15}}),
    "V18_low_soc_slow_recharge": ("Batteries often low: 40% charger current and twice the fault rate",
                                  {"fleet": {"charger_multiplier": 0.4}, "feeder": {"fault_rate_per_dt_day": 0.20}}),
    "V19_repeated_events_fatigue": (
        "Frequent alerts and fatigue: lower trigger, caps 6/week and 20/month, fatigue 0.80 per recent message",
        {"advisory": {"system_trigger_ratio": 0.25, "cap_per_week": 6, "cap_per_month": 20,
                      "fatigue_per_recent_message": 0.80}}),
    "V20_solar_window_peak": (
        "Solar-window charging creating a midday local peak: 63 kVA DTs, 1.5x charger current (arm F stress)",
        {"feeder": {"transformer_rating_kva": 63.0}, "fleet": {"charger_multiplier": 1.5}}),
    "V21_forecast_miss": (
        "Forecast miss and incorrect alerts: large day-ahead solar, unavailability and DT-load errors",
        {"context": {"forecast_clear_sd": 0.25, "forecast_unavail_sd": 0.03}, "advisory": {"dt_forecast_sd": 0.25}}),
    "V22_comms_outage": (
        "Communications outage: message gateway down on 5 days; 6-hour evening programme comms outage for arm F",
        {"advisory": {"gateway_outage_days": (3, 8, 12, 17, 22)},
         "policy": {"comms_outage_day": 12, "comms_outage_blocks": (68, 92)}}),
    "V23_combined_stress": ("Combined stress: 63 kVA DTs, night faults x3, SOH 0.60, 15% compliance, forecast error",
                            _STRESS),
    "V24_severe_adverse": (
        "Severe adverse: 70 kVA DTs under the fixed roster, 50% compliance, 80% of curtailed energy rebounding "
        "within 1 h, long delays",
        {"feeder": {"transformer_rating_kva": 70.0},
         "advisory": {"compliance": 0.50, "rebound_share": 0.80, "rebound_blocks": 4,
                      "delay_probs": (0.2, 0.2, 0.2, 0.2, 0.2)}}),
}

COMPLIANCE_LEVELS = (0.0, 0.10, 0.20, 0.30, 0.50, 0.70, 1.00)

SENSITIVITIES2: dict[str, dict[str, Any]] = {
    "reach_low": {"advisory": {"sms_share": (0.35, 0.50, 0.60), "ivr_share": (0.15, 0.10, 0.05)}},
    "reach_high": {"advisory": {"sms_share": (0.70, 0.85, 0.90), "ivr_share": (0.20, 0.10, 0.05)}},
    "action_small": {"advisory": {"action_fraction_min": 0.02, "action_fraction_max": 0.15}},
    "action_large": {"advisory": {"action_fraction_min": 0.15, "action_fraction_max": 0.50}},
    "rebound_none": {"advisory": {"rebound_share": 0.0}},
    "rebound_high": {"advisory": {"rebound_share": 0.60}},
    "propensity_independent": {"advisory": {"propensity_correlation": 0.0}},
    "propensity_persistent": {"advisory": {"propensity_correlation": 0.9}},
    "habit_none": {"advisory": {"habit_critical_first_share": 0.0}},
    "habit_common": {"advisory": {"habit_critical_first_share": 0.40}},
    "exposure_0.05": {"context": {"exposure_share": 0.05}},
    "exposure_0.30": {"context": {"exposure_share": 0.30}},
    "no_local_trigger": {"advisory": {"local_trigger": False}},
}

PRIMARY_ARMS2 = ("baseline", "forecast_only", "curtail", "backup", "combined", "coordinated")
ADVISORY_ONLY_ARMS = ("baseline", "forecast_only", "curtail", "backup", "combined")


def named2(name: str) -> Flex2Scenario:
    if name in ("V0", "V0_canonical_fixed_roster", "canonical"):
        return CANONICAL2
    for key, (desc, ov) in SUITE.items():
        if name in (key, key.split("_")[0]):
            return scenario2_with(CANONICAL2, {**ov, "name": key, "description": desc})
    if name.startswith("comp_local_"):
        c = float(name.rsplit("_", 1)[1])
        base = named2("V6_local_overload_no_deficit")
        return scenario2_with(base, {"advisory": {"compliance": c}, "name": name,
                                     "description": f"V6 local overload at compliance {c:.0%}"})
    if name.startswith("comp_"):
        c = float(name.split("_", 1)[1])
        return scenario2_with(CANONICAL2, {"advisory": {"compliance": c}, "name": name,
                                           "description": f"canonical fixed roster at compliance {c:.0%}"})
    if name.startswith("sens_") and name[5:] in SENSITIVITIES2:
        return scenario2_with(CANONICAL2, {**SENSITIVITIES2[name[5:]], "name": name,
                                           "description": f"one-at-a-time sensitivity: {name[5:]}"})
    raise KeyError(f"unknown scenario {name!r}")


def all_names2() -> list[str]:
    return (["V0_canonical_fixed_roster", *SUITE] + [f"comp_{c:.2f}" for c in COMPLIANCE_LEVELS]
            + [f"comp_local_{c:.2f}" for c in COMPLIANCE_LEVELS] + [f"sens_{k}" for k in SENSITIVITIES2])
