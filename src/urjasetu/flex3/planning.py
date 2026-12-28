"""flex-3.0 alert planning from forecasts only (SIMULATED; identical for every arm that uses the same plan).

* ``plan3(..., "broad")`` reproduces the frozen v2 ``plan_events`` (system trigger OR local DT trigger), with each
  DT's own rating. With one rating on every DT it returns exactly what v2 returns (tested).
* ``plan3(..., "local")`` is the targeted plan: the local DT trigger only, with the Phase 3 POLICY trigger values.
  A statewide renewable-gap forecast never triggers a targeted alert, so no DT is assumed overloaded because the state
  is short of supply.

Both use the same day-ahead DT-load forecast draw as v2 (stream ``advisory-v2/dt-forecast``): exogenous household
demand x a day-level log-normal error; it does not see battery charging. The forecasts are SYNTHETIC.

``restart_guidance`` derives, for load-specific advice, when each acting home is advised to restart its deferred
loads: the first block at or after the window end whose forecast DT loading is below ``restart_loading``, plus a
per-home stagger. Its draws come from a new stream (``advisory-v3/restart``), so every v2 draw is unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from ..flex.config import BLOCKS_PER_DAY
from ..flex.context import _stream
from ..flex.world import World
from ..flex2.events import EventPlan, _span, dt_exogenous_kw
from .config import Flex3Scenario

PlanMode = Literal["broad", "local"]


def plan3(sc3: Flex3Scenario, world: World, mode: PlanMode) -> EventPlan:
    if mode not in ("broad", "local"):
        raise ValueError(f"unknown plan mode {mode!r}")
    sc = sc3.base
    cfg, ctx, fd = sc.advisory, world.ctx, sc.feeder
    S, n_dt = world.season_days, fd.n_transformers
    rating = sc3.ratings_kw()
    first = int(np.ceil(cfg.window_start_hour * 4))
    late = np.arange(BLOCKS_PER_DAY) >= first
    fcm = ctx.fc_margin
    invalid = ~np.isfinite(fcm).all(axis=1)
    sys_window = np.full((S, 2), -1, dtype=np.int64)
    if mode == "broad":
        deficit_f = np.where(np.isfinite(fcm), -fcm, 0.0)
        trig = sc.context.curtail_trigger_pu
        sys_day = np.asarray(((deficit_f > cfg.system_trigger_ratio * trig) & late[None, :]).any(axis=1) & ~invalid)
        sys_risk = (deficit_f > cfg.window_trigger_ratio * trig) & late[None, :] & sys_day[:, None]
        for d in range(S):
            sys_window[d] = _span(sys_risk[d], deficit_f[d], first, cfg.window_lead_pad_blocks, cfg.max_window_blocks)
    sys_event = sys_window[:, 0] >= 0

    rng = _stream(sc.seed, "advisory-v2", "dt-forecast")
    err = np.exp(rng.normal(0.0, cfg.dt_forecast_sd, (S, n_dt)) - 0.5 * cfg.dt_forecast_sd ** 2)
    fc_load = dt_exogenous_kw(world, n_dt) * err[:, :, None] / rating[None, :, None]
    dt_invalid = np.asarray(~np.isfinite(fc_load).all(axis=2) | (rating <= 0)[None, :], dtype=bool)
    loc_window = np.full((S, n_dt, 2), -1, dtype=np.int64)
    if mode == "broad":
        use_local, trig_l, win_l = cfg.local_trigger, cfg.local_trigger_loading, cfg.local_window_loading
    else:
        use_local = True
        trig_l, win_l = sc3.policy.targeted_trigger_loading, sc3.policy.targeted_window_loading
    if use_local:
        fl0 = np.nan_to_num(fc_load, nan=0.0)
        loc_day = np.asarray(((fl0 > trig_l) & late[None, None, :]).any(axis=2), dtype=bool)
        loc_risk = (fl0 > win_l) & late[None, None, :] & loc_day[:, :, None]
        for d in range(S):
            for k in range(n_dt):
                if not dt_invalid[d, k]:
                    loc_window[d, k] = _span(loc_risk[d, k], fc_load[d, k], first, cfg.window_lead_pad_blocks,
                                             cfg.max_window_blocks)
    loc_event = loc_window[:, :, 0] >= 0

    win = np.full((S, n_dt, 2), -1, dtype=np.int64)
    for d in range(S):
        for k in range(n_dt):
            spans = [w for w in (sys_window[d], loc_window[d, k]) if w[0] >= 0]
            if spans:
                s, e = min(w[0] for w in spans), max(w[1] for w in spans)
                if e - s > cfg.max_window_blocks:  # as v2: a capped union keeps the later (peak) part
                    s = e - cfg.max_window_blocks
                win[d, k] = (s, e)
    return EventPlan(sys_event=sys_event, sys_window=sys_window, loc_event=loc_event, loc_window=loc_window, win=win,
                     data_invalid=invalid, dt_data_invalid=dt_invalid, fc_dt_loading=fc_load,
                     send_block=cfg.send_block)


@dataclass(frozen=True)
class RestartGuidance:
    restart_block: np.ndarray  # (S, n_dt) advised restart block on the DT-day (96 = midnight), -1 if no window
    home_restart_t: np.ndarray  # (S, H) absolute block of each home's advised restart, -1 if its DT has no window
    follow: np.ndarray         # (S, H) bool: an acting home that waits for its advised restart (exogenous draw)


def restart_guidance(sc3: Flex3Scenario, world: World, plan: EventPlan) -> RestartGuidance:
    pol, asm = sc3.policy, sc3.assumptions
    fl = world.fleet
    S, n_dt = plan.win.shape[0], plan.win.shape[1]
    rb = np.full((S, n_dt), -1, dtype=np.int64)
    for d in range(S):
        for k in range(n_dt):
            ws, we = (int(x) for x in plan.win[d, k])
            if ws < 0:
                continue
            below = np.flatnonzero(np.nan_to_num(plan.fc_dt_loading[d, k, we:], nan=np.inf) < pol.restart_loading)
            rb[d, k] = we + int(below[0]) if below.size else BLOCKS_PER_DAY
    g = _stream(sc3.seed, "advisory-v3", "restart")
    u_follow = g.random((S, fl.n))
    u_stagger = g.random((S, fl.n))
    offset = np.floor(u_stagger * pol.restart_stagger_blocks).astype(np.int64)
    home_rb = rb[:, fl.dt]
    day0 = (np.arange(S, dtype=np.int64) * BLOCKS_PER_DAY)[:, None]
    home_t = np.where(home_rb >= 0, day0 + home_rb + offset, -1)
    return RestartGuidance(restart_block=rb, home_restart_t=home_t, follow=u_follow < asm.restart_follow_prob)
