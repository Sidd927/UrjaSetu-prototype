"""protocol-v3 experiments (SIMULATED): every arm on identical world draws, paired with its own baseline.

Each arm is compared with a baseline that has the same physics and the same alert windows as the arm: the ``broad``
plan for the broad arms, the targeted (``local``) plan for the others. The two baselines are identical block for
block; only the window accounting differs (tested in every seed).

Metrics reuse the frozen v2 ``arm_metrics2`` and ``paired_metrics2`` and then replace every loading metric with one
computed from each DT's own rating, and the energy bridge with one that closes (curtailed = returned + forgone + still
pending). Results are written only through the lab's safe writer.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from ..flex.config import DT_H
from ..flex.world import WORLD_VERSION, make_world
from ..flex2.economics import EconAssumptions11
from ..flex2.engine import ArmResult2
from ..flex2.events import EventPlan, forecast_skill
from ..flex2.experiment import _stat
from ..flex2.experiment import code_fingerprint as v2_fingerprint
from ..flex2.household import CH_IVR, CH_SMS, Behaviour, Funnel, empty_funnel, make_behaviour, run_funnel
from ..flex2.metrics import TOL_KWH, advised_curtailable_kwh, arm_metrics2, norm_k, paired_metrics2
from ..flex2.regimes import scheduled_shedding
from . import FLEX3_ENGINE_VERSION, GATE_VERSION, PROTOCOL_VERSION, SIMULATION_LABEL
from .config import ARMS3, HOUSEHOLD_ARMS, LOCAL_PLAN_ARMS, SPECIFIC_ARMS, Flex3Scenario
from .engine import simulate3
from .planning import plan3, restart_guidance
from .seeds import check_seeds3

FLEX3_DIR = Path(__file__).resolve().parent
# Modules whose code can change a flex-3.0 result (the CLI and the Phase B diagnosis are excluded).
ENGINE_MODULES3 = ("__init__.py", "config.py", "planning.py", "engine.py", "experiment.py", "gate.py", "seeds.py",
                  "suite.py")
ECON = EconAssumptions11()


def code_fingerprint3() -> str:
    """flex-3.0 modules plus the frozen v2 fingerprint (which covers the v1 modules v2 imports)."""
    h = hashlib.sha256()
    for name in ENGINE_MODULES3:
        h.update(f"flex3/{name}".encode())
        h.update((FLEX3_DIR / name).read_bytes())
    h.update(f"flex2:{v2_fingerprint()}".encode())
    return h.hexdigest()[:16]


def versions3() -> dict[str, str]:
    return {"engine": FLEX3_ENGINE_VERSION, "protocol": PROTOCOL_VERSION, "gate": GATE_VERSION,
            "world": WORLD_VERSION, "v2_fingerprint": v2_fingerprint(), "code_fingerprint": code_fingerprint3()}


def same_run(a: ArmResult2, b: ArmResult2) -> bool:
    return bool(np.array_equal(a.crit_flag, b.crit_flag) and np.array_equal(a.dt_cause, b.dt_cause)
                and np.array_equal(a.soc, b.soc) and np.array_equal(a.demand_kw, b.demand_kw)
                and np.array_equal(a.dt_load_kw, b.dt_load_kw))


def cap_violations(sent: np.ndarray, per_week: int, per_month: int) -> int:
    """Home-windows in which more messages were sent than the caps allow (7 and 30 consecutive days)."""
    c = np.vstack([np.zeros((1, sent.shape[1]), dtype=np.int64), np.cumsum(sent.astype(np.int64), axis=0)])
    bad = 0
    for span, cap in ((7, per_week), (30, per_month)):
        n = min(span, sent.shape[0])
        roll = c[n:] - c[:-n]
        bad += int((roll > cap).sum())
    return bad


def _loading_metrics(sc3: Flex3Scenario, world: Any, r: ArmResult2) -> dict[str, Any]:
    rating = sc3.ratings_kw()
    W = world.ctx.gap_window.reshape(-1)
    loading = r.dt_load_kw / rating
    prosp = r.dt_prosp_kw / rating
    return {"max_dt_loading_pct": float(loading.max() * 100.0),
            "max_dt_loading_pct_rg": float(loading[W].max() * 100.0) if W.any() else 0.0,
            "max_prospective_loading_pct": float(prosp.max() * 100.0),
            "dt_loading_margin_pct": float((1.0 - loading.max()) * 100.0),
            "dt_blocks_over_rating": int((loading > 1.0).sum()),
            "dt_blocks_over_125pct": int((loading > 1.25).sum()),
            "dt_hours_over_rating": float((loading > 1.0).sum() * DT_H),
            "trips_by_dt": np.bincount([t["dt"] for t in r.trips], minlength=len(rating)).astype(int).tolist()}


def arm_metrics3(sc3: Flex3Scenario, world: Any, plan: EventPlan, funnel: Funnel, beh: Behaviour,
                 r: ArmResult2) -> dict[str, Any]:
    fl, S = world.fleet, world.season_days
    am = arm_metrics2(sc3.base, world, plan, funnel, r)
    am.update(_loading_metrics(sc3, world, r))
    sent = funnel.sent
    rating = sc3.ratings_kw()
    weak = np.isin(fl.dt, np.flatnonzero(rating == rating.min()))
    sms = int((sent & (beh.channel == CH_SMS)[None, :]).sum())
    ivr = int((sent & (beh.channel == CH_IVR)[None, :]).sum())
    adv = sc3.base.advisory
    am.update({
        "messages_sent_by_channel": {"SMS": sms, "IVR": ivr},
        "messages_total": int(sent.sum()),
        "messages_per_home_month": float(sent.sum()) / fl.n * 30.0 / S,
        "messages_to_lowest_rated_dt": int(sent[:, weak].sum()) if not sc3.uniform_rating() else None,
        "programme_homes": int(sent.any(axis=0).sum()),
        "cap_violations": cap_violations(sent, adv.cap_per_week, adv.cap_per_month),
        "alert_dt_days": int(plan.event.sum()),
        "fast_restore_dt_days": int(r.counters.get("operator_fast_restore_dt_days", 0)),
        "annual_cost_inr": float(ECON.platform_inr_per_home_yr * int(sent.any(axis=0).sum())
                                 + (sms * ECON.sms_inr_per_message + ivr * ECON.ivr_inr_per_call)
                                 * ECON.stressed_months_per_year * 30.0 / S),
    })
    return am


def bridge3(world: Any, plan: EventPlan, funnel: Funnel, base: ArmResult2, r: ArmResult2,
            v2_bridge: dict[str, Any]) -> dict[str, Any]:
    arm = r.arm
    cut = float(r.curtailed_kwh.sum())
    ret = float(r.rebound_kwh.sum())
    forgone, pending = float(r.counters["forgone_kwh"]), float(r.counters["pending_kwh"])
    specific = arm in SPECIFIC_ARMS
    b = dict(v2_bridge)
    b.update({
        "advised_curtailable_kwh": advised_curtailable_kwh(world, plan, funnel, "curtail")
        if arm in HOUSEHOLD_ARMS else 0.0,
        "curtailed_kwh": cut, "returned_kwh": ret,
        "rebound_kwh": 0.0 if specific else ret,     # generic advice: returning energy is rebound
        "shifted_kwh": ret if specific else 0.0,     # load-specific advice: deferred tasks, i.e. shifted load
        "returned_at_advised_time_kwh": float(r.counters["returned_at_advised_time_kwh"]),
        "forgone_kwh": forgone, "pending_kwh": pending,
        "net_curtailed_kwh": cut - ret,
        "closure_kwh": cut - ret - forgone - pending,
    })
    return b


def paired_metrics3(sc3: Flex3Scenario, world: Any, plan: EventPlan, funnel: Funnel, base: ArmResult2,
                    r: ArmResult2) -> dict[str, Any]:
    fl = world.fleet
    pm = paired_metrics2(sc3.base, world, plan, funnel, base, r)
    rating = sc3.ratings_kw()
    lb, la = base.dt_load_kw / rating, r.dt_load_kw / rating
    both_on = base.dt_mains & r.dt_mains
    over_b, over_a = (lb > 1.0) & both_on, (la > 1.0) & both_on
    W = world.ctx.gap_window.reshape(-1)
    hh_delta = (base.crit_flag[W].sum(axis=0) - r.crit_flag[W].sum(axis=0)) * DT_H
    pm.update({
        "dt_max_loading_change_pct": float((la.max() - lb.max()) * 100.0),
        "dt_blocks_over_rating_change": int((la > 1.0).sum() - (lb > 1.0).sum()),
        "new_over_rating_blocks": int((over_a & ~over_b).sum()),
        "relieved_over_rating_blocks": int((over_b & ~over_a).sum()),
        "over_rating_common_change": int(over_a.sum() - over_b.sum()),
        "max_household_net_loss_h": float(max(0.0, -float(hh_delta.min()))),
        "effect_unnormalised_h": float(pm["effect"]),
        "annual_avoided_h": float(pm["effect"]) * 30.0 / world.season_days * ECON.stressed_months_per_year,
        "trip_change_by_dt": (np.bincount([t["dt"] for t in r.trips], minlength=len(rating))
                              - np.bincount([t["dt"] for t in base.trips], minlength=len(rating))).astype(int).tolist(),
        "n_homes": int(fl.n),
    })
    pm["bridge"] = bridge3(world, plan, funnel, base, r, pm["bridge"])
    pm["bridge"]["trip_change"] = len(r.trips) - len(base.trips)
    return pm


def invariants3(world: Any, r: ArmResult2, sc3: Flex3Scenario) -> dict[str, Any]:
    fl = world.fleet
    bal = float(np.abs(r.e0 + r.stored_kwh - r.discharged_kwh - r.e_end).max())
    cut = np.where(fl.has_inverter, fl.cutoff, 0.0)
    below_cut = int(((r.soc < cut[None, :] - 1e-6) & fl.has_inverter[None, :]).sum())
    oob = int(((r.soc < -1e-6) | (r.soc > 1 + 1e-6)).sum())
    demand_id = float(np.abs(r.demand_kw - (r.demand_exo_kw - r.curtailed_kw + r.rebound_kw)).max())
    cut_tot, ret_tot = float(r.curtailed_kwh.sum()), float(r.rebound_kwh.sum())
    share = float(r.counters.get("return_share", 0.0))
    first_cut = int(np.argmax(r.curtailed_kw > 0)) if (r.curtailed_kw > 0).any() else len(r.curtailed_kw)
    closure = cut_tot - ret_tot - float(r.counters["forgone_kwh"]) - float(r.counters["pending_kwh"])
    ok = (bal <= TOL_KWH and oob == 0 and below_cut == 0 and demand_id <= 1e-9
          and ret_tot <= share * cut_tot + TOL_KWH and float(r.rebound_kw[:first_cut].sum()) == 0.0
          and abs(closure) <= TOL_KWH and (r.arm in HOUSEHOLD_ARMS or cut_tot == 0.0))
    return {"energy_balance_max_abs_kwh": bal, "soc_out_of_bounds_blocks": oob, "soc_below_cutoff_blocks": below_cut,
            "demand_identity_max_abs_kw": demand_id, "returned_kwh": ret_tot, "return_cap_kwh": share * cut_tot,
            "bridge_closure_kwh": closure, "ok": bool(ok)}


def _plan_counts(plan: EventPlan) -> dict[str, Any]:
    return {"alert_dt_days": int(plan.event.sum()), "system_event_days": int(plan.sys_event.sum()),
            "local_event_dt_days": int(plan.loc_event.sum()),
            "window_blocks_mean": float(np.mean([e - s for s, e in plan.win.reshape(-1, 2) if s >= 0]))
            if plan.event.any() else 0.0}


def run_seed3(body: dict[str, Any], seed: int, arms: Sequence[str]) -> dict[str, Any]:
    sc3 = Flex3Scenario.model_validate(body).with_seed(seed)
    sc = sc3.base
    world = make_world(sc.v1_view())
    fp0 = world.fingerprint()
    fl, S = world.fleet, world.season_days
    beh = make_behaviour(sc, fl, S)
    sched = scheduled_shedding(sc.regime.mode, world.ctx, world.fault, sc.feeder.n_transformers, sc.regime.dcl_group)
    plans = {"broad": plan3(sc3, world, "broad"), "local": plan3(sc3, world, "local")}
    guides = {k: restart_guidance(sc3, world, p) for k, p in plans.items()}
    f0 = empty_funnel(S, fl.n)
    bases = {k: simulate3(sc3, world, beh, plans[k], f0, sched, "baseline", guides[k]) for k in plans}
    out: dict[str, Any] = {"seed": seed, "world_fingerprint": fp0, "arms": {}, "paired": {}, "invariants": {},
                           "plans": {k: _plan_counts(p) for k, p in plans.items()},
                           "baselines_identical": same_run(bases["broad"], bases["local"])}
    out["arms"]["baseline"] = arm_metrics3(sc3, world, plans["broad"], f0, beh, bases["broad"])
    out["invariants"]["baseline"] = invariants3(world, bases["broad"], sc3)
    skill = forecast_skill(sc, world, plans["local"], bases["local"].trips)
    out["forecast_skill_local"] = skill["local"]
    for arm in arms:
        if arm == "baseline":
            continue
        if arm not in ARMS3:
            raise ValueError(f"unknown flex-3.0 arm {arm!r}")
        key = "local" if arm in LOCAL_PLAN_ARMS else "broad"
        plan, base = plans[key], bases[key]
        funnel = run_funnel(sc, fl, beh, plan, "curtail") if arm in HOUSEHOLD_ARMS else f0
        r = simulate3(sc3, world, beh, plan, funnel, sched, arm, guides[key])
        am = arm_metrics3(sc3, world, plan, funnel, beh, r)
        pm = paired_metrics3(sc3, world, plan, funnel, base, r)
        pm["identical_to_baseline"] = same_run(base, r)
        pm["plan"] = key
        out["arms"][arm] = am
        out["paired"][arm] = pm
        out["invariants"][arm] = invariants3(world, r, sc3)
    out["world_unchanged"] = world.fingerprint() == fp0
    return out


def summarise_arm3(per_seed: list[dict[str, Any]], arm: str) -> dict[str, Any]:
    P = [s["paired"][arm] for s in per_seed]
    A = [s["arms"][arm] for s in per_seed]
    B = [s["arms"]["baseline"] for s in per_seed]
    base_k = np.array([b["clhi_rg_k"] for b in B])
    eff_k = np.array([p["effect_k"] for p in P])
    ben = float(np.mean([p["benefit_k"] for p in P]))
    harm = float(np.mean([p["gross_harm_k"] for p in P]))
    cost = np.array([a["annual_cost_inr"] for a in A])
    avoided = np.array([p["annual_avoided_h"] for p in P])
    msgs_weak = [a["messages_to_lowest_rated_dt"] for a in A]
    msgs = [a["messages_total"] for a in A]
    br = [p["bridge"] for p in P]

    def ratio_ci() -> list[float | None] | None:
        """Bootstrap interval of the cost ratio; an upper bound is None when some resamples avoid nothing."""
        if avoided.mean() <= 0:
            return None
        rng = np.random.default_rng(20261223)
        idx = rng.integers(0, len(P), (10_000, len(P)))
        num, den = cost[idx].mean(axis=1), avoided[idx].mean(axis=1)
        v = np.where(den > 0, num / np.where(den > 0, den, 1.0), np.inf)
        lo, hi = (float(np.percentile(v, q, method="nearest")) for q in (2.5, 97.5))
        return [lo if np.isfinite(lo) else None, hi if np.isfinite(hi) else None]

    return {
        "n_seeds": len(P),
        "clhi_rg_k_baseline_mean": float(base_k.mean()),
        "improvement_k": _stat(eff_k),
        "relative_improvement": float(eff_k.mean() / base_k.mean()) if base_k.mean() > 0 else 0.0,
        "benefit_k_mean": ben, "gross_harm_k_mean": harm,
        "harm_to_benefit": harm / ben if ben > 0 else None,
        "seeds_with_any_gross_harm_share": float(np.mean([p["gross_harm_k"] > 0 for p in P])),
        "households_harmed_mean": float(np.mean([p["households_harmed"] for p in P])),
        "households_harmed_max": int(max(p["households_harmed"] for p in P)),
        "harmed_share_mean": float(np.mean([p["households_harmed"] / p["n_homes"] for p in P])),
        "max_household_net_loss_h": float(max(p["max_household_net_loss_h"] for p in P)),
        "battery_side_harm_seeds_share": float(np.mean([p["battery_side_harm_inverter_hh"] > 0 for p in P])),
        "trip_change": _stat([p["bridge"]["trip_change"] for p in P]),
        "trips_baseline_mean": float(np.mean([b["overload_trips"] for b in B])),
        "trip_change_by_dt_mean": np.mean([p["trip_change_by_dt"] for p in P], axis=0).tolist(),
        "over_rating_common_change": _stat([p["over_rating_common_change"] for p in P]),
        "window_demand_reduction_pct": _stat([p["window_demand_reduction_pct"] for p in P]),
        "effect_by_segment_k": {s: float(np.mean([p["effect_by_segment_k"][s] for p in P]))
                                for s in ("LOW", "MIDDLE", "HIGHER")},
        "attribution_mean_h": {k: float(np.mean([p["attribution"][k] for p in P])) for k in P[0]["attribution"]},
        "bridge_mean": {k: float(np.mean([b[k] for b in br])) for k in br[0] if isinstance(br[0][k], (int, float))},
        "bridge_closure_max_abs_kwh": float(max(abs(b["closure_kwh"]) for b in br)),
        "scheduled_shedding_identical_all": all(p["scheduled_shedding_identical"] for p in P),
        "identical_to_baseline_all": all(p["identical_to_baseline"] for p in P),
        "medical_curtailment_requests_total": int(sum(a["medical_curtailment_requests"] for a in A)),
        "cap_violations_total": int(sum(a["cap_violations"] for a in A)),
        "messages_per_home_month_mean": float(np.mean([a["messages_per_home_month"] for a in A])),
        "messages_to_lowest_rated_dt_share": (float(sum(msgs_weak)) / max(sum(msgs), 1)
                                              if all(m is not None for m in msgs_weak) and sum(msgs) > 0 else None),
        "programme_homes_mean": float(np.mean([a["programme_homes"] for a in A])),
        "funnel_mean": {k: float(np.mean([a["funnel"][k] for a in A])) for k in A[0]["funnel"]},
        "alert_dt_days_mean": float(np.mean([a["alert_dt_days"] for a in A])),
        "annual_cost_inr_mean": float(cost.mean()),
        "annual_avoided_h_mean": float(avoided.mean()),
        "cost_per_avoided_h": float(cost.mean() / avoided.mean()) if avoided.mean() > 0 else None,
        "cost_per_avoided_h_ci95": ratio_ci(),
        "invariants_ok_all": all(s["invariants"][arm]["ok"] for s in per_seed),
    }


def pmap_seeds(tasks: Sequence[tuple[dict[str, Any], int, tuple[str, ...]]],
               workers: int | None = None) -> list[dict[str, Any]]:
    """Run (scenario body, seed, arms) tasks, in parallel unless workers == 1; results keep the task order."""
    workers = workers or max(1, min(len(tasks), (os.cpu_count() or 2) - 1))
    if workers == 1:
        return [run_seed3(b, s, a) for b, s, a in tasks]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(run_seed3, *zip(*tasks, strict=True), chunksize=1))


def run_experiment3(sc3: Flex3Scenario, seeds: Sequence[int], purpose: str, arms: Sequence[str] = ARMS3,
                    workers: int | None = None, keep_per_seed: bool = False) -> dict[str, Any]:
    seeds = check_seeds3(seeds, purpose)
    body = sc3.model_dump(mode="json")
    per_seed = pmap_seeds([(body, s, tuple(arms)) for s in seeds], workers)
    return assemble3(sc3, seeds, purpose, arms, per_seed, keep_per_seed)


def assemble3(sc3: Flex3Scenario, seeds: Sequence[int], purpose: str, arms: Sequence[str],
              per_seed: list[dict[str, Any]], keep_per_seed: bool = False) -> dict[str, Any]:
    n = sc3.base.feeder.n_transformers
    res: dict[str, Any] = {
        "label": SIMULATION_LABEL, "purpose": purpose, "scenario_name": sc3.name, "description": sc3.description,
        "config_hash": sc3.config_hash(), "seeds": [seeds[0], seeds[-1]], "n_seeds": len(seeds), "arms": list(arms),
        "ratings_kva": sc3.ratings_kva().tolist(), "regime": sc3.base.regime.mode,
        "compliance": sc3.base.advisory.compliance,
        "policy": sc3.policy.model_dump(), "assumptions": sc3.assumptions.model_dump(),
        "baseline": {"clhi_rg_k": _stat([s["arms"]["baseline"]["clhi_rg_k"] for s in per_seed]),
                     "overload_trips": _stat([s["arms"]["baseline"]["overload_trips"] for s in per_seed]),
                     "trips_per_dt_day": float(np.mean([s["arms"]["baseline"]["overload_trips"] for s in per_seed]))
                     / (n * sc3.base.season_days),
                     "trips_by_dt_mean": np.mean([s["arms"]["baseline"]["trips_by_dt"] for s in per_seed],
                                                 axis=0).tolist()},
        "plans_mean": {k: {m: float(np.mean([s["plans"][k][m] for s in per_seed])) for m in per_seed[0]["plans"][k]}
                       for k in per_seed[0]["plans"]},
        "baselines_identical_all": all(s["baselines_identical"] for s in per_seed),
        "world_unchanged_all": all(s["world_unchanged"] for s in per_seed),
        "forecast_local": {m: int(sum(s["forecast_skill_local"][m] for s in per_seed))
                           for m in ("alert_dt_days", "trip_dt_days", "hits", "misses", "false_alarms")},
        "summary": {a: summarise_arm3(per_seed, a) for a in arms if a != "baseline"},
        "invariant_failures": [(s["seed"], a) for s in per_seed for a, v in s["invariants"].items() if not v["ok"]],
        "versions": versions3(),
        "normalisation": {"per_1000_homes_per_30_days": norm_k(sc3.base, 400)},
    }
    fl_h = res["forecast_local"]
    res["forecast_local"]["pod"] = fl_h["hits"] / (fl_h["hits"] + fl_h["misses"]) if fl_h["hits"] + fl_h["misses"] else None
    res["forecast_local"]["far"] = (fl_h["false_alarms"] / (fl_h["hits"] + fl_h["false_alarms"])
                                    if fl_h["hits"] + fl_h["false_alarms"] else None)
    res["per_seed_effect_k"] = {a: [round(float(s["paired"][a]["effect_k"]), 6) for s in per_seed]
                                for a in arms if a != "baseline"}
    if keep_per_seed:
        res["per_seed"] = per_seed
    return res
