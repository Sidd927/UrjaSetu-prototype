"""Deterministic calibration of the synthetic system-context generator (fixes the A-7 reproducibility gap).

* Inputs: the eleven MSLDC September-2026 summary statistics of v1 (``CALIBRATION_TARGETS``) - never a policy
  outcome; the v1 generator ``make_context``; the v2 calibration seeds 941001-941030 only.
* Objective: sum over statistics of weight x ((simulated mean - target) / scale)^2, scale = max(|target|, floor).
* Search: coordinate descent from the v1 values over a fixed parameter list, bounds and step schedule; at each
  coordinate try -step then +step and accept only a strict improvement; when a full pass improves nothing, halve all
  steps (at most ``HALVINGS`` times). Values are rounded to the step grid, so the search is exactly reproducible.
* Fit check on the calibration seeds and an out-of-calibration validation on seeds 942001-942020.

It reproduces monthly summary statistics with a CALIBRATED SYNTHETIC generator; it does not reconstruct the real
hourly MSLDC trace (which is not public).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from ..flex.config import ContextConfig
from ..flex.context import CALIBRATION_TARGETS, calibration_stats, make_context

CAL_VERSION = "flex2-calibration-1.0"
# (parameter, lower, upper, initial step)
SEARCH_SPACE: tuple[tuple[str, float, float, float], ...] = (
    ("firm_pu", 1.05, 1.20, 0.004),
    ("unavail_sd_pu", 0.005, 0.040, 0.0025),
    ("demand_day_sd", 0.005, 0.040, 0.0025),
    ("night_firm_offset_pu", -0.080, 0.0, 0.0025),
    ("curtail_trigger_pu", 0.0, 0.030, 0.001),
    ("curtail_fraction", 0.50, 1.00, 0.02),  # <= 1: never curtail more than the deficit (physical bound)
    ("surplus_absorb_pu", 0.0, 0.080, 0.002),
    ("solar_clear_mean", 0.50, 0.95, 0.01),
    ("wind_day_sd", 0.20, 0.80, 0.025),
)
HALVINGS = 2
MAX_PASSES = 60
WEIGHTS = {k: 1.0 for k in CALIBRATION_TARGETS}
SCALE_FLOOR = 0.01
# Pass band for the fit check: |simulated mean - target| <= REL_TOL x |target| (no absolute floor, so small
# statistics such as the curtailed-energy share are not passed trivially).
REL_TOL, ABS_TOL = 0.20, 0.0


def _stats_mean(cfg: ContextConfig, seeds: Sequence[int], days: int) -> dict[str, float]:
    rows = [calibration_stats(make_context(cfg, s, days)) for s in seeds]
    return {k: float(np.nanmean([r[k] for r in rows])) for k in CALIBRATION_TARGETS}


def objective(stats: dict[str, float]) -> float:
    tot = 0.0
    for k, spec in CALIBRATION_TARGETS.items():
        tgt = float(spec["target"])
        tot += WEIGHTS[k] * ((stats[k] - tgt) / max(abs(tgt), SCALE_FLOOR)) ** 2
    return float(tot)


def fit_table(stats: dict[str, float]) -> dict[str, Any]:
    rows = {}
    for k, spec in CALIBRATION_TARGETS.items():
        tgt = float(spec["target"])
        tol = max(REL_TOL * abs(tgt), ABS_TOL)
        rows[k] = {"target": tgt, "simulated_mean": stats[k], "abs_error": stats[k] - tgt, "tolerance": tol,
                   "within_tolerance": abs(stats[k] - tgt) <= tol, "source": spec["source"]}
    return {"rows": rows, "n_within": sum(r["within_tolerance"] for r in rows.values()), "n": len(rows)}


def _snap(v: float, lo: float, step: float) -> float:
    return round(lo + round((v - lo) / step) * step, 10)


def calibrate(seeds: Sequence[int], validation_seeds: Sequence[int], days: int = 30,
              start: ContextConfig | None = None) -> dict[str, Any]:
    cfg = start or ContextConfig()
    params = {name: float(getattr(cfg, name)) for name, *_ in SEARCH_SPACE}
    steps = {name: step for name, _, _, step in SEARCH_SPACE}
    bounds = {name: (lo, hi) for name, lo, hi, _ in SEARCH_SPACE}
    log: list[dict[str, Any]] = []

    def evaluate(p: dict[str, float]) -> tuple[float, dict[str, float]]:
        st = _stats_mean(cfg.model_copy(update=p), seeds, days)
        return objective(st), st

    best, best_stats = evaluate(params)
    log.append({"eval": 0, "params": dict(params), "objective": best, "accepted": True, "note": "start (v1 values)"})
    start_obj = best
    n_eval, halvings, passes = 0, 0, 0
    while passes < MAX_PASSES:
        passes += 1
        improved = False
        for name, *_ in SEARCH_SPACE:
            lo, hi = bounds[name]
            for sign in (-1.0, 1.0):
                cand = dict(params)
                cand[name] = float(np.clip(_snap(params[name] + sign * steps[name], lo, steps[name] / 4), lo, hi))
                if cand[name] == params[name]:
                    continue
                n_eval += 1
                obj, st = evaluate(cand)
                acc = obj < best - 1e-12
                log.append({"eval": n_eval, "pass": passes, "param": name, "value": cand[name], "objective": obj,
                            "accepted": acc})
                if acc:
                    params, best, best_stats, improved = cand, obj, st, True
                    break
        if not improved:
            if halvings >= HALVINGS:
                break
            halvings += 1
            steps = {k: v / 2.0 for k, v in steps.items()}
    selected = cfg.model_copy(update=params)
    val_stats = _stats_mean(selected, validation_seeds, days)
    v1_val_stats = _stats_mean(cfg, validation_seeds, days)
    return {
        "version": CAL_VERSION, "seeds": list(seeds), "validation_seeds": list(validation_seeds), "days": days,
        "search_space": [list(x) for x in SEARCH_SPACE], "halvings": HALVINGS, "max_passes": MAX_PASSES,
        "weights": WEIGHTS, "scale_floor": SCALE_FLOOR, "tolerance": {"relative": REL_TOL, "absolute": ABS_TOL},
        "start_params": {name: float(getattr(cfg, name)) for name, *_ in SEARCH_SPACE},
        "selected_params": params, "start_objective": start_obj, "selected_objective": best,
        "evaluations": n_eval, "passes": passes,
        "fit_check_calibration_seeds": fit_table(best_stats),
        "validation": {"objective_selected": objective(val_stats), "objective_v1_start": objective(v1_val_stats),
                       "fit": fit_table(val_stats)},
        "log": log,
        "note": "CALIBRATED SYNTHETIC generator: matches MSLDC Sep-2026 monthly summary statistics on average; it "
                "does not reproduce the hourly trace. Policy outcomes are never used here.",
    }


TRIGGER_GRID = tuple(round(0.25 + 0.05 * i, 2) for i in range(76))  # 0.25 ... 4.00


def trigger_for_budget(cfg: ContextConfig, seeds: Sequence[int], target_days_per_month: float,
                       window_start_hour: float = 17.0, days: int = 30) -> dict[str, Any]:
    """POLICY helper: the smallest system-trigger ratio (forecast deficit after ``window_start_hour`` above ratio x
    curtail_trigger_pu) whose mean number of advisory days per 30 days is <= the household message budget. Uses the
    day-ahead *forecast* only (no outcome, no policy result), so the message budget is spent on the forecast's most
    severe days without look-ahead."""
    first = int(np.ceil(window_start_hour * 4))
    peaks = []
    for s in seeds:
        ctx = make_context(cfg, s, days)
        peaks.append((-ctx.fc_margin[:, first:]).max(axis=1))
    pk = np.stack(peaks)  # (n_seeds, days)
    rows = []
    chosen = TRIGGER_GRID[-1]
    for r in TRIGGER_GRID:
        n = float((pk > r * cfg.curtail_trigger_pu).sum(axis=1).mean() * 30.0 / days)
        rows.append({"ratio": r, "advisory_days_per_month": n})
    for row in rows:
        if row["advisory_days_per_month"] <= target_days_per_month:
            chosen = row["ratio"]
            break
    return {"target_days_per_month": target_days_per_month, "selected_ratio": chosen, "seeds": list(seeds),
            "grid": rows, "rule": "smallest grid ratio with mean advisory days per month <= target"}
