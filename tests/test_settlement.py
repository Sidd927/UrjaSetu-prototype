"""Settlement arithmetic, checked by hand against stated assumptions."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pandas as pd
import pytest

from urjasetu.settlement import (
    SettlementAssumptions,
    recharge_price,
    settle_events,
    settlement_summary,
    unit_economics,
    yearly_spread,
)

A = SettlementAssumptions(round_trip_efficiency=0.5, household_share=0.5, retail_tariff_rs_kwh=8.0)
DAY = pd.date_range("2019-06-28", periods=24, freq="h")
PRICES = pd.Series(2.0, index=DAY)
PRICES[DAY[21]] = 10.0
PRICES[DAY[7]] = 3.0


def event(hour, kwh=1.0, home="H1"):
    return {"timestamp": DAY[hour].isoformat(), "household_id": home, "kwh": kwh, "planned_kwh": kwh, "drivers": []}


def test_value_is_the_peak_price_less_replacement_energy_with_losses():
    row = settle_events([event(21)], PRICES, A)[0]
    assert row["system_value_rs"] == pytest.approx(10 - 2 / 0.5)
    assert row["credit_rs"] == pytest.approx(3.0)
    assert row["household_loss_cost_rs"] == pytest.approx(8.0)


def test_a_loss_making_event_earns_no_credit_and_is_counted():
    ledger = settle_events([event(7)], PRICES, A)
    assert ledger[0]["system_value_rs"] == pytest.approx(3 - 4)
    assert ledger[0]["credit_rs"] == 0
    summary = settlement_summary(ledger, 10, 3, A)
    assert summary["events_with_negative_value"] == 1
    assert summary["negative_events_feeder_only"] == 1


def test_recharge_losses_are_not_charged_twice_to_the_system():
    ledger = settle_events([event(21)], PRICES, A)
    ue = unit_economics(ledger, 1, 1, A)
    assert ue["system_net_energy_only_rs"] == pytest.approx(ue["energy_value_rs"] - ue["retrofit_rs"] - ue["messaging_rs"])
    assert ue["household_net_energy_only_rs"] == pytest.approx(ue["credits_rs"] - ue["household_losses_rs"])


def test_full_battery_wear_only_makes_the_result_worse():
    ue = unit_economics(settle_events([event(21)], PRICES, A), 1, 1, A)
    assert ue["system_net_with_incentive_high_wear_rs"] < ue["system_net_with_incentive_low_wear_rs"]


def test_no_events_gives_empty_economics():
    assert unit_economics([], 40, 3, A) == {}
    assert settlement_summary([], 40, 3, A)["credits_rs"] == 0


def test_credits_add_up_per_home():
    ledger = settle_events([event(21, home="H1"), event(21, home="H2")], PRICES, A)
    summary = settlement_summary(ledger, 2, 1, A)
    assert sum(h["credit_rs"] for h in summary["homes"]) == pytest.approx(summary["credits_rs"])


def test_yearly_spread_applies_losses():
    row = yearly_spread(PRICES, A)[0]
    assert row["year"] == 2019
    assert row["value_rs_kwh"] == pytest.approx(row["evening_rs_kwh"] - row["solar_rs_kwh"] / 0.5)


def test_an_evening_event_is_repaid_at_the_next_days_solar_price():
    two_days = pd.Series(2.0, index=pd.date_range("2019-06-28", periods=48, freq="h"))
    two_days[two_days.index.normalize() == pd.Timestamp("2019-06-29")] = 6.0
    assert recharge_price(two_days, pd.Timestamp("2019-06-28 21:00")) == pytest.approx(6.0)  # refilled on the 29th
    assert recharge_price(two_days, pd.Timestamp("2019-06-28 09:00")) == pytest.approx(2.0)  # same day, after it
    assert recharge_price(two_days, pd.Timestamp("2019-06-28 14:00")) == pytest.approx(2.0)  # 15:00 is still solar
    # The next day has no prices at the end of the data, so the event day's solar hours stand in.
    assert recharge_price(PRICES, DAY[21]) == pytest.approx(2.0)


def test_the_incentive_is_priced_on_fleet_firm_power_not_one_homes_event():
    # Two homes, one event each, in the same hour: the fleet relieves 2 kWh in one event hour, shared by 10 homes.
    ledger = settle_events([event(21, kwh=1.0, home="H1"), event(21, kwh=1.0, home="H2")], PRICES, A)
    ue = unit_economics(ledger, 10, 1, A)
    assert ue["firm_kw_per_home"] == pytest.approx(2.0 / 1 / 10)
    assert ue["flexibility_incentive_rs"] == pytest.approx(A.flexibility_incentive_rs_per_kw_year * 0.2)
    assert ue["flexibility_incentive_rs"] < A.flexibility_incentive_rs_per_kw_year * ue["kwh_per_event"]


def test_a_household_needs_a_credit_that_covers_its_refill_losses():
    ue = unit_economics(settle_events([event(21)], PRICES, A), 1, 1, A)
    assert ue["break_even_credit_rs_per_kwh"] == pytest.approx((1 / 0.5 - 1) * 8.0)
    assert ue["household_losses_rs"] == pytest.approx(ue["kwh_per_year"] * ue["break_even_credit_rs_per_kwh"])
