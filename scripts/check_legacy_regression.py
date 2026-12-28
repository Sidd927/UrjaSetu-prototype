"""Legacy regression of a benchmark file against the published reference, in two tiers (Stage 4 v1.3 02 D.2; Stage 5J N-03).

TIER 1, STRUCTURE (fails on EVERY platform). Platform-independent facts that no forecast float can move:
  * both files are well-formed JSON objects: no NaN/Infinity tokens, no duplicate keys;
  * the experimental design is unchanged: top-level ``base_seed`` and ``seeds_per_preset``, the preset set, and each
    preset's ``seeds`` list and ``description`` (before Stage 5J a changed seed list or description was only a
    REPORT-ONLY value difference off the reference platform; that was N-03);
  * every historical metric is still there: each row carries ``seed``, ``verdict`` and the 21 legacy keys, in the
    reference seed order, and each preset's ``stats`` carries every legacy key with every statistic field;
  * nothing changed type: each legacy value has exactly the reference's JSON type (an integer count stays an integer,
    a float stays a float, ``ci95_mean`` stays a two-element list; a bool is never a number) and is finite;
  * the verdicts use the published vocabulary and the verdict counts are non-negative integers that add up to the
    number of rows and agree with the rows' own verdicts;
  * every key that is not historical is an APPROVED extension (``APPROVED_*`` below) with a well-formed value
    (finite number or null for metrics, the same statistic fields for their stats); any other new top-level, preset,
    row or statistic key is an unexpected key and a fault. Nothing in a candidate is silently ignored: every key is
    either compared, checked as an approved extension, or excluded by name in ``EXCLUDED`` with the reason.

TIER 2, VALUES (zero tolerance; STRICT only on the reference platform, DEC-12 / REQ-REG-04). Every legacy row value
and row verdict, every legacy statistic and the verdict counts are compared numerically with ``TOLERANCE`` (zero:
values after the existing 3-dp rounding must be equal). Because parsed values are compared, not text, platform
formatting (key order, whitespace, line endings, ``1e-05`` vs ``0.00001``, ``-0.0`` vs ``0.0``) cannot cause a
difference. On the pinned reference identity (``provenance.REFERENCE_IDENTITY``, Stage 5M: platform, numerical
environment and macOS version/build; this interpreter must match it, and the candidate's record, re-derived under the
same policy, must not contradict it) any value difference fails (exit 1). Elsewhere the forecast model's floats differ
(sklearn on Linux x86_64 vs macOS arm64), so value differences are REPORT-ONLY: every one is still counted, summarised
per key (count, max absolute and relative difference) and recorded, and the exit status is 0.

FEATURE VERSIONS (Stage 5L). The reference is a benchmark-v1 file: the historical time-of-day features
(``tod-harmonics-libm-v1``; a benchmark without ``provenance.forecast_harmonic_features`` is v1). A candidate made with
another feature version (``benchmark-v2-canonical-harmonics``) is a different implementation version, not a regression
of this one: it is REFUSED (exit 2, nothing written) unless ``--cross-version`` is given, in which case it is compared
in CROSS-VERSION REPORT-ONLY mode (structure still enforced, value differences recorded and never failed, on every
platform including the reference Mac). Canonical v2 benchmarks have their own strict check:
scripts/check_canonical_regression.py.

Exit status: 1 if the reference file itself changed, the candidate is unreadable or structurally wrong, or (STRICT
only) any value differs; 2 if a non-v1 candidate is given without --cross-version; otherwise 0. Reads both files read-only; writes its report into a NEW directory
runs/regression/<UTC>-<hex>/ via the safe writer. No whole-file hash is used to compare the two files (the SHA-256 of
the reference only proves the reference itself is the published one).

Run:  .venv/bin/python scripts/check_legacy_regression.py runs/benchmarks/<dir>/benchmark.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "docs" / "results" / "benchmark.json"
REFERENCE_SHA256 = "d681869fb5db91b060525891cbf0f1d0602c42e966035447fe54242b29fbc6ee"
LEGACY_ROW_KEYS = (
    "avoided_critical_interruption_household_hours", "avoided_critical_unserved_kwh",
    "avoided_dt_overload_kwh_above_rating", "avoided_dt_trips", "avoided_feeder_peak_kw", "avoided_shed_dt_hours",
    "avoided_unserved_kwh", "curtailed_kwh", "delivered_kwh", "event_caused_unserved_kwh", "failed_kwh",
    "home_events_called", "net_import_change_kwh", "participant_added_critical_unserved_kwh",
    "rebound_extra_import_kwh", "rebound_peak_kw", "recharge_energy_required_kwh", "requested_kwh", "reserve_breaches",
    "resource_inr_per_year", "societal_inr_per_year",
)
ROW_DESIGN_KEYS = ("seed", "verdict")
STAT_FIELDS = ("mean", "sd", "min", "p10", "p50", "p90", "max", "ci95_mean", "share_positive", "share_negative")
VERDICTS = ("NET BENEFIT", "NET HARM", "NO MATERIAL CHANGE")
TOP_LEVEL_DESIGN = ("base_seed", "seeds_per_preset")
PRESET_SECTIONS = ("description", "rows", "seeds", "stats", "verdicts")
# Keys that exist in a benchmark file but are deliberately not compared, and why.
EXCLUDED = {
    "provenance": "run metadata (timestamps, platform, fingerprints); differs on every run by design",
    "note": "free-text label; checked only to be a string that still labels the output SIMULATED",
}
# Approved extensions (Stage 4 WS-01/WS-02 and Stage 5 measurement): new metrics added beside the legacy ones.
APPROVED_ROW_EXTENSIONS = re.compile(
    r"^(?:(?:m|pc|s0[1-9]b?)_[A-Za-z0-9_]+|outage_shortened_[a-z0-9_]+|outage_superseded_events"
    r"|overrun_ended_by_outage_events)$")
APPROVED_PRESET_EXTENSIONS = ("safety_uncertainty",)
APPROVED_TOP_LEVEL_EXTENSIONS: tuple[str, ...] = ()
TOLERANCE = {"absolute": 0.0, "relative": 0.0}
HISTORICAL_FEATURES = "tod-harmonics-libm-v1"  # the reference's time-of-day feature version (Stage 5L)
MAX_LISTED = 50
assert not any(APPROVED_ROW_EXTENSIONS.match(k) for k in (*LEGACY_ROW_KEYS, *ROW_DESIGN_KEYS)), \
    "an approved extension pattern must never match a historical key"


class MalformedInput(ValueError):
    """The file is not a well-formed benchmark JSON document."""


def _reject_constant(token: str) -> Any:
    raise MalformedInput(f"non-finite JSON number {token}")


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise MalformedInput(f"duplicate key {k!r}")
        out[k] = v
    return out


def load_strict(data: bytes) -> dict[str, Any]:
    """Parse a benchmark file; NaN/Infinity tokens, duplicate keys, bad encoding or a non-object top level are faults."""
    try:
        obj = json.loads(data.decode("utf-8"), parse_constant=_reject_constant, object_pairs_hook=_no_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise MalformedInput(f"not valid JSON: {e}") from e
    if not isinstance(obj, dict):
        raise MalformedInput(f"top level is {kind(obj)}, not an object")
    return obj


def kind(x: Any) -> str:
    """The JSON type of a value, with integers and floats kept apart and bool never a number."""
    if x is None:
        return "null"
    if isinstance(x, bool):
        return "bool"
    if isinstance(x, int):
        return "int"
    if isinstance(x, float):
        return "float"
    if isinstance(x, str):
        return "str"
    if isinstance(x, list):
        return f"list[{len(x)}]"
    if isinstance(x, dict):
        return "object"
    return type(x).__name__


def _is_number(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool)


def _finite(x: Any) -> bool:
    """True if every number inside ``x`` is finite (strings, bools and nulls are not numbers)."""
    if _is_number(x):
        return math.isfinite(x)
    if isinstance(x, list):
        return all(_finite(v) for v in x)
    if isinstance(x, dict):
        return all(_finite(v) for v in x.values())
    return True


class Report:
    def __init__(self) -> None:
        self.structural: list[dict[str, Any]] = []
        self.values: list[dict[str, Any]] = []
        self.checked = {"structural": 0, "values": 0, "extension_values": 0}
        self.by_key: dict[str, dict[str, Any]] = {}

    def fault(self, what: str, **where: Any) -> None:
        self.structural.append({"what": what, **where})

    def value(self, ref: Any, cand: Any, key: str, **where: Any) -> None:
        """Compare one historical value with ``TOLERANCE`` (zero); record a difference with per-key diagnostics."""
        self.checked["values"] += 1
        if _equal(ref, cand):
            return
        self.values.append({**where, "key": key, "ref": ref, "cand": cand})
        s = self.by_key.setdefault(key, {"differences": 0, "max_abs_diff": 0.0, "max_rel_diff": 0.0})
        s["differences"] += 1
        for a, b in _number_pairs(ref, cand):
            d = abs(a - b)
            s["max_abs_diff"] = max(s["max_abs_diff"], d)
            s["max_rel_diff"] = max(s["max_rel_diff"], d / max(abs(a), abs(b)) if d else 0.0)


def _equal(a: Any, b: Any) -> bool:
    if _is_number(a) and _is_number(b):
        d = abs(a - b)
        return d <= TOLERANCE["absolute"] or d <= TOLERANCE["relative"] * abs(a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b, strict=True))
    return bool(a == b)


def _number_pairs(a: Any, b: Any) -> list[tuple[float, float]]:
    if _is_number(a) and _is_number(b):
        return [(float(a), float(b))]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [p for x, y in zip(a, b, strict=True) for p in _number_pairs(x, y)]
    return []


def _check_top_level(ref: dict[str, Any], cand: dict[str, Any], rep: Report) -> None:
    for k in TOP_LEVEL_DESIGN:
        rep.checked["structural"] += 1
        if k not in cand:
            rep.fault("missing top-level key", key=k)
        elif kind(cand[k]) != kind(ref[k]) or cand[k] != ref[k]:
            rep.fault("experimental design changed", key=k, ref=ref[k], cand=cand[k])
    rep.checked["structural"] += 1
    note = cand.get("note")
    if not isinstance(note, str) or "SIMULATED" not in note:
        rep.fault("note missing or no longer labels the output SIMULATED", key="note", cand=note)
    if "provenance" in cand and not isinstance(cand["provenance"], dict):
        rep.fault("wrong type", key="provenance", ref="object", cand=kind(cand["provenance"]))
    known = {*TOP_LEVEL_DESIGN, *EXCLUDED, "presets", *APPROVED_TOP_LEVEL_EXTENSIONS}
    for k in sorted(set(cand) - known):
        rep.fault("unexpected top-level key (not historical, not an approved extension)", key=k)


def _check_stat_block(ref_stat: dict[str, Any] | None, st: Any, rep: Report, **where: Any) -> bool:
    """Structure of one key's statistics; ``ref_stat`` None means an extension (finite numbers, lists or nulls)."""
    rep.checked["structural"] += 1
    if not isinstance(st, dict):
        rep.fault("statistics are not an object", **where, cand=kind(st))
        return False
    ok = True
    if missing := [f for f in STAT_FIELDS if f not in st]:
        rep.fault("missing statistic fields", **where, missing=missing)
        ok = False
    if extra := sorted(set(st) - set(STAT_FIELDS)):
        rep.fault("unexpected statistic fields", **where, unexpected=extra)
        ok = False
    for f in STAT_FIELDS:
        if f not in st:
            continue
        want = kind(ref_stat[f]) if ref_stat is not None else None
        got = kind(st[f])
        if want is not None and got != want:
            rep.fault("wrong type", **where, field=f, ref=want, cand=got)
            ok = False
        elif want is None and not (got in ("int", "float", "null") or (got.startswith("list[") and all(
                _is_number(v) or v is None for v in st[f]))):
            rep.fault("extension statistic is not a number, list of numbers or null", **where, field=f, cand=got)
            ok = False
        if not _finite(st[f]):
            rep.fault("non-finite statistic", **where, field=f)
            ok = False
    return ok


def _check_preset(p: str, a: dict[str, Any], b: Any, rep: Report) -> None:
    if not isinstance(b, dict):
        rep.fault("preset is not an object", preset=p, cand=kind(b))
        return
    rep.checked["structural"] += 1
    missing = [f for f in PRESET_SECTIONS if f not in b]
    if missing:
        rep.fault("missing preset sections", preset=p, missing=missing)
    for f in sorted(set(b) - set(PRESET_SECTIONS) - set(APPROVED_PRESET_EXTENSIONS)):
        rep.fault("unexpected preset section (not historical, not an approved extension)", preset=p, key=f)
    for f in APPROVED_PRESET_EXTENSIONS:
        if f in b:
            rep.checked["extension_values"] += 1
            if not isinstance(b[f], dict):
                rep.fault("wrong type", preset=p, key=f, ref="object", cand=kind(b[f]))
            elif not _finite(b[f]):
                rep.fault("non-finite value in approved extension section", preset=p, key=f)
    for f in ("description", "seeds"):  # experimental design: structural, never platform-dependent (N-03)
        if f in b:
            rep.checked["structural"] += 1
            if kind(b[f]) != kind(a[f]) or b[f] != a[f]:
                rep.fault("experimental design changed", preset=p, key=f, ref=a[f], cand=b[f])

    rows, stats, verdicts = b.get("rows"), b.get("stats"), b.get("verdicts")
    for f, v, want in (("rows", rows, "list"), ("stats", stats, "object"), ("verdicts", verdicts, "object")):
        if f in b and not (isinstance(v, list) if want == "list" else isinstance(v, dict)):
            rep.fault("wrong type", preset=p, key=f, ref=want, cand=kind(v))
    rows_ok = False
    if isinstance(rows, list):
        if len(rows) != len(a["rows"]):
            rep.fault("row count", preset=p, ref=len(a["rows"]), cand=len(rows))
        else:
            rows_ok = True
            for i, (ra, rb) in enumerate(zip(a["rows"], rows, strict=True)):
                _check_row(p, i, ra, rb, rep)
    if isinstance(stats, dict):
        _check_stats(p, a["stats"], stats, rows if isinstance(rows, list) else None, rep)
    if isinstance(verdicts, dict):
        _check_verdicts(p, a, verdicts, rows if rows_ok else None, rep)


def _check_row(p: str, i: int, ra: dict[str, Any], rb: Any, rep: Report) -> None:
    where: dict[str, Any] = {"preset": p, "row": i, "seed": ra["seed"]}
    rep.checked["structural"] += 1
    if not isinstance(rb, dict):
        rep.fault("row is not an object", **where, cand=kind(rb))
        return
    if rb.get("seed") != ra["seed"] or kind(rb.get("seed")) != "int":
        rep.fault("row seed order changed", **where, cand=rb.get("seed"))
        return
    for k in (*ROW_DESIGN_KEYS, *LEGACY_ROW_KEYS):
        rep.checked["structural"] += 1
        if k not in rb:
            rep.fault("missing historical row key", **where, key=k)
            continue
        if kind(rb[k]) != kind(ra[k]):
            rep.fault("wrong type", **where, key=k, ref=kind(ra[k]), cand=kind(rb[k]))
            continue
        if not _finite(rb[k]):
            rep.fault("non-finite historical value", **where, key=k)
            continue
        if k == "verdict":
            if rb[k] not in VERDICTS:
                rep.fault("verdict outside the published vocabulary", **where, cand=rb[k])
                continue
            rep.value(ra[k], rb[k], k, preset=p, seed=ra["seed"])
        elif k != "seed":
            rep.value(ra[k], rb[k], k, preset=p, seed=ra["seed"])
    for k in sorted(set(rb) - set(ROW_DESIGN_KEYS) - set(LEGACY_ROW_KEYS)):
        if not APPROVED_ROW_EXTENSIONS.match(k):
            rep.fault("unexpected row key (not historical, not an approved extension)", **where, key=k)
            continue
        rep.checked["extension_values"] += 1
        if not (_is_number(rb[k]) or rb[k] is None) or not _finite(rb[k]):
            rep.fault("approved extension value is not a finite number or null", **where, key=k, cand=kind(rb[k]))


def _check_stats(p: str, ref_stats: dict[str, Any], stats: dict[str, Any], rows: list[Any] | None,
                 rep: Report) -> None:
    row_keys = None if rows is None else {k for r in rows if isinstance(r, dict) for k in r}
    for k in LEGACY_ROW_KEYS:
        if k not in stats:
            rep.fault("missing historical statistics", preset=p, key=k)
            continue
        if _check_stat_block(ref_stats[k], stats[k], rep, preset=p, key=k):
            for f in STAT_FIELDS:
                rep.value(ref_stats[k][f], stats[k][f], f"stats.{k}.{f}", preset=p)
    for k in sorted(set(stats) - set(LEGACY_ROW_KEYS)):
        if not APPROVED_ROW_EXTENSIONS.match(k):
            rep.fault("unexpected statistics key (not historical, not an approved extension)", preset=p, key=k)
            continue
        if row_keys is not None and k not in row_keys:
            rep.fault("extension statistics for a key no row carries", preset=p, key=k)
        rep.checked["extension_values"] += 1
        _check_stat_block(None, stats[k], rep, preset=p, key=k)


def _check_verdicts(p: str, a: dict[str, Any], v: dict[str, Any], rows: list[Any] | None, rep: Report) -> None:
    rep.checked["structural"] += 1
    ok = True
    if extra := sorted(set(v) - set(VERDICTS)):
        rep.fault("verdict counts outside the published vocabulary", preset=p, unexpected=extra)
        ok = False
    for k, n in v.items():
        if kind(n) != "int" or n < 0:
            rep.fault("verdict count is not a non-negative integer", preset=p, key=k, cand=n)
            ok = False
    if not ok:
        return
    if rows is not None:
        if sum(v.values()) != len(rows):
            rep.fault("verdict counts do not add up to the row count", preset=p, total=sum(v.values()), rows=len(rows))
            return
        own = {x: sum(1 for r in rows if isinstance(r, dict) and r.get("verdict") == x) for x in VERDICTS}
        if any(v.get(x, 0) != own[x] for x in VERDICTS):
            rep.fault("verdict counts disagree with the rows' own verdicts", preset=p, counts=v, rows=own)
            return
    for x in VERDICTS:
        rep.value(a["verdicts"].get(x, 0), v.get(x, 0), f"verdicts.{x}", preset=p)


def compare(ref: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    """Tier 1 faults go to ``structural`` (fail in EVERY mode); tier 2 differences to ``first_differences``."""
    rep = Report()
    _check_top_level(ref, cand, rep)
    presets = cand.get("presets")
    if not isinstance(presets, dict) or not presets:
        rep.fault("no presets", cand=kind(presets))
        presets = {}
    elif sorted(ref["presets"]) != sorted(presets):
        rep.fault("preset set", missing=sorted(set(ref["presets"]) - set(presets)),
                  unexpected=sorted(set(presets) - set(ref["presets"])))
    for p in sorted(set(ref["presets"]) & set(presets)):
        _check_preset(p, ref["presets"][p], presets[p], rep)
    n_rows = sum(len(v["rows"]) for v in presets.values() if isinstance(v, dict) and isinstance(v.get("rows"), list))
    categories: dict[str, int] = {}
    for f in rep.structural:
        categories[f["what"]] = categories.get(f["what"], 0) + 1
    return {"values_checked": rep.checked["values"], "structure_checks": rep.checked["structural"],
            "extension_values_checked": rep.checked["extension_values"],
            "differences": len(rep.values), "first_differences": rep.values[:MAX_LISTED],
            "differences_by_key": dict(sorted(rep.by_key.items())),
            "structural": rep.structural[:MAX_LISTED], "structural_faults": len(rep.structural),
            "structural_by_category": dict(sorted(categories.items())),
            "presets": len(presets), "rows": n_rows, "exact": not rep.values and not rep.structural,
            "tolerance": TOLERANCE, "excluded": EXCLUDED,
            "approved_extensions": {"row_and_stat_keys": APPROVED_ROW_EXTENSIONS.pattern,
                                    "preset_sections": list(APPROVED_PRESET_EXTENSIONS),
                                    "top_level": list(APPROVED_TOP_LEVEL_EXTENSIONS)}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("candidate")
    ap.add_argument("--cross-version", action="store_true",
                    help="compare a candidate made with another time-of-day feature version, REPORT-ONLY")
    args = ap.parse_args(argv)
    ref_bytes = REFERENCE.read_bytes()
    ref_sha = hashlib.sha256(ref_bytes).hexdigest()
    ref = load_strict(ref_bytes)  # the published reference must itself be well-formed (and is SHA-checked below)
    cand_path = Path(args.candidate)
    cand: dict[str, Any] = {}
    cand_sha: str | None = None
    try:
        cand_bytes = cand_path.read_bytes()
        cand_sha = hashlib.sha256(cand_bytes).hexdigest()
        cand = load_strict(cand_bytes)
        res = compare(ref, cand)
    except (OSError, MalformedInput) as e:
        res = {"values_checked": 0, "structure_checks": 0, "extension_values_checked": 0, "differences": 0,
               "first_differences": [], "differences_by_key": {}, "presets": 0, "rows": 0, "exact": False,
               "structural": [{"what": "candidate unreadable or malformed", "error": str(e)}], "structural_faults": 1,
               "structural_by_category": {"candidate unreadable or malformed": 1}, "tolerance": TOLERANCE}
    res.update({"reference": str(REFERENCE), "reference_sha256": ref_sha,
                "reference_sha256_expected": REFERENCE_SHA256, "reference_unchanged": ref_sha == REFERENCE_SHA256,
                "candidate": str(cand_path), "candidate_sha256": cand_sha,
                "candidate_provenance": cand.get("provenance", {}) if isinstance(cand.get("provenance"), dict) else {}})
    from urjasetu.lab.provenance import (
        REFERENCE_IDENTITY_SCHEME,
        REFERENCE_PLATFORM,
        classify_identity,
        identity_from_record,
        reference_platform_status,
    )
    from urjasetu.lab.safe_io import new_output_dir

    features = res["candidate_provenance"].get("forecast_harmonic_features", HISTORICAL_FEATURES)
    cross = features != HISTORICAL_FEATURES
    if cross and not args.cross_version:
        print(f"REFUSED: the candidate was made with time-of-day features {features!r} "
              f"({res['candidate_provenance'].get('benchmark_version')}); the legacy reference is "
              f"{HISTORICAL_FEATURES!r}. That is a different implementation version, not a regression of this one. "
              "Use --cross-version for a REPORT-ONLY comparison, or scripts/check_canonical_regression.py.")
        return 2
    here = reference_platform_status()
    cand_inv = res["candidate_provenance"].get("invocation", {})
    cand_ref = cand_inv.get("reference_platform", {}).get("is_reference")
    # Stage 5M: the candidate's identity is RE-DERIVED from what its record carries, under the current policy, never
    # taken from its own claim. A recorded field that differs from the reference identity rules out STRICT; a field the
    # (older) record does not carry is "not recorded" - STRICT then rests on this interpreter's verified identity, and
    # can only fail on a value difference, never accept one.
    cand_identity = classify_identity(identity_from_record(cand_inv)) if cand_inv else {"verdict": "unverifiable"}
    strict = (here["is_reference"] and cand_ref is not False and cand_identity["verdict"] != "not reference"
              and not cross)
    res.update({"mode": "CROSS-VERSION REPORT-ONLY" if cross else ("STRICT" if strict else "REPORT-ONLY"),
                "reference_platform": REFERENCE_PLATFORM, "reference_identity_scheme": REFERENCE_IDENTITY_SCHEME,
                "this_platform": here,
                "candidate_recorded_reference_platform": cand_ref, "candidate_identity_rederived": cand_identity,
                "reference_feature_version": HISTORICAL_FEATURES, "candidate_feature_version": features})
    with new_output_dir("regression") as d:
        out = d.write_text("legacy_regression.json", json.dumps(res, indent=1, sort_keys=True, default=str))
        d.write_manifest()
    print(json.dumps({k: res[k] for k in ("mode", "exact", "presets", "rows", "structure_checks", "values_checked",
                                          "differences", "structural_faults", "reference_unchanged")}, indent=1))
    for f in res["structural"][:10]:
        print("STRUCTURAL:", json.dumps(f, default=str)[:300])
    for k, s in list(res["differences_by_key"].items())[:10]:
        print(f"{'VALUE' if strict else 'VALUE (report-only)'}: {k} {s}")
    print(f"wrote {out}")
    if not res["reference_unchanged"] or res["structural_faults"]:
        return 1  # a changed reference or an unreadable / structurally wrong candidate fails in every mode
    return 0 if res["differences"] == 0 or not strict else 1


if __name__ == "__main__":
    sys.exit(main())
