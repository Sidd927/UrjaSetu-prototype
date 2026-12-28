"""Gate 7 development diagnostics (docs/phase5/05 Part B, 07 section 2). Development seeds only; descriptive only.

HONESTY NOTES
- SYNTHETIC. These checks read the worlds' hidden truth, which no method sees. They explain the development
  verdicts; they never change a gate, a threshold or the method, and they never run on calibration or holdout seeds.
- Three questions, each answered on development seeds 971001-971040:
  1. S-1: do the voltage inputs respond to the hidden precursor and fault states (a bug check)?
  2. S-3a: how much could even the TRUE gap exposure add to M (an upper bound for any gap feature)?
  3. S-5: what is the no-label value of a ranking? A model fitted on permuted labels, the same model with its
     coefficients negated, and random directions in M's standardised input space.
- Robustness: every world re-read with every reading 2 days later (latency 3) and with 25% of premise-days lost at
  random (features and labels both lose them). Development evidence for 07; not registered gates.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np

from .evaluate import SYN_SPLIT, _feats, _rows, _week_X, evaluate_dataset, list_size
from .experiment import workers_default, world_dataset
from .features import Dataset, Panel, build_panel
from .methods import LRModel, fit_lr, inputs, matrix, order_by
from .seeds import DEV_SEEDS, check_seeds5, world_type
from .synth import build_world, rng_for

RANDOM_DIRECTIONS = 100
EXTRA_PERMUTATIONS = 20
MISSING_SHARE = 0.25
EXTRA_LATENCY = 2
_ZERO = ("known_min", "ev_known_min", "n_sust", "n_ev_sust", "ev_sust_min", "n_brief", "ev_sup_min", "ev_low_min")
_BLANK = ("first_ev_start", "ev_mean_v")


def _pak(panel: Panel, hashes: np.ndarray, score: Any) -> float:
    tp = known = 0
    for w in SYN_SPLIT.evaluate:
        i = panel.index(w)
        picks = order_by(panel.Q[i], hashes, score(i))[: list_size(panel, i, "new")]
        yk = panel.y[i][picks]
        tp += int(np.sum(yk == 1))
        known += int(np.sum(np.isfinite(yk)))
    return tp / known if known else float("nan")


def _prevalence(panel: Panel) -> float:
    ys = np.concatenate([panel.y[panel.index(w)][panel.Q[panel.index(w)]] for w in SYN_SPLIT.evaluate])
    ys = ys[np.isfinite(ys)]
    return float(ys.mean()) if ys.size else float("nan")


def variant(ds: Dataset, kind: str) -> Dataset:
    """The robustness variants: "base", "latency3" (every reading 2 days later) and "missing25"."""
    if kind == "base":
        return ds
    if kind == "latency3":
        return dataclasses.replace(ds, latency=(ds.latency.astype(np.int64) + EXTRA_LATENCY).astype(np.int16),
                                   base_latency=ds.base_latency + EXTRA_LATENCY)
    if kind == "missing25":
        lost = rng_for("di-5.0", "diag-missing25", ds.name).random(ds.daily["known_min"].shape) < MISSING_SHARE
        daily = {k: v.copy() for k, v in ds.daily.items()}
        for f in _ZERO:
            daily[f][lost] = 0
        for f in _BLANK:
            daily[f][lost] = np.nan
        return dataclasses.replace(ds, daily=daily)
    raise ValueError(f"unknown variant {kind!r}")


def world_checks(seed: int) -> dict[str, Any]:
    """S-1, S-3a and S-5 checks for one development world (reads the hidden truth)."""
    t = world_type(seed)
    ds = world_dataset(seed)
    weeks = tuple(sorted(set(SYN_SPLIT.train) | set(SYN_SPLIT.inner) | set(SYN_SPLIT.evaluate)))
    panel = build_panel(ds, weeks)
    hashes = ds.hashes()
    ii, ll = _rows(panel, SYN_SPLIT.train, "new", panel.y, ~ds.group_b())
    feats = inputs("M", "new")
    xtr, ytr = _feats(panel, ii, ll, feats), panel.y[ii, ll]
    prev = _prevalence(panel)

    def along(model: LRModel, coef: np.ndarray) -> Any:
        return lambda i: model.z(matrix(_week_X(panel, i), model.features)) @ coef

    m_real = fit_lr(xtr, ytr, feats)
    m_gate = fit_lr(xtr, ytr[rng_for("di-5.0", "S-5", "all_rows", ds.name).permutation(ytr.size)], feats)
    rng = rng_for("di-5.0", "diagnose", ds.name)
    perms = [_pak(panel, hashes, along(m := fit_lr(xtr, ytr[rng.permutation(ytr.size)], feats), m.coef))
             for _ in range(EXTRA_PERMUTATIONS)]
    dirs = [_pak(panel, hashes, along(m_gate, rng.standard_normal(int(m_gate.used.sum()))))
            for _ in range(RANDOM_DIRECTIONS)]
    out: dict[str, Any] = {
        "seed": seed, "world_type": t, "prevalence_new": prev,
        "s5": {"M_minus_prev": _pak(panel, hashes, along(m_real, m_real.coef)) - prev,
               "gate_draw_minus_prev": _pak(panel, hashes, along(m_gate, m_gate.coef)) - prev,
               "negated_gate_draw_minus_prev": _pak(panel, hashes, along(m_gate, -m_gate.coef)) - prev,
               "permutations_mean_minus_prev": float(np.nanmean(perms)) - prev,
               "random_directions_mean_minus_prev": float(np.nanmean(dirs)) - prev,
               "random_directions_sd": float(np.nanstd(dirs))}}
    if t != "N":   # in N the voltage shapes come from an independent decoy process (no fault link by design)
        w = build_world(seed, t)
        pre, flt = w.truth["precursor"], w.truth["fault"]
        acc: dict[str, list[tuple[float, float, float, float]]] = {"none": [], "precursor": [], "fault": []}
        for wk in SYN_SPLIT.evaluate:
            i = panel.index(wk)
            d = int(panel.D[i])
            for loc in np.flatnonzero(panel.Q[i]):
                st = "fault" if flt[loc, d] else "precursor" if pre[loc, d] else "none"
                acc[st].append((panel.X["v_drop"][i, loc], panel.X["v_low7"][i, loc], panel.X["v_brief7"][i, loc],
                                panel.y[i, loc]))
        resp: dict[str, Any] = {}
        for st, rows in acc.items():
            a = np.array(rows, float) if rows else np.full((1, 4), np.nan)
            with np.errstate(invalid="ignore"):
                resp[st] = {"quiet_rows": len(rows), "v_drop_mean_v": float(np.nanmean(a[:, 0])),
                            "v_low7_mean": float(np.nanmean(a[:, 1])), "v_brief7_mean": float(np.nanmean(a[:, 2])),
                            "next_week_rate": float(np.nanmean(a[:, 3]))}
        out["s1_state_at_D"] = resp
        if t == "G":
            ex = w.truth["exposed"].astype(float)
            x2 = np.column_stack([xtr, ex[ll] * panel.X["g_stress7"][ii, ll], ex[ll]])
            m2 = fit_lr(x2, ytr, (*feats, "true_exposed_x_g_stress7", "true_exposed"))

            def truth_score(i: int) -> np.ndarray:
                x = np.column_stack([matrix(_week_X(panel, i), feats), ex * panel.X["g_stress7"][i], ex])
                return m2.z(x) @ m2.coef

            out["s3a_M_plus_true_exposure_minus_M"] = (_pak(panel, hashes, truth_score)
                                                       - _pak(panel, hashes, along(m_real, m_real.coef)))
    return out


def robustness(args: tuple[int, str]) -> dict[str, Any]:
    seed, kind = args
    res = evaluate_dataset(variant(world_dataset(seed), kind), SYN_SPLIT, band=False)
    m, h, s = res["methods"]["M"]["new"], res["methods"]["H*"]["new"], res["system"]["new"]
    out: dict[str, Any] = {"seed": seed, "world_type": world_type(seed), "variant": kind,
                           "eligible_share": res["abstention"]["eligible_share"], "q_share": res["sizes"]["q_share"],
                           "M_minus_H*": m["p_at_k"] - h["p_at_k"], "system_minus_H*": s["p_at_k"] - h["p_at_k"],
                           "false_alerts_per_100_M": m["false_alerts_per_100"],
                           "false_alerts_per_100_H*": h["false_alerts_per_100"],
                           "severe_recall_M": m["severe_recall"], "severe_recall_H*": h["severe_recall"],
                           "defer_weeks": res["system"]["defer_weeks"]}
    for attr, groups in (("coverage_tercile", ("low", "mid", "high")), ("area", ("urban", "rural"))):
        for g in groups:
            r = res["subgroups"].get(attr, {}).get(g, {})
            if r.get("reported"):
                out[f"{attr}:{g}:M_minus_H*"] = r["M"]["p_at_k"] - r["H*"]["p_at_k"]
    return out


def _means(rows: list[dict[str, Any]], by: tuple[str, ...]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault("|".join(str(r[b]) for b in by), []).append(r)
    out: dict[str, Any] = {}
    for key, rs in groups.items():
        flat: dict[str, list[float]] = {}
        for r in rs:
            for k, v in _flatten(r).items():
                if isinstance(v, (int, float)) and k not in ("seed",) and v is not None and np.isfinite(v):
                    flat.setdefault(k, []).append(float(v))
        out[key] = {"worlds": len(rs), **{k: round(float(np.mean(v)), 4) for k, v in sorted(flat.items())}}
    return out


def _flatten(d: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out.update(_flatten(v, f"{prefix}{k}."))
        elif not isinstance(v, str):
            out[f"{prefix}{k}"] = v
    return out


def run_diagnostics(seeds: Sequence[int] | None = None, workers: int | None = None) -> dict[str, Any]:
    seeds = check_seeds5(list(seeds or DEV_SEEDS), "dev")
    w = workers or workers_default()
    jobs = [(s, k) for k in ("base", "latency3", "missing25") for s in seeds]
    with ProcessPoolExecutor(max_workers=w) as ex:
        checks = list(ex.map(world_checks, seeds))
        robust = list(ex.map(robustness, jobs))
    return {"label": "SYNTHETIC development diagnostics (descriptive; reads hidden truth; never a gate)",
            "seeds": [seeds[0], seeds[-1]], "worlds": len(seeds),
            "settings": {"random_directions": RANDOM_DIRECTIONS, "extra_permutations": EXTRA_PERMUTATIONS,
                         "missing_share": MISSING_SHARE, "extra_latency_days": EXTRA_LATENCY},
            "checks": checks, "checks_by_world_type": _means(checks, ("world_type",)),
            "robustness": robust, "robustness_by_variant_and_type": _means(robust, ("variant", "world_type"))}
