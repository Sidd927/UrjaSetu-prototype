"""Validate the post-hoc measurement derivation against the engine on every preset (Stage 4 v1.3, 02 section A.8).

For every preset and seed (default: all 21 presets x the 10 BURNED benchmark seeds 20261121-20261130, exploratory
only), executes the paired runs exactly as ``replicate`` does and checks, UNROUNDED, for both the baseline and the
UrjaSetu run:
  1. reconstructed event-end breaches == the engine's reserve_breach flags;
  2. reconstructed restoration ramp/hold counts == RESTORATION_STAGGER audit counts;
  3. derived DC discharge / AC charge / event discharge totals == the engine accumulators;
  4. threshold boundary cases are counted;
  5. (Stage 5B) reconstructed per-home, per-block critical and all-load unserved energy == the engine's per-home
     interruption counts and kWh accumulators and its per-DT, per-block arrays.
Stage 5F (N-01): it also aggregates the paired checkpoint attribution (every S01/S02 checkpoint of every acted event,
U vs the matched baseline at the same block and reserve) and checks its invariants on every pair: U-below-reserve at
S01/S02 equals the observed S01/S02 counts, events with U below reserve equal the observed unique violating events, every
eligible checkpoint has exactly one class, and the strata reconcile. It also aggregates the PRIMARY safety rate (distinct acted home-events violating at event end OR overrun end) with
its checkpoint split, numerators and denominators per mechanism x chemistry stratum, over every pair.
Stage 5H (F-1): it also writes EVERY paired checkpoint record (every S01/S02 checkpoint of every acted event of every
pair: preset, seed, home, event, block, both SOC values, the reserve, the capacity basis, class, deficits, grid state)
to paired_checkpoint_records.jsonl.gz (JSON Lines, keys sorted, gzip with mtime 0, so the same runs give the same
bytes) next to the report, and records its count and uncompressed SHA-256 in the report.
scripts/summarise_paired_attribution.py re-derives every class and total from that file alone.
Also runs the R0 null-control assertion on every seed (events off, restoration ramp off). Writes a report into a
NEW directory runs/derivation_validation/<UTC>-<hex>/ via the safe writer. SIMULATED, synthetic data only.

Stage 5L: ``--harmonic-features`` runs every preset with that time-of-day forecast feature version (default: each
preset's own, which since Stage 5M is tod-harmonics-canonical-v2; the historical v1 must be requested with
``--harmonic-features tod-harmonics-libm-v1``); the version is recorded as ``forecast_harmonic_features``, so
scripts/summarise_paired_attribution.py can check that a derivation and a benchmark used the same version.

Run:  .venv/bin/python scripts/validate_measurement_derivation.py [--seeds 10] [--presets a,b]
                                                                 [--harmonic-features tod-harmonics-canonical-v2]
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time

BURNED_BASE_SEED = 20261121
RECORDS_NAME = "paired_checkpoint_records.jsonl.gz"


def main(argv: list[str] | None = None) -> int:
    from urjasetu.lab import safety_metrics as sm
    from urjasetu.lab.config import list_presets, load_preset
    from urjasetu.lab.measure import measure_pair
    from urjasetu.lab.metrics import compute, flat, null_control_violations, validate
    from urjasetu.lab.orchestration import execute_pair, execute_replicates
    from urjasetu.lab.provenance import invocation_record, utc_now
    from urjasetu.lab.safe_io import new_output_dir
    from urjasetu.lab.time_features import TIME_FEATURE_VERSIONS

    started = utc_now()

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--presets")
    ap.add_argument("--harmonic-features", choices=TIME_FEATURE_VERSIONS, default=None,
                    help="time-of-day forecast feature version; default: each preset's own (tod-harmonics-canonical-v2 "
                         "since Stage 5M); tod-harmonics-libm-v1 reproduces the historical derivation")
    args = ap.parse_args(argv)
    overrides = {"forecast": {"harmonic_features": args.harmonic_features}} if args.harmonic_features else None
    if args.seeds > 30:
        raise SystemExit("exploratory validation is limited to the burned benchmark seed range")
    presets = args.presets.split(",") if args.presets else list_presets()
    worst = {"discharge_max_abs_err_kwh": 0.0, "discharge_max_rel_err": 0.0, "charge_ac_max_abs_err_kwh": 0.0,
             "event_discharge_max_abs_err_kwh": 0.0, "critical_unserved_max_abs_err_kwh": 0.0,
             "dt_critical_unserved_max_abs_err_kwh": 0.0, "unserved_max_abs_err_kwh": 0.0,
             "dt_unserved_energised_max_abs_err_kwh": 0.0}
    totals = {"pairs": 0, "breach_flags_checked": 0, "breach_mismatches": 0, "breach_mismatches_at_boundary": 0,
              "restoration_entries_engine": 0, "restoration_ep4_count_mismatches": 0,
              "restoration_ep3_count_mismatches": 0, "critical_interrupt_count_mismatch_homes": 0,
              "null_control_runs": 0, "null_control_failures": 0}
    paired_all, paired_by_preset, paired_strata = _empty_paired(), {}, {}  # type: ignore[var-annotated]
    paired_failures: list[dict] = []
    record_lines: list[str] = []
    rate_fields = ("called", "acted", "s01_violations", "s02_violations", "forget_windows", "viol_events", "s01_only",
                   "s02_only", "s01_and_s02", "s01_outage_superseded", "outage_superseded_events",
                   "overrun_ended_by_outage_events", "s02_violations_overrun_ended_by_outage", "outage_shortened_events",
                   "viol_events_outage_shortened", "viol_events_not_outage_shortened")
    safety_strata: dict[str, dict[str, int]] = {}
    s04_totals = {"applications_total": 0, "ramp_applications": 0, "ep3_holds": 0, "applications_followed_by_outage": 0,
                  "distinct_next_outages": 0, "paired_harm_events": 0, "s04b_episodes": 0}
    per_preset = {}
    versions_seen: set[str] = set()
    t0 = time.perf_counter()
    for p in presets:
        cfg = load_preset(p, overrides=overrides).model_copy(update={"seed": BURNED_BASE_SEED})
        versions_seen.add(cfg.forecast.harmonic_features)
        pp = {"breach_mismatches": 0, "restoration_mismatches": 0, "null_control_failures": 0}
        for pair in execute_replicates(cfg, args.seeds):
            _m, pd_ = compute(pair.cfg, pair.world, pair.base, pair.urja)
            s = sm.compute(pair.cfg, pair.world, pair.base, pair.urja, pd_)
            for key, st in s["s09_rates"]["strata"].items():
                agg = safety_strata.setdefault(key, dict.fromkeys(rate_fields, 0))
                for f in rate_fields:
                    agg[f] += int(st[f])
            for f in s04_totals:
                s04_totals[f] += int(s["s04_restoration_ramp"][f])
            pcs = s["paired_checkpoints"]["total"]
            inv = _paired_invariant_failures(s)
            paired_failures.extend({"preset": p, "seed": pair.cfg.seed, "failure": x} for x in inv)
            _add_paired(paired_all, pcs)
            _add_paired(paired_by_preset.setdefault(p, _empty_paired()), pcs)
            for key, st in s["paired_checkpoints"]["strata"].items():
                _add_paired(paired_strata.setdefault(key, _empty_paired()), st)
            record_lines.extend(json.dumps({"preset": p, "seed": pair.cfg.seed, **rec}, sort_keys=True,
                                           separators=(",", ":"), allow_nan=False)
                                for rec in s["paired_checkpoints"]["records"])
            for run, der in ((pair.base, pd_.base), (pair.urja, pd_.urja)):
                v = validate(pair.world, run, der)
                for k in ("breach_flags_checked", "breach_mismatches", "breach_mismatches_at_boundary",
                          "restoration_entries_engine", "restoration_ep4_count_mismatches",
                          "restoration_ep3_count_mismatches", "critical_interrupt_count_mismatch_homes"):
                    totals[k] += v[k]
                for k in worst:
                    worst[k] = max(worst[k], v[k])
                pp["breach_mismatches"] += v["breach_mismatches"]
                pp["restoration_mismatches"] += v["restoration_ep4_count_mismatches"] + v["restoration_ep3_count_mismatches"]
                pp["unserved_reconstruction_mismatch_homes"] = (pp.get("unserved_reconstruction_mismatch_homes", 0)
                                                               + v["critical_interrupt_count_mismatch_homes"])
            totals["pairs"] += 1
            # R0 null control on the same seed: events off (validator-max trigger, no announced shortfall), ramp off.
            r0 = pair.cfg.model_copy(update={
                "dispatch": pair.cfg.dispatch.model_copy(update={"trigger_loading": 2.0, "restoration_stagger": False}),
                "grid": pair.cfg.grid.model_copy(update={"shortfall_announced_prob": 0.0})})
            q = execute_pair(r0)
            m0, pd0 = compute(r0, q.world, q.base, q.urja)
            s0 = sm.compute(r0, q.world, q.base, q.urja, pd0)
            led = measure_pair(r0, q.world, q.base, q.urja)
            bad = null_control_violations(q.base, q.urja, led["ledger"], flat(m0), sm.flat(s0), led["econ"])
            totals["null_control_runs"] += 1
            if bad and q.urja.outcomes:
                bad = [f"events occurred despite trigger 2.0 ({len(q.urja.outcomes)} outcomes)", *bad]
            totals["null_control_failures"] += bool(bad)
            pp["null_control_failures"] += bool(bad)
            if bad:
                pp.setdefault("null_control_examples", []).append({"seed": pair.cfg.seed, "violations": bad[:5]})
        per_preset[p] = pp
        print(f"{p:28s} {pp}  ({time.perf_counter() - t0:.0f}s)", flush=True)
    ok = (totals["breach_mismatches"] == 0 and totals["restoration_ep4_count_mismatches"] == 0
          and totals["restoration_ep3_count_mismatches"] == 0 and worst["discharge_max_rel_err"] < 1e-5
          and worst["event_discharge_max_abs_err_kwh"] < 1e-4 and totals["null_control_failures"] == 0
          and totals["critical_interrupt_count_mismatch_homes"] == 0
          and not paired_failures
          and max(worst[k] for k in ("critical_unserved_max_abs_err_kwh", "dt_critical_unserved_max_abs_err_kwh",
                                     "unserved_max_abs_err_kwh", "dt_unserved_energised_max_abs_err_kwh")) < 1e-5)
    records_raw = "".join(line + "\n" for line in record_lines).encode("utf-8")
    for st in safety_strata.values():  # COUNTS only: a rate pooled over different configurations is not meaningful
        st.update({"naive_s01_plus_s02": st["s01_violations"] + st["s02_violations"],
                   "double_counted_by_naive_sum": st["s01_and_s02"]})
    res = {"status": "PASS" if ok else "FAIL", "seeds_per_preset": args.seeds, "base_seed": BURNED_BASE_SEED,
           "forecast_harmonic_features": versions_seen.pop() if len(versions_seen) == 1 else sorted(versions_seen),
           "seed_note": "burned exploratory seeds only", "totals": totals, "worst_errors_unrounded": worst,
           "primary_safety_rate_all_pairs": {"definition": sm.PRIMARY_RATE_DEFINITION, "strata": safety_strata,
                                             "note": "COUNTS pooled over presets and seeds to VALIDATE the counting "
                                                     "only. No pooled rate is given: configurations differ, and "
                                                     "per-configuration rates are in each benchmark preset's "
                                                     "safety_uncertainty (composition guard)"},
           "s04_totals_all_pairs": s04_totals,
           "paired_checkpoints_all_pairs": {
               "interpretation": "matched model comparison (U vs baseline, same home, block and reserve); COUNTS pooled "
                                 "over presets and seeds only to validate the counting, not a pooled effect",
               "totals": paired_all, "strata": paired_strata, "per_preset": paired_by_preset,
               "invariant_failures": paired_failures[:50], "invariant_failure_count": len(paired_failures),
               "records_file": {"name": RECORDS_NAME, "records": len(record_lines),
                                "sha256_uncompressed": hashlib.sha256(records_raw).hexdigest(),
                                "format": "gzip (mtime 0) of JSON Lines; one object per S01/S02 checkpoint; keys "
                                          "sorted; preset and seed plus the paired_checkpoints record",
                                "reproduce_summary": "scripts/summarise_paired_attribution.py"}},
           "per_preset": per_preset, "invocation": invocation_record(started_utc=started)}
    with new_output_dir("derivation_validation") as d:
        d.write_bytes(RECORDS_NAME, gzip.compress(records_raw, compresslevel=9, mtime=0))
        out = d.write_text("derivation_validation.json", json.dumps(res, indent=1, sort_keys=True, default=str))
        d.write_manifest()
    print(json.dumps({"status": res["status"], "totals": totals, "worst_errors_unrounded": worst}, indent=1))
    print(f"wrote {out}")
    return 0 if ok else 1


def _empty_paired() -> dict:
    from urjasetu.lab.paired_checkpoints import CLASSES, GRID_RELATIONS, KINDS

    ck = {k: {"eligible": 0, "valid": 0, "unclassifiable": 0, "urjasetu_below_reserve": 0, "baseline_below_reserve": 0,
              "by_class": dict.fromkeys(CLASSES, 0),
              "shared_severity": {"urjasetu_worse": 0, "equal": 0, "urjasetu_better": 0},
              "delta_deficit_soc_sum_valid": 0.0, "delta_deficit_soc_sum_shared": 0.0, "delta_deficit_kwh_sum_valid": 0.0,
              "grid_relation_by_class": {c: dict.fromkeys(GRID_RELATIONS, 0) for c in CLASSES},
              "outage_shortened": {"eligible": 0, "by_class": dict.fromkeys(CLASSES, 0)},
              "unclassifiable_reasons": {}} for k in KINDS}
    ev = {"acted_events": 0, "events_with_s02_checkpoint": 0, "events_urjasetu_below_reserve": 0,
          "events_baseline_below_reserve": 0, "events_with_class": dict.fromkeys(CLASSES, 0), "events_mixed": 0,
          "events_with_unclassifiable": 0, "events_with_outage_shortened_checkpoint": 0,
          "events_urjasetu_below_by_checkpoints": {"S01_only": 0, "S02_only": 0, "both": 0}, "signatures": {}}
    return {"checkpoints": ck, "events": ev}


def _add_paired(acc: dict, src: dict) -> None:
    """Add one pair's paired summary into an accumulator (nested numeric dicts; signatures and reasons by key)."""
    def add(a: dict, b: dict) -> None:
        for k, v in b.items():
            if isinstance(v, dict):
                add(a.setdefault(k, {}), v)
            elif isinstance(v, int | float) and not isinstance(v, bool):
                a[k] = a.get(k, 0) + v
    add(acc["checkpoints"], src["checkpoints"])
    add(acc["events"], {k: v for k, v in src["events"].items() if k != "note"})


def _paired_invariant_failures(s: dict) -> list[str]:
    t = s["paired_checkpoints"]["total"]
    c1, c2, ev = t["checkpoints"]["S01"], t["checkpoints"]["S02"], t["events"]
    out = []
    if c1["urjasetu_below_reserve"] != s["s01_event_end"]["violations"]:
        out.append("S01 U-below != observed S01")
    if c2["urjasetu_below_reserve"] != s["s02_overrun_end"]["overrun_end_violations"]:
        out.append("S02 U-below != observed S02")
    if ev["events_urjasetu_below_reserve"] != s["s01_s02_event_checkpoints"]["viol_events"]:
        out.append("events U-below != observed unique violating events")
    if ev["events_urjasetu_below_by_checkpoints"]["both"] != s["s01_s02_event_checkpoints"]["s01_and_s02"]:
        out.append("both-checkpoint events != observed S01-and-S02")
    if c1["eligible"] != s["s01_event_end"]["acted"] or c2["eligible"] != s["s02_overrun_end"]["forget_windows"]:
        out.append("eligible checkpoints != acted events / forget windows")
    for name, c in (("S01", c1), ("S02", c2)):
        if sum(c["by_class"].values()) != c["eligible"] or c["valid"] + c["unclassifiable"] != c["eligible"]:
            out.append(f"{name} classes do not partition the eligible checkpoints")
    if sum(ev["signatures"].values()) != ev["acted_events"]:
        out.append("event signatures do not partition the acted events")
    for key, st in s["paired_checkpoints"]["strata"].items():
        if (st["events"]["events_urjasetu_below_reserve"] != s["s09_rates"]["strata"][key]["viol_events"]
                or st["events"]["acted_events"] != s["s09_rates"]["strata"][key]["acted"]):
            out.append(f"stratum {key} does not reconcile with the observed primary rate")
    return out


if __name__ == "__main__":
    sys.exit(main())
