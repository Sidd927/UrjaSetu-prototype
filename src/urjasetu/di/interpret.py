"""di-5.0.1: what each Track S x Track P outcome means (docs/phase5/05 Part C, amendment A15b; owner action P5-17).

05 A15 covered four cases: Track S holds with P-1 PASS, P-1 FAIL, or P-1 not run, and S-2 fails. The Track S
holdout gave a fifth that A15 did not cover: the Track S verdict is "Not shown" (S-1 INCONCLUSIVE, S-3a FAIL,
S-5 FAIL) while S-2a and S-2b PASS. This module registers, before any ESMI file is opened, one outcome for every
combination of

- the Track S state (from the published holdout gates; ``track_s_state``),
- the Track P state (data access, audit, quality gate and run; ``track_p_state``),
- and, for a completed run, the P-1, P-2 and P-3 verdicts.

``decide`` is total: it returns an ``Outcome`` for every valid combination and raises ``ValueError`` for an
invalid one (for example gate verdicts without a run). Tests enumerate every combination. The A14 Track P verdict
is unchanged and is reported as computed; this table only says what it means for the product and what may be
claimed.

The audit quality gate (``quality_gate``) is new in di-5.0.1. Every threshold is ASSUMED (a registered engineering
choice, not derived from data) and was fixed before any ESMI file was available to this repository. It uses only
label-free counts, except the event-identifiability check, which looks at development-period days only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from itertools import product
from typing import Any

VERDICTS = ("PASS", "FAIL", "INCONCLUSIVE")
S_GATES = ("S-1", "S-2a", "S-2b", "S-3a", "S-3b", "S-4", "S-5", "S-6")


class TrackS(str, Enum):
    HOLDS = "HOLDS"                              # S-1, S-2a, S-2b, S-3a, S-3b, S-4, S-5 and S-6 all PASS
    NOT_SHOWN_S2_PASS = "NOT_SHOWN_S2_PASS"      # not all PASS; S-2a and S-2b PASS; S-6 PASS; no leakage flag
    NOT_SHOWN_S2_INCONCLUSIVE = "NOT_SHOWN_S2_INCONCLUSIVE"  # no S-2 FAIL, but S-2a or S-2b INCONCLUSIVE
    S2_FAIL = "S2_FAIL"                          # S-2a or S-2b FAIL: the method can invent value
    INTEGRITY_FAIL = "INTEGRITY_FAIL"            # S-6 FAIL: an excluded location was listed, or a decision lacked a code
    LEAKAGE_FLAG = "LEAKAGE_FLAG"                # S-5 FAIL and (statistic - no-label null) lo > 0 (05 B3 E2)
    NOT_RUN = "NOT_RUN"                          # no published Track S holdout


class TrackP(str, Enum):
    NOT_OBTAINED = "NOT_OBTAINED"                # the owner has not downloaded ESMI v2.0 into dataverse_files/
    ACCESS_FAILED = "ACCESS_FAILED"              # the owner tried; access, guestbook or licence terms prevented it
    IDENTITY_MISMATCH = "IDENTITY_MISMATCH"      # files or version differ from the registered identity (03 §5)
    SCHEMA_MISMATCH = "SCHEMA_MISMATCH"          # a file cannot be parsed in the registered A3 layout
    INVALID_TIME = "INVALID_TIME"                # quality gate Q-T
    EVENTS_UNIDENTIFIABLE = "EVENTS_UNIDENTIFIABLE"  # quality gate Q-E
    QUALITY_FAILED = "QUALITY_FAILED"            # quality gate Q-F (flatline, implausible or conflicting data)
    INSUFFICIENT_COVERAGE = "INSUFFICIENT_COVERAGE"  # quality gate Q-C (label-free), before the run
    GEOGRAPHY_UNRESOLVED = "GEOGRAPHY_UNRESOLVED"    # quality gate Q-G: too few monitors are in the location file
    AUDITED = "AUDITED"                          # identity, layout and quality gate passed; the run has not happened
    RUN_INTEGRITY_FAILED = "RUN_INTEGRITY_FAILED"    # the run's exact integrity counters are not all 0
    RUN_UNUSABLE = "RUN_UNUSABLE"                # A12: fewer than 30 positives in the holdout Q population
    RUN_COMPLETE = "RUN_COMPLETE"                # A14 gates computed


PRE_RUN = (TrackP.NOT_OBTAINED, TrackP.ACCESS_FAILED, TrackP.IDENTITY_MISMATCH, TrackP.SCHEMA_MISMATCH,
           TrackP.INVALID_TIME, TrackP.EVENTS_UNIDENTIFIABLE, TrackP.QUALITY_FAILED, TrackP.INSUFFICIENT_COVERAGE,
           TrackP.GEOGRAPHY_UNRESOLVED, TrackP.AUDITED)
BLOCKING_S = (TrackS.S2_FAIL, TrackS.INTEGRITY_FAIL, TrackS.LEAKAGE_FLAG, TrackS.NOT_RUN)

# Product directions (02, 08, 09). Only the two VOLTAGE_* directions add voltage to a ranking; both are PROPOSED and
# research-only, and need owner permission for any real utility data.
EVENT_HISTORY_WORKBENCH = "EVENT_HISTORY_WORKBENCH"   # event history + data quality (Task C); voltage descriptive only
VOLTAGE_SHADOW_TRIAL = "VOLTAGE_SHADOW_TRIAL"         # A15 row 1: a utility shadow trial on real smart-meter voltage
VOLTAGE_REPLICATION = "VOLTAGE_REPLICATION"           # replicate on independent real data first; shadow research only
HOLD = "HOLD"                                         # no product decision from Track P; keep the workbench as is

# The one claim a Track P PASS allows (05 A1), and what no outcome allows.
PASS_CLAIM = ("At the ESMI monitored locations, 2018-2019, consumer-end supply-quality signals added predictive "
              "value beyond interruption history at a fixed inspection budget.")
NEVER_CLAIMED = ("any claim about distribution transformers, feeders, causes, prevented outages, other periods, other "
                 "geographies or today's grid; any field or operational benefit; consumer-premise voltage results "
                 "described as DT prediction")


@dataclass(frozen=True)
class Outcome:
    code: str
    track_p_verdict: str        # the A14 verdict as computed, or "No claim" before a usable run
    meaning: str
    allowed_claim: str | None
    product: str
    next_step: str
    caveats: tuple[str, ...] = field(default_factory=tuple)


# ------------------------------------------------------------------------------------------- Track S state

def _v(gates: dict[str, Any], name: str) -> str:
    return str((gates.get(name) or {}).get("verdict", "MISSING"))


def track_s_state(gate: dict[str, Any] | None) -> TrackS:
    """The Track S state from a holdout ``gate.json`` (or the ``gate`` of the published summary)."""
    if not gate or "gates" not in gate:
        return TrackS.NOT_RUN
    g = gate["gates"]
    if any(_v(g, k) not in VERDICTS for k in S_GATES):
        return TrackS.NOT_RUN                 # a malformed or partial gate file is treated as no holdout
    if _v(g, "S-2a") == "FAIL" or _v(g, "S-2b") == "FAIL":
        return TrackS.S2_FAIL
    if _v(g, "S-6") != "PASS":
        return TrackS.INTEGRITY_FAIL
    lo = ((g.get("S-5") or {}).get("descriptive_gate_minus_null") or {}).get("lo")
    if _v(g, "S-5") == "FAIL" and (lo is None or lo > 0):
        return TrackS.LEAKAGE_FLAG            # a FAIL without the declared null comparison is treated as a flag
    if all(_v(g, k) == "PASS" for k in S_GATES):
        return TrackS.HOLDS
    if _v(g, "S-2a") == "PASS" and _v(g, "S-2b") == "PASS":
        return TrackS.NOT_SHOWN_S2_PASS
    return TrackS.NOT_SHOWN_S2_INCONCLUSIVE


def track_s_caveats(gate: dict[str, Any] | None) -> tuple[str, ...]:
    """What the gates that did not PASS limit, whatever Track P shows."""
    if not gate or "gates" not in gate:
        return ()
    g, out = gate["gates"], []
    if _v(g, "S-1") != "PASS":
        out.append("S-1 not PASS: recovery of a registered-size precursor is not shown on synthetic known truth, so "
                   "a Track P FAIL or INCONCLUSIVE cannot separate 'no signal at the ESMI locations' from 'a signal "
                   "this method does not recover'; a Track P PASS rests on the real data alone")
    if _v(g, "S-3a") != "PASS" or _v(g, "S-3b") != "PASS":
        out.append("S-3 not PASS: no gap-specific claim (MG, evening-minus-all-hours) from either track; those stay "
                   "descriptive")
    if _v(g, "S-4") != "PASS":
        out.append("S-4 not PASS: calibration is not shown on synthetic known truth; P-2 rests on the real data alone")
    if _v(g, "S-5") == "FAIL":
        out.append("S-5 FAIL as registered; it matches the no-label null declared in 05 B3 E2, so it is not evidence "
                   "of leakage, but it cannot show that no input leaks. The direct check is the point-in-time "
                   "future-perturbation tests (05 Part C, E3)")
    return tuple(out)


# ------------------------------------------------------------------------------------------- Track P state

# Quality gate thresholds (ASSUMED; registered in 05 Part C before any ESMI file was available here).
Q_T_MAX_BAD_TIME_SHARE = 0.01        # Q-T: BAD_DATE + BAD_HOUR rows / all named rows
Q_T_MAX_CONFLICT_HOUR_SHARE = 0.01   # Q-T: conflicting (location, date, hour) slots / rows
Q_F_MAX_FLAGGED_DAY_SHARE = 0.10     # Q-F: FLATLINE location-days / location-days with data
Q_E_MIN_DEV_OBSERVED_DAYS = 28       # Q-E: a monitor counts in the denominator with >= 28 observed development days
Q_E_MIN_LOCATIONS_WITH_EVENTS = 0.25  # Q-E: share of monitors with >= 1 sustained interruption in development days
Q_C_MIN_LOCATIONS = 50               # Q-C: monitors with >= 84 observed days in the holdout period
Q_C_MIN_OBSERVED_DAYS = 84
Q_G_MIN_LOCATED_SHARE = 0.90         # Q-G: share of monitors found in the location file


def quality_gate(q: dict[str, Any]) -> dict[str, Any]:
    """The di-5.0.1 audit quality gate on the counts ``pit.audit_counts`` returns. First failing check wins, in
    the order Q-T, Q-E, Q-F, Q-C, Q-G."""
    checks = {
        "Q-T": (q["bad_time_rows"] <= Q_T_MAX_BAD_TIME_SHARE * max(1, q["named_rows"])
                and q["conflict_hours"] <= Q_T_MAX_CONFLICT_HOUR_SHARE * max(1, q["named_rows"])),
        "Q-E": q["locations_with_dev_sustained"] >= Q_E_MIN_LOCATIONS_WITH_EVENTS * max(1, q["locations_with_dev_days"]),
        "Q-F": q["flagged_location_days"] <= Q_F_MAX_FLAGGED_DAY_SHARE * max(1, q["location_days_with_data"]),
        "Q-C": q["locations_covering_holdout"] >= Q_C_MIN_LOCATIONS,
        "Q-G": q["located"] >= Q_G_MIN_LOCATED_SHARE * max(1, q["locations"]),
    }
    state = {"Q-T": TrackP.INVALID_TIME, "Q-E": TrackP.EVENTS_UNIDENTIFIABLE, "Q-F": TrackP.QUALITY_FAILED,
             "Q-C": TrackP.INSUFFICIENT_COVERAGE, "Q-G": TrackP.GEOGRAPHY_UNRESOLVED}
    failed = [k for k, ok in checks.items() if not ok]
    return {"checks": {k: "PASS" if ok else "FAIL" for k, ok in checks.items()}, "ok": not failed,
            "state": (state[failed[0]].value if failed else None)}


def track_p_state(audit: dict[str, Any] | None = None, gate: dict[str, Any] | None = None,
                  results: dict[str, Any] | None = None, access_failed: bool = False) -> TrackP:
    """The Track P state from what exists: nothing, an audit report, or a run (gate and results)."""
    if gate is not None:
        integ = (results or {}).get("integrity") or {}
        if any(int(v) != 0 for v in integ.values()):
            return TrackP.RUN_INTEGRITY_FAILED
        return TrackP.RUN_COMPLETE if gate.get("usable") else TrackP.RUN_UNUSABLE
    if audit is None:
        return TrackP.ACCESS_FAILED if access_failed else TrackP.NOT_OBTAINED
    iex_bad = audit.get("iex") is not None and not (audit.get("iex") or {}).get("ok", False)
    if not (audit.get("identity") or {}).get("ok", False) or audit.get("dataset_version") != "2.0" or iex_bad:
        return TrackP.IDENTITY_MISMATCH
    if audit.get("schema_error"):
        return TrackP.SCHEMA_MISMATCH
    qg = audit.get("quality_gate")
    if not qg:
        return TrackP.SCHEMA_MISMATCH      # an audit without a quality gate did not get as far as the daily table
    return TrackP(qg["state"]) if qg["state"] else TrackP.AUDITED


def a14_verdict(p1: str, p2: str, p3: str) -> str:
    """05 A14, unchanged."""
    if p1 == "PASS" and p2 == "PASS" and p3 != "FAIL":
        return "Supported at the monitored locations"
    if p1 == "FAIL":
        return "Not supported"
    return "Not shown"


# ------------------------------------------------------------------------------------------- the table

_PRE_RUN_TEXT = {
    TrackP.NOT_OBTAINED: ("The real-data answer is not known: no ESMI file has been audited and run.",
                          "Owner: download ESMI v2.0 through the Dataverse page and its terms (12); then "
                          "`make di-esmi-audit`"),
    TrackP.ACCESS_FAILED: ("The real-data answer is not known: ESMI could not be obtained through its official route.",
                           "Owner: record what blocked access; do not use an unofficial copy; ask the dataset contact "
                           "(draft in 12)"),
    TrackP.IDENTITY_MISMATCH: ("No claim: the files are not the registered ESMI v2.0 files.",
                               "Owner: re-download v2.0; a different version needs a new registration before any run"),
    TrackP.SCHEMA_MISMATCH: ("No claim: a file cannot be read in the registered layout.",
                             "Fix the reader only for layout (a new erratum and fingerprint), never after a result"),
    TrackP.INVALID_TIME: ("No claim: too many rows have an invalid date or hour, or conflicting hours (Q-T).",
                          "Report the counts; any repair rule is a new registration"),
    TrackP.EVENTS_UNIDENTIFIABLE: ("No claim: interruptions cannot be identified reliably from these voltages (Q-E).",
                                   "Report the counts; event history itself is not measurable here"),
    TrackP.QUALITY_FAILED: ("No claim: too many location-days are flatlined (a stuck reading, Q-F).",
                            "Report the quality table; no run"),
    TrackP.INSUFFICIENT_COVERAGE: ("No claim: too few monitors cover the holdout period (Q-C).",
                                   "Report the coverage; a larger real dataset needs a new registration"),
    TrackP.GEOGRAPHY_UNRESOLVED: ("No claim: too many monitors are missing from the location file, so the "
                                  "registered subgroups cannot be formed (Q-G).",
                                  "Report the counts; no run"),
    TrackP.AUDITED: ("The real-data answer is not known yet: the files passed the audit, and the one run has not "
                     "happened.", "`make di-esmi-confirm`, once, from the clean registered commit"),
}


def decide(s: TrackS, p: TrackP, p1: str | None = None, p2: str | None = None, p3: str | None = None,
           caveats: tuple[str, ...] = ()) -> Outcome:
    """The registered outcome for one combination (05 Part C, A15b)."""
    s, p = TrackS(s), TrackP(p)
    gates = (p1, p2, p3)
    if p is TrackP.RUN_COMPLETE:
        if any(v not in VERDICTS for v in gates):
            raise ValueError("a completed run needs P-1, P-2 and P-3 verdicts")
    elif any(v is not None for v in gates):
        raise ValueError(f"{p.value}: gate verdicts exist only for a completed run")

    if s in BLOCKING_S:
        why = {TrackS.S2_FAIL: "the method can invent value on synthetic null worlds (S-2 FAIL)",
               TrackS.INTEGRITY_FAIL: "an exclusion or list invariant failed (S-6)",
               TrackS.LEAKAGE_FLAG: "S-5 exceeds the declared no-label null (possible leakage, 05 B3 E2)",
               TrackS.NOT_RUN: "the synthetic method test has not run"}[s]
        ran = p in (TrackP.RUN_COMPLETE, TrackP.RUN_UNUSABLE, TrackP.RUN_INTEGRITY_FAILED)
        suffix = f"__P1_{p1}__P2_{p2}__P3_{p3}" if p is TrackP.RUN_COMPLETE else ""
        return Outcome(f"BLOCKED_{s.value}__{p.value}{suffix}", "No claim",
                       f"No Track P result can be trusted: {why}." + (" A run that exists anyway is not reported "
                                                                       "as evidence." if ran else ""),
                       None, HOLD, "Fix and re-register before any Track P run (05 A15)", caveats)

    if p in PRE_RUN:
        meaning, step = _PRE_RUN_TEXT[p]
        return Outcome(f"{s.value}__{p.value}", "No claim", meaning + " Nothing beyond the synthetic method "
                       "evidence may be claimed.", None, EVENT_HISTORY_WORKBENCH, step, caveats)
    if p is TrackP.RUN_INTEGRITY_FAILED:
        return Outcome(f"{s.value}__{p.value}", "No claim", "The run broke an exact invariant (an excluded location "
                       "listed, a decision without a code, or a list-size error): a bug, not a finding.", None, HOLD,
                       "Fix under a new erratum and fingerprint; the run-once rule then needs a new registration",
                       caveats)
    if p is TrackP.RUN_UNUSABLE:
        return Outcome(f"{s.value}__{p.value}", "No claim", "ESMI has too few holdout positives in the quiet set "
                       "for the registered test (A12).", None, EVENT_HISTORY_WORKBENCH,
                       "Report it; a larger real dataset needs a new registration", caveats)

    assert p1 is not None and p2 is not None and p3 is not None
    verdict = a14_verdict(p1, p2, p3)
    tag = f"P1_{p1}__P2_{p2}__P3_{p3}"
    code = f"{s.value}__{tag}"
    caution = s is TrackS.NOT_SHOWN_S2_INCONCLUSIVE
    if verdict.startswith("Supported"):
        if s is TrackS.HOLDS:
            meaning = ("Consumer-end voltage data added early-warning value beyond history at the monitored premises "
                       "(05 A15).")
            step = "A utility shadow trial on real smart-meter voltage data, with the utility's written permission (09)"
            prod = VOLTAGE_SHADOW_TRIAL
        elif s is TrackS.NOT_SHOWN_S2_PASS:
            meaning = ("Real-data evidence of value beyond history at the ESMI monitored premises. The synthetic "
                       "test showed that the method did not invent value where none exists (S-2 PASS), but did not "
                       "show recovery at the registered size, so the evidence rests on the real data.")
            step = ("Replicate on an independent real dataset under a new registration before any operational use; "
                    "a utility shadow trial needs written permission (09)")
            prod = VOLTAGE_REPLICATION
        else:
            meaning = ("The real-data test passed, but the synthetic test could not show that the method never "
                       "invents value (S-2 INCONCLUSIVE). The verdict is reported as computed; no product decision "
                       "rests on it.")
            step = "Resolve S-2 under a new registration, then replicate on independent real data"
            prod = HOLD
        claim = (None if caution else
                 PASS_CLAIM + (" The synthetic method test did not show every property (Track S: not shown)."
                               if s is not TrackS.HOLDS else ""))
        return Outcome(code, verdict, meaning, claim, prod, step, caveats)
    if verdict == "Not supported":
        meaning = ("At the ESMI monitored locations, the voltage-augmented ranking did not add a practical gain "
                   "(>= 0.05 P@K) over the best event-history method.")
        if s is not TrackS.HOLDS:
            meaning += (" Because synthetic recovery was not shown, this does not prove that no voltage signal "
                        "exists; it shows this method gives no practical gain there.")
        return Outcome(code, verdict, meaning, None, EVENT_HISTORY_WORKBENCH,
                       "Stop predictive development of this method; keep event history plus data-quality evidence "
                       "(Task C) as the product; voltage stays descriptive", caveats)
    # Not shown: P-1 INCONCLUSIVE, or P-1 PASS without P-2 PASS, or P-1 PASS with P-3 FAIL.
    if p1 == "PASS" and p3 == "FAIL":
        meaning = ("The ranking found more next-week evening interruptions but missed severe events that event "
                   "history catches (P-3 FAIL): not safe to put ahead of history.")
    elif p1 == "PASS":
        meaning = ("The ranking edge passed, but its probabilities are not shown to be calibrated (P-2 not PASS): "
                   "no probability or risk score may be shown as validated.")
    else:
        meaning = "The real-data answer is unresolved at this sample size (P-1 INCONCLUSIVE)."
    if caution:
        meaning += " S-2 was also INCONCLUSIVE."
    return Outcome(code, verdict, meaning, None, EVENT_HISTORY_WORKBENCH,
                   "No new claim; event history plus data quality stays the product; any further test is a new "
                   "registration on new real data, never a re-run", caveats)


def all_combinations() -> list[tuple[TrackS, TrackP, str | None, str | None, str | None]]:
    """Every valid input of ``decide``."""
    out: list[tuple[TrackS, TrackP, str | None, str | None, str | None]] = []
    for s in TrackS:
        for p in TrackP:
            if p is TrackP.RUN_COMPLETE:
                out.extend((s, p, a, b, c) for a, b, c in product(VERDICTS, repeat=3))
            else:
                out.append((s, p, None, None, None))
    return out


CLAIM_TARGETS_ALLOWED = ("ESMI monitored locations, 2018-2019",)


def claim_scope(target: str) -> str:
    """Whether a Track P result may be stated for ``target``. Only the ESMI monitored locations in the registered
    period are comparable; every other target (a utility, a state, a DT, a feeder, another period) is not."""
    return "ALLOWED" if target in CLAIM_TARGETS_ALLOWED else "NOT_COMPARABLE"


def table_json() -> str:
    """The whole registered table, one entry per valid combination, as canonical JSON (committed as
    docs/phase5/results/p5_17_decision_table.json; a test checks the two are equal)."""
    import json

    rows = []
    for s, p, a, b, c in all_combinations():
        o = decide(s, p, a, b, c)
        rows.append({"track_s": s.value, "track_p": p.value, "p1": a, "p2": b, "p3": c, "code": o.code,
                     "track_p_verdict": o.track_p_verdict, "meaning": o.meaning, "allowed_claim": o.allowed_claim,
                     "product": o.product, "next_step": o.next_step})
    return json.dumps({"label": "PROPOSED interpretation rules (05 Part C, A15b); no result", "engine": "di-5.0.1",
                       "never_claimed": NEVER_CLAIMED, "rows": rows}, indent=1, sort_keys=True) + "\n"
