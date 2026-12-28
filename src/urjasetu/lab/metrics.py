"""Post-hoc outcome measurement for one paired run (Stage 4 v1.3, 02 section A; WS-01; measurement_fp).

OBSERVATIONAL ONLY. Everything here is derived AFTER ``simulate()`` returns, from state the engine already exposes
(``RunResult``: true SOC per block, DT cause and load per block, per-home accumulators, outcomes, trips, audit) plus
the ``World`` and the configuration. Nothing is added to the engine, no random number is drawn, and no legacy value
is touched. All results are SIMULATED on SYNTHETIC data.

The derivation layer (``derive``) reconstructs per-block programme state (event, EP-1 overrun, EP-3 hold,
restoration ramp, post-event ramp, deferral, mains absent) by mirroring the engine's rules at 878e182 (engine.py
lines cited inline). It is validated against the engine's own counters (``validate``): event-end breach flags,
RESTORATION_STAGGER audit counts, and discharge/charge accumulators. The state labels are HEURISTIC descriptions of
programme state, not causal attribution.

Stage 5B additions. Per-home, per-block critical unserved energy and all-load unserved energy are reconstructed with
the engine's own serving rule (engine.py:318-331) from the reconstructed state, and validated against three engine
records: the per-home ``critical_interrupt_blocks`` and ``critical_unserved_kwh``/``unserved_kwh`` accumulators, and the
per-DT, per-block ``dt_critical_unserved_kwh``/``dt_unserved_kwh`` arrays. They feed M-P06 (harm by heuristic state),
``CIHH_theta`` (02 A.1), S04c and the S06 "critical load lost" flag. Nothing is inferred that the engine does not record
in aggregate: every reconstructed quantity sums exactly to an engine record (``validate``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .config import BLOCKS_PER_DAY, DT_H, SEGMENTS, ScenarioConfig
from .domain import MECH_NAMES
from .engine import CAUSE_FAULT, RunResult
from .synth import World

ACTED = ("COMPLETED", "OPT_OUT", "RESERVE_REACHED", "OUTAGE_SUPERSEDED", "ESTOP")
# Heuristic state-label bits (02 section B.5).
L_EVENT, L_OVERRUN, L_HOLD, L_RESTORE_RAMP, L_POST_RAMP, L_DEFERRED, L_MAINS_ABSENT = 1, 2, 4, 8, 16, 32, 64
PROGRAMME_ACTION = L_EVENT | L_OVERRUN | L_HOLD | L_RESTORE_RAMP | L_POST_RAMP | L_DEFERRED
LABEL_NAMES = {L_EVENT: "EVENT_ACTIVE", L_OVERRUN: "OVERRUN", L_HOLD: "HOLD", L_RESTORE_RAMP: "RESTORE_RAMP",
               L_POST_RAMP: "POST_EVENT_RAMP", L_DEFERRED: "DEFERRED", L_MAINS_ABSENT: "MAINS_ABSENT"}
RESTORATION_MIN_OUT_BLOCKS = 2      # engine.py:279 (hard-coded at 878e182)
POST_EVENT_WINDOW_BLOCKS = 16       # M-E09 K (declared)
RESTORATION_WINDOW_BLOCKS = 12      # M-E10 K (declared)
RESTORATION_PEAK_WINDOW_BLOCKS = 8  # M-R10 (declared)
SOC_TOL = 1e-6                      # float32 SOC tolerance for threshold comparisons (02 section A.8)
CRIT_EPS = 1e-9                     # engine.py:339 interruption threshold (kWh per block)
HARM_KWH_EPS = 1e-6                 # ledger.py:95 participant-harm criterion (kWh per season)
CIHH_THETAS = (0.1, 0.5)            # 02 A.1 CIHH_theta sensitivity
QUANTILES = (0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0)
LOOKBACK_BLOCKS = 96                # heuristic convention (02 section B.5)
LOOKBACK_SENSITIVITY = (48, 96, 192)
LABEL_ORDER = ((L_EVENT, "EVENT_ACTIVE"), (L_OVERRUN, "OVERRUN"), (L_HOLD, "HOLD"), (L_RESTORE_RAMP, "RESTORE_RAMP"),
               (L_POST_RAMP, "POST_EVENT_RAMP"), (L_DEFERRED, "DEFERRED"))
HEURISTIC_LABELS = (*(n for _, n in LABEL_ORDER), "MAINS_ABSENT_AFTER_PROGRAMME_ACTION", "UNCLASSIFIED_OR_DIVERGENCE")


def true_reserve_soc(cfg: ScenarioConfig, world: World) -> np.ndarray:
    """The engine's true protected reserve SOC r_h; the same expression as engine.py:71-74."""
    pop, pol = world.pop, cfg.safety
    emax = pop.capacity_kwh(cfg.fleet.battery_energy_scale)
    return np.where(
        emax > 0, np.maximum(pol.min_soc_floor,
                             pop.cutoff_frac + pol.backup_floor_hours * pop.critical_kw
                             / (pop.eta_inv * np.maximum(emax, 1e-9))), 1.0)


@dataclass
class Context:
    emax: np.ndarray
    emin: np.ndarray
    reserve: np.ndarray
    groups: dict[str, np.ndarray]


def context(cfg: ScenarioConfig, world: World) -> Context:
    pop = world.pop
    emax = pop.capacity_kwh(cfg.fleet.battery_energy_scale)
    part, inv = pop.participant, pop.has_inverter
    groups = {"NI": ~inv, "INP": inv & ~part, "P": part.copy()}
    for i, m in enumerate(MECH_NAMES):
        groups[f"P_{m}"] = part & (pop.mechanism == i)
    groups["P_LA"] = part & ~pop.lfp
    groups["P_LFP"] = part & pop.lfp
    for i, s in enumerate(SEGMENTS):
        groups[f"SEG_{s}"] = pop.segment == i
    return Context(emax=emax, emin=pop.cutoff_frac * emax, reserve=true_reserve_soc(cfg, world), groups=groups)


@dataclass
class Derived:
    """Per-run reconstructed state (all arrays shaped (T, H) unless noted)."""

    soc: np.ndarray          # end-of-block true SOC (float64 view of the engine's float32 record)
    soc_start: np.ndarray    # start-of-block SOC (the engine's soc_now): row 0 = 1 for inverter homes
    energy: np.ndarray       # end-of-block E = soc * emax
    energy_start: np.ndarray
    mains_dt: np.ndarray     # (T, n_dt)
    mains_home: np.ndarray
    labels: np.ndarray       # uint8 heuristic state bits
    discharge: np.ndarray    # derived DC discharge per block
    stored: np.ndarray       # derived DC energy stored per block
    crit_uns: np.ndarray     # reconstructed critical unserved kWh per block (engine.py:330), validated
    crit_dem: np.ndarray     # critical demand kWh per block (engine.py:329)
    unserved: np.ndarray     # reconstructed all-load household unserved kWh per block (engine.py:328), validated
    restorations: list[dict[str, Any]] = field(default_factory=list)
    forget_windows: list[dict[str, Any]] = field(default_factory=list)
    ramp_windows: list[dict[str, Any]] = field(default_factory=list)
    hold_windows: list[dict[str, Any]] = field(default_factory=list)
    acted: list[dict[str, Any]] = field(default_factory=list)
    breach_recon: list[dict[str, Any]] = field(default_factory=list)


def _restorations(mains_dt: np.ndarray, cause: np.ndarray) -> list[dict[str, Any]]:
    """DT re-energisations, with the length of the preceding outage (engine.py:277-291 bookkeeping)."""
    out = []
    n_dt = mains_dt.shape[1]
    for k in range(n_dt):
        m = np.concatenate([[True], mains_dt[:, k]])
        starts = np.flatnonzero(m[:-1] & ~m[1:])   # first de-energised block
        ends = np.flatnonzero(~m[:-1] & m[1:])     # first re-energised block
        for s, e in zip(starts, ends, strict=False):
            out.append({"t": int(e), "k": k, "out_run": int(e - s), "cause_before": int(cause[e - 1, k])})
    return sorted(out, key=lambda r: (r["t"], r["k"]))


def derive(cfg: ScenarioConfig, world: World, run: RunResult, ctx: Context) -> Derived:
    pop = world.pop
    T, H = run.soc.shape
    soc = run.soc.astype(np.float64)
    soc0 = np.where(ctx.emax > 0, 1.0, 0.0)  # E starts at emax (engine.py:66)
    soc_start = np.vstack([soc0[None, :], soc[:-1]])
    energy, energy_start = soc * ctx.emax, soc_start * ctx.emax
    mains_dt = run.dt_cause == 0
    mains_home = mains_dt[:, pop.dt]
    labels = np.zeros((T, H), dtype=np.uint8)
    labels[~mains_home] |= L_MAINS_ABSENT
    d_e = energy - energy_start
    z = np.zeros((0, 0))
    der = Derived(soc=soc, soc_start=soc_start, energy=energy, energy_start=energy_start, mains_dt=mains_dt,
                  mains_home=mains_home, labels=labels, discharge=np.maximum(-d_e, 0.0), stored=np.maximum(d_e, 0.0),
                  crit_uns=z, crit_dem=z, unserved=z)
    der.restorations = _restorations(mains_dt, run.dt_cause)
    urja = run.mode == "urjasetu" and cfg.dispatch.enabled
    dv, dc, fl = cfg.devices, cfg.dispatch, cfg.faults
    r = ctx.reserve

    # Events (engine.py:187-192, 118-132): active in physics blocks [start_t, actual_end_t).
    der.acted = [o for o in run.outcomes if o["end_reason"] in ACTED]
    for o in der.acted:
        labels[o["start_t"]:o["actual_end_t"], o["h"]] |= L_EVENT
        t_end, h = o["actual_end_t"], o["h"]
        s_end = soc_start[t_end, h] if t_end < T else soc[T - 1, h]   # E at end_event = start of block t_end
        der.breach_recon.append({"h": h, "t_end": t_end, "soc_end": float(s_end), "reserve": float(r[h]),
                                 "breach": bool(s_end < r[h] - 1e-9), "engine_breach": bool(o["reserve_breach"]),
                                 "boundary": bool(abs(s_end - (r[h] - 1e-9)) < SOC_TOL)})

    # EP-1 forget windows (engine.py:200-205, 225-227, 310): blocks [t_end, t_end+F) while the home has mains;
    # the first de-energised block clears the overrun for good.
    F = dv.ep1_forget_blocks
    for o in der.acted:
        if not o.get("forgot"):
            continue
        h, te = o["h"], o["actual_end_t"]
        t = te
        while t < min(te + F, T) and mains_home[t, h]:
            t += 1
        ended_by = "timer" if t == te + F else ("season_end" if t >= T else "outage")
        labels[te:t, h] |= L_OVERRUN
        der.forget_windows.append({"h": h, "t_start": te, "t_stop": t, "blocks": t - te, "ended_by": ended_by,
                                   "mechanism": o["mechanism"], "day": o["day"], "event_key": event_key(o)})

    if not urja:
        _reconstruct_unserved(world, der, ctx)
        return der

    # Ramp / deferral / hold assignments, in engine order within a block:
    # end_event at steps 1/4 (order 0) -> restoration at step 5b (order 1) -> OUTAGE_SUPERSEDED at 5c (order 2).
    assign: dict[int, list[tuple[int, int, str, int]]] = {}
    for o in der.acted:
        h = o["h"]
        if pop.mechanism[h] != 3:
            continue
        te, order = o["actual_end_t"], (2 if o["end_reason"] == "OUTAGE_SUPERSEDED" else 0)
        if te >= T:
            continue
        if dc.ep4_charge_defer_to_solar:
            until = (te // BLOCKS_PER_DAY + 1) * BLOCKS_PER_DAY + dc.solar_window_start_block
            assign.setdefault(h, []).append((te, order, "defer", until))
        else:
            assign.setdefault(h, []).append((te, order, "post", te + dc.ep4_ramp_blocks))
    if dc.restoration_stagger:
        for rest in der.restorations:
            t, k = rest["t"], rest["k"]
            if rest["out_run"] < RESTORATION_MIN_OUT_BLOCKS or (run.estop_time is not None and t >= run.estop_time):
                continue
            d, b = divmod(t, BLOCKS_PER_DAY)
            comms_down = fl.comms_outage_day == d and fl.comms_outage_start_block <= b < (
                fl.comms_outage_start_block + fl.comms_outage_blocks)
            on_k = (pop.dt == k) & pop.participant & world.comm_ok[d] & (not comms_down)
            ep3 = on_k & (pop.mechanism == 2) & (soc_start[t] > r + 0.05)
            ep4 = on_k & (pop.mechanism == 3)
            rest["ep3_held"], rest["ep4_ramped"] = int(ep3.sum()), int(ep4.sum())
            for h in np.flatnonzero(ep4).tolist():
                assign.setdefault(h, []).append((t, 1, "restore", t + dc.ep4_ramp_blocks))
            for h in np.flatnonzero(ep3).tolist():
                until = t + 1 + int(world.jitter[h] % (2 * dc.reconnect_stagger_blocks))
                stop = t
                while stop < min(until, T):  # engine.py:215-218 release; 305-311 clear on mains loss
                    if stop > t and (soc_start[stop, h] <= r[h] or (run.estop_time is not None and stop >= run.estop_time)):
                        break
                    if not mains_home[stop, h]:
                        break
                    stop += 1
                labels[t:stop, h] |= L_HOLD
                der.hold_windows.append({"h": h, "t": t, "t_stop": stop, "blocks": stop - t})
    for h, items in assign.items():
        items.sort(key=lambda x: (x[0], x[1]))
        ramps = [x for x in items if x[2] in ("post", "restore")]
        for i, (t0, _, kind, until) in enumerate(ramps):
            stop = min(until, ramps[i + 1][0] if i + 1 < len(ramps) else until, T)  # a later assignment overwrites
            labels[t0:stop, h] |= L_RESTORE_RAMP if kind == "restore" else L_POST_RAMP
            der.ramp_windows.append({"h": h, "t": t0, "t_stop": stop, "until": until, "kind": kind,
                                     "mechanism": int(pop.mechanism[h])})
        defers = [x for x in items if x[2] == "defer"]
        for i, (t0, _, _, until) in enumerate(defers):
            stop = min(until, defers[i + 1][0] if i + 1 < len(defers) else until, T)
            if stop > t0:
                active = soc_start[t0:stop, h] > r[h]          # engine.py:229 (never defer below reserve)
                labels[t0:stop, h] |= np.where(active, L_DEFERRED, 0).astype(np.uint8)
    _reconstruct_unserved(world, der, ctx)
    return der


def event_key(o: dict[str, Any]) -> tuple[int, int]:
    """Unique identity of a home-event: (home index, first event block). A home has at most one active event per block,
    so two events of one home never share a start block."""
    return int(o["h"]), int(o["start_t"])


def _reconstruct_unserved(world: World, der: Derived, ctx: Context) -> None:
    """Per-home, per-block critical and all-load unserved energy with the engine's serving rule (engine.py:318-331).

    Inputs: the exogenous demand (World), the reconstructed start-of-block energy and the derived input-open state
    (event, overrun, hold while energised). Validated in ``validate`` against the per-home accumulators and the
    per-DT, per-block arrays the engine records; not an independent estimate."""
    pop = world.pop
    T, H = der.soc.shape
    p_tot = np.transpose(world.season_total_kw, (0, 2, 1)).reshape(T, H)
    p_b = np.transpose(world.season_backed_kw, (0, 2, 1)).reshape(T, H) * pop.has_inverter
    p_u = p_tot - p_b
    mains = der.mains_home
    open_phys = ((der.labels & (L_EVENT | L_OVERRUN | L_HOLD)) > 0) & mains
    serve = pop.has_inverter & (~mains | open_phys)
    need_dc = np.where(serve, p_b * DT_H / pop.eta_inv, 0.0)
    avail = np.maximum(der.energy_start - ctx.emin, 0.0)
    frac = np.where(need_dc > 1e-12, np.minimum(1.0, avail / np.maximum(need_dc, 1e-12)), 1.0)
    crit_dem = np.minimum(pop.critical_kw, p_tot) * DT_H
    backed_short = np.where(serve, p_b * DT_H * (1.0 - frac), 0.0)
    der.crit_dem = crit_dem
    der.crit_uns = np.where(serve, crit_dem * (1.0 - frac), np.where(mains, 0.0, crit_dem))
    der.unserved = np.where(mains, backed_short, p_u * DT_H + np.where(serve, backed_short, p_b * DT_H))


def heuristic_labels(labels_u: np.ndarray, mask: np.ndarray, lookback: int = LOOKBACK_BLOCKS) -> dict[str, int]:
    """Count masked blocks by heuristic U-state label, in the 02 section B.5 priority order (HEURISTIC)."""
    return {k: int(v.sum()) for k, v in heuristic_label_masks(labels_u, mask, lookback).items()}


def heuristic_label_masks(labels_u: np.ndarray, mask: np.ndarray, lookback: int = LOOKBACK_BLOCKS) -> dict[str, np.ndarray]:
    """Partition ``mask`` into the B.5 heuristic labels (priority order); the masks are disjoint and cover ``mask``."""
    T = labels_u.shape[0]
    remaining = mask.copy()
    out: dict[str, np.ndarray] = {}
    for bit, name in LABEL_ORDER:
        hit = remaining & ((labels_u & bit) > 0)
        out[name] = hit
        remaining &= ~hit
    action = (labels_u & PROGRAMME_ACTION) > 0
    idx = np.where(action, np.arange(T)[:, None], -(10**9))
    last = np.maximum.accumulate(idx, axis=0)
    recent = (np.arange(T)[:, None] - last) <= lookback
    hit = remaining & ((labels_u & L_MAINS_ABSENT) > 0) & recent
    out["MAINS_ABSENT_AFTER_PROGRAMME_ACTION"] = hit
    remaining &= ~hit
    out["UNCLASSIFIED_OR_DIVERGENCE"] = remaining
    return out


@dataclass
class PairDerived:
    ctx: Context
    base: Derived
    urja: Derived


def derive_pair(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult) -> PairDerived:
    ctx = context(cfg, world)
    return PairDerived(ctx=ctx, base=derive(cfg, world, base, ctx), urja=derive(cfg, world, urja, ctx))


def validate(world: World, run: RunResult, der: Derived) -> dict[str, Any]:
    """Compare the reconstruction with the engine's own counters (02 section A.8, checks 1-4)."""
    pop = world.pop
    mism = [x for x in der.breach_recon if x["breach"] != x["engine_breach"]]
    audit = {(e["t"], e["dt"]): (e["ep3_held"], e["ep4_ramped"]) for e in run.audit if e.get("type") == "RESTORATION_STAGGER"}
    recon = {(r["t"], r["k"]): (r.get("ep3_held", 0), r.get("ep4_ramped", 0)) for r in der.restorations
             if r.get("ep3_held", 0) or r.get("ep4_ramped", 0)}
    ep4_mismatch = sum(1 for k in set(audit) | set(recon) if audit.get(k, (0, 0))[1] != recon.get(k, (0, 0))[1])
    ep3_mismatch = sum(1 for k in set(audit) | set(recon) if audit.get(k, (0, 0))[0] != recon.get(k, (0, 0))[0])
    dis_err = np.abs(der.discharge.sum(axis=0) - run.home["discharge_dc_kwh"])
    eta = np.where(pop.has_inverter, pop.eta_chg, 1.0)
    chg_err = np.abs(der.stored.sum(axis=0) / eta - run.home["charge_ac_kwh"])
    ev_mask = (der.labels & L_EVENT) > 0
    ev_dis_err = np.abs((der.discharge * ev_mask).sum(axis=0) - run.home["event_discharge_dc_kwh"])
    scale = np.maximum(run.home["discharge_dc_kwh"], 1.0)
    onehot = np.eye(run.dt_unserved_kwh.shape[1])[pop.dt]
    interrupt = (der.crit_uns > CRIT_EPS).sum(axis=0)
    dt_res = run.dt_unserved_kwh - der.unserved @ onehot
    energised = run.dt_cause == 0
    return {"breach_flags_checked": len(der.breach_recon), "breach_mismatches": len(mism),
            "breach_mismatches_at_boundary": sum(1 for x in mism if x["boundary"]),
            "restoration_entries_engine": len(audit), "restoration_entries_reconstructed": len(recon),
            "restoration_ep4_count_mismatches": ep4_mismatch, "restoration_ep3_count_mismatches": ep3_mismatch,
            "discharge_max_abs_err_kwh": float(dis_err.max(initial=0.0)),
            "discharge_max_rel_err": float((dis_err / scale).max(initial=0.0)),
            "charge_ac_max_abs_err_kwh": float(chg_err.max(initial=0.0)),
            "event_discharge_max_abs_err_kwh": float(ev_dis_err.max(initial=0.0)),
            "critical_interrupt_count_mismatch_homes": int((interrupt != run.home["critical_interrupt_blocks"]).sum()),
            "critical_unserved_max_abs_err_kwh": float(np.abs(der.crit_uns.sum(axis=0)
                                                              - run.home["critical_unserved_kwh"]).max(initial=0.0)),
            "dt_critical_unserved_max_abs_err_kwh": float(np.abs(der.crit_uns @ onehot
                                                                 - run.dt_critical_unserved_kwh).max(initial=0.0)),
            "unserved_max_abs_err_kwh": float(np.abs(der.unserved.sum(axis=0) - run.home["unserved_kwh"]).max(initial=0.0)),
            "dt_unserved_energised_max_abs_err_kwh": float(np.abs(dt_res[energised]).max(initial=0.0)),
            "dt_unserved_outage_min_nonresidential_kwh": float(dt_res[~energised].min(initial=0.0))}


# ---------------------------------------------------------------------------------------------- outcome metrics

def _cihh(run: RunResult) -> np.ndarray:
    return run.home["critical_interrupt_blocks"] * DT_H


def _cihh_theta(der: Derived, theta: float) -> np.ndarray:
    """02 A.1 CIHH_theta: blocks with crit_uns / crit_dem > theta (per home, hours)."""
    ratio = np.divide(der.crit_uns, der.crit_dem, out=np.zeros_like(der.crit_uns), where=der.crit_dem > 1e-12)
    return (ratio > theta).sum(axis=0) * DT_H


def _quantiles(x: np.ndarray) -> dict[str, float | None]:
    if x.size == 0:
        return {f"q{int(q * 100):02d}": None for q in QUANTILES}
    v = np.quantile(x, QUANTILES)
    return {f"q{int(q * 100):02d}": float(a) for q, a in zip(QUANTILES, v, strict=True)}


def _change_distribution(d: np.ndarray, eps: float) -> dict[str, Any]:
    """M-G02 for one metric: homes better (avoided > eps), same, worse (avoided < -eps), and quantiles of avoided."""
    return {"homes_better": int((d > eps).sum()), "homes_same": int((np.abs(d) <= eps).sum()),
            "homes_worse": int((d < -eps).sum()), "tolerance": eps, "avoided_per_home_quantiles": _quantiles(d)}


def _groups_block(ctx: Context, base: RunResult, urja: RunResult) -> dict[str, Any]:
    cb, cu = _cihh(base), _cihh(urja)
    out = {}
    for name, m in ctx.groups.items():
        d = cb[m] - cu[m]
        dk = base.home["critical_unserved_kwh"][m] - urja.home["critical_unserved_kwh"][m]
        du = base.home["unserved_kwh"][m] - urja.home["unserved_kwh"][m]
        out[name] = {
            "homes": int(m.sum()),
            "cihh_baseline": float(cb[m].sum()), "cihh_urjasetu": float(cu[m].sum()), "cihh_avoided": float(d.sum()),
            "critical_kwh_avoided": float(dk.sum()), "unserved_kwh_avoided": float(du.sum()),
            "homes_better_cihh": int((d > 0).sum()), "homes_same_cihh": int((d == 0).sum()),
            "homes_worse_cihh": int((d < 0).sum()),
            "home_change_distribution": {"cihh": _change_distribution(d, 0.0),
                                         "critical_kwh": _change_distribution(dk, HARM_KWH_EPS),
                                         "unserved_kwh": _change_distribution(du, HARM_KWH_EPS)},
        }
    return out


def _harm_summary(mask: np.ndarray, add_kwh: np.ndarray, add_h: np.ndarray) -> dict[str, Any]:
    harm_kwh = mask & (add_kwh > HARM_KWH_EPS)        # same criterion as ledger.py:95
    harm_h = mask & (add_h > 0)
    return {"participants": int(mask.sum()),
            "harmed_kwh_criterion": int(harm_kwh.sum()), "added_critical_kwh": float(add_kwh[harm_kwh].sum()),
            "harmed_hours_criterion": int(harm_h.sum()), "added_cihh": float(add_h[harm_h].sum()),
            "worst_added_critical_kwh": max(float(add_kwh[mask].max(initial=0.0)), 0.0) if mask.any() else 0.0,
            "worst_added_cihh": max(float(add_h[mask].max(initial=0.0)), 0.0) if mask.any() else 0.0}


def _worst_home(mask: np.ndarray, inc: np.ndarray, ids: list[str], seed: int) -> dict[str, Any]:
    """M-P03: the participant with the largest positive increment, with home id and seed (None if no increment)."""
    if not mask.any() or float(inc[mask].max()) <= 0:
        return {"increment": 0.0, "hh_id": None, "seed": seed}
    h = int(np.flatnonzero(mask)[int(np.argmax(inc[mask]))])
    return {"increment": float(inc[h]), "hh_id": ids[h], "seed": seed}


def _participants(cfg: ScenarioConfig, world: World, ctx: Context, base: RunResult, urja: RunResult,
                  pd_: PairDerived) -> dict[str, Any]:
    pop = world.pop
    p = ctx.groups["P"]
    du = pd_.urja
    add_kwh = urja.home["critical_unserved_kwh"] - base.home["critical_unserved_kwh"]
    add_h = _cihh(urja) - _cihh(base)
    n_p = max(int(p.sum()), 1)
    lab = du.labels
    hours = {name: float(((lab & bit) > 0)[:, p].sum() * DT_H)
             for name, bit in (("event", L_EVENT), ("overrun", L_OVERRUN), ("hold", L_HOLD),
                               ("restore_ramp", L_RESTORE_RAMP), ("post_event_ramp", L_POST_RAMP),
                               ("deferral", L_DEFERRED))}
    acted = np.zeros(urja.home["events_called"].shape[0])
    for o in du.acted:
        acted[o["h"]] += 1
    # M-P04: M-P01..03 by mechanism x chemistry x segment (participants in stratum; N reported even when 0).
    strata = {}
    for i, mech in enumerate(MECH_NAMES):
        for chem, is_lfp in (("LA", False), ("LFP", True)):
            for j, seg in enumerate(SEGMENTS):
                m = p & (pop.mechanism == i) & (pop.lfp == is_lfp) & (pop.segment == j)
                strata[f"{mech}_{chem}_{seg}"] = {**_harm_summary(m, add_kwh, add_h),
                                                   "worst_kwh_home": _worst_home(m, add_kwh, pop.hh_id, cfg.seed)}
    # M-P06: harm blocks of harmed homes (kWh criterion) by heuristic U-state label. A harm block is a block in which
    # the home's critical unserved energy is higher in U than in B (reconstructed, validated per block sum).
    harmed = p & (add_kwh > HARM_KWH_EPS)
    harm_blocks = (du.crit_uns > pd_.base.crit_uns + CRIT_EPS) & harmed[None, :]
    n_harm = int(harm_blocks.sum())
    by_label = {f"lookback_{w}": heuristic_labels(du.labels, harm_blocks, w) for w in LOOKBACK_SENSITIVITY}
    shares = {k: (v / n_harm if n_harm else None) for k, v in by_label[f"lookback_{LOOKBACK_BLOCKS}"].items()}
    return {**_harm_summary(p, add_kwh, add_h),
            "worst_case": {"critical_kwh": _worst_home(p, add_kwh, pop.hh_id, cfg.seed),
                           "cihh": _worst_home(p, add_h, pop.hh_id, cfg.seed)},
            "events_called_per_participant": float(urja.home["events_called"][p].sum() / n_p),
            "events_acted_per_participant": float(acted[p].sum() / n_p),
            "burden_hours_total": hours, "burden_hours_per_participant": {k: v / n_p for k, v in hours.items()},
            "strata_mech_chem_segment": strata,
            "harm_cause": {"harmed_homes_kwh_criterion": int(harmed.sum()), "harm_blocks": n_harm,
                           "harm_added_critical_kwh_in_harm_blocks":
                               float((du.crit_uns - pd_.base.crit_uns)[harm_blocks].sum()),
                           "blocks_by_heuristic_label": by_label, f"shares_lookback_{LOOKBACK_BLOCKS}": shares,
                           "status": "HEURISTIC labels (02 B.5): conventions, not causal attribution"}}


def _soc_summary(ctx: Context, der: Derived, m: np.ndarray) -> dict[str, Any]:
    """M-B04 for one group of homes in one arm."""
    if not m.any():
        return {"homes": 0}
    soc = der.soc[:, m]
    mh = der.mains_home[:, m]
    onset = ~mh & np.vstack([np.ones((1, mh.shape[1]), bool), mh[:-1]])
    at_onset = der.soc_start[:, m][onset]
    return {"homes": int(m.sum()), "min_soc": float(soc.min()), "mean_of_home_min_soc": float(soc.min(axis=0).mean()),
            "below_reserve_blocks": int((soc < ctx.reserve[m][None, :] - SOC_TOL).sum()),
            "cutoff_blocks": int((der.energy[:, m] <= ctx.emin[m][None, :] + 1e-9).sum()),
            "psoc_blocks": int((soc < 0.8).sum()), "outage_onsets": int(onset.sum()),
            "mean_soc_at_outage_onset": float(at_onset.mean()) if at_onset.size else None,
            "time_weighted_mean_soc": float(soc.mean())}


def _battery(ctx: Context, base: RunResult, urja: RunResult, pd_: PairDerived) -> dict[str, Any]:
    inv = ctx.emax > 0
    out: dict[str, Any] = {}
    for tag, run, der in (("baseline", base, pd_.base), ("urjasetu", urja, pd_.urja)):
        lab = der.labels
        split = {}
        for name, bit in (("event", L_EVENT), ("overrun", L_OVERRUN), ("hold", L_HOLD)):
            split[name] = float((der.discharge * ((lab & bit) > 0)).sum())
        outage = (lab & L_MAINS_ABSENT) > 0
        split["outage"] = float((der.discharge * outage).sum())
        split["other"] = float(der.discharge.sum() - sum(split.values()))
        efc = np.where(inv, der.discharge.sum(axis=0) / np.maximum(ctx.emax, 1e-9), 0.0)
        out[tag] = {"discharge_dc_kwh": float(run.home["discharge_dc_kwh"].sum()), "discharge_split_kwh": split,
                    "charge_ac_kwh": float(run.home["charge_ac_kwh"].sum()),
                    "efc_mean_participants": float(efc[ctx.groups["P"]].mean()) if ctx.groups["P"].any() else 0.0,
                    "efc_mean_inverter_homes": float(efc[inv].mean()) if inv.any() else 0.0,
                    "psoc_hours": float(((der.soc < 0.8)[:, inv]).sum() * DT_H),
                    "below_reserve_blocks": int(((der.soc < ctx.reserve - SOC_TOL)[:, inv]).sum()),
                    "cutoff_blocks": int(((der.energy <= ctx.emin + 1e-9)[:, inv]).sum())}
    # M-B04 SOC summary by group (per-home values are summarised, not persisted: DEC-23).
    soc_groups = {"P": ctx.groups["P"], "INP": ctx.groups["INP"], "P_LA": ctx.groups["P_LA"],
                  "P_LFP": ctx.groups["P_LFP"], **{f"P_{m}": ctx.groups[f"P_{m}"] for m in MECH_NAMES}}
    soc_summary: dict[str, Any] = {}
    for g, m in soc_groups.items():
        sb, su = _soc_summary(ctx, pd_.base, m), _soc_summary(ctx, pd_.urja, m)
        delta = {k: (su[k] - sb[k]) for k in su if k != "homes" and isinstance(su.get(k), int | float)
                 and isinstance(sb.get(k), int | float)}
        soc_summary[g] = {"baseline": sb, "urjasetu": su, "paired_delta_u_minus_b": delta}
    out["soc_summary"] = soc_summary
    # M-B05 backup deficit: max(0, E_B - E_U), at the onset of each U outage and integrated over time.
    deficit_start = np.maximum(pd_.base.energy_start - pd_.urja.energy_start, 0.0)[:, inv]
    mu = pd_.urja.mains_home[:, inv]
    onset = ~mu & np.vstack([np.ones((1, mu.shape[1]), bool), mu[:-1]])
    d_on = deficit_start[onset]
    out["backup_deficit"] = {"onsets": int(onset.sum()), "onsets_with_deficit": int((d_on > 1e-9).sum()),
                             "at_onset_kwh_sum": float(d_on.sum()), "at_onset_kwh_max": float(d_on.max(initial=0.0)),
                             "integral_kwh_h": float(np.maximum(pd_.base.energy - pd_.urja.energy, 0.0)[:, inv].sum() * DT_H)}
    return out


def _energy(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult, pd_: PairDerived) -> dict[str, Any]:
    pop, ctx = world.pop, pd_.ctx
    both = (base.dt_cause == 0) & (urja.dt_cause == 0)
    ev = urja.dt_delivered_kwh > 1e-9
    diff = np.where(both, urja.dt_load_kw - base.dt_load_kw, 0.0)
    total = float((urja.dt_load_kw - base.dt_load_kw).sum() * DT_H)
    so_u = float(np.where((urja.dt_cause == 0) & (base.dt_cause != 0), urja.dt_load_kw, 0.0).sum() * DT_H)
    so_b = float(np.where((base.dt_cause == 0) & (urja.dt_cause != 0), base.dt_load_kw, 0.0).sum() * DT_H)
    net_both = float(diff.sum() * DT_H)
    # M-E09 post-event import excess (definition clarified in Stage 5D; see post_event_windows).
    post_sum, windows = 0.0, 0
    for k, e, stop in post_event_windows(ev):
        post_sum += float(diff[e:stop, k].sum() * DT_H)
        windows += 1
    eta = np.where(pop.has_inverter, pop.eta_chg, 1.0)
    ev_recharge = sum(o["discharge_dc_kwh"] / float(eta[o["h"]]) for o in urja.outcomes)
    chg = {g: float((urja.home["charge_ac_kwh"][m] - base.home["charge_ac_kwh"][m]).sum())
           for g, m in ctx.groups.items() if g in ("P", "INP", "NI")}
    # F-10: unserved energy on two explicitly different bases.
    #  * household_*: residential demand of the simulated homes only (reconstructed per home, reconciles with the
    #    per-home unserved_kwh accumulator and with ledger unserved_kwh);
    #  * feeder_*_incl_nonres: the engine's per-DT dt_unserved_kwh, which ALSO counts non-residential load on a
    #    de-energised DT (engine.py:357). nonres_* is the difference.
    unserved: dict[str, Any] = {}
    for tag, run, der in (("baseline", base, pd_.base), ("urjasetu", urja, pd_.urja)):
        out_home = ~der.mains_home
        h_out, h_en = float(der.unserved[out_home].sum()), float(der.unserved[~out_home].sum())
        f_out = float(run.dt_unserved_kwh[run.dt_cause != 0].sum())
        f_en = float(run.dt_unserved_kwh[run.dt_cause == 0].sum())
        unserved[tag] = {"household_unserved_outage_kwh": h_out, "household_unserved_energised_kwh": h_en,
                         "feeder_unserved_outage_incl_nonres_kwh": f_out,
                         "feeder_unserved_energised_incl_nonres_kwh": f_en,
                         "nonres_unserved_outage_kwh": f_out - h_out,
                         "household_reconciliation_residual_kwh": h_out + h_en - float(run.home["unserved_kwh"].sum())}
    return {"gid_pos_nonevent_both_kwh": float(np.maximum(diff, 0.0)[~ev].sum() * DT_H),
            "gid_neg_nonevent_both_kwh": float(np.maximum(-diff, 0.0)[~ev].sum() * DT_H),
            "net_import_change_both_energised_kwh": net_both,
            "total_import_change_all_blocks_kwh": total,
            "served_only_in_urjasetu_kwh": so_u, "served_only_in_baseline_kwh": so_b,
            "decomposition_residual_kwh": total - (net_both + so_u - so_b),
            "household_import_change_kwh": float((urja.home["import_kwh"] - base.home["import_kwh"]).sum()),
            "charge_ac_change_kwh": float(urja.home["charge_ac_kwh"].sum() - base.home["charge_ac_kwh"].sum()),
            "charge_ac_change_by_group_kwh": chg,
            "event_recharge_required_perhome_eta_kwh": float(ev_recharge),
            "post_event_import_excess_kwh": post_sum, "post_event_windows": windows,
            "post_event_window_definition": f"[e, e+{POST_EVENT_WINDOW_BLOCKS}) with e = t + 1, t = last event-delivery "
                                            "block of that DT on that day (Stage 5D clarification of 02 A.5)",
            "unserved": unserved,
            "unserved_terminology": "household_* = simulated homes only (reconciles with ledger unserved_kwh); "
                                    "feeder_*_incl_nonres = per-DT engine record incl. non-residential load when a DT "
                                    "is out; never compare the two bases"}


def post_event_windows(ev: np.ndarray, K: int = POST_EVENT_WINDOW_BLOCKS) -> list[tuple[int, int, int]]:
    """M-E09 windows, as clarified in Stage 5D (02 A.5): for each (DT k, simulation day d) with at least one EVENT BLOCK
    (a block in which the DT received event delivery > 1e-9 kWh), let t be the LAST event block of that DT on that day
    and e = t + 1, the block immediately FOLLOWING it. The window is [e, e + K), so it never contains an event block of
    that run. Consequences, all intended: only the last event run per DT and day gets a window; a window may run past
    midnight into the next day; at the end of the season it is truncated at T (shorter, not dropped). Returns
    (k, e, stop) with stop = min(e + K, T)."""
    T = ev.shape[0]
    out = []
    for d in range(T // BLOCKS_PER_DAY):
        blk = ev[d * BLOCKS_PER_DAY:(d + 1) * BLOCKS_PER_DAY]
        for k in np.flatnonzero(blk.any(axis=0)).tolist():
            e = d * BLOCKS_PER_DAY + int(np.flatnonzero(blk[:, k]).max()) + 1
            out.append((k, e, min(e + K, T)))
    return out


def _restoration(base: RunResult, urja: RunResult, pd_: PairDerived) -> dict[str, Any]:
    """M-R10 / M-E10 over COMMON restoration events: same (t, k) in both runs, after a fault outage of >= 2 blocks.
    ``cause_before`` is the cause recorded in the LAST de-energised block before re-energisation."""
    rb = {(r["t"], r["k"]): r for r in pd_.base.restorations}
    T = urja.dt_load_kw.shape[0]
    events, imp, peak, retrip_u, retrip_b = 0, 0.0, 0.0, 0, 0
    trips_u = [(tr["t"], tr["dt"]) for tr in urja.trips]
    trips_b = [(tr["t"], tr["dt"]) for tr in base.trips]
    for r in pd_.urja.restorations:
        b = rb.get((r["t"], r["k"]))
        if (b is None or r["out_run"] < RESTORATION_MIN_OUT_BLOCKS or b["out_run"] < RESTORATION_MIN_OUT_BLOCKS
                or r["cause_before"] != CAUSE_FAULT or b["cause_before"] != CAUSE_FAULT):
            continue
        t, k = r["t"], r["k"]
        events += 1
        imp += float((urja.dt_load_kw[t:min(t + RESTORATION_WINDOW_BLOCKS, T), k]
                      - base.dt_load_kw[t:min(t + RESTORATION_WINDOW_BLOCKS, T), k]).sum() * DT_H)
        w = slice(t, min(t + RESTORATION_PEAK_WINDOW_BLOCKS, T))
        peak += float(urja.dt_load_kw[w, k].max() - base.dt_load_kw[w, k].max())
        retrip_u += any(kk == k and t <= tt < t + RESTORATION_PEAK_WINDOW_BLOCKS for tt, kk in trips_u)
        retrip_b += any(kk == k and t <= tt < t + RESTORATION_PEAK_WINDOW_BLOCKS for tt, kk in trips_b)
    return {"common_events": events, "import_change_kwh": imp, "peak_change_kw_sum": peak,
            "peak_change_kw_mean": peak / events if events else 0.0, "retrips_urjasetu": retrip_u,
            "retrips_baseline": retrip_b,
            "restorations_urjasetu": len(pd_.urja.restorations), "restorations_baseline": len(pd_.base.restorations)}


def compute(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult,
            pd_: PairDerived | None = None) -> tuple[dict[str, Any], PairDerived]:
    """All WS-01 outcome metrics for one pair (nested, JSON-ready) and the derived state for reuse."""
    pd_ = pd_ or derive_pair(cfg, world, base, urja)
    ctx = pd_.ctx
    levels = {}
    for tag, run, der in (("baseline", base, pd_.base), ("urjasetu", urja, pd_.urja)):
        levels[tag] = {"cihh": float(_cihh(run).sum()), "critical_unserved_kwh": float(run.home["critical_unserved_kwh"].sum()),
                       "unserved_kwh": float(run.home["unserved_kwh"].sum()), "dt_trips": len(run.trips),
                       **{f"cihh_theta_{th}": float(_cihh_theta(der, th).sum()) for th in CIHH_THETAS}}
    levels["avoided"] = {k: levels["baseline"][k] - levels["urjasetu"][k] for k in levels["baseline"]}
    res = {"provenance": "SIMULATED (synthetic feeder); post-hoc measurement, no engine change",
           "levels": levels, "groups": _groups_block(ctx, base, urja),
           "participants": _participants(cfg, world, ctx, base, urja, pd_),
           "battery": _battery(ctx, base, urja, pd_), "energy": _energy(cfg, world, base, urja, pd_),
           "restoration": _restoration(base, urja, pd_),
           "validation": {"baseline": validate(world, base, pd_.base), "urjasetu": validate(world, urja, pd_.urja)}}
    return res, pd_


def flat(m: dict[str, Any]) -> dict[str, float]:
    """The scalar subset of ``compute`` used as replicate-row keys (prefix m_). All values finite floats."""
    lv, g, p, bt, en, rs = m["levels"], m["groups"], m["participants"], m["battery"], m["energy"], m["restoration"]
    ub, uu = en["unserved"]["baseline"], en["unserved"]["urjasetu"]
    out = {
        "m_base_cihh": lv["baseline"]["cihh"], "m_urja_cihh": lv["urjasetu"]["cihh"],
        "m_base_critical_unserved_kwh": lv["baseline"]["critical_unserved_kwh"],
        "m_urja_critical_unserved_kwh": lv["urjasetu"]["critical_unserved_kwh"],
        "m_base_unserved_kwh": lv["baseline"]["unserved_kwh"], "m_urja_unserved_kwh": lv["urjasetu"]["unserved_kwh"],
        "m_base_dt_trips": lv["baseline"]["dt_trips"], "m_urja_dt_trips": lv["urjasetu"]["dt_trips"],
        "m_part_harmed_kwh_criterion": p["harmed_kwh_criterion"], "m_part_harmed_hours_criterion": p["harmed_hours_criterion"],
        "m_part_added_cihh": p["added_cihh"], "m_part_worst_added_critical_kwh": p["worst_added_critical_kwh"],
        "m_part_worst_added_cihh": p["worst_added_cihh"],
        "m_part_events_acted_per_participant": p["events_acted_per_participant"],
        "m_part_overrun_hours_total": p["burden_hours_total"]["overrun"],
        "m_part_restore_ramp_hours_total": p["burden_hours_total"]["restore_ramp"],
        "m_part_post_event_ramp_hours_total": p["burden_hours_total"]["post_event_ramp"],
        "m_part_deferral_hours_total": p["burden_hours_total"]["deferral"],
        "m_part_harm_blocks": p["harm_cause"]["harm_blocks"],
        "m_batt_discharge_dc_kwh_base": bt["baseline"]["discharge_dc_kwh"],
        "m_batt_discharge_dc_kwh_urja": bt["urjasetu"]["discharge_dc_kwh"],
        "m_batt_discharge_event_kwh": bt["urjasetu"]["discharge_split_kwh"]["event"],
        "m_batt_discharge_overrun_kwh": bt["urjasetu"]["discharge_split_kwh"]["overrun"],
        "m_batt_discharge_outage_kwh_base": bt["baseline"]["discharge_split_kwh"]["outage"],
        "m_batt_discharge_outage_kwh_urja": bt["urjasetu"]["discharge_split_kwh"]["outage"],
        "m_batt_efc_participants_base": bt["baseline"]["efc_mean_participants"],
        "m_batt_efc_participants_urja": bt["urjasetu"]["efc_mean_participants"],
        "m_batt_psoc_hours_base": bt["baseline"]["psoc_hours"], "m_batt_psoc_hours_urja": bt["urjasetu"]["psoc_hours"],
        "m_batt_cutoff_blocks_base": bt["baseline"]["cutoff_blocks"], "m_batt_cutoff_blocks_urja": bt["urjasetu"]["cutoff_blocks"],
        "m_backup_deficit_at_onset_kwh": bt["backup_deficit"]["at_onset_kwh_sum"],
        "m_backup_deficit_integral_kwh_h": bt["backup_deficit"]["integral_kwh_h"],
        "m_energy_gid_neg_nonevent_both_kwh": en["gid_neg_nonevent_both_kwh"],
        "m_energy_total_import_change_kwh": en["total_import_change_all_blocks_kwh"],
        "m_energy_served_only_urja_kwh": en["served_only_in_urjasetu_kwh"],
        "m_energy_served_only_base_kwh": en["served_only_in_baseline_kwh"],
        "m_energy_charge_ac_change_kwh": en["charge_ac_change_kwh"],
        "m_energy_post_event_import_excess_kwh": en["post_event_import_excess_kwh"],
        "m_energy_household_unserved_outage_kwh_base": ub["household_unserved_outage_kwh"],
        "m_energy_household_unserved_outage_kwh_urja": uu["household_unserved_outage_kwh"],
        "m_energy_household_unserved_energised_kwh_base": ub["household_unserved_energised_kwh"],
        "m_energy_household_unserved_energised_kwh_urja": uu["household_unserved_energised_kwh"],
        "m_energy_feeder_unserved_outage_incl_nonres_kwh_base": ub["feeder_unserved_outage_incl_nonres_kwh"],
        "m_energy_feeder_unserved_outage_incl_nonres_kwh_urja": uu["feeder_unserved_outage_incl_nonres_kwh"],
        "m_restore_common_events": rs["common_events"], "m_restore_import_change_kwh": rs["import_change_kwh"],
        "m_restore_peak_change_kw_mean": rs["peak_change_kw_mean"],
        "m_restore_retrips_base": rs["retrips_baseline"], "m_restore_retrips_urja": rs["retrips_urjasetu"],
    }
    for th in CIHH_THETAS:
        tag = f"{th}".replace(".", "p")
        out[f"m_base_cihh_theta_{tag}"] = lv["baseline"][f"cihh_theta_{th}"]
        out[f"m_urja_cihh_theta_{tag}"] = lv["urjasetu"][f"cihh_theta_{th}"]
        out[f"m_avoided_cihh_theta_{tag}"] = lv["avoided"][f"cihh_theta_{th}"]
    for name in ("NI", "INP", "P"):
        out[f"m_grp_{name}_cihh_avoided"] = g[name]["cihh_avoided"]
        out[f"m_grp_{name}_unserved_avoided_kwh"] = g[name]["unserved_kwh_avoided"]
        out[f"m_grp_{name}_homes_worse_cihh"] = g[name]["homes_worse_cihh"]
        dist = g[name]["home_change_distribution"]["cihh"]["avoided_per_home_quantiles"]
        for q in ("q10", "q50", "q90"):
            out[f"m_grp_{name}_cihh_avoided_home_{q}"] = dist[q] if dist[q] is not None else 0.0
    for lbl, n in p["harm_cause"]["blocks_by_heuristic_label"][f"lookback_{LOOKBACK_BLOCKS}"].items():
        out[f"m_part_harm_label_{lbl.lower()}_blocks"] = n
    for grp in ("P", "INP"):
        s = bt["soc_summary"][grp]
        for arm, tag in (("baseline", "base"), ("urjasetu", "urja")):
            a = s[arm]
            if a.get("homes"):
                out[f"m_soc_{grp}_time_mean_{tag}"] = a["time_weighted_mean_soc"]
                out[f"m_soc_{grp}_min_{tag}"] = a["min_soc"]
                out[f"m_soc_{grp}_at_onset_mean_{tag}"] = (a["mean_soc_at_outage_onset"]
                                                           if a["mean_soc_at_outage_onset"] is not None else 0.0)
    v = m["validation"]["urjasetu"]
    out["m_valid_breach_mismatches"] = v["breach_mismatches"]
    out["m_valid_restoration_ep4_mismatches"] = v["restoration_ep4_count_mismatches"]
    out["m_valid_discharge_max_abs_err_kwh"] = v["discharge_max_abs_err_kwh"]
    out["m_valid_critical_interrupt_mismatch_homes"] = v["critical_interrupt_count_mismatch_homes"]
    out["m_valid_critical_unserved_max_abs_err_kwh"] = v["critical_unserved_max_abs_err_kwh"]
    return {k: float(x) for k, x in out.items()}


# Paired quantities that must be exactly zero in the R0 null control (04 section 2.3, REQ-EXP-03).
NULL_ZERO_FLAT_KEYS = (
    "m_part_harmed_kwh_criterion", "m_part_harmed_hours_criterion", "m_part_added_cihh",
    "m_part_worst_added_critical_kwh", "m_part_worst_added_cihh", "m_part_events_acted_per_participant",
    "m_part_overrun_hours_total", "m_part_restore_ramp_hours_total", "m_part_post_event_ramp_hours_total",
    "m_part_deferral_hours_total", "m_batt_discharge_event_kwh", "m_batt_discharge_overrun_kwh",
    "m_backup_deficit_at_onset_kwh", "m_backup_deficit_integral_kwh_h", "m_energy_gid_neg_nonevent_both_kwh",
    "m_energy_total_import_change_kwh", "m_energy_served_only_urja_kwh", "m_energy_served_only_base_kwh",
    "m_energy_charge_ac_change_kwh", "m_energy_post_event_import_excess_kwh", "m_restore_import_change_kwh",
    "m_restore_peak_change_kw_mean", "m_grp_NI_cihh_avoided", "m_grp_INP_cihh_avoided", "m_grp_P_cihh_avoided",
    "m_part_harm_blocks", "m_avoided_cihh_theta_0p1", "m_avoided_cihh_theta_0p5",
    "m_grp_NI_cihh_avoided_home_q10", "m_grp_NI_cihh_avoided_home_q50", "m_grp_NI_cihh_avoided_home_q90",
    "m_grp_INP_cihh_avoided_home_q10", "m_grp_INP_cihh_avoided_home_q50", "m_grp_INP_cihh_avoided_home_q90",
    "m_grp_P_cihh_avoided_home_q10", "m_grp_P_cihh_avoided_home_q50", "m_grp_P_cihh_avoided_home_q90",
    "m_grp_NI_unserved_avoided_kwh", "m_grp_INP_unserved_avoided_kwh", "m_grp_P_unserved_avoided_kwh",
    "m_grp_NI_homes_worse_cihh", "m_grp_INP_homes_worse_cihh", "m_grp_P_homes_worse_cihh",
)
NULL_IDENTICAL_ARRAYS = ("dt_load_kw", "dt_prospective_kw", "dt_cause", "dt_unserved_kwh", "dt_critical_unserved_kwh", "soc")
NULL_IDENTICAL_ACCUMULATORS = ("import_kwh", "served_grid_kwh", "served_batt_kwh", "unserved_kwh", "critical_unserved_kwh",
                               "critical_interrupt_blocks", "discharge_dc_kwh", "charge_ac_kwh", "stored_kwh",
                               "float_kwh", "demand_kwh", "e_end_kwh")
NULL_ZERO_URJA_ACCUMULATORS = ("event_caused_unserved_kwh", "event_discharge_dc_kwh", "delivered_kwh", "events_called",
                               "events_delivered", "reserve_breaches")
NULL_ZERO_AVOIDED = ("critical_interruption_household_hours", "unserved_kwh", "critical_unserved_kwh", "dt_trips",
                     "shed_dt_hours", "trip_outage_dt_hours", "dt_overload_kwh_above_rating", "dt_overload_hours",
                     "feeder_peak_kw", "grid_import_kwh")
NULL_ZERO_FLEX = ("home_events_called", "requested_kwh", "delivered_kwh", "failed_kwh", "curtailed_kwh",
                  "paired_import_reduction_during_events_kwh", "rebound_extra_import_kwh", "rebound_peak_kw",
                  "recharge_energy_required_kwh", "net_import_change_kwh")
NULL_ZERO_RISK = ("reserve_breaches", "event_caused_unserved_kwh", "participants_with_more_critical_unserved",
                  "participant_added_critical_unserved_kwh")


def null_control_violations(base: RunResult, urja: RunResult, ledger: dict[str, Any], flat_metrics: dict[str, float],
                            flat_safety: dict[str, float], econ: dict[str, Any] | None = None) -> list[str]:
    """The R0 null-control assertion (04 section 2.3, REQ-EXP-03): returns the failing quantities (empty = pass).

    Physical arrays and accumulators must be bitwise identical; paired metrics must be exactly zero. Metadata, plan
    records (diagnostic NO_EVENT entries), audit entries and programme-cost lines are deliberately NOT compared."""
    bad: list[str] = []
    for a in NULL_IDENTICAL_ARRAYS:
        if not np.array_equal(getattr(base, a), getattr(urja, a)):
            bad.append(f"array {a} differs")
    for k in NULL_IDENTICAL_ACCUMULATORS:
        if not np.array_equal(base.home[k], urja.home[k]):
            bad.append(f"accumulator {k} differs")
    for k in NULL_ZERO_URJA_ACCUMULATORS:
        if np.any(urja.home[k] != 0):
            bad.append(f"urjasetu accumulator {k} non-zero")
    if np.any(urja.dt_delivered_kwh != 0) or np.any(urja.dt_hold_delivered_kwh != 0):
        bad.append("delivered/hold arrays non-zero")
    for k in NULL_ZERO_AVOIDED:
        if ledger["avoided"][k] != 0:
            bad.append(f"ledger.avoided.{k} = {ledger['avoided'][k]}")
    for k in NULL_ZERO_FLEX:
        if ledger["flexibility"][k] != 0:
            bad.append(f"ledger.flexibility.{k} = {ledger['flexibility'][k]}")
    for k in NULL_ZERO_RISK:
        if ledger["risk"][k] != 0:
            bad.append(f"ledger.risk.{k} = {ledger['risk'][k]}")
    for g, v in ledger["by_group"].items():
        for k in ("critical_unserved_avoided_kwh", "unserved_avoided_kwh"):
            if v[k] != 0:
                bad.append(f"ledger.by_group.{g}.{k} = {v[k]}")
    for k in NULL_ZERO_FLAT_KEYS:
        if flat_metrics[k] != 0:
            bad.append(f"{k} = {flat_metrics[k]}")
    from .safety_metrics import NULL_ZERO_FLAT_KEYS as SAFETY_ZERO

    for k in SAFETY_ZERO:
        if flat_safety[k] != 0:
            bad.append(f"{k} = {flat_safety[k]}")
    for k, v in flat_safety.items():  # paired checkpoint counts (Stage 5F): no events, so every count is zero
        if k.startswith("pc_") and v != 0:
            bad.append(f"{k} = {v}")
    if econ is not None:
        for line in econ["lines"]:
            energy_derived = line["basis"] in ("ENERGY_BLOCK", "RELIABILITY", "TRANSFER") or line["stream"].startswith(
                "Battery wear")
            if energy_derived and line["inr_per_year"] != 0:
                bad.append(f"economics stream '{line['stream']}' = {line['inr_per_year']}")
    return bad
