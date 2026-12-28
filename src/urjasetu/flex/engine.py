"""15-minute simulation of one arm on one world (SIMULATION; SYNTHETIC inputs; no real device or grid is touched).

Per block, in order:

1. household demand (advisory arms: compliant reached homes trim discretionary load on forecast gap days);
2. transformer availability from faults and earlier overload trips;
3. stagger holds for transformers about to be re-energised (stagger arms), gated;
4. charging decisions: deferral in forecast gap-risk / neutral blocks (window arms), substitution (comparator), gated;
   window charging within DT headroom, lowest-SOC first;
5. prospective DT loads including cold-load pickup after an outage;
6. SLDC curtailment: the pool's shed share is turned into whole-DT rotational shedding (quota: the group's own load
   reduction counts against its quota; roster: it does not), at least one hour per shed slot;
7. instantaneous / sustained overload trips;
8. battery physics (discharge to the cut-off during outages, charging with taper) and accounting.

The baseline arm runs exactly the same code with no programme; nothing in it is deliberately weakened.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .config import BLOCKS_PER_DAY, DT_H, Arm, FlexScenario
from .context import LABEL_GAP_RISK, LABEL_NEUTRAL, LABEL_SOLAR
from .policy import (
    GateInputs,
    PlannerCounters,
    SafetyGate,
    max_deferral_blocks,
    next_solar_wait,
    readiness_targets,
    substitution_start,
    taper,
)
from .world import World

CAUSE_ON, CAUSE_FAULT, CAUSE_TRIP, CAUSE_SHED = 0, 1, 2, 3
CAUSE_NAMES = {CAUSE_ON: "energised", CAUSE_FAULT: "fault", CAUSE_TRIP: "overload trip", CAUSE_SHED: "curtailment"}
STAGGER_ARMS = {"stagger", "coordinated", "hybrid"}
WINDOW_ARMS = {"solar_window", "coordinated", "hybrid"}
ADVISORY_ARMS = {"advisory", "hybrid"}
CONTROL_ARMS = STAGGER_ARMS | WINDOW_ARMS | {"substitution"}
MIN_SHED_BLOCKS = 4


@dataclass
class ArmResult:
    arm: str
    crit_flag: np.ndarray        # (T, H) bool: some critical load unserved in the block
    crit_kwh: np.ndarray         # (H,) critical energy unserved
    dt_mains: np.ndarray         # (T, n_dt) bool
    dt_cause: np.ndarray         # (T, n_dt) int8
    dt_load_kw: np.ndarray       # (T, n_dt) energised DT load (0 when out)
    dt_prosp_kw: np.ndarray      # (T, n_dt) prospective load (before shedding/trips)
    charge_kw: np.ndarray        # (T,) battery-charging AC draw, all homes
    charge_kw_enrolled: np.ndarray  # (T,)
    group_kw: np.ndarray         # (T,) feeder-group drawal incl. non-residential
    soc: np.ndarray              # (T, H) float32, true SOC after the block (0 for no inverter)
    e0: np.ndarray
    e_end: np.ndarray
    stored_kwh: np.ndarray
    discharged_kwh: np.ndarray
    unserved_kwh: np.ndarray     # (H,) all household energy unserved
    min_soc_margin: float | None  # min over approved deferrals of (true SOC - readiness target); None if none
    counters: dict[str, Any] = field(default_factory=dict)
    trips: list[dict[str, int]] = field(default_factory=list)
    restorations: list[dict[str, Any]] = field(default_factory=list)


def _cold_load(since: np.ndarray, factor: float, blocks: int) -> np.ndarray:
    """Multiplier per DT: ``factor`` in the first energised block after a >=2-block outage, decaying linearly."""
    m = np.ones(since.shape)
    live = since < blocks
    m[live] = 1.0 + (factor - 1.0) * (1.0 - since[live] / blocks)
    return m


def simulate(sc: FlexScenario, world: World, arm: Arm) -> ArmResult:
    fl, ctx, pol, fd = world.fleet, world.ctx, sc.policy, sc.feeder
    S, H, n_dt = world.season_days, fl.n, fd.n_transformers
    T = S * BLOCKS_PER_DAY
    rating = fd.transformer_rating_kva * fd.power_factor
    onehot = np.eye(n_dt)[fl.dt]
    inv = fl.has_inverter
    emax = fl.capacity_kwh
    emin = fl.cutoff * emax
    safe_emax = np.maximum(emax, 1e-12)
    sigma = sc.fleet.soc_sigma

    uses_window, uses_stagger = arm in WINDOW_ARMS, arm in STAGGER_ARMS
    uses_adv, uses_sub = arm in ADVISORY_ARMS, arm == "substitution"
    controls = arm in CONTROL_ARMS
    ready = readiness_targets(fl.nominal_kwh, fl.cutoff, fl.eta_inv, inv, world.backed_night_p90_kw, pol)
    wait = next_solar_wait(ctx)
    sub_start = substitution_start(ctx, pol)
    max_blk = max_deferral_blocks(pol)
    gate = SafetyGate(pol=pol, soc_sigma=sigma)
    pc = PlannerCounters()

    E = emax.copy()
    e0 = E.copy()
    stored_tot = np.zeros(H)
    dis_tot = np.zeros(H)
    crit_kwh = np.zeros(H)
    unserved = np.zeros(H)
    crit_flag = np.zeros((T, H), dtype=bool)
    soc_rec = np.zeros((T, H), dtype=np.float32)
    dt_mains_rec = np.zeros((T, n_dt), dtype=bool)
    dt_cause_rec = np.zeros((T, n_dt), dtype=np.int8)
    dt_load_rec = np.zeros((T, n_dt))
    dt_prosp_rec = np.zeros((T, n_dt))
    chg_rec = np.zeros(T)
    chg_enr_rec = np.zeros(T)
    group_rec = np.zeros(T)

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
    sub_active = np.zeros(H, dtype=bool)
    min_margin = np.inf
    trips: list[dict[str, int]] = []
    restorations: list[dict[str, Any]] = []
    n_deferred_blocks = 0
    n_failsafe_estop = 0

    for d in range(S):
        adv_day = uses_adv and bool(ctx.fc_gap_day[d])
        comply = fl.reachable & (world.u_advisory[d] < pol.advisory_compliance) if adv_day else np.zeros(H, bool)
        crit_first = (inv & fl.reachable & (world.u_critical_first[d] < pol.critical_first_compliance)
                      if adv_day else np.zeros(H, bool))
        delay = 1 + np.floor(world.u_stagger[d] * pol.stagger_max_blocks).astype(np.int64)
        sub_active[:] = False
        for b in range(BLOCKS_PER_DAY):
            t = d * BLOCKS_PER_DAY + b
            hour = b / 4.0
            P = world.total_kw[d, :, b].copy()
            Pb = world.backed_kw[d, :, b].copy()
            crit = np.minimum(fl.critical_kw, P)
            if adv_day and pol.advisory_start_hour <= hour < pol.advisory_end_hour:
                P = np.where(comply, P - pol.advisory_reduction * np.maximum(P - crit, 0.0), P)
                Pb = np.minimum(Pb, P)
            soc = np.where(inv, E / safe_emax, 0.0)
            estop = pol.estop_day is not None and t >= pol.estop_day * BLOCKS_PER_DAY + pol.estop_block
            comms_down = (pol.comms_outage_day is not None and d == pol.comms_outage_day
                          and pol.comms_outage_blocks[0] <= b < pol.comms_outage_blocks[1])
            prog_active = controls and not estop and not comms_down
            if controls and estop:
                n_failsafe_estop += 1
            soc_rep = np.clip(soc + sigma * world.z_soc[d], 0.0, 1.0)
            soc_lcb = soc_rep - pol.confidence_z * sigma
            elapsed = np.where(defer_since >= 0, t - defer_since, 0)
            gin = GateInputs(enrolled=fl.enrolled, medical=fl.medical, comm_ok=world.comm_ok[d],
                             stale=world.stale[d, :, b], override=world.override[d], soc_lcb=soc_lcb,
                             deferred_blocks=elapsed, programme_active=prog_active, nominal_kwh=fl.nominal_kwh,
                             cutoff=fl.cutoff, eta_inv=fl.eta_inv, has_inverter=inv,
                             backed_night_p90_kw=world.backed_night_p90_kw)
            plannable = (fl.enrolled & ~fl.medical & world.comm_ok[d] & ~world.stale[d, :, b]
                         & ~world.override[d] & prog_active & (sigma <= pol.max_soc_sigma))

            # 2. availability from faults and earlier trips
            fault_now = world.fault[d, :, b]
            out_fault = fault_now | (trip_rem > 0)
            cand_restore = ~out_fault & ~prev_mains & (out_run >= 2)

            # 3. stagger holds for DTs about to be re-energised
            need = inv & (emax - 1e-9 > E)
            if uses_stagger and cand_restore.any():
                on_k = cand_restore[fl.dt] & need & fl.enrolled & (hold_until < t)
                pc.hold_candidates += int(on_k.sum())
                prop = on_k & plannable & (soc_lcb >= pol.readiness_min_soc)
                ok = gate.check("hold", prop, gin, floor=np.full(H, pol.readiness_min_soc))
                hold_until[ok] = t + delay[ok]
                ramp_until[ok] = t + delay[ok] + pol.stagger_ramp_blocks
            holding = hold_until > t

            # 4a. deferral (window arms)
            deferred = np.zeros(H, dtype=bool)
            label = int(ctx.label[d, b])
            if uses_window and label != LABEL_SOLAR:
                w = int(wait[t])
                block_defer = label == LABEL_GAP_RISK or (pol.defer_in_neutral and label == LABEL_NEUTRAL
                                                          and w <= max_blk)
                if block_defer:
                    cand = need & fl.enrolled & ~fl.medical & ~holding
                    pc.defer_candidates += int(cand.sum())
                    ctl = cand & plannable
                    pc.defer_excluded_control += int((cand & ~plannable).sum())
                    rdy = ctl & (soc_lcb >= ready)
                    pc.defer_excluded_readiness += int((ctl & ~rdy).sum())
                    lim = elapsed + (w if label == LABEL_NEUTRAL else 0) < max_blk
                    pc.defer_excluded_max += int((rdy & ~lim).sum())
                    deferred = gate.check("defer", rdy & lim, gin, max_blocks=max_blk)
            # 4b. substitution (comparator)
            input_open = np.zeros(H, dtype=bool)
            if uses_sub and sub_start[d] >= 0 and sub_start[d] <= b < sub_start[d] + pol.substitution_blocks:
                floor = np.maximum(pol.substitution_stop_soc, ready)
                first = b == sub_start[d]
                want = fl.enrolled & ~fl.medical & inv & (
                    (soc_lcb >= pol.substitution_floor_soc) if first else sub_active)
                pc.substitution_candidates += int(want.sum())
                prop = want & plannable & (soc_lcb > floor)
                sub_active = gate.check("substitute", prop, gin, floor=floor)
                input_open = sub_active.copy()
            elif uses_sub:
                sub_active[:] = False

            charge_ok = need & ~deferred & ~holding & ~input_open
            rate = np.where((ramp_until > t) & ~holding, pol.stagger_ramp_fraction, 1.0)
            p_chg = fl.charger_kw * taper(soc) * rate * charge_ok
            room = np.maximum(emax - E, 0.0)
            full_store = p_chg * fl.eta_chg * DT_H
            p_chg = np.where(full_store > room, room / (fl.eta_chg * DT_H), p_chg)

            # 4c. window charging within DT headroom (lowest SOC first); below-readiness homes always charge
            cl = _cold_load(np.where(cand_restore, 0, since_restore + 1), fd.cold_load_factor, fd.cold_load_blocks)
            p_float = np.where(inv & ~input_open & (soc >= 0.999), fl.float_kw, 0.0)
            hh_kw = np.where(input_open, P - Pb, P) * cl[fl.dt]
            if uses_window and label == LABEL_SOLAR:
                flex_h = fl.enrolled & plannable & (p_chg > 0) & (soc_lcb >= ready)
                base_dt = onehot.T @ (hh_kw + p_float + np.where(flex_h, 0.0, p_chg)) + world.nonres_kw[b]
                for k in range(n_dt):
                    idx = np.flatnonzero(flex_h & (fl.dt == k))
                    if idx.size == 0:
                        continue
                    room_k = pol.dt_headroom * rating - base_dt[k]
                    order = idx[np.argsort(soc[idx], kind="stable")]
                    cum = np.cumsum(p_chg[order])
                    drop = order[cum > max(room_k, 0.0) + 1e-9]
                    if drop.size:
                        ok = gate.check("defer", np.isin(np.arange(H), drop), gin, max_blocks=max_blk)
                        p_chg[ok] = 0.0
                        deferred |= ok
                        pc.headroom_deferrals += int(ok.sum())
            imp_on = hh_kw + p_chg + p_float
            prosp = onehot.T @ imp_on + world.nonres_kw[b]
            dt_prosp_rec[t] = prosp

            # 6. curtailment -> rotational whole-DT shedding
            shed = np.zeros(n_dt, dtype=bool)
            if ctx.curtail[d, b] > 0:
                on = ~out_fault
                ps = float(ctx.pool_shed[d, b])
                if fd.allocation == "quota":
                    load = float(prosp[on].sum())
                    cap = (1.0 - ps) * float(world.ref_kw[d, b])
                    frac = max(0.0, 1.0 - cap / load) if load > 0 else 0.0
                    cum_target += frac * int(on.sum())
                else:
                    cum_target += ps * n_dt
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

            # 7. overload trips on energised, unshed DTs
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
            trip_rem[trip_now] = fd.trip_restore_blocks - 1  # out for trip_restore_blocks in total (as lab)
            mains_dt = ~(out_fault | shed | trip_now)
            cause = np.where(fault_now, CAUSE_FAULT, np.where(out_fault | trip_now, CAUSE_TRIP,
                                                              np.where(shed, CAUSE_SHED, CAUSE_ON)))
            for k in np.flatnonzero(mains_dt & cand_restore).tolist():
                restorations.append({"t": t, "dt": int(k), "out_blocks": int(out_run[k]),
                                     "load_kw": round(float(prosp[k]), 3)})
            mains = mains_dt[fl.dt]
            hold_until[~mains] = -1
            ramp_until[~mains] = -1
            input_open &= mains

            # 8. physics
            serve = inv & (~mains | input_open)
            bat_load = np.where(~mains & crit_first, crit, np.maximum(Pb, np.where(~mains, crit, 0.0)))
            need_dc = np.where(serve, bat_load * DT_H / fl.eta_inv, 0.0)
            avail = np.maximum(E - emin, 0.0)
            frac_s = np.where(need_dc > 1e-12, np.minimum(1.0, avail / np.maximum(need_dc, 1e-12)), 1.0)
            dis = need_dc * frac_s
            conn = mains & ~input_open
            p_chg_eff = np.where(conn, p_chg, 0.0)
            p_float_eff = np.where(conn, p_float, 0.0)
            st = p_chg_eff * fl.eta_chg * DT_H
            E = np.minimum(E - dis + st, emax)
            stored_tot += st
            dis_tot += dis
            crit_dem = crit * DT_H
            crit_un = np.where(mains & ~input_open, 0.0, np.where(serve, crit_dem * (1.0 - frac_s), crit_dem))
            # a substituting inverter falls back to mains at its floor (the gate keeps it far above cut-off)
            crit_un = np.where(input_open, 0.0, crit_un)
            crit_flag[t] = crit_un > 1e-9
            crit_kwh += crit_un
            hh_un = np.where(mains & ~input_open, 0.0, P * DT_H - np.where(serve, bat_load * DT_H * frac_s, 0.0))
            hh_un = np.where(input_open, 0.0, hh_un)
            unserved += np.maximum(hh_un, 0.0)
            soc_rec[t] = np.where(inv, E / safe_emax, 0.0)
            dt_mains_rec[t] = mains_dt
            dt_cause_rec[t] = cause
            on_imp = np.where(conn, hh_kw + p_chg_eff + p_float_eff, 0.0)
            dt_load_rec[t] = np.where(mains_dt, onehot.T @ on_imp + world.nonres_kw[b], 0.0)
            chg_rec[t] = float(p_chg_eff.sum())
            chg_enr_rec[t] = float(p_chg_eff[fl.enrolled].sum())
            group_rec[t] = float(dt_load_rec[t].sum())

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
        "deferred_home_blocks": n_deferred_blocks,
        "gate_vetoes": dict(gate.vetoes),
        "gate_approved": dict(gate.approved),
        "planner": pc.__dict__.copy(),
        "estop_blocks": n_failsafe_estop,
        "trips": len(trips),
        "restorations": len(restorations),
    }
    return ArmResult(arm=arm, crit_flag=crit_flag, crit_kwh=crit_kwh, dt_mains=dt_mains_rec, dt_cause=dt_cause_rec,
                     dt_load_kw=dt_load_rec, dt_prosp_kw=dt_prosp_rec, charge_kw=chg_rec,
                     charge_kw_enrolled=chg_enr_rec, group_kw=group_rec, soc=soc_rec, e0=e0, e_end=E.copy(),
                     stored_kwh=stored_tot, discharged_kwh=dis_tot, unserved_kwh=unserved,
                     min_soc_margin=None if np.isinf(min_margin) else float(min_margin), counters=counters, trips=trips, restorations=restorations)
