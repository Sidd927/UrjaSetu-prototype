"""Shared fixtures: a small, stressed synthetic feeder so integration tests run in seconds."""

from __future__ import annotations

import warnings
from collections.abc import Callable
from typing import Any, TypeVar

import numpy as np
import pytest

from urjasetu.lab.config import ScenarioConfig
from urjasetu.lab.domain import Snapshot

T = TypeVar("T")
# Seeds tried, in order, by ``first_scenario``. The first one is small_cfg's own seed, so on the reference Mac every
# fixture keeps the scenario it always had.
SCENARIO_SEEDS: tuple[int, ...] = tuple(range(4242, 4242 + 16))


def first_scenario(build: Callable[[int], T], need: Callable[[T], bool], what: str,
                   seeds: tuple[int, ...] = SCENARIO_SEEDS) -> T:
    """The first seeded fixture scenario that actually contains ``what`` (Stage 5J, Linux portability).

    A test that needs a scenario WITH some behaviour (a true reserve breach, an event violating at both checkpoints,
    every paired class) must not assume a fixed seed produces it everywhere: the forecast model's floating-point
    results differ between macOS arm64 and Linux x86_64, so the same seed can dispatch differently. The precondition is
    checked, not assumed; the seeds are tried in a fixed order (deterministic on any one platform); a substitute seed is
    reported as a warning; and if no seed qualifies the test FAILS (it is never skipped)."""
    for seed in seeds:
        r = build(seed)
        if need(r):
            if seed != seeds[0]:
                warnings.warn(f"fixture scenario '{what}': seed {seeds[0]} does not produce it on this platform; "
                              f"using seed {seed}", stacklevel=2)
            return r
    raise AssertionError(f"no fixture seed in {seeds[0]}..{seeds[-1]} produces {what} on this platform")


def small_cfg(**updates: Any) -> ScenarioConfig:
    base = ScenarioConfig(
        name="test_small", seed=4242, season_days=10, history_days=150,
        fleet={"n_transformers": 2, "homes_per_transformer": 40, "transformer_rating_kva": 38.0,
               "participation_rate": 0.8},
    )
    data = base.model_dump()
    for k, v in updates.items():
        if isinstance(v, dict):
            data[k] = {**data[k], **v}
        else:
            data[k] = v
    return ScenarioConfig.model_validate(data)


@pytest.fixture(scope="session")
def cfg() -> ScenarioConfig:
    return small_cfg()


@pytest.fixture(scope="session")
def world(cfg: ScenarioConfig):  # type: ignore[no-untyped-def]
    from urjasetu.lab.synth import make_world
    return make_world(cfg)


@pytest.fixture(scope="session")
def fc(cfg: ScenarioConfig, world):  # type: ignore[no-untyped-def]
    from urjasetu.lab.forecast import run_forecast
    return run_forecast(cfg, world)


@pytest.fixture(scope="session")
def runs(cfg: ScenarioConfig, world, fc):  # type: ignore[no-untyped-def]
    from urjasetu.lab.engine import simulate
    base = simulate(cfg, world, fc, "baseline")
    urja = simulate(cfg, world, fc, "urjasetu")
    assert urja.outcomes, "fixture feeder must produce events; adjust small_cfg if this fails"
    return base, urja


@pytest.fixture(scope="session")
def bundle(cfg: ScenarioConfig) -> dict[str, Any]:
    from urjasetu.lab.runner import run_scenario
    return run_scenario(cfg)


def historical_v1(cfg: ScenarioConfig) -> ScenarioConfig:
    """``cfg`` with the historical time-of-day features, requested explicitly (Stage 5M: v2 is the default for new
    runs, so a test that compares with pre-Stage 5L evidence must ask for v1)."""
    data = cfg.model_dump(mode="json")
    data["forecast"] = {**data["forecast"], "harmonic_features": "tod-harmonics-libm-v1"}
    return ScenarioConfig.model_validate(data)


@pytest.fixture(scope="session")
def bundle_v1(cfg: ScenarioConfig) -> dict[str, Any]:
    """The small configuration's bundle under the historical v1 features (the legacy-projection fixture's version)."""
    from urjasetu.lab.runner import run_scenario
    return run_scenario(historical_v1(cfg))


def make_snapshot(H: int = 1, **over: Any) -> Snapshot:
    """A hand-built snapshot of H identical, comfortably eligible homes."""
    ones = np.ones(H)
    vals: dict[str, Any] = dict(
        day=5, block=64, participant=np.ones(H, bool), has_inverter=np.ones(H, bool), medical=np.zeros(H, bool),
        mechanism=np.full(H, 1), lfp=np.zeros(H, bool), telemetry_fresh=np.ones(H, bool),
        soc_est=ones * 1.0, soc_sigma=ones * 0.05, emax_est_kwh=ones * 1.8 * 0.9, soh_est=ones * 0.9,
        cutoff_frac=ones * 0.2, eta_inv=ones * 0.8, critical_kw=ones * 0.08, on_outage=np.zeros(H, bool),
        recovering=np.zeros(H, bool), events_today=np.zeros(H, int), events_week=np.zeros(H, int),
        events_year=np.zeros(H, int), events_total=np.zeros(H, int), last_event_day=np.full(H, -10_000),
        est_backed_kw=ones * 0.15, backed_profile_kw=np.full((H, 96), 0.15), backed_est_mult=ones,
        inverter_kw=ones * 0.65, dt=np.zeros(H, int), segment=np.zeros(H, int),
    )
    for k, v in over.items():
        vals[k] = np.asarray(v) if not isinstance(v, int | float) or k in ("day", "block") else v
    return Snapshot(**vals)
