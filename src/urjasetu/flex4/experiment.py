"""flex-4.0 experiment: one seed is one synthetic subdivision, and every method runs on the same world
(docs/phase4/02 A5, A14). SIMULATED.

``run_seed`` evaluates every registered context for one seed: world x truth x data variant x action variant. It
returns plain, JSON-able numbers. Seeds run in parallel processes. Nothing is written here: the CLI writes the
manifests.
"""

from __future__ import annotations

import hashlib
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from ..flex.experiment import code_fingerprint as v1_fingerprint
from ..flex2.experiment import code_fingerprint as v2_fingerprint
from . import ENGINE_MODULES4, FLEX4_ENGINE_VERSION, GATE_VERSION, PROTOCOL_VERSION, WORLD_VERSION
from .actions import CORRECTIVE, apply_many, isolated_benefits, plan_records
from .config import AREA_TYPES, COSTS_DPR, RATINGS, ActionConfig, DataConfig, TruthConfig, UrjaConfig, WorldConfig
from .data import observe
from .metrics import brier, kendall_tau, ranking_metrics, top_k_jaccard
from .protection import TruthRun, run_truth
from .ranking import (
    TRANSPARENT,
    Ranking,
    UrjaModel,
    baseline_ranking,
    oracle_benefit_order,
    oracle_rankings,
    urja_ranking,
    urja_visit_order,
)
from .world import World, build_world

FLEX4_DIR = Path(__file__).resolve().parent
CRITICAL_CIH = 88.0                 # 02 A7: twice delta_O
K_LIST = (6, 12, 24)
BASELINES = TRANSPARENT             # Q, B, R, S, G, H
METHODS = (*BASELINES, "U", "U-allhours", "U-risk", "O-stress", "O-benefit")
DATA_ORDER = ("D0", "D1", "D2", "D3", "D4", "D5", "D6")
STABILITY_METHODS = ("Q", "S", "G", "H", "U")
DRIVER_CODES = ("CIRCUIT_NEAR_SETTING", "DT_NEAR_RATING", "PHASE_IMBALANCE", "UNEVEN_CIRCUITS", "GAP_COINCIDENT_PEAK",
                "RESTORATION_SURGE_EXPOSURE", "RECENT_COMPLAINTS", "DATA_GAPS", "NO_DT_METER", "STALE_READING", "TWIN")


def code_fingerprint4() -> str:
    """flex-4.0 engine modules plus the frozen v1 and v2 fingerprints (the v2 fingerprint covers the v1 context
    generator and the v2 context calibration that flex-4.0 imports)."""
    h = hashlib.sha256()
    for name in ENGINE_MODULES4:
        h.update(f"flex4/{name}".encode())
        h.update((FLEX4_DIR / name).read_bytes())
    h.update(f"flex1:{v1_fingerprint()}|flex2:{v2_fingerprint()}".encode())
    return h.hexdigest()[:16]


def versions4() -> dict[str, str]:
    return {"engine": FLEX4_ENGINE_VERSION, "protocol": PROTOCOL_VERSION, "gate": GATE_VERSION, "world": WORLD_VERSION,
            "v1_fingerprint": v1_fingerprint(), "v2_fingerprint": v2_fingerprint(),
            "code_fingerprint": code_fingerprint4()}


# ------------------------------------------------------------------------------------------------ the run matrix
def action_variants(primary: ActionConfig) -> dict[str, ActionConfig]:
    """Economics sensitivity (02 A14) and the G-E1 alternatives: the platform's cost spent on more visits (K + dK) or
    on more corrective budget (B + dB). dK in {1, 2, 4, 6} and dB in {2,000, 5,000, 15,000} cover the registered
    platform (2,000 / 5,000 / 15,000) and visit-cost (1,500 / 2,500 / 4,000) sensitivities."""
    out = {"base": primary, "K6": replace(primary, k=6), "K24": replace(primary, k=24),
           "B1L": replace(primary, budget=100_000.0), "B6L": replace(primary, budget=600_000.0),
           "DPR": replace(primary, costs=COSTS_DPR)}
    for dk in (1, 2, 4, 6):
        out[f"K+{dk}"] = replace(primary, k=primary.k + dk)
    for db in (2_000, 5_000, 15_000):
        out[f"B+{db}"] = replace(primary, budget=primary.budget + db)
    return out


@dataclass(frozen=True)
class Context:
    name: str
    world: WorldConfig
    truth: TruthConfig = field(default_factory=TruthConfig)
    data: DataConfig = field(default_factory=DataConfig)
    action: dict[str, Any] = field(default_factory=dict)
    econ: bool = False              # run every action variant (primary D0 only)
    detail: bool = False            # group, calibration and overlap detail (primary D0 only)


def contexts(rho_med: float, blocks: tuple[str, ...]) -> list[Context]:
    """The registered matrix (02 A14), grouped so that contexts sharing a world run together."""
    pw = WorldConfig(rho_med=rho_med)
    out: list[Context] = []
    if "primary" in blocks:
        out += [Context(f"primary/{d}", pw, data=DataConfig(d), econ=d == "D0", detail=d == "D0") for d in DATA_ORDER]
    if "primary-d0" in blocks and "primary" not in blocks:
        out.append(Context("primary/D0", pw, econ=True, detail=True))
    if "truth" in blocks:
        out += [Context(f"truth/{n}", pw, truth=t) for n, t in (
            ("conservative", TruthConfig(protection="conservative")), ("nominal", TruthConfig(protection="nominal")),
            ("lenient", TruthConfig(protection="lenient")), ("surge_none", TruthConfig(surge="none")),
            ("surge_high", TruthConfig(surge="high")))]
    if "control" in blocks:
        out += [Context("control/N6", pw, action={"budget": 0.0}),
                Context("control/N8a", pw, truth=TruthConfig(protection="off")),
                Context("control/N8b", pw, action={"corrective_enabled": False})]
    if "data" in blocks:
        cov = replace(pw, metered_share=0.35)
        out += [Context("data/cov35-D0", cov), Context("data/cov35-D5", cov, data=DataConfig("D5")),
                Context("data/lowstress-D0", replace(pw, rho_scale=0.9))]
    if "control" in blocks:
        n1 = replace(pw, rho_scale=0.55, force_balanced=True)
        out += [Context("control/N1", n1), Context("control/N2", replace(n1, zero_context=True)),
                Context("control/N3", replace(pw, force_balanced=True, no_ties_or_links=True)),
                Context("control/N4", replace(pw, metered_share=0.0), data=DataConfig("D0", all_readings_old=True)),
                Context("control/N5", replace(pw, rho_floor=0.90))]
    return out


# ------------------------------------------------------------------------------------------------ one context
def _no_action(truth: TruthRun) -> dict[str, Any]:
    b = truth.horizon
    y = b.y_gap
    return {"prevalence": float(y.mean()), "positives": int(y.sum()),
            "critical": int((b.cih_gap >= CRITICAL_CIH).sum()), "any_event_share": float(b.y_any.mean()),
            "gap_cih": float(b.cih_gap.sum()), "all_cih": float(b.cih_all.sum()), "events": int(b.n_events.sum()),
            "unserved_kwh": float(b.unserved_kwh.sum()), "dts_over_100": int((b.over100_h > 0).sum()),
            "hist_events": len(truth.hist.events)}


def _plans(variant: ActionConfig, ranks: dict[str, Ranking], um: UrjaModel, uam: UrjaModel, benefit: np.ndarray,
           o_decisions: list[Any], base_gap: np.ndarray) -> dict[str, np.ndarray]:
    plans: dict[str, np.ndarray] = {}
    for m, rk in ranks.items():
        if m == "U":
            plans[m] = urja_visit_order(um, variant)
        elif m == "U-allhours":
            plans[m] = urja_visit_order(uam, variant, allhours=True)
        elif m == "O-benefit":
            plans[m] = oracle_benefit_order(benefit, o_decisions, ranks["O-stress"].risk_order, base_gap, variant)
        else:
            plans[m] = rk.visit_order
    return plans


def evaluate(world: World, truth: TruthRun, data: DataConfig, ucfg: UrjaConfig, acfgs: dict[str, ActionConfig],
             detail: bool = False) -> dict[str, Any]:
    """Every method on one (world, truth, data) context, for every action variant in ``acfgs`` ("base" first)."""
    obs = observe(world, truth, data)
    primary = acfgs["base"]
    base = truth.horizon
    y, gain = base.y_gap, base.cih_gap
    crit = gain >= CRITICAL_CIH
    ranks: dict[str, Ranking] = {m: baseline_ranking(m, world, obs) for m in BASELINES}
    ranks["U"], um = urja_ranking(world, obs, ucfg, primary)
    ranks["U-allhours"], uam = urja_ranking(world, obs, replace(ucfg, allhours=True), primary, name="U-allhours")
    ranks["U-risk"] = Ranking("U-risk", ranks["U"].risk_order, ranks["U"].risk_order, ranks["U"].score)
    benefit, o_decisions = isolated_benefits(world, truth, obs, primary)
    ranks["O-stress"], ranks["O-benefit"] = oracle_rankings(base.cih_gap, base.cih_all, benefit, o_decisions, primary)

    res: dict[str, Any] = {"no_action": _no_action(truth), "rank": {}, "visit": {}, "outcome": {}}
    for m, rk in ranks.items():
        res["rank"][m] = {f"k{k}": ranking_metrics(rk.risk_order, y, gain, crit, k) for k in K_LIST}
    base_plans: dict[str, np.ndarray] = {}
    per_dt: dict[str, dict[str, np.ndarray]] = {}
    for vname, acfg in acfgs.items():
        plans = _plans(acfg, ranks, um, uam, benefit, o_decisions, base.cih_gap)
        names = list(plans)
        outs = apply_many(world, truth, [plan_records(world, obs, plans[m], acfg) for m in names], acfg)
        res["outcome"][vname] = {}
        for m, o in zip(names, outs, strict=True):
            res["outcome"][vname][m] = o.summary(base)
            if vname == "base":
                base_plans[m] = plans[m]
                per_dt[m] = {"avoided_gap": base.cih_gap - o.cih_gap,
                             "visited": np.isin(np.arange(world.n), plans[m][: acfg.k])}
    for m, plan in base_plans.items():
        vm = ranking_metrics(plan, y, gain, crit, primary.k)
        res["visit"][m] = {"p_at_k": vm["p_at_k"], "tp": vm["tp"], "missed_critical": vm["missed_critical"]}

    top = set(ranks["U"].risk_order[: primary.k].tolist()) | set(base_plans["U"][: primary.k].tolist())
    reasons_ok = all(any(r.split(":")[0] in DRIVER_CODES for r in um.reasons[i]) for i in top)
    pred = {k: sum(1 for d in um.decisions if d.kind == k) for k in (*CORRECTIVE, "augment", "watch")}
    res["urja"] = {"brier": brier(um.p_event, y), "brier_allhours_model": brier(uam.p_any, y),
                   "p_mean": float(um.p_event.mean()), "p_max": float(um.p_event.max()),
                   "p_min": float(um.p_event.min()),
                   "confidence": {c: int((um.confidence == i).sum()) for i, c in enumerate(("low", "medium", "high"))},
                   "reasons_ok": bool(reasons_ok), "predicted_actions": pred,
                   "avoided_hat_top": float(np.sort(um.avoided_hat)[::-1][: primary.k].sum())}
    if detail:
        res["calibration"] = {"p": [round(float(v), 4) for v in um.p_event], "y": [int(v) for v in y]}
        res["groups"] = _groups(world, ranks, y, crit, per_dt, primary.k)
        res["overlap"] = {f"{a}|{b}": top_k_jaccard(ranks[a].risk_order, ranks[b].risk_order, primary.k)
                          for a, b in (("U", "U-allhours"), ("U", "S"), ("U", "G"), ("U", "Q"), ("U", "B"),
                                       ("U", "H"), ("G", "S"), ("U", "O-stress"))}
        res["overlap_visits"] = {f"{a}|{b}": top_k_jaccard(base_plans[a], base_plans[b], primary.k)
                                 for a, b in (("U", "U-allhours"), ("U", "S"), ("U", "G"), ("U", "H"),
                                              ("U", "O-benefit"))}
        res["adverse"] = _adverse(world, ranks, base_plans, per_dt, y, crit, res["outcome"]["base"], primary.k)
    res["_orders"] = {m: ranks[m].risk_order for m in STABILITY_METHODS}
    return res


def _groups(world: World, ranks: dict[str, Ranking], y: np.ndarray, crit: np.ndarray,
            per_dt: dict[str, dict[str, np.ndarray]], k: int) -> dict[str, Any]:
    groups = {f"area:{a}": world.area == i for i, a in enumerate(AREA_TYPES)}
    groups.update({f"kva:{r}": world.kva == r for r in RATINGS})
    groups["critical"] = crit
    groups["metered"] = world.metered.copy()
    groups["unmetered"] = ~world.metered
    out: dict[str, Any] = {}
    for m, rk in ranks.items():
        top = np.isin(np.arange(world.n), rk.risk_order[:k])
        out[m] = {g: {"dts": int(mask.sum()), "positives": int((y & mask).sum()), "tp": int((y & mask & top).sum()),
                      "flagged": int((mask & top).sum()), "visited": int((per_dt[m]["visited"] & mask).sum()),
                      "avoided_gap": float(per_dt[m]["avoided_gap"][mask].sum())}
                  for g, mask in groups.items()}
    return out


def _adverse(world: World, ranks: dict[str, Ranking], plans: dict[str, np.ndarray],
             per_dt: dict[str, dict[str, np.ndarray]], y: np.ndarray, crit: np.ndarray,
             outcome: dict[str, Any], k: int) -> dict[str, Any]:
    """False alerts, missed critical DTs and harm, for U and the strongest transparent methods (02 A7)."""
    out: dict[str, Any] = {}
    for m in ("U", "S", "G", "H", "Q"):
        top = ranks[m].risk_order[:k]
        in_top = set(top.tolist())
        out[m] = {"false_alerts": int((~y[top]).sum()),
                  "missed_critical_ids": [world.ids[i] for i in np.flatnonzero(crit) if int(i) not in in_top],
                  "harmed_dts": outcome[m]["harmed_dts"],
                  "negative_avoided_dts": int((per_dt[m]["avoided_gap"] < -1e-6).sum()),
                  "visited_without_event": int((~y[plans[m][:k]]).sum())}
    return out


# ------------------------------------------------------------------------------------------------ one seed
def no_action_seed(seed: int, world_cfg: WorldConfig, truth_cfg: TruthConfig | None = None) -> dict[str, Any]:
    """No-action outcomes only (world calibration, 02 A2.4)."""
    world = build_world(seed, world_cfg)
    return _no_action(run_truth(world, truth_cfg or TruthConfig()))


def run_seed(seed: int, rho_med: float, blocks: tuple[str, ...], ucfg: UrjaConfig | None = None) -> dict[str, Any]:
    ucfg = ucfg or UrjaConfig()
    out: dict[str, Any] = {"seed": seed, "contexts": {}}
    world: World | None = None
    wkey = ""
    truths: dict[str, TruthRun] = {}
    orders: dict[str, dict[str, np.ndarray]] = {}
    for ctx in contexts(rho_med, blocks):
        if ctx.world.digest() != wkey:
            world, wkey, truths = build_world(seed, ctx.world), ctx.world.digest(), {}
        assert world is not None
        tkey = ctx.truth.digest()
        if tkey not in truths:
            truths[tkey] = run_truth(world, ctx.truth)
        acfg = replace(ActionConfig(), **ctx.action)
        acfgs = action_variants(acfg) if ctx.econ else {"base": acfg}
        res = evaluate(world, truths[tkey], ctx.data, ucfg, acfgs, detail=ctx.detail)
        orders[ctx.name] = res.pop("_orders")
        out["contexts"][ctx.name] = res
    if "primary/D0" in orders:
        d0 = orders["primary/D0"]
        out["stability"] = {d: {m: {"jaccard12": top_k_jaccard(d0[m], orders[f"primary/{d}"][m], 12),
                                    "kendall": kendall_tau(d0[m], orders[f"primary/{d}"][m])}
                                for m in STABILITY_METHODS}
                            for d in DATA_ORDER[1:] if f"primary/{d}" in orders}
    return out


def _seed_job(args: tuple[int, float, tuple[str, ...], dict[str, Any] | None]) -> dict[str, Any]:
    seed, rho, blocks, ukw = args
    return run_seed(seed, rho, blocks, UrjaConfig(**ukw) if ukw else None)


def _no_action_job(args: tuple[int, dict[str, Any]]) -> dict[str, Any]:
    seed, wkw = args
    return {"seed": seed, **no_action_seed(seed, WorldConfig(**wkw))}


def workers_default() -> int:
    return max(1, min(8, (os.cpu_count() or 2) - 1))


def run_seeds(seeds: list[int], rho_med: float, blocks_of: dict[int, tuple[str, ...]],
              urja: dict[str, Any] | None = None, workers: int | None = None) -> list[dict[str, Any]]:
    jobs = [(s, rho_med, blocks_of[s], urja) for s in seeds]
    w = workers or workers_default()
    if w <= 1:
        return [_seed_job(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=w) as ex:
        return list(ex.map(_seed_job, jobs))


def run_no_action(seeds: list[int], world_kw: dict[str, Any], workers: int | None = None) -> list[dict[str, Any]]:
    jobs = [(s, world_kw) for s in seeds]
    w = workers or workers_default()
    if w <= 1:
        return [_no_action_job(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=w) as ex:
        return list(ex.map(_no_action_job, jobs))


# ------------------------------------------------------------------------------------------------ calibration (A2.4)
CAL_TARGET = 0.15
CAL_TOL = 0.01
CAL_BRACKET = (0.40, 1.00)
CAL_MAX_ITER = 14
CAL_STOP = 0.0025            # stop early when this close to the target (inside the registered +-0.01)


def calibrate_rho(seeds: list[int], workers: int | None = None) -> dict[str, Any]:
    """Bisection of rho_med on the calibration seeds to a mean no-action gap-event prevalence of 0.15 +- 0.01
    (02 A2.4). No ranking method runs. Every evaluated midpoint is rounded to 4 decimals and recorded."""
    def prevalence(rho: float) -> tuple[float, list[dict[str, Any]]]:
        rs = run_no_action(seeds, {"rho_med": rho}, workers)
        return float(np.mean([r["prevalence"] for r in rs])), rs

    lo, hi = CAL_BRACKET
    p_lo, _ = prevalence(lo)
    p_hi, _ = prevalence(hi)
    history: list[dict[str, Any]] = [{"rho_med": lo, "prevalence": p_lo}, {"rho_med": hi, "prevalence": p_hi}]
    if not p_lo < CAL_TARGET < p_hi:
        return {"ok": False, "reason": "target outside the bracket", "history": history}
    best: dict[str, Any] | None = None
    for _ in range(CAL_MAX_ITER):
        mid = round((lo + hi) / 2.0, 4)
        p, rs = prevalence(mid)
        row = {"rho_med": mid, "prevalence": p, "per_seed": [{"seed": r["seed"], "prevalence": r["prevalence"],
                                                              "positives": r["positives"], "gap_cih": r["gap_cih"],
                                                              "events": r["events"]} for r in rs]}
        history.append(row)
        if best is None or abs(p - CAL_TARGET) < abs(best["prevalence"] - CAL_TARGET):
            best = row
        if abs(p - CAL_TARGET) <= CAL_STOP:
            break
        lo, hi = (mid, hi) if p < CAL_TARGET else (lo, mid)
    assert best is not None
    return {"ok": abs(best["prevalence"] - CAL_TARGET) <= CAL_TOL, "rho_med": best["rho_med"],
            "prevalence": best["prevalence"], "target": CAL_TARGET, "tolerance": CAL_TOL, "bracket": CAL_BRACKET,
            "seeds": list(seeds), "history": history}
