"""Ranking and outcome metrics, the seed bootstrap and the registered verdict rules (docs/phase4/02 A7, A10)."""

from __future__ import annotations

import itertools
import math
from typing import Any

import numpy as np

BOOT_REPS = 10_000
BOOT_SEED = 4004


def ranking_metrics(order: np.ndarray, y: np.ndarray, gain: np.ndarray, critical: np.ndarray, k: int) -> dict[str,
                                                                                                              float]:
    """P@K, R@K, NDCG@K (gain = no-action gap CIH), average precision, FPR@K and missed-critical for one ranking."""
    n = len(order)
    y = np.asarray(y, dtype=bool)
    top = np.asarray(order[:k], dtype=int)
    tp = int(y[top].sum())
    pos = int(y.sum())
    disc = 1.0 / np.log2(np.arange(2, k + 2))
    dcg = float((gain[top] * disc[: len(top)]).sum())
    ideal = np.sort(gain)[::-1][:k]
    idcg = float((ideal * disc[: len(ideal)]).sum())
    hits = y[np.asarray(order, dtype=int)]
    prec = np.cumsum(hits) / np.arange(1, n + 1)
    return {
        "p_at_k": tp / k,
        "r_at_k": (tp / pos) if pos else math.nan,
        "ndcg_at_k": (dcg / idcg) if idcg > 0 else math.nan,
        "ap": float((prec * hits).sum() / pos) if pos else math.nan,
        "fpr_at_k": ((k - tp) / (n - pos)) if n > pos else math.nan,
        "missed_critical": float(int(critical.sum()) - int(critical[top].sum())),
        "critical": float(critical.sum()),
        "positives": float(pos),
        "tp": float(tp),
    }


def brier(p: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean((np.asarray(p, dtype=float) - np.asarray(y, dtype=float)) ** 2))


def brier_skill(p: np.ndarray, y: np.ndarray, pi: float) -> float:
    ref = pi * (1 - pi)
    return 1.0 - brier(p, y) / ref if ref > 0 else math.nan


def reliability_bins(p: np.ndarray, y: np.ndarray, edges: tuple[float, ...] = (0, .1, .2, .4, .6, .8, 1.0001)
                     ) -> list[dict[str, float]]:
    out = []
    for lo, hi in itertools.pairwise(edges):
        m = (p >= lo) & (p < hi)
        out.append({"lo": lo, "hi": min(hi, 1.0), "n": int(m.sum()),
                    "mean_p": float(p[m].mean()) if m.any() else math.nan,
                    "observed": float(y[m].mean()) if m.any() else math.nan})
    return out


def top_k_jaccard(a: np.ndarray, b: np.ndarray, k: int) -> float:
    sa, sb = set(np.asarray(a[:k]).tolist()), set(np.asarray(b[:k]).tolist())
    return len(sa & sb) / len(sa | sb) if sa | sb else 1.0


def kendall_tau(a: np.ndarray, b: np.ndarray) -> float:
    """Kendall's tau between two full rankings (positions), O(n^2) for n = 120."""
    n = len(a)
    ra = np.empty(n)
    rb = np.empty(n)
    ra[np.asarray(a, dtype=int)] = np.arange(n)
    rb[np.asarray(b, dtype=int)] = np.arange(n)
    da = np.sign(ra[:, None] - ra[None, :])
    db = np.sign(rb[:, None] - rb[None, :])
    iu = np.triu_indices(n, 1)
    return float((da[iu] * db[iu]).sum() / len(iu[0]))


# ---------------------------------------------------------------------------------------------- bootstrap
def boot_index(n_seeds: int) -> np.ndarray:
    return np.random.default_rng(BOOT_SEED).integers(0, n_seeds, size=(BOOT_REPS, n_seeds))


def ci_mean(x: np.ndarray, idx: np.ndarray | None = None) -> tuple[float, float, float]:
    x = np.asarray(x, dtype=float)
    idx = boot_index(len(x)) if idx is None else idx
    means = x[idx].mean(axis=1)
    return float(x.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def ci_ratio(num: np.ndarray, den: np.ndarray, idx: np.ndarray | None = None) -> tuple[float, float, float]:
    """Ratio of seed sums (pooled), with a seed-bootstrap interval."""
    num, den = np.asarray(num, dtype=float), np.asarray(den, dtype=float)
    idx = boot_index(len(num)) if idx is None else idx
    with np.errstate(divide="ignore", invalid="ignore"):
        r = num[idx].sum(axis=1) / den[idx].sum(axis=1)
    point = float(num.sum() / den.sum()) if den.sum() > 0 else math.nan
    r = r[np.isfinite(r)]
    if not len(r):
        return point, math.nan, math.nan
    return point, float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))


def d28(x: np.ndarray, threshold: float, idx: np.ndarray | None = None) -> dict[str, Any]:
    """D2-8: PASS if mean >= threshold and CI lower bound > 0; FAIL if CI upper bound < threshold or mean <= 0."""
    mean, lo, hi = ci_mean(x, idx)
    if mean >= threshold and lo > 0:
        v = "PASS"
    elif hi < threshold or mean <= 0:
        v = "FAIL"
    else:
        v = "INCONCLUSIVE"
    return {"rule": "D2-8", "threshold": threshold, "mean": mean, "ci95": [lo, hi], "verdict": v}


def level(x: np.ndarray | tuple[float, float, float], theta: float, idx: np.ndarray | None = None) -> dict[str, Any]:
    """PASS if CI lower bound >= theta; FAIL if CI upper bound < theta; else INCONCLUSIVE."""
    mean, lo, hi = x if isinstance(x, tuple) else ci_mean(x, idx)
    v = "PASS" if lo >= theta else ("FAIL" if hi < theta else "INCONCLUSIVE")
    return {"rule": "level", "threshold": theta, "mean": mean, "ci95": [lo, hi], "verdict": v}


def noninferior(x: np.ndarray, margin: float, idx: np.ndarray | None = None) -> dict[str, Any]:
    """PASS if mean <= 0 and CI upper bound < margin; FAIL if CI lower bound > 0; else INCONCLUSIVE."""
    mean, lo, hi = ci_mean(x, idx)
    v = "PASS" if (mean <= 0 and hi < margin) else ("FAIL" if lo > 0 else "INCONCLUSIVE")
    return {"rule": "non-inferiority", "margin": margin, "mean": mean, "ci95": [lo, hi], "verdict": v}


def limit(value: float, maximum: float) -> dict[str, Any]:
    return {"rule": "limit", "maximum": maximum, "value": value, "verdict": "PASS" if value <= maximum else "FAIL"}


def combine(verdicts: list[str]) -> str:
    if any(v == "FAIL" for v in verdicts):
        return "FAIL"
    if any(v != "PASS" for v in verdicts):
        return "INCONCLUSIVE"
    return "PASS"
