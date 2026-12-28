"""Savings measurement: compare called homes with eligible homes that rotation left out, on real meter data.

HONESTY NOTES
- No real household responds to anything in this project. Meter loads are real (Prayas eMARC); the response is
  INJECTED. So this tests whether the method can see a saving through real household noise. It does not show
  that households save energy.
- A home cannot shift more than it is using, so an injected effect is limited to that hour's real load.
- Called homes are compared with uncalled eligible homes in the same hour, each against its own usual load for
  that hour. A shared swing, such as a hot evening, cancels out. Comparing against the baseline alone does not.
- This relies on selection being random among equally ranked homes (see run_dispatch_round's rng argument).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

BASELINE_DAYS = 10
BOOTSTRAP = 300
MIN_METERS = 30


def load_emarc_homes(blocks_csv: str, info_xlsx: str, region: str = "Pune city") -> pd.DataFrame:
    """REAL hourly load (kW) per whole-home meter: one column per deployment, NaN unless all four blocks exist."""
    info = pd.read_excel(info_xlsx)
    info.columns = [c.strip() for c in info.columns]
    chosen = info[(info["Deployment type"].str.lower() == "mainline") & (info["Region"] == region)]["deployment_id"]
    d = pd.read_csv(blocks_csv, encoding="utf-8-sig")
    d = d[d["deployment_id"].isin(set(chosen))]
    d["timestamp"] = pd.to_datetime(d["date"], format="%m/%d/%Y") + pd.to_timedelta(d["block"] // 4, unit="h")
    per_hour = d.groupby(["deployment_id", "timestamp"])["Load (kW)"].agg(["mean", "count"])
    wide = per_hour[per_hour["count"] == 4]["mean"].unstack(0).sort_index()
    return wide.reindex(pd.date_range(wide.index.min(), wide.index.max(), freq="h")).rename_axis("timestamp")


def usual_load(meters: pd.DataFrame, days: int = BASELINE_DAYS) -> pd.DataFrame:
    """Each home's mean load at the same hour over the previous `days` days. Earlier days only, so no look-ahead."""
    return meters.groupby(meters.index.hour, group_keys=False).apply(
        lambda g: g.shift(1).rolling(days, min_periods=max(3, days // 2)).mean()
    ).sort_index()


def assign_meters(
    household_ids: list[str], meters: pd.DataFrame, window: pd.DatetimeIndex, seed: int, min_coverage: float = 0.95
) -> dict[str, str]:
    """Give each simulated home a real meter that reported through the window and the days before it."""
    lead_in = pd.date_range(window[0] - pd.Timedelta(days=BASELINE_DAYS), window[0], freq="h", inclusive="left")
    in_window = meters.reindex(window).notna().mean() >= min_coverage
    before = meters.reindex(lead_in).notna().mean() >= 0.7
    usable = sorted(meters.columns[in_window & before])
    if len(usable) < len(household_ids):
        raise ValueError(f"only {len(usable)} meters are usable for {len(household_ids)} homes")
    picks = np.random.default_rng(seed).choice(usable, size=len(household_ids), replace=False)
    return dict(zip(household_ids, picks.tolist(), strict=True))


@dataclass
class Experiment:
    """Change from usual load, with one row per home and one column per event hour. NaN means no reading."""

    change: np.ndarray
    called: np.ndarray
    control: np.ndarray


def estimate(exp: Experiment, seed: int = 0, bootstrap: int = BOOTSTRAP) -> dict:
    """Saved kWh per home per event, with a 95% interval from resampling whole homes.

    Readings from one home move together, so resampling homes, not hours, gives an honest interval.
    """
    change = np.nan_to_num(exp.change)
    called = exp.called & ~np.isnan(exp.change)
    control = exp.control & ~np.isnan(exp.change)
    n_homes = change.shape[0]

    def per_weights(w: np.ndarray) -> np.ndarray:
        nc, nk = w @ called, w @ control
        with np.errstate(invalid="ignore", divide="ignore"):
            saved = (w @ (control * change)) / nk - (w @ (called * change)) / nc
        usable = (nc > 0) & (nk > 0)
        weight = np.where(usable, nc, 0.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.nansum(np.where(usable, saved, 0.0) * weight, axis=-1) / weight.sum(axis=-1)

    point = float(per_weights(np.ones(n_homes)))
    rng = np.random.default_rng(seed)
    draws = rng.multinomial(n_homes, np.full(n_homes, 1 / n_homes), size=bootstrap).astype(float)
    samples = per_weights(draws)
    low, high = np.nanpercentile(samples, [2.5, 97.5])
    return {
        "saved_kwh_per_event": point,
        "ci_low": float(low),
        "ci_high": float(high),
        "baseline_only_kwh_per_event": float(-(called * change).sum() / max(called.sum(), 1)),
        "called_events": int(called.sum()),
        "control_readings": int(control.sum()),
    }


def placebo_experiment(
    meters: pd.DataFrame,
    usual: pd.DataFrame,
    start: pd.Timestamp,
    days: int,
    rng: np.random.Generator,
    effect_kwh: float = 0.0,
    event_hours: tuple[int, ...] = (20, 21, 22),
    called_per_event: int = 6,
) -> tuple[Experiment, float]:
    """Randomly call homes on past days, injecting effect_kwh, limited by each home's real load.

    Follows the fleet rule of one event per home per day; homes already used that day are not controls.
    Returns the experiment and the true mean effect after that limit.
    """
    n_homes = meters.shape[1]
    stamps = [start + pd.Timedelta(days=d, hours=h) for d in range(days) for h in event_hours]
    load = meters.reindex(stamps).to_numpy().T
    change = load - usual.reindex(stamps).to_numpy().T
    called = np.zeros_like(change, dtype=bool)
    control = np.zeros_like(change, dtype=bool)
    per_day = len(event_hours)
    for d in range(days):
        free = rng.permutation(n_homes)
        for i in range(per_day):
            col = d * per_day + i
            with_data = free[~np.isnan(change[free, col])]
            pick = with_data[:called_per_event]
            called[pick, col] = True
            rest = np.setdiff1d(with_data, pick)
            control[rest, col] = True
            free = np.setdiff1d(free, pick, assume_unique=True)
            free = rng.permutation(free)
    shifted = np.where(called, np.minimum(effect_kwh, np.nan_to_num(load)), 0.0)
    true_effect = float(shifted[called].mean()) if called.any() else 0.0
    return Experiment(change - shifted, called, control), true_effect


def validate_method(
    meters: pd.DataFrame, durations: tuple[int, ...] = (3, 30, 90), runs: int = 200, effect_kwh: float = 0.25, seed: int = 0
) -> list[dict]:
    """For each study length: false alarms with no effect, and recovery of an injected effect, on real meters."""
    usual = usual_load(meters)
    rng = np.random.default_rng(seed)
    results = []
    for days in durations:
        # Start only once enough homes report, with room for a baseline before and the whole study after.
        reporting = meters.notna().sum(axis=1)
        enrolled = reporting[reporting >= MIN_METERS].index[0].normalize()
        first, last = enrolled + pd.Timedelta(days=BASELINE_DAYS + 1), meters.index[-1].normalize() - pd.Timedelta(days=days)
        starts = pd.date_range(first, last, freq="D")
        none, some, covered, half_widths, truths, baseline_only = [], [], [], [], [], []
        for run in range(runs):
            start = starts[rng.integers(len(starts))]
            exp, _ = placebo_experiment(meters, usual, start, days, rng)
            r = estimate(exp, seed=run)
            none.append(r["ci_low"] <= 0 <= r["ci_high"])
            baseline_only.append(r["baseline_only_kwh_per_event"])
            half_widths.append((r["ci_high"] - r["ci_low"]) / 2)
            exp, truth = placebo_experiment(meters, usual, start, days, rng, effect_kwh=effect_kwh)
            r = estimate(exp, seed=run)
            some.append(r["ci_low"] > 0)
            covered.append(r["ci_low"] <= truth <= r["ci_high"])
            truths.append(truth)
        results.append(
            {
                "days": days,
                "runs": runs,
                "false_alarm_rate": float(1 - np.mean(none)),
                "detection_rate": float(np.mean(some)),
                "interval_contains_truth": float(np.mean(covered)),
                "interval_half_width_kwh": float(np.mean(half_widths)),
                "injected_kwh": effect_kwh,
                "true_effect_after_load_limit_kwh": float(np.mean(truths)),
                "baseline_only_spread_kwh": float(np.std(baseline_only)),
            }
        )
    return results
