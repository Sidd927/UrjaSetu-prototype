"""One day without an operator: forecast at 16:00, plan, check, run. Used for the demo's history and the experiments."""

from __future__ import annotations

import numpy as np

from .config import DispatchPolicy
from .dispatch import Plan, make_plan
from .forecast import Forecaster, Requirement, recharge_windows, requirement
from .telemetry import snapshot
from .twin import DayResult, FleetState, run_day, state_at
from .world import World

NOW_BLOCK = 64  # 16:00


def autopilot_day(
    world: World,
    fc: Forecaster,
    st: FleetState,
    day: int,
    policy: DispatchPolicy,
    *,
    shedding: bool = False,
    rng: np.random.Generator | None = None,
) -> tuple[DayResult, FleetState, Plan | None, Requirement]:
    """Plan and run one day without an operator, then let the forecaster read that day's meters."""
    f = fc.day(day)
    need = requirement(f, world, quantile=policy.requirement_quantile, policy=policy)
    if policy.rule == "none" or need.window is None:
        res, nxt = run_day(world, st, day, [], shedding=shedding)
        fc.observe(day, res.dt_load, res.dt_out)
        return res, nxt, None, need
    if not policy.use_forecast_window:
        a, b = policy.fixed_start_block, policy.fixed_start_block + policy.fixed_blocks
        flat = np.zeros(96)
        flat[a:b] = max(float(need.total.max()), policy.min_need_kw)
        need = Requirement(flat, need.gap, np.zeros_like(need.by_dt), (a, b), need.drivers)
    plan = make_plan(
        snapshot(world, state_at(world, st, day, NOW_BLOCK, shedding), day, NOW_BLOCK),
        need,
        world.cfg.safety,
        policy,
        now_block=NOW_BLOCK,
        rng=rng,
        dt_load=f["dt_p50"],
        rating_kw=world.cfg.scenario.rating_kw,
    )
    res, nxt = run_day(
        world,
        st,
        day,
        plan.slots,
        manage_recharge=policy.rebound_aware,
        recharge_ok=recharge_windows(f, world, policy),
        shedding=shedding,
    )
    fc.observe(day, res.dt_load, res.dt_out)
    return res, nxt, plan, need
