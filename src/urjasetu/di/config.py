"""protocol-v5 constants (docs/phase5/05). Part A values are registered; the few details Part A left open are marked
"Part B clarification" and are recorded in 05 Part B before any development run.

HONESTY NOTES
- Every Track S world parameter is ASSUMED (05 A13). None is a measurement of any grid, utility or household.
- The 5% weekly inspection budget is ASSUMED (05 A5) and is a question for the mentor (docs/phase5/12).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

# ------------------------------------------------------------------------------------------- A2 clock and windows
MIN_PER_DAY = 1440
EV_START, EV_END = 1080, 1320            # evening window E = [18:00, 22:00) IST, minutes 1080..1319
EV_LEN = EV_END - EV_START               # 240
LATENCY_DAYS = 1                         # ASSUMED daily batch: the latest usable day is D = as_of day - 1 - L
LATENCY_SENSITIVITY = 3                  # Track P sensitivity
W7, W28, W84 = 7, 28, 84                 # windows [D-n+1, D]
R_FROM, R_TO = 83, 7                     # reference window R = [D-83, D-7]
SLY_FROM, SLY_TO = 378, 343              # s_ly window [D-378, D-343]
H_REC_SEARCH = 364                       # h_rec searched up to 364 days back; 365 if none
H_REC_NONE = 365

# ------------------------------------------------------------------------------------------- A3 minutes and days
V_IMPLAUSIBLE = 400.0                    # above: unknown, flag IMPLAUSIBLE
V_NO_SUPPLY = 131.0                      # below ("130 and less"): no supply
V_NO_SUPPLY_0V = 1.0                     # Track P sensitivity: no supply at 0 V only
V_LOW = 205.0                            # [131, 205): low voltage
BRIEF_MIN, BRIEF_MAX = 2, 15             # 1 minute is a dropout (quality only); 2-15 brief
SUSTAINED_MIN = 16
OBSERVED_MIN = 1152                      # observed day: known_min >= 80% of 1440
EV_OBSERVED_MIN = 192                    # evening-observed day: ev_known_min >= 80% of 240
EV_MEAN_V_MIN_SUPPLIED = 60
FLATLINE_RUN = 600                       # consecutive identical supplied readings

# ------------------------------------------------------------------------------------------- A4 labels
LABEL_MIN_DAYS = 5                       # of 7, evening-observed (Y) or observed (Y_all)
SEVERE_EV_MIN = 120

# ------------------------------------------------------------------------------------------- A5 decision-time sets
STALE_DAYS = 3                           # no known minute on D-2, D-1, D
INCOMPLETE_MIN_OBS = 4                   # observed days in W7
SHORT_HISTORY_MIN_EV_OBS = 42            # evening-observed days in W84
ROSTER_LOOKBACK, ROSTER_MIN = 28, 14     # of the last 28 evening-observed days (searched within W84: clarification)
Q_MIN_EV_OBS28 = 20
BUDGET_SHARE = 0.05
BUDGET_SENSITIVITIES = (0.025, 0.10)
EXCLUSION_CODES = ("STALE", "INCOMPLETE", "SHORT_HISTORY", "MAPPING_UNCERTAIN", "ROSTER_PATTERN")

# ------------------------------------------------------------------------------------------- A6 features
G_STRESSED_HOURS = 2                     # a stressed evening has at least 2 of its 4 hours stressed
G_MIN_DAYS = 10
SLY_MIN_EV_OBS = 14
H_E = ("h_ev7", "h_ev28", "h_ev84", "h_all7", "h_all28", "h_all84", "h_evmin84", "lh_rec")
H_Q = ("h_ev84", "h_all7", "h_all28", "h_all84", "h_evmin84", "lh_rec")   # h_ev7 and h_ev28 are 0 in Q_w
V_FEATURES = ("v_low7", "v_low_d", "v_drop", "v_brief7", "v_brief_d")
G_FEATURES = ("g_stress7", "g_expo84", "g_int")
S_FEATURES = ("s_ly",)
Q_FEATURES = ("cov7", "stale_days", "ev_cov84")                          # display and exclusion only

# ------------------------------------------------------------------------------------------- A7 fitted methods
LR_PARAMS: dict[str, Any] = {"penalty": "l2", "C": 1.0, "solver": "lbfgs", "max_iter": 2000}
WINSOR_PCT = (0.5, 99.5)
H_STAR_CANDIDATES = {"new": ("H84", "Hall28", "Hrec", "H-LR"), "full": ("H7", "H28", "H84", "Hrec", "H-LR")}

# ------------------------------------------------------------------------------------------- A8 abstention
BAND_REFITS = 50
S5_NULL_PERMUTATIONS = 20                # erratum E2 (05 Part B): descriptive no-label null for S-5
BAND_PCT = (10.0, 90.0)
WIDE_BAND = 0.25
TRAIL_WEEKS = 13
LABEL_KNOWN_LAG_WEEKS = 2                # for week w, labels up to week w-2 are known
SUGGESTED_INSPECTION = ("PROPOSED: check the LT supply serving the premises, including the DT loading, LT fuses and "
                        "joints, and voltage at the DT and the premises")
REASON_OF_FEATURE = {"h_ev7": "EVENING_HISTORY", "h_ev28": "EVENING_HISTORY", "h_ev84": "EVENING_HISTORY",
                     "h_evmin84": "EVENING_HISTORY", "lh_rec": "EVENING_HISTORY", "h_all7": "ALLHOURS_EVENTS",
                     "h_all28": "ALLHOURS_EVENTS", "h_all84": "ALLHOURS_EVENTS", "v_low7": "LOW_VOLTAGE",
                     "v_low_d": "LOW_VOLTAGE", "v_drop": "VOLTAGE_SAG", "v_brief7": "BRIEF_INTERRUPTIONS",
                     "v_brief_d": "BRIEF_INTERRUPTIONS", "g_stress7": "GAP_EXPOSURE", "g_expo84": "GAP_EXPOSURE",
                     "g_int": "GAP_EXPOSURE", "s_ly": "SEASONAL"}
NO_DOMINANT_FACTOR = "NO_DOMINANT_FACTOR"   # a pick with no positive term (clarification)

# ------------------------------------------------------------------------------------------- A9-A10 statistics
LEAD_OK_HOURS = 48.0
SUBGROUP_MIN_POSITIVES = 30
BOOT_B = 2000
CI_PCT = (2.5, 97.5)
TAU_P = 0.05
# A14 gates
TAU_S1, TAU_S2A, MARGIN_S2B, TAU_S3, TAU_S5 = 0.05, 0.05, 0.02, 0.03, 0.03
S4_SLOPE = (0.8, 1.25)
MARGIN_P3 = 0.05

# ------------------------------------------------------------------------------------------- A11 splits
SYN_LOCATIONS = 160
SYN_DAYS = 728
SYN_TRAIN = tuple(range(13, 56))
SYN_INNER = tuple(range(46, 56))
SYN_UNUSED = tuple(range(56, 60))
SYN_EVAL = tuple(range(60, 104))
GROUP_B_BYTE = 77                        # group B: first SHA-256 byte of the location key below 77 (about 30%)
P_DATA_END = "2019-06-30"
P_DEV_FIRST, P_DEV_LAST = "2015-01-19", "2017-12-18"
P_INNER_FIRST = "2017-06-26"
P_UNUSED = ("2017-12-25",)
P_HOLD_FIRST, P_HOLD_LAST = "2018-01-01", "2019-06-24"
P_MIN_HOLDOUT_POSITIVES = 30
EXCLUDED_FROM = "2019-07-01"             # the July-December 2019 file (corrupted Hour column) is left out

# ------------------------------------------------------------------------------------------- A13 Track S worlds
P_URBAN, P_MH, P_DOMESTIC, P_MAPPING_LOW = 0.6, 0.4, 0.8, 0.1
REGISTERED_BASE_HAZARD_MEDIAN = {"urban": 0.025, "rural": 0.07}   # 05 A13 as registered
# Calibrated (05 A13, recorded in Part B): the registered medians gave a quiet-set share of 0.280 (target
# 0.35-0.70) on seeds 970001-970010; the registered search chose x0.7 (run 20261223T174450Z-94af938d).
BASE_HAZARD_MEDIAN = {"urban": 0.0175, "rural": 0.049}
BASE_HAZARD_SIGMA, BASE_HAZARD_CAP = 0.9, 0.5
SEASON_FACTOR = {5: 1.6, 6: 1.6, 7: 1.6, 8: 1.6, 3: 1.3, 4: 1.3}       # other months x1
SYN_YEAR = 364
OTHER_HOURS_FACTOR = 5.0
ROSTER_SHARE_RURAL, ROSTER_P, ROSTER_START, ROSTER_DUR = 0.3, 0.6, 1140, (60, 120)
BRIEF_RATE = {"urban": 0.2, "rural": 0.5}
V0 = {"urban": (228.0, 5.0), "rural": (214.0, 8.0)}
V_DAY_SD, V_MINUTE_SD, V_LOW_EDGE = 3.0, 7.0, 204.5
OFFLINE_START_P, OFFLINE_DAYS = 1 / 150, (1, 15)
PARTIAL_P, PARTIAL_COVER = 0.04, (0.40, 0.95)
RETIRE_SHARE, RETIRE_DAYS = 0.10, (365, 728)
EXTRA_LATENCY_P, EXTRA_LATENCY_DAYS = 0.08, (1, 4)
EPISODE_RATE, PRECURSOR_DAYS, FAULT_DAYS, FAULT_MULT = 1 / 250, (7, 21), (14, 35), (4.0, 10.0)
SAG = {"I": (8.0, 18.0), "N": (8.0, 18.0), "G": (8.0, 18.0), "IW": (2.0, 6.0)}
BRIEF_RAMP = {"I": 2.0, "N": 2.0, "G": 2.0, "IW": 0.5}   # precursor brief rate x (1 + ramp x progress)
STRESS_PHI, STRESS_SD = 0.92, 0.39
GAP_EXPOSED_SHARE, GAP_MULT = 0.4, 2.5
WORLD_TYPES = ("I", "N", "G", "IW")
CALIBRATION_TARGETS = {"q_share": (0.35, 0.70), "prev_q": (0.04, 0.20), "prev_e": (0.15, 0.55)}
# Part B clarifications (details Part A did not fix), set before any development run:
STRESS_MU = {3: 0.0, 4: 0.0, 9: 0.0}     # mu(month); -1.0 in every other month
STRESS_MU_OTHER = -1.0
STRESSED_EVENING_SHARE = 0.5             # Track S: a stressed evening has s >= 0.5 (two of four hours)
EVENT_DURATION = (16, 44.0)              # sustained interruption: 16 + Exponential(mean 44) minutes
FAULT_BRIEF = {"I": 3.0, "N": 3.0, "G": 3.0, "IW": 1.5}  # the precursor's final value, held in the fault phase


def config_record() -> dict[str, Any]:
    """Every upper-case constant in this module, JSON-able."""
    out: dict[str, Any] = {}
    for k, v in sorted(globals().items()):
        if k.isupper() and not k.startswith("_"):
            out[k] = {str(a): b for a, b in v.items()} if isinstance(v, dict) else v
    return out


def config_hash() -> str:
    body = json.dumps(config_record(), sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(body.encode()).hexdigest()[:16]
