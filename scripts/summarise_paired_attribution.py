"""Reproduce the N-01 paired attribution summary from archived artifacts only (Stage 5H, F-1).

Reads three artifacts of one validation. No simulation is run and no seed is drawn:
  --records     paired_checkpoint_records.jsonl.gz written by scripts/validate_measurement_derivation.py (every S01/S02
                checkpoint of every acted event of every pair, with both SOC values, the reserve, the capacity basis
                and the grid state of both runs)
  --derivation  derivation_validation.json from the SAME invocation (its paired totals, per preset and per stratum)
  --benchmark   benchmark.json from `urjasetu benchmark --seeds 10` (replicate rows and safety_uncertainty)

Independently of ``urjasetu.lab.paired_checkpoints`` (nothing is imported from it), it:
  1. re-classifies every checkpoint from its raw values (below = SOC < r - 1e-9, the engine's convention) and
     recomputes deficits, margins, kWh (x capacity), the severity label and the grid relations, then compares them
     with the stored record;
  2. re-aggregates checkpoint, event (each home-event once), signature, outage-shortened, grid and stratum totals;
  3. checks them against the derivation totals (all pairs, per preset, per stratum) and, for every preset and seed,
     against every ``pc_*`` key of the benchmark row and the OBSERVED S01/S02 counts (the historical figures);
  4. recomputes the seed-clustered paired programme-associated rates (ratio of sums; seed-cluster percentile
     bootstrap, 2,000 resamples, analysis seed 0; one-way ANOVA ICC design effect) and compares them with each
     preset's ``safety_uncertainty``;
  5. (Stage 5L) checks that the benchmark and the derivation used the same time-of-day forecast feature version. The
     historical observed figures (HISTORICAL_REFERENCE) are benchmark-v1 figures: they are checked only for a v1
     benchmark (no ``provenance.forecast_harmonic_features``, or the historical version) and never for another one.

Writes ``paired_attribution_summary.json`` (deterministic: the same inputs give the same bytes) and
``invocation.json`` into a NEW directory runs/paired_attribution_summary/<UTC>-<hex>/ through the safe writer, and
prints the summary's SHA-256. Exit status 1 if any check fails.

SIMULATED, synthetic data. The classes are matched MODEL comparisons, not real-world causal estimates.

Run:  PYTHONPATH=src .venv/bin/python scripts/summarise_paired_attribution.py \
          --records R.jsonl.gz --derivation derivation_validation.json --benchmark benchmark.json
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

PPA = "PAIRED_PROGRAMME_ASSOCIATED_EXPOSURE"
SHARED = "SHARED_RESERVE_EXPOSURE"
IMPROVED = "PAIRED_IMPROVEMENT"
NEITHER = "NEITHER_RUN_BELOW_RESERVE"
UNCLASSIFIABLE = "UNCLASSIFIABLE"
CLASSES = (PPA, SHARED, IMPROVED, NEITHER, UNCLASSIFIABLE)
VALID = (PPA, SHARED, IMPROVED, NEITHER)
SHORT = {PPA: "ppa", SHARED: "shared", IMPROVED: "improved", NEITHER: "neither", UNCLASSIFIABLE: "unclassifiable"}
KINDS = ("S01", "S02")
RELATIONS = ("both_energised", "both_deenergised", "only_urjasetu_deenergised", "only_baseline_deenergised", "unknown")
SEVERITIES = ("urjasetu_worse", "equal", "urjasetu_better")
STRATA = tuple(f"{m}_{c}" for m in ("EP1", "EP2", "EP3", "EP4") for c in ("LA", "LFP"))
BREACH_EPS = 1e-9        # engine.py:123
SEVERITY_TOL = 1e-6      # |dD| <= 1e-6 SOC is equal severity
FLOAT_TOL = 1e-12        # recomputed per-record values
SUM_TOL = 1e-9           # sums over checkpoints (summation order may differ)
ROW_ROUND_TOL = 5e-4 + 1e-12   # benchmark rows publish 3-dp rounded sums
RATE_TOL = 6e-4          # benchmark rates and CIs are 3-dp rounded
BOOTSTRAP_SEED, N_BOOT = 0, 2000
# OBSERVED figures of the 21-preset x 10-burned-seed (20261121-20261130) benchmark since Stage 5D (historical reference).
HISTORICAL_FEATURES = "tod-harmonics-libm-v1"  # Stage 5L: the feature version of the historical figures
HISTORICAL_REFERENCE = {"acted_events": 32426, "s01_violations": 98, "s02_overrun_end_violations": 388,
                        "s01_and_s02_events": 22, "distinct_violating_events": 464, "outage_shortened_events": 3147,
                        "outage_shortened_viol_events": 2}


# ------------------------------------------------------------------------------------------------ per record

def _num(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(float(x))


def _relation(cu: str | None, cb: str | None) -> str:
    if cu is None or cb is None:
        return "unknown"
    off_u, off_b = cu != "energised", cb != "energised"
    if off_u and off_b:
        return "both_deenergised"
    if off_u:
        return "only_urjasetu_deenergised"
    if off_b:
        return "only_baseline_deenergised"
    return "both_energised"


def reclassify(rec: dict[str, Any]) -> list[str]:
    """Re-derive one record from its raw values; return the list of disagreements (empty = consistent)."""
    bad: list[str] = []

    def same(name: str, want: Any) -> None:
        got = rec.get(name)
        if want is None or got is None:
            if want is not got:
                bad.append(f"{name}: stored {got!r}, recomputed {want!r}")
        elif isinstance(want, bool | str):
            if got != want:
                bad.append(f"{name}: stored {got!r}, recomputed {want!r}")
        elif not (_num(got) and abs(float(got) - float(want)) <= FLOAT_TOL):
            bad.append(f"{name}: stored {got!r}, recomputed {want!r}")

    if rec.get("kind") not in KINDS or rec.get("stratum") not in STRATA or rec.get("classification") not in CLASSES:
        return [f"invalid kind/stratum/classification {rec.get('kind')!r}/{rec.get('stratum')!r}/"
                f"{rec.get('classification')!r}"]
    same("grid_relation", _relation(rec.get("cause_urjasetu"), rec.get("cause_baseline")))
    same("grid_relation_preceding", _relation(rec.get("cause_urjasetu_preceding"), rec.get("cause_baseline_preceding")))
    if rec["kind"] == "S01":
        same("outage_shortened", rec.get("end_reason") == "OUTAGE_SUPERSEDED")
    else:
        same("outage_shortened", rec.get("outage_note") == "overrun cut short by an outage")
    su, sb, r, cap = rec.get("soc_urjasetu"), rec.get("soc_baseline"), rec.get("reserve"), rec.get("capacity_kwh")
    raw_ok = (_num(su) and _num(sb) and _num(r) and -1e-6 <= su <= 1 + 1e-6 and -1e-6 <= sb <= 1 + 1e-6
              and 0 < r <= 1)
    if rec["classification"] == UNCLASSIFIABLE:
        if not rec.get("reason"):
            bad.append("UNCLASSIFIABLE without a reason")
        for f in ("below_u", "below_b", "delta_deficit", "severity"):
            same(f, None)
        return bad
    if not raw_ok:
        return [*bad, f"classified {rec['classification']} but raw values are invalid ({su!r}, {sb!r}, {r!r})"]
    bu, bb = su < r - BREACH_EPS, sb < r - BREACH_EPS
    cls = PPA if bu and not bb else SHARED if bu and bb else IMPROVED if bb else NEITHER
    du, db = max(0.0, r - su), max(0.0, r - sb)
    dd = du - db
    sev = "urjasetu_worse" if dd > SEVERITY_TOL else "urjasetu_better" if dd < -SEVERITY_TOL else "equal"
    ok_cap = _num(cap) and cap > 0
    same("classification", cls)
    same("reason", None)
    same("below_u", bu)
    same("below_b", bb)
    same("deficit_u", du)
    same("deficit_b", db)
    same("delta_deficit", dd)
    same("margin_u", su - r)
    same("margin_b", sb - r)
    same("delta_margin", (su - r) - (sb - r))
    same("deficit_u_kwh", du * cap if ok_cap else None)
    same("deficit_b_kwh", db * cap if ok_cap else None)
    same("delta_deficit_kwh", dd * cap if ok_cap else None)
    same("severity", sev)
    return bad


# ------------------------------------------------------------------------------------------------ aggregation

def aggregate(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Checkpoint and event totals, in the layout of the derivation report (each home-event once)."""
    ck: dict[str, Any] = {}
    for kind in KINDS:
        rs = [r for r in records if r["kind"] == kind]
        by_class = {c: sum(1 for r in rs if r["classification"] == c) for c in CLASSES}
        shared = [r for r in rs if r["classification"] == SHARED]
        reasons: dict[str, int] = defaultdict(int)
        for r in rs:
            if r.get("reason"):
                reasons[r["reason"]] += 1
        ck[kind] = {
            "eligible": len(rs), "valid": len(rs) - by_class[UNCLASSIFIABLE], "unclassifiable": by_class[UNCLASSIFIABLE],
            "by_class": by_class,
            "urjasetu_below_reserve": sum(1 for r in rs if r["below_u"] is True),
            "baseline_below_reserve": sum(1 for r in rs if r["below_b"] is True),
            "shared_severity": {s: sum(1 for r in shared if r["severity"] == s) for s in SEVERITIES},
            "delta_deficit_soc_sum_valid": math.fsum(r["delta_deficit"] for r in rs if r["delta_deficit"] is not None),
            "delta_deficit_soc_sum_shared": math.fsum(r["delta_deficit"] for r in shared),
            "delta_deficit_kwh_sum_valid": math.fsum(r["delta_deficit_kwh"] for r in rs
                                                     if r["delta_deficit_kwh"] is not None),
            "grid_relation_by_class": {c: {g: sum(1 for r in rs if r["classification"] == c and r["grid_relation"] == g)
                                           for g in RELATIONS} for c in CLASSES},
            "grid_relation_preceding_by_class": {
                c: {g: sum(1 for r in rs if r["classification"] == c and r["grid_relation_preceding"] == g)
                    for g in RELATIONS} for c in CLASSES},
            "outage_shortened": {"eligible": sum(1 for r in rs if r["outage_shortened"]),
                                 "by_class": {c: sum(1 for r in rs if r["outage_shortened"] and r["classification"] == c)
                                              for c in CLASSES}},
            "unclassifiable_reasons": dict(sorted(reasons.items())),
        }
    events: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        events[(r["preset"], r["seed"], r["h"], r["start_t"])].append(r)
    ev = {"acted_events": len(events), "events_with_s02_checkpoint": 0, "events_urjasetu_below_reserve": 0,
          "events_baseline_below_reserve": 0, "events_with_class": dict.fromkeys(CLASSES, 0), "events_mixed": 0,
          "events_with_unclassifiable": 0, "events_with_outage_shortened_checkpoint": 0,
          "events_urjasetu_below_by_checkpoints": {"S01_only": 0, "S02_only": 0, "both": 0}, "signatures": {}}
    sig: dict[str, int] = defaultdict(int)
    for rs in events.values():
        kinds = [r["kind"] for r in rs]
        if len(set(kinds)) != len(kinds) or "S01" not in kinds:
            raise ValueError(f"home-event {rs[0]['preset']}/{rs[0]['seed']}/{rs[0]['h']}/{rs[0]['start_t']} does not "
                             f"have exactly one S01 and at most one S02 checkpoint: {kinds}")
        by_kind = {r["kind"]: r for r in rs}
        classes = {r["classification"] for r in rs}
        below = sorted(k for k, r in by_kind.items() if r["below_u"] is True)
        ev["events_with_s02_checkpoint"] += "S02" in by_kind
        ev["events_urjasetu_below_reserve"] += bool(below)
        ev["events_baseline_below_reserve"] += any(r["below_b"] is True for r in rs)
        if below:
            ev["events_urjasetu_below_by_checkpoints"]["both" if len(below) == 2 else f"{below[0]}_only"] += 1
        for c in classes:
            ev["events_with_class"][c] += 1
        ev["events_mixed"] += len(classes) > 1
        ev["events_with_unclassifiable"] += UNCLASSIFIABLE in classes
        shortened = any(r["outage_shortened"] for r in rs)
        ev["events_with_outage_shortened_checkpoint"] += shortened
        sig["|".join(f"{k}={by_kind[k]['classification']}" for k in KINDS if k in by_kind)] += 1
    ev["signatures"] = dict(sorted(sig.items()))
    return {"checkpoints": ck, "events": ev}


def _shortened_violating_events(records: list[dict[str, Any]]) -> int:
    """Home-events with an outage-shortened checkpoint AND UrjaSetu below reserve at any checkpoint."""
    events: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        events[(r["preset"], r["seed"], r["h"], r["start_t"])].append(r)
    return sum(1 for rs in events.values()
               if any(r["outage_shortened"] for r in rs) and any(r["below_u"] is True for r in rs))


def flat_row_keys(agg: dict[str, Any], strata: dict[str, dict[str, Any]]) -> dict[str, float]:
    """The 76 pc_* replicate-row keys, recomputed from records (unrounded)."""
    out: dict[str, float] = {}
    for kind in KINDS:
        k, pre = agg["checkpoints"][kind], f"pc_{kind.lower()}"
        out[f"{pre}_eligible"], out[f"{pre}_valid"], out[f"{pre}_unclassifiable"] = (k["eligible"], k["valid"],
                                                                                     k["unclassifiable"])
        for c in VALID:
            out[f"{pre}_{SHORT[c]}"] = k["by_class"][c]
            out[f"{pre}_outage_shortened_{SHORT[c]}"] = k["outage_shortened"]["by_class"][c]
        for s in SEVERITIES:
            out[f"{pre}_shared_{s}"] = k["shared_severity"][s]
        out[f"{pre}_delta_deficit_soc_sum"] = k["delta_deficit_soc_sum_valid"]
        out[f"{pre}_outage_shortened"] = k["outage_shortened"]["eligible"]
        for g in RELATIONS:
            out[f"{pre}_grid_{g}"] = sum(k["grid_relation_by_class"][c][g] for c in CLASSES)
    e = agg["events"]
    out["pc_events_acted"] = e["acted_events"]
    out["pc_events_urjasetu_below"] = e["events_urjasetu_below_reserve"]
    out["pc_events_baseline_below"] = e["events_baseline_below_reserve"]
    for c in CLASSES:
        out[f"pc_events_{SHORT[c]}"] = e["events_with_class"][c]
    out["pc_events_mixed"] = e["events_mixed"]
    out["pc_events_outage_shortened_checkpoint"] = e["events_with_outage_shortened_checkpoint"]
    for key in STRATA:
        se = strata[key]["events"]["events_with_class"]
        for c in (PPA, SHARED, IMPROVED):
            out[f"pc_{key}_events_{SHORT[c]}"] = se[c]
    return {k: float(v) for k, v in out.items()}


def _flatten(d: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(d, dict):
        out: dict[str, Any] = {}
        for k, v in d.items():
            if k != "note":
                out.update(_flatten(v, f"{prefix}{k}."))
        return out
    return {prefix[:-1]: d}


def compare_totals(mine: dict[str, Any], theirs: dict[str, Any], where: str) -> list[str]:
    """Every numeric leaf equal (a key absent on one side counts as 0): ints exactly, float sums within SUM_TOL."""
    a, b = _flatten(mine), _flatten(theirs)
    bad = []
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k, 0), b.get(k, 0)
        if isinstance(x, float) or isinstance(y, float):
            if abs(float(x) - float(y)) > SUM_TOL:
                bad.append(f"{where}.{k}: records {x!r}, derivation {y!r}")
        elif x != y:
            bad.append(f"{where}.{k}: records {x!r}, derivation {y!r}")
    return bad


# ------------------------------------------------------------------------------------------------ seed-cluster rates

def seed_cluster_ratio(num: list[float], den: list[float]) -> tuple[float | None, list[float] | None]:
    n, d = np.asarray(num, float), np.asarray(den, float)
    total = d.sum()
    point = float(n.sum() / total) if total > 0 else None
    if len(n) < 2 or total <= 0:
        return point, None
    idx = np.random.default_rng(BOOTSTRAP_SEED).integers(0, len(n), size=(N_BOOT, len(n)))
    ds = d[idx].sum(axis=1)
    ratios = np.where(ds > 0, n[idx].sum(axis=1) / np.where(ds > 0, ds, 1), np.nan)
    return point, [float(np.nanpercentile(ratios, 2.5)), float(np.nanpercentile(ratios, 97.5))]


def design_effect(successes: list[float], trials: list[float]) -> float:
    y, n = np.asarray(successes, float), np.asarray(trials, float)
    keep = n > 0
    y, n = y[keep], n[keep]
    k, total = len(n), float(n.sum())
    m_bar = total / k if k else 0.0
    if k < 2 or k >= total or y.sum() <= 0:
        return max(m_bar, 1.0)
    p_i, p = y / n, y.sum() / total
    msb = float((n * (p_i - p) ** 2).sum() / (k - 1))
    msw = float((n * p_i * (1 - p_i)).sum() / (total - k))
    n0 = (total - float((n ** 2).sum()) / total) / (k - 1)
    den = msb + (n0 - 1) * msw
    if den <= 0:
        return max(m_bar, 1.0)
    return 1.0 + (m_bar - 1.0) * min(max((msb - msw) / den, 0.0), 1.0)


def _close(a: Any, b: Any, tol: float) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, list) or isinstance(b, list):
        return isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and all(
            _close(x, y, tol) for x, y in zip(a, b, strict=True))
    return abs(float(a) - float(b)) <= tol


# ------------------------------------------------------------------------------------------------ the whole check

def summarise(records: list[dict[str, Any]], derivation: dict[str, Any] | None, benchmark: dict[str, Any],
              inputs: dict[str, Any] | None = None) -> dict[str, Any]:
    """The full summary and its checks. Pure: same inputs, same output."""
    checks: dict[str, dict[str, Any]] = {}

    def check(name: str, failures: list[str]) -> None:
        checks[name] = {"pass": not failures, "failures": len(failures), "examples": failures[:10]}

    recls = []
    for i, r in enumerate(records):
        recls += [f"record {i} ({r.get('preset')}/{r.get('seed')}/h{r.get('h')}/t{r.get('start_t')}/{r.get('kind')}): "
                  f"{x}" for x in reclassify(r)]
    check("every record re-derives from its raw values", recls)

    by_pair: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_pair[(r["preset"], int(r["seed"]))].append(r)
    total = aggregate(records)
    presets = sorted({p for p, _ in by_pair})
    per_preset = {p: aggregate([r for r in records if r["preset"] == p]) for p in presets}
    per_stratum = {k: aggregate([r for r in records if r["stratum"] == k]) for k in STRATA}

    # benchmark rows, per preset and seed: every pc_* key and the observed counts
    rows_bad, obs_bad, coverage_bad = [], [], []
    observed = defaultdict(int)
    bench_pairs = set()
    no_event_rows: dict[tuple[str, int], float] = {}
    for p, pr in sorted(benchmark["presets"].items()):
        for row in pr["rows"]:
            seed = int(row["seed"])
            bench_pairs.add((p, seed))
            if (p, seed) not in by_pair:
                no_event_rows[(p, seed)] = float(row.get("pc_events_acted", -1))
            rs = by_pair.get((p, seed), [])
            agg = aggregate(rs)
            strata = {k: aggregate([r for r in rs if r["stratum"] == k]) for k in STRATA}
            want = flat_row_keys(agg, strata)
            have = {k: v for k, v in row.items() if k.startswith("pc_")}
            if set(have) != set(want):
                rows_bad.append(f"{p}/{seed}: pc_ key sets differ: {sorted(set(have) ^ set(want))[:5]}")
            for k, v in want.items():
                tol = ROW_ROUND_TOL if k.endswith("delta_deficit_soc_sum") else 0.0
                if k in have and abs(float(have[k]) - v) > tol:
                    rows_bad.append(f"{p}/{seed}: {k} row {have[k]!r}, records {v!r}")
            c1, c2, e = agg["checkpoints"]["S01"], agg["checkpoints"]["S02"], agg["events"]
            s01_below_shortened = sum(1 for r in rs if r["kind"] == "S01" and r["outage_shortened"] and r["below_u"])
            shortened_viol = _shortened_violating_events(rs)
            pairs_obs = [
                ("s01_acted", c1["eligible"]), ("s01_violations", c1["urjasetu_below_reserve"]),
                ("s02_forget_windows", c2["eligible"]),
                ("s02_overrun_end_violations", c2["urjasetu_below_reserve"]),
                ("s01_s02_viol_events", e["events_urjasetu_below_reserve"]),
                ("s01_only_events", e["events_urjasetu_below_by_checkpoints"]["S01_only"]),
                ("s02_only_events", e["events_urjasetu_below_by_checkpoints"]["S02_only"]),
                ("s01_and_s02_events", e["events_urjasetu_below_by_checkpoints"]["both"]),
                ("outage_superseded_events", c1["outage_shortened"]["eligible"]),
                ("s02_windows_ended_by_outage", c2["outage_shortened"]["eligible"]),
                ("outage_shortened_events", e["events_with_outage_shortened_checkpoint"]),
                ("outage_shortened_viol_events", shortened_viol),
                ("s01_outage_superseded_violations", s01_below_shortened)]
            for k in STRATA:
                se = strata[k]["events"]
                pairs_obs += [(f"s09_{k}_acted", se["acted_events"]), (f"s09_{k}_viol_events",
                                                                       se["events_urjasetu_below_reserve"])]
            for k, v in pairs_obs:
                if float(row[k]) != float(v):
                    obs_bad.append(f"{p}/{seed}: observed {k} = {row[k]!r}, records give {v!r}")
            for k in ("s01_acted", "s01_violations", "s02_overrun_end_violations", "s01_and_s02_events",
                      "s01_s02_viol_events", "outage_shortened_events", "outage_shortened_viol_events"):
                observed[k] += int(row[k])
    # A pair with no acted event has no checkpoint and therefore no record; its row must then show zero acted events.
    if set(by_pair) - bench_pairs:
        coverage_bad.append(f"pairs in the records but not in the benchmark: {sorted(set(by_pair) - bench_pairs)[:5]}")
    coverage_bad += [f"{p}/{s}: no records but the row has pc_events_acted = {v}" for (p, s), v in
                     sorted(no_event_rows.items()) if v != 0.0]
    check("records cover every benchmark pair that has an acted event (the others show zero)", coverage_bad)
    check("every pc_* key of every benchmark row equals the records", rows_bad)
    check("observed S01/S02 counts of every benchmark row equal the records", obs_bad)

    historical = {"acted_events": observed["s01_acted"], "s01_violations": observed["s01_violations"],
                  "s02_overrun_end_violations": observed["s02_overrun_end_violations"],
                  "s01_and_s02_events": observed["s01_and_s02_events"],
                  "distinct_violating_events": observed["s01_s02_viol_events"],
                  "outage_shortened_events": observed["outage_shortened_events"],
                  "outage_shortened_viol_events": observed["outage_shortened_viol_events"]}
    burned = (len(benchmark["presets"]) == 21
              and all(pr["seeds"] == list(range(20261121, 20261131)) for pr in benchmark["presets"].values()))
    # Stage 5L: the historical figures belong to benchmark-v1 (the historical time-of-day features). A benchmark made
    # with another feature version is a different implementation version: its figures are reported, never checked
    # against (or presented as) the historical ones.
    features = benchmark.get("provenance", {}).get("forecast_harmonic_features", HISTORICAL_FEATURES)
    historical_applies = burned and features == HISTORICAL_FEATURES
    if historical_applies:
        check("historical observed figures unchanged (21 presets x burned seeds 20261121-20261130)",
              [f"{k}: {historical[k]} != {v}" for k, v in HISTORICAL_REFERENCE.items() if historical[k] != v])

    # derivation totals of the same invocation
    if derivation is not None:
        pc = derivation["paired_checkpoints_all_pairs"]
        dbad = compare_totals(total, pc["totals"], "all_pairs")
        dbad += [x for p in presets for x in compare_totals(per_preset[p], pc["per_preset"].get(p, {}), f"preset {p}")]
        dbad += [x for k in STRATA for x in compare_totals(per_stratum[k], pc["strata"].get(k, {}), f"stratum {k}")]
        if pc.get("invariant_failure_count") != 0 or derivation.get("status") != "PASS":
            dbad.append(f"derivation status {derivation.get('status')}, paired invariant failures "
                        f"{pc.get('invariant_failure_count')}")
        rf = pc.get("records_file", {})
        if inputs is not None and (rf.get("records") != len(records)
                                   or rf.get("sha256_uncompressed") != inputs.get("records_sha256_uncompressed")):
            dbad.append(f"records file does not match the one the derivation declared: {rf}")
        check("records reproduce the derivation totals (all pairs, per preset, per stratum)", dbad)

    # seed-clustered paired rates
    rates: dict[str, dict[str, Any]] = {}
    rate_bad = []
    for p, pr in sorted(benchmark["presets"].items()):
        seeds = [int(row["seed"]) for row in pr["rows"]]
        rates[p] = {}
        for k in STRATA:
            ev_seed = [aggregate([r for r in by_pair.get((p, s), []) if r["stratum"] == k])["events"] for s in seeds]
            num = [float(e["events_with_class"][PPA]) for e in ev_seed]
            den = [float(e["acted_events"]) for e in ev_seed]
            point, ci = seed_cluster_ratio(num, den)
            zero = sum(den) > 0 and sum(num) == 0
            mine = {"per_seed": num, "acted_per_seed": den, "numerator": sum(num), "denominator": sum(den),
                    "per_1000_point": 1000 * point if point is not None else None,
                    "per_1000_ci95_seed_bootstrap": [1000 * x for x in ci] if ci and not zero else None,
                    "design_effect": design_effect(num, den),
                    "shared_events": float(sum(e["events_with_class"][SHARED] for e in ev_seed)),
                    "improved_events": float(sum(e["events_with_class"][IMPROVED] for e in ev_seed))}
            rates[p][k] = mine
            su = pr["safety_uncertainty"]["strata"][k]
            pub = su["paired_programme_associated_events"]
            pairs_cmp = [("per_seed", pub["per_seed"], num, 0.0), ("acted_per_seed", su["acted_per_seed"], den, 0.0),
                         ("numerator", pub["numerator"], mine["numerator"], 0.0),
                         ("denominator", pub["denominator"], mine["denominator"], 0.0),
                         ("per_1000_point", pub["per_1000_point"], mine["per_1000_point"], RATE_TOL),
                         ("per_1000_ci95", pub["per_1000_ci95_seed_bootstrap"], mine["per_1000_ci95_seed_bootstrap"],
                          RATE_TOL),
                         ("deff", pub["design_effect"]["deff"], mine["design_effect"], RATE_TOL),
                         ("shared_events", pub["shared_events"], mine["shared_events"], 0.0),
                         ("improved_events", pub["improved_events"], mine["improved_events"], 0.0)]
            rate_bad += [f"{p}/{k}: {n} published {a!r}, recomputed {b!r}" for n, a, b, t in pairs_cmp
                         if not _close(a, b, t)]
    check("seed-clustered paired rates, CIs and design effects reproduce", rate_bad)

    fps = {}
    inv = benchmark.get("provenance", {}).get("invocation", {}).get("versions", {})
    fps["benchmark"] = {k: inv.get(k) for k in ("physics_fp", "orchestration_fp", "measurement_fp", "harness_fp",
                                                "bundle_schema")}
    if derivation is not None:
        dv = derivation.get("invocation", {}).get("versions", {})
        fps["derivation"] = {k: dv.get(k) for k in fps["benchmark"]}
        check("benchmark and derivation were produced by the same code (fingerprints, schema)",
              [] if fps["derivation"] == fps["benchmark"] else [f"{fps['benchmark']} != {fps['derivation']}"])
        dfeat = derivation.get("forecast_harmonic_features", HISTORICAL_FEATURES)
        check("benchmark and derivation used the same time-of-day feature version",
              [] if dfeat == features else [f"benchmark {features!r} != derivation {dfeat!r}"])

    ok = all(c["pass"] for c in checks.values())
    return {
        "status": "PASS" if ok else "FAIL",
        "provenance": "SIMULATED, synthetic; matched model comparisons, not real-world causal estimates",
        "method": "re-derived from the per-checkpoint records alone by scripts/summarise_paired_attribution.py "
                  "(no urjasetu.lab.paired_checkpoints import), then checked against the derivation totals and the "
                  "benchmark rows",
        "inputs": inputs or {}, "fingerprints": fps, "pairs": len(bench_pairs), "pairs_with_checkpoints": len(by_pair),
        "pairs_without_acted_events": len(no_event_rows), "records": len(records),
        "checks": checks,
        "all_pairs_COUNTS_ONLY": {**total, "note": "COUNTS pooled over presets and seeds to validate the counting "
                                                   "only, not a pooled effect"},
        "forecast_harmonic_features": features,
        "historical_observed": {"from_benchmark_rows": historical,
                                "reference": HISTORICAL_REFERENCE if historical_applies else None,
                                "note": None if historical_applies or not burned else
                                f"not compared: the historical figures are benchmark-v1 ({HISTORICAL_FEATURES}); this "
                                f"benchmark used {features!r}, a different implementation version"},
        "per_preset": per_preset, "per_stratum": per_stratum,
        "safety_uncertainty_paired_by_preset": rates,
    }


def load_records(path: Path) -> tuple[list[dict[str, Any]], bytes]:
    raw = gzip.decompress(path.read_bytes())
    return [json.loads(line) for line in raw.decode("utf-8").splitlines() if line], raw


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main(argv: list[str] | None = None) -> int:
    from urjasetu.lab.provenance import invocation_record, utc_now
    from urjasetu.lab.safe_io import new_output_dir

    started = utc_now()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--records", required=True, type=Path)
    ap.add_argument("--derivation", required=True, type=Path)
    ap.add_argument("--benchmark", required=True, type=Path)
    args = ap.parse_args(argv)
    records, raw = load_records(args.records)
    dbytes, bbytes = args.derivation.read_bytes(), args.benchmark.read_bytes()
    inputs = {"records_sha256": _sha(args.records.read_bytes()), "records_sha256_uncompressed": _sha(raw),
              "derivation_sha256": _sha(dbytes), "benchmark_sha256": _sha(bbytes)}
    summary = summarise(records, json.loads(dbytes), json.loads(bbytes), inputs)
    text = json.dumps(summary, indent=1, sort_keys=True, allow_nan=False)
    with new_output_dir("paired_attribution_summary") as d:
        out = d.write_text("paired_attribution_summary.json", text)
        d.write_text("invocation.json", json.dumps(
            {"invocation": invocation_record(started_utc=started), "inputs_as_given": {
                "records": str(args.records), "derivation": str(args.derivation), "benchmark": str(args.benchmark)}},
            indent=1, sort_keys=True, default=str))
        d.write_manifest({"command": "scripts/summarise_paired_attribution.py"})
    print(json.dumps({"status": summary["status"], "pairs": summary["pairs"],
                      "pairs_with_checkpoints": summary["pairs_with_checkpoints"], "records": summary["records"],
                      "checks": {k: v["pass"] for k, v in summary["checks"].items()},
                      "historical_observed": summary["historical_observed"]["from_benchmark_rows"]}, indent=1))
    print(f"summary sha256 {_sha(text.encode('utf-8'))}")
    print(f"wrote {out}")
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
