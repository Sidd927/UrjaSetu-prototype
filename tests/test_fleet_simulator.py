"""Determinism and shape tests for the synthetic fleet simulator."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest

from urjasetu.fleet_simulator import (
    ClosedLoopFleet,
    generate_fleet,
    simulate_fleet_from_outages,
    simulate_fleet_timeseries,
)
from urjasetu.schemas import BatteryChemistry, Household


def test_generate_fleet_is_deterministic_for_fixed_seed():
    fleet_a = generate_fleet(10, seed=7)
    fleet_b = generate_fleet(10, seed=7)
    assert [h.model_dump() for h in fleet_a] == [h.model_dump() for h in fleet_b]


def test_generate_fleet_differs_across_seeds():
    fleet_a = generate_fleet(10, seed=1)
    fleet_b = generate_fleet(10, seed=2)
    assert [h.model_dump() for h in fleet_a] != [h.model_dump() for h in fleet_b]


def test_simulate_fleet_timeseries_is_deterministic():
    fleet = generate_fleet(5, seed=42)
    ts_a = simulate_fleet_timeseries(fleet, n_timesteps=6, seed=42)
    ts_b = simulate_fleet_timeseries(fleet, n_timesteps=6, seed=42)
    for t in ts_a:
        assert [s.model_dump() for s in ts_a[t]] == [s.model_dump() for s in ts_b[t]]


def test_simulate_fleet_timeseries_shape():
    fleet = generate_fleet(5, seed=42)
    ts = simulate_fleet_timeseries(fleet, n_timesteps=3, seed=42)
    assert set(ts.keys()) == {0, 1, 2}
    for _t, states in ts.items():
        assert len(states) == len(fleet)
        for state in states:
            assert 0.0 <= state.soc_fraction <= 1.0
            assert 0.0 <= state.telemetry_confidence <= 1.0


def _soc(result, t):
    return [s.soc_fraction for s in result[t]]


def test_battery_soc_falls_in_outage_and_recovers_after():
    fleet = generate_fleet(5, seed=1)
    zones = {h.household_id: "z" for h in fleet}
    series = [{"z": False}] * 24 + [{"z": True}] * 3 + [{"z": False}] * 24
    r = simulate_fleet_from_outages(fleet, zones, series, seed=1, stale_telemetry_rate=0, low_confidence_rate=0)
    for full, low, back in zip(_soc(r, 23), _soc(r, 26), _soc(r, 50), strict=True):
        assert low < full - 0.05
        assert back > low + 0.05
    assert all(s.grid_outage_active for s in r[25]) and not any(s.grid_outage_active for s in r[23])


def test_battery_never_drains_below_cutoff_in_long_outage():
    fleet = generate_fleet(10, seed=2)
    zones = {h.household_id: "z" for h in fleet}
    r = simulate_fleet_from_outages(fleet, zones, [{"z": True}] * 200, seed=2)
    assert min(_soc(r, 199)) >= 0.10 - 0.08  # lowest cut-off minus the telemetry noise band


def test_outage_driven_fleet_is_deterministic_and_spinup_renumbers_steps():
    fleet = generate_fleet(4, seed=3)
    zones = {h.household_id: "z" for h in fleet}
    series = [{"z": i % 7 == 0} for i in range(30)]
    a = simulate_fleet_from_outages(fleet, zones, series, seed=3, spinup_steps=10)
    b = simulate_fleet_from_outages(fleet, zones, series, seed=3, spinup_steps=10)
    assert sorted(a) == list(range(20))
    assert [s.model_dump() for s in a[5]] == [s.model_dump() for s in b[5]]


def closed_loop(recharge_hours=None, capacity=2.0):
    home = Household(household_id="h", battery_capacity_kwh=capacity, battery_age_years=1, chemistry=BatteryChemistry.LITHIUM)
    fleet = ClosedLoopFleet([home], {"h": "z"}, seed=1, recharge_hours=recharge_hours)
    fleet.true_soc["h"] = 0.9
    return home, fleet


ON = {"z": False}


def test_a_call_drains_the_battery_by_what_it_delivered_with_losses():
    home, fleet = closed_loop()
    assert fleet.discharge(home, 0.17, hour=20) == pytest.approx(0.17)
    assert fleet.true_soc["h"] == pytest.approx(0.9 - 0.17 / 0.85 / 2.0)


def test_a_call_cannot_go_below_the_cut_off():
    home, fleet = closed_loop()
    delivered = fleet.discharge(home, 99.0, hour=20)
    assert delivered < 99.0 and fleet.true_soc["h"] == pytest.approx(fleet.params["h"][2])


def test_recharge_waits_for_quiet_hours_and_resumes_on_the_hour():
    home, fleet = closed_loop(recharge_hours=(12,))
    fleet.discharge(home, 0.2, hour=20)  # 20:00; the next steps are 21:00, 22:00, ...
    charged = [fleet.step(ON)[1].get("h", 0.0) for _ in range(16)]
    assert sum(charged[:15]) == 0  # 21:00 to 11:00
    assert charged[15] > 0  # 12:00


def test_a_flagged_home_recharges_during_the_wait():
    home, fleet = closed_loop(recharge_hours=(12,))
    fleet.discharge(home, 0.2, hour=20)
    assert fleet.step(ON, flagged={"h"})[1]["h"] > 0


def test_a_home_below_reserve_recharges_during_the_wait():
    home, fleet = closed_loop(recharge_hours=(12,))
    fleet.true_soc["h"] = 0.45
    fleet.discharge(home, 0.02, hour=20)
    assert fleet.step(ON)[1]["h"] > 0


def test_without_a_recharge_policy_a_home_charges_straight_away():
    home, fleet = closed_loop()
    fleet.discharge(home, 0.2, hour=20)
    assert fleet.step(ON)[1]["h"] > 0


def test_pipeline_soc_falls_after_a_call_and_stays_below_the_uncalled_path():
    from urjasetu.pipeline import run_pipeline

    r = run_pipeline(load="synthetic", outages="synthetic", prices="none")
    called = [(x.timestep, h) for x in r.rounds for h in x.selected_household_ids if x.timestep + 1 < len(r.states)]
    assert called
    by_step = {t: {s.household_id: s for s in states} for t, states in r.states.items()}
    falls = 0
    for t, h in called:
        now, after = by_step[t][h], by_step[t + 1][h]
        if not after.grid_outage_active and after.soc_fraction < now.soc_fraction - 0.03:  # beyond the telemetry noise
            falls += 1
    assert falls >= len(called) * 0.8
