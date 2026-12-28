"""Execution orchestration: which simulations run, in which order, on which seeds (orchestration_fp).

Moved verbatim out of ``runner.py`` at 878e182 (Stage 4 v1.3, WS-01): ``run_scenario`` lines 91-94 and the
``replicate`` seed loop and per-seed execution, lines 264-269. The call order is unchanged:
``make_world`` -> ``run_forecast`` -> ``simulate(baseline)`` -> ``simulate(urjasetu)``. Nothing here draws random
numbers, measures outcomes or formats output. Imports physics modules only (enforced by an import-direction test).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from .config import ScenarioConfig
from .engine import RunResult, simulate
from .forecast import ForecastResult, run_forecast
from .synth import World, make_world


@dataclass(frozen=True)
class PairResult:
    """One paired execution: the configuration, its world and forecast, and the baseline and UrjaSetu runs."""

    cfg: ScenarioConfig
    world: World
    fc: ForecastResult
    base: RunResult
    urja: RunResult


def execute_pair(cfg: ScenarioConfig) -> PairResult:
    """Build the world, run the forecast, then simulate the baseline and the UrjaSetu run, in that order."""
    world = make_world(cfg)
    fc = run_forecast(cfg, world)
    base = simulate(cfg, world, fc, "baseline")
    urja = simulate(cfg, world, fc, "urjasetu")
    return PairResult(cfg=cfg, world=world, fc=fc, base=base, urja=urja)


def seed_sequence(cfg: ScenarioConfig, n: int) -> list[int]:
    """The seeds a replicate set runs: cfg.seed, cfg.seed + 1, ..., cfg.seed + n - 1 (unchanged from 878e182)."""
    return [cfg.seed + i for i in range(n)]


def execute_replicates(cfg: ScenarioConfig, n: int) -> Iterator[PairResult]:
    """Paired executions over ``seed_sequence(cfg, n)``, one at a time (lazily, so only one pair is held in memory)."""
    for seed in seed_sequence(cfg, n):
        c = cfg.model_copy(update={"seed": seed})
        world = make_world(c)
        fc = run_forecast(c, world)
        b, u = simulate(c, world, fc, "baseline"), simulate(c, world, fc, "urjasetu")
        yield PairResult(cfg=c, world=world, fc=fc, base=b, urja=u)
