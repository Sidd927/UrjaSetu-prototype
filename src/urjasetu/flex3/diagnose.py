"""Phase B diagnosis of the frozen v2 engine on weak DTs (diagnostic-v3; SIMULATED, synthetic inputs).

Why did broad advice (v2 arm A) on weak 63 kVA DTs help on average but leave some homes worse off, and why is the
demand cut so small? This module re-runs the *frozen* v2 code unchanged on the Phase 3 diagnostic seeds and
decomposes, per seed:

1. trips: avoided, added and moved trips, their timing against the DT-day advisory window, and whether the arm's
   prospective DT load was higher than the baseline's when an added trip fired (rebound) or not (a DT kept on by an
   avoided trip, which then tripped later);
2. harm: the arm's new trip-outage household-hours inside the renewable-gap window, split by that trip class;
3. avoidability: for each baseline trip, the reduction in DT load that would have reset the protection at that time,
   against what the arm delivered on that DT and against the DT's whole curtailable household load;
4. the demand-reduction ceiling: the funnel, the share of window home-blocks with an acting home, and the share of
   the acting home's load that was cut;
5. how the baseline's critical-load interruption hours split between utility shedding, trips and faults.

No v2 parameter is changed, except in the explicitly named trip-model sensitivity variants.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np

from ..flex.config import BLOCKS_PER_DAY, DT_H
from ..flex.world import make_world
from ..flex2.config import Flex2Scenario, scenario2_with
from ..flex2.engine import CAUSE_FAULT, CAUSE_SHED, CAUSE_TRIP, simulate2
from ..flex2.events import plan_events
from ..flex2.experiment import run_seed2
from ..flex2.household import FRIDGE_KW_BY_SEGMENT, make_behaviour, run_funnel
from ..flex2.metrics import norm_k, paired_metrics2
from ..flex2.regimes import scheduled_shedding
from ..flex2.scenarios import named2
from . import DIAGNOSTIC_VERSION, SIMULATION_LABEL
from .seeds import check_seeds3

# Trip-model sensitivity variants (scenario overrides on V8; the v2 code is unchanged).
TRIP_VARIANTS: dict[str, dict[str, Any]] = {
    "v2 default: 125% for 1 h or 150% at once; out 1 h": {},
    "fuse-like: 140% for 1 h or 160% at once": {"feeder": {"sustained_overload_ratio": 1.40,
                                                            "overload_trip_ratio": 1.60}},
    "slower: 125% for 2 h": {"feeder": {"sustained_overload_blocks": 8}},
    "longer restoration: out 2 h": {"feeder": {"trip_restore_blocks": 8}},
    "no cold-load pickup": {"feeder": {"cold_load_factor": 1.0}},
    "every understanding home acts (compliance 100%)": {"advisory": {"compliance": 1.0}},
}


def _where(plan: Any, day: int, dt: int, block: int, rb_blocks: int) -> str:
    ws, we = (int(x) for x in plan.win[day, dt])
    if ws < 0:
        return "no_advice_that_day"
    if block < ws:
        return "before_window"
    if block < we:
        return "inside_window"
    if block < we + rb_blocks:
        return "rebound_period"
    return "later"


def diagnose_seed(body: dict[str, Any], seed: int) -> dict[str, Any]:
    sc = Flex2Scenario.model_validate(body).with_seed(seed)
    world = make_world(sc.v1_view())
    fl, fd, adv = world.fleet, sc.feeder, sc.advisory
    n_dt, T = fd.n_transformers, world.season_days * BLOCKS_PER_DAY
    rating = fd.transformer_rating_kva * fd.power_factor
    beh = make_behaviour(sc, fl, world.season_days)
    plan = plan_events(sc, world)
    sched = scheduled_shedding(sc.regime.mode, world.ctx, world.fault, n_dt, sc.regime.dcl_group)
    f0 = run_funnel(sc, fl, beh, plan, "baseline")
    base = simulate2(sc, world, beh, plan, f0, sched, "baseline")
    fa = run_funnel(sc, fl, beh, plan, "curtail")
    arm = simulate2(sc, world, beh, plan, fa, sched, "curtail")
    pm = paired_metrics2(sc, world, plan, fa, base, arm)
    nk = norm_k(sc, fl.n)
    W = world.ctx.gap_window.reshape(-1)
    rbk = adv.rebound_blocks

    def instant(r: Any, t: int, k: int) -> bool:
        return bool(r.dt_prosp_kw[t, k] / rating > fd.overload_trip_ratio)

    def run_blocks(r: Any, t: int, k: int) -> list[int]:
        return [t] if instant(r, t, k) else list(range(max(0, t - fd.sustained_overload_blocks + 1), t + 1))

    bk = {(int(x["t"]), int(x["dt"])): x for x in base.trips}
    ak = {(int(x["t"]), int(x["dt"])): x for x in arm.trips}
    avoided_keys = set(bk) - set(ak)
    added_keys = set(ak) - set(bk)
    dprosp = arm.dt_prosp_kw - base.dt_prosp_kw  # + : the arm loads the DT more than the baseline
    base_by_dd: dict[tuple[int, int], list[int]] = {}
    for x in base.trips:
        base_by_dd.setdefault((int(x["day"]), int(x["dt"])), []).append(int(x["t"]))

    def added_class(t: int, k: int, day: int) -> str:
        gone = [tb for tb in base_by_dd.get((day, k), []) if (tb, k) in avoided_keys]
        timing = "new_trip" if not gone else ("moved_later" if min(gone) < t else "moved_earlier")
        higher = bool((dprosp[run_blocks(arm, t, k), k] > 1e-9).any())
        return f"{timing}|{'arm_load_higher' if higher else 'arm_load_not_higher'}"

    # harm and benefit household-hours inside W, attributed to the trip that caused the outage
    har = arm.crit_flag & ~base.crit_flag
    ben = base.crit_flag & ~arm.crit_flag
    mb, ma = base.dt_mains[:, fl.dt], arm.dt_mains[:, fl.dt]
    harm_by_class: dict[str, float] = {}
    added_rows = []
    for (t0, k) in sorted(added_keys):
        x = ak[(t0, k)]
        cls = added_class(t0, k, int(x["day"]))
        homes = fl.dt == k
        hours = 0.0
        for t in range(t0, min(T, t0 + fd.trip_restore_blocks)):
            if W[t]:
                hours += float((har[t] & homes & mb[t] & ~ma[t]).sum()) * DT_H
        harm_by_class[cls] = harm_by_class.get(cls, 0.0) + hours * nk
        added_rows.append({"class": cls, "where": _where(plan, int(x["day"]), k, int(x["block"]), rbk),
                           "after_restoration": int(x["after_restoration"]), "kind": "instant" if instant(arm, t0, k)
                           else "sustained", "harm_k": hours * nk})
    benefit_avoided_k = 0.0
    for (t0, k) in avoided_keys:
        homes = fl.dt == k
        for t in range(t0, min(T, t0 + fd.trip_restore_blocks)):
            if W[t]:
                benefit_avoided_k += float((ben[t] & homes & ~mb[t] & ma[t]).sum()) * DT_H * nk

    # avoidability of each baseline trip
    P = world.total_kw
    crit = np.minimum(fl.critical_kw[None, :, None], P)
    curtail = np.maximum(P - crit - FRIDGE_KW_BY_SEGMENT[fl.segment][None, :, None], 0.0)
    curt_dt = np.stack([curtail[:, fl.dt == k, :].sum(axis=1) for k in range(n_dt)], axis=-1).reshape(T, n_dt)
    base_rows = []
    for (t, k), x in sorted(bk.items()):
        inst = instant(base, t, k)
        blocks = run_blocks(base, t, k)
        thr = (fd.overload_trip_ratio if inst else fd.sustained_overload_ratio) * rating
        need = base.dt_prosp_kw[blocks, k] - thr
        b_star = blocks[int(np.argmin(need))]
        base_rows.append({
            "kind": "instant" if inst else "sustained", "after_restoration": int(x["after_restoration"]),
            "where": _where(plan, int(x["day"]), k, int(x["block"]), rbk), "in_gap_window": bool(W[t]),
            "hour": int(x["block"]) // 4, "loading_pct": float(x["loading_pct"]),
            "need_pct": float(100.0 * need.min() / rating),
            "arm_reduction_pct": float(-100.0 * dprosp[b_star, k] / rating),
            "curtailable_ceiling_pct": float(100.0 * curt_dt[b_star, k] / rating),
            "avoided": (t, k) in avoided_keys})

    # demand-reduction ceiling
    c = fa.counts()
    win = plan.win[:, fl.dt, :]
    win_blocks = int(np.where(fa.requested, win[:, :, 1] - win[:, :, 0], 0).sum())
    act = fa.curtail_act
    act_blocks = int(np.where(act, fa.cur_end - fa.cur_start, 0).sum())
    exo_act, curt_act = 0.0, 0.0
    for d, h in zip(*np.nonzero(act), strict=True):
        s, e = int(fa.cur_start[d, h]), int(fa.cur_end[d, h])
        exo_act += float(P[d, h, s:e].sum()) * DT_H
        curt_act += float(curtail[d, h, s:e].sum()) * DT_H
    cut = float(arm.curtailed_kwh.sum())
    win_red = float(base.win_kwh - arm.win_kwh)

    # baseline critical-load interruption hours in W by cause
    cf = base.crit_flag[W]
    cause = base.dt_cause[:, fl.dt][W]
    by_cause = {n: float((cf & (cause == code)).sum()) * DT_H * nk
                for n, code in (("utility_shedding", CAUSE_SHED), ("overload_trip", CAUSE_TRIP),
                                ("fault", CAUSE_FAULT))}
    return {
        "seed": seed,
        "paired": {k: pm[k] for k in ("effect_k", "benefit_k", "gross_harm_k", "households_harmed",
                                      "households_helped", "max_household_harm_h", "window_demand_reduction_pct",
                                      "new_over_rating_blocks", "over_rating_common_change")}
        | {"attribution": pm["attribution"], "trip_change": pm["bridge"]["trip_change"]},
        "trips": {"baseline": len(bk), "arm": len(ak), "avoided": len(avoided_keys), "added": len(added_keys)},
        "baseline_trips": base_rows, "added_trips": added_rows,
        "harm_k_by_added_trip_class": harm_by_class, "benefit_k_from_avoided_trips": benefit_avoided_k,
        "funnel": c, "window_home_blocks": win_blocks, "acting_home_blocks": act_blocks,
        "acting_load_kwh": exo_act, "acting_curtailable_kwh": curt_act, "curtailed_kwh": cut,
        "rebound_kwh": float(arm.rebound_kwh.sum()), "window_demand_kwh": float(base.win_exo_kwh),
        "window_reduction_kwh": win_red,
        "baseline_clhi_rg_k_by_cause": by_cause, "baseline_clhi_rg_k": float(cf.sum()) * DT_H * nk,
    }


def _share(rows: list[dict[str, Any]], pred: Any) -> float | None:
    return float(np.mean([bool(pred(r)) for r in rows])) if rows else None


def _q(x: Sequence[float]) -> dict[str, float] | None:
    if not len(x):
        return None
    a = np.asarray(x, dtype=float)
    return {f"p{p}": float(np.percentile(a, p)) for p in (10, 25, 50, 75, 90)} | {"mean": float(a.mean())}


def aggregate(per: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(per)
    base_rows = [r for s in per for r in s["baseline_trips"]]
    added_rows = [r for s in per for r in s["added_trips"]]
    mean = lambda key: float(np.mean([s["paired"][key] for s in per]))  # noqa: E731
    harm = float(np.mean([s["paired"]["gross_harm_k"] for s in per]))
    benefit = float(np.mean([s["paired"]["benefit_k"] for s in per]))
    classes = sorted({k for s in per for k in s["harm_k_by_added_trip_class"]})
    funnel_keys = ("requested", "no_channel", "opted_out", "capped", "sent", "delivered", "understood", "engaged",
                   "curtail_act")
    fsum = {k: int(sum(s["funnel"][k] for s in per)) for k in funnel_keys}
    act_load = sum(s["acting_load_kwh"] for s in per)
    return {
        "n_seeds": n,
        "effect_k_mean": mean("effect_k"), "benefit_k_mean": benefit, "gross_harm_k_mean": harm,
        "harm_to_benefit": harm / benefit if benefit > 0 else None,
        "seeds_with_any_gross_harm_share": float(np.mean([s["paired"]["gross_harm_k"] > 0 for s in per])),
        "seeds_with_a_net_harmed_home_share": float(np.mean([s["paired"]["households_harmed"] > 0 for s in per])),
        "households_harmed_max": int(max(s["paired"]["households_harmed"] for s in per)),
        "households_harmed_mean": mean("households_harmed"), "households_helped_mean": mean("households_helped"),
        "max_household_harm_h_max": float(max(s["paired"]["max_household_harm_h"] for s in per)),
        "window_demand_reduction_pct_mean": mean("window_demand_reduction_pct"),
        "trips_per_seed": {k: float(np.mean([s["trips"][k] for s in per])) for k in ("baseline", "arm", "avoided",
                                                                                  "added")},
        "baseline_trips": {
            "n": len(base_rows),
            "instant_share": _share(base_rows, lambda r: r["kind"] == "instant"),
            "after_restoration_share": _share(base_rows, lambda r: r["after_restoration"]),
            "in_gap_window_share": _share(base_rows, lambda r: r["in_gap_window"]),
            "where": {w: _share(base_rows, lambda r, w=w: r["where"] == w) for w in (
                "no_advice_that_day", "before_window", "inside_window", "rebound_period", "later")},
            "hour_of_day": {h: int(sum(r["hour"] == h for r in base_rows)) for h in range(24)
                            if any(r["hour"] == h for r in base_rows)},
            "need_pct": _q([r["need_pct"] for r in base_rows]),
            "need_within_5pct_share": _share(base_rows, lambda r: r["need_pct"] <= 5.0),
            "need_within_10pct_share": _share(base_rows, lambda r: r["need_pct"] <= 10.0),
            "need_within_arm_reduction_share": _share(base_rows, lambda r: r["need_pct"] <= r["arm_reduction_pct"]),
            "need_within_curtailable_ceiling_share": _share(base_rows,
                                                            lambda r: r["need_pct"] <= r["curtailable_ceiling_pct"]),
            "arm_reduction_pct": _q([r["arm_reduction_pct"] for r in base_rows]),
            "curtailable_ceiling_pct": _q([r["curtailable_ceiling_pct"] for r in base_rows]),
            "avoided_share": _share(base_rows, lambda r: r["avoided"]),
        },
        "added_trips": {
            "n": len(added_rows),
            "class_counts": {c: int(sum(r["class"] == c for r in added_rows)) for c in classes},
            "where": {w: _share(added_rows, lambda r, w=w: r["where"] == w) for w in (
                "no_advice_that_day", "before_window", "inside_window", "rebound_period", "later")},
            "after_restoration_share": _share(added_rows, lambda r: r["after_restoration"]),
        },
        "harm_k_by_added_trip_class_mean": {c: float(np.mean([s["harm_k_by_added_trip_class"].get(c, 0.0)
                                                              for s in per])) for c in classes},
        "benefit_k_from_avoided_trips_mean": float(np.mean([s["benefit_k_from_avoided_trips"] for s in per])),
        "demand_ceiling": {
            "funnel_totals": fsum,
            "sent_per_requested": fsum["sent"] / max(fsum["requested"], 1),
            "acted_per_understood": fsum["curtail_act"] / max(fsum["understood"], 1),
            "acted_per_requested": fsum["curtail_act"] / max(fsum["requested"], 1),
            "acting_share_of_window_home_blocks": sum(s["acting_home_blocks"] for s in per)
            / max(sum(s["window_home_blocks"] for s in per), 1),
            "curtailable_share_of_acting_load": sum(s["acting_curtailable_kwh"] for s in per) / max(act_load, 1e-9),
            "cut_share_of_acting_load": sum(s["curtailed_kwh"] for s in per) / max(act_load, 1e-9),
            "rebound_share_of_cut": sum(s["rebound_kwh"] for s in per) / max(sum(s["curtailed_kwh"] for s in per),
                                                                            1e-9),
            "rebound_inside_windows_share_of_cut": 1.0 - sum(s["window_reduction_kwh"] for s in per)
            / max(sum(s["curtailed_kwh"] for s in per), 1e-9),
        },
        "baseline_clhi_rg_k_mean": float(np.mean([s["baseline_clhi_rg_k"] for s in per])),
        "baseline_clhi_rg_k_by_cause_mean": {c: float(np.mean([s["baseline_clhi_rg_k_by_cause"][c] for s in per]))
                                            for c in ("utility_shedding", "overload_trip", "fault")},
    }


def _pmap(fn: Any, body: dict[str, Any], seeds: list[int], workers: int | None) -> list[dict[str, Any]]:
    workers = workers or max(1, min(len(seeds), (os.cpu_count() or 2) - 1))
    if workers == 1:
        return [fn(body, s) for s in seeds]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, [body] * len(seeds), seeds))


def _paired_only(body: dict[str, Any], seed: int) -> dict[str, Any]:
    r = run_seed2(body, seed, ["baseline", "curtail"])
    p = r["paired"]["curtail"]
    fn = r["arms"]["curtail"]["funnel"]
    return {"capped_share": fn["capped"] / max(fn["requested"], 1), "sent_share": fn["sent"] / max(fn["requested"], 1),
            "effect_k": p["effect_k"], "benefit_k": p["benefit_k"], "gross_harm_k": p["gross_harm_k"],
            "households_harmed": p["households_harmed"], "trips_base": r["arms"]["baseline"]["overload_trips"],
            "trip_change": p["bridge"]["trip_change"], "window_demand_reduction_pct": p["window_demand_reduction_pct"],
            "baseline_clhi_rg_k": r["arms"]["baseline"]["clhi_rg_k"]}


def _summ(per: list[dict[str, Any]]) -> dict[str, Any]:
    b = float(np.mean([p["benefit_k"] for p in per]))
    h = float(np.mean([p["gross_harm_k"] for p in per]))
    return {"effect_k_mean": float(np.mean([p["effect_k"] for p in per])), "benefit_k_mean": b,
            "gross_harm_k_mean": h, "harm_to_benefit": h / b if b > 0 else None,
            "seeds_with_any_gross_harm_share": float(np.mean([p["gross_harm_k"] > 0 for p in per])),
            "seeds_with_a_net_harmed_home_share": float(np.mean([p["households_harmed"] > 0 for p in per])),
            "baseline_trips_mean": float(np.mean([p["trips_base"] for p in per])),
            "trip_change_mean": float(np.mean([p["trip_change"] for p in per])),
            "window_demand_reduction_pct_mean": float(np.mean([p["window_demand_reduction_pct"] for p in per])),
            "baseline_clhi_rg_k_mean": float(np.mean([p["baseline_clhi_rg_k"] for p in per])),
            "capped_share_mean": float(np.mean([p["capped_share"] for p in per])),
            "sent_share_mean": float(np.mean([p["sent_share"] for p in per]))}


def rating_sweep(seeds: Sequence[int], ratings: Sequence[float] = (63.0, 70.0, 80.0, 90.0, 100.0),
                 workers: int | None = None) -> dict[str, Any]:
    """Frozen v2 arm A on V8-shaped feeders whose DT rating varies (chronic to marginal overload)."""
    seeds = check_seeds3(seeds, "diagnostic")
    out = {}
    for kva in ratings:
        sc = scenario2_with(named2("V8_weak_dt_fixed_roster"), {"feeder": {"transformer_rating_kva": float(kva)}})
        per = _pmap(_paired_only, sc.model_dump(mode="json"), seeds, workers)
        out[f"{kva:g} kVA"] = _summ(per) | {"baseline_trips_per_dt_day": float(np.mean([p["trips_base"] for p in per]))
                                             / (sc.feeder.n_transformers * sc.season_days)}
    return out


def trip_sensitivity(seeds: Sequence[int], workers: int | None = None) -> dict[str, Any]:
    """Frozen v2 arm A on V8 under alternative trip models (scenario overrides only)."""
    seeds = check_seeds3(seeds, "diagnostic")
    out = {}
    for label, ov in TRIP_VARIANTS.items():
        sc = scenario2_with(named2("V8_weak_dt_fixed_roster"), ov) if ov else named2("V8_weak_dt_fixed_roster")
        per = _pmap(_paired_only, sc.model_dump(mode="json"), seeds, workers)
        out[label] = {"overrides": ov} | _summ(per)
    return out


def diagnose(scenario: str, seeds: Sequence[int], workers: int | None = None) -> dict[str, Any]:
    seeds = check_seeds3(seeds, "diagnostic")
    sc = named2(scenario)
    per = _pmap(diagnose_seed, sc.model_dump(mode="json"), seeds, workers)
    return {"label": SIMULATION_LABEL, "version": DIAGNOSTIC_VERSION, "scenario": scenario,
            "config_hash": sc.config_hash(), "seeds": [seeds[0], seeds[-1]], "aggregate": aggregate(per),
            "per_seed": per}
