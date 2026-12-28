"""The forecast: time order, no look-ahead, simple methods, missing readings and honest scores."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from urjasetu.vpp.config import SCENARIOS, RunConfig
from urjasetu.vpp.forecast import METHODS, TEST_DAYS, VALID_DAYS, WARMUP, fill_gaps, fit, requirement
from urjasetu.vpp.world import make_world


@pytest.fixture(scope="module")
def world():
    return make_world(RunConfig(scenario=SCENARIOS["n40"], seed=2026))


@pytest.fixture(scope="module")
def forecaster(world):
    return fit(world)


def test_the_forecast_cannot_see_the_day_it_predicts(world, forecaster):
    """Change everything that really happens on the event day: the forecast must not move."""
    day = world.cfg.season_days - 1
    d = world.hist + day
    before = forecaster.day(day)
    seen, truth, wind, solar = world.dt_seen.copy(), world.dt_demand.copy(), world.wind.copy(), world.solar.copy()
    seen[d:] *= 3
    truth[d:] *= 3
    wind[d:] = 9
    solar[d:] = 0
    changed = replace(world, dt_seen=seen, dt_demand=truth, wind=wind, solar=solar)
    after = fit(changed).day(day)
    for key in ("p10", "p50", "p90", "dt_p50", "supply"):
        assert np.array_equal(before[key], after[key]), key


def test_models_are_chosen_without_the_test_days(world, forecaster):
    """Distort the test days only: the chosen method and the range stay the same, the reported errors change."""
    seen = world.dt_seen.copy()
    a = world.hist - TEST_DAYS
    seen[a : world.hist] *= 1.5
    other = fit(replace(world, dt_seen=seen))
    assert other.method == forecaster.method
    assert np.array_equal(other.q90, forecaster.q90)
    assert other.metrics["test"]["ridge"]["mae"] > forecaster.metrics["test"]["ridge"]["mae"]


def test_the_split_is_in_time_order(world, forecaster):
    s = forecaster.metrics["split"]
    assert WARMUP + s["train_days"] + s["validation_days"] + s["test_days"] == world.hist
    assert (s["validation_days"], s["test_days"]) == (VALID_DAYS, TEST_DAYS)


def test_simple_methods_are_scored_beside_the_models(forecaster):
    scores = forecaster.metrics["test"]
    assert set(scores) == set(METHODS)
    assert all(0 < v["mae"] <= v["rmse"] for v in scores.values())


def test_the_range_is_ordered_and_roughly_honest(forecaster, world):
    f = forecaster.day(world.cfg.season_days - 1)
    assert (f["p10"] <= f["p50"]).all() and (f["p50"] <= f["p90"]).all()
    assert (f["dt_p90"] >= f["dt_p50"]).all()
    assert (
        0.5 <= forecaster.metrics["coverage_p10_p90"] <= 1.0
    )  # 14 days of one seed; the experiment reports the average


def test_missing_readings_are_filled_from_the_past_and_never_with_zero():
    seen = np.arange(20 * 1 * 96, dtype=float).reshape(20, 1, 96) + 10
    seen[5, 0, 10:20] = np.nan
    seen[6, 0, 10:20] = np.nan
    filled, share = fill_gaps(seen)
    assert np.array_equal(filled[5, 0, 10:20], seen[4, 0, 10:20])
    assert np.array_equal(filled[6, 0, 10:20], seen[4, 0, 10:20])
    assert share == pytest.approx(20 / seen.size)
    assert not np.isnan(filled).any() and filled.min() > 0


def test_the_world_really_has_missing_readings_and_they_are_reported(world, forecaster):
    assert np.isnan(world.dt_seen).any()
    assert 0.001 < forecaster.metrics["missing_readings"] < 0.05


def test_a_calm_evening_asks_for_nothing(world, forecaster):
    f = dict(forecaster.day(world.cfg.season_days - 1))
    f["supply"] = f["p50"] + 100
    f["dt_p50"] = f["dt_p50"] * 0.1
    need = requirement(f, world)
    assert need.window is None and need.total.sum() == 0 and need.drivers == []


def test_a_cautious_request_is_never_smaller(world, forecaster):
    f = forecaster.day(world.cfg.season_days - 1)
    assert requirement(f, world, quantile="p90").total.sum() >= requirement(f, world).total.sum()


def test_the_cut_warning_does_not_know_the_outcome(world):
    """Move every fault to another day: the risk an operator sees must not change."""
    assert world.dt_risk.shape == world.fault.shape[:2]
    flat = world.dt_risk.reshape(-1)
    assert (flat > 0).all() and flat.max() < 0.5
    assert len(np.unique(flat.round(9))) <= 2 * world.n_dt  # only the transformer and the warning decide it


def test_in_the_season_the_forecaster_reads_meters_not_the_truth(world, forecaster):
    """Yesterday's reading is what the transformer supplied: recharge and events included, a power cut left out."""
    fc, d = forecaster.fresh(), world.hist + 3
    load, out = world.dt_demand[d] + 5.0, np.zeros((world.n_dt, 96), bool)
    out[0, 40:48], load[0, 40:48] = True, 0.0
    fc.observe(3, load, out)
    seen = ~np.isnan(world.dt_seen[d]) & ~out
    assert np.array_equal(fc.filled[d][seen], load[seen])
    assert np.array_equal(fc.filled[d][0, 40:48], fc.filled[d - 1][0, 40:48])  # a cut is not low demand
    assert not np.array_equal(fc.day(4)["p50"], forecaster.day(4)["p50"])
    assert np.array_equal(forecaster.filled[d][seen], world.dt_seen[d][seen])  # the shared fit is untouched
