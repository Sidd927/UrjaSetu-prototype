"""Study-report validator (Stage 4 v1.3, INV-14; WS-02; harness_fp).

A STUDY report produced by the new harness must carry overrun exposure (S02) and restoration exposure (S04), each with
its raw numerator and denominator, and the primary per-acted-event safety rate with its numerator and denominator.
This validator rejects a report that lacks any of them. It only reads; it computes nothing.

Two report shapes exist today:
* a run bundle (``runner.run_scenario``) with a ``safety_measurement`` section;
* a replicate / benchmark result (``runner.replicate``; ``urjasetu benchmark`` wraps one per preset) whose rows carry
  the flat S02/S04 keys and which carries the across-seed ``safety_uncertainty`` section.

The report must also carry the CURRENT bundle schema (``provenance.BUNDLE_SCHEMA``): a run bundle in
``meta.bundle_schema``, a benchmark in ``provenance.invocation.versions.bundle_schema``. An older, unknown or missing
schema is rejected with the reason, so a pre-N-01 bundle (``bundle-ws01-ws02-2``, no paired checkpoint attribution) is
never accepted as a current study report (Stage 5H, F-2). A bare replicate result carries no schema and is checked on
its rows only.

The legacy ``report.validate_bundle`` is deliberately NOT changed (v1.3), so existing bundles still validate there.
"""

from __future__ import annotations

from typing import Any

from .provenance import BUNDLE_SCHEMA, BUNDLE_SCHEMA_HISTORY

REQUIRED_SECTIONS: dict[str, tuple[str, ...]] = {
    "s02_overrun_end": ("forget_windows", "overrun_end_violations"),
    "s04_restoration_ramp": ("applications_total", "ramp_applications", "ep3_holds", "distinct_next_outages",
                             "deficit_at_next_outage_kwh_sum", "paired_excess_blocks_in_ramp_windows",
                             "paired_harm_events", "rates"),
    "s01_s02_event_checkpoints": ("viol_events", "s01_only", "s02_only", "s01_and_s02", "acted"),
}
REQUIRED_STRATUM_FIELDS = ("acted", "called", "viol_events", "s01_violations", "s02_violations", "forget_windows",
                           "viol_per_1000_acted", "outage_shortened_events", "viol_events_outage_shortened")
REQUIRED_ROW_KEYS = ("s02_forget_windows", "s02_overrun_end_violations", "s04_applications_total",
                     "s04_distinct_next_outages", "s04_paired_harm_events", "s01_s02_viol_events", "s01_acted",
                     "outage_shortened_events", "outage_shortened_viol_events", "pc_s01_eligible", "pc_s02_eligible",
                     "pc_events_acted", "pc_events_ppa", "pc_events_shared", "pc_events_improved")


class StudyReportError(ValueError):
    """Raised when a study report lacks required safety exposure (INV-14)."""


def _schema_problems(schema: Any, where: str) -> list[str]:
    if schema == BUNDLE_SCHEMA:
        return []
    if schema is None:
        return [f"{where} missing (current schema {BUNDLE_SCHEMA!r})"]
    if schema in BUNDLE_SCHEMA_HISTORY:
        return [f"{where} {schema!r} is an older layout ({BUNDLE_SCHEMA_HISTORY[schema]}); current schema is "
                f"{BUNDLE_SCHEMA!r}"]
    return [f"{where} {schema!r} is unknown; current schema is {BUNDLE_SCHEMA!r}"]


def _bundle_problems(b: dict[str, Any]) -> list[str]:
    sm = b.get("safety_measurement")
    if not isinstance(sm, dict):
        return ["missing section safety_measurement"]
    meta = b.get("meta")
    problems = _schema_problems(meta.get("bundle_schema") if isinstance(meta, dict) else None, "meta.bundle_schema")
    for sec, keys in REQUIRED_SECTIONS.items():
        if not isinstance(sm.get(sec), dict):
            problems.append(f"missing {sec}")
            continue
        problems += [f"{sec}.{k} missing" for k in keys if k not in sm[sec]]
    pc = sm.get("paired_checkpoints")
    if not isinstance(pc, dict) or not isinstance(pc.get("total"), dict) or "records" not in pc:
        problems.append("missing paired_checkpoints (N-01 paired attribution)")
    strata = sm.get("s09_rates", {}).get("strata")
    if not isinstance(strata, dict) or not strata:
        problems.append("missing s09_rates.strata")
    else:
        for name, st in strata.items():
            problems += [f"s09_rates.strata.{name}.{f} missing" for f in REQUIRED_STRATUM_FIELDS if f not in st]
    return problems


def _replicate_problems(r: dict[str, Any], where: str = "") -> list[str]:
    rows = r.get("rows")
    if not isinstance(rows, list) or not rows:
        return [f"{where}no replicate rows"]
    problems = []
    for i, row in enumerate(rows):
        missing = [k for k in REQUIRED_ROW_KEYS if k not in row]
        if missing:
            problems.append(f"{where}row {i} lacks {missing}")
    if not isinstance(r.get("safety_uncertainty"), dict):
        problems.append(f"{where}missing safety_uncertainty (S11)")
    return problems


def study_report_problems(report: dict[str, Any]) -> list[str]:
    """Empty list = valid. Accepts a run bundle, a replicate result or a benchmark (``presets`` of replicates)."""
    if "safety_measurement" in report or "summary" in report:
        return _bundle_problems(report)
    if "presets" in report:
        if not report["presets"]:
            return ["benchmark has no presets"]
        prov = report.get("provenance")
        inv = prov.get("invocation") if isinstance(prov, dict) else None
        ver = inv.get("versions") if isinstance(inv, dict) else None
        out: list[str] = _schema_problems(ver.get("bundle_schema") if isinstance(ver, dict) else None,
                                          "benchmark provenance.invocation.versions.bundle_schema")
        for name, r in report["presets"].items():
            out += _replicate_problems(r, f"preset {name}: ")
        return out
    return _replicate_problems(report)


def validate_study_report(report: dict[str, Any]) -> None:
    problems = study_report_problems(report)
    if problems:
        raise StudyReportError("study report rejected (INV-14: S02/S04 exposure required): " + "; ".join(problems[:10]))
