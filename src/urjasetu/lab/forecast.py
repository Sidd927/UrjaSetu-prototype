"""Day-ahead DT load forecasting with honest baselines (FORECAST_SIMULATION_AND_VALIDATION_PLAN §2-5).

Target: DT underlying load (kW) for every 15-min block of day D, issued at D-1 18:00.
Leakage rule: a forecast for day D may use load observations up to day D-2 only (the D-1 evening
has not happened at issue time), plus the day-ahead *temperature forecast* for D.
The six time-of-day harmonic features come from a versioned table (time_features.py, Stage 5L), selected by
``cfg.forecast.harmonic_features``. Since Stage 5M the canonical table is the default for new runs and the historical
libm version is an explicit legacy mode; below the configuration nothing defaults a version (``feature_rows`` and
``ForecastResult`` require it), so no caller can pick one silently.
All evaluation here is on SYNTHETIC data and is labelled as such.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from .config import BLOCKS_PER_DAY, ScenarioConfig
from .synth import World
from .time_features import day_block_features

MIN_LAG_DAYS = 2
FIRST_USABLE_DAY = 28
EVENING = slice(68, 94)  # 17:00-23:30, the dispatch-relevant window
MODEL_LABELS = {
    "persistence_d2": "Persistence (same block, D-2)",
    "seasonal_d7": "Seasonal naive (same block, D-7)",
    "same_block_mean_4w": "Same-block mean of last 4 weeks",
    "ridge": "Ridge regression (temperature + lags + calendar)",
    "gbm": "Gradient boosting (sklearn HistGradientBoosting)",
}
BASELINES = ("persistence_d2", "seasonal_d7", "same_block_mean_4w")


HARMONIC_COLUMNS = slice(7, 13)  # lag2, lag7, mean4, t, t*evening, tmax, weekend | 6 harmonics | evening, one-hot DT


def feature_rows(load: np.ndarray, temp_fc: np.ndarray, weekend: np.ndarray, days: np.ndarray, *,
                 harmonic_features: str) -> np.ndarray:
    """Features for (day, dt, block) rows, ordered day-major then dt then block.

    Uses only ``load[d - 2]`` and older for target day ``d`` (asserted by tests). Columns ``HARMONIC_COLUMNS`` are the
    six time-of-day harmonics of the requested version (time_features.py); every other column is independent of it.
    The version is required (keyword-only, no default) so a caller can never pick one silently (Stage 5M).
    """
    n_dt = load.shape[1]
    b = np.arange(BLOCKS_PER_DAY)
    harm = day_block_features(harmonic_features)
    evening = ((b >= 68) & (b < 94)).astype(float)
    rows = []
    for d in days:
        if d < FIRST_USABLE_DAY:
            raise ValueError("insufficient history for lag features")
        lag2 = load[d - 2]
        lag7 = load[d - 7]
        mean4 = np.mean([load[d - 7 * w] for w in (1, 2, 3, 4)], axis=0)
        t = temp_fc[d]
        tmax = float(t.max())
        for k in range(n_dt):
            onehot = np.zeros((BLOCKS_PER_DAY, n_dt))
            onehot[:, k] = 1.0
            rows.append(np.column_stack([
                lag2[k], lag7[k], mean4[k], t, t * evening, np.full(BLOCKS_PER_DAY, tmax),
                np.full(BLOCKS_PER_DAY, float(weekend[d])), harm, evening, onehot,
            ]))
    return np.vstack(rows)


def targets(load: np.ndarray, days: np.ndarray) -> np.ndarray:
    return np.concatenate([load[d].reshape(-1) for d in days])


def baseline_predict(name: str, X: np.ndarray) -> np.ndarray:
    col = {"persistence_d2": 0, "seasonal_d7": 1, "same_block_mean_4w": 2}[name]
    return X[:, col].copy()


@dataclass
class RidgeModel:
    lam: float = 1.0
    mean_: np.ndarray | None = None
    std_: np.ndarray | None = None
    coef_: np.ndarray | None = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> RidgeModel:
        self.mean_ = X.mean(axis=0)
        self.std_ = np.where(X.std(axis=0) > 1e-9, X.std(axis=0), 1.0)  # fitted on training rows only
        Z = np.column_stack([np.ones(len(X)), (X - self.mean_) / self.std_])
        reg = self.lam * np.eye(Z.shape[1])
        reg[0, 0] = 0.0
        self.coef_ = np.linalg.solve(Z.T @ Z + reg, Z.T @ y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        assert self.coef_ is not None and self.mean_ is not None and self.std_ is not None
        Z = np.column_stack([np.ones(len(X)), (X - self.mean_) / self.std_])
        return Z @ self.coef_


def _gbm() -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(max_iter=150, learning_rate=0.08, max_leaf_nodes=31,
                                         min_samples_leaf=40, early_stopping=False, random_state=0)


def metrics(y: np.ndarray, yhat: np.ndarray) -> dict[str, float]:
    err = yhat - y
    return {
        "mae_kw": float(np.mean(np.abs(err))),
        "rmse_kw": float(np.sqrt(np.mean(err ** 2))),
        # MAPE is appropriate here: DT load is strictly positive (min well above zero).
        "mape_pct": float(np.mean(np.abs(err) / np.maximum(np.abs(y), 1e-6)) * 100.0),
        "bias_kw": float(np.mean(err)),
    }


def stress_detection(y: np.ndarray, yhat: np.ndarray, n_days: int, n_dt: int, threshold_kw: float) -> dict[str, float]:
    """Precision/recall of 'evening peak exceeds threshold' at (day, DT) level."""
    yy = y.reshape(n_days, n_dt, BLOCKS_PER_DAY)[:, :, EVENING].max(axis=2)
    pp = yhat.reshape(n_days, n_dt, BLOCKS_PER_DAY)[:, :, EVENING].max(axis=2)
    actual, pred = yy > threshold_kw, pp > threshold_kw
    tp = int((actual & pred).sum())
    fp = int((~actual & pred).sum())
    fn = int((actual & ~pred).sum())
    precision = tp / (tp + fp) if tp + fp else float("nan")
    recall = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * precision * recall / (precision + recall) if tp else 0.0
    return {"stress_events": int(actual.sum()), "precision": precision, "recall": recall, "f1": f1}


@dataclass
class ForecastResult:
    selected_model: str
    selection_reason: str
    splits: dict[str, list[int]]
    evaluation: list[dict[str, Any]]          # per model x split metrics
    residual_q10_kw: float
    residual_q90_kw: float
    interval_coverage_val: float
    harmonic_features: str                    # time-of-day feature version the models used; required (Stage 5L/5M)
    season_p50: np.ndarray                    # (season, n_dt, 96)
    season_p10: np.ndarray
    season_p90: np.ndarray
    season_actual: np.ndarray                 # underlying (no-outage) DT load, for display
    season_eval: list[dict[str, Any]]
    test_series: dict[str, Any] = field(default_factory=dict)
    provenance: str = "SYNTHETIC: models trained and evaluated on synthetic DT load; not field accuracy"


def _forecast_key(cfg: ScenarioConfig) -> str:
    # Only inputs that change DT demand or the evaluation threshold. Participation, mechanism mix and
    # battery parameters do not change underlying demand (synth draws are consumed identically).
    f = cfg.fleet
    relevant = {
        "seed": cfg.seed, "season_days": cfg.season_days, "history_days": cfg.history_days,
        "season_start_doy": cfg.season_start_doy, "n_dt": f.n_transformers, "per_dt": f.homes_per_transformer,
        "rating": f.transformer_rating_kva, "pf": f.power_factor, "segment_mix": f.segment_mix,
        "non_res": f.non_residential_kw, "forecast": cfg.forecast.model_dump(mode="json"),
        "target_loading": cfg.dispatch.target_loading,
    }
    return json.dumps(relevant, sort_keys=True)


_WORLD_REGISTRY: dict[str, tuple[ScenarioConfig, World]] = {}


def run_forecast(cfg: ScenarioConfig, world: World) -> ForecastResult:
    key = _forecast_key(cfg)
    _WORLD_REGISTRY[key] = (cfg, world)
    return _run_forecast_cached(key)


@lru_cache(maxsize=16)
def _run_forecast_cached(key: str) -> ForecastResult:
    cfg, world = _WORLD_REGISTRY.pop(key)
    return _run_forecast(cfg, world)


def _run_forecast(cfg: ScenarioConfig, world: World) -> ForecastResult:
    load = world.dt_underlying_kw
    hist, S, n_dt = world.history_days, world.season_days, cfg.fleet.n_transformers
    threshold = world.dt_rating_kw(cfg) * cfg.dispatch.target_loading
    # Chronological split. Validation and test are the 30-day windows immediately before the season,
    # i.e. the same (hot) regime the model will be used in; training is everything earlier.
    usable = np.arange(FIRST_USABLE_DAY, hist)
    train, val, test = usable[:-60], usable[-60:-30], usable[-30:]
    season = np.arange(hist, hist + S)
    split_days = {"train": train, "validation": val, "test": test}
    hf = cfg.forecast.harmonic_features
    X = {k: feature_rows(load, world.temp_fc, world.weekend, v, harmonic_features=hf) for k, v in split_days.items()}
    y = {k: targets(load, v) for k, v in split_days.items()}
    Xs, ys = feature_rows(load, world.temp_fc, world.weekend, season, harmonic_features=hf), targets(load, season)
    evening_mask_row = np.zeros(BLOCKS_PER_DAY, dtype=bool)
    evening_mask_row[EVENING] = True

    def ev(arr: np.ndarray) -> np.ndarray:
        return np.tile(evening_mask_row, len(arr) // BLOCKS_PER_DAY)

    preds: dict[str, dict[str, np.ndarray]] = {}
    fitted: dict[str, Any] = {}
    for mname in cfg.forecast.models:
        name: str = mname
        if name in BASELINES:
            preds[name] = {k: baseline_predict(name, X[k]) for k in X} | {"season": baseline_predict(name, Xs)}
            continue
        model: Any = RidgeModel(lam=3.0) if name == "ridge" else _gbm()
        model.fit(X["train"], y["train"])
        fitted[name] = model
        preds[name] = {k: model.predict(X[k]) for k in X}

    evaluation: list[dict[str, Any]] = []
    for name, pr in preds.items():
        for split in ("train", "validation", "test"):
            m_all = metrics(y[split], pr[split])
            mask = ev(y[split])
            m_ev = metrics(y[split][mask], pr[split][mask])
            days_n = len(split_days[split])
            evaluation.append({
                "model": name, "label": MODEL_LABELS[name], "split": split, "days": days_n,
                "is_baseline": name in BASELINES, "all_blocks": m_all, "evening": m_ev,
                "stress_detection": stress_detection(y[split], pr[split], days_n, n_dt, threshold),
            })

    selected: str
    if cfg.forecast.force_model:
        if cfg.forecast.force_model not in preds:
            raise ValueError(f"force_model {cfg.forecast.force_model!r} not among configured models")
        selected, reason = cfg.forecast.force_model, "forced by configuration"
    else:
        val_mae = {r["model"]: r["evening"]["mae_kw"] for r in evaluation if r["split"] == "validation"}
        selected = min(val_mae, key=lambda m: val_mae[m])
        best_base = min((m for m in val_mae if m in BASELINES), key=lambda m: val_mae[m], default=None)
        reason = (f"lowest validation evening MAE ({val_mae[selected]:.2f} kW)"
                  + (f"; best baseline {best_base} = {val_mae[best_base]:.2f} kW" if best_base else ""))

    # Uncertainty: empirical residual quantiles on validation evening blocks of the train-only fit.
    vmask = ev(y["validation"])
    resid = (y["validation"] - preds[selected]["validation"])[vmask]
    q10, q90 = float(np.quantile(resid, 0.10)), float(np.quantile(resid, 0.90))
    cover = float(np.mean((resid >= q10) & (resid <= q90)))

    # Operational model for the season: refit on train+validation (test stays untouched by selection).
    for name, mdl in fitted.items():
        preds[name]["season"] = mdl.predict(Xs)
    if selected in fitted:
        Xtv = np.vstack([X["train"], X["validation"]])
        ytv = np.concatenate([y["train"], y["validation"]])
        op = RidgeModel(lam=3.0) if selected == "ridge" else _gbm()
        op.fit(Xtv, ytv)
        preds[selected]["season"] = op.predict(Xs)
    season_pred = preds[selected]["season"]
    season_eval = []
    smask = ev(ys)
    for name, pr in preds.items():
        season_eval.append({"model": name, "label": MODEL_LABELS[name], "is_baseline": name in BASELINES,
                            "evening": metrics(ys[smask], pr["season"][smask]),
                            "stress_detection": stress_detection(ys, pr["season"], S, n_dt, threshold)})

    p50 = season_pred.reshape(S, n_dt, BLOCKS_PER_DAY)
    test_days = len(test)
    test_series = {
        "dt_index": 1 if n_dt > 1 else 0,
        "days": [int(d - hist) for d in test[-14:]],
        "actual_kw": y["test"].reshape(test_days, n_dt, BLOCKS_PER_DAY)[-14:, 1 if n_dt > 1 else 0].round(2).tolist(),
        "predicted_kw": {name: pr["test"].reshape(test_days, n_dt, BLOCKS_PER_DAY)[-14:, 1 if n_dt > 1 else 0]
                         .round(2).tolist() for name, pr in preds.items()},
    }
    return ForecastResult(
        selected_model=selected, selection_reason=reason,
        splits={k: [int(v[0] - hist), int(v[-1] - hist)] for k, v in split_days.items()},
        evaluation=evaluation, residual_q10_kw=q10, residual_q90_kw=q90, interval_coverage_val=cover,
        season_p50=p50, season_p10=p50 + q10, season_p90=p50 + q90,
        season_actual=load[hist:hist + S].copy(), season_eval=season_eval, test_series=test_series,
        harmonic_features=hf,
    )
