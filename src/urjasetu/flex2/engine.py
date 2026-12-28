"""flex-2.0: 15-minute simulation of one arm on one world (SIMULATION; SYNTHETIC inputs; nothing real is touched).

Per block, in order:

1. household demand: exogenous load; arm A/C homes that *acted on their own delivered, understood message* cut a
   share of their curtailable load (load above critical + refrigeration) inside their window; curtailed energy feeds
   an explicit per-home rebound queue that returns after the action ends (reported as rebound, never as shifting);
2. DT availability from exogenous faults and earlier overload trips;
3. (arm F only, gated research comparator) v1 stagger holds and solar-window deferral through the v1 safety gate;
4. prospective DT loads with cold-load pickup after an outage;
5. utility shedding by regime: fixed roster / DCL slots from a precomputed exogenous schedule (identical in every
   arm), quota credit by the v1 rule (HYPOTHETICAL), or none;
6. overload protection trips from simulated loading only (> 150% at once, or > 125% for 4 blocks);
7. battery physics: on an outage the inverter serves the backed load, or only the critical load for homes practising
   critical-load-first (pre-existing habit, or arm B/C after their own message); energy accounting.

The baseline and forecast-only arms run exactly this code with no message; nothing in them is weakened.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..flex.config import BLOCKS_PER_DAY, DT_H
from ..flex.context import LABEL_GAP_RISK, LABEL_NEUTRAL, LABEL_SOLAR
from ..flex.policy import (
    GateInputs,
    PlannerCounters,
    SafetyGate,
    max_deferral_blocks,
    next_solar_wait,
    readiness_targets,
    taper,
)
from ..flex.world import World
from .config import BACKUP_ARMS, CURTAIL_ARMS, Flex2Scenario
from .events import EventPlan
from .household import FRIDGE_KW_BY_SEGMENT, Behaviour, Funnel
from .regimes import MIN_SHED_BLOCKS

CAUSE_ON, CAUSE_FAULT, CAUSE_TRIP, CAUSE_SHED = 0, 1, 2, 3
CAUSE_NAMES = {CAUSE_ON: "energised", CAUSE_FAULT: "fault", CAUSE_TRIP: "overload trip", CAUSE_SHED: "utility shedding"}


@dataclass
class ArmResult2:
    arm: str
    crit_flag: np.ndarray         # (T, H) bool: some critical load unserved in the block
    crit_kwh: np.ndarray          # (H,) critical energy unserved, whole season
    crit_kwh_rg: np.ndarray       # (H,) inside the renewable-gap window W
    dt_mains: np.ndarray          # (T, n_dt) bool
    dt_cause: np.ndarray          # (T, n_dt) int8
    dt_sched_off: np.ndarray      # (T, n_dt) bool: scheduled shed block on a fault-free DT (fixed regimes)
    dt_load_kw: np.ndarray        # (T, n_dt) energised load (0 when out)
    dt_prosp_kw: np.ndarray       # (T, n_dt) prospective load before shedding / trips
    charge_kw: np.ndarray         # (T,)
    group_kw: np.ndarray          # (T,)
    demand_exo_kw: np.ndarray     # (T,) household demand before any action (identical in every arm)
    demand_kw: np.ndarray         # (T,) household demand after curtailment and rebound
    curtailed_kw: np.ndarray      # (T,)
    rebound_kw: np.ndarray        # (T,)
    win_exo_kwh: float            # household demand inside advisory windows, before action
    win_kwh: float                # ... after action (and any rebound landing inside a window)
    soc: np.ndarray               # (T, H) float32
    e0: np.ndarray
    e_end: np.ndarray
    stored_kwh: np.ndarray
    discharged_kwh: np.ndarray
    battery_served_kwh: np.ndarray  # (H,) AC energy delivered by the battery to loads
    unserved_kwh: np.ndarray
    curtailed_kwh: np.ndarray     # (H,)
    rebound_kwh: np.ndarray       # (H,)
    cf_blocks_outage: np.ndarray  # (H,) outage blocks served in critical-load-first mode
    min_soc_margin: float | None
    counters: dict[str, Any] = field(default_factory=dict)
    trips: list[dict[str, int]] = field(default_factory=list)
    restorations: list[dict[str, Any]] = field(default_factory=list)


def _cold_load(since: np.ndarray, factor: float, blocks: int) -> np.ndarray:
    m = np.ones(since.shape)
    live = since < blocks
    m[live] = 1.0 + (factor - 1.0) * (1.0 - since[live] / blocks)
    return m


def simulate2(sc: Flex2Scenario, world: World, beh: Behaviour, plan: EventPlan, funnel: Funnel,
              sched: np.ndarray | None, arm: str) -> ArmResult2:
    fl, ctx, pol, fd, adv = world.fleet, world.ctx, sc.policy, sc.feeder, sc.advisory
    mode = sc.regime.mode
    S, H, n_dt = world.season_days, fl.n, fd.n_transformers
    T = S * BLOCKS_PER_DAY
    rating = fd.transformer_rating_kva * fd.power_factor
    onehot = np.eye(n_dt)[fl.dt]
    inv = fl.has_inverter
    emax = fl.capacity_kwh
    emin = fl.cutoff * emax
    safe_emax = np.maximum(emax, 1e-12)
    sigma = sc.fleet.soc_sigma
    fridge = FRIDGE_KW_BY_SEGMENT[fl.segment]
    W = ctx.gap_window

    controls = arm == "coordinated"
    curtails, backs = arm in CURTAIL_ARMS, arm in BACKUP_ARMS
    ready = readiness_targets(fl.nominal_kwh, fl.cutoff, fl.eta_inv, inv, world.backed_night_p90_kw, pol)
    wait = next_solar_wait(ctx)
    max_blk = max_deferral_blocks(pol)
    gate = SafetyGate(pol=pol, soc_sigma=sigma)
    pc = PlannerCounters()
    delay_st = 1 + np.floor(world.u_stagger * pol.stagger_max_blocks).astype(np.int64)  # (S, H), v1 stagger draws

    E = emax.copy()
    e0 = E.copy()
    stored_tot, dis_tot, served_tot = np.zeros(H), np.zeros(H), np.zeros(H)
    crit_kwh, crit_kwh_rg, unserved = np.zeros(H), np.zeros(H), np.zeros(H)
    cur_kwh, rb_kwh, cf_out = np.zeros(H), np.zeros(H), np.zeros(H)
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
    shed_until = np.full(n_dt, -1, dtype=np.int64)
    last_shed = np.full(n_dt, -(10**6), dtype=np.int64)
    cum_target, cum_done = 0.0, 0
    hold_until = np.full(H, -1, dtype=np.int64)
    ramp_until = np.full(H, -1, dtype=np.int64)
    defer_since = np.full(H, -1, dtype=np.int64)
    queue = np.zeros(H)                      # curtailed energy waiting to rebound (kWh)
    rb_rate = np.zeros(H)                    # kW
    rb_from = np.full(H, -1, dtype=np.int64)
    rb_until = np.full(H, -1, dtype=np.int64)
    min_margin = np.inf
    trips: list[dict[str, int]] = []
    restorations: list[dict[str, Any]] = []
    n_deferred_blocks = 0
    controlled_any = np.zeros(H, dtype=bool)
    win_h = plan.win[:, fl.dt, :]            # (S, H, 2)

    for d in range(S):
        c_on = funnel.curtail_act[d] if curtails else np.zeros(H, dtype=bool)
        c_s, c_e, c_f = funnel.cur_start[d], funnel.cur_end[d], funnel.cur_frac[d]
        b_from = funnel.backup_from[d] if backs else np.full(H, BLOCKS_PER_DAY, dtype=np.int64)
        ws, we = win_h[d, :, 0], win_h[d, :, 1]
        for b in range(BLOCKS_PER_DAY):
            t = d * BLOCKS_PER_DAY + b
            P0 = world.total_kw[d, :, b]
            P = P0.copy()
            Pb = world.backed_kw[d, :, b].copy()
            crit = np.minimum(fl.critical_kw, P)
            # 1. curtailment (own message only) and rebound queue; rebound already scheduled lands first
            rb = np.where((rb_from <= t) & (t < rb_until), rb_rate, 0.0)
            cut = np.zeros(H)
            if curtails:
                act = c_on & (c_s <= b) & (b < c_e)
                if act.any():
                    curtailable = np.maximum(P - crit - fridge, 0.0)
                    cut = np.where(act, c_f * curtailable, 0.0)
                    P = P - cut
                    Pb = np.minimum(Pb, P)
                    queue += cut * DT_H * adv.rebound_share
                ending = c_on & (b == c_e - 1)
                if ending.any():  # merge any rebound still pending, then release over the next rebound_blocks
                    left = np.where(rb_until > t + 1, rb_rate * DT_H * (rb_until - np.maximum(rb_from, t + 1)), 0.0)
                    tot = queue + left
                    rb_rate = np.where(ending, tot / (adv.rebound_blocks * DT_H), rb_rate)
                    rb_from = np.where(ending, t + 1, rb_from)
                    rb_until = np.where(ending, t + 1 + adv.rebound_blocks, rb_until)
                    queue = np.where(ending, 0.0, queue)
            P = P + rb
            in_win = (ws <= b) & (b < we)
            if in_win.any():
                win_exo += float(P0[in_win].sum()) * DT_H
                win_arm += float(P[in_win].sum()) * DT_H
            cf_active = beh.habit_cf | (b >= b_from)
            soc = np.where(inv, E / safe_emax, 0.0)
            soc_rep = np.clip(soc + sigma * world.z_soc[d], 0.0, 1.0)
            soc_lcb = soc_rep - pol.confidence_z * sigma
            elapsed = np.where(defer_since >= 0, t - defer_since, 0)

            # 2. availability from faults and earlier trips
            fault_now = world.fault[d, :, b]
            out_fault = fault_now | (trip_rem > 0)
            cand_restore = ~out_fault & ~prev_mains & (out_run >= 2)

            # 3. gated coordinated charging (arm F only): v1 stagger + window deferral through the v1 safety gate
            need = inv & (emax - 1e-9 > E)
            deferred = np.zeros(H, dtype=bool)
            holding = hold_until > t
            label = int(ctx.label[d, b])
            plannable = np.zeros(H, dtype=bool)
            gin: GateInputs | None = None
            if controls:
                estop = pol.estop_day is not None and t >= pol.estop_day * BLOCKS_PER_DAY + pol.estop_block
                comms_down = (pol.comms_outage_day is not None and d == pol.comms_outage_day
                              and pol.comms_outage_blocks[0] <= b < pol.comms_outage_blocks[1])
                prog_active = not estop and not comms_down
                gin = GateInputs(enrolled=fl.enrolled, medical=fl.medical, comm_ok=world.comm_ok[d],
                                 stale=world.stale[d, :, b], override=world.override[d], soc_lcb=soc_lcb,
                                 deferred_blocks=elapsed, programme_active=prog_active, nominal_kwh=fl.nominal_kwh,
                                 cutoff=fl.cutoff, eta_inv=fl.eta_inv, has_inverter=inv,
                                 backed_night_p90_kw=world.backed_night_p90_kw)
                plannable = (fl.enrolled & ~fl.medical & world.comm_ok[d] & ~world.stale[d, :, b]
                             & ~world.override[d] & prog_active & (sigma <= pol.max_soc_sigma))
                if cand_restore.any():
                    on_k = cand_restore[fl.dt] & need & fl.enrolled & (hold_until < t)
                    pc.hold_candidates += int(on_k.sum())
                    prop = on_k & plannable & (soc_lcb >= pol.readiness_min_soc)
                    ok = gate.check("hold", prop, gin, floor=np.full(H, pol.readiness_min_soc))
                    hold_until[ok] = t + delay_st[d][ok]
                    ramp_until[ok] = t + delay_st[d][ok] + pol.stagger_ramp_blocks
                holding = hold_until > t
                if label != LABEL_SOLAR:
                    w = int(wait[t])
                    if label == LABEL_GAP_RISK or (pol.defer_in_neutral and label == LABEL_NEUTRAL and w <= max_blk):
                        cand = need & fl.enrolled & ~fl.medical & ~holding
                        pc.defer_candidates += int(cand.sum())
                        ctl = cand & plannable
                        pc.defer_excluded_control += int((cand & ~plannable).sum())
                        rdy = ctl & (soc_lcb >= ready)
                        pc.defer_excluded_readiness += int((ctl & ~rdy).sum())
                        lim = elapsed + (w if label == LABEL_NEUTRAL else 0) < max_blk
                        pc.defer_excluded_max += int((rdy & ~lim).sum())
                        deferred = gate.check("defer", rdy & lim, gin, max_blocks=max_blk)
            charge_ok = need & ~deferred & ~holding
            rate = np.where((ramp_until > t) & ~holding, pol.stagger_ramp_fraction, 1.0)
            p_chg = fl.charger_kw * taper(soc) * rate * charge_ok
            room = np.maximum(emax - E, 0.0)
            p_chg = np.where(p_chg * fl.eta_chg * DT_H > room, room / (fl.eta_chg * DT_H), p_chg)

            # 4. prospective DT loads with cold-load pickup
            cl = _cold_load(np.where(cand_restore, 0, since_restore + 1), fd.cold_load_factor, fd.cold_load_blocks)
            p_float = np.where(inv & (soc >= 0.999), fl.float_kw, 0.0)
            hh_kw = P * cl[fl.dt]
            if controls and label == LABEL_SOLAR and gin is not None:
                flex_h = fl.enrolled & plannable & (p_chg > 0) & (soc_lcb >= ready)
                base_dt = onehot.T @ (hh_kw + p_float + np.where(flex_h, 0.0, p_chg)) + world.nonres_kw[b]
                for k in range(n_dt):
                    idx = np.flatnonzero(flex_h & (fl.dt == k))
                    if idx.size == 0:
                        continue
                    room_k = pol.dt_headroom * rating - base_dt[k]
                    order = idx[np.argsort(soc[idx], kind="stable")]
                    drop = order[np.cumsum(p_chg[order]) > max(room_k, 0.0) + 1e-9]
                    if drop.size:
                        ok = gate.check("defer", np.isin(np.arange(H), drop), gin, max_blocks=max_blk)
                        p_chg[ok] = 0.0
                        deferred |= ok
                        pc.headroom_deferrals += int(ok.sum())
            prosp = onehot.T @ (hh_kw + p_chg + p_float) + world.nonres_kw[b]
            dt_prosp_rec[t] = prosp

            # 5. utility shedding by regime
            shed = np.zeros(n_dt, dtype=bool)
            if sched is not None:
                dt_sched_rec[t] = sched[d, :, b] & ~fault_now
                shed = sched[d, :, b] & ~out_fault
            elif mode == "quota_credit":
                if ctx.curtail[d, b] > 0:
                    on = ~out_fault
                    ps = float(ctx.pool_shed[d, b])
                    load = float(prosp[on].sum())
                    cap = (1.0 - ps) * float(world.ref_kw[d, b])
                    frac = max(0.0, 1.0 - cap / load) if load > 0 else 0.0
                    cum_target += frac * int(on.sum())
                    forced = on & (shed_until > t)
                    k_need = int(np.clip(round(cum_target - cum_done), 0, int(on.sum())))
                    shed[forced] = True
                    extra = k_need - int(forced.sum())
                    if extra > 0:
                        pool = [k for k in np.argsort(last_shed, kind="stable").tolist() if on[k] and not forced[k]]
                        for k in pool[:extra]:
                            shed[k] = True
                            shed_until[k] = t + MIN_SHED_BLOCKS
                    cum_done += int(shed.sum())
                    last_shed[shed] = t
                else:
                    cum_target, cum_done = 0.0, 0
                    shed_until[:] = -1

            # 6. overload protection on energised, unshed DTs (simulated loading only)
            trip_now = np.zeros(n_dt, dtype=bool)
            for k in range(n_dt):
                if out_fault[k] or shed[k]:
                    sust[k] = 0
                    continue
                loading = prosp[k] / rating
                sust[k] = sust[k] + 1 if loading > fd.sustained_overload_ratio else 0
                if loading > fd.overload_trip_ratio or sust[k] >= fd.sustained_overload_blocks:
                    trip_now[k] = True
                    sust[k] = 0
                    trips.append({"t": t, "day": d, "block": b, "dt": k, "loading_pct": round(loading * 100, 1),
                                  "after_restoration": int(cand_restore[k] or since_restore[k] < 4)})
            trip_rem = np.maximum(trip_rem - 1, 0)
            trip_rem[trip_now] = fd.trip_restore_blocks - 1
            mains_dt = ~(out_fault | shed | trip_now)
            cause = np.where(fault_now, CAUSE_FAULT, np.where(out_fault | trip_now, CAUSE_TRIP,
                                                              np.where(shed, CAUSE_SHED, CAUSE_ON)))
            for k in np.flatnonzero(mains_dt & cand_restore).tolist():
                restorations.append({"t": t, "dt": int(k), "out_blocks": int(out_run[k]),
                                     "load_kw": round(float(prosp[k]), 3)})
            mains = mains_dt[fl.dt]
            hold_until[~mains] = -1
            ramp_until[~mains] = -1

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
            soc_rec[t] = np.where(inv, E / safe_emax, 0.0)
            dt_mains_rec[t] = mains_dt
            dt_cause_rec[t] = cause
            on_imp = np.where(mains, hh_kw + p_chg_eff + p_float_eff, 0.0)
            dt_load_rec[t] = np.where(mains_dt, onehot.T @ on_imp + world.nonres_kw[b], 0.0)
            chg_rec[t] = float(p_chg_eff.sum())
            group_rec[t] = float(dt_load_rec[t].sum())
            dem_exo_rec[t], dem_rec[t] = float(P0.sum()), float(P.sum())
            cut_rec[t], rb_rec[t] = float(cut.sum()), float(rb.sum())

            controlled_any |= deferred | (hold_until > t)
            if deferred.any():
                n_deferred_blocks += int(deferred.sum())
                min_margin = min(min_margin, float((soc - ready)[deferred].min()))
            defer_since = np.where(deferred, np.where(defer_since < 0, t, defer_since),
                                   np.where(mains & ~deferred & need, -1, defer_since))
            defer_since[~need] = -1
            since_restore = np.where(mains_dt, np.where(cand_restore, 0, since_restore + 1), 10**6)
            out_run = np.where(mains_dt, 0, out_run + 1)
            prev_mains = mains_dt

    counters: dict[str, Any] = {
        "deferred_home_blocks": n_deferred_blocks, "gate_vetoes": dict(gate.vetoes),
        "gate_approved": dict(gate.approved), "planner": pc.__dict__.copy(), "trips": len(trips),
        "restorations": len(restorations), "rebound_queue_left_kwh": float(queue.sum()),
        "charge_control_commands": int(n_deferred_blocks) if controls else 0,
        "device_control_users": int(controlled_any.sum()),
    }
    return ArmResult2(arm=arm, crit_flag=crit_flag, crit_kwh=crit_kwh, crit_kwh_rg=crit_kwh_rg,
                      dt_mains=dt_mains_rec, dt_cause=dt_cause_rec, dt_sched_off=dt_sched_rec,
                      dt_load_kw=dt_load_rec, dt_prosp_kw=dt_prosp_rec, charge_kw=chg_rec, group_kw=group_rec,
                      demand_exo_kw=dem_exo_rec, demand_kw=dem_rec, curtailed_kw=cut_rec, rebound_kw=rb_rec,
                      win_exo_kwh=win_exo, win_kwh=win_arm, soc=soc_rec, e0=e0, e_end=E.copy(),
                      stored_kwh=stored_tot, discharged_kwh=dis_tot, battery_served_kwh=served_tot,
                      unserved_kwh=unserved, curtailed_kwh=cur_kwh, rebound_kwh=rb_kwh, cf_blocks_outage=cf_out,
                      min_soc_margin=None if np.isinf(min_margin) else float(min_margin), counters=counters,
                      trips=trips, restorations=restorations)
