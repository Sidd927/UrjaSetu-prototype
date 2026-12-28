"""Rankings for every registered method (docs/phase5/05 A7) and the A8 band and reason codes.

HONESTY NOTES
- The event-history methods (H7, H28, H84, Hall28, Hrec, H-LR) and the best of them, H*, are the comparator a
  utility already has. UrjaSetu's method M is a fixed logistic regression on event history plus supply-quality
  signals; nothing is tuned (05 A7: C = 1, no class weights).
- A reason code names the largest positive terms of the fitted model for that location; it is a description of the
  model, not a diagnosis of the supply.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field

import numpy as np

from .config import (
    BAND_PCT,
    G_FEATURES,
    H_E,
    H_Q,
    LR_PARAMS,
    NO_DOMINANT_FACTOR,
    REASON_OF_FEATURE,
    S_FEATURES,
    V_FEATURES,
    WINSOR_PCT,
)

# rule methods: (primary, ascending, secondary, ascending); ties after both keys go to the location-key hash
RULES: dict[str, tuple[str, bool, str | None, bool]] = {
    "H7": ("h_ev7", False, "h_all28", False),
    "H28": ("h_ev28", False, "h_all28", False),
    "H84": ("h_ev84", False, "h_all28", False),
    "Hall28": ("h_all28", False, "h_ev84", False),
    "Hrec": ("h_rec", True, "h_ev84", False),
    "S": ("s_ly", False, "h_ev84", False),
    "Vrule": ("v_low7", False, "v_drop", True),
}
LR_GROUPS: dict[str, tuple[str, ...]] = {"H-LR": ("H",), "V-LR": ("V",), "G-LR": ("G",), "M": ("H", "V"),
                                         "HS-LR": ("H", "S"), "HG-LR": ("H", "G"), "MG": ("H", "V", "G"),
                                         "Full": ("H", "V", "G", "S"), "M-all": ("H", "V")}
RULE_REASON = {"H7": "EVENING_HISTORY", "H28": "EVENING_HISTORY", "H84": "EVENING_HISTORY", "Hrec": "EVENING_HISTORY",
               "Hall28": "ALLHOURS_EVENTS", "S": "SEASONAL", "Vrule": "LOW_VOLTAGE", "R": "RANDOM_CONTROL",
               "Oracle": "ORACLE"}
METHOD_LABELS = {
    "R": "No skill: random order (expected precision = prevalence)",
    "H7": "Evening interruptions, last 7 days", "H28": "Evening interruptions, last 28 days",
    "H84": "Evening interruptions, last 84 days", "Hall28": "All-hours interruptions, last 28 days",
    "Hrec": "Most recent evening interruption", "H-LR": "Fitted event history (logistic)",
    "S": "Same weeks last year", "Vrule": "Low-voltage share, last 7 days",
    "V-LR": "Supply-quality signals only (logistic)", "G-LR": "Gap context only (logistic)",
    "M": "UrjaSetu: event history + supply-quality signals (logistic)",
    "HS-LR": "Event history + last year's season", "HG-LR": "Event history + gap context",
    "MG": "UrjaSetu + gap context", "Full": "Event history + supply quality + gap + season",
    "M-all": "UrjaSetu on all-hours interruptions", "Oracle": "Oracle (knows the outcome; method check only)",
}


def inputs(method: str, list_kind: str) -> tuple[str, ...]:
    """Feature names for a fitted method. On the new-problem list h_ev7 and h_ev28 are 0 by definition (A6)."""
    out: list[str] = []
    for g in LR_GROUPS[method]:
        out += {"H": list(H_Q if list_kind == "new" else H_E), "V": list(V_FEATURES), "G": list(G_FEATURES),
                "S": list(S_FEATURES)}[g]
    return tuple(out)


def matrix(X: dict[str, np.ndarray], features: tuple[str, ...]) -> np.ndarray:
    return np.column_stack([np.asarray(X[f], float) for f in features]) if features else np.zeros((0, 0))


def _expit(x: np.ndarray) -> np.ndarray:
    return np.asarray(1.0 / (1.0 + np.exp(-np.clip(x, -50, 50))))


@dataclass
class LRModel:
    """A7: winsorised at the training P0.5-P99.5, median-filled, standardised, L2 logistic with C = 1."""

    features: tuple[str, ...]
    lo: np.ndarray
    hi: np.ndarray
    med: np.ndarray
    mean: np.ndarray
    sd: np.ndarray
    used: np.ndarray
    coef: np.ndarray
    intercept: float
    prevalence: float
    n_train: int
    constant: bool
    notes: list[str] = field(default_factory=list)

    def z(self, X: np.ndarray) -> np.ndarray:
        Xc = np.clip(X, self.lo, self.hi)
        Xc = np.where(np.isnan(Xc), self.med, Xc)
        with np.errstate(invalid="ignore", divide="ignore"):
            Z = (Xc - self.mean) / np.where(self.sd > 0, self.sd, 1.0)
        return np.asarray(Z[:, self.used])

    def predict(self, X: np.ndarray) -> np.ndarray:
        if self.constant or X.shape[0] == 0:
            return np.full(X.shape[0], self.prevalence)
        return _expit(self.z(X) @ self.coef + self.intercept)

    def contributions(self, X: np.ndarray) -> np.ndarray:
        if self.constant:
            return np.zeros((X.shape[0], 0))
        return np.asarray(self.z(X) * self.coef[None, :])

    def used_features(self) -> list[str]:
        return [f for f, u in zip(self.features, self.used, strict=True) if u]

    def out_of_range(self, xm: np.ndarray) -> np.ndarray:
        """A8 OUT_OF_RANGE: any model input outside its training P0.5-P99.5 range (blank inputs are not)."""
        if xm.shape[0] == 0:
            return np.zeros(0, bool)
        with np.errstate(invalid="ignore"):
            bad = ((xm < self.lo) | (xm > self.hi)) & np.isfinite(xm)
        return np.asarray(bad[:, self.used].any(axis=1)) if self.used.any() else np.zeros(xm.shape[0], bool)

    def summary(self) -> dict[str, object]:
        return {"features": list(self.features), "used": self.used_features(), "n_train": self.n_train,
                "prevalence": round(self.prevalence, 6), "constant": self.constant, "notes": self.notes,
                "coef": {f: round(float(c), 6) for f, c in zip(self.used_features(), self.coef, strict=True)},
                "intercept": round(float(self.intercept), 6)}


def fit_lr(X: np.ndarray, y: np.ndarray, features: tuple[str, ...]) -> LRModel:
    y = np.asarray(y, float)
    n, p = X.shape
    prev = float(y.mean()) if n else 0.0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        lo = np.nanpercentile(X, WINSOR_PCT[0], axis=0) if n else np.full(p, np.nan)
        hi = np.nanpercentile(X, WINSOR_PCT[1], axis=0) if n else np.full(p, np.nan)
        Xc = np.clip(X, lo, hi)
        med = np.nanmedian(Xc, axis=0) if n else np.full(p, np.nan)
    Xf = np.where(np.isnan(Xc), med, Xc)
    mean = np.nanmean(Xf, axis=0) if n else np.zeros(p)
    sd = np.nanstd(Xf, axis=0) if n else np.zeros(p)
    used = np.isfinite(med) & np.isfinite(sd) & (sd > 1e-12)
    notes = [f"{f}: no training variation, dropped" for f, u in zip(features, used, strict=True) if not u]
    lo, hi = np.where(np.isfinite(lo), lo, -np.inf), np.where(np.isfinite(hi), hi, np.inf)
    med = np.where(np.isfinite(med), med, 0.0)
    if n == 0 or len(np.unique(y)) < 2 or not used.any():
        notes.append("constant model: training prevalence (one class or no usable input)")
        return LRModel(features, lo, hi, med, mean, sd, used, np.zeros(int(used.sum())), 0.0, prev, n, True, notes)
    from sklearn.linear_model import LogisticRegression

    Z = (Xf[:, used] - mean[used]) / sd[used]
    clf = LogisticRegression(**LR_PARAMS)
    clf.fit(Z, y.astype(int))
    return LRModel(features, lo, hi, med, mean, sd, used, clf.coef_[0].astype(float), float(clf.intercept_[0]), prev,
                   n, False, notes)


def _sort_key(x: np.ndarray, ascending: bool) -> np.ndarray:
    k = np.asarray(x, float).copy() if ascending else -np.asarray(x, float)
    k[np.isnan(k)] = np.inf          # blanks last, whichever the direction
    return k


def order_by(pop: np.ndarray, hashes: np.ndarray, primary: np.ndarray, p_asc: bool = False,
             secondary: np.ndarray | None = None, s_asc: bool = False) -> np.ndarray:
    """Population indices, best first: primary, then secondary, then the location-key hash (A7)."""
    idx = np.flatnonzero(pop)
    k1 = _sort_key(primary[idx], p_asc)
    k2 = _sort_key(secondary[idx], s_asc) if secondary is not None else np.zeros(idx.size)
    return idx[np.lexsort((hashes[idx], k2, k1))]


def rule_order(method: str, X: dict[str, np.ndarray], pop: np.ndarray, hashes: np.ndarray) -> np.ndarray:
    prim, pa, sec, sa = RULES[method]
    return order_by(pop, hashes, X[prim], pa, X[sec] if sec else None, sa)


def rule_score(method: str, X: dict[str, np.ndarray]) -> np.ndarray:
    """A single score per location for AUPRC: the primary key, signed so that larger means earlier."""
    prim, pa, _, _ = RULES[method]
    v = -np.asarray(X[prim], float) if pa else np.asarray(X[prim], float)
    lowest = np.nanmin(v) if np.isfinite(v).any() else 0.0
    return np.where(np.isfinite(v), v, lowest - 1.0)


def reason_codes(model: LRModel, Xrow: np.ndarray) -> list[str]:
    """A8: the codes of the two largest positive terms of coefficient x standardised value."""
    if model.constant:
        return [NO_DOMINANT_FACTOR]
    contrib = model.contributions(Xrow[None, :])[0]
    feats = model.used_features()
    top = [i for i in np.argsort(-contrib)[:2] if contrib[i] > 0]
    out: list[str] = []
    for i in top:
        code = REASON_OF_FEATURE[feats[i]]
        if code not in out:
            out.append(code)
    return out or [NO_DOMINANT_FACTOR]


def bootstrap_band(X: np.ndarray, y: np.ndarray, groups: np.ndarray, features: tuple[str, ...], X_eval: np.ndarray,
                   n_refits: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """A8: refit on location-cluster bootstrap resamples of the training rows; the P10 and P90 predictions."""
    uniq = np.unique(groups)
    rows_of = {g: np.flatnonzero(groups == g) for g in uniq}
    preds = np.empty((n_refits, X_eval.shape[0]))
    for b in range(n_refits):
        pick = rng.choice(uniq, size=uniq.size, replace=True)
        rows = np.concatenate([rows_of[g] for g in pick])
        preds[b] = fit_lr(X[rows], y[rows], features).predict(X_eval)
    return np.percentile(preds, BAND_PCT[0], axis=0), np.percentile(preds, BAND_PCT[1], axis=0)
