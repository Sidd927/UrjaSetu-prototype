#!/usr/bin/env python3
"""Stage 5K: offline analysis of the cross-platform divergence (NON-PRODUCTION diagnostic tool).

Everything here is SIMULATED on SYNTHETIC data. Nothing is real grid data or grid export. Platform-specific results
are never pooled and execution environments are never treated as independent seeds.

Subcommands
  reconcile   From ARCHIVED outputs only (no execution): the reference-Mac and Linux benchmark.json files, their
              paired-checkpoint records and (optionally) the two Stage 5K traces. Reproduces both platforms'
              aggregate safety figures, decomposes the legacy regression's VALUE differences (rows, statistics,
              verdict counts) and attributes every differing row to its forecast, and reconciles acted and violating
              events one by one.
  replay-ops  Runs THIS platform's engine (reference Mac) twice per pair: once with the Mac season forecast and once
              with the Linux season forecast, both frozen bit for bit from the traces. Compares forecasts, threshold
              crossings, plans, eligibility, dispatch, transformer loading, outcomes, S01/S02 and rows; checks that
              the Linux-forecast replay reproduces the archived Linux benchmark row exactly.
  sensitivity Decision-boundary sensitivity on the predeclared subset-n (normal x 10 burned seeds): the Mac forecast
              is shifted by a fixed additive offset (both signs) and re-run through the engine; decision and outcome
              changes are counted for each offset. DIAGNOSTIC only; no production parameter is changed.

Outputs go to a NEW directory ``runs/stage5k_analysis/<UTC>-<hex>/`` through the lab's safe writer.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import stage5k_platform_trace as tr  # noqa: E402  (sibling diagnostic module)

# The Stage 5K archives are traces of the HISTORICAL time-of-day features; their forecast tags include the version, so
# the configurations replayed against them request v1 explicitly (Stage 5M: v2 is the default for new runs).
HISTORICAL_FEATURES = {"forecast": {"harmonic_features": "tod-harmonics-libm-v1"}}

AGG_KEYS = {"acted_events": "s01_acted", "s01_violations": "s01_violations",
            "s02_violations": "s02_overrun_end_violations", "both_checkpoints_events": "s01_and_s02_events",
            "distinct_violating_events": "s01_s02_viol_events", "outage_shortened_events": "outage_shortened_events",
            "outage_shortened_violating_events": "outage_shortened_viol_events",
            "reserve_breaches": "reserve_breaches", "home_events_called": "home_events_called"}


def _load_json(p: Path) -> Any:
    return json.loads(p.read_text())


def _records(p: Path) -> list[dict[str, Any]]:
    with gzip.open(p, "rt") as f:
        return [json.loads(line) for line in f]


# ------------------------------------------------------------------------------------------------ reconcile

def aggregate(bench: dict[str, Any]) -> dict[str, Any]:
    tot = {k: 0 for k in AGG_KEYS}
    for p in bench["presets"].values():
        for r in p["rows"]:
            for k, rk in AGG_KEYS.items():
                tot[k] += int(r[rk])
    return tot


def legacy_values(bench: dict[str, Any]) -> dict[tuple[str, ...], Any]:
    """The values the Stage 5J regression checker's VALUE tier compares: every legacy row value and verdict, every
    legacy statistic, and the verdict counts (21 x 10 x 22 + 21 x 21 x 10 + 21 x 3 = 9,093)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import check_legacy_regression as clr  # type: ignore[import-not-found]

    keys = list(clr.LEGACY_ROW_KEYS) if hasattr(clr, "LEGACY_ROW_KEYS") else None
    if keys is None:
        raise SystemExit("check_legacy_regression.LEGACY_ROW_KEYS not found")
    stat_fields = list(clr.STAT_FIELDS) if hasattr(clr, "STAT_FIELDS") else None
    out: dict[tuple[str, ...], Any] = {}
    for pname, p in bench["presets"].items():
        for r in p["rows"]:
            for k in keys:
                out[("row", pname, str(r["seed"]), k)] = r[k]
            out[("row", pname, str(r["seed"]), "verdict")] = r["verdict"]
        for k in keys:
            for fld in (stat_fields or sorted(p["stats"][k])):
                out[("stat", pname, k, fld)] = p["stats"][k][fld]
        for v in ("NET BENEFIT", "NET HARM", "NO MATERIAL CHANGE"):
            out[("verdict_count", pname, v)] = p["verdicts"].get(v, 0)
    return out


def _num_diff(a: Any, b: Any) -> tuple[float, float]:
    if isinstance(a, list):
        d = [_num_diff(x, y) for x, y in zip(a, b, strict=True)]
        return max(x[0] for x in d), max(x[1] for x in d)
    if isinstance(a, str) or isinstance(b, str) or a is None or b is None:
        return (math.nan, math.nan)
    d = abs(float(a) - float(b))
    den = max(abs(float(a)), abs(float(b)))
    return d, (d / den if den > 0 else 0.0)


def reconcile(args: argparse.Namespace) -> dict[str, Any]:
    bm, bl = _load_json(args.mac_benchmark), _load_json(args.linux_benchmark)
    out: dict[str, Any] = {"label": "SIMULATED; synthetic data; platform-specific results, never pooled",
                           "inputs": {k: str(v) for k, v in vars(args).items() if isinstance(v, Path)}}
    am, al = aggregate(bm), aggregate(bl)
    out["aggregate"] = {"reference_mac": am, "linux": al, "linux_minus_mac": {k: al[k] - am[k] for k in am}}

    # forecast status per (seed, config) from the traces
    fc_status: dict[str, dict[str, Any]] = {}
    pair_tag: dict[tuple[str, int], str] = {}
    if args.mac_trace and args.linux_trace:
        tm, tl = tr.load_dir(args.mac_trace)["trace"], tr.load_dir(args.linux_trace)["trace"]
        for p in tm["pairs"]:
            pair_tag[(p["preset"], p["seed"])] = p["forecast"]
        for tag, fm in tm["forecasts"].items():
            fl = tl["forecasts"].get(tag)
            if fl is None:
                continue
            ds = tr.diff_stats(tm["arrays"][f"{tag}/p50"], tl["arrays"][f"{tag}/p50"])
            fc_status[tag] = {"selected": [fm["selected_model"], fl["selected_model"]],
                              "p50_identical": ds["n_diff"] == 0, "p50_max_abs_kw": ds.get("max_abs", 0.0),
                              "p50_n_diff": ds["n_diff"]}
        out["forecasts"] = fc_status

    # per-pair row comparison and attribution
    pairs: dict[str, Any] = {}
    cls_counter: Counter[str] = Counter()
    for pname in bm["presets"]:
        for rm, rl in zip(bm["presets"][pname]["rows"], bl["presets"][pname]["rows"], strict=True):
            seed = rm["seed"]
            diff = sorted(k for k in rm if rm[k] != rl.get(k))
            tag = pair_tag.get((pname, seed))
            st = fc_status.get(tag or "", {})
            if not diff:
                c = "identical row"
            elif diff and all(k.startswith("m_valid_") for k in diff):
                c = "only unrounded validation-error keys differ"
            elif st and not st["p50_identical"]:
                c = "row differs; season forecast differs"
            elif st:
                c = "row differs; season forecast IDENTICAL"
            else:
                c = "row differs; forecast status unknown"
            cls_counter[c] += 1
            pairs[f"{pname}/{seed}"] = {"class": c, "keys_differing": len(diff), "forecast": tag,
                                        "forecast_status": st or None,
                                        "agg_delta": {k: int(rl[rk]) - int(rm[rk]) for k, rk in AGG_KEYS.items()
                                                      if rl[rk] != rm[rk]}}
    out["pairs"] = pairs
    out["pair_classes"] = dict(cls_counter)
    # identical forecast -> identical row?
    if fc_status:
        ident_fc = [v for v in pairs.values() if v["forecast_status"] and v["forecast_status"]["p50_identical"]]
        out["pairs_with_identical_forecast"] = {"n": len(ident_fc),
                                                "rows_identical": sum(v["class"] == "identical row" for v in ident_fc),
                                                "classes": dict(Counter(v["class"] for v in ident_fc))}

    # legacy value decomposition against the PUBLISHED reference (what check_legacy_regression.py compares)
    ref = _load_json(args.reference_benchmark)
    vr, vm, vl = legacy_values(ref), legacy_values(bm), legacy_values(bl)
    assert set(vm) == set(vl) == set(vr)
    out["mac_benchmark_vs_published_reference_differences"] = sum(vr[k] != vm[k] for k in vr)
    vm = vr
    by_comp: Counter[str] = Counter()
    by_key: dict[str, dict[str, Any]] = defaultdict(lambda: {"differences": 0, "max_abs": 0.0, "max_rel": 0.0})
    by_pair_class: Counter[str] = Counter()
    stats_presets_with_row_diff = set()
    for k in vm:
        if vm[k] == vl[k]:
            continue
        comp = k[0]
        by_comp[comp] += 1
        key = k[3] if comp == "row" else (k[2] if comp == "stat" else "verdict_count")
        d, rel = _num_diff(vm[k], vl[k])
        e = by_key[key]
        e["differences"] += 1
        if not math.isnan(d):
            e["max_abs"] = max(e["max_abs"], d)
            e["max_rel"] = max(e["max_rel"], rel)
        if comp == "row":
            by_pair_class[pairs[f"{k[1]}/{k[2]}"]["class"]] += 1
            stats_presets_with_row_diff.add(k[1])
    stat_presets = {k[1] for k in vm if k[0] == "stat" and vm[k] != vl[k]}
    vc_presets = {k[1] for k in vm if k[0] == "verdict_count" and vm[k] != vl[k]}
    out["legacy_values"] = {
        "values_compared": len(vm), "differences": sum(by_comp.values()), "by_component": dict(by_comp),
        "by_key": dict(sorted(by_key.items())), "row_differences_by_pair_class": dict(by_pair_class),
        "presets_with_stat_differences": sorted(stat_presets),
        "stat_differences_only_in_presets_with_row_differences": stat_presets <= stats_presets_with_row_diff,
        "verdict_count_differences_only_in_presets_with_row_differences": vc_presets <= stats_presets_with_row_diff,
    }

    # event-level reconciliation from the paired-checkpoint records
    if args.mac_records and args.linux_records:
        out["events"] = reconcile_events(_records(args.mac_records), _records(args.linux_records), pairs)
    return out


def _events(recs: list[dict[str, Any]]) -> dict[tuple[str, int, int, int], dict[str, Any]]:
    ev: dict[tuple[str, int, int, int], dict[str, Any]] = {}
    for r in recs:
        k = (r["preset"], r["seed"], r["h"], r["start_t"])
        e = ev.setdefault(k, {"S01": None, "S02": None, "end_reason": r.get("end_reason"), "stratum": r.get("stratum")})
        e[r["kind"]] = {"below_u": r["below_u"], "class": r["classification"], "soc_u": r["soc_urjasetu"],
                        "reserve": r["reserve"], "outage_shortened": r["outage_shortened"]}
    return ev


def _violating(e: dict[str, Any]) -> bool:
    return any(e[k] and e[k]["below_u"] for k in ("S01", "S02"))


def reconcile_events(rm: list[dict[str, Any]], rl: list[dict[str, Any]], pairs: dict[str, Any]) -> dict[str, Any]:
    em, el = _events(rm), _events(rl)
    km, kl = set(em), set(el)
    both = km & kl
    out: dict[str, Any] = {
        "records": [len(rm), len(rl)], "acted_events": [len(km), len(kl)],
        "events_mac_only": len(km - kl), "events_linux_only": len(kl - km), "events_both": len(both)}
    viol_m = {k for k in km if _violating(em[k])}
    viol_l = {k for k in kl if _violating(el[k])}
    s01m = {k for k in km if em[k]["S01"] and em[k]["S01"]["below_u"]}
    s01l = {k for k in kl if el[k]["S01"] and el[k]["S01"]["below_u"]}
    s02m = {k for k in km if em[k]["S02"] and em[k]["S02"]["below_u"]}
    s02l = {k for k in kl if el[k]["S02"] and el[k]["S02"]["below_u"]}
    out["violating_events"] = {
        "mac": len(viol_m), "linux": len(viol_l), "violating_on_both": len(viol_m & viol_l),
        "violating_mac_only__event_absent_on_linux": len(viol_m - kl),
        "violating_mac_only__event_present_on_linux_not_violating": len((viol_m - viol_l) & kl),
        "violating_linux_only__event_absent_on_mac": len(viol_l - km),
        "violating_linux_only__event_present_on_mac_not_violating": len((viol_l - viol_m) & km)}
    out["s01"] = {"mac": len(s01m), "linux": len(s01l), "both": len(s01m & s01l),
                  "mac_only_absent_on_linux": len(s01m - kl), "linux_only_absent_on_mac": len(s01l - km),
                  "mac_only_present_on_linux": len((s01m - s01l) & kl), "linux_only_present_on_mac": len((s01l - s01m) & km)}
    out["s02"] = {"mac": len(s02m), "linux": len(s02l), "both": len(s02m & s02l),
                  "mac_only_absent_on_linux": len(s02m - kl), "linux_only_absent_on_mac": len(s02l - km),
                  "mac_only_present_on_linux": len((s02m - s02l) & kl), "linux_only_present_on_mac": len((s02l - s02m) & km)}
    # common events: does anything about them differ?
    changed = [k for k in both if canon_ev(em[k]) != canon_ev(el[k])]
    cls_changes: Counter[str] = Counter()
    for k in changed:
        for kind in ("S01", "S02"):
            a, b = em[k][kind], el[k][kind]
            ca = a["class"] if a else "none"
            cb = b["class"] if b else "none"
            if ca != cb:
                cls_changes[f"{kind}: {ca} -> {cb}"] += 1
    out["common_events_identical"] = len(both) - len(changed)
    out["common_events_changed"] = len(changed)
    out["common_events_classification_changes"] = dict(cls_changes)
    # events per pair class
    per_class: dict[str, Counter[str]] = defaultdict(Counter)
    for k in km | kl:
        c = pairs.get(f"{k[0]}/{k[1]}", {}).get("class", "?")
        per_class[c]["mac_only" if k not in kl else ("linux_only" if k not in km else "both")] += 1
    out["events_by_pair_class"] = {c: dict(v) for c, v in per_class.items()}
    # the violating-event changes, listed (they are few; never averaged away)
    listing = []
    for k in sorted(viol_m ^ viol_l):
        listing.append({"preset": k[0], "seed": k[1], "h": k[2], "start_t": k[3],
                        "mac": summarise_ev(em.get(k)), "linux": summarise_ev(el.get(k)),
                        "pair_class": pairs.get(f"{k[0]}/{k[1]}", {}).get("class")})
    out["violating_event_changes"] = listing
    return out


def canon_ev(e: dict[str, Any]) -> str:
    return json.dumps(e, sort_keys=True)


def summarise_ev(e: dict[str, Any] | None) -> Any:
    if e is None:
        return "event absent (not acted on this platform)"
    return {k: (None if e[k] is None else {"below": e[k]["below_u"], "class": e[k]["class"],
                                            "soc_u": e[k]["soc_u"], "reserve": e[k]["reserve"]})
            for k in ("S01", "S02")} | {"end_reason": e["end_reason"], "stratum": e["stratum"]}


# ------------------------------------------------------------------------------------------------ replay-ops

def _plan_view(plans: list[Any], ids: list[str]) -> dict[int, dict[str, Any]]:
    out = {}
    for p in plans:
        out[p.day] = {"status": p.status, "window": tuple(p.window) if p.window else None,
                      "selected": {(hp.h, hp.start_block, hp.end_block) for hp in p.selected},
                      "vetoes": len(p.vetoes),
                      "decisions": {r["h"]: (r["decision"], tuple(x["code"] for x in r.get("reasons", [])))
                                    for r in p.decisions},
                      "dt_required_kw": p.dt_required_kw, "dt_target_kw": p.dt_target_kw}
    return out


ACTED_END = {"COMPLETED", "OPT_OUT", "RESERVE_REACHED", "ESTOP", "OUTAGE_SUPERSEDED"}


def compare_operations(cfg: Any, world: Any, fa: Any, fb: Any, ua: Any, ub: Any) -> dict[str, Any]:
    """Operational differences between two UrjaSetu runs that share one World and differ only in the forecast."""
    from urjasetu.lab.config import BLOCKS_PER_DAY

    rating = world.dt_rating_kw(cfg)
    w0, w1 = cfg.dispatch.window_start_block, cfg.dispatch.window_end_block
    trig, targ = cfg.dispatch.trigger_loading * rating, cfg.dispatch.target_loading * rating
    pa = fa.season_p90 if cfg.dispatch.risk_quantile == "p90" else fa.season_p50
    pb = fb.season_p90 if cfg.dispatch.risk_quantile == "p90" else fb.season_p50
    o: dict[str, Any] = {"forecast": tr.diff_stats(pa, pb)}
    wa, wb = pa[:, :, w0:w1], pb[:, :, w0:w1]
    cross_trig = (wa > trig) != (wb > trig)
    cross_targ = (wa > targ) != (wb > targ)
    o["trigger_crossings_window_cells"] = int(cross_trig.sum())
    o["target_crossings_window_cells"] = int(cross_targ.sum())
    trip_a, trip_b = (wa > trig).any(axis=(1, 2)), (wb > trig).any(axis=(1, 2))
    o["trip_risk_days_flipped"] = [int(d) for d in np.flatnonzero(trip_a != trip_b)]
    if cross_trig.any():  # how close were the forecasts to the trigger where they crossed it
        dist = np.minimum(np.abs(wa - trig), np.abs(wb - trig))[cross_trig]
        o["trigger_crossing_distance_kw"] = {"min": float(dist.min()), "median": float(np.median(dist)),
                                             "max": float(dist.max())}
    # near-threshold mass on the Mac forecast, independent of the other platform
    o["mac_window_cells_within_1kw_of_trigger"] = int((np.abs(wa - trig) < 1.0).sum())
    o["mac_window_cells_within_0.1kw_of_trigger"] = int((np.abs(wa - trig) < 0.1).sum())
    va, vb = _plan_view(ua.plans, world.pop.hh_id), _plan_view(ub.plans, world.pop.hh_id)
    days = sorted(set(va) | set(vb))
    status_flip = [d for d in days if va.get(d, {}).get("status") != vb.get(d, {}).get("status")]
    window_diff = [d for d in days if va.get(d, {}).get("window") != vb.get(d, {}).get("window")]
    sel_a = {(d, *s) for d in va for s in va[d]["selected"]}
    sel_b = {(d, *s) for d in vb for s in vb[d]["selected"]}
    hh_a = {(d, s[0]) for d in va for s in va[d]["selected"]}
    hh_b = {(d, s[0]) for d in vb for s in vb[d]["selected"]}
    dec_changes: Counter[str] = Counter()
    elig_changes = 0
    for d in days:
        da, db = va.get(d, {}).get("decisions", {}), vb.get(d, {}).get("decisions", {})
        for h in set(da) | set(db):
            x, y = da.get(h, ("absent", ())), db.get(h, ("absent", ()))
            if x[0] != y[0]:
                dec_changes[f"{x[0]} -> {y[0]}"] += 1
                if (x[0] == "EXCLUDED") != (y[0] == "EXCLUDED"):
                    elig_changes += 1
    o.update({"event_status_days_flipped": status_flip, "window_days_differing": window_diff,
              "event_days": [sum(v["status"] == "EVENT" for v in va.values()),
                             sum(v["status"] == "EVENT" for v in vb.values())],
              "selected_household_slots": [len(sel_a), len(sel_b)], "selected_slots_common": len(sel_a & sel_b),
              "selected_household_days": [len(hh_a), len(hh_b)], "selected_household_days_common": len(hh_a & hh_b),
              "decision_changes": dict(dec_changes), "eligibility_changes": elig_changes})
    acted_a = {(x["h"], x["start_t"]) for x in ua.outcomes if x["end_reason"] in ACTED_END}
    acted_b = {(x["h"], x["start_t"]) for x in ub.outcomes if x["end_reason"] in ACTED_END}
    o["acted_events"] = [len(acted_a), len(acted_b)]
    o["acted_events_common"] = len(acted_a & acted_b)
    o["acted_to_not_acted"] = len(acted_a - acted_b)
    o["not_acted_to_acted"] = len(acted_b - acted_a)
    o["reserve_breaches"] = [int(ua.home["reserve_breaches"].sum()), int(ub.home["reserve_breaches"].sum())]
    o["delivered_kwh"] = [float(ua.dt_delivered_kwh.sum()), float(ub.dt_delivered_kwh.sum())]
    o["dispatched_expected_kw_sum"] = [float(sum(sum(p.dt_expected_kw or []) for p in ua.plans)),
                                       float(sum(sum(p.dt_expected_kw or []) for p in ub.plans))]
    la, lb = ua.dt_prospective_kw / rating, ub.dt_prospective_kw / rating
    o["max_dt_loading"] = [float(la.max()), float(lb.max())]
    o["dt_loading_max_abs_diff"] = float(np.abs(la - lb).max())
    o["blocks_with_loading_diff"] = int((la != lb).any(axis=1).sum())
    o["trips"] = [len(ua.trips), len(ub.trips)]
    o["outage_blocks_trip_or_shed"] = [int(((ua.dt_cause == 2) | (ua.dt_cause == 3)).sum()),
                                       int(((ub.dt_cause == 2) | (ub.dt_cause == 3)).sum())]
    o["soc_max_abs_diff"] = float(np.abs(ua.soc.astype(np.float64) - ub.soc.astype(np.float64)).max())
    o["blocks_per_day"] = BLOCKS_PER_DAY
    return o


def replay_ops(args: argparse.Namespace, log: Any) -> dict[str, Any]:
    from urjasetu.lab.config import load_preset
    from urjasetu.lab.engine import simulate
    from urjasetu.lab.synth import make_world

    tm, tl = tr.load_dir(args.mac_trace)["trace"], tr.load_dir(args.linux_trace)["trace"]
    lrows = {}
    if args.linux_benchmark:
        bl = _load_json(args.linux_benchmark)
        lrows = {(p, r["seed"]): r for p, v in bl["presets"].items() for r in v["rows"]}
    mrows = {}
    if args.mac_benchmark:
        bm = _load_json(args.mac_benchmark)
        mrows = {(p, r["seed"]): r for p, v in bm["presets"].items() for r in v["rows"]}
    out: dict[str, Any] = {"label": "SIMULATED; synthetic data; both forecasts replayed through the reference-Mac engine",
                           "pairs": {}}
    summary: Counter[str] = Counter()
    for preset, seed in tr.pairs_for(args.pairs):
        t0 = time.perf_counter()
        cfg = load_preset(preset, overrides=HISTORICAL_FEATURES).model_copy(update={"seed": seed})
        tag = f"{seed}_{tr.config_key(cfg)}"
        world = make_world(cfg)
        hf = cfg.forecast.harmonic_features
        fa, fb = tr.frozen_forecast(world, tm, tag, hf), tr.frozen_forecast(world, tl, tag, hf)
        base = simulate(cfg, world, fa, "baseline")
        ua, ub = simulate(cfg, world, fa, "urjasetu"), simulate(cfg, world, fb, "urjasetu")
        rec = compare_operations(cfg, world, fa, fb, ua, ub)
        ra, _ = tr.benchmark_row(cfg, world, base, ua)
        rb, _ = tr.benchmark_row(cfg, world, base, ub)
        if (preset, seed) in mrows:
            rec["mac_forecast_row_equals_archived_mac_row"] = ra == mrows[(preset, seed)]
            summary["mac_row_reproduced"] += ra == mrows[(preset, seed)]
        if (preset, seed) in lrows:
            same = rb == lrows[(preset, seed)]
            rec["linux_forecast_row_equals_archived_linux_row"] = same
            if not same:
                rec["linux_row_keys_differing"] = sorted(k for k in rb if rb[k] != lrows[(preset, seed)].get(k))
            summary["linux_row_reproduced"] += same
        rec["safety"] = {k: [ra[rk], rb[rk]] for k, rk in AGG_KEYS.items()}
        rec["selected_model"] = [tm["forecasts"][tag]["selected_model"], tl["forecasts"][tag]["selected_model"]]
        rec["forecast_identical"] = rec["forecast"]["n_diff"] == 0
        out["pairs"][f"{preset}/{seed}"] = rec
        summary["pairs"] += 1
        summary["forecast_identical"] += rec["forecast_identical"]
        summary["pairs_with_any_decision_change"] += bool(rec["decision_changes"] or rec["event_status_days_flipped"])
        log(f"{preset:28s} {seed} fc_diff={rec['forecast']['n_diff']:6d} max={rec['forecast'].get('max_abs', 0):9.4f} "
            f"flips={len(rec['event_status_days_flipped'])} sel={rec['selected_household_days']} "
            f"acted={rec['acted_events']} lin_row={rec.get('linux_forecast_row_equals_archived_linux_row')} "
            f"({time.perf_counter() - t0:.1f}s)")
    out["summary"] = dict(summary)
    return out


# ------------------------------------------------------------------------------------------------ sensitivity

OFFSETS_KW = (1e-9, 1e-6, 1e-3, 1e-2, 0.1, 0.5, 1.0, 2.0)


def sensitivity(args: argparse.Namespace, log: Any) -> dict[str, Any]:
    """Shift the reference-Mac season forecast by +/- delta kW (every DT, block and day) and re-run the engine.
    A fixed shift is the simplest perturbation that moves every prediction across nothing but its own neighbourhood;
    the counts show how many decisions sit within delta of a decision boundary."""
    from urjasetu.lab.config import load_preset
    from urjasetu.lab.engine import simulate
    from urjasetu.lab.forecast import ForecastResult
    from urjasetu.lab.synth import make_world

    tm = tr.load_dir(args.mac_trace)["trace"]
    out: dict[str, Any] = {"label": "SIMULATED; synthetic data; DIAGNOSTIC perturbation of the forecast only",
                           "offsets_kw": list(OFFSETS_KW), "pairs": {}}
    agg: dict[str, Counter[str]] = defaultdict(Counter)
    for preset, seed in tr.pairs_for(args.pairs):
        cfg = load_preset(preset, overrides=HISTORICAL_FEATURES).model_copy(update={"seed": seed})
        tag = f"{seed}_{tr.config_key(cfg)}"
        world = make_world(cfg)
        f0 = tr.frozen_forecast(world, tm, tag, cfg.forecast.harmonic_features)
        base = simulate(cfg, world, f0, "baseline")
        u0 = simulate(cfg, world, f0, "urjasetu")
        r0, _ = tr.benchmark_row(cfg, world, base, u0)
        res = {}
        for delta in OFFSETS_KW:
            for sign in (+1, -1):
                p50 = f0.season_p50 + sign * delta
                f1 = ForecastResult(**{**f0.__dict__, "season_p50": p50, "season_p10": p50 + f0.residual_q10_kw,
                                       "season_p90": p50 + f0.residual_q90_kw})
                u1 = simulate(cfg, world, f1, "urjasetu")
                r1, _ = tr.benchmark_row(cfg, world, base, u1)
                ops = compare_operations(cfg, world, f0, f1, u0, u1)
                key = f"{sign * delta:+g}"
                res[key] = {"event_status_days_flipped": len(ops["event_status_days_flipped"]),
                            "window_days_differing": len(ops["window_days_differing"]),
                            "decision_changes": sum(ops["decision_changes"].values()),
                            "selected_household_days": ops["selected_household_days"],
                            "acted_to_not_acted": ops["acted_to_not_acted"], "not_acted_to_acted": ops["not_acted_to_acted"],
                            "safety_delta": {k: int(r1[rk]) - int(r0[rk]) for k, rk in AGG_KEYS.items()},
                            "row_keys_differing": sum(r0[k] != r1[k] for k in r0)}
                a = agg[key]
                a["pairs"] += 1
                a["pairs_with_decision_change"] += res[key]["decision_changes"] > 0 or res[key]["event_status_days_flipped"] > 0
                a["event_status_days_flipped"] += res[key]["event_status_days_flipped"]
                a["decision_changes"] += res[key]["decision_changes"]
                a["acted_changed"] += res[key]["acted_to_not_acted"] + res[key]["not_acted_to_acted"]
                for k, v in res[key]["safety_delta"].items():
                    a[f"abs_delta_{k}"] += abs(v)
        out["pairs"][f"{preset}/{seed}"] = res
        log(f"{preset} {seed} done")
    out["aggregate_by_offset"] = {k: dict(v) for k, v in agg.items()}
    return out


# ------------------------------------------------------------------------------------------------ main

def main(argv: list[str] | None = None) -> int:
    from urjasetu.lab.provenance import invocation_record, utc_now
    from urjasetu.lab.safe_io import new_output_dir

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["reconcile", "replay-ops", "sensitivity"])
    ap.add_argument("--mac-benchmark", type=Path)
    ap.add_argument("--reference-benchmark", type=Path, default=ROOT / "docs" / "results" / "benchmark.json",
                    help="the published legacy reference the regression checker compares against")
    ap.add_argument("--linux-benchmark", type=Path)
    ap.add_argument("--mac-records", type=Path)
    ap.add_argument("--linux-records", type=Path)
    ap.add_argument("--mac-trace", type=Path, help="a Stage 5K trace directory or archive prefix (reference Mac)")
    ap.add_argument("--linux-trace", type=Path, help="a Stage 5K trace directory or archive prefix (Linux)")
    ap.add_argument("--pairs", default="all")
    ap.add_argument("--root", type=Path, default=None)
    args = ap.parse_args(argv)
    started = utc_now()

    def log(msg: str) -> None:
        print(msg, flush=True)

    if args.command == "reconcile":
        res = reconcile(args)
        log(json.dumps({"aggregate": res["aggregate"], "pair_classes": res["pair_classes"],
                        "mac_vs_published": res["mac_benchmark_vs_published_reference_differences"],
                        "legacy": {k: v for k, v in res["legacy_values"].items() if k != "by_key"},
                        "events": {k: v for k, v in res.get("events", {}).items() if k != "violating_event_changes"}},
                       indent=1, default=str))
    elif args.command == "replay-ops":
        res = replay_ops(args, log)
        log(json.dumps(res["summary"], indent=1))
    else:
        res = sensitivity(args, log)
        log(json.dumps(res["aggregate_by_offset"], indent=1))
    with new_output_dir("stage5k_analysis", root=args.root) as d:
        d.write_text(f"{args.command}.json", tr.public_json(res))
        d.write_text("invocation.json", tr.public_json(invocation_record(started_utc=started)))
        d.write_manifest({"command": tr._public_text(" ".join(sys.argv)), "note": "SIMULATED diagnostic; synthetic data"})
    log(f"wrote {d.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
