"""Advisory event planning from *forecasts only* (identical for every arm) and forecast-skill evaluation.

Two separate triggers, so a statewide renewable-gap signal is never taken to mean that a particular DT is overloaded:

* **system trigger** - a day is selected when the day-ahead system forecast (v1 context) shows a deficit above
  ``system_trigger_ratio`` x the curtailment trigger after ``window_start_hour`` (a budget: the most severe forecast
  days); the window spans the blocks whose forecast deficit exceeds ``window_trigger_ratio`` x the trigger (capped);
* **local trigger** - a DT-day is selected when a day-ahead DT-load forecast (exogenous household demand x a day-level
  log-normal error; it does not see battery charging) exceeds ``local_trigger_loading`` x rating after
  ``window_start_hour``; the window spans the blocks forecast above ``local_window_loading`` x rating.

Missing or non-finite forecast inputs fail safe: no advice is issued for that day (or DT) and the day is flagged.
The forecasts are SYNTHETIC (truth plus an assumed error); their skill below is model-internal, not a field result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from ..flex.config import BLOCKS_PER_DAY
from ..flex.context import _stream
from ..flex.world import World
from .config import Flex2Scenario


@dataclass(frozen=True)
class EventPlan:
    sys_event: np.ndarray      # (S,) bool
    sys_window: np.ndarray     # (S, 2) int [start, end) or -1
    loc_event: np.ndarray      # (S, n_dt) bool
    loc_window: np.ndarray     # (S, n_dt, 2)
    win: np.ndarray            # (S, n_dt, 2) union span per DT, -1 if no event
    data_invalid: np.ndarray   # (S,) bool: system forecast unusable -> no advice that day
    dt_data_invalid: np.ndarray  # (S, n_dt) bool
    fc_dt_loading: np.ndarray  # (S, n_dt, 96) forecast DT loading (x rating)
    send_block: int

    @property
    def event(self) -> np.ndarray:
        """(S, n_dt) bool: some advice window on this DT and day."""
        return self.win[:, :, 0] >= 0


def _span(mask: np.ndarray, score: np.ndarray, first: int, pad: int, max_len: int) -> tuple[int, int]:
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return (-1, -1)
    s, e = max(int(idx[0]) - pad, first), int(idx[-1]) + 1
    if e - s > max_len:
        c = int(np.argmax(np.where(mask, score, -np.inf)))
        s = int(np.clip(c - max_len // 2, first, BLOCKS_PER_DAY - max_len))
        e = s + max_len
    return (s, e)


def dt_exogenous_kw(world: World, n_dt: int) -> np.ndarray:
    """(S, n_dt, 96) household demand without charging + non-residential load per DT (exogenous, every arm)."""
    fl = world.fleet
    out = np.zeros((world.season_days, n_dt, BLOCKS_PER_DAY))
    for k in range(n_dt):
        out[:, k, :] = world.total_kw[:, fl.dt == k, :].sum(axis=1) + world.nonres_kw[None, :]
    return out


def plan_events(sc: Flex2Scenario, world: World, fc_margin: np.ndarray | None = None) -> EventPlan:
    cfg, ctx, fd = sc.advisory, world.ctx, sc.feeder
    S, n_dt = world.season_days, fd.n_transformers
    rating = fd.transformer_rating_kva * fd.power_factor
    first = int(np.ceil(cfg.window_start_hour * 4))
    late = np.arange(BLOCKS_PER_DAY) >= first
    fcm = ctx.fc_margin if fc_margin is None else fc_margin
    invalid = ~np.isfinite(fcm).all(axis=1)
    deficit_f = np.where(np.isfinite(fcm), -fcm, 0.0)
    trig = sc.context.curtail_trigger_pu
    sys_day = np.asarray(((deficit_f > cfg.system_trigger_ratio * trig) & late[None, :]).any(axis=1) & ~invalid)
    sys_risk = (deficit_f > cfg.window_trigger_ratio * trig) & late[None, :] & sys_day[:, None]
    sys_window = np.full((S, 2), -1, dtype=np.int64)
    for d in range(S):
        sys_window[d] = _span(sys_risk[d], deficit_f[d], first, cfg.window_lead_pad_blocks, cfg.max_window_blocks)
    sys_event = sys_window[:, 0] >= 0

    rng = _stream(sc.seed, "advisory-v2", "dt-forecast")
    err = np.exp(rng.normal(0.0, cfg.dt_forecast_sd, (S, n_dt)) - 0.5 * cfg.dt_forecast_sd ** 2)
    fc_load = dt_exogenous_kw(world, n_dt) * err[:, :, None] / rating
    dt_invalid = np.asarray(~np.isfinite(fc_load).all(axis=2) | (rating <= 0), dtype=bool)
    loc_window = np.full((S, n_dt, 2), -1, dtype=np.int64)
    if cfg.local_trigger:
        fl0 = np.nan_to_num(fc_load, nan=0.0)
        loc_day = np.asarray(((fl0 > cfg.local_trigger_loading) & late[None, None, :]).any(axis=2), dtype=bool)
        loc_risk = (fl0 > cfg.local_window_loading) & late[None, None, :] & loc_day[:, :, None]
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
                if e - s > cfg.max_window_blocks:  # union of two spans is capped, keeping the later (peak) part
                    s = e - cfg.max_window_blocks
                win[d, k] = (s, e)
    # A gateway outage does not change the plan; it is applied in the funnel (nothing is sent that day).
    return EventPlan(sys_event=sys_event, sys_window=sys_window, loc_event=loc_event, loc_window=loc_window, win=win,
                     data_invalid=invalid, dt_data_invalid=dt_invalid, fc_dt_loading=fc_load,
                     send_block=cfg.send_block)


def forecast_skill(sc: Flex2Scenario, world: World, plan: EventPlan, base_trips: list[dict[str, int]]
                   ) -> dict[str, Any]:
    """Model-internal skill, judged against what then happened in the *baseline* run.

    * stress-day classifier: forecast deficit after window_start_hour > 1.0 x curtail trigger, versus an actual stress
      day (SLDC curtailment in some block after window_start_hour); lead = first actual stress block - send block;
    * advisory targeting: the budgeted system advisories (``system_trigger_ratio``) - stress days covered and the share
      of the month's evening curtailed energy that falls on advisory days;
    * local: DT-targeted alerts versus baseline protection trips after window_start_hour on that DT-day;
    * margin error: forecast minus actual (supply - demand)/demand after window_start_hour (unclipped).
    """
    cfg, ctx = sc.advisory, world.ctx
    S, n_dt = world.season_days, sc.feeder.n_transformers
    first = int(np.ceil(cfg.window_start_hour * 4))
    blocks = np.arange(BLOCKS_PER_DAY)
    act_blocks = ctx.curtail[:, first:] > 0
    actual = np.asarray(act_blocks.any(axis=1), dtype=bool)
    fcm = np.where(np.isfinite(ctx.fc_margin), ctx.fc_margin, 0.0)
    cls = np.asarray(((-fcm[:, first:]) > sc.context.curtail_trigger_pu).any(axis=1) & ~plan.data_invalid, dtype=bool)
    hits, misses, fas = int((cls & actual).sum()), int((~cls & actual).sum()), int((cls & ~actual).sum())
    leads = [((first + int(np.argmax(act_blocks[d]))) - plan.send_block) / 4.0 for d in range(S) if cls[d] and actual[d]]
    adv = plan.sys_event
    cur_e = (ctx.curtail * ctx.demand)[:, first:].sum(axis=1)
    in_window = [bool(((ctx.curtail[d] > 0) & (blocks >= plan.sys_window[d, 0]) & (blocks < plan.sys_window[d, 1])).any())
                 for d in range(S) if adv[d] and actual[d]]
    actual_margin = (ctx.firm + ctx.solar + ctx.wind - ctx.demand) / ctx.demand
    err = (fcm - actual_margin)[:, first:]
    trip_dd = np.zeros((S, n_dt), dtype=bool)
    for t in base_trips:
        if t["block"] >= first:
            trip_dd[t["day"], t["dt"]] = True
    lf = plan.loc_event
    l_h, l_m, l_f = int((lf & trip_dd).sum()), int((~lf & trip_dd).sum()), int((lf & ~trip_dd).sum())

    def rate(a: int, b: int) -> float | None:
        return a / (a + b) if a + b > 0 else None

    return {
        "system": {"classifier_days": int(cls.sum()), "actual_stress_days": int(actual.sum()), "hits": hits,
                   "misses": misses, "false_alarms": fas, "pod": rate(hits, misses), "far": rate(fas, hits),
                   "csi": hits / (hits + misses + fas) if hits + misses + fas else None,
                   "lead_hours_median": float(np.median(leads)) if leads else None,
                   "lead_hours_min": float(np.min(leads)) if leads else None,
                   "margin_forecast_bias_pu": float(err.mean()), "margin_forecast_mae_pu": float(np.abs(err).mean()),
                   "invalid_forecast_days": int(plan.data_invalid.sum())},
        "advisory_targeting": {"advisory_days": int(adv.sum()), "stress_days_covered": int((adv & actual).sum()),
                               "advisory_days_without_stress": int((adv & ~actual).sum()),
                               "curtailed_energy_share_on_advisory_days": float(cur_e[adv].sum() / cur_e.sum())
                               if cur_e.sum() > 0 else None,
                               "stress_inside_window_share": float(np.mean(in_window)) if in_window else None},
        "local": {"alert_dt_days": int(lf.sum()), "trip_dt_days": int(trip_dd.sum()), "hits": l_h, "misses": l_m,
                  "false_alarms": l_f, "pod": rate(l_h, l_m), "far": rate(l_f, l_h)},
        "note": "SYNTHETIC forecasts (truth x assumed error); model-internal skill only",
    }
