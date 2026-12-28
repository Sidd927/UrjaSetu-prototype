"""Grid-stress signal from real IEX day-ahead market prices.

Household load shows when a feeder is busy, not when the grid is short. Pune homes peak near 08:00, while India's
reported shortfall is in the evening and at night. The market clearing price is a proxy for grid-wide scarcity.

HONESTY NOTES
- Source: IEX day-ahead prices compiled in Mendeley doi:10.17632/7t5jg4ms99.1 (CC BY 4.0).
- Prices are all-India averages, not Pune or Maharashtra regional prices.
- A high price is a proxy for scarcity, not a measured shortfall.
- Day-ahead prices clear the day before delivery, so using a day's prices to plan that day is not look-ahead.
"""

from __future__ import annotations

import re
from collections.abc import Collection

import numpy as np
import pandas as pd

from urjasetu.forecast import risk_window_targets
from urjasetu.schemas import HourlyTarget

TRAILING_DAYS = 28
STRESS_QUANTILE = 0.85
GRID_SHIFT_FRACTION = 0.15  # policy choice, not a measurement: share of expected load to shift in a stress hour


def load_iex_dam_hourly(xlsx: str) -> pd.Series:
    """Hourly mean price (Rs/kWh) from the workbook's "DAM <year>" sheets of stacked monthly 96-slot blocks."""
    book = pd.ExcelFile(xlsx)
    months = []
    for sheet in [s for s in book.sheet_names if re.fullmatch(r"DAM \d{4}", s)]:
        raw = book.parse(sheet, header=None)
        titles = raw[1].astype(str).str.extract(r"in (\w{3})\w*,? (\d{4})")
        for row in titles.dropna().index:
            month = pd.to_datetime(f"1 {titles.loc[row, 0]} {titles.loc[row, 1]}", format="%d %b %Y")
            block = raw.iloc[row + 3 : row + 99, 3:].apply(pd.to_numeric, errors="coerce").reset_index(drop=True)
            block.columns = range(1, block.shape[1] + 1)
            for day in range(1, month.days_in_month + 1):
                hours = block[day].groupby(block.index // 4).mean()
                months.append(pd.Series(hours.to_numpy(), index=month + pd.Timedelta(days=day - 1) + pd.to_timedelta(hours.index, unit="h")))
    return pd.concat(months).sort_index().rename("price_rs_kwh")


def stress_flags(price: pd.Series) -> pd.DataFrame:
    """Flag hours priced at or above the STRESS_QUANTILE of the previous TRAILING_DAYS days.

    A trailing threshold follows long-run price changes, and whole earlier days keep it free of look-ahead.
    """
    hours = TRAILING_DAYS * 24
    days = pd.Series(price.index.normalize(), index=price.index)
    daily_threshold = {}
    for day in days.unique():
        past = price[(price.index < day) & (price.index >= day - pd.Timedelta(days=TRAILING_DAYS))].dropna()
        daily_threshold[day] = float(past.quantile(STRESS_QUANTILE)) if len(past) >= hours * 0.9 else np.nan
    threshold = days.map(daily_threshold)
    return pd.DataFrame({"price_rs_kwh": price, "threshold": threshold, "stress": price >= threshold})


def plan_day_targets(
    pred_day: pd.DataFrame,
    threshold_kw: float,
    daily_budget_kwh: float,
    stress_day: pd.DataFrame | None = None,
    grid_shift_fraction: float = GRID_SHIFT_FRACTION,
    min_target_kwh: float = 0.0,
    event_hours: Collection[int] | None = None,
) -> list[HourlyTarget]:
    """Combine feeder peaks with grid stress into one day's targets, in time order.

    Feeder peak: the P90 forecast's excess over threshold_kw. Grid stress: grid_shift_fraction of the P50 forecast.
    An hour with both asks for the larger amount. Each household joins at most one event a day, so the fleet is a
    daily budget: grid-stress hours claim it first, costliest first, so a morning feeder peak cannot use up the
    fleet before the evening. Hours below min_target_kwh are dropped, since even a tiny event uses up a household
    for the day. stress_day=None means no price data: feeder peaks only.
    event_hours: the hours of the day an event may start at (None: any). A phone-prompted event needs its
    call to go out inside the send window, so hours it cannot reach are never planned and their share of the
    budget goes to hours it can.
    """
    feeder = risk_window_targets(pred_day, threshold_kw, daily_budget_kwh)
    wanted: dict[pd.Timestamp, float] = {}
    price: dict[pd.Timestamp, float] = {}
    stressed: set[pd.Timestamp] = set()
    for ts, row in pred_day.iterrows():
        if event_hours is not None and int(ts.hour) not in event_hours:
            continue
        info = stress_day.loc[ts] if stress_day is not None and ts in stress_day.index else None
        if info is not None and pd.notna(info["price_rs_kwh"]):
            price[ts] = float(info["price_rs_kwh"])
        if info is not None and bool(info["stress"]):
            stressed.add(ts)
            wanted[ts] = grid_shift_fraction * float(row["p50"])
        if int(ts.hour) in feeder:
            wanted[ts] = max(wanted.get(ts, 0.0), feeder[int(ts.hour)])

    remaining = daily_budget_kwh
    granted: dict[pd.Timestamp, float] = {}
    by_priority = sorted(stressed, key=lambda t: price[t], reverse=True) + sorted(set(wanted) - stressed)
    for ts in by_priority:
        amount = min(wanted[ts], remaining)
        if amount < max(min_target_kwh, 1e-9):
            continue
        granted[ts] = amount
        remaining -= amount

    return [
        HourlyTarget(
            timestamp=ts,
            target_kwh=granted[ts],
            drivers=[name for name, on in (("grid_stress", ts in stressed), ("feeder_peak", int(ts.hour) in feeder)) if on],
            p50_kw=float(pred_day.loc[ts, "p50"]),
            p90_kw=float(pred_day.loc[ts, "p90"]),
            price_rs_kwh=price.get(ts),
        )
        for ts in sorted(granted)
    ]
