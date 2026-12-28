"""Shared domain types: the planner's view of each home, reason codes, plans and outcomes.

The ``Snapshot`` holds only what a real operator could know at decision time (estimates with
uncertainty), never simulator truth. Truth lives in the engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

MECH_NAMES = ("EP1", "EP2", "EP3", "EP4")
MECH_LABELS = {
    "EP1": "Behavioural request (household switches inverter input off on SMS/IVR request)",
    "EP2": "Certified smart plug on inverter input with local auto-reclose timer [experimental hypothesis; needs bench validation]",
    "EP3": "Smart plug + battery-side monitor (SOC/voltage telemetry) [experimental hypothesis; needs qualified install]",
    "EP4": "Manufacturer (OEM) flex-ready inverter via documented interface [hypothetical; no such API verified]",
}

# Closed enum of decision reason codes (DATA_AND_API_DESIGN §4), with EN/HI explanations.
REASONS: dict[str, dict[str, str]] = {
    "EXCL_NO_INVERTER": {"en": "No inverter/UPS battery in this home, so it cannot provide battery flexibility.",
                         "hi": "इस घर में इन्वर्टर/यूपीएस बैटरी नहीं है।"},
    "EXCL_NO_CONSENT": {"en": "Household has not consented to participate.",
                        "hi": "परिवार ने भागीदारी के लिए सहमति नहीं दी है।"},
    "EXCL_CRITICAL_LOAD": {"en": "Critical/medical load flagged: permanently exempt.",
                           "hi": "आवश्यक/चिकित्सा लोड: हमेशा छूट।"},
    "EXCL_DAILY_CAP": {"en": "Already called today (max 1 event per day).",
                       "hi": "आज पहले ही बुलाया गया (प्रतिदिन अधिकतम 1)।"},
    "EXCL_EVENT_BUDGET": {"en": "Weekly or annual event budget reached.",
                          "hi": "साप्ताहिक या वार्षिक सीमा पूरी हो गई।"},
    "EXCL_TELEMETRY_STALE": {"en": "No fresh telemetry / household unreachable at decision time.",
                             "hi": "निर्णय के समय संपर्क या ताज़ा डेटा उपलब्ध नहीं।"},
    "EXCL_SOC_UNCERTAIN": {"en": "Battery charge estimate too uncertain to dispatch safely.",
                           "hi": "बैटरी चार्ज का अनुमान बहुत अनिश्चित है।"},
    "EXCL_BATTERY_DEGRADED": {"en": "Estimated battery health below the minimum.",
                              "hi": "बैटरी की अनुमानित स्थिति न्यूनतम से कम है।"},
    "EXCL_ON_OUTAGE": {"en": "Home is currently without mains supply (outage).",
                       "hi": "घर में अभी बिजली कटौती है।"},
    "EXCL_RECOVERING": {"en": "Battery still recovering after a recent outage or event.",
                        "hi": "हाल की कटौती के बाद बैटरी अभी चार्ज हो रही है।"},
    "EXCL_BACKUP_FLOOR": {"en": "After the event, backup for essential load would fall below the floor.",
                          "hi": "कार्यक्रम के बाद आवश्यक लोड के लिए बैकअप न्यूनतम से कम होगा।"},
    "EXCL_SOC_FLOOR": {"en": "After the event, battery charge would fall below the minimum SOC floor.",
                       "hi": "कार्यक्रम के बाद बैटरी चार्ज न्यूनतम सीमा से कम होगा।"},
    "EXCL_DOD_CAP": {"en": "Event would exceed the maximum depth of discharge for this chemistry.",
                     "hi": "कार्यक्रम अधिकतम डिस्चार्ज सीमा से अधिक होगा।"},
    "EXCL_NEGLIGIBLE_LOAD": {"en": "Inverter-backed load too small to make a useful contribution.",
                             "hi": "इन्वर्टर पर लोड बहुत कम है।"},
    "NS_DT_NOT_STRESSED": {"en": "Eligible, but its transformer needs no relief in this window.",
                           "hi": "योग्य, पर इसके ट्रांसफार्मर को राहत की ज़रूरत नहीं।"},
    "NS_FAIRNESS_ROTATION": {"en": "Eligible, but households called less often were prioritised.",
                             "hi": "योग्य, पर कम बुलाए गए परिवारों को प्राथमिकता दी गई।"},
    "NS_TARGET_MET": {"en": "Eligible, but the transformer target was already covered.",
                      "hi": "योग्य, पर लक्ष्य पहले ही पूरा हो गया।"},
    "SEL_OK": {"en": "Selected: passed every safety check and was next in the fairness rotation.",
               "hi": "चयनित: सभी सुरक्षा जाँच पास और बारी के अनुसार अगला।"},
    "SAFETY_VETO": {"en": "Blocked by the independent safety gate (software policy check).",
                    "hi": "स्वतंत्र सुरक्षा जाँच द्वारा रोका गया।"},
    "BLOCKED_ESTOP": {"en": "Emergency stop active: no new dispatch commands are issued.",
                      "hi": "आपातकालीन रोक सक्रिय: कोई नया आदेश नहीं।"},
}

OUTCOMES = {
    "COMPLETED": "Event ran to its planned end",
    "COMMAND_NOT_DELIVERED": "Command/request not delivered (communications failure)",
    "NO_RESPONSE": "Household did not act on the request (EP-1)",
    "DEVICE_FAILED": "Device did not execute the command",
    "OUTAGE_AT_START": "Mains already out at event start: superseded by outage",
    "CANCELLED_PRESTART": "Cancelled at start: outage since decision, or telemetry shows battery not full/above reserve",
    "OUTAGE_SUPERSEDED": "Grid outage began during the event: battery returned to backup duty",
    "OPT_OUT": "Household overrode/opted out during the event",
    "RESERVE_REACHED": "Ended early: battery-side telemetry reached the reserve floor",
    "ESTOP": "Ended by operator emergency stop",
    "FORGOT_RECONNECT": "Household reconnected late after the event (EP-1)",
}


@dataclass
class Snapshot:
    """Operator-visible state per home at decision time (estimates, not truth). Arrays length H."""

    day: int
    block: int
    participant: np.ndarray
    has_inverter: np.ndarray
    medical: np.ndarray
    mechanism: np.ndarray
    lfp: np.ndarray
    telemetry_fresh: np.ndarray
    soc_est: np.ndarray
    soc_sigma: np.ndarray
    emax_est_kwh: np.ndarray
    soh_est: np.ndarray
    cutoff_frac: np.ndarray
    eta_inv: np.ndarray
    critical_kw: np.ndarray
    on_outage: np.ndarray
    recovering: np.ndarray
    events_today: np.ndarray
    events_week: np.ndarray
    events_year: np.ndarray
    events_total: np.ndarray
    last_event_day: np.ndarray
    est_backed_kw: np.ndarray     # estimated mean backed load in the window (set by the planner)
    backed_profile_kw: np.ndarray  # (H, 96) operator's backed-load profile estimate
    backed_est_mult: np.ndarray    # per-home estimation error multiplier (EP-1 uses segment averages)
    inverter_kw: np.ndarray
    dt: np.ndarray
    segment: np.ndarray


@dataclass
class HomePlan:
    h: int
    start_block: int
    end_block: int          # exclusive; per-home reclose (staggered)
    planned_kw: float
    planned_dc_kwh: float
    expected_kw: float
    reserve_kwh: float      # estimated energy that must remain (planner units)
    reserve_soc: float      # same, as estimated SOC fraction (used by EP-3/EP-4 local termination)


@dataclass
class DayPlan:
    day: int
    status: str             # EVENT | NO_EVENT | BLOCKED_ESTOP
    status_reason: str
    window: tuple[int, int] | None = None
    dt_required_kw: list[float] = field(default_factory=list)
    dt_target_kw: list[float] = field(default_factory=list)
    dt_expected_kw: list[float] = field(default_factory=list)
    selected: list[HomePlan] = field(default_factory=list)
    decisions: list[dict[str, Any]] = field(default_factory=list)
    vetoes: list[dict[str, Any]] = field(default_factory=list)
    forecast_peak_kw: list[float] = field(default_factory=list)
    shortfall_announced: bool = False
    predicted_rebound_kw: list[float] = field(default_factory=list)


def reason(code: str, observed: float | None = None, threshold: float | None = None,
           unit: str = "") -> dict[str, Any]:
    if code not in REASONS:
        raise KeyError(f"unknown reason code {code}")
    return {"code": code, "observed": None if observed is None else round(float(observed), 4),
            "threshold": None if threshold is None else round(float(threshold), 4), "unit": unit}
