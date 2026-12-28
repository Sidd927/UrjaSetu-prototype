"""FORECAST: day-ahead demand, solar and supply gap, with a range and an honest score. SYNTHETIC data.

Time order is kept everywhere. A forecast for day D uses demand up to the end of day D-1 and the weather forecast issued
then. The history is split in time into training, validation and test days. Validation picks the method and sets the
range. Test days are only used to report the error.

Simple methods compete on equal terms and are used if they win.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Any

import lightgbm as lgb
import numpy as np

from .config import BLOCKS_PER_DAY, DispatchPolicy
from .world import SUN, World

Array = np.ndarray
VALID_DAYS, TEST_DAYS, WARMUP = 21, 14, 14
RANGE = 0.80  # the range should hold four actual values in five
METHODS = ("yesterday", "last_week", "mean_7_days", "ridge", "boosted_trees")
METHOD_LABEL = {
    "yesterday": "Same time yesterday",
    "last_week": "Same time last week",
    "mean_7_days": "Average of the last 7 days",
    "ridge": "Linear model",
    "boosted_trees": "Boosted trees",
}


def _features(series: Array, temp_fc: Array, weekend: Array, d: int) -> Array:
    """(96, F) features for day ``d`` from days before it, plus the weather forecast for ``d``."""
    t = np.arange(BLOCKS_PER_DAY)
    ang = 2 * np.pi * t / BLOCKS_PER_DAY
    past = series[d - 7 : d]
    hot = np.clip(temp_fc[d] - 26.0, 0, None)
    rise = temp_fc[d] - temp_fc[d - 7 : d].mean(axis=0)  # hotter or cooler than the last week, which the averages carry
    return np.column_stack(
        [
            rise,
            *(rise * (t // 16 == k) for k in range(6)),
            series[d - 1],
            series[d - 7],
            past.mean(axis=0),
            past.max(axis=0),
            np.full(96, series[d - 1].mean()),
            temp_fc[d],
            hot,
            hot * np.sin(ang),
            hot * np.cos(ang),
            temp_fc[d] - temp_fc[d - 1],
            np.full(96, float(weekend[d])),
            np.sin(ang),
            np.cos(ang),
            np.sin(2 * ang),
            np.cos(2 * ang),
            np.sin(3 * ang),
            np.cos(3 * ang),
            t.astype(float),
        ]
    )


def fill_gaps(seen: Array) -> tuple[Array, float]:
    """Fill missing readings from earlier days only, and say how many there were.

    A gap takes the value of the same quarter hour on the day before (already filled, so it reaches back as far as it
    must). It is never read as zero. The first day has no day before, so it uses the average of the warm-up days, which
    no model trains on. Errors are scored on real readings only, never on filled ones.
    """
    out = seen.copy()
    first = np.nanmean(seen[:WARMUP], axis=0)
    for d in range(len(out)):
        out[d] = np.where(np.isnan(out[d]), first if d == 0 else out[d - 1], out[d])
    return out, float(np.isnan(seen).mean())


def _simple(series: Array, d: int, method: str) -> Array:
    if method == "yesterday":
        return series[d - 1]
    if method == "last_week":
        return series[d - 7]
    return series[d - 7 : d].mean(axis=0)


class DemandModel:
    """One series (a transformer, or the neighbourhood). Fit once on the training days, then used day by day."""

    def __init__(self, series: Array, temp_fc: Array, weekend: Array, train: range, seed: int) -> None:
        self.mean = float(series[train.start : train.stop].mean())
        X = np.vstack([_features(series, temp_fc, weekend, d) for d in train])
        y = np.concatenate([series[d] for d in train])
        self.mu, self.sd = X.mean(axis=0), np.maximum(X.std(axis=0), 1e-9)
        Z = np.column_stack([(X - self.mu) / self.sd, np.ones(len(X))])
        reg = np.eye(Z.shape[1]) * 5.0
        reg[-1, -1] = 0.0
        self.w = np.linalg.solve(Z.T @ Z + reg, Z.T @ y)
        self.gbm = lgb.train(
            {
                "objective": "l1",
                "num_leaves": 15,
                "learning_rate": 0.06,
                "min_data_in_leaf": 40,
                "seed": seed,
                "num_threads": 1,
                "deterministic": True,
                "force_row_wise": True,
                "verbosity": -1,
            },
            lgb.Dataset(X, y),
            num_boost_round=160,
        )

    def predict(self, series: Array, temp_fc: Array, weekend: Array, d: int, method: str) -> Array:
        if method in ("yesterday", "last_week", "mean_7_days"):
            return _simple(series, d, method)
        X = _features(series, temp_fc, weekend, d)
        if method == "ridge":
            return np.asarray(np.column_stack([(X - self.mu) / self.sd, np.ones(len(X))]) @ self.w)
        return np.asarray(self.gbm.predict(X, num_threads=1))


def _mae(err: Array) -> float:
    """Mean absolute error over real readings; blocks without a reading are NaN and do not count."""
    return float(np.nanmean(np.abs(err)))


def _score(err: Array) -> dict[str, float]:
    return {"mae": _mae(err), "rmse": float(np.sqrt(np.nanmean(err**2)))}


@dataclass
class Forecaster:
    """Fitted on the history before the season. ``day(d)`` gives the forecast for one season day.

    During the season the readings come from the simulated day itself, through ``observe``: recharge after a power cut and
    the events are in them, as they would be in a real meter. The history before the season has no cuts in it.
    """

    world: World
    filled: Array  # (days, K, 96) kW, transformer readings with gaps filled from earlier days
    demand: DemandModel  # neighbourhood total
    by_dt: list[DemandModel]
    method: str
    dt_method: str
    solar_method: str
    q10: Array  # (96,) additive offsets from validation errors
    q90: Array
    dt_q90: Array  # (K, 96)
    solar_band: float
    metrics: dict[str, Any]
    weekend: Array

    def fresh(self) -> Forecaster:
        """The same fitted models with their own copy of the readings, so that two runs cannot mix."""
        return replace(self, filled=self.filled.copy())

    def observe(self, season_day: int, dt_load: Array, dt_out: Array) -> None:
        """Take in one finished day as the meters recorded it. No supply or no reading: filled from the day before."""
        d = self.world.hist + season_day
        lost = dt_out | np.isnan(self.world.dt_seen[d])
        self.filled[d] = np.where(lost, self.filled[d - 1], dt_load)

    def day(self, season_day: int) -> dict[str, Any]:
        w = self.world
        d = w.hist + season_day
        p50 = self.demand.predict(self.filled.sum(axis=1), w.temp_fc, self.weekend, d, self.method)
        dt50 = np.stack(
            [m.predict(self.filled[:, k], w.temp_fc, self.weekend, d, self.dt_method) for k, m in enumerate(self.by_dt)]
        )
        solar = _solar_forecast(w, d, self.solar_method)
        supply = w.firm_kw + w.wind_kw * w.wind_fc[d] + solar
        return {
            "day": season_day,
            "p10": p50 + self.q10,
            "p50": p50,
            "p90": p50 + self.q90,
            "dt_p50": dt50,
            "dt_p90": dt50 + self.dt_q90,
            "dt_p10": np.maximum(dt50 - self.dt_q90, 0.0),  # the range is symmetric, as for the neighbourhood
            "solar": solar,
            "solar_low": solar * (1 - self.solar_band),
            "solar_high": solar * (1 + self.solar_band),
            "supply": supply,
            "wind_kw": float(w.wind_kw * w.wind_fc[d]),
            "firm_kw": w.firm_kw,
        }


def _solar_forecast(w: World, d: int, method: str) -> Array:
    clear = w.cfg.scenario.local_solar_kwp * 0.78 * SUN
    if method == "yesterday":
        return np.asarray(w.solar[d - 1])
    if method == "clear_sky":
        return clear * 0.82
    return clear * (1 - w.cloud_fc[d])


def _smooth(x: Array, width: int = 9) -> Array:
    """Circular moving average along the last axis, so 21 validation days give a usable range by time of day."""
    pad = width // 2
    y = np.concatenate([x[..., -pad:], x, x[..., :pad]], axis=-1)
    kernel = np.ones(width) / width
    return np.apply_along_axis(lambda v: np.convolve(v, kernel, mode="valid"), -1, y)


def fit(world: World) -> Forecaster:
    hist, K = world.hist, world.n_dt
    dt, missing = fill_gaps(world.dt_seen)
    series = dt.sum(axis=1)
    actual = world.dt_seen.sum(axis=1)  # NaN when any transformer's reading is missing
    weekend = np.array([(world.first_day + timedelta(days=i)).weekday() >= 5 for i in range(len(series))])
    train = range(WARMUP, hist - VALID_DAYS - TEST_DAYS)
    valid = range(train.stop, train.stop + VALID_DAYS)
    test = range(valid.stop, hist)
    seed = world.cfg.seed % 100_000

    def table(m: DemandModel, s: Array, truth: Array, days: range) -> dict[str, Array]:
        return {
            name: np.stack([m.predict(s, world.temp_fc, weekend, d, name) - truth[d] for d in days]) for name in METHODS
        }

    m = DemandModel(series, world.temp_fc, weekend, train, seed)
    v = table(m, series, actual, valid)
    method = min(METHODS, key=lambda n: _mae(v[n]))
    # Split-conformal range: the finite-sample level, not the plain 80% point, because there are only 21 validation days.
    level = min(1.0, math.ceil((VALID_DAYS + 1) * RANGE) / VALID_DAYS)
    half = _smooth(np.nanquantile(np.abs(v[method]), level, axis=0))
    q10, q90 = -half, half
    models = [DemandModel(dt[:, k], world.temp_fc, weekend, train, seed) for k in range(K)]
    dtv = [table(models[k], dt[:, k], world.dt_seen[:, k], valid) for k in range(K)]
    dt_method = min(METHODS, key=lambda n: float(np.mean([_mae(t[n]) for t in dtv])))
    dt_q90 = np.stack([_smooth(np.nanquantile(np.abs(t[dt_method]), level, axis=0)) for t in dtv])

    te = table(m, series, actual, test)
    y = np.stack([actual[d] for d in test])
    seen = ~np.isnan(y)
    pred = np.stack([m.predict(series, world.temp_fc, weekend, d, method) for d in test])
    eve = slice(72, 92)
    # The peak is compared over the same evening readings in both curves, on evenings with at least three in four present.
    peaks = [
        abs(float(pred[i, eve][seen[i, eve]].max()) - float(y[i, eve][seen[i, eve]].max()))
        for i in range(len(test))
        if seen[i, eve].mean() >= 0.75
    ]
    solar_names = ("yesterday", "clear_sky", "weather_forecast")
    sun_on = SUN > 0.02

    def solar_err(days: range, name: str) -> Array:
        return np.stack([(_solar_forecast(world, d, name) - world.solar[d])[sun_on] for d in days])

    solar_method = min(solar_names, key=lambda n: float(np.abs(solar_err(valid, n)).mean()))
    solar_ref = max(float(np.stack([world.solar[d][sun_on] for d in valid]).mean()), 1e-9)
    metrics = {
        "evidence": "SYNTHETIC",
        "split": {
            "train_days": len(train),
            "validation_days": VALID_DAYS,
            "test_days": TEST_DAYS,
            "rule": "Days in time order. The method and the range come from validation days. Errors below are from test days only.",
        },
        "unit": "kW, 15-minute average, whole neighbourhood",
        "method": method,
        "transformer_method": dt_method,
        "test": {n: {**_score(te[n]), "evening_mae": _mae(te[n][:, eve])} for n in METHODS},
        "peak_error_kw": float(np.mean(peaks)) if peaks else None,
        "peak_error_days": len(peaks),
        "coverage_p10_p90": float(((y >= pred + q10) & (y <= pred + q90))[seen].mean()),
        "mean_evening_kw": float(np.nanmean(y[:, eve])),
        "missing_readings": missing,
        "missing_rule": "A missing reading is filled from the same time on an earlier day, never with zero, and is not scored.",
        "transformer_test_mae": float(
            np.mean(
                [
                    _mae(models[k].predict(dt[:, k], world.temp_fc, weekend, d, dt_method) - world.dt_seen[d, k])
                    for k in range(K)
                    for d in test
                ]
            )
        ),
        "solar": {
            "method": solar_method,
            "unit": "kW, daylight blocks",
            "test": {n: _score(solar_err(test, n)) for n in solar_names},
        },
    }
    # Scored above on days the models never saw; now fitted again on the whole history, as an operator would, for use in the season.
    whole = range(WARMUP, hist)
    m = DemandModel(series, world.temp_fc, weekend, whole, seed)
    models = [DemandModel(dt[:, k], world.temp_fc, weekend, whole, seed) for k in range(K)]
    return Forecaster(
        world=world,
        filled=dt,
        demand=m,
        by_dt=models,
        method=method,
        dt_method=dt_method,
        solar_method=solar_method,
        q10=q10,
        q90=q90,
        dt_q90=dt_q90,
        solar_band=float(np.abs(solar_err(valid, solar_method)).mean() / solar_ref),
        metrics=metrics,
        weekend=weekend,
    )


@dataclass(frozen=True)
class Requirement:
    """The flexibility asked for, by block: kW of import to remove."""

    total: Array  # (96,) max(supply gap, sum of transformer excess)
    gap: Array  # (96,) demand above available supply
    by_dt: Array  # (K, 96) transformer load above its target
    window: tuple[int, int] | None  # first and last+1 block of the event
    drivers: list[str]


def requirement(
    fc: dict[str, Any], world: World, *, quantile: str = "p50", policy: DispatchPolicy | None = None
) -> Requirement:
    """What the evening needs, from the forecast alone."""
    pol, sc = policy or world.cfg.dispatch, world.cfg.scenario
    demand, by_dt = (fc["p90"], fc["dt_p90"]) if quantile == "p90" else (fc["p50"], fc["dt_p50"])
    inside = np.zeros(BLOCKS_PER_DAY, bool)
    inside[pol.window_first_block : pol.window_last_block] = True
    gap = np.where(inside, np.maximum(demand - fc["supply"], 0.0), 0.0)
    excess = np.where(inside, np.maximum(by_dt - sc.rating_kw * pol.target_loading, 0.0), 0.0)
    total = np.maximum(gap, excess.sum(axis=0))
    hit = np.flatnonzero(total >= pol.min_need_kw)
    if len(hit) == 0:
        return Requirement(np.zeros(96), gap, excess, None, [])
    a, b = int(hit[0]), int(hit[-1]) + 1
    if b - a > pol.max_window_blocks:  # keep the stretch with the largest need
        sums = [total[i : i + pol.max_window_blocks].sum() for i in range(a, b - pol.max_window_blocks + 1)]
        a = a + int(np.argmax(sums))
        b = a + pol.max_window_blocks
    if b - a < 2:
        b = min(pol.window_last_block, a + 2)
        a = b - 2
    keep = np.zeros(96, bool)
    keep[a:b] = True
    drivers = [
        name
        for name, on in (
            ("supply gap", bool((gap * keep).max() > 0)),
            ("transformer load", bool((excess * keep).max() > 0)),
        )
        if on
    ]
    return Requirement(total * keep, gap * keep, excess * keep, (a, b), drivers)


def recharge_windows(fc: dict[str, Any], world: World, policy: DispatchPolicy | None = None) -> Array:
    """(K, 96) blocks in which a managed home may recharge: transformer below target and no supply gap, by forecast."""
    pol, sc = policy or world.cfg.dispatch, world.cfg.scenario
    room = fc["dt_p50"] <= 0.92 * sc.rating_kw * pol.target_loading
    spare = fc["p50"] <= 0.97 * fc["supply"]
    return np.asarray(room & spare[None, :])
