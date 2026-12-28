"""Day-ahead feeder net-load forecast with P10/P50/P90 bands, and the dispatch target derived from it.

HONESTY NOTES
- Two load histories are supported. `synthetic_feeder_history` is a seeded generator shaped like an Indian
  residential feeder, not measured data. `load_emarc_feeder` is REAL metered load from Prayas eMARC homes.
- eMARC homes were not on one physical feeder. Averaging them and scaling to n_homes gives a "pseudo-feeder":
  a real demand shape, but not a real transformer's load, and with no rooftop solar netted off.
- `fetch_open_meteo` can pull a real hourly forecast for the same weather columns; the demo does not use it.
- Only lags >= 24h are used as features, so every prediction is a legitimate day-ahead forecast.
"""

from __future__ import annotations

from dataclasses import dataclass

import lightgbm as lgb
import numpy as np
import pandas as pd

QUANTILES = (0.1, 0.5, 0.9)
FEATURES = ["hour", "dow", "hour_sin", "hour_cos", "temp_c", "ghi_wm2", "cloud_pct", "lag_24h", "lag_168h"]


def synthetic_feeder_history(n_days: int, seed: int, n_homes: int = 40, start: str = "2026-03-01") -> pd.DataFrame:
    """Hourly net load (kW) of an n_homes feeder plus the weather that drove it. SYNTHETIC."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=n_days * 24, freq="h")
    hour = idx.hour.to_numpy()
    doy = idx.dayofyear.to_numpy()

    # Weather: seasonal temperature + diurnal swing; clear-sky GHI dimmed by a persistent cloud process.
    temp = 30 + 6 * np.sin(2 * np.pi * (doy - 90) / 365) + 5 * np.sin(2 * np.pi * (hour - 9) / 24)
    temp += np.repeat(rng.normal(0, 1.5, n_days), 24)
    cloud = np.clip(np.repeat(rng.beta(1.5, 3, n_days) * 100, 24) + rng.normal(0, 8, len(idx)), 0, 100)
    clear_sky = 950 * np.clip(np.sin(np.pi * (hour - 6) / 12), 0, None)
    ghi = clear_sky * (1 - 0.75 * cloud / 100)

    # Demand per home (kW): morning bump, strong evening peak, heat-driven cooling load.
    base = (
        0.25
        + 0.20 * np.exp(-((hour - 7.5) ** 2) / 4)
        + 0.55 * np.exp(-((hour - 20) ** 2) / 5)
        + 0.10 * np.exp(-((hour - 13) ** 2) / 10)
    )
    cooling = 0.045 * np.clip(temp - 27, 0, None) * (0.4 + 0.6 * np.exp(-((hour - 21) ** 2) / 40))
    weekend = np.where(idx.dayofweek >= 5, 1.08, 1.0)
    demand = (base + cooling) * weekend * n_homes
    solar = 0.30 * (ghi / 1000) * n_homes * 0.35  # ~35% of homes with a 0.3 kW-per-1000 W/m2 rooftop share
    noise = rng.normal(0, 0.03 * n_homes, len(idx))
    net = np.clip(demand - solar + noise, 0.1, None)

    return pd.DataFrame({"temp_c": temp, "cloud_pct": cloud, "ghi_wm2": ghi, "net_load_kw": net}, index=idx)


def load_emarc_feeder(
    blocks_csv: str, info_xlsx: str, region: str = "Pune city", n_homes: int = 40, min_homes: int = 20
) -> pd.DataFrame:
    """REAL hourly load (kW) of an n_homes pseudo-feeder from eMARC whole-home ("Mainline") meters.

    Input: 15-minute average load per deployment. Each block is averaged across reporting homes, so homes
    joining or leaving the study do not move the level. An hour is kept only if all four blocks are present
    and at least min_homes homes reported; other hours stay NaN on a continuous hourly grid.
    """
    info = pd.read_excel(info_xlsx)
    info.columns = [c.strip() for c in info.columns]
    chosen = info[(info["Deployment type"].str.lower() == "mainline") & (info["Region"] == region)]["deployment_id"]
    if chosen.empty:
        raise ValueError(f"no whole-home eMARC meters for region {region!r}")
    d = pd.read_csv(blocks_csv, encoding="utf-8-sig")
    d = d[d["deployment_id"].isin(set(chosen))]
    d["date"] = pd.to_datetime(d["date"], format="%m/%d/%Y")
    per_block = d.groupby(["date", "block"])["Load (kW)"].agg(["mean", "count"]).reset_index()
    per_block["timestamp"] = per_block["date"] + pd.to_timedelta(per_block["block"] // 4, unit="h")
    hourly = per_block.groupby("timestamp").agg(kw=("mean", "mean"), homes=("count", "min"), blocks=("block", "size"))
    hourly = hourly[(hourly["blocks"] == 4) & (hourly["homes"] >= min_homes)]
    grid = pd.date_range(hourly.index.min().normalize(), hourly.index.max().normalize() + pd.Timedelta(hours=23), freq="h")
    out = pd.DataFrame({"net_load_kw": hourly["kw"] * n_homes, "homes_reporting": hourly["homes"]}).reindex(grid)
    return out.rename_axis("timestamp")


def fetch_open_meteo(lat: float, lon: float, days: int = 2) -> pd.DataFrame:
    """Hourly real forecast (temp, GHI, cloud) from Open-Meteo. No API key. Needs network; not used in tests."""
    import requests

    resp = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": str(lat),
            "longitude": str(lon),
            "hourly": "temperature_2m,shortwave_radiation,cloud_cover",
            "forecast_days": str(days),
            "timezone": "Asia/Kolkata",
        },
        timeout=15,
    )
    resp.raise_for_status()
    h = resp.json()["hourly"]
    return pd.DataFrame(
        {"temp_c": h["temperature_2m"], "ghi_wm2": h["shortwave_radiation"], "cloud_pct": h["cloud_cover"]},
        index=pd.to_datetime(h["time"]),
    )


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Calendar, weather and day-ahead-safe lag features. Rows without both lags are dropped."""
    out = df.copy()
    out["hour"] = out.index.hour
    out["dow"] = out.index.dayofweek
    out["hour_sin"] = np.sin(2 * np.pi * out["hour"] / 24)
    out["hour_cos"] = np.cos(2 * np.pi * out["hour"] / 24)
    out["lag_24h"] = out["net_load_kw"].shift(24)
    out["lag_168h"] = out["net_load_kw"].shift(168)
    return out.dropna(subset=["lag_24h", "lag_168h", "net_load_kw"])


def seasonal_naive(df: pd.DataFrame) -> pd.Series:
    """Baseline: same hour one week ago."""
    return df["net_load_kw"].shift(168)


def pinball_loss(y: np.ndarray, pred: np.ndarray, q: float) -> float:
    diff = y - pred
    return float(np.mean(np.maximum(q * diff, (q - 1) * diff)))


@dataclass
class QuantileForecaster:
    models: dict[float, lgb.LGBMRegressor]

    @classmethod
    def fit(cls, feats: pd.DataFrame, seed: int = 0) -> QuantileForecaster:
        models = {}
        for q in QUANTILES:
            m = lgb.LGBMRegressor(
                objective="quantile", alpha=q, n_estimators=250, learning_rate=0.05,
                num_leaves=15, min_child_samples=10, random_state=seed, verbose=-1,
            )
            m.fit(feats[FEATURES], feats["net_load_kw"])
            models[q] = m
        return cls(models)

    def predict(self, feats: pd.DataFrame) -> pd.DataFrame:
        cols = {f"p{int(q * 100)}": m.predict(feats[FEATURES]) for q, m in self.models.items()}
        out = pd.DataFrame(cols, index=feats.index)
        # Independently trained quantile models can cross; enforce monotone bands.
        out["p50"] = np.maximum(out["p50"], out["p10"])
        out["p90"] = np.maximum(out["p90"], out["p50"])
        return out


def evaluate(history: pd.DataFrame, test_days: int = 14, seed: int = 0) -> dict:
    """Time-ordered split: train on everything before the last test_days, score on the rest."""
    feats = build_features(history)
    split = feats.index[-1] - pd.Timedelta(days=test_days)
    train, test = feats[feats.index <= split], feats[feats.index > split]
    fc = QuantileForecaster.fit(train, seed=seed)
    pred = fc.predict(test)
    y = test["net_load_kw"].to_numpy()
    base = test["lag_168h"].to_numpy()
    evening = test["hour"].isin([18, 19, 20, 21]).to_numpy()
    return {
        "n_train": len(train),
        "n_test": len(test),
        "mae_model_kw": float(np.mean(np.abs(y - pred["p50"]))),
        "mae_baseline_kw": float(np.mean(np.abs(y - base))),
        "mae_evening_model_kw": float(np.mean(np.abs(y - pred["p50"])[evening])),
        "mae_evening_baseline_kw": float(np.mean(np.abs(y - base)[evening])),
        "coverage_p10_p90": float(np.mean((y >= pred["p10"]) & (y <= pred["p90"]))),
        "pinball_p90_model": pinball_loss(y, pred["p90"].to_numpy(), 0.9),
        "pinball_p90_baseline": pinball_loss(y, base, 0.9),
    }


def risk_window_targets(
    pred_day: pd.DataFrame, threshold_kw: float, max_target_kwh: float
) -> dict[int, float]:
    """Hour-of-day -> kWh to shift, sized to the P90 forecast's excess over the feeder threshold.

    One hourly step, so kW excess equals kWh. Capped at what the fleet could plausibly offer so the
    target is never an impossible ask. Hours at or below the threshold get no target.
    """
    targets: dict[int, float] = {}
    for ts, row in pred_day.iterrows():
        excess = float(row["p90"]) - threshold_kw
        if excess > 0:
            targets[int(ts.hour)] = min(excess, max_target_kwh)
    return targets
