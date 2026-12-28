"""Metric definitions (pre-registered in docs/prototype/03 §3) computed from paired arm results.

All values are SIMULATED on SYNTHETIC inputs. Household-hour metrics are normalised to *per 1,000 homes per 30-day
season* (suffix ``_k``); raw totals are kept alongside for audit.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .config import DT_H, FlexScenario
from .context import LABEL_SOLAR, SOLAR_HOURS
from .engine import CAUSE_SHED, ArmResult
from .policy import readiness_targets
from .world import World

METRIC_VERSION = "flex-metrics-1.0"
INVARIANT_TOL_KWH = 1e-6


def _norm(sc: FlexScenario, n_homes: int) -> float:
    return 1000.0 / n_homes * 30.0 / sc.season_days


def home_mains(world: World, r: ArmResult) -> np.ndarray:
    """(T, H) bool: the home's DT is energised."""
    return r.dt_mains[:, world.fleet.dt]


def invariants(world: World, r: ArmResult, sc: FlexScenario) -> dict[str, Any]:
    fl = world.fleet
    bal = float(np.abs(r.e0 + r.stored_kwh - r.discharged_kwh - r.e_end).max())
    soc = r.soc
    cut = np.where(fl.has_inverter, fl.cutoff, 0.0)
    below_cut = int(((soc < cut[None, :] - 1e-6) & fl.has_inverter[None, :]).sum())
    out_of_bounds = int(((soc < -1e-6) | (soc > 1 + 1e-6)).sum())  # SOC is stored as float32
    ready = readiness_targets(fl.nominal_kwh, fl.cutoff, fl.eta_inv, fl.has_inverter, world.backed_night_p90_kw,
                              sc.policy)
    v = r.counters["gate_vetoes"]
    return {
        "energy_balance_max_abs_kwh": bal,
        "energy_balance_ok": bal <= INVARIANT_TOL_KWH,
        "soc_out_of_bounds_blocks": out_of_bounds,
        "soc_below_cutoff_blocks": below_cut,
        "readiness_target_mean": float(ready[fl.has_inverter].mean()) if fl.has_inverter.any() else 1.0,
        "min_true_soc_minus_target_at_deferral": r.min_soc_margin,
        "gate_vetoes_total": int(sum(v.values())),
        "ok": bal <= INVARIANT_TOL_KWH and out_of_bounds == 0 and below_cut == 0,
    }


def arm_metrics(sc: FlexScenario, world: World, r: ArmResult) -> dict[str, Any]:
    fl, ctx = world.fleet, world.ctx
    H, n_dt = fl.n, sc.feeder.n_transformers
    W = ctx.gap_window.reshape(-1)
    nk = _norm(sc, H)
    rating = sc.feeder.transformer_rating_kva * sc.feeder.power_factor
    label = ctx.label.reshape(-1)
    surplus = (ctx.surplus > 0).reshape(-1)
    solar_hours = np.tile(SOLAR_HOURS, world.season_days)
    mains_h = home_mains(world, r)
    cf = r.crit_flag
    clhi_rg = float(cf[W].sum()) * DT_H
    clhi_all = float(cf.sum()) * DT_H
    noinv = ~fl.has_inverter
    shed_h = (r.dt_cause[:, fl.dt] == CAUSE_SHED)
    k_loss = sc.feeder.loss_at_rated_share / rating
    energised = r.dt_mains
    loss_kwh = float(((k_loss * r.dt_load_kw ** 2) + sc.feeder.dt_no_load_kw)[energised].sum() * DT_H)
    loading = r.dt_load_kw / rating
    post_peaks = []
    for ev in r.restorations:
        t0, k = ev["t"], ev["dt"]
        post_peaks.append(float(r.dt_load_kw[t0:t0 + 4, k].max()))
    inv = fl.has_inverter
    ready = readiness_targets(fl.nominal_kwh, fl.cutoff, fl.eta_inv, inv, world.backed_night_p90_kw, sc.policy)
    enr = fl.enrolled
    soc = r.soc
    lead = inv & ~fl.lfp
    by_seg = {}
    for s, name in enumerate(("LOW", "MIDDLE", "HIGHER")):
        m = fl.segment == s
        by_seg[name] = float(cf[W][:, m].sum() * DT_H * 1000.0 / max(int(m.sum()), 1) * 30.0 / sc.season_days)
    total_chg = float(r.charge_kw.sum() * DT_H)
    return {
        "clhi_rg": clhi_rg,
        "clhi_rg_k": clhi_rg * nk,
        "clhi_all_k": clhi_all * nk,
        "clhi_outside_rg_k": (clhi_all - clhi_rg) * nk,
        "clhi_rg_no_inverter_k": float(cf[W][:, noinv].sum() * DT_H * 1000.0 / max(int(noinv.sum()), 1)
                                       * 30.0 / sc.season_days),
        "clhi_rg_inverter_k": float(cf[W][:, inv].sum() * DT_H * 1000.0 / max(int(inv.sum()), 1)
                                    * 30.0 / sc.season_days),
        "clhi_rg_by_segment_k": by_seg,
        "critical_unserved_kwh": float(r.crit_kwh.sum()),
        "shed_household_hours_rg_k": float(shed_h[W].sum() * DT_H) * nk,
        "dt_shed_blocks_rg": int((r.dt_cause == CAUSE_SHED)[W].sum()),
        "dt_shed_blocks_all": int((r.dt_cause == CAUSE_SHED).sum()),
        "interrupted_household_hours_rg_k": float((~mains_h)[W].sum() * DT_H) * nk,
        "overload_trips": len(r.trips),
        "trips_after_restoration": int(sum(t["after_restoration"] for t in r.trips)),
        "charge_kwh_total": total_chg,
        "charge_kwh_rg": float(r.charge_kw[W].sum() * DT_H),
        "charge_kwh_solar_window": float(r.charge_kw[label == LABEL_SOLAR].sum() * DT_H),
        "charge_kwh_surplus_blocks": float(r.charge_kw[surplus].sum() * DT_H),
        "charge_kwh_solar_hours": float(r.charge_kw[solar_hours].sum() * DT_H),
        "solar_aligned_charging_share": float(r.charge_kw[label == LABEL_SOLAR].sum() * DT_H / total_chg)
        if total_chg > 0 else 0.0,
        "enrolled_charge_kwh_rg": float(r.charge_kw_enrolled[W].sum() * DT_H),
        "group_drawal_kwh_rg": float(r.group_kw[W].sum() * DT_H),
        "prospective_load_kwh_rg": float(r.dt_prosp_kw.sum(axis=1)[W].sum() * DT_H),
        "post_restoration_peak_kw_mean": float(np.mean(post_peaks)) if post_peaks else 0.0,
        "restorations": len(r.restorations),
        "max_dt_loading_pct": float(loading.max() * 100.0),
        "dt_blocks_over_rating": int((loading > 1.0).sum()),
        "dt_blocks_over_rating_solar_hours": int((loading[solar_hours] > 1.0).sum()),
        "loss_proxy_kwh": loss_kwh,
        "enrolled_blocks_below_readiness_share": float((soc[:, enr] < ready[None, enr] - 1e-9).mean())
        if enr.any() else 0.0,
        "psoc_dwell_hours_per_lead_acid_home": float((soc[:, lead] < 0.8).sum() * DT_H / max(int(lead.sum()), 1)),
        "min_soc": float(soc[:, inv].min()) if inv.any() else 1.0,
        "deferral_home_blocks": r.counters["deferred_home_blocks"],
        "gate_vetoes": r.counters["gate_vetoes"],
        "gate_approved": r.counters["gate_approved"],
        "planner": r.counters["planner"],
        "overrides_enrolled_home_days": int((world.override & enr[None, :]).sum()),
        "n_homes": H, "n_inverter": int(inv.sum()), "n_enrolled": int(enr.sum()), "n_dt": n_dt,
        "rg_blocks": int(W.sum()), "blocks": int(W.size),
    }


def participants_of(world: World, arm: str) -> np.ndarray:
    """Homes the programme acts on: enrolled devices (control arms), reached homes (advisory), or both (hybrid)."""
    fl = world.fleet
    if arm == "advisory":
        return fl.reachable.copy()
    if arm == "hybrid":
        return fl.reachable | fl.enrolled
    return fl.enrolled.copy()


def paired_metrics(sc: FlexScenario, world: World, base: ArmResult, arm: ArmResult) -> dict[str, Any]:
    fl = world.fleet
    W = world.ctx.gap_window.reshape(-1)
    nk = _norm(sc, fl.n)
    b_cf, a_cf = base.crit_flag[W], arm.crit_flag[W]
    benefit = float((b_cf & ~a_cf).sum() * DT_H)
    harm = float((a_cf & ~b_cf).sum() * DT_H)
    clhi_b = float(b_cf.sum() * DT_H)
    clhi_a = float(a_cf.sum() * DT_H)
    effect = clhi_b - clhi_a
    margin = max(0.25, 0.01 * clhi_b)
    verdict = "NET BENEFIT" if effect >= margin else ("NET HARM" if effect <= -margin else "NO MATERIAL CHANGE")
    inv, enr = fl.has_inverter, fl.enrolled
    mb, ma = home_mains(world, base), home_mains(world, arm)
    B_b = ~mb & inv[None, :] & base.crit_flag
    B_a = ~ma & inv[None, :] & arm.crit_flag
    harm_all = float((B_a & ~B_b)[:, enr].sum() * DT_H)
    both_out = ~mb & ~ma
    harm_batt = float((B_a & ~B_b & both_out)[:, enr].sum() * DT_H)
    rg_hours = float(W.sum() * DT_H)
    pros_red = (base.dt_prosp_kw.sum(axis=1) - arm.dt_prosp_kw.sum(axis=1))[W]
    participants = participants_of(world, arm.arm)
    n_part = max(int(participants.sum()), 1)
    per_home_kw = float(pros_red.mean() / n_part) if W.any() else 0.0
    return {
        "clhi_rg_base": clhi_b, "clhi_rg_arm": clhi_a, "effect": effect,
        "effect_k": effect * nk, "benefit_k": benefit * nk, "gross_harm_k": harm * nk,
        "relative_change": (clhi_a - clhi_b) / clhi_b if clhi_b > 0 else 0.0,
        "verdict": verdict, "verdict_margin": margin,
        "readiness_harm_hh": harm_all,
        "readiness_harm_battery_hh": harm_batt,
        "rg_hours": rg_hours,
        "participants": int(participants.sum()),
        "prospective_reduction_kw_per_participant": per_home_kw,
        "system_translation_mw_per_lakh_participants": per_home_kw * 100_000 / 1000.0,
        "group_drawal_change_kwh_rg": float(arm.group_kw[W].sum() * DT_H - base.group_kw[W].sum() * DT_H),
        "charge_kwh_rg_change": float(arm.charge_kw[W].sum() * DT_H - base.charge_kw[W].sum() * DT_H),
        "solar_window_charge_change": float(
            (arm.charge_kw - base.charge_kw)[world.ctx.label.reshape(-1) == LABEL_SOLAR].sum() * DT_H),
    }
