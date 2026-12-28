#!/usr/bin/env python3
"""Stage 5L: feature-version A/B, decision-level validation and forecast model-selection robustness (NON-PRODUCTION).

Everything here is SIMULATED on SYNTHETIC data. Nothing is real grid data or grid export. The burned benchmark design
(21 presets x seeds 20261121..20261130) is used unchanged; no seed is added, dropped or chosen from results.

Subcommands
  trace     The Stage 5K tracer (scripts/stage5k_platform_trace.py, used unchanged) with every preset's
            ``forecast.harmonic_features`` set to ``--harmonic-features``. All of its options pass through
            (``--pairs``, ``--forecast-from``, ``--reference``, ``--label``, ``--root``). For the historical version the
            forecast keys, and so the trace tags, are the Stage 5K ones, so its archived traces remain comparable.
  ab        In ONE process and on ONE World per pair: the historical (v1) and canonical (v2) feature versions side by
            side. Per forecast configuration: model selection, every model's validation / test / season evening MAE,
            winner-to-runner-up margins, a day-block bootstrap of the validation ranking, residual quantiles, GBM
            binning (every feature's bin count and thresholds) and tree structure, and p50/p90 differences. Per pair:
            discrete decision records, per-home eligibility/selection decisions, event days, acted events, reserve
            breaches, S01/S02 classifications, distinct violating events, paired checkpoint classes, transformer and
            household outcomes, and every benchmark row value. Also evaluates, REPORT-ONLY, one separately identified
            candidate selection policy (C1, below); production selection is not changed.
  summary   Aggregates one or more ``ab`` outputs (and optionally names their platforms) into the report tables.

Candidate selection policy C1 (evaluated only; NOT adopted): "one-standard-error parsimony". Among the models whose
validation evening MAE is within one bootstrap standard error of the best model's, choose the least complex
(persistence_d2 < seasonal_d7 < same_block_mean_4w < ridge < gbm). Judged out of sample on the test split, whose
30 days precede the season and are used by neither fitting nor selection.

Outputs go to NEW directories through the lab's safe writer: ``<--root or runs>/stage5l_ab/<UTC>-<hex>/``.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

TOOL_VERSION = "stage5l-ab-1"
V1, V2 = "tod-harmonics-libm-v1", "tod-harmonics-canonical-v2"
COMPLEXITY = ("persistence_d2", "seasonal_d7", "same_block_mean_4w", "ridge", "gbm")
BOOTSTRAP_SEED = 20261210          # fixed before any result was seen
BLOCK_DAYS = 5                     # moving-block bootstrap over validation days (weather is autocorrelated)
ROW_SAFETY_KEYS = ("s01_acted", "s01_called", "s01_violations", "s02_overrun_end_violations", "s01_s02_viol_events",
                   "s01_and_s02_events", "reserve_breaches", "outage_shortened_events", "pc_events_acted",
                   "pc_events_ppa", "pc_events_shared", "pc_events_improved", "pc_events_neither", "pc_events_mixed",
                   "pc_events_unclassifiable", "home_events_called", "avoided_dt_trips",
                   "avoided_critical_interruption_household_hours", "delivered_kwh")


def with_features(cfg: Any, version: str) -> Any:
    from urjasetu.lab.config import ScenarioConfig

    data = cfg.model_dump(mode="json")
    data["forecast"] = {**data["forecast"], "harmonic_features": version}
    return ScenarioConfig.model_validate(data)


# ------------------------------------------------------------------------------------------------ trace

def trace_main(version: str, passthrough: list[str]) -> int:
    """Run the unchanged Stage 5K tracer with the feature version applied to every preset it loads."""
    import stage5k_platform_trace as k5

    import urjasetu.lab.config as C

    orig = C.load_preset

    def load_preset(name: str, directory: Path = C.SCENARIO_DIR, overrides: dict[str, Any] | None = None) -> Any:
        merged = C.deep_merge(overrides or {}, {"forecast": {"harmonic_features": version}})
        return orig(name, directory, merged)

    C.load_preset = load_preset  # type: ignore[assignment]
    try:
        label = next((passthrough[i + 1] for i, a in enumerate(passthrough[:-1]) if a == "--label"), "")
        args = [a for a in passthrough]
        if "--label" in args:
            args[args.index("--label") + 1] = f"{label} [harmonic_features={version}]"
        else:
            args += ["--label", f"[harmonic_features={version}]"]
        return int(k5.main(["trace", *args]))
    finally:
        C.load_preset = orig  # type: ignore[assignment]


# ------------------------------------------------------------------------------------------------ forecast analysis

def _day_errors(y: np.ndarray, yhat: np.ndarray, n_days: int, n_dt: int) -> np.ndarray:
    """Per-day mean absolute error over the evening blocks of every DT (equal cell count per day)."""
    from urjasetu.lab.forecast import EVENING

    e = np.abs(yhat - y).reshape(n_days, n_dt, 96)[:, :, EVENING]
    return e.reshape(n_days, -1).mean(axis=1)


def _block_bootstrap(day_err: dict[str, np.ndarray], b: int, rng: np.random.Generator) -> dict[str, Any]:
    """Moving-block bootstrap over days: resample blocks of BLOCK_DAYS consecutive days (wrapping), recompute every
    model's MAE; returns how often each model is best and the bootstrap SE of each model's MAE."""
    models = list(day_err)
    n = len(next(iter(day_err.values())))
    E = np.stack([day_err[m] for m in models])               # (models, days)
    nb = -(-n // BLOCK_DAYS)
    starts = rng.integers(0, n, size=(b, nb))
    idx = ((starts[:, :, None] + np.arange(BLOCK_DAYS)[None, None, :]) % n).reshape(b, -1)[:, :n]
    mae = E[:, idx].mean(axis=2)                              # (models, b)
    best = np.argmin(mae, axis=0)
    wins = Counter(models[i] for i in best)
    return {"wins": {m: wins.get(m, 0) / b for m in models}, "se": {m: float(mae[i].std(ddof=1)) for i, m in enumerate(models)},
            "mae_samples": mae, "models": models}


def forecast_analysis(cfg: Any, world: Any, bootstrap: int) -> tuple[Any, dict[str, Any], dict[str, Any]]:
    """The production forecast (instrumented exactly as Stage 5K does: the wrappers return the production objects) and
    its selection diagnostics."""
    import stage5k_platform_trace as k5

    from urjasetu.lab import forecast as F

    with k5.instrumented() as cap:
        fc = F._run_forecast(cfg, world)
    hist, n_dt = world.history_days, cfg.fleet.n_transformers
    usable = np.arange(F.FIRST_USABLE_DAY, hist)
    days = {"train": usable[:-60], "validation": usable[-60:-30], "test": usable[-30:]}
    X = dict(zip(["train", "validation", "test", "season"], cap["X"], strict=True))
    y = {k: F.targets(world.dt_underlying_kw, d) for k, d in days.items()}
    preds: dict[str, dict[str, np.ndarray]] = {}
    for name in cfg.forecast.models:
        if name in F.BASELINES:
            preds[name] = {k: F.baseline_predict(name, X[k]) for k in days}
    if cap["ridge"]:
        preds["ridge"] = {k: cap["ridge"][0].predict(X[k]) for k in days}   # index 0: the train-only fit
    if cap["gbm"]:
        preds["gbm"] = {k: cap["gbm"][0].predict(X[k]) for k in days}
    ev = {(r["model"], r["split"]): r for r in fc.evaluation}
    val = {m: ev[(m, "validation")]["evening"]["mae_kw"] for m in preds}
    test = {m: ev[(m, "test")]["evening"]["mae_kw"] for m in preds}
    season = {r["model"]: r["evening"]["mae_kw"] for r in fc.season_eval}
    # sanity: the recomputed predictions are the production ones
    for m in preds:
        mask = np.tile(np.isin(np.arange(96), np.arange(96)[F.EVENING]), len(y["validation"]) // 96)
        recomputed = float(np.mean(np.abs(preds[m]["validation"][mask] - y["validation"][mask])))
        if abs(recomputed - val[m]) > 1e-9:
            raise RuntimeError(f"recomputed validation MAE of {m} differs from production")
    order = sorted(val, key=lambda m: val[m])
    winner, runner = order[0], order[1]
    day_err = {m: _day_errors(y["validation"], preds[m]["validation"], len(days["validation"]), n_dt) for m in preds}
    bs = _block_bootstrap(day_err, bootstrap, np.random.default_rng(BOOTSTRAP_SEED))
    diff = bs["mae_samples"][bs["models"].index(runner)] - bs["mae_samples"][bs["models"].index(winner)]
    se_best = bs["se"][winner]
    c1_set = [m for m in COMPLEXITY if m in val and val[m] <= val[winner] + se_best]
    c1 = c1_set[0]
    test_best = min(test, key=lambda m: test[m])
    rec = {
        "selected_model": fc.selected_model, "selection_reason": fc.selection_reason,
        "validation_evening_mae": val, "test_evening_mae": test, "season_evening_mae": season,
        "ranking": order, "winner": winner, "runner_up": runner, "margin_kw": val[runner] - val[winner],
        "margin_relative": (val[runner] - val[winner]) / val[winner],
        "bootstrap": {"method": f"moving-block over validation days, block {BLOCK_DAYS} days, {bootstrap} resamples, "
                                f"seed {BOOTSTRAP_SEED}", "p_winner_best": bs["wins"][winner], "p_best": bs["wins"],
                      "se_kw": bs["se"], "margin_ci95_kw": [float(np.quantile(diff, 0.025)), float(np.quantile(diff, 0.975))],
                      "p_margin_le_0": float(np.mean(diff <= 0))},
        "test": {"best_model": test_best, "selected_rank": sorted(test, key=lambda m: test[m]).index(fc.selected_model) + 1,
                 "selected_regret_kw": test[fc.selected_model] - test[test_best]},
        "candidate_c1": {"selected": c1, "within_one_se": c1_set, "test_mae_kw": test[c1],
                         "test_regret_vs_production_kw": test[c1] - test[fc.selected_model]},
        "residual_q10_kw": fc.residual_q10_kw, "residual_q90_kw": fc.residual_q90_kw,
        "interval_coverage_val": fc.interval_coverage_val,
        "gbm": [k5.gbm_record(m) for m in cap["gbm"]],
    }
    arrays = {"p50": fc.season_p50, "p90": fc.season_p90,
              "gbm_bin_thresholds": [list(map(np.asarray, m._bin_mapper.bin_thresholds_)) for m in cap["gbm"]],
              "gbm_tree_struct": [[hashlib.sha256(np.ascontiguousarray(n[list(k5.STRUCT_FIELDS)]).tobytes()).hexdigest()[:12]
                                   for n in k5.tree_nodes(m)] for m in cap["gbm"]]}
    return fc, rec, arrays


def _diff(a: np.ndarray, b: np.ndarray) -> dict[str, Any]:
    d = np.abs(a - b)
    return {"n": int(d.size), "n_differing": int(np.sum(a != b)), "max_abs_kw": float(d.max()),
            "mean_abs_kw": float(d.mean()), "p95_abs_kw": float(np.quantile(d, 0.95))}


def forecast_compare(r1: dict[str, Any], r2: dict[str, Any], a1: dict[str, Any], a2: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "selected_equal": r1["selected_model"] == r2["selected_model"],
        "selected": [r1["selected_model"], r2["selected_model"]],
        "validation_mae_delta_kw": {m: r2["validation_evening_mae"][m] - r1["validation_evening_mae"][m]
                                    for m in r1["validation_evening_mae"]},
        "test_mae_delta_kw": {m: r2["test_evening_mae"][m] - r1["test_evening_mae"][m] for m in r1["test_evening_mae"]},
        "p50": _diff(a1["p50"], a2["p50"]), "p90": _diff(a1["p90"], a2["p90"]),
        "q10_delta_kw": r2["residual_q10_kw"] - r1["residual_q10_kw"],
        "q90_delta_kw": r2["residual_q90_kw"] - r1["residual_q90_kw"],
    }
    gb = []
    for i, (g1, g2) in enumerate(zip(r1["gbm"], r2["gbm"], strict=True)):
        t1, t2 = a1["gbm_bin_thresholds"][i], a2["gbm_bin_thresholds"][i]
        gb.append({"fit": ["train-only", "operational refit"][i] if len(r1["gbm"]) > 1 else "train-only",
                   "n_bins_v1": g1["n_bins_non_missing"], "n_bins_v2": g2["n_bins_non_missing"],
                   "features_with_different_thresholds": [j for j in range(len(t1))
                                                          if not np.array_equal(t1[j], t2[j])],
                   "trees_structurally_equal": sum(x == y for x, y in zip(a1["gbm_tree_struct"][i],
                                                                          a2["gbm_tree_struct"][i], strict=True)),
                   "n_trees": len(a1["gbm_tree_struct"][i])})
    out["gbm"] = gb
    return out


# ------------------------------------------------------------------------------------------------ decisions

def _home_decisions(run: Any) -> dict[tuple[int, int], str]:
    return {(p.day, int(x["h"])): x["decision"] for p in run.plans for x in p.decisions}


def pair_compare(cfg: Any, world: Any, runs: dict[str, tuple[Any, Any]], rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    import stage5k_platform_trace as k5

    out: dict[str, Any] = {}
    for mode, i in (("baseline", 0), ("urjasetu", 1)):
        r1, r2 = runs[V1][i], runs[V2][i]
        d1, a1 = k5.decision_view(r1)
        d2, a2 = k5.decision_view(r2)
        h1, h2 = _home_decisions(r1), _home_decisions(r2)
        changed = Counter(f"{h1.get(k, 'ABSENT')}->{h2.get(k, 'ABSENT')}" for k in set(h1) | set(h2)
                          if h1.get(k) != h2.get(k))
        sel1 = {(int(s[0]), int(s[1])) for s in a1["selected"]}
        sel2 = {(int(s[0]), int(s[1])) for s in a2["selected"]}
        slot1 = {(int(s[0]), int(s[1])): (int(s[2]), int(s[3])) for s in a1["selected"]}
        slot2 = {(int(s[0]), int(s[1])): (int(s[2]), int(s[3])) for s in a2["selected"]}
        out1 = {tuple(int(x) for x in o) for o in a1["outcomes"]}
        out2 = {tuple(int(x) for x in o) for o in a2["outcomes"]}
        end1 = Counter(o["end_reason"] for o in r1.outcomes)
        end2 = Counter(o["end_reason"] for o in r2.outcomes)
        trips1 = Counter(int(t["dt"]) for t in r1.trips)
        trips2 = Counter(int(t["dt"]) for t in r2.trips)
        home = {k: {"homes_differing": int(np.sum(r1.home[k] != r2.home[k])),
                    "sum_abs_diff": float(np.sum(np.abs(r1.home[k].astype(float) - r2.home[k].astype(float))))}
                for k in sorted(r1.home)}
        out[mode] = {
            "decision_record_equal": d1["sha"] == d2["sha"], "plans_equal": d1["plans_sha"] == d2["plans_sha"],
            "outcomes_equal": d1["outcomes_sha"] == d2["outcomes_sha"], "trips_equal": d1["trips_sha"] == d2["trips_sha"],
            "event_days_flipped": sum(p.status != q.status for p, q in zip(r1.plans, r2.plans, strict=True)),
            "per_home_decision_changes": dict(changed), "n_per_home_changes": sum(changed.values()),
            "selected_household_days": {"v1": len(sel1), "v2": len(sel2), "common": len(sel1 & sel2)},
            "event_windows_changed": sum((p.window != q.window) for p, q in zip(r1.plans, r2.plans, strict=True)),
            "slot_timing_changes": sum(slot1[k] != slot2[k] for k in sel1 & sel2),
            "outcomes_only_v1": len(out1 - out2), "outcomes_only_v2": len(out2 - out1),
            "end_reasons": {"v1": dict(end1), "v2": dict(end2)},
            "reserve_breaches": {"v1": sum(bool(o["reserve_breach"]) for o in r1.outcomes),
                                 "v2": sum(bool(o["reserve_breach"]) for o in r2.outcomes)},
            "acted": {"v1": d1["n_acted"], "v2": d2["n_acted"]},
            "trips_per_dt": {"v1": dict(trips1), "v2": dict(trips2)},
            "dt_unserved_kwh": {"v1": float(r1.dt_unserved_kwh.sum()), "v2": float(r2.dt_unserved_kwh.sum())},
            "dt_load_max_abs_diff_kw": float(np.max(np.abs(r1.dt_load_kw - r2.dt_load_kw))),
            "household": home,
        }
    keys = sorted(set(rows[V1]) | set(rows[V2]))
    num = [k for k in keys if isinstance(rows[V1].get(k), int | float) and not isinstance(rows[V1].get(k), bool)]
    out["row_values_differing"] = [k for k in num if rows[V1].get(k) != rows[V2].get(k)]
    out["verdict"] = [rows[V1]["verdict"], rows[V2]["verdict"]]
    out["safety"] = {k: [rows[V1].get(k), rows[V2].get(k)] for k in ROW_SAFETY_KEYS}
    return out


def ab(pairs: list[tuple[str, int]], bootstrap: int, log: Any) -> dict[str, Any]:
    from stage5k_platform_trace import config_key

    from urjasetu.lab.config import load_preset
    from urjasetu.lab.engine import simulate
    from urjasetu.lab.measure import UNROUNDED_ROW_PREFIX, extended_row, replicate_row
    from urjasetu.lab.runner import _r
    from urjasetu.lab.synth import make_world

    def row(cfg: Any, world: Any, b: Any, u: Any) -> dict[str, Any]:
        r = replicate_row(cfg, world, b, u)
        r.update(extended_row(cfg, world, b, u))
        pub = _r(r)
        pub.update({k: v for k, v in r.items() if k.startswith(UNROUNDED_ROW_PREFIX)})
        return pub

    out: dict[str, Any] = {"tool": TOOL_VERSION, "label": "SIMULATED A/B; synthetic data; one platform, one World per pair",
                           "versions": [V1, V2], "forecasts": {}, "pairs": [], "rows": {V1: {}, V2: {}}}
    cache: dict[tuple[str, str], tuple[Any, dict[str, Any], dict[str, Any]]] = {}
    for preset, seed in pairs:
        t0 = time.perf_counter()
        base_cfg = load_preset(preset).model_copy(update={"seed": seed})
        cfgs = {v: with_features(base_cfg, v) for v in (V1, V2)}
        world = make_world(cfgs[V1])
        tag = f"{seed}_{config_key(cfgs[V1])}"            # the Stage 5K tag of the forecast configuration (v1 key)
        runs, rows = {}, {}
        for v, cfg in cfgs.items():
            if (tag, v) not in cache:
                cache[(tag, v)] = forecast_analysis(cfg, world, bootstrap)
            fc = cache[(tag, v)][0]
            b, u = simulate(cfg, world, fc, "baseline"), simulate(cfg, world, fc, "urjasetu")
            runs[v], rows[v] = (b, u), row(cfg, world, b, u)
            out["rows"][v].setdefault(preset, []).append(rows[v])
        if tag not in out["forecasts"]:
            (_, r1, a1), (_, r2, a2) = cache[(tag, V1)], cache[(tag, V2)]
            out["forecasts"][tag] = {"seed": seed, "preset_first_seen": preset, V1: r1, V2: r2,
                                     "compare": forecast_compare(r1, r2, a1, a2)}
        pc = pair_compare(base_cfg, world, runs, rows)
        out["pairs"].append({"preset": preset, "seed": seed, "forecast": tag, **pc})
        log(f"{preset:28s} {seed} fc={out['forecasts'][tag][V1]['selected_model']}/{out['forecasts'][tag][V2]['selected_model']} "
            f"decisions_equal={pc['urjasetu']['decision_record_equal']} changes={pc['urjasetu']['n_per_home_changes']} "
            f"S01 {pc['safety']['s01_violations']} S02 {pc['safety']['s02_overrun_end_violations']} "
            f"({time.perf_counter() - t0:.1f}s)")
    for v in (V1, V2):
        from urjasetu.lab.summary_stats import summarise
        out.setdefault("verdicts", {})[v] = {p: summarise(rs)[1] for p, rs in out["rows"][v].items()}
    return out


# ------------------------------------------------------------------------------------------------ summary

OUTCOME_KEYS = ("avoided_critical_interruption_household_hours", "avoided_critical_unserved_kwh", "avoided_dt_trips",
                "avoided_unserved_kwh", "delivered_kwh", "event_caused_unserved_kwh", "home_events_called",
                "participant_added_critical_unserved_kwh", "reserve_breaches", "resource_inr_per_year",
                "societal_inr_per_year")
SMALL_MARGIN_P = 0.8   # a validation winner chosen in fewer than 80% of block-bootstrap resamples is "not justified"


def _stats(xs: list[float]) -> dict[str, float | None]:
    if not xs:
        return {"n": 0, "min": None, "median": None, "max": None, "mean": None}
    a = np.asarray(xs, dtype=float)
    return {"n": int(a.size), "min": float(a.min()), "median": float(np.median(a)), "max": float(a.max()),
            "mean": float(a.mean())}


def summary_one(d: dict[str, Any]) -> dict[str, Any]:
    """Every aggregate the Stage 5L report uses, from one ``ab`` output. Forecast quantities are per forecast
    configuration (seed x forecast-relevant configuration: 30 on the burned benchmark); decision and outcome
    quantities are per (preset, seed) pair (210)."""
    fcs, prs = d["forecasts"], d["pairs"]
    vv = (V1, V2)
    sel = {v: dict(Counter(f[v]["selected_model"] for f in fcs.values())) for v in vv}
    per_fc = []
    for tag, f in sorted(fcs.items()):
        c = f["compare"]
        per_fc.append({
            "forecast": tag, "preset_first_seen": f["preset_first_seen"],
            "selected": c["selected"], "selection_changed": not c["selected_equal"],
            **{f"{v}_ranking": f[v]["ranking"] for v in vv},
            **{f"{v}_margin_kw": f[v]["margin_kw"] for v in vv},
            **{f"{v}_margin_relative": f[v]["margin_relative"] for v in vv},
            **{f"{v}_p_winner_best": f[v]["bootstrap"]["p_winner_best"] for v in vv},
            **{f"{v}_margin_ci95_kw": f[v]["bootstrap"]["margin_ci95_kw"] for v in vv},
            **{f"{v}_test_best": f[v]["test"]["best_model"] for v in vv},
            **{f"{v}_selected_test_rank": f[v]["test"]["selected_rank"] for v in vv},
            **{f"{v}_selected_test_regret_kw": f[v]["test"]["selected_regret_kw"] for v in vv},
            **{f"{v}_c1": f[v]["candidate_c1"]["selected"] for v in vv},
            **{f"{v}_c1_test_regret_vs_production_kw": f[v]["candidate_c1"]["test_regret_vs_production_kw"] for v in vv},
            "validation_mae_delta_kw": c["validation_mae_delta_kw"], "test_mae_delta_kw": c["test_mae_delta_kw"],
            "p50": c["p50"], "p90": c["p90"], "q10_delta_kw": c["q10_delta_kw"], "q90_delta_kw": c["q90_delta_kw"],
            "gbm": c["gbm"],
        })
    # Forecast configurations whose inputs coincide (their keys differ only in fields the forecast does not read) give
    # numerically identical results; the distinct forecasting problems are counted once each.
    seen: dict[str, str] = {}
    for x in per_fc:
        f = fcs[x["forecast"]]
        key = json.dumps([f["seed"], f[V1]["validation_evening_mae"], f[V2]["validation_evening_mae"],
                          f[V1]["test_evening_mae"]], sort_keys=True)
        x["identical_to"] = seen.setdefault(key, x["forecast"])
    distinct = [x for x in per_fc if x["identical_to"] == x["forecast"]]
    not_justified = {v: [x["forecast"] for x in per_fc if x[f"{v}_p_winner_best"] < SMALL_MARGIN_P] for v in vv}
    ci_has_zero = {v: [x["forecast"] for x in per_fc if x[f"{v}_margin_ci95_kw"][0] <= 0] for v in vv}
    gbm_fits = [g for x in per_fc for g in x["gbm"]]
    tot = {v: {k: float(sum((pr["safety"][k][i] or 0) for pr in prs)) for k in ROW_SAFETY_KEYS} for i, v in enumerate(vv)}
    rows = d["rows"]
    outcomes = {v: {k: float(sum(r.get(k) or 0 for rs in rows[v].values() for r in rs)) for k in OUTCOME_KEYS} for v in vv}
    verdict_by_preset = {p: {v: d["verdicts"][v][p] for v in vv} for p in sorted(d["verdicts"][V1])}
    u = [pr["urjasetu"] for pr in prs]
    b = [pr["baseline"] for pr in prs]

    def dsum(recs: list[dict[str, Any]], key: str) -> int:
        return int(sum(r[key] for r in recs))

    end_reasons = {v: dict(sum((Counter(r["end_reasons"][v]) for r in u), Counter())) for v in ("v1", "v2")}
    by_preset = {}
    for p in sorted({pr["preset"] for pr in prs}):
        pp = [pr for pr in prs if pr["preset"] == p]
        by_preset[p] = {"pairs": len(pp), "decision_records_equal": sum(pr["urjasetu"]["decision_record_equal"] for pr in pp),
                        "per_home_changes": sum(pr["urjasetu"]["n_per_home_changes"] for pr in pp),
                        "row_verdict_changes": sum(pr["verdict"][0] != pr["verdict"][1] for pr in pp),
                        "preset_verdicts": verdict_by_preset.get(p),
                        **{f"{k}": [tot_k for tot_k in (sum((pr["safety"][k][i] or 0) for pr in pp) for i in (0, 1))]
                           for k in ("s01_violations", "s02_overrun_end_violations", "s01_s02_viol_events",
                                     "reserve_breaches", "s01_acted")}}
    return {
        "pairs": len(prs), "forecast_configurations": len(fcs),
        "forecast": {
            "distinct_forecast_problems": len(distinct),
            "distinct": {
                "selection_frequency": {v: dict(Counter(x["selected"][i] for x in distinct)) for i, v in enumerate(vv)},
                "selection_changed_v1_to_v2": sum(x["selection_changed"] for x in distinct),
                "selection_not_justified": {v: sum(x[f"{v}_p_winner_best"] < SMALL_MARGIN_P for x in distinct) for v in vv},
                "margin_ci95_includes_zero": {v: sum(x[f"{v}_margin_ci95_kw"][0] <= 0 for x in distinct) for v in vv},
                "p_winner_best": {v: _stats([x[f"{v}_p_winner_best"] for x in distinct]) for v in vv},
                "margin_relative": {v: _stats([x[f"{v}_margin_relative"] for x in distinct]) for v in vv},
                "test_selected_not_best": {v: sum(x[f"{v}_selected_test_rank"] != 1 for x in distinct) for v in vv},
                "test_regret_production_kw": {v: _stats([x[f"{v}_selected_test_regret_kw"] for x in distinct]) for v in vv},
                "c1_differs_from_production": {v: sum(x[f"{v}_c1"] != x["selected"][i] for x in distinct)
                                               for i, v in enumerate(vv)},
                "c1_test_regret_vs_production_kw": {v: _stats([x[f"{v}_c1_test_regret_vs_production_kw"] for x in distinct])
                                                    for v in vv},
                "c1_better_on_test": {v: sum(x[f"{v}_c1_test_regret_vs_production_kw"] < 0 for x in distinct) for v in vv},
                "c1_worse_on_test": {v: sum(x[f"{v}_c1_test_regret_vs_production_kw"] > 0 for x in distinct) for v in vv},
                "gbm_validation_mae_delta_kw": _stats([x["validation_mae_delta_kw"]["gbm"] for x in distinct
                                                       if "gbm" in x["validation_mae_delta_kw"]]),
                "gbm_test_mae_delta_kw": _stats([x["test_mae_delta_kw"]["gbm"] for x in distinct
                                                 if "gbm" in x["test_mae_delta_kw"]]),
                "p50_identical": sum(x["p50"]["n_differing"] == 0 for x in distinct),
                "p50_max_abs_kw": _stats([x["p50"]["max_abs_kw"] for x in distinct]),
            },
            "selection_frequency": sel,
            "selection_changed_v1_to_v2": [x["forecast"] for x in per_fc if x["selection_changed"]],
            "ranking_changed_v1_to_v2": [x["forecast"] for x in per_fc if x[f"{V1}_ranking"] != x[f"{V2}_ranking"]],
            "margin_kw": {v: _stats([x[f"{v}_margin_kw"] for x in per_fc]) for v in vv},
            "margin_relative": {v: _stats([x[f"{v}_margin_relative"] for x in per_fc]) for v in vv},
            "p_winner_best": {v: _stats([x[f"{v}_p_winner_best"] for x in per_fc]) for v in vv},
            "not_justified_p_winner_best_below": SMALL_MARGIN_P,
            "selection_not_justified": not_justified,
            "margin_ci95_includes_zero": ci_has_zero,
            "test_selected_not_best": {v: [x["forecast"] for x in per_fc if x[f"{v}_selected_test_rank"] != 1] for v in vv},
            "test_regret_production_kw": {v: _stats([x[f"{v}_selected_test_regret_kw"] for x in per_fc]) for v in vv},
            "candidate_c1": {
                "selection_frequency": {v: dict(Counter(x[f"{v}_c1"] for x in per_fc)) for v in vv},
                "differs_from_production": {v: [x["forecast"] for x in per_fc if x[f"{v}_c1"] != x["selected"][vv.index(v)]]
                                            for v in vv},
                "test_regret_vs_production_kw": {v: _stats([x[f"{v}_c1_test_regret_vs_production_kw"] for x in per_fc])
                                                 for v in vv},
                "selection_changed_v1_to_v2": [x["forecast"] for x in per_fc if x[f"{V1}_c1"] != x[f"{V2}_c1"]]},
            "validation_mae_delta_kw_by_model": {m: _stats([x["validation_mae_delta_kw"][m] for x in per_fc])
                                                 for m in COMPLEXITY if all(m in x["validation_mae_delta_kw"] for x in per_fc)},
            "test_mae_delta_kw_by_model": {m: _stats([x["test_mae_delta_kw"][m] for x in per_fc])
                                           for m in COMPLEXITY if all(m in x["test_mae_delta_kw"] for x in per_fc)},
            "p50_max_abs_kw": _stats([x["p50"]["max_abs_kw"] for x in per_fc]),
            "p50_mean_abs_kw": _stats([x["p50"]["mean_abs_kw"] for x in per_fc]),
            "p50_identical_forecasts": sum(x["p50"]["n_differing"] == 0 for x in per_fc),
            "q10_delta_kw": _stats([x["q10_delta_kw"] for x in per_fc]),
            "q90_delta_kw": _stats([x["q90_delta_kw"] for x in per_fc]),
            "gbm_fits": len(gbm_fits),
            "gbm_harmonic_bins": {"v1": sorted({tuple(g["n_bins_v1"][7:13]) for g in gbm_fits}),
                                  "v2": sorted({tuple(g["n_bins_v2"][7:13]) for g in gbm_fits})},
            "gbm_trees_structurally_equal": _stats([g["trees_structurally_equal"] / g["n_trees"] for g in gbm_fits]),
            "per_forecast": per_fc,
        },
        "decisions": {
            "urjasetu_decision_records_equal": sum(r["decision_record_equal"] for r in u),
            "urjasetu_plans_equal": sum(r["plans_equal"] for r in u),
            "urjasetu_outcomes_equal": sum(r["outcomes_equal"] for r in u),
            "urjasetu_trips_equal": sum(r["trips_equal"] for r in u),
            "baseline_decision_records_equal": sum(r["decision_record_equal"] for r in b),
            "event_days_flipped": dsum(u, "event_days_flipped"), "event_windows_changed": dsum(u, "event_windows_changed"),
            "per_home_decision_changes": dsum(u, "n_per_home_changes"),
            "per_home_decision_change_kinds": dict(sum((Counter(r["per_home_decision_changes"]) for r in u), Counter())),
            "slot_timing_changes": dsum(u, "slot_timing_changes"),
            "selected_household_days": {k: dsum([r["selected_household_days"] for r in u], k) for k in ("v1", "v2", "common")},
            "outcomes_only_v1": dsum(u, "outcomes_only_v1"), "outcomes_only_v2": dsum(u, "outcomes_only_v2"),
            "end_reasons": end_reasons,
            "reserve_breaches_engine": {k: dsum([r["reserve_breaches"] for r in u], k) for k in ("v1", "v2")},
            "trips": {k: int(sum(sum(r["trips_per_dt"][k].values()) for r in u)) for k in ("v1", "v2")},
            "baseline_trips": {k: int(sum(sum(r["trips_per_dt"][k].values()) for r in b)) for k in ("v1", "v2")},
            "row_verdict_changes": sum(pr["verdict"][0] != pr["verdict"][1] for pr in prs),
            "preset_verdict_changes": [p for p, x in verdict_by_preset.items() if x[V1] != x[V2]],
        },
        "safety_totals": tot, "outcome_totals": outcomes, "by_preset": by_preset,
    }


def summary(paths: list[Path]) -> dict[str, Any]:
    res: dict[str, Any] = {"tool": TOOL_VERSION, "label": "SIMULATED; synthetic data; matched model comparisons",
                           "inputs": []}
    for p in paths:
        from stage5k_platform_trace import _member

        gz = _member(p, "ab.json.gz")
        d = json.loads(gzip.decompress(gz.read_bytes()) if gz.exists() else _member(p, "ab.json").read_text())
        res["inputs"].append({"dir": p.name, "run_label": d.get("run_label"), "pairs_spec": d.get("pairs_spec"),
                              "platform": (d.get("fingerprint") or {}).get("uname"), **summary_one(d)})
    return res


# ------------------------------------------------------------------------------------------------ main

def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "trace":
        ap0 = argparse.ArgumentParser(prog="stage5l_ab.py trace")
        ap0.add_argument("--harmonic-features", required=True, choices=[V1, V2])
        known, rest = ap0.parse_known_args(argv[1:])
        return trace_main(known.harmonic_features, rest)
    from stage5k_platform_trace import pairs_for, public_json

    from urjasetu.lab.safe_io import new_output_dir

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["ab", "summary"])
    ap.add_argument("--pairs", default="subset-a", help="subset-a | subset-n | all | preset:seed,...")
    ap.add_argument("--bootstrap", type=int, default=2000)
    ap.add_argument("--dirs", type=Path, nargs="+", help="summary: ab output directories")
    ap.add_argument("--root", type=Path, default=None)
    ap.add_argument("--label", default="")
    args = ap.parse_args(argv)
    t0 = time.perf_counter()

    def log(msg: str) -> None:
        print(f"[{time.perf_counter() - t0:7.1f}s] {msg}", flush=True)

    with new_output_dir("stage5l_ab", root=args.root) as d:
        if args.command == "ab":
            from stage5k_platform_trace import fingerprint

            res = ab(pairs_for(args.pairs), args.bootstrap, log)
            res["run_label"], res["pairs_spec"], res["fingerprint"] = args.label, args.pairs, fingerprint()
            # gzip with mtime 0: the same results give the same bytes (about 8 MB of JSON for all 210 pairs)
            path = d.write_bytes("ab.json.gz", gzip.compress(public_json(res).encode(), compresslevel=9, mtime=0))
        else:
            res = summary(args.dirs or [])
            path = d.write_text("ab_summary.json", public_json(res))
            for x in res["inputs"]:
                f, dd = x["forecast"], x["decisions"]
                print(f"{x['dir']}: {x['pairs']} pairs, {x['forecast_configurations']} forecasts; selection changed "
                      f"{len(f['selection_changed_v1_to_v2'])}; decision records equal {dd['urjasetu_decision_records_equal']}"
                      f"; per-home changes {dd['per_home_decision_changes']}; preset verdict changes "
                      f"{dd['preset_verdict_changes']}")
                for v, t in x["safety_totals"].items():
                    print(f"  {v}: acted {t['s01_acted']:.0f} S01 {t['s01_violations']:.0f} S02 "
                          f"{t['s02_overrun_end_violations']:.0f} distinct {t['s01_s02_viol_events']:.0f}")
        d.write_manifest({"command": " ".join(["stage5l_ab.py", *argv])})
    print(f"wrote {path.parent}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
