"""Forecast tests: determinism, leakage safety, and beating the seasonal-naive baseline."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pandas as pd

from urjasetu.forecast import (
    QuantileForecaster,
    build_features,
    evaluate,
    load_emarc_feeder,
    risk_window_targets,
    synthetic_feeder_history,
)


def test_history_is_deterministic_and_seed_sensitive():
    a, b = synthetic_feeder_history(30, seed=3), synthetic_feeder_history(30, seed=3)
    pd.testing.assert_frame_equal(a, b)
    assert not a.equals(synthetic_feeder_history(30, seed=4))


def test_features_use_only_day_ahead_safe_lags():
    h = synthetic_feeder_history(20, seed=1)
    f = build_features(h)
    row = f.iloc[0]
    assert row["lag_24h"] == h.loc[f.index[0] - pd.Timedelta(hours=24), "net_load_kw"]
    assert row["lag_168h"] == h.loc[f.index[0] - pd.Timedelta(hours=168), "net_load_kw"]


def test_model_beats_seasonal_naive_on_time_ordered_split():
    m = evaluate(synthetic_feeder_history(120, seed=1))
    assert m["mae_model_kw"] < m["mae_baseline_kw"]
    assert m["mae_evening_model_kw"] < m["mae_evening_baseline_kw"]


def test_quantile_bands_are_monotone():
    feats = build_features(synthetic_feeder_history(60, seed=2))
    pred = QuantileForecaster.fit(feats).predict(feats.tail(48))
    assert (pred["p10"] <= pred["p50"]).all() and (pred["p50"] <= pred["p90"]).all()


def test_risk_window_targets_capped_and_thresholded():
    idx = pd.date_range("2026-06-01", periods=3, freq="h")
    pred = pd.DataFrame({"p90": [10.0, 30.0, 100.0]}, index=idx)
    t = risk_window_targets(pred, threshold_kw=20.0, max_target_kwh=15.0)
    assert t == {1: 10.0, 2: 15.0}


def test_emarc_feeder_uses_whole_home_meters_of_region_and_requires_full_hours(tmp_path):
    info = pd.DataFrame(
        {"deployment_id": ["D1", "D2", "D3", "D4"], "Deployment type": ["Mainline", "Mainline", "appliance", "Mainline"],
         "Region": ["Pune city", "Pune city", "Pune city", "Gonda"]}
    )
    info_path = tmp_path / "info.xlsx"
    info.to_excel(info_path, index=False)
    rows = [(d, b, "1/2/2019", kw) for d, kw in [("D1", 0.1), ("D2", 0.3), ("D3", 9.0), ("D4", 9.0)] for b in range(4)]
    rows += [("D1", 4, "1/2/2019", 0.1), ("D2", 4, "1/2/2019", 0.3)]  # hour 1 has only one block of four
    blocks = tmp_path / "blocks.csv"
    pd.DataFrame(rows, columns=["deployment_id", "block", "date", "Load (kW)"]).to_csv(blocks, index=False)
    f = load_emarc_feeder(str(blocks), str(info_path), n_homes=40, min_homes=2)
    assert len(f) == 24
    assert abs(f.loc["2019-01-02 00:00", "net_load_kw"] - 8.0) < 1e-9  # mean 0.2 kW x 40; appliance and Gonda ignored
    assert pd.isna(f.loc["2019-01-02 01:00", "net_load_kw"])
