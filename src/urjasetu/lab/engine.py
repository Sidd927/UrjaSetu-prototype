"""Time-stepped feeder simulation (15-min blocks) for one mode: ``baseline`` or ``urjasetu``.

Physical contract (docs/MODEL_AND_ASSUMPTIONS.md §3):
* A standard home inverter discharges ONLY when it does not see mains at its input (outage, or an
  event that interrupts the input). It then supplies the inverter-backed circuit only. It never
  exports. On reconnection it recharges immediately (rebound) unless an EP-4 profile limits it.
* DTs trip on instantaneous or sustained overload; the feeder sheds whole DTs in rotation when an
  evening supply shortfall cap binds. Outages leave unbacked load unserved; backed load is served
  from the battery until its low-voltage cut-off.
Both modes consume identical exogenous inputs from ``World`` (paired experiment).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from .config import BLOCKS_PER_DAY, DT_H, ScenarioConfig
from .dispatch import SHORTFALL_BLOCKS, plan_day
from .domain import DayPlan, Snapshot
from .forecast import ForecastResult
from .synth import World

Mode = Literal["baseline", "urjasetu"]
CAUSE_OK, CAUSE_FAULT, CAUSE_SHED, CAUSE_TRIP = 0, 1, 2, 3
CAUSE_NAMES = {CAUSE_OK: "energised", CAUSE_FAULT: "fault outage", CAUSE_SHED: "shortfall shedding",
               CAUSE_TRIP: "overload trip"}
NEVER = -10_000


@dataclass
class RunResult:
    mode: str
    n_days: int
    dt_load_kw: np.ndarray            # (T, n_dt) served import incl. non-residential (0 when out)
    dt_prospective_kw: np.ndarray     # (T, n_dt) demand had the DT been energised
    dt_cause: np.ndarray              # (T, n_dt) int8 cause code
    dt_unserved_kwh: np.ndarray       # (T, n_dt)
    dt_critical_unserved_kwh: np.ndarray
    dt_delivered_kwh: np.ndarray      # (T, n_dt) import reduction from active events (battery-served backed load)
    dt_hold_delivered_kwh: np.ndarray  # (T, n_dt) from post-restoration holds (EP-3)
    soc: np.ndarray                   # (T, H) float32 true SOC
    home: dict[str, np.ndarray]       # per-home accumulators (kWh unless noted)
    plans: list[DayPlan] = field(default_factory=list)
    outcomes: list[dict[str, Any]] = field(default_factory=list)
    audit: list[dict[str, Any]] = field(default_factory=list)
    trips: list[dict[str, int]] = field(default_factory=list)
    estop_time: int | None = None


def _taper(soc: np.ndarray) -> np.ndarray:
    return np.where(soc < 0.8, 1.0, np.clip(1.0 - 0.85 * (soc - 0.8) / 0.2, 0.15, 1.0))


def simulate(cfg: ScenarioConfig, world: World, fc: ForecastResult, mode: Mode) -> RunResult:
    pop, S = world.pop, world.season_days
    H, n_dt, T = pop.n, cfg.fleet.n_transformers, world.season_days * BLOCKS_PER_DAY
    rating = world.dt_rating_kw(cfg)
    urja = mode == "urjasetu" and cfg.dispatch.enabled
    g, dv, dc, pol, fl = cfg.grid, cfg.devices, cfg.dispatch, cfg.safety, cfg.faults
    inv = pop.has_inverter
    emax = pop.capacity_kwh(cfg.fleet.battery_energy_scale)
    emin = pop.cutoff_frac * emax
    E = emax.copy()  # season starts with batteries charged
    onehot = np.eye(n_dt)[pop.dt]
    nonres = cfg.fleet.non_residential_kw * np.where(
        (np.arange(BLOCKS_PER_DAY) < 24) | (np.arange(BLOCKS_PER_DAY) >= 72), 1.0, 0.65)
    mult = fl.charger_current_multiplier
    true_reserve_soc = np.where(
        emax > 0, np.maximum(pol.min_soc_floor,
                             pop.cutoff_frac + pol.backup_floor_hours * pop.critical_kw
                             / (pop.eta_inv * np.maximum(emax, 1e-9))), 1.0)

    # --- outputs
    dt_load = np.zeros((T, n_dt))
    dt_prosp = np.zeros((T, n_dt))
    dt_cause = np.zeros((T, n_dt), dtype=np.int8)
    dt_uns = np.zeros((T, n_dt))
    dt_cuns = np.zeros((T, n_dt))
    dt_deliv = np.zeros((T, n_dt))
    dt_hold = np.zeros((T, n_dt))
    soc_rec = np.zeros((T, H), dtype=np.float32)
    acc = {k: np.zeros(H) for k in (
        "import_kwh", "served_grid_kwh", "served_batt_kwh", "unserved_kwh", "critical_unserved_kwh",
        "critical_interrupt_blocks", "event_caused_unserved_kwh", "discharge_dc_kwh", "event_discharge_dc_kwh",
        "charge_ac_kwh", "stored_kwh", "float_kwh", "demand_kwh", "delivered_kwh", "events_called",
        "events_delivered", "reserve_breaches")}
    acc["e_start_kwh"] = E.copy()

    # --- device / programme state
    active = np.zeros(H, dtype=bool)        # event in progress (input interrupted)
    act_end = np.zeros(H, dtype=int)
    act_reserve = np.ones(H)
    act_idx = np.full(H, -1)
    overrun_until = np.full(H, NEVER)       # EP-1 forgot to reconnect
    hold_until = np.full(H, NEVER)          # EP-3 post-restoration hold
    ramp_until = np.full(H, NEVER)          # EP-4 ramped recharge
    defer_until = np.full(H, NEVER)         # EP-4 deferred recharge
    events_called = np.zeros(H, dtype=int)
    event_days: list[list[int]] = [[] for _ in range(H)]
    last_event_day = np.full(H, NEVER)
    trip_rem = np.zeros(n_dt, dtype=int)
    sust_cnt = np.zeros(n_dt, dtype=int)
    out_run = np.zeros(n_dt, dtype=int)     # consecutive de-energised blocks
    last_out_end = np.full(n_dt, NEVER)
    shed_ptr = 0
    estop = False
    res = RunResult(mode=mode, n_days=S, dt_load_kw=dt_load, dt_prospective_kw=dt_prosp, dt_cause=dt_cause,
                    dt_unserved_kwh=dt_uns, dt_critical_unserved_kwh=dt_cuns, dt_delivered_kwh=dt_deliv,
                    dt_hold_delivered_kwh=dt_hold, soc=soc_rec, home=acc)
    plan: DayPlan | None = None
    plan_t = 0
    fc_used = fc.season_p90 if dc.risk_quantile == "p90" else fc.season_p50
    prev_mains_dt = np.ones(n_dt, dtype=bool)

    def end_event(hs: np.ndarray, reason_code: str, t: int) -> None:
        for h in np.flatnonzero(hs).tolist():
            o = res.outcomes[act_idx[h]]
            o["end_reason"], o["actual_end_t"] = reason_code, t
            o["soc_end"] = round(float(E[h] / emax[h]), 4)
            if E[h] / emax[h] < true_reserve_soc[h] - 1e-9:
                o["reserve_breach"] = True
                acc["reserve_breaches"][h] += 1
            if pop.mechanism[h] == 3 and urja:
                if dc.ep4_charge_defer_to_solar:
                    nxt = (t // BLOCKS_PER_DAY + 1) * BLOCKS_PER_DAY + dc.solar_window_start_block
                    defer_until[h] = nxt
                else:
                    ramp_until[h] = t + dc.ep4_ramp_blocks
        active[hs] = False

    for d in range(S):
        comms_down_day = fl.comms_outage_day == d
        for b in range(BLOCKS_PER_DAY):
            t = d * BLOCKS_PER_DAY + b
            comms_down = comms_down_day and fl.comms_outage_start_block <= b < fl.comms_outage_start_block + fl.comms_outage_blocks
            # 1. emergency stop
            if urja and fl.estop_day == d and fl.estop_block == b and not estop:
                estop = True
                res.estop_time = t
                n_active = int(active.sum())
                end_event(active.copy(), "ESTOP", t)
                hold_until[:] = NEVER
                res.audit.append({"t": t, "type": "ESTOP", "detail": f"operator e-stop; {n_active} active events ended; new dispatch blocked"})
            # 2. day-of decision
            if urja and b == dc.decision_block:
                snap = _snapshot(cfg, world, d, b, E, emax, prev_mains_dt, last_out_end, t, event_days,
                                 last_event_day, events_called, comms_down)
                shortfall_known = float(world.shortfall_depth[d]) if world.shortfall_announced[d] else 0.0
                plan = plan_day(cfg, snap, fc_used[d], rating, shortfall_known, estop, pop.charger_kw, world.jitter)
                plan_t = t
                res.plans.append(plan)
                res.audit.append({"t": t, "type": "PLAN", "day": d, "status": plan.status,
                                  "selected": len(plan.selected), "vetoes": len(plan.vetoes)})
            # 3. event start
            starting = ([hp for hp in plan.selected if hp.start_block == b]
                        if urja and plan is not None and plan.day == d and plan.window else [])
            if starting and estop:
                res.audit.append({"t": t, "type": "BLOCKED_BY_ESTOP", "day": d, "homes": len(starting),
                                  "note": "planned slots after the e-stop: no command issued, not counted as called"})
                starting = []
            if starting:
                for hp in starting:
                    h = hp.h
                    mech = int(pop.mechanism[h])
                    events_called[h] += 1
                    event_days[h].append(d)
                    last_event_day[h] = d
                    o: dict[str, Any] = {"day": d, "h": h, "dt": int(pop.dt[h]), "mechanism": mech, "planned_kw": hp.planned_kw,
                         "planned_dc_kwh": hp.planned_dc_kwh, "start_t": t, "planned_end_t": d * BLOCKS_PER_DAY + hp.end_block,
                         "soc_start": round(float(E[h] / emax[h]), 4), "delivered_kwh": 0.0, "discharge_dc_kwh": 0.0,
                         "reserve_breach": False, "end_reason": None, "actual_end_t": None}
                    res.outcomes.append(o)
                    if comms_down or not world.comm_ok[d, h]:
                        o["end_reason"] = "COMMAND_NOT_DELIVERED"
                    elif mech == 0 and world.u_compliance[d, h] >= dv.ep1_compliance:
                        o["end_reason"] = "NO_RESPONSE"
                    elif mech > 0 and world.u_device[d, h] >= dv.device_reliability:
                        o["end_reason"] = "DEVICE_FAILED"
                    elif not prev_mains_dt[pop.dt[h]]:
                        o["end_reason"] = "OUTAGE_AT_START"
                    elif _prestart_cancel(h, mech, hp, E, emax, last_out_end, plan_t, fl.soc_estimate_bias, pop):
                        # Pre-start re-validation (SI-08/SI-18): state changed since the 16:00 decision.
                        o["end_reason"] = "CANCELLED_PRESTART"
                    else:
                        active[h] = True
                        act_end[h] = d * BLOCKS_PER_DAY + hp.end_block
                        act_reserve[h] = hp.reserve_soc
                        act_idx[h] = len(res.outcomes) - 1
                        continue
                    o["actual_end_t"] = t
                res.audit.append({"t": t, "type": "COMMANDS", "day": d, "issued": len(starting),
                                  "acted": int(active.sum()), "note": "SIMULATED commands; no real device is controlled"})
            # 4. time/telemetry-based terminations (independent of this block's mains state)
            if active.any():
                soc_now = np.where(emax > 0, E / np.maximum(emax, 1e-9), 0.0)
                done = active & (t >= act_end)
                if done.any():
                    forget = done & (pop.mechanism == 0) & (world.u_forget[d] < dv.ep1_forget_reconnect)
                    for h in np.flatnonzero(forget).tolist():
                        res.outcomes[act_idx[h]]["forgot"] = True
                        overrun_until[h] = t + dv.ep1_forget_blocks
                    end_event(done, "COMPLETED", t)
                opt = active & (world.u_optout[d, :, b] < dv.midevent_optout_per_block)
                if opt.any():
                    end_event(opt, "OPT_OUT", t)
                # EP-3/EP-4 have battery-side telemetry and end locally at the planned reserve (SI-14)
                tele = active & ((pop.mechanism == 2) | (pop.mechanism == 3))
                reach = tele & (np.clip(soc_now + fl.soc_estimate_bias, 0, 1) <= act_reserve)
                if reach.any():
                    end_event(reach, "RESERVE_REACHED", t)
            if urja:
                # post-restoration holds end at their scheduled block or at the reserve floor
                soc_now = np.where(emax > 0, E / np.maximum(emax, 1e-9), 0.0)
                hold_release = (hold_until != NEVER) & ((t >= hold_until) | (soc_now <= true_reserve_soc))
                hold_until[hold_release] = NEVER

            # 5. grid state
            P_tot = world.season_total_kw[d, :, b]
            P_b = world.season_backed_kw[d, :, b] * inv
            P_u = P_tot - P_b
            soc_now = np.where(emax > 0, E / np.maximum(emax, 1e-9), 0.0)
            overrun = overrun_until > t
            holding = hold_until > t
            input_open = inv & (active | overrun | holding)
            charge_ok = inv & ~input_open & (emax - 1e-12 > E)
            deferred = (defer_until > t) & (soc_now > true_reserve_soc)  # never defer below reserve
            charge_ok &= ~deferred
            rate = np.where(ramp_until > t, dc.ep4_ramp_fraction, 1.0)
            p_chg = pop.charger_kw * mult * _taper(soc_now) * rate * charge_ok
            room = np.maximum(emax - E, 0.0)
            stored_full = p_chg * pop.eta_chg * DT_H
            scale = np.where(stored_full > room, room / np.maximum(stored_full, 1e-12), 1.0)
            p_chg = p_chg * scale
            p_float = np.where(inv & ~input_open & (soc_now >= 0.999), pop.float_kw, 0.0)
            imp_on = P_u + np.where(input_open, 0.0, P_b) + p_chg + p_float
            prosp = onehot.T @ imp_on + nonres[b]
            dt_prosp[t] = prosp
            out_fault = world.exo_outage[d, :, b] | (trip_rem > 0)
            cause = np.where(world.exo_outage[d, :, b], CAUSE_FAULT, np.where(trip_rem > 0, CAUSE_TRIP, CAUSE_OK))
            shed = np.zeros(n_dt, dtype=bool)
            depth = float(world.shortfall_depth[d])
            if depth > 0 and SHORTFALL_BLOCKS[0] <= b < SHORTFALL_BLOCKS[1]:
                cap = g.supply_allocation * n_dt * rating * (1.0 - depth)
                total = float(prosp[~out_fault].sum())
                order = [(shed_ptr + i) % n_dt for i in range(n_dt)]
                for k in order:
                    if total <= cap:
                        break
                    if out_fault[k]:
                        continue
                    shed[k] = True
                    total -= prosp[k]
                if b % 4 == 3:
                    shed_ptr = (shed_ptr + 1) % n_dt
            trip_now = np.zeros(n_dt, dtype=bool)
            for k in range(n_dt):
                if out_fault[k] or shed[k]:
                    sust_cnt[k] = 0
                    continue
                loading = prosp[k] / rating
                sust_cnt[k] = sust_cnt[k] + 1 if loading > g.sustained_overload_ratio else 0
                if loading > g.overload_trip_ratio or sust_cnt[k] >= g.sustained_overload_blocks:
                    trip_now[k] = True
                    sust_cnt[k] = 0
                    res.trips.append({"t": t, "day": d, "block": b, "dt": k, "loading_pct": round(loading * 100, 1)})
            trip_rem = np.maximum(trip_rem - 1, 0)
            trip_rem[trip_now] = g.trip_restore_blocks - 1
            cause = np.where(shed, CAUSE_SHED, np.where(trip_now, CAUSE_TRIP, cause))
            mains_dt = ~(out_fault | shed | trip_now)
            dt_cause[t] = cause
            mains = mains_dt[pop.dt]

            # 5b. restoration: DT re-energised after >= 2 blocks out
            restored = mains_dt & ~prev_mains_dt
            for k in np.flatnonzero(restored).tolist():
                if out_run[k] >= 2 and urja and dc.restoration_stagger and not estop:
                    on_k = (pop.dt == k) & pop.participant & world.comm_ok[d] & (not comms_down)
                    ep3 = on_k & (pop.mechanism == 2) & (soc_now > true_reserve_soc + 0.05)
                    hold_until[ep3] = t + 1 + (world.jitter[ep3] % (2 * dc.reconnect_stagger_blocks))
                    ep4 = on_k & (pop.mechanism == 3)
                    ramp_until[ep4] = t + dc.ep4_ramp_blocks
                    if ep3.any() or ep4.any():
                        res.audit.append({"t": t, "type": "RESTORATION_STAGGER", "dt": int(k),
                                          "ep3_held": int(ep3.sum()), "ep4_ramped": int(ep4.sum())})
            for k in range(n_dt):
                if mains_dt[k] and not prev_mains_dt[k]:
                    last_out_end[k] = t
                out_run[k] = 0 if mains_dt[k] else out_run[k] + 1
            prev_mains_dt = mains_dt.copy()
            if restored.any() and urja:
                # re-evaluate charging for homes newly held this block
                holding = hold_until > t
                input_open = inv & (active | overrun | holding)
                charge_ok = inv & ~input_open & (emax - 1e-12 > E) & ~deferred
                rate = np.where(ramp_until > t, dc.ep4_ramp_fraction, 1.0)
                p_chg = pop.charger_kw * mult * _taper(soc_now) * rate * charge_ok
                stored_full = p_chg * pop.eta_chg * DT_H
                scale = np.where(stored_full > room, room / np.maximum(stored_full, 1e-12), 1.0)
                p_chg = p_chg * scale
                p_float = np.where(inv & ~input_open & (soc_now >= 0.999), pop.float_kw, 0.0)

            # 5c. outage supersedes an active event (SI-09)
            sup = active & ~mains
            if sup.any():
                end_event(sup, "OUTAGE_SUPERSEDED", t)
                overrun_until[sup] = NEVER
            overrun_until[~mains] = NEVER
            hold_until[~mains] = NEVER
            input_open_phys = inv & (active | (overrun_until > t) | (hold_until > t)) & mains

            # 6. physics
            serve = inv & (~mains | input_open_phys)
            need_dc = np.where(serve, P_b * DT_H / pop.eta_inv, 0.0)
            avail = np.maximum(E - emin, 0.0)
            frac = np.where(need_dc > 1e-12, np.minimum(1.0, avail / np.maximum(need_dc, 1e-12)), 1.0)
            dis = need_dc * frac
            connected = mains & ~input_open_phys
            p_chg_eff = np.where(connected, p_chg, 0.0)
            p_float_eff = np.where(connected, p_float, 0.0)
            stored = p_chg_eff * pop.eta_chg * DT_H
            E = E - dis + stored
            E = np.minimum(E, emax)
            batt_ac = np.where(serve, P_b * DT_H * frac, 0.0)
            backed_short = np.where(serve, P_b * DT_H * (1.0 - frac), 0.0)
            unserved = np.where(mains, backed_short, P_u * DT_H + np.where(serve, backed_short, P_b * DT_H))
            crit_dem = np.minimum(pop.critical_kw, P_tot) * DT_H
            crit_uns = np.where(serve, crit_dem * (1.0 - frac), np.where(mains, 0.0, crit_dem))
            served_grid = np.where(mains, P_u * DT_H + np.where(input_open_phys, 0.0, P_b * DT_H), 0.0)
            imp = served_grid + (p_chg_eff + p_float_eff) * DT_H

            acc["import_kwh"] += imp
            acc["served_grid_kwh"] += served_grid
            acc["served_batt_kwh"] += batt_ac
            acc["unserved_kwh"] += unserved
            acc["critical_unserved_kwh"] += crit_uns
            acc["critical_interrupt_blocks"] += crit_uns > 1e-9
            acc["event_caused_unserved_kwh"] += np.where(mains, backed_short, 0.0)
            acc["discharge_dc_kwh"] += dis
            acc["charge_ac_kwh"] += p_chg_eff * DT_H
            acc["stored_kwh"] += stored
            acc["float_kwh"] += p_float_eff * DT_H
            acc["demand_kwh"] += P_tot * DT_H
            ev_on = active & mains
            deliv = np.where(ev_on, batt_ac, 0.0)
            acc["delivered_kwh"] += deliv
            acc["event_discharge_dc_kwh"] += np.where(ev_on, dis, 0.0)
            for h in np.flatnonzero(ev_on).tolist():
                o = res.outcomes[act_idx[h]]
                o["delivered_kwh"] += float(deliv[h])
                o["discharge_dc_kwh"] += float(dis[h])
            dt_deliv[t] = onehot.T @ deliv
            dt_hold[t] = onehot.T @ np.where((hold_until > t) & mains, batt_ac, 0.0)
            dt_load[t] = np.where(mains_dt, onehot.T @ imp / DT_H + nonres[b], 0.0)
            dt_uns[t] = onehot.T @ unserved + np.where(mains_dt, 0.0, nonres[b] * DT_H)
            dt_cuns[t] = onehot.T @ crit_uns
            soc_rec[t] = np.where(emax > 0, E / np.maximum(emax, 1e-9), 0.0)
    if active.any():
        end_event(active.copy(), "COMPLETED", T)
    acc["e_end_kwh"] = E.copy()
    acc["events_called"] = events_called.astype(float)
    acc["events_delivered"] = np.zeros(H)
    for o in res.outcomes:
        if o["delivered_kwh"] > 1e-9:
            acc["events_delivered"][o["h"]] += 1
        o["delivered_kwh"] = round(o["delivered_kwh"], 5)
        o["discharge_dc_kwh"] = round(o["discharge_dc_kwh"], 5)
    return res


def _snapshot(cfg: ScenarioConfig, world: World, d: int, b: int, E: np.ndarray, emax: np.ndarray,
              mains_dt: np.ndarray, last_out_end: np.ndarray, t: int, event_days: list[list[int]],
              last_event_day: np.ndarray, events_called: np.ndarray, comms_down: bool) -> Snapshot:
    """What the operator can know at decision time. Estimates carry noise and bias; never truth."""
    pop, dv, pol, fl = world.pop, cfg.devices, cfg.safety, cfg.faults
    H = pop.n
    mech = pop.mechanism
    soc_true = np.where(emax > 0, E / np.maximum(emax, 1e-9), 0.0)
    since_out = t - last_out_end[pop.dt]
    recent_outage = since_out < 48
    sig = np.array([dv.soc_sigma[m] for m in ("EP1", "EP2", "EP3", "EP4")])
    sigma = np.where(mech >= 0, sig[np.maximum(mech, 0)], 1.0)
    # EP-1 has no telemetry: the operator assumes 'near full' unless the DT had a recent outage.
    sigma = np.where((mech == 0) & recent_outage, dv.soc_sigma_unknown_state, sigma)
    prior = np.where(mech == 0, 0.95, soc_true)
    soc_est = np.clip(prior + fl.soc_estimate_bias + np.where(mech == 0, 0.0, sigma * world.z_soc[d]), 0.0, 1.0)
    knows = np.array([dv.knows_soh[m] for m in ("EP1", "EP2", "EP3", "EP4")])
    knows_h = np.where(mech >= 0, knows[np.maximum(mech, 0)], False)
    soh_est = np.where(knows_h, np.clip(pop.soh + 0.04 * world.z_soh, 0.3, 1.0), dv.assumed_soh_when_unknown)
    emax_est = pop.nominal_kwh * soh_est * cfg.fleet.battery_energy_scale
    sd = np.array([dv.backed_load_estimate_sd[m] for m in ("EP1", "EP2", "EP3", "EP4")])
    mult = 1.0 + np.where(mech >= 0, sd[np.maximum(mech, 0)], 0.0) * world.z_backed
    week = np.array([sum(1 for x in days if d - 7 < x <= d) for days in event_days])
    today = np.array([sum(1 for x in days if x == d) for days in event_days])
    # Annual budget is checked against events called so far in this run (the simulated season is the
    # stress period; with <= 3/week a 30-day season cannot exceed 60 -- the cap binds only in long runs).
    year = events_called.copy()
    fresh = world.comm_ok[d] & (not comms_down)
    return Snapshot(
        day=d, block=b, participant=pop.participant, has_inverter=pop.has_inverter, medical=pop.medical,
        mechanism=mech, lfp=pop.lfp, telemetry_fresh=fresh, soc_est=soc_est, soc_sigma=sigma,
        emax_est_kwh=emax_est, soh_est=soh_est, cutoff_frac=pop.cutoff_frac, eta_inv=pop.eta_inv,
        critical_kw=pop.critical_kw, on_outage=~mains_dt[pop.dt], recovering=since_out < pol.recovery_blocks_after_outage,
        events_today=today, events_week=week, events_year=year, events_total=events_called.copy(),
        last_event_day=last_event_day.copy(), est_backed_kw=np.zeros(H), backed_profile_kw=world.backed_profile_est,
        backed_est_mult=np.clip(mult, 0.2, 3.0), inverter_kw=pop.inverter_kw, dt=pop.dt, segment=pop.segment,
    )


def _prestart_cancel(h: int, mech: int, hp: object, E: np.ndarray, emax: np.ndarray, last_out_end: np.ndarray,
                     plan_t: int, bias: float, pop: object) -> bool:
    """Cancel a planned home at its start block if conditions changed since the decision.

    * Any home: its DT had an outage after the decision (the operator sees feeder outages).
    * EP-2 (plug metering): the inverter is still drawing charging current, i.e. battery not full.
    * EP-3/EP-4 (battery telemetry): estimated SOC minus the planned draw would breach the planned reserve.
    """
    dt = int(pop.dt[h])  # type: ignore[attr-defined]
    if last_out_end[dt] > plan_t:
        return True
    soc = float(E[h] / emax[h]) if emax[h] > 0 else 0.0
    if mech == 1 and soc < 0.97:
        return True
    if mech in (2, 3):
        draw = hp.planned_dc_kwh / emax[h]  # type: ignore[attr-defined]
        return soc + bias - draw < hp.reserve_soc  # type: ignore[attr-defined]
    return False
