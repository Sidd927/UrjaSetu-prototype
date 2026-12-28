"""Deterministic, explainable day-of dispatch planner (FR-DSP-01, FR-ELG-01, FR-FAIR-01, FR-EXP-01).

Order of operations (each step recorded for explainability):
 1. emergency stop -> no new commands;
 2. forecast stress -> required kW per DT and block (overload + announced supply shortfall);
 3. event window (<= max duration) that covers the most required kW;
 4. HARD eligibility gate per home (eligibility.assess) -- failures are excluded regardless of value;
 5. fairness ordering (rotation by recent burden) and greedy fill to the DT target;
 6. independent SafetyGate re-validation (safety.validate_plan) -- vetoes are dropped.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .config import ScenarioConfig
from .domain import DayPlan, HomePlan, Snapshot, reason
from .eligibility import MIN_SLOT_BLOCKS, assess, max_feasible_blocks, window_hours
from .safety import validate_plan

SHORTFALL_BLOCKS = (74, 92)  # 18:30-23:00: evening supply-shortfall window (engine uses the same)


def required_kw(cfg: ScenarioConfig, fc: np.ndarray, rating_kw: float, shortfall_depth: float) -> np.ndarray:
    """Required reduction (kW) per DT x block from a forecast array (n_dt, 96)."""
    req = np.maximum(fc - rating_kw * cfg.dispatch.target_loading, 0.0)
    if shortfall_depth > 0:
        n_dt = fc.shape[0]
        cap = cfg.grid.supply_allocation * n_dt * rating_kw * (1.0 - shortfall_depth)
        b0, b1 = SHORTFALL_BLOCKS
        tot = fc[:, b0:b1].sum(axis=0)
        excess = np.maximum(tot - cap, 0.0)
        share = fc[:, b0:b1] / np.maximum(tot, 1e-9)
        req[:, b0:b1] = np.maximum(req[:, b0:b1], share * excess[None, :])
    w0, w1 = cfg.dispatch.window_start_block, cfg.dispatch.window_end_block
    out = np.zeros_like(req)
    out[:, w0:w1] = req[:, w0:w1]
    return out


def choose_window(cfg: ScenarioConfig, req: np.ndarray, shortfall_day: bool = False) -> tuple[int, int] | None:
    L = max(1, round(cfg.safety.max_event_hours * 4))
    w0, w1 = cfg.dispatch.window_start_block, cfg.dispatch.window_end_block
    if shortfall_day:
        # Rebound guard (SI-19): an event that ends inside the shortfall period pushes recharge load back
        # under the supply cap. Align the window to end with the shortfall period instead.
        w1 = min(w1, SHORTFALL_BLOCKS[1])
        w0 = max(w0, w1 - L)
    tot = req.sum(axis=0)
    if tot[w0:w1].max(initial=0.0) < cfg.dispatch.min_event_kw:
        return None
    best, best_s = -1.0, w0
    for s in range(w0, max(w0 + 1, w1 - L + 1)):
        score = float(tot[s:s + L].sum())
        if score > best + 1e-12:
            best, best_s = score, s
    s, e = best_s, min(best_s + L, w1)
    while s < e and tot[s] <= 1e-9:
        s += 1
    while e > s and tot[e - 1] <= 1e-9:
        e -= 1
    return (s, e) if e > s else None


def _p_response(cfg: ScenarioConfig, mech: int) -> float:
    d = cfg.devices
    p = d.ep1_compliance if mech == 0 else d.device_reliability
    return p * d.comm_availability


def plan_day(cfg: ScenarioConfig, snap: Snapshot, fc_used: np.ndarray, rating_kw: float,
             shortfall_known_depth: float, estop_active: bool, charger_kw: np.ndarray,
             jitter: np.ndarray) -> DayPlan:
    H = len(snap.participant)
    plan = DayPlan(day=snap.day, status="NO_EVENT", status_reason="",
                   forecast_peak_kw=[float(x) for x in fc_used.max(axis=1)],
                   shortfall_announced=shortfall_known_depth > 0)
    if estop_active:
        plan.status, plan.status_reason = "BLOCKED_ESTOP", "Emergency stop active: dispatch blocked"
        plan.decisions = [{"h": h, "decision": "BLOCKED", "reasons": [reason("BLOCKED_ESTOP")]}
                          for h in range(H) if snap.participant[h]]
        return plan
    req = required_kw(cfg, fc_used, rating_kw, shortfall_known_depth)
    w0, w1 = cfg.dispatch.window_start_block, cfg.dispatch.window_end_block
    trip_risk = bool((fc_used[:, w0:w1] > cfg.dispatch.trigger_loading * rating_kw).any())
    if not trip_risk and shortfall_known_depth <= 0:
        plan.status_reason = (f"No DT forecast above trigger {cfg.dispatch.trigger_loading:.0%} of rating "
                              "and no announced shortfall")
        return plan
    if not trip_risk:  # shortfall-only day: size to the feeder cap, not to DT asset loading
        req = required_kw(cfg.model_copy(update={"dispatch": cfg.dispatch.model_copy(
            update={"target_loading": 10.0})}), fc_used, rating_kw, shortfall_known_depth)
    window = choose_window(cfg, req, shortfall_day=shortfall_known_depth > 0)
    if window is None:
        plan.status_reason = (f"No transformer forecast above {cfg.dispatch.target_loading:.0%} of rating"
                              + (" and no announced shortfall" if shortfall_known_depth <= 0 else "")
                              + f" (min event {cfg.dispatch.min_event_kw} kW)")
        return plan
    s0, s1 = window
    n_dt = fc_used.shape[0]
    dt_req = req[:, s0:s1].max(axis=1)
    dt_target = dt_req * cfg.dispatch.procurement_margin
    plan.window, plan.status = window, "EVENT"
    plan.status_reason = f"Forecast stress on {int((dt_req > 0).sum())} transformer(s)"
    plan.dt_required_kw = [round(float(x), 3) for x in dt_req]
    plan.dt_target_kw = [round(float(x), 3) for x in dt_target]
    pol = cfg.safety
    snap.est_backed_kw = snap.backed_profile_kw[:, s0:s1].mean(axis=1) * snap.backed_est_mult

    decisions: list[dict[str, Any]] = []
    L = s1 - s0
    eligible_by_dt: dict[int, list[tuple[tuple[float, ...], int, int, float]]] = {k: [] for k in range(n_dt)}
    min_h = window_hours(0, MIN_SLOT_BLOCKS)
    for h in range(H):
        # Non-energy rules + feasibility of the shortest useful slot.
        a = assess(snap, h, min_h, pol)
        n_max, binding = (max_feasible_blocks(snap, h, L, pol) if a.eligible else (0, None))
        exp_kw = a.est_kw * _p_response(cfg, int(snap.mechanism[h])) if a.eligible else 0.0
        rec: dict[str, Any] = {
            "h": h, "dt": int(snap.dt[h]), "mechanism": int(snap.mechanism[h]),
            "est_kw": round(a.est_kw, 4), "expected_kw": round(exp_kw, 4),
            "soc_est": round(float(snap.soc_est[h]), 4), "soc_sigma": round(float(snap.soc_sigma[h]), 4),
            "soc_lb": round(a.soc_lb, 4), "feasible_blocks": int(n_max), "window_blocks": int(L),
            "binding_constraint": binding, "events_week": int(snap.events_week[h]),
            "events_total": int(snap.events_total[h]),
            "days_since_last": None if snap.last_event_day[h] < -9000 else int(snap.day - snap.last_event_day[h]),
        }
        if not a.eligible:
            rec["decision"], rec["reasons"] = "EXCLUDED", a.reasons
        elif n_max < MIN_SLOT_BLOCKS:
            rec["decision"] = "EXCLUDED"
            rec["reasons"] = [reason(binding or "EXCL_BACKUP_FLOOR", n_max, MIN_SLOT_BLOCKS, "feasible blocks")]
        elif dt_target[snap.dt[h]] <= 0:
            rec["decision"], rec["reasons"] = "ELIGIBLE_NOT_SELECTED", [reason("NS_DT_NOT_STRESSED")]
        else:
            rec["decision"] = "ELIGIBLE"
            last = snap.last_event_day[h]
            since = 9999.0 if last < -9000 else float(snap.day - last)
            bump = 1.0 if (cfg.dispatch.equity_weighting and snap.segment[h] == 0) else 0.0
            if cfg.dispatch.fairness_mode == "rotation":
                key: tuple[float, ...] = (float(snap.events_week[h]), float(snap.events_total[h]) + bump,
                                          -since, float(jitter[h]))
            else:
                key = (-exp_kw * n_max, float(jitter[h]))
            eligible_by_dt[int(snap.dt[h])].append((key, h, int(n_max), exp_kw))
        decisions.append(rec)

    by_h = {r["h"]: r for r in decisions}
    proposed: list[HomePlan] = []
    for k in range(n_dt):
        target_blocks = req[k, s0:s1] * cfg.dispatch.procurement_margin
        cov = np.zeros(L)
        cands = sorted(eligible_by_dt[k], key=lambda t: t[0])
        last_key: tuple[float, ...] | None = None
        for rank, (key, h, n_max, exp_kw) in enumerate(cands):
            rec = by_h[h]
            rec["rank"] = rank + 1
            n = min(n_max, L)
            unmet = np.maximum(target_blocks - cov, 0.0)
            gains = [float(unmet[o:o + n].sum()) for o in range(L - n + 1)]
            best_o = int(np.argmax(gains))
            if gains[best_o] <= 1e-9:
                fairness_skip = (cfg.dispatch.fairness_mode == "rotation" and last_key is not None
                                 and key[:2] > last_key[:2])
                rec["decision"] = "ELIGIBLE_NOT_SELECTED"
                rec["reasons"] = [reason("NS_FAIRNESS_ROTATION" if fairness_skip else "NS_TARGET_MET",
                                         float(cov.min()), float(target_blocks.max()), "kW covered vs target")]
                continue
            cov[best_o:best_o + n] += exp_kw
            start, end = s0 + best_o, s0 + best_o + n
            a2 = assess(snap, h, window_hours(start, end), pol)
            proposed.append(HomePlan(h=h, start_block=start, end_block=end, planned_kw=a2.est_kw,
                                     planned_dc_kwh=a2.planned_dc_kwh, expected_kw=exp_kw,
                                     reserve_kwh=a2.reserve_kwh, reserve_soc=a2.reserve_soc))
            rec.update({"post_soc_lb": round(a2.post_soc_lb, 4), "post_backup_h": round(a2.post_backup_h, 3),
                        "planned_dc_kwh": round(a2.planned_dc_kwh, 4), "reserve_kwh": round(a2.reserve_kwh, 4),
                        "slot": [start, end]})
            last_key = key

    approved, vetoes = validate_plan(proposed, snap, cfg.safety, estop_active)
    veto_h = {v["h"]: v for v in vetoes}
    for p in proposed:
        rec = by_h[p.h]
        if p.h in veto_h:
            rec["decision"] = "VETOED"
            rec["reasons"] = [reason("SAFETY_VETO")]
            rec["violations"] = veto_h[p.h]["violations"]
        else:
            rec["decision"], rec["reasons"] = "SELECTED", [reason("SEL_OK")]
    plan.selected, plan.vetoes = approved, vetoes
    exp = np.zeros(n_dt)
    reb = np.zeros(n_dt)
    for p in approved:
        exp[snap.dt[p.h]] += p.expected_kw
        reb[snap.dt[p.h]] += float(charger_kw[p.h])
    plan.dt_expected_kw = [round(float(x), 3) for x in exp]
    plan.predicted_rebound_kw = [round(float(x), 3) for x in reb]
    plan.decisions = [r for r in decisions if r["decision"] != "EXCLUDED" or r["reasons"][0]["code"]
                      not in ("EXCL_NO_INVERTER",)]
    return plan
