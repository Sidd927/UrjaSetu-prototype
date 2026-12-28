"""Closed-loop reliability study: dispatch must really drain batteries, and recharge must really return as load."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
import pandas as pd
import pytest

from urjasetu import reliability as rel
from urjasetu.schemas import BatteryChemistry, Household, SafetyConfig

INDEX = pd.date_range("2019-01-01", periods=48, freq="h")
LOAD_KW, CHARGE_RATE, CUTOFF = 0.2, 0.1, 0.2
EVENT = INDEX[20]
RECHARGE_AT_NOON = rel.Scenario("noon", SafetyConfig(), recharge_hours=(12,))


@pytest.fixture(autouse=True)
def fixed_battery(monkeypatch):
    monkeypatch.setattr(rel, "battery_params", lambda h, seed: (LOAD_KW, CHARGE_RATE, CUTOFF, 1.0))
    monkeypatch.setattr(rel, "STALE_RATE", 0.0)
    monkeypatch.setattr(rel, "LOW_CONFIDENCE_RATE", 0.0)


def inputs(outage_hours=(), risk=0.0, usual=0.3, actual=0.3, capacity=1.0, target=0.25, homes=1):
    households = [
        Household(household_id=f"h{i}", battery_capacity_kwh=capacity, battery_age_years=1, chemistry=BatteryChemistry.LITHIUM)
        for i in range(homes)
    ]
    ids = [h.household_id for h in households]
    outage = pd.DataFrame(False, index=INDEX, columns=["z"])
    outage.iloc[list(outage_hours), 0] = True
    return rel.FleetInputs(
        households=households,
        zone_of={i: "z" for i in ids},
        index=INDEX,
        study_start=INDEX[0],
        outage=outage,
        risk=pd.DataFrame(risk, index=INDEX, columns=["z"]),
        usual=pd.DataFrame(usual, index=INDEX, columns=ids),
        actual=pd.DataFrame(actual, index=INDEX, columns=ids),
        targets=[SimpleNamespace(timestamp=EVENT, target_kwh=target)],
        seed=1,
    )


def test_no_coordination_never_shifts_anything():
    assert rel.simulate(inputs(), rel.NO_COORDINATION).shifted.sum() == 0


def test_a_call_drains_the_battery():
    run = rel.simulate(inputs(), rel.URJASETU)
    assert run.shifted[0, 20] == pytest.approx(0.25)
    assert run.soc[0, 20] == pytest.approx(1.0 - 0.25 / rel.INVERTER_EFFICIENCY)


def test_a_cut_soon_after_a_call_finds_less_backup():
    inp = inputs(outage_hours=range(21, 26))
    base = rel.simulate(inp, rel.NO_COORDINATION)
    run = rel.simulate(inp, rel.URJASETU)
    assert run.backup_missed.sum() > base.backup_missed.sum()


def test_battery_never_goes_below_cutoff_and_a_flat_battery_misses_backup():
    run = rel.simulate(inputs(outage_hours=range(0, 12)), rel.NO_COORDINATION)
    assert run.soc.min() >= CUTOFF - 1e-9
    assert run.backup_missed[0, 11] == pytest.approx(1.0)
    assert run.backup_missed[0, 0] == 0


def test_a_home_cannot_shift_more_than_its_real_load():
    assert rel.simulate(inputs(actual=0.1), rel.URJASETU).shifted[0, 20] == pytest.approx(0.1)


def test_high_risk_and_active_outage_are_not_called_but_a_blind_rule_calls_the_risky_home():
    assert rel.simulate(inputs(risk=0.9), rel.URJASETU).shifted.sum() == 0
    assert rel.simulate(inputs(outage_hours=[20]), rel.URJASETU).shifted.sum() == 0
    assert rel.simulate(inputs(risk=0.9), rel.NO_SAFETY_RULES).shifted.sum() > 0


def test_recharge_returns_more_energy_than_was_shifted():
    inp = inputs()
    base, run = rel.simulate(inp, rel.NO_COORDINATION), rel.simulate(inp, rel.URJASETU)
    extra = (run.charge_kwh - base.charge_kwh).sum()
    assert extra == pytest.approx(0.25 / rel.INVERTER_EFFICIENCY / rel.CHARGE_EFFICIENCY)
    assert run.charge_kwh[0, 21] > 0


def test_a_held_recharge_waits_for_its_hour():
    run = rel.simulate(inputs(), RECHARGE_AT_NOON)
    assert run.charge_kwh[0, 21:36].sum() == 0  # event at 20:00, next noon is index 36
    assert run.charge_kwh[0, 36] > 0


def test_a_battery_below_reserve_recharges_despite_the_hold():
    inp = inputs(outage_hours=range(21, 24), capacity=0.7)
    run = rel.simulate(inp, RECHARGE_AT_NOON)
    assert run.soc[0, 23] < SafetyConfig().reserve_fraction
    assert run.charge_kwh[0, 24] > 0


def test_rebound_can_push_the_feeder_over_a_threshold_it_was_under():
    inp = inputs()
    base, run = rel.simulate(inp, rel.NO_COORDINATION), rel.simulate(inp, rel.URJASETU)
    feeder = pd.Series(9.0, index=INDEX)
    feeder.iloc[20] = 10.5
    row = rel.compare(inp, base, run, feeder, threshold_kw=9.05, stress=None)
    assert row["feeder_hours_over_before"] == 1
    assert row["feeder_new_hours_over"] >= 1
    assert row["kwh_shifted_per_home_per_year"] > 0


def test_compare_counts_a_home_made_worse_off():
    inp = inputs(outage_hours=range(21, 26))
    base, run = rel.simulate(inp, rel.NO_COORDINATION), rel.simulate(inp, rel.URJASETU)
    row = rel.compare(inp, base, run, pd.Series(1.0, index=INDEX), threshold_kw=5.0, stress=None)
    assert row["homes_worse_off_share"] == 1.0
    assert row["backup_served_share"] < row["backup_served_share_base"]


def test_quiet_hours_are_the_lowest_load_hours():
    load = pd.Series(np.where(INDEX.hour < 6, 1.0, 5.0), index=INDEX)
    assert rel.quiet_hours(load, n=6) == (0, 1, 2, 3, 4, 5)


def test_summarise_gives_mean_and_range_and_skips_missing():
    summary = rel.summarise([{"a": 1.0, "b": None}, {"a": 3.0, "b": None}])
    assert summary["a"] == {"mean": 2.0, "low": 1.0, "high": 3.0}
    assert summary["b"] is None


SHED = rel.ShedPolicy(critical_share=0.5)
SHED_ONLY = rel.Scenario("shed", None, shed=SHED)
LONG_CUT = range(0, 12)


def test_without_shedding_critical_and_full_load_go_unserved_together():
    run = rel.simulate(inputs(outage_hours=LONG_CUT), rel.NO_COORDINATION)
    assert run.backup_missed.sum() > 0
    assert np.array_equal(run.critical_missed, run.backup_missed)


def test_shedding_only_starts_once_charge_is_low():
    run = rel.simulate(inputs(outage_hours=LONG_CUT), SHED_ONLY)
    assert run.shed_hours[0, 0] == 0 and run.shed_hours[0, :12].sum() > 0


def test_shedding_serves_critical_load_longer_and_never_counts_as_full_load():
    data = inputs(outage_hours=LONG_CUT)
    base, shed = rel.simulate(data, rel.NO_COORDINATION), rel.simulate(data, SHED_ONLY)
    assert shed.critical_missed.sum() < base.critical_missed.sum()
    assert shed.backup_missed.sum() >= base.backup_missed.sum()


def test_nobody_sheds_at_zero_compliance():
    data = inputs(outage_hours=LONG_CUT)
    run = rel.simulate(data, rel.Scenario("none", None, shed=rel.ShedPolicy(compliance=0.0)))
    assert run.shed_hours.sum() == 0
    assert np.array_equal(run.backup_missed, rel.simulate(data, rel.NO_COORDINATION).backup_missed)


def test_compliance_splits_homes_and_is_repeatable():
    data = inputs(outage_hours=LONG_CUT, homes=200, target=0.0)
    half = rel.Scenario("half", None, shed=rel.ShedPolicy(compliance=0.5))
    a, b = rel.simulate(data, half), rel.simulate(data, half)
    share = (a.shed_hours.sum(axis=1) > 0).mean()
    assert 0.35 < share < 0.65
    assert np.array_equal(a.shed_hours, b.shed_hours)


def test_shedding_changes_no_energy_before_a_cut():
    data = inputs(outage_hours=[30])
    assert rel.simulate(data, SHED_ONLY).soc[0, 29] == rel.simulate(data, rel.NO_COORDINATION).soc[0, 29]


def risky_hold(sooner):
    return rel.Scenario("hold", SafetyConfig(), recharge_hours=(12,), recharge_sooner_if_risky=sooner)


def after_event_risk():
    data = inputs()
    data.risk.iloc[21:, 0] = 0.9  # calm at the event, flagged afterwards
    return data


def test_a_flagged_home_recharges_before_the_hold_ends():
    data = after_event_risk()
    assert rel.simulate(data, risky_hold(True)).charge_kwh[0, 21] > 0
    assert rel.simulate(data, risky_hold(False)).charge_kwh[0, 21] == 0


def test_a_calm_home_keeps_waiting_for_the_quiet_hours():
    assert rel.simulate(inputs(), risky_hold(True)).charge_kwh[0, 21] == 0


def test_compare_reports_critical_gain_against_the_same_baseline():
    data = inputs(outage_hours=LONG_CUT)
    feeder = pd.Series(1.0, index=INDEX)
    base = rel.simulate(data, rel.NO_COORDINATION)
    out = rel.compare(data, base, rel.simulate(data, SHED_ONLY), feeder, 5.0, None)
    assert out["critical_served_share"] > out["critical_served_share_base"]
    assert out["backup_served_share"] <= out["backup_served_share_base"]
    assert out["critical_hours_gained_per_home_year"] > 0
    assert out["shed_hours_per_home_year"] > 0
