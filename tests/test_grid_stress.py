"""Grid-stress flags and the day-ahead target planner."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
import pandas as pd

from urjasetu.dispatch_engine import FairnessTracker, run_dispatch_round
from urjasetu.grid_stress import load_iex_dam_hourly, plan_day_targets, stress_flags
from urjasetu.schemas import BatteryChemistry, BatteryState, Household, SafetyConfig

DAY = pd.date_range("2019-06-28", periods=24, freq="h")


def _pred(p90=8.0, peaks=None):
    pred = pd.DataFrame({"p10": 5.0, "p50": 10.0, "p90": p90}, index=DAY)
    for hour, value in (peaks or {}).items():
        pred.loc[DAY[hour], "p90"] = value
    return pred


def _stress(hours, price=5.0):
    return pd.DataFrame(
        {"price_rs_kwh": [price if h in hours else 2.0 for h in range(24)], "threshold": 4.0, "stress": [h in hours for h in range(24)]},
        index=DAY,
    )


def test_stress_threshold_uses_only_earlier_days():
    idx = pd.date_range("2019-01-01", periods=24 * 40, freq="h")
    price = pd.Series(2.0, index=idx)
    last_day = idx[-24:]
    price[last_day] = 50.0  # a spike must not raise its own day's threshold
    flags = stress_flags(price)
    assert flags.loc[last_day, "stress"].all()
    assert (flags.loc[last_day, "threshold"] == 2.0).all()


def test_no_stress_flag_without_enough_history():
    idx = pd.date_range("2019-01-01", periods=24 * 5, freq="h")
    assert not stress_flags(pd.Series(2.0, index=idx))["stress"].any()


def test_plan_combines_feeder_peak_and_grid_stress_with_labels():
    plan = plan_day_targets(_pred(peaks={8: 12.0, 21: 15.0}), 11.0, 100.0, _stress({20, 21}))
    got = {t.timestamp.hour: t for t in plan}
    assert set(got) == {8, 20, 21}
    assert got[8].drivers == ["feeder_peak"] and got[8].target_kwh == 1.0
    assert got[20].drivers == ["grid_stress"] and got[20].target_kwh == 1.5
    assert got[21].drivers == ["grid_stress", "feeder_peak"] and got[21].target_kwh == 4.0  # the larger ask


def test_grid_stress_gets_the_daily_budget_before_an_earlier_feeder_peak():
    plan = plan_day_targets(_pred(peaks={8: 13.0}), 11.0, 1.5, _stress({21}))
    got = {t.timestamp.hour: t.target_kwh for t in plan}
    assert got == {21: 1.5}


def test_hours_whose_call_cannot_go_out_are_never_planned_and_free_their_budget():
    plan = plan_day_targets(_pred(peaks={7: 13.0}), 11.0, 1.5, _stress({20, 22}, price=9.0), event_hours=range(9, 22))
    got = {t.timestamp.hour: t.target_kwh for t in plan}
    assert got == {20: 1.5}  # 22:00 and the 07:00 peak cannot be announced in time, so 20:00 gets the budget


def test_tiny_targets_are_dropped_because_they_would_use_up_a_home():
    plan = plan_day_targets(_pred(peaks={8: 11.01, 9: 12.0}), 11.0, 100.0, None, min_target_kwh=0.05)
    assert [t.timestamp.hour for t in plan] == [9]


def test_without_price_data_only_feeder_peaks_are_planned():
    plan = plan_day_targets(_pred(peaks={8: 12.0}), 11.0, 100.0, None)
    assert [t.timestamp.hour for t in plan] == [8]
    assert plan[0].price_rs_kwh is None


def test_load_iex_parses_monthly_blocks_into_hours(tmp_path):
    rows = [[None] * 34 for _ in range(3)]
    rows[1][1] = "Weighted average price in Feb, 2019 at IEX"
    header = [None, "hour", "slot"] + list(range(1, 32))
    body = [[None, None, "slot"] + [float(s // 4) + d for d in range(31)] for s in range(96)]
    path = tmp_path / "iex.xlsx"
    pd.DataFrame(rows + [header] + body).to_excel(path, sheet_name="DAM 2019", header=False, index=False)
    p = load_iex_dam_hourly(str(path))
    assert len(p) == 28 * 24  # February 2019 only, unused day columns ignored
    assert p[pd.Timestamp("2019-02-03 05:00")] == 7.0  # hour 5 + day offset 2
    assert not np.isnan(p.to_numpy()).any()


def test_dispatch_never_shifts_more_than_household_load():
    homes = [Household(household_id=f"h{i}", battery_capacity_kwh=2.0, battery_age_years=1, chemistry=BatteryChemistry.LITHIUM) for i in range(5)]
    states = [BatteryState(household_id=h.household_id, timestep=0, soc_fraction=0.95, telemetry_age_minutes=1, telemetry_confidence=0.95) for h in homes]
    r = run_dispatch_round(homes, states, 1.0, SafetyConfig(), FairnessTracker(24), max_per_household_kwh=0.25)
    assert max(d.offered_kwh for d in r.decisions) <= 0.25
    assert len(r.selected_household_ids) == 4  # more homes needed, since each gives less
