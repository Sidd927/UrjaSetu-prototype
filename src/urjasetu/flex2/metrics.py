"""flex-metrics-2.0 (pre-registered in docs/prototype/03 Part II §B3). SIMULATED values on SYNTHETIC inputs.

Primary KPI (unchanged from v1 for continuity): CLHI-RG = critical-load household-hours of interruption inside the
renewable-gap window W (actual system deficit > 0; exogenous, identical in every arm), counted per 15-minute block in
which some of the home's critical load is unserved (0.25 h per block). Improvement = Baseline - Intervention
(positive = fewer hours). Normalised values (suffix ``_k``) are per 1,000 homes per 30-day season. CLHI-RG is a
*duration* measure; unserved critical kWh is always reported beside it for severity.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..flex.config import BLOCKS_PER_DAY, DT_H
from ..flex.policy import readiness_targets
from ..flex.world import World
from .config import CURTAIL_ARMS, Flex2Scenario
from .engine import CAUSE_FAULT, CAUSE_SHED, CAUSE_TRIP, ArmResult2
from .events import EventPlan
from .household import FRIDGE_KW_BY_SEGMENT, Funnel

METRIC_VERSION2 = "flex-metrics-2.0"
TOL_KWH = 1e-6
SEGMENT_NAMES = ("LOW", "MIDDLE", "HIGHER")


def norm_k(sc: Flex2Scenario, n_homes: int) -> float:
    return 1000.0 / n_homes * 30.0 / sc.season_days


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) runs of True in a 1-D bool array."""
    m = np.concatenate([[False], mask.astype(bool), [False]])
    edges = np.flatnonzero(m[1:] != m[:-1])
    return [(int(a), int(b)) for a, b in zip(edges[::2], edges[1::2], strict=True)]


def interruption_events(world: World, r: ArmResult2, W: np.ndarray) -> dict[str, Any]:
    """Household-level interruption events (contiguous blocks off mains), by cause of the first block."""
    fl = world.fleet
    n_dt = r.dt_mains.shape[1]
    homes = np.bincount(fl.dt, minlength=n_dt)
    by_cause = {"utility shedding": 0, "overload trip": 0, "fault": 0}
    durations: list[float] = []
    n_rg = 0
    names = {CAUSE_SHED: "utility shedding", CAUSE_TRIP: "overload trip", CAUSE_FAULT: "fault"}
    for k in range(n_dt):
        for s, e in _runs(~r.dt_mains[:, k]):
            c = names.get(int(r.dt_cause[s, k]), "fault")
            by_cause[c] += int(homes[k])
            durations.extend([(e - s) * DT_H] * int(homes[k]))
            if W[s:e].any():
                n_rg += int(homes[k])
    return {"household_events": int(sum(by_cause.values())), "household_events_by_cause": by_cause,
            "household_events_touching_rg": n_rg,
            "mean_event_hours": float(np.mean(durations)) if durations else 0.0,
            "p90_event_hours": float(np.percentile(durations, 90)) if durations else 0.0}


def window_mask(plan: EventPlan, fl_dt: np.ndarray, S: int) -> np.ndarray:
    """(T, n_dt) bool: block inside the advisory window of that DT."""
    n_dt = plan.win.shape[1]
    m = np.zeros((S, n_dt, BLOCKS_PER_DAY), dtype=bool)
    for d in range(S):
        for k in range(n_dt):
            s, e = plan.win[d, k]
            if s >= 0:
                m[d, k, s:e] = True
    return m.transpose(0, 2, 1).reshape(S * BLOCKS_PER_DAY, n_dt)


def advised_curtailable_kwh(world: World, plan: EventPlan, funnel: Funnel, arm: str) -> float:
    """Curtailable demand (above critical + refrigeration) of homes whose curtailment message was delivered, inside
    their windows: the most the advice could have touched."""
    if arm not in CURTAIL_ARMS:
        return 0.0
    fl = world.fleet
    fridge = FRIDGE_KW_BY_SEGMENT[fl.segment]
    tot = 0.0
    for d in range(world.season_days):
        homes = np.flatnonzero(funnel.delivered[d] & ~fl.medical)
        for h in homes.tolist():
            s, e = plan.win[d, fl.dt[h]]
            if s < 0:
                continue
            P = world.total_kw[d, h, s:e]
            tot += float(np.maximum(P - np.minimum(fl.critical_kw[h], P) - fridge[h], 0.0).sum()) * DT_H
    return tot


def invariants2(world: World, r: ArmResult2, sc: Flex2Scenario) -> dict[str, Any]:
    fl = world.fleet
    bal = float(np.abs(r.e0 + r.stored_kwh - r.discharged_kwh - r.e_end).max())
    cut = np.where(fl.has_inverter, fl.cutoff, 0.0)
    below_cut = int(((r.soc < cut[None, :] - 1e-6) & fl.has_inverter[None, :]).sum())
    oob = int(((r.soc < -1e-6) | (r.soc > 1 + 1e-6)).sum())
    demand_id = float(np.abs(r.demand_kw - (r.demand_exo_kw - r.curtailed_kw + r.rebound_kw)).max())
    cut_tot, rb_tot = float(r.curtailed_kwh.sum()), float(r.rebound_kwh.sum())
    rb_cap = sc.advisory.rebound_share * cut_tot + TOL_KWH
    first_cut = int(np.argmax(r.curtailed_kw > 0)) if (r.curtailed_kw > 0).any() else len(r.curtailed_kw)
    rebound_before_any_cut = float(r.rebound_kw[:first_cut].sum())
    ok = (bal <= TOL_KWH and oob == 0 and below_cut == 0 and demand_id <= 1e-9 and rb_tot <= rb_cap
          and rebound_before_any_cut == 0.0
          and abs(float(r.curtailed_kw.sum()) * DT_H - cut_tot) <= 1e-6
          and abs(float(r.rebound_kw.sum()) * DT_H - rb_tot) <= 1e-6)
    return {"energy_balance_max_abs_kwh": bal, "soc_out_of_bounds_blocks": oob, "soc_below_cutoff_blocks": below_cut,
            "demand_identity_max_abs_kw": demand_id, "rebound_kwh": rb_tot, "rebound_cap_kwh": rb_cap,
            "rebound_before_first_curtailment_kwh": rebound_before_any_cut, "ok": ok}


def arm_metrics2(sc: Flex2Scenario, world: World, plan: EventPlan, funnel: Funnel, r: ArmResult2) -> dict[str, Any]:
    fl, ctx = world.fleet, world.ctx
    H, S = fl.n, world.season_days
    W = ctx.gap_window.reshape(-1)
    nk = norm_k(sc, H)
    rating = sc.feeder.transformer_rating_kva * sc.feeder.power_factor
    cf = r.crit_flag
    inv, noinv = fl.has_inverter, ~fl.has_inverter
    hh_rg = cf[W].sum(axis=0) * DT_H
    loading = r.dt_load_kw / rating
    prosp_loading = r.dt_prosp_kw / rating
    wm = window_mask(plan, fl.dt, S)
    ready = readiness_targets(fl.nominal_kwh, fl.cutoff, fl.eta_inv, inv, world.backed_night_p90_kw, sc.policy)

    def per_k(mask: np.ndarray) -> float:
        return float(cf[W][:, mask].sum() * DT_H * 1000.0 / max(int(mask.sum()), 1) * 30.0 / S)

    out: dict[str, Any] = {
        "clhi_rg": float(cf[W].sum() * DT_H),
        "clhi_rg_k": float(cf[W].sum() * DT_H) * nk,
        "clhi_all_k": float(cf.sum() * DT_H) * nk,
        "clhi_rg_inverter_k": per_k(inv),
        "clhi_rg_no_inverter_k": per_k(noinv),
        "clhi_rg_by_segment_k": {n: per_k(fl.segment == s) for s, n in enumerate(SEGMENT_NAMES)},
        "critical_unserved_kwh_rg": float(r.crit_kwh_rg.sum()),
        "critical_unserved_kwh_rg_k": float(r.crit_kwh_rg.sum()) * nk,
        "critical_unserved_kwh_all": float(r.crit_kwh.sum()),
        "critical_unserved_kwh_rg_inverter": float(r.crit_kwh_rg[inv].sum()),
        "households_affected_rg": int((hh_rg > 0).sum()),
        "households_affected_rg_share": float((hh_rg > 0).mean()),
        "household_hours_rg_p90": float(np.percentile(hh_rg, 90)),
        "household_hours_rg_max": float(hh_rg.max()),
        "interruptions": interruption_events(world, r, W),
        "shed_dt_blocks_all": int((r.dt_cause == CAUSE_SHED).sum()),
        "shed_dt_blocks_rg": int((r.dt_cause == CAUSE_SHED)[W].sum()),
        "scheduled_off_dt_blocks": int(r.dt_sched_off.sum()),
        "overload_trips": len(r.trips),
        "trips_after_restoration": int(sum(t["after_restoration"] for t in r.trips)),
        "trip_dt_blocks": int((r.dt_cause == CAUSE_TRIP).sum()),
        "max_dt_loading_pct": float(loading.max() * 100.0),
        "max_dt_loading_pct_rg": float(loading[W].max() * 100.0) if W.any() else 0.0,
        "max_prospective_loading_pct": float(prosp_loading.max() * 100.0),
        "dt_loading_margin_pct": float((1.0 - loading.max()) * 100.0),
        "dt_blocks_over_rating": int((loading > 1.0).sum()),
        "dt_blocks_over_125pct": int((loading > 1.25).sum()),
        "dt_hours_over_rating": float((loading > 1.0).sum() * DT_H),
        "dt_peak_kw_in_windows": float(np.where(wm, r.dt_load_kw, 0.0).max()) if wm.any() else 0.0,
        "dt_import_kwh_in_windows": float(np.where(wm, r.dt_load_kw, 0.0).sum() * DT_H),
        "household_demand_exo_kwh_rg": float(r.demand_exo_kw[W].sum() * DT_H),
        "household_demand_kwh_rg": float(r.demand_kw[W].sum() * DT_H),
        "window_demand_exo_kwh": r.win_exo_kwh,
        "window_demand_kwh": r.win_kwh,
        "curtailed_kwh": float(r.curtailed_kwh.sum()),
        "rebound_kwh": float(r.rebound_kwh.sum()),
        "shifted_kwh": 0.0,  # no load-shifting policy is implemented (rebound is reported separately)
        "group_drawal_kwh_rg": float(r.group_kw[W].sum() * DT_H),
        "charge_kwh_total": float(r.charge_kw.sum() * DT_H),
        "battery_discharged_kwh": float(r.discharged_kwh.sum()),
        "battery_served_kwh": float(r.battery_served_kwh.sum()),
        "critical_first_outage_blocks": int(r.cf_blocks_outage.sum()),
        "inverter_blocks_below_readiness_share": float((r.soc[:, inv] < ready[None, inv] - 1e-9).mean())
        if inv.any() else 0.0,
        "min_soc": float(r.soc[:, inv].min()) if inv.any() else 1.0,
        "unserved_household_kwh": float(r.unserved_kwh.sum()),
        "advice_days": int(plan.event.any(axis=1).sum()),
        "system_event_days": int(plan.sys_event.sum()),
        "local_event_dt_days": int(plan.loc_event.sum()),
        "funnel": funnel.counts(),
        "homes_messaged": int(funnel.sent.any(axis=0).sum()),
        "homes_delivered": int(funnel.delivered.any(axis=0).sum()),
        "device_control_users": r.counters["device_control_users"],
        "medical_curtailment_requests": funnel.medical_curtail_requests,
        "deferral_home_blocks": r.counters["deferred_home_blocks"],
        "charge_control_commands": r.counters["charge_control_commands"],
        "gate_vetoes": r.counters["gate_vetoes"],
        "n_homes": H, "n_inverter": int(inv.sum()), "n_enrolled": int(fl.enrolled.sum()),
        "n_medical": int(fl.medical.sum()), "rg_blocks": int(W.sum()), "blocks": int(W.size),
    }
    return out


def paired_metrics2(sc: Flex2Scenario, world: World, plan: EventPlan, funnel: Funnel, base: ArmResult2,
                    arm: ArmResult2) -> dict[str, Any]:
    fl = world.fleet
    W = world.ctx.gap_window.reshape(-1)
    nk = norm_k(sc, fl.n)
    b_cf, a_cf = base.crit_flag[W], arm.crit_flag[W]
    ben, har = b_cf & ~a_cf, a_cf & ~b_cf
    benefit, harm = float(ben.sum() * DT_H), float(har.sum() * DT_H)
    clhi_b, clhi_a = float(b_cf.sum() * DT_H), float(a_cf.sum() * DT_H)
    effect = clhi_b - clhi_a
    hh_delta = (b_cf.sum(axis=0) - a_cf.sum(axis=0)) * DT_H
    hh_harm = har.sum(axis=0) * DT_H
    order = np.sort(hh_harm)[::-1]
    top = max(1, int(np.ceil(0.10 * fl.n)))
    mb, ma = base.dt_mains[:, fl.dt][W], arm.dt_mains[:, fl.dt][W]
    cb, ca = base.dt_cause[:, fl.dt][W], arm.dt_cause[:, fl.dt][W]
    ben_grid = ben & ~mb & ma
    har_grid = har & mb & ~ma
    attribution = {
        "benefit_grid_allocation_h": float((ben_grid & (cb == CAUSE_SHED)).sum() * DT_H),
        "benefit_grid_physical_h": float((ben_grid & (cb == CAUSE_TRIP)).sum() * DT_H),
        "benefit_grid_other_h": float((ben_grid & (cb != CAUSE_SHED) & (cb != CAUSE_TRIP)).sum() * DT_H),
        "benefit_battery_h": float((ben & ~mb & ~ma).sum() * DT_H),
        "harm_grid_allocation_h": float((har_grid & (ca == CAUSE_SHED)).sum() * DT_H),
        "harm_grid_physical_h": float((har_grid & (ca == CAUSE_TRIP)).sum() * DT_H),
        "harm_grid_other_h": float((har_grid & (ca != CAUSE_SHED) & (ca != CAUSE_TRIP)).sum() * DT_H),
        "harm_battery_h": float((har & ~mb & ~ma).sum() * DT_H),
    }
    attr_net = (sum(v for k, v in attribution.items() if k.startswith("benefit"))
                - sum(v for k, v in attribution.items() if k.startswith("harm")))
    rating = sc.feeder.transformer_rating_kva * sc.feeder.power_factor
    wm = window_mask(plan, fl.dt, world.season_days)
    inv = fl.has_inverter
    n_cut = int(funnel.curtail_act.sum())
    act_blocks = int(sum(max(int(e) - int(s), 0) for s, e in zip(funnel.cur_start[funnel.curtail_act],
                                                                funnel.cur_end[funnel.curtail_act], strict=True)))
    win_red = base.win_kwh - arm.win_kwh

    def grp(mask: np.ndarray, x: np.ndarray) -> float:
        return float(x[mask].sum() * 1000.0 / max(int(mask.sum()), 1) * 30.0 / world.season_days)

    bridge = {
        "baseline_window_demand_kwh": base.win_exo_kwh,
        "advised_curtailable_kwh": advised_curtailable_kwh(world, plan, funnel, arm.arm),
        "curtailed_kwh": float(arm.curtailed_kwh.sum()),
        "rebound_kwh": float(arm.rebound_kwh.sum()),
        "net_curtailed_kwh": float(arm.curtailed_kwh.sum() - arm.rebound_kwh.sum()),
        "shifted_kwh": 0.0,
        "window_demand_reduction_kwh": win_red,
        "window_hours_dt_mean": float(wm.sum() * DT_H / wm.shape[1]),
        "battery_served_change_kwh": float(arm.battery_served_kwh.sum() - base.battery_served_kwh.sum()),
        "battery_discharged_change_kwh": float(arm.discharged_kwh.sum() - base.discharged_kwh.sum()),
        "grid_import_change_kwh_rg": float((arm.group_kw - base.group_kw)[W].sum() * DT_H),
        "dt_import_change_kwh_in_windows": float(np.where(wm, arm.dt_load_kw - base.dt_load_kw, 0.0).sum() * DT_H),
        "dt_peak_change_kw": float(arm.dt_load_kw.max() - base.dt_load_kw.max()),
        "dt_prospective_peak_change_kw": float(arm.dt_prosp_kw.max() - base.dt_prosp_kw.max()),
        "shed_dt_blocks_change": int((arm.dt_cause == CAUSE_SHED).sum() - (base.dt_cause == CAUSE_SHED).sum()),
        "trip_change": len(arm.trips) - len(base.trips),
        "trip_dt_blocks_change": int((arm.dt_cause == CAUSE_TRIP).sum() - (base.dt_cause == CAUSE_TRIP).sum()),
        "critical_unserved_reduction_kwh_rg": float(base.crit_kwh_rg.sum() - arm.crit_kwh_rg.sum()),
        "clhi_rg_improvement_h": effect,
    }
    all_b, all_a = base.crit_flag, arm.crit_flag
    # New overload (H7): compare loading only on DT-blocks energised in BOTH arms. A DT that tripped in the baseline
    # but stays on in the arm carries load above rating it could not carry while off; counting those blocks as "new
    # overload" would punish an avoided trip (dev-phase finding, docs/prototype/03 Part II §B6).
    both_on = base.dt_mains & arm.dt_mains
    over_b = (base.dt_load_kw / rating > 1.0) & both_on
    over_a = (arm.dt_load_kw / rating > 1.0) & both_on
    return {
        "effect_all_k": float((all_b.sum() - all_a.sum()) * DT_H) * nk,
        "benefit_all_k": float((all_b & ~all_a).sum() * DT_H) * nk,
        "gross_harm_all_k": float((all_a & ~all_b).sum() * DT_H) * nk,
        "critical_kwh_all_improvement": float(base.crit_kwh.sum() - arm.crit_kwh.sum()),
        "clhi_rg_base": clhi_b, "clhi_rg_arm": clhi_a, "effect": effect,
        "effect_k": effect * nk, "benefit_k": benefit * nk, "gross_harm_k": harm * nk,
        "relative_improvement": effect / clhi_b if clhi_b > 0 else 0.0,
        "critical_kwh_rg_improvement": bridge["critical_unserved_reduction_kwh_rg"],
        "critical_kwh_rg_improvement_k": bridge["critical_unserved_reduction_kwh_rg"] * nk,
        "households_helped": int((hh_delta > 0).sum()), "households_harmed": int((hh_delta < 0).sum()),
        "households_unchanged": int((hh_delta == 0).sum()),
        "max_household_harm_h": float(hh_harm.max()),
        "harm_top10pct_share": float(order[:top].sum() / order.sum()) if order.sum() > 0 else 0.0,
        "inverter_homes_harmed": int(((hh_delta < 0) & inv).sum()),
        "attribution": attribution, "attribution_net_h": attr_net,
        "attribution_closes": abs(attr_net - effect) < 1e-9,
        "effect_inverter_k": grp(inv, hh_delta), "effect_no_inverter_k": grp(~inv, hh_delta),
        "effect_by_segment_k": {n: grp(fl.segment == s, hh_delta) for s, n in enumerate(SEGMENT_NAMES)},
        "window_demand_reduction_kwh": win_red,
        "window_demand_reduction_pct": 100.0 * win_red / base.win_exo_kwh if base.win_exo_kwh > 0 else 0.0,
        "kw_per_acting_home_event": float(arm.curtailed_kwh.sum() / (act_blocks * DT_H)) if act_blocks else 0.0,
        "acting_home_events": n_cut,
        "delivered_messages": int(funnel.delivered.sum()),
        "kwh_reduction_per_delivered_message": win_red / max(int(funnel.delivered.sum()), 1),
        "dt_max_loading_change_pct": float((arm.dt_load_kw.max() - base.dt_load_kw.max()) / rating * 100.0),
        "dt_blocks_over_rating_change": int((arm.dt_load_kw / rating > 1.0).sum()
                                            - (base.dt_load_kw / rating > 1.0).sum()),
        "new_over_rating_blocks": int((over_a & ~over_b).sum()),
        "relieved_over_rating_blocks": int((over_b & ~over_a).sum()),
        "over_rating_common_change": int(over_a.sum() - over_b.sum()),
        "scheduled_shedding_identical": bool(np.array_equal(arm.dt_sched_off, base.dt_sched_off)),
        "battery_side_harm_inverter_hh": float((har & ~mb & ~ma)[:, inv].sum() * DT_H),
        "bridge": bridge,
    }
