"""Savings measurement: known effects must be recovered and shared swings must cancel."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
import pandas as pd
import pytest

from urjasetu.measurement import Experiment, assign_meters, estimate, placebo_experiment, usual_load


def fake_meters(days=60, homes=30, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2019-01-01", periods=days * 24, freq="h")
    return pd.DataFrame(np.clip(rng.normal(0.4, 0.1, (len(idx), homes)), 0, None), index=idx, columns=[f"m{i}" for i in range(homes)])


def split(rng, rows, cols, called_share=0.3):
    called = rng.random((rows, cols)) < called_share
    return called, ~called


def test_usual_load_only_looks_at_earlier_days():
    meters = fake_meters(days=30, homes=2)
    before = usual_load(meters)
    changed = meters.copy()
    changed.iloc[-1] = 99.0
    after = usual_load(changed)
    assert before.iloc[-1].equals(after.iloc[-1])


def test_recovers_a_known_saving_and_its_interval_holds_it():
    rng = np.random.default_rng(1)
    called, control = split(rng, 40, 60)
    change = rng.normal(0, 0.1, called.shape) - 0.2 * called
    r = estimate(Experiment(change, called, control))
    assert r["saved_kwh_per_event"] == pytest.approx(0.2, abs=0.03)
    assert r["ci_low"] <= 0.2 <= r["ci_high"]


def test_a_hot_evening_cancels_against_controls_but_fools_the_baseline():
    rng = np.random.default_rng(2)
    called, control = split(rng, 40, 60)
    change = rng.normal(0, 0.05, called.shape) + 0.3  # everyone up, nobody responded
    r = estimate(Experiment(change, called, control))
    assert abs(r["saved_kwh_per_event"]) < 0.03
    assert r["ci_low"] <= 0 <= r["ci_high"]
    assert r["baseline_only_kwh_per_event"] < -0.25


def test_missing_readings_are_ignored():
    rng = np.random.default_rng(3)
    called, control = split(rng, 40, 60)
    change = rng.normal(0, 0.1, called.shape) - 0.2 * called
    change[rng.random(change.shape) < 0.2] = np.nan
    r = estimate(Experiment(change, called, control))
    assert r["saved_kwh_per_event"] == pytest.approx(0.2, abs=0.04)


def test_injected_effect_cannot_exceed_real_load():
    meters = fake_meters() * 0.1  # about 0.04 kW
    exp, true_effect = placebo_experiment(meters, usual_load(meters), pd.Timestamp("2019-02-01"), 5, np.random.default_rng(0), effect_kwh=0.25)
    assert true_effect < 0.1
    assert exp.called.any() and not (exp.called & exp.control).any()


def test_placebo_calls_a_home_at_most_once_a_day():
    meters = fake_meters()
    exp, _ = placebo_experiment(meters, usual_load(meters), pd.Timestamp("2019-02-01"), 4, np.random.default_rng(0))
    per_day = exp.called.reshape(meters.shape[1], 4, 3).sum(axis=2)
    assert per_day.max() == 1


def test_assign_meters_is_one_to_one_and_refuses_too_few():
    meters = fake_meters(homes=5)
    window = meters.index[-72:]
    picks = assign_meters(["a", "b", "c"], meters, window, seed=0)
    assert len(set(picks.values())) == 3
    with pytest.raises(ValueError):
        assign_meters([str(i) for i in range(9)], meters, window, seed=0)
