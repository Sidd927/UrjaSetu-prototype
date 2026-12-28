"""flex-3.0: 15-minute simulation of one arm on one world (SIMULATION; SYNTHETIC inputs; nothing real is touched).

A pruned copy of the frozen v2 ``simulate2``. It has no coordinated-charging arm (F) and no quota rule. It adds
exactly four things, each off in the baseline:

1. **each DT's own rating** in the protection rule (``Flex3Scenario.ratings_kw``);
2. **load-specific advice** (``broad_specific``, ``targeted_specific``): a larger share of the cut energy returns
   (``specific_return_share``, deferred tasks still get done), and acting homes that follow the advice
   (``restart_follow_prob``) start returning it at their advised, staggered restart time rather than at once;
3. **operator support**: an overload trip on an alerted DT-day, at or after the alert time, stays out
   ``operator_restore_blocks`` instead of ``trip_restore_blocks`` (a pre-positioned crew; operational ASSUMPTION);
4. an energy bridge that closes: curtailed = returned + forgone + still pending at the end of the season.

Per block, in order (as v2): household demand with curtailment and the return queue; DT availability from faults and
earlier trips; prospective DT load with cold-load pickup and inverter recharge; the exogenous shedding schedule
(identical in every arm); overload protection from simulated loading only; battery physics and accounting.
With one rating on every DT, the baseline and the ``broad`` arm reproduce v2's baseline and arm A exactly (tested).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..flex.config import BLOCKS_PER_DAY, DT_H
from ..flex.policy import taper
from ..flex.world import World
from ..flex2.engine import CAUSE_FAULT, CAUSE_ON, CAUSE_SHED, CAUSE_TRIP, ArmResult2, _cold_load
from ..flex2.events import EventPlan
from ..flex2.household import FRIDGE_KW_BY_SEGMENT, Behaviour, Funnel
from .config import ARMS3, HOUSEHOLD_ARMS, SPECIFIC_ARMS, Flex3Scenario
from .planning import RestartGuidance


def simulate3(sc3: Flex3Scenario, world: World, beh: Behaviour, plan: EventPlan, funnel: Funnel,
              sched: np.ndarray | None, arm: str, guide: RestartGuidance) -> ArmResult2:
    if arm not in ARMS3:
        raise ValueError(f"unknown flex-3.0 arm {arm!r}")
    sc = sc3.base
    fl, ctx, fd, adv = world.fleet, world.ctx, sc.feeder, sc.advisory
    asm = sc3.assumptions
    S, H, n_dt = world.season_days, fl.n, fd.n_transformers
    T = S * BLOCKS_PER_DAY
    rating = sc3.ratings_kw()
    onehot = np.eye(n_dt)[fl.dt]
    inv = fl.has_inverter
    emax = fl.capacity_kwh
    emin = fl.cutoff * emax
    safe_emax = np.maximum(emax, 1e-12)
    fridge = FRIDGE_KW_BY_SEGMENT[fl.segment]
    W = ctx.gap_window

    curtails = arm in HOUSEHOLD_ARMS
    specific = arm in SPECIFIC_ARMS
    operator = arm == "operator_support"
    share = asm.specific_return_share if specific else adv.rebound_share
    restore = np.full((S, n_dt), fd.trip_restore_blocks, dtype=np.int64)
    if operator:
        restore = np.where(plan.loc_event, asm.operator_restore_blocks, restore)

    E = emax.copy()
    e0 = E.copy()
    stored_tot, dis_tot, served_tot = np.zeros(H), np.zeros(H), np.zeros(H)
    crit_kwh, crit_kwh_rg, unserved = np.zeros(H), np.zeros(H), np.zeros(H)
    cur_kwh, rb_kwh, cf_out = np.zeros(H), np.zeros(H), np.zeros(H)
    forgone_kwh, ret_advised_kwh = np.zeros(H), np.zeros(H)
    crit_flag = np.zeros((T, H), dtype=bool)
    soc_rec = np.zeros((T, H), dtype=np.float32)
    dt_mains_rec = np.zeros((T, n_dt), dtype=bool)
    dt_cause_rec = np.zeros((T, n_dt), dtype=np.int8)
    dt_sched_rec = np.zeros((T, n_dt), dtype=bool)
    dt_load_rec, dt_prosp_rec = np.zeros((T, n_dt)), np.zeros((T, n_dt))
    chg_rec, group_rec = np.zeros(T), np.zeros(T)
    dem_exo_rec, dem_rec, cut_rec, rb_rec = np.zeros(T), np.zeros(T), np.zeros(T), np.zeros(T)
    win_exo, win_arm = 0.0, 0.0

    prev_mains = np.ones(n_dt, dtype=bool)
    out_run = np.zeros(n_dt, dtype=np.int64)
    since_restore = np.full(n_dt, 10**6, dtype=np.int64)
    trip_rem = np.zeros(n_dt, dtype=np.int64)
    sust = np.zeros(n_dt, dtype=np.int64)
    queue = np.zeros(H)                      # cut energy waiting to return (kWh)
    rb_rate = np.zeros(H)                    # kW
    rb_from = np.full(H, -1, dtype=np.int64)
    rb_until = np.full(H, -1, dtype=np.int64)
    rb_advised = np.zeros(H, dtype=bool)     # the scheduled return starts at an advised restart time
    trips: list[dict[str, int]] = []
    restorations: list[dict[str, Any]] = []
    win_h = plan.win[:, fl.dt, :]            # (S, H, 2)
    ones = np.ones(H)

    for d in range(S):
        c_on = funnel.curtail_act[d] if curtails else np.zeros(H, dtype=bool)
        c_s, c_e, c_f = funnel.cur_start[d], funnel.cur_end[d], funnel.cur_frac[d]
        ws, we = win_h[d, :, 0], win_h[d, :, 1]
        waits = c_on & guide.follow[d] & (guide.home_restart_t[d] >= 0) if specific else np.zeros(H, dtype=bool)
        for b in range(BLOCKS_PER_DAY):
            t = d * BLOCKS_PER_DAY + b
            P0 = world.total_kw[d, :, b]
            P = P0.copy()
            Pb = world.backed_kw[d, :, b].copy()
            crit = np.minimum(fl.critical_kw, P)
            # 1. curtailment (own message only) and the return queue; a return already scheduled lands first
            live_rb = (rb_from <= t) & (t < rb_until)
            rb = np.where(live_rb, rb_rate, 0.0)
            rb_adv = np.where(rb_advised, rb, 0.0)  # flagged before this block's updates
            cut = np.zeros(H)
            if curtails:
                act = c_on & (c_s <= b) & (b < c_e)
                if act.any():
                    curtailable = np.maximum(P - crit - fridge, 0.0)
                    cut = np.where(act, c_f * curtailable, 0.0)
                    P = P - cut
                    Pb = np.minimum(Pb, P)
                    queue += cut * DT_H * share
                    forgone_kwh += cut * DT_H * (1.0 - share)
                ending = c_on & (b == c_e - 1)
                if ending.any():  # merge any return still pending, then release over the next rebound_blocks
                    left = np.where(rb_until > t + 1, rb_rate * DT_H * (rb_until - np.maximum(rb_from, t + 1)), 0.0)
                    tot = queue + left
                    start = np.where(waits, np.maximum(guide.home_restart_t[d], t + 1), t + 1)
                    rb_rate = np.where(ending, tot / (adv.rebound_blocks * DT_H), rb_rate)
                    rb_from = np.where(ending, start, rb_from)
                    rb_until = np.where(ending, start + adv.rebound_blocks, rb_until)
                    rb_advised = np.where(ending, waits, rb_advised)
                    queue = np.where(ending, 0.0, queue)
            P = P + rb
            in_win = (ws <= b) & (b < we)
            if in_win.any():
                win_exo += float(P0[in_win].sum()) * DT_H
                win_arm += float(P[in_win].sum()) * DT_H
            cf_active = beh.habit_cf
            soc = np.where(inv, E / safe_emax, 0.0)

            # 2. availability from faults and earlier trips
            fault_now = world.fault[d, :, b]
            out_fault = fault_now | (trip_rem > 0)
            cand_restore = ~out_fault & ~prev_mains & (out_run >= 2)

            # 3. uncontrolled inverter charging (flex-3.0 has no charge control)
            need = inv & (emax - 1e-9 > E)
            p_chg = fl.charger_kw * taper(soc) * ones * need
            room = np.maximum(emax - E, 0.0)
            p_chg = np.where(p_chg * fl.eta_chg * DT_H > room, room / (fl.eta_chg * DT_H), p_chg)

            # 4. prospective DT loads with cold-load pickup
            cl = _cold_load(np.where(cand_restore, 0, since_restore + 1), fd.cold_load_factor, fd.cold_load_blocks)
            p_float = np.where(inv & (soc >= 0.999), fl.float_kw, 0.0)
            hh_kw = P * cl[fl.dt]
            prosp = onehot.T @ (hh_kw + p_chg + p_float) + world.nonres_kw[b]
            dt_prosp_rec[t] = prosp

            # 5. exogenous utility shedding (fixed roster or DCL slots; identical in every arm), or none
            shed = np.zeros(n_dt, dtype=bool)
            if sched is not None:
                dt_sched_rec[t] = sched[d, :, b] & ~fault_now
                shed = sched[d, :, b] & ~out_fault

            # 6. overload protection on energised, unshed DTs (simulated loading only, each DT's own rating)
            trip_now = np.zeros(n_dt, dtype=bool)
            for k in range(n_dt):
                if out_fault[k] or shed[k]:
                    sust[k] = 0
                    continue
                loading = prosp[k] / rating[k]
                sust[k] = sust[k] + 1 if loading > fd.sustained_overload_ratio else 0
                if loading > fd.overload_trip_ratio or sust[k] >= fd.sustained_overload_blocks:
                    trip_now[k] = True
                    sust[k] = 0
                    trips.append({"t": t, "day": d, "block": b, "dt": k, "loading_pct": round(loading * 100, 1),
                                  "after_restoration": int(cand_restore[k] or since_restore[k] < 4)})
            trip_rem = np.maximum(trip_rem - 1, 0)
            out_for = np.where(b >= plan.send_block, restore[d], fd.trip_restore_blocks)
            trip_rem = np.where(trip_now, out_for - 1, trip_rem)
            mains_dt = ~(out_fault | shed | trip_now)
            cause = np.where(fault_now, CAUSE_FAULT, np.where(out_fault | trip_now, CAUSE_TRIP,
                                                              np.where(shed, CAUSE_SHED, CAUSE_ON)))
            for k in np.flatnonzero(mains_dt & cand_restore).tolist():
                restorations.append({"t": t, "dt": int(k), "out_blocks": int(out_run[k]),
                                     "load_kw": round(float(prosp[k]), 3)})
            mains = mains_dt[fl.dt]

            # 7. battery physics and accounting
            serve = inv & ~mains
            cf_now = serve & cf_active
            bat_load = np.where(cf_now, crit, np.maximum(Pb, crit))
            need_dc = np.where(serve, bat_load * DT_H / fl.eta_inv, 0.0)
            avail = np.maximum(E - emin, 0.0)
            frac_s = np.where(need_dc > 1e-12, np.minimum(1.0, avail / np.maximum(need_dc, 1e-12)), 1.0)
            dis = need_dc * frac_s
            p_chg_eff = np.where(mains, p_chg, 0.0)
            p_float_eff = np.where(mains, p_float, 0.0)
            st = p_chg_eff * fl.eta_chg * DT_H
            E = np.minimum(E - dis + st, emax)
            stored_tot += st
            dis_tot += dis
            served_tot += np.where(serve, bat_load * DT_H * frac_s, 0.0)
            crit_un = np.where(mains, 0.0, np.where(serve, crit * DT_H * (1.0 - frac_s), crit * DT_H))
            crit_flag[t] = crit_un > 1e-9
            crit_kwh += crit_un
            if W[d, b]:
                crit_kwh_rg += crit_un
            unserved += np.where(mains, 0.0, np.maximum(P * DT_H - np.where(serve, bat_load * DT_H * frac_s, 0.0),
                                                        0.0))
            cf_out += cf_now
            cur_kwh += cut * DT_H
            rb_kwh += rb * DT_H
            ret_advised_kwh += rb_adv * DT_H
            soc_rec[t] = np.where(inv, E / safe_emax, 0.0)
            dt_mains_rec[t] = mains_dt
            dt_cause_rec[t] = cause
            on_imp = np.where(mains, hh_kw + p_chg_eff + p_float_eff, 0.0)
            dt_load_rec[t] = np.where(mains_dt, onehot.T @ on_imp + world.nonres_kw[b], 0.0)
            chg_rec[t] = float(p_chg_eff.sum())
            group_rec[t] = float(dt_load_rec[t].sum())
            dem_exo_rec[t], dem_rec[t] = float(P0.sum()), float(P.sum())
            cut_rec[t], rb_rec[t] = float(cut.sum()), float(rb.sum())

            since_restore = np.where(mains_dt, np.where(cand_restore, 0, since_restore + 1), 10**6)
            out_run = np.where(mains_dt, 0, out_run + 1)
            prev_mains = mains_dt

    pending = queue + np.where(rb_until > T, rb_rate * DT_H * (rb_until - np.maximum(rb_from, T)), 0.0)
    counters: dict[str, Any] = {
        "deferred_home_blocks": 0, "gate_vetoes": {}, "gate_approved": {}, "planner": {}, "trips": len(trips),
        "restorations": len(restorations), "rebound_queue_left_kwh": float(queue.sum()),
        "charge_control_commands": 0, "device_control_users": 0,
        "return_share": float(share) if curtails else 0.0,
        "forgone_kwh": float(forgone_kwh.sum()), "pending_kwh": float(pending.sum()),
        "returned_at_advised_time_kwh": float(ret_advised_kwh.sum()),
        "operator_fast_restore_dt_days": int(plan.loc_event.sum()) if operator else 0,
    }
    return ArmResult2(arm=arm, crit_flag=crit_flag, crit_kwh=crit_kwh, crit_kwh_rg=crit_kwh_rg,
                      dt_mains=dt_mains_rec, dt_cause=dt_cause_rec, dt_sched_off=dt_sched_rec,
                      dt_load_kw=dt_load_rec, dt_prosp_kw=dt_prosp_rec, charge_kw=chg_rec, group_kw=group_rec,
                      demand_exo_kw=dem_exo_rec, demand_kw=dem_rec, curtailed_kw=cut_rec, rebound_kw=rb_rec,
                      win_exo_kwh=win_exo, win_kwh=win_arm, soc=soc_rec, e0=e0, e_end=E.copy(),
                      stored_kwh=stored_tot, discharged_kwh=dis_tot, battery_served_kwh=served_tot,
                      unserved_kwh=unserved, curtailed_kwh=cur_kwh, rebound_kwh=rb_kwh, cf_blocks_outage=cf_out,
                      min_soc_margin=None, counters=counters, trips=trips, restorations=restorations)
