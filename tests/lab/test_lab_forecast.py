"""Forecast validation: chronological split, no leakage, baselines present (T-FC-01..06)."""

from __future__ import annotations

import numpy as np
import pytest

from urjasetu.lab.forecast import BASELINES, RidgeModel, feature_rows, metrics, stress_detection
from urjasetu.lab.time_features import TIME_FEATURE_VERSIONS


@pytest.mark.parametrize("version", TIME_FEATURE_VERSIONS)
def test_features_use_no_data_newer_than_d_minus_2(world, version: str) -> None:  # type: ignore[no-untyped-def]
    load = world.dt_underlying_kw.copy()
    d = 100
    X1 = feature_rows(load, world.temp_fc, world.weekend, np.array([d]), harmonic_features=version)
    load[d - 1] += 1000.0  # perturb the day before (not yet observed at issue time)
    load[d:] += 1000.0     # and the target day and later
    X2 = feature_rows(load, world.temp_fc, world.weekend, np.array([d]), harmonic_features=version)
    assert np.array_equal(X1, X2), "features leak information from D-1 or later"
    load[d - 2] += 1000.0
    X3 = feature_rows(load, world.temp_fc, world.weekend, np.array([d]), harmonic_features=version)
    assert not np.array_equal(X1, X3), "D-2 lag should be used"


def test_split_is_chronological_and_baselines_reported(fc) -> None:  # type: ignore[no-untyped-def]
    sp = fc.splits
    assert sp["train"][1] < sp["validation"][0] <= sp["validation"][1] < sp["test"][0] <= sp["test"][1] < 0
    models = {r["model"] for r in fc.evaluation}
    assert set(BASELINES) <= models
    for split in ("train", "validation", "test"):
        assert any(r["split"] == split for r in fc.evaluation)


def test_selection_is_min_validation_evening_mae(fc) -> None:  # type: ignore[no-untyped-def]
    val = {r["model"]: r["evening"]["mae_kw"] for r in fc.evaluation if r["split"] == "validation"}
    assert fc.selected_model == min(val, key=lambda m: val[m])


def test_quantiles_and_shapes(cfg, fc) -> None:  # type: ignore[no-untyped-def]
    assert fc.residual_q10_kw < fc.residual_q90_kw
    assert fc.season_p50.shape == (cfg.season_days, cfg.fleet.n_transformers, 96)
    assert np.all(fc.season_p10 <= fc.season_p50) and np.all(fc.season_p50 <= fc.season_p90)
    assert 0.7 <= fc.interval_coverage_val <= 0.9


def test_force_model_fallback(cfg, world) -> None:  # type: ignore[no-untyped-def]
    from urjasetu.lab.forecast import run_forecast
    c = cfg.model_copy(update={"forecast": cfg.forecast.model_copy(update={"force_model": "seasonal_d7"})})
    f = run_forecast(c, world)
    assert f.selected_model == "seasonal_d7" and "forced" in f.selection_reason


def test_metrics_known_values() -> None:
    y = np.array([10.0, 20.0, 30.0])
    m = metrics(y, y + np.array([1.0, -1.0, 2.0]))
    assert abs(m["mae_kw"] - 4 / 3) < 1e-12
    assert abs(m["rmse_kw"] - np.sqrt(6 / 3)) < 1e-12
    assert abs(m["bias_kw"] - 2 / 3) < 1e-12


def test_ridge_fits_training_only_standardisation() -> None:
    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, 3))
    y = X @ np.array([1.0, -2.0, 0.5]) + 3.0
    r = RidgeModel(lam=1e-6).fit(X, y)
    assert np.allclose(r.predict(X), y, atol=1e-4)
    mean_before = r.mean_.copy()
    r.predict(X + 100.0)  # predicting must not refit statistics
    assert np.array_equal(mean_before, r.mean_)


def test_stress_detection_counts() -> None:
    y = np.zeros(2 * 1 * 96)
    y[80] = 10.0  # day 0 evening stress
    yhat = np.zeros_like(y)
    yhat[96 + 80] = 10.0  # predicted on day 1 instead
    r = stress_detection(y, yhat, 2, 1, 5.0)
    assert r["stress_events"] == 1 and r["precision"] == 0.0 and r["recall"] == 0.0
