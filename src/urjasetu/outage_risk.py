"""Outage-risk model: probability of a supply cut in the next 3 hours, per supply zone.

HONESTY NOTES
- Training data is SYNTHETIC: hourly outage flags per zone, shaped like a distribution-network
  (evening and heat-driven risk, bursty/persistent outages, some zones far less reliable than others).
  Rates are plausible placeholders, NOT calibrated to Prayas ESMI. Real ESMI data is the preferred source.
- `esmi_minutewise_to_hourly` converts the real Prayas ESMI minute-wise voltage files (0 V = outage,
  missing = unavailable, per the dataset's PDF). Real data is hourly-gridded per location with gaps kept
  as missing, so rolling features and labels never bridge a gap.
- Dispatch uses this as a "backup-first" exclusion: high-risk households are never dispatched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import cast

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, roc_auc_score

HORIZON_H = 3
FEATURES = ["hour", "dow", "temp_c", "out_lag1", "out_sum_6h", "out_sum_24h", "zone_rate"]


def synthetic_outage_history(weather: pd.DataFrame, n_zones: int, seed: int) -> pd.DataFrame:
    """Long frame (index=timestamp) with columns zone, outage(0/1), temp_c. SYNTHETIC.

    `weather` must carry `temp_c` on an hourly index (e.g. from forecast.synthetic_feeder_history).
    """
    rng = np.random.default_rng(seed)
    hour = weather.index.hour.to_numpy()
    heat = np.clip(weather["temp_c"].to_numpy() - 32, 0, None) / 6
    vulnerability = rng.lognormal(0, 0.6, n_zones)  # some zones much worse than others
    frames = []
    for z in range(n_zones):
        p_start = vulnerability[z] * (0.010 + 0.012 * np.exp(-((hour - 20) ** 2) / 8) + 0.015 * heat)
        out = np.zeros(len(weather), dtype=int)
        for t in range(len(weather)):
            # Outages persist: a running outage continues with prob 0.55.
            p = 0.55 if t and out[t - 1] else min(p_start[t], 0.9)
            out[t] = int(rng.uniform() < p)
        frames.append(pd.DataFrame({"zone": f"zone_{z}", "outage": out, "temp_c": weather["temp_c"].to_numpy()},
                                   index=weather.index))
    return pd.concat(frames)


def load_esmi_hourly_csv(path: str) -> pd.DataFrame:
    """Load an already-hourly file. Columns: timestamp, zone, outage; temp_c optional (NaN if absent)."""
    df = pd.read_csv(path, parse_dates=["timestamp"]).set_index("timestamp")
    missing = {"zone", "outage"} - set(df.columns)
    if missing:
        raise ValueError(f"missing columns: {sorted(missing)}")
    if "temp_c" not in df.columns:
        df["temp_c"] = np.nan
    df["outage"] = (df["outage"] > 0).astype(int)
    return df[["zone", "outage", "temp_c"]]


def normalise_location(name: str) -> str:
    """Canonical location name. ESMI appends " [Offline]" once a monitor is retired, which would otherwise
    split one location's history into two zones, and spacing around hyphens varies between files."""
    name = re.sub(r"\s*\[Offline\]\s*", " ", str(name), flags=re.I)
    return re.sub(r"\s+", " ", re.sub(r"\s*-\s*", "- ", name)).strip()


def _parse_esmi_dates(dates: pd.Series) -> pd.Series:
    """ESMI files mix formats: 2014-2018 use dd-mm-yyyy, 2019 uses m/d/yyyy. Separators disambiguate."""
    d = dates.astype(str).str.strip()
    dashed = pd.to_datetime(d, format="%d-%m-%Y", errors="coerce")
    slashed = pd.to_datetime(d, format="%m/%d/%Y", errors="coerce")
    return dashed.fillna(slashed)


def esmi_minutewise_to_hourly(path: str, outage_below_v: float = 1.0, chunksize: int = 20000) -> pd.DataFrame:
    """Convert a Prayas ESMI minute-wise voltage file to hourly outage flags.

    Input layout (from the dataset's DDI metadata): `Location name, Date, Hour, Min 0 ... Min 59`.
    Per the dataset's "About the initiative" PDF, a reading of 0 V means a power outage and missing
    data means unavailable (not an interruption). An hour counts as an outage hour if ANY minute is
    below `outage_below_v` (default 1 V, i.e. exactly 0); blank/NaN minutes are missing, not outages.
    Returns the same frame shape as load_esmi_hourly_csv (temp_c is NaN: ESMI has no temperature).
    """
    sep = "\t" if str(path).endswith(".tab") else ","
    minute_cols = [f"Min {i}" for i in range(60)]

    def convert(chunk: pd.DataFrame, hour: pd.Series) -> pd.DataFrame:
        v = chunk[minute_cols].apply(pd.to_numeric, errors="coerce")
        ts = _parse_esmi_dates(chunk["Date"]) + pd.to_timedelta(pd.to_numeric(hour, errors="coerce"), unit="h")
        valid = v.notna().any(axis=1) & ts.notna()
        return pd.DataFrame(
            {"timestamp": ts[valid], "zone": chunk.loc[valid, "Location name"].map(normalise_location),
             "outage": (v[valid] < outage_below_v).any(axis=1).astype(int)}
        )

    head = pd.read_csv(path, sep=sep, nrows=5000, low_memory=False)
    if len(head) >= 24 and pd.to_numeric(head["Hour"], errors="coerce").nunique() <= 2:
        # Known data defect (ESMI 2019 Jul-Dec): the Hour column is all 0. Rows are chronological, so
        # recover hour = row position within a (location, date) group - but ONLY for groups of exactly
        # 24 rows, where the mapping is unambiguous. Other groups are dropped, not guessed.
        chunk = pd.read_csv(path, sep=sep, low_memory=False)
        chunk.columns = [c.strip() for c in chunk.columns]
        grp = chunk.groupby(["Location name", "Date"], sort=False)
        hour = grp.cumcount()
        full = grp["Date"].transform("size") == 24
        parts = [convert(chunk[full], hour[full])]
    else:
        parts = []
        for chunk in pd.read_csv(path, sep=sep, chunksize=chunksize, low_memory=False):
            chunk.columns = [c.strip() for c in chunk.columns]
            parts.append(convert(chunk, chunk["Hour"]))
    df = pd.concat(parts).drop_duplicates(["timestamp", "zone"]).set_index("timestamp").sort_index()
    df["temp_c"] = np.nan
    return df[["zone", "outage", "temp_c"]]


def esmi_minutewise_to_voltage(path: str, low_below_v: float = 216.2, chunksize: int = 20000) -> pd.DataFrame:
    """Hourly mean voltage while supply was on, with minute counts, for the files with a valid Hour column.

    Same reading rules as esmi_minutewise_to_hourly: 0 V is an outage, blank is unknown. A location-hour with no
    supplied minute has a blank mean_v.
    """
    minute_cols = [f"Min {i}" for i in range(60)]
    parts = []
    for chunk in pd.read_csv(path, chunksize=chunksize, low_memory=False):
        chunk.columns = [c.strip() for c in chunk.columns]
        v = chunk[minute_cols].apply(pd.to_numeric, errors="coerce")
        ts = _parse_esmi_dates(chunk["Date"]) + pd.to_timedelta(pd.to_numeric(chunk["Hour"], errors="coerce"), unit="h")
        valid = v.notna().any(axis=1) & ts.notna()
        on = v[valid].where(v[valid] >= 1.0)
        parts.append(
            pd.DataFrame(
                {"timestamp": ts[valid], "zone": chunk.loc[valid, "Location name"].map(normalise_location), "mean_v": on.mean(axis=1),
                 "minutes_read": v[valid].notna().sum(axis=1), "minutes_out": (v[valid] < 1.0).sum(axis=1), "minutes_low": (on < low_below_v).sum(axis=1)}
            )
        )
    return pd.concat(parts).drop_duplicates(["timestamp", "zone"]).set_index("timestamp").sort_index()


def esmi_replay_history(
    hourly: pd.DataFrame,
    target_index: pd.DatetimeIndex,
    n_zones: int,
    seed: int,
    min_coverage: float = 0.97,
    locations: list[str] | None = None,
    same_dates: bool = False,
) -> pd.DataFrame:
    """Replay REAL ESMI outages as the demo's zone history.

    With same_dates=True the window is target_index itself, so outages keep their true dates. Otherwise the
    best-covered window of the same length (searched every 30 days) is relabelled onto target_index.
    `locations` restricts the candidates, e.g. to one district. n_zones locations with >= min_coverage of
    hours observed are picked (seeded). Hours still missing count as no-outage in `outage`, a small stated
    simplification; `observed` marks the hours that had a reading, so a caller can treat the rest as unknown.
    """
    hourly = hourly.sort_index()
    if locations is not None:
        hourly = hourly[hourly["zone"].isin(set(locations))]
    n = len(target_index)
    rng = np.random.default_rng(seed)
    if same_dates:
        starts = [target_index[0]]
    else:
        starts = pd.date_range(hourly.index.min().normalize(), hourly.index.max() - pd.Timedelta(hours=n), freq="30D")
    best_start, best_ok = None, cast(list, [])
    for start in starts:
        w = hourly.loc[start : start + pd.Timedelta(hours=n - 1)]
        cov = w.groupby("zone").size() / n
        ok = cov[cov >= min_coverage].index.tolist()
        if len(ok) > len(best_ok):
            best_start, best_ok = start, ok
    if len(best_ok) < n_zones:
        raise ValueError(f"only {len(best_ok)} ESMI locations have >= {min_coverage:.0%} coverage in any window")
    zones = sorted(rng.choice(sorted(best_ok), size=n_zones, replace=False).tolist())
    w = hourly.loc[best_start : best_start + pd.Timedelta(hours=n - 1)]
    grid = pd.date_range(best_start, periods=n, freq="h")
    frames = []
    for i, z in enumerate(zones):
        g = w[w["zone"] == z]
        g = g[~g.index.duplicated()].reindex(grid)
        frames.append(pd.DataFrame({"zone": f"zone_{i}", "outage": g["outage"].fillna(0).astype(int).to_numpy(),
                                    "temp_c": g["temp_c"].to_numpy(), "esmi_location": z,
                                    "observed": g["outage"].notna().to_numpy()}, index=target_index))
    return pd.concat(frames)


def build_features(history: pd.DataFrame, require_label: bool = True) -> pd.DataFrame:
    """Leak-free features at hour t plus label y = any outage in hours t+1..t+3.

    With require_label=False the final HORIZON_H hours are kept with y=NaN, so the model can be
    scored on the most recent hours (nowcast) where the future is not yet known.
    """
    parts = []
    for zone, g in history.groupby("zone", sort=True):
        g = g.sort_index()
        g = g[~g.index.duplicated()]
        # Continuous hourly grid: gaps in real data stay NaN so rolling features/labels never bridge them.
        g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="h")).assign(zone=zone)
        o = g["outage"]
        g["hour"] = g.index.hour
        g["dow"] = g.index.dayofweek
        g["out_lag1"] = o
        g["out_sum_6h"] = o.rolling(6, min_periods=1).sum()
        g["out_sum_24h"] = o.rolling(24, min_periods=1).sum()
        g["zone_rate"] = o.expanding().mean()  # past-only running reliability of this zone
        future = sum(o.shift(-k) for k in range(1, HORIZON_H + 1))
        g["y"] = (future > 0).astype(float).where(future.notna())
        g["zone"] = zone
        parts.append(g)
    out = pd.concat(parts).dropna(subset=["outage"])
    return out.dropna(subset=["y"]) if require_label else out


@dataclass
class OutageRiskModel:
    model: lgb.LGBMClassifier
    features: list[str]

    @classmethod
    def fit(cls, feats: pd.DataFrame, seed: int = 0, features: list[str] | None = None) -> OutageRiskModel:
        features = features or FEATURES
        m = lgb.LGBMClassifier(
            n_estimators=150, learning_rate=0.05, num_leaves=15, min_child_samples=30,
            random_state=seed, verbose=-1,
        )
        m.fit(feats[features], feats["y"].astype(int))
        return cls(m, features)

    def predict_risk(self, feats: pd.DataFrame) -> pd.Series:
        proba = np.asarray(self.model.predict_proba(feats[self.features]))
        return pd.Series(proba[:, 1], index=feats.index, name="risk")


def evaluate(
    history: pd.DataFrame,
    test_days: int = 21,
    seed: int = 0,
    features: list[str] | None = None,
    threshold: float = 0.30,
) -> dict:
    """Time-ordered split, compared with the constant base-rate predictor.

    Training stops HORIZON_H hours before the holdout so no label looks into it. Outages persist, so a model
    can score well just by noticing one is already running. The *_supply_on metrics keep only hours with
    supply on, which is the case that matters for dispatch: does risk rise BEFORE a cut?
    """
    feats = build_features(history)
    split = feats.index.max() - pd.Timedelta(days=test_days)
    train = feats[feats.index <= split - pd.Timedelta(hours=HORIZON_H)]
    test = feats[feats.index > split]
    risk = OutageRiskModel.fit(train, seed=seed, features=features).predict_risk(test).to_numpy()
    y = test["y"].to_numpy()
    base = float(train["y"].mean())
    on = test["outage"].to_numpy() == 0
    flagged = on & (risk > threshold)
    return {
        "base_rate_train": base,
        "base_rate_test": float(y.mean()),
        "auc": float(roc_auc_score(y, risk)),
        "brier_model": float(brier_score_loss(y, risk)),
        "brier_base_rate": float(brier_score_loss(y, np.full_like(y, base))),
        "auc_supply_on": float(roc_auc_score(y[on], risk[on])),
        "base_rate_supply_on": float(y[on].mean()),
        "precision_supply_on": float(y[flagged].mean()) if flagged.any() else float("nan"),
        "recall_supply_on": float(flagged[on & (y == 1)].mean()),
        "share_flagged_supply_on": float(flagged[on].mean()),
    }
