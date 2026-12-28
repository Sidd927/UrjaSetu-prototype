"""Value streams must not pay for what the study and twin did not find."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest

from urjasetu.settlement import SettlementAssumptions, ValueAssumptions, value_streams


def m(value):
    return {"mean": value, "low": value, "high": value}


def scenario(gained=100.0, kwh=50.0, events=100.0, relief=400.0, stress_hours=1000.0):
    return {
        "critical_hours_gained_per_home_year": m(gained), "kwh_shifted_per_home_per_year": m(kwh),
        "events_per_home_per_year": m(events), "stress_relief_kwh": m(relief), "stress_hours": m(stress_hours),
    }


GROUP = {"scenarios": {"backup_first": scenario(), "backup_first_prompted": scenario(gained=50.0), "extra_battery": scenario(gained=80.0)}}
UNIT = {"energy_value_rs": 10.0, "kwh_per_year": 20.0}
HOMES = 40


def twin(peak_base, peak_after):
    def row(peak, low):
        return {"peak_loading_percent": m(peak), "low_voltage_home_hours": m(low), "low_voltage_home_hours_change": m(0.0)}
    return {"designs": {
        "typical": {"design": {"transformer_kva": 25.0}, "scenarios": {"no_coordination": row(peak_base, 0.0), "backup_first": row(peak_after, 0.0)}},
        "weak": {"design": {"transformer_kva": 16.0}, "scenarios": {"no_coordination": row(200.0, 900.0), "backup_first": row(200.0, 890.0)}},
    }}


def test_no_payment_for_an_upgrade_the_twin_says_is_not_avoided():
    out = value_streams(GROUP, twin(130.0, 135.0), UNIT, HOMES)
    assert out["streams"]["deferred_upgrade_rs"] == 0.0


def test_a_measured_fall_in_peak_is_paid_for():
    out = value_streams(GROUP, twin(130.0, 120.0), UNIT, HOMES)
    assert out["peak_fall_kw_per_home"] == pytest.approx(0.10 * 25 / HOMES)
    assert out["streams"]["deferred_upgrade_rs"] == pytest.approx(ValueAssumptions().upgrade_rs_per_kw_year * 0.10 * 25 / HOMES)


def test_flexibility_pays_on_fleet_firm_power_not_a_homes_event_size():
    out = value_streams(GROUP, None, UNIT, HOMES)
    assert out["firm_kw_per_home"] == pytest.approx(400.0 / 1000.0 / HOMES)
    assert out["streams"]["flexibility_payment_rs"] == pytest.approx(SettlementAssumptions().flexibility_incentive_rs_per_kw_year * 0.01)


def test_break_even_covers_the_gap_exactly():
    out = value_streams(GROUP, None, UNIT, HOMES)
    assert out["gap_rs"] == pytest.approx(out["total_costs_rs"] - out["total_paid_rs"])
    assert out["break_even_rs_per_hour"] * out["critical_hours_gained"] == pytest.approx(out["gap_rs"])


def test_no_break_even_is_claimed_without_a_gain():
    group = {"scenarios": {**GROUP["scenarios"], "backup_first": scenario(gained=0.0)}}
    assert value_streams(group, None, UNIT, HOMES)["break_even_rs_per_hour"] is None


def test_cost_per_critical_hour_uses_each_options_own_gain():
    a, v = SettlementAssumptions(), ValueAssumptions()
    out = value_streams(GROUP, None, UNIT, HOMES, extra_battery_factor=1.5)["cost_per_critical_hour"]
    assert out["automatic_switch_rs"] == pytest.approx(v.switch_cost_rs / v.switch_life_years / 100.0)
    assert out["ask_by_call_or_sms_rs"] == pytest.approx(a.messaging_rs_per_event * 100.0 / 50.0)
    assert out["bigger_battery_rs"] == pytest.approx(a.battery_cost_rs * 0.5 / v.battery_life_years / 80.0)


def test_reinforcement_is_compared_on_low_voltage_and_includes_its_cost():
    out = value_streams(GROUP, twin(130.0, 130.0), UNIT, HOMES)
    assert out["low_voltage_home_hours"]["weak_feeder"] == 900.0
    assert out["low_voltage_home_hours"]["after_reinforcement"] == 0.0
    v = ValueAssumptions()
    assert out["yearly_cost"]["reinforcement_rs"] == pytest.approx(v.reinforcement_rs / v.reinforcement_life_years / HOMES)
