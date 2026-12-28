"""Feeder twin: the power flow must obey basic physics, and the accounting must not flatter any scenario."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
import pandas as pd
import pytest

from urjasetu import feeder_twin as ft

HOMES = 12


@pytest.fixture(scope="module")
def typical():
    return ft.build_network(ft.TYPICAL, HOMES)


@pytest.fixture(scope="module")
def weak():
    return ft.build_network(ft.WEAK, HOMES)


def flat(kw, hours=1):
    return np.full((HOMES, hours), float(kw))


def test_every_home_is_on_a_phase_and_all_phases_are_used(typical):
    assert len(typical.urjasetu_home_bus) == HOMES
    assert set(typical.urjasetu_phase) == {0, 1, 2}


def test_more_load_means_lower_voltage_more_loading_and_more_losses(typical):
    light, heavy = ft.solve(typical, flat(0.2)), ft.solve(typical, flat(1.0))
    assert heavy.min_voltage_v[0] < light.min_voltage_v[0]
    assert heavy.loading_percent[0] > light.loading_percent[0]
    assert heavy.losses_kwh[0] > light.losses_kwh[0] > 0


def test_voltage_drop_matches_a_hand_calculation():
    """One 2 kW home, 300 m out. A single-phase load sees the transformer plus phase and neutral in series."""
    design = ft.FeederDesign("hand", 25.0, 2.0, 0.075, 300.0, 0.65, 0.33, 1.0)
    power_factor, sin_phi = ft.POWER_FACTOR, (1 - ft.POWER_FACTOR**2) ** 0.5
    length_km = design.span_m / 1000
    line_r, line_x = 2 * design.r_ohm_per_km * length_km, (5 / 3) * design.x_ohm_per_km * length_km
    z_base = ft.LV_KV**2 * 1000 / design.transformer_kva
    trafo_r = design.vkr_percent / 100 * z_base
    trafo_x = (0.045**2 - (design.vkr_percent / 100) ** 2) ** 0.5 * z_base
    amps = 2000 / (power_factor * (ft.PHASE_BASE_V - 5))
    drop = amps * ((line_r + trafo_r) * power_factor + (line_x + trafo_x) * sin_phi)
    result = ft.solve(ft.build_network(design, 1), np.array([[2.0]]))
    assert ft.PHASE_BASE_V - result.min_voltage_v[0] == pytest.approx(drop, abs=1.0)


def test_nearly_no_load_sits_at_the_transformer_voltage(typical):
    result = ft.solve(typical, flat(0.001))
    assert result.min_voltage_v[0] == pytest.approx(ft.PHASE_BASE_V, rel=0.005)


def test_losses_at_no_load_are_about_the_iron_loss(typical):
    assert ft.solve(typical, flat(0.0)).losses_kwh[0] == pytest.approx(ft.TYPICAL.pfe_kw, rel=0.1)


def test_full_balanced_load_gives_about_rated_loading(typical):
    per_home_kw = ft.TYPICAL.transformer_kva * ft.POWER_FACTOR / HOMES
    assert ft.solve(typical, flat(per_home_kw)).loading_percent[0] == pytest.approx(100, abs=10)


def test_one_phase_loads_the_transformer_harder_than_the_same_energy_spread(typical):
    spread = flat(0.5)
    lopsided = np.zeros((HOMES, 1))
    lopsided[typical.urjasetu_phase == 0, 0] = 0.5 * HOMES / (typical.urjasetu_phase == 0).sum()
    assert ft.solve(typical, lopsided).loading_percent[0] > ft.solve(typical, spread).loading_percent[0] * 2


def test_the_weak_design_is_worse_for_the_same_load(typical, weak):
    good, bad = ft.solve(typical, flat(0.8)), ft.solve(weak, flat(0.8))
    assert bad.min_voltage_v[0] < good.min_voltage_v[0]
    assert bad.loading_percent[0] > good.loading_percent[0]


def test_low_voltage_homes_are_counted_against_the_limit(weak):
    assert ft.solve(weak, flat(0.05)).homes_low[0] == 0
    assert ft.solve(weak, flat(3.0)).homes_low[0] > 0


def test_negative_load_is_refused_because_nothing_exports(typical):
    with pytest.raises(ValueError, match="export"):
        ft.solve(typical, flat(-0.1))


def test_solving_is_repeatable(typical):
    load = np.random.default_rng(0).random((HOMES, 3))
    a, b = ft.solve(typical, load), ft.solve(typical, load)
    assert np.array_equal(a.min_voltage_v, b.min_voltage_v)
    assert np.array_equal(a.losses_kwh, b.losses_kwh)


def test_home_loads_shift_and_rebound():
    one = np.ones((1, 3))
    load = ft.home_loads(one * 0.5, one * 9, np.array([[0.2, 0, 0]]), np.array([[0, 0.3, 0.1]]), np.array([[0, 0.1, 0.1]]))
    assert load[0].tolist() == pytest.approx([0.3, 0.7, 0.5])


def test_home_loads_fill_a_meter_gap_with_the_mean_home_rather_than_zero():
    assert ft.home_loads(np.array([[np.nan]]), np.array([[0.25]]), *(np.zeros((1, 1)) for _ in range(3)))[0, 0] == 0.25


def test_home_loads_never_go_negative():
    assert ft.home_loads(np.array([[0.1]]), np.array([[0.0]]), np.array([[0.1]]), np.array([[0.0]]), np.array([[0.2]]))[0, 0] == 0.0


def test_metrics_skip_unsolved_hours_and_report_them():
    nan = float("nan")
    hours = ft.HourResults(
        loading_percent=np.array([50.0, nan, 120.0, 85.0]),
        min_voltage_v=np.array([240.0, nan, 210.0, 220.0]),
        homes_low=np.array([0.0, nan, 3.0, 0.0]),
        losses_kwh=np.array([0.1, nan, 0.5, 0.2]),
        delivered_kwh=np.array([5.0, nan, 20.0, 15.0]),
    )
    out = ft.metrics(hours, np.array([False, True, True, False]))
    assert out["hours_solved"] == 3 and out["hours_not_converged"] == 1
    assert out["peak_loading_percent"] == 120.0
    assert out["hours_over_rating"] == 1 and out["hours_over_watch"] == 2
    assert out["lowest_voltage_v"] == 210.0
    assert out["low_voltage_hours"] == 1 and out["low_voltage_home_hours"] == 3
    assert out["losses_kwh"] == pytest.approx(0.8)
    assert out["loss_share"] == pytest.approx(0.02)
    assert out["stress_hours"] == 1 and out["stress_losses_kwh"] == pytest.approx(0.5)


def test_changes_are_measured_against_no_coordination():
    keys = ["losses_kwh", "stress_losses_kwh", "delivered_kwh", "low_voltage_home_hours", "hours_over_watch"]
    base = dict.fromkeys(keys, 10.0)
    row = dict.fromkeys(keys, 12.0)
    assert set(ft.changes(row, base).values()) == {2.0}


def test_lower_supply_voltage_lowers_every_home():
    high, low = ft.solve(ft.build_network(ft.TYPICAL, HOMES), flat(0.3), np.array([240.0])), ft.solve(ft.build_network(ft.TYPICAL, HOMES), flat(0.3), np.array([215.0]))
    assert low.min_voltage_v[0] < high.min_voltage_v[0] - 20
    assert low.homes_low[0] > 0 and high.homes_low[0] == 0


def test_a_home_in_an_outage_is_not_counted_as_low_voltage(typical):
    off = np.ones((HOMES, 1), dtype=bool)
    off[0, 0] = False
    assert ft.solve(ft.build_network(ft.TYPICAL, HOMES), flat(0.3), np.array([215.0]), off).homes_low[0] == 1


def test_a_home_in_an_outage_draws_nothing():
    one = np.ones((1, 2))
    load = ft.home_loads(one, one, one * 0, one * 0, one * 0, np.array([[True, False]]))
    assert load[0].tolist() == [0.0, 1.0]


def test_reused_hours_match_a_full_solve(typical):
    rng = np.random.default_rng(1)
    base = rng.random((HOMES, 4))
    changed = base.copy()
    changed[:, 2] += 0.2
    first = ft.solve(typical, base)
    fast, full = ft.solve(typical, changed, reuse=(base, first)), ft.solve(typical, changed)
    assert np.allclose(fast.losses_kwh, full.losses_kwh)
    assert np.allclose(fast.min_voltage_v, full.min_voltage_v)


def test_supply_voltage_is_the_median_of_the_chosen_locations_and_fills_gaps():
    index = pd.date_range("2019-01-01", periods=48, freq="h")
    rows = pd.DataFrame({"zone": ["a", "b", "c"] * 2, "mean_v": [200.0, 220.0, 400.0, 210.0, 230.0, 400.0]}, index=[index[0]] * 3 + [index[24]] * 3)
    head = ft.head_voltage(rows, ["a", "b"], index)
    assert head[0] == pytest.approx(210.0)
    assert head[24] == pytest.approx(220.0)
    assert head[1] == pytest.approx(ft.DECLARED_V)  # no reading at this hour of day on any date


def test_hour_views_put_before_and_after_side_by_side():
    make = lambda a: ft.HourResults(*(np.array([a]) for _ in range(5)))  # noqa: E731
    view = ft.hour_views(make(1.0), make(2.0))[0]
    assert view["loading_before"] == 1.0 and view["voltage_after"] == 2.0


def test_a_reported_convergence_with_no_usable_result_counts_as_not_converged(monkeypatch):
    net = ft.build_network(ft.WEAK, HOMES)
    real = ft.runpp_3ph

    def collapsed(n):
        real(n)
        n.res_bus_3ph.loc[:, ["vm_a_pu", "vm_b_pu", "vm_c_pu"]] = float("nan")
        n.res_trafo_3ph["loading_percent"] = float("nan")

    monkeypatch.setattr(ft, "runpp_3ph", collapsed)
    result = ft.solve(net, flat(0.3))
    assert np.isnan(result.losses_kwh[0]) and np.isnan(result.loading_percent[0])
    assert ft.metrics(ft.HourResults(*(np.array([1.0, x]) for x in (float("nan"),) * 5)), np.array([False, False]))["hours_not_converged"] == 1
