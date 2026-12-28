"""protocol-v2 experiments: every arm on identical world draws (common random numbers), paired bootstrap CIs.

Results are SIMULATED on SYNTHETIC inputs and are written only through the lab's safe writer
(``runs/flex2/<UTC>-<hex>/`` with a manifest); nothing here overwrites an existing result.

Seed registry (docs/prototype/03 Part II §B8): every v1 range is forbidden for v2 work, and each v2 purpose has its
own non-overlapping range. ``check_seeds`` enforces this for every caller, including the interactive API.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from ..flex.world import WORLD_VERSION, make_world
from . import (
    ADVISORY_MODEL_VERSION,
    ECON_VERSION,
    FLEX2_ENGINE_VERSION,
    PROTOCOL_VERSION,
    SHEDDING_MODEL_VERSION,
    SIMULATION_LABEL,
)
from .config import ARMS2, Flex2Scenario
from .engine import simulate2
from .events import forecast_skill, plan_events
from .household import CH_IVR, CH_SMS, make_behaviour, run_funnel
from .metrics import METRIC_VERSION2, arm_metrics2, invariants2, paired_metrics2
from .regimes import scheduled_shedding

BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 20261223
# v1 history (never reusable for v2): burned benchmark ranges, v1 dev/calibration, v1 holdout.
V1_BURNED = frozenset(range(20261121, 20261131)) | frozenset(range(20261201, 20261231))
V1_USED = frozenset(range(910001, 910031)) | frozenset(range(920001, 920041))
# v2 ranges (audited 2026-12-22: no prior use anywhere in the repository, runs/, evidence/ or git history).
CALIBRATION_SEEDS = tuple(range(941001, 941031))
CALIBRATION_VALIDATION_SEEDS = tuple(range(942001, 942021))
DEV_SEEDS = tuple(range(943001, 943041))
HOLDOUT_S0 = tuple(range(949001, 949061))
HOLDOUT_OTHER = tuple(range(949001, 949031))
RESERVED_FOR_HOLDOUT = frozenset(HOLDOUT_S0)
RESERVED_FOR_CALIBRATION = frozenset(CALIBRATION_SEEDS) | frozenset(CALIBRATION_VALIDATION_SEEDS)
FLEX2_DIR = Path(__file__).resolve().parent
FLEX1_DIR = FLEX2_DIR.parent / "flex"

# Modules whose code can change a result (presentation layers api/cli/demo excluded), incl. the v1 modules reused.
ENGINE_MODULES = ("__init__.py", "config.py", "context_v2.py", "regimes.py", "events.py", "household.py", "advice.py",
                  "engine.py", "metrics.py", "experiment.py", "scenarios.py", "economics.py", "hypotheses.py",
                  "calibration.py")
V1_MODULES_USED = ("config.py", "context.py", "world.py", "policy.py")


def code_fingerprint() -> str:
    h = hashlib.sha256()
    for name in ENGINE_MODULES:
        h.update(f"flex2/{name}".encode())
        h.update((FLEX2_DIR / name).read_bytes())
    for name in V1_MODULES_USED:
        h.update(f"flex/{name}".encode())
        h.update((FLEX1_DIR / name).read_bytes())
    return h.hexdigest()[:16]


def check_seeds(seeds: Iterable[int], purpose: str = "dev") -> list[int]:
    """Refuse seeds outside the purpose's registered range. purpose: dev | calibration | validation | holdout |
    interactive (any seed except v1, calibration and holdout ranges)."""
    out = [int(s) for s in seeds]
    bad = sorted(set(out) & (V1_BURNED | V1_USED))
    if bad:
        raise ValueError(f"v1 / burned seeds may not be used for v2 work: {bad[:5]}")
    allowed: dict[str, frozenset[int]] = {
        "dev": frozenset(DEV_SEEDS), "calibration": frozenset(CALIBRATION_SEEDS),
        "validation": frozenset(CALIBRATION_VALIDATION_SEEDS), "holdout": RESERVED_FOR_HOLDOUT,
    }
    if purpose in allowed:
        wrong = sorted(set(out) - allowed[purpose])
        if wrong:
            raise ValueError(f"seeds {wrong[:5]} are not registered for purpose {purpose!r}")
    elif purpose == "interactive":
        wrong = sorted(set(out) & (RESERVED_FOR_HOLDOUT | RESERVED_FOR_CALIBRATION))
        if wrong:
            raise ValueError(f"holdout / calibration seeds are not available interactively: {wrong[:5]}")
    else:
        raise ValueError(f"unknown seed purpose {purpose!r}")
    return out


def _same(a: Any, b: Any) -> bool:
    return bool(np.array_equal(a.crit_flag, b.crit_flag) and np.array_equal(a.dt_cause, b.dt_cause)
                and np.array_equal(a.soc, b.soc) and np.array_equal(a.demand_kw, b.demand_kw)
                and np.array_equal(a.dt_load_kw, b.dt_load_kw))


def run_seed2(scenario_json: dict[str, Any], seed: int, arms: Sequence[str]) -> dict[str, Any]:
    sc = Flex2Scenario.model_validate(scenario_json).with_seed(seed)
    world = make_world(sc.v1_view())
    fp0 = world.fingerprint()
    fl = world.fleet
    beh = make_behaviour(sc, fl, world.season_days)
    plan = plan_events(sc, world)
    sched = scheduled_shedding(sc.regime.mode, world.ctx, world.fault, sc.feeder.n_transformers, sc.regime.dcl_group)
    f0 = run_funnel(sc, fl, beh, plan, "baseline")
    base = simulate2(sc, world, beh, plan, f0, sched, "baseline")
    out: dict[str, Any] = {"seed": seed, "world_fingerprint": fp0, "arms": {}, "paired": {}, "invariants": {}}
    out["arms"]["baseline"] = arm_metrics2(sc, world, plan, f0, base)
    out["invariants"]["baseline"] = invariants2(world, base, sc)
    out["forecast_skill"] = forecast_skill(sc, world, plan, base.trips)
    out["population"] = {
        "sms": int((beh.channel == CH_SMS).sum()), "ivr": int((beh.channel == CH_IVR).sum()),
        "no_channel": int((beh.channel == 0).sum()), "voice_preferring": int(beh.voice_pref.sum()),
        "language_mismatch": int(beh.lang_mismatch.sum()), "critical_first_habit": int(beh.habit_cf.sum()),
        "inverter": int(fl.has_inverter.sum()), "medical": int(fl.medical.sum()), "enrolled": int(fl.enrolled.sum()),
    }
    for arm in arms:
        if arm == "baseline":
            continue
        funnel = run_funnel(sc, fl, beh, plan, arm)
        r = simulate2(sc, world, beh, plan, funnel, sched, arm)
        am = arm_metrics2(sc, world, plan, funnel, r)
        am["messages_sent_by_channel"] = {"SMS": int((funnel.sent & (beh.channel == CH_SMS)[None, :]).sum()),
                                          "IVR": int((funnel.sent & (beh.channel == CH_IVR)[None, :]).sum())}
        pm = paired_metrics2(sc, world, plan, funnel, base, r)
        pm["identical_to_baseline"] = _same(base, r)
        out["arms"][arm] = am
        out["paired"][arm] = pm
        out["invariants"][arm] = invariants2(world, r, sc)
    out["world_fingerprint_after"] = world.fingerprint()
    out["world_unchanged"] = out["world_fingerprint_after"] == fp0
    return out


def bootstrap_ci(x: Sequence[float] | np.ndarray, resamples: int = BOOTSTRAP_RESAMPLES,
                 seed: int = BOOTSTRAP_SEED) -> tuple[float, float]:
    x = np.asarray(x, dtype=float)
    if x.size == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, x.size, (resamples, x.size))
    means = x[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def _stat(x: Sequence[float] | np.ndarray) -> dict[str, Any]:
    a = np.asarray(x, dtype=float)
    lo, hi = bootstrap_ci(a)
    return {"mean": float(a.mean()), "ci95": [lo, hi], "min": float(a.min()), "max": float(a.max())}


SECONDARY_KEYS = ("clhi_all_k", "clhi_rg_inverter_k", "clhi_rg_no_inverter_k", "critical_unserved_kwh_rg_k",
                  "critical_unserved_kwh_rg_inverter",
                  "households_affected_rg", "shed_dt_blocks_rg", "overload_trips", "trips_after_restoration",
                  "max_dt_loading_pct", "dt_blocks_over_rating", "dt_peak_kw_in_windows", "dt_import_kwh_in_windows",
                  "group_drawal_kwh_rg", "battery_served_kwh", "inverter_blocks_below_readiness_share", "min_soc",
                  "unserved_household_kwh", "charge_kwh_total")


def summarise_arm2(per_seed: list[dict[str, Any]], arm: str) -> dict[str, Any]:
    P = [s["paired"][arm] for s in per_seed]
    A = [s["arms"][arm] for s in per_seed]
    B = [s["arms"]["baseline"] for s in per_seed]

    def diff(key: str) -> dict[str, Any]:
        return _stat([b[key] - a[key] for a, b in zip(A, B, strict=True)])

    base_k = np.array([b["clhi_rg_k"] for b in B])
    eff_k = np.array([p["effect_k"] for p in P])
    attr_keys = list(P[0]["attribution"])
    bridge_keys = list(P[0]["bridge"])
    funnel_keys = list(A[0]["funnel"])
    return {
        "n_seeds": len(P),
        "clhi_rg_k_baseline_mean": float(base_k.mean()),
        "clhi_rg_k_arm_mean": float(np.mean([a["clhi_rg_k"] for a in A])),
        "improvement_k": _stat(eff_k),
        "relative_improvement": float(eff_k.sum() / base_k.sum()) if base_k.sum() > 0 else 0.0,
        "benefit_k_mean": float(np.mean([p["benefit_k"] for p in P])),
        "gross_harm_k_mean": float(np.mean([p["gross_harm_k"] for p in P])),
        "critical_kwh_rg_improvement_k": _stat([p["critical_kwh_rg_improvement_k"] for p in P]),
        "improvement_all_k": _stat([p["effect_all_k"] for p in P]),
        "benefit_all_k_mean": float(np.mean([p["benefit_all_k"] for p in P])),
        "gross_harm_all_k_mean": float(np.mean([p["gross_harm_all_k"] for p in P])),
        "critical_kwh_all_improvement": _stat([p["critical_kwh_all_improvement"] for p in P]),
        "window_demand_reduction_pct": _stat([p["window_demand_reduction_pct"] for p in P]),
        "window_demand_reduction_kwh": _stat([p["window_demand_reduction_kwh"] for p in P]),
        "kw_per_acting_home_event_mean": float(np.mean([p["kw_per_acting_home_event"] for p in P])),
        "households_helped_mean": float(np.mean([p["households_helped"] for p in P])),
        "households_harmed_mean": float(np.mean([p["households_harmed"] for p in P])),
        "households_harmed_max": int(max(p["households_harmed"] for p in P)),
        "inverter_homes_harmed_mean": float(np.mean([p["inverter_homes_harmed"] for p in P])),
        "max_household_harm_h": float(max(p["max_household_harm_h"] for p in P)),
        "seeds_with_any_harm_share": float(np.mean([p["gross_harm_k"] > 0 for p in P])),
        "battery_side_harm_seeds_share": float(np.mean([p["battery_side_harm_inverter_hh"] > 0 for p in P])),
        "attribution_mean_h": {k: float(np.mean([p["attribution"][k] for p in P])) for k in attr_keys},
        "attribution_closes_all": all(p["attribution_closes"] for p in P),
        "bridge_mean": {k: float(np.mean([p["bridge"][k] for p in P])) for k in bridge_keys},
        "effect_inverter_k": _stat([p["effect_inverter_k"] for p in P]),
        "effect_no_inverter_k": _stat([p["effect_no_inverter_k"] for p in P]),
        "effect_by_segment_k": {s: float(np.mean([p["effect_by_segment_k"][s] for p in P]))
                                for s in ("LOW", "MIDDLE", "HIGHER")},
        "trip_change": _stat([p["bridge"]["trip_change"] for p in P]),
        "dt_blocks_over_rating_change": _stat([p["dt_blocks_over_rating_change"] for p in P]),
        "over_rating_common_change": _stat([p["over_rating_common_change"] for p in P]),
        "new_over_rating_blocks_mean": float(np.mean([p["new_over_rating_blocks"] for p in P])),
        "relieved_over_rating_blocks_mean": float(np.mean([p["relieved_over_rating_blocks"] for p in P])),
        "shed_dt_blocks_change_max_abs": int(max(abs(p["bridge"]["shed_dt_blocks_change"]) for p in P)),
        "scheduled_shedding_identical_all": all(p["scheduled_shedding_identical"] for p in P),
        "identical_to_baseline_all": all(p["identical_to_baseline"] for p in P),
        "funnel_mean": {k: float(np.mean([a["funnel"][k] for a in A])) for k in funnel_keys},
        "messages_sent_mean": {c: float(np.mean([a["messages_sent_by_channel"][c] for a in A])) for c in ("SMS", "IVR")},
        "medical_curtailment_requests_total": int(sum(a["medical_curtailment_requests"] for a in A)),
        "charge_control_commands_total": int(sum(a["charge_control_commands"] for a in A)),
        "advice_days_mean": float(np.mean([a["advice_days"] for a in A])),
        "homes_messaged_mean": float(np.mean([a["homes_messaged"] for a in A])),
        "homes_delivered_mean": float(np.mean([a["homes_delivered"] for a in A])),
        "device_control_users_mean": float(np.mean([a["device_control_users"] for a in A])),
        "secondary": {k: diff(k) for k in SECONDARY_KEYS},
    }


def interaction(per_seed: list[dict[str, Any]]) -> dict[str, Any] | None:
    """H6: per-seed CLHI-RG interaction = effect(C) - effect(A) - effect(B), and its share of effect(C)."""
    if not all(a in per_seed[0]["paired"] for a in ("curtail", "backup", "combined")):
        return None
    x = [s["paired"]["combined"]["effect_k"] - s["paired"]["curtail"]["effect_k"] - s["paired"]["backup"]["effect_k"]
         for s in per_seed]
    c = [s["paired"]["combined"]["effect_k"] for s in per_seed]
    xk = [s["paired"]["combined"]["critical_kwh_rg_improvement_k"] - s["paired"]["curtail"][
        "critical_kwh_rg_improvement_k"] - s["paired"]["backup"]["critical_kwh_rg_improvement_k"] for s in per_seed]
    return {"interaction_k": _stat(x), "combined_effect_k_mean": float(np.mean(c)),
            "interaction_share_of_combined": float(np.mean(x) / np.mean(c)) if abs(np.mean(c)) > 1e-12 else None,
            "interaction_critical_kwh_k": _stat(xk)}


def pooled_forecast(per_seed: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for lvl in ("system", "local"):
        h = sum(s["forecast_skill"][lvl]["hits"] for s in per_seed)
        m = sum(s["forecast_skill"][lvl]["misses"] for s in per_seed)
        f = sum(s["forecast_skill"][lvl]["false_alarms"] for s in per_seed)
        out[lvl] = {"hits": h, "misses": m, "false_alarms": f, "pod": h / (h + m) if h + m else None,
                    "far": f / (h + f) if h + f else None}
    leads = [s["forecast_skill"]["system"]["lead_hours_median"] for s in per_seed
             if s["forecast_skill"]["system"]["lead_hours_median"] is not None]
    out["system"]["lead_hours_median_of_seeds"] = float(np.median(leads)) if leads else None
    out["system"]["margin_mae_pu_mean"] = float(np.mean([s["forecast_skill"]["system"]["margin_forecast_mae_pu"]
                                                         for s in per_seed]))
    out["system"]["margin_bias_pu_mean"] = float(np.mean([s["forecast_skill"]["system"]["margin_forecast_bias_pu"]
                                                          for s in per_seed]))
    tg = [s["forecast_skill"]["advisory_targeting"] for s in per_seed]
    shares = [t["curtailed_energy_share_on_advisory_days"] for t in tg if t["curtailed_energy_share_on_advisory_days"]
              is not None]
    out["advisory_targeting"] = {
        "advisory_days_mean": float(np.mean([t["advisory_days"] for t in tg])),
        "stress_days_covered_mean": float(np.mean([t["stress_days_covered"] for t in tg])),
        "advisory_days_without_stress_mean": float(np.mean([t["advisory_days_without_stress"] for t in tg])),
        "curtailed_energy_share_on_advisory_days_mean": float(np.mean(shares)) if shares else None}
    return out


def versions() -> dict[str, str]:
    return {"engine": FLEX2_ENGINE_VERSION, "advisory": ADVISORY_MODEL_VERSION, "shedding": SHEDDING_MODEL_VERSION,
            "economics": ECON_VERSION, "protocol": PROTOCOL_VERSION, "metrics": METRIC_VERSION2,
            "world": WORLD_VERSION, "code_fingerprint": code_fingerprint()}


def run_experiment2(sc: Flex2Scenario, seeds: Sequence[int], arms: Sequence[str] = ARMS2, purpose: str = "dev",
                    workers: int | None = None) -> dict[str, Any]:
    seeds = check_seeds(seeds, purpose)
    body = sc.model_dump(mode="json")
    workers = workers or max(1, min(len(seeds), (os.cpu_count() or 2) - 1))
    if workers == 1:
        per_seed = [run_seed2(body, s, arms) for s in seeds]
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            per_seed = list(ex.map(run_seed2, [body] * len(seeds), seeds, [tuple(arms)] * len(seeds)))
    inv_fail = [(s["seed"], a) for s in per_seed for a, v in s["invariants"].items() if not v["ok"]]
    return {
        "label": SIMULATION_LABEL, "purpose": purpose,
        "scenario": body, "scenario_name": sc.name, "config_hash": sc.config_hash(), "seeds": seeds,
        "regime": sc.regime.mode, "arms": list(arms),
        "summary": {a: summarise_arm2(per_seed, a) for a in arms if a != "baseline"},
        "baseline": {"clhi_rg_k": _stat([s["arms"]["baseline"]["clhi_rg_k"] for s in per_seed]),
                     "critical_unserved_kwh_rg_k": _stat([s["arms"]["baseline"]["critical_unserved_kwh_rg_k"]
                                                         for s in per_seed]),
                     "clhi_rg_inverter_k": _stat([s["arms"]["baseline"]["clhi_rg_inverter_k"] for s in per_seed]),
                     "critical_unserved_kwh_rg_inverter": _stat([s["arms"]["baseline"][
                         "critical_unserved_kwh_rg_inverter"] for s in per_seed]),
                     "clhi_rg_no_inverter_k": _stat([s["arms"]["baseline"]["clhi_rg_no_inverter_k"] for s in per_seed]),
                     "overload_trips": _stat([s["arms"]["baseline"]["overload_trips"] for s in per_seed]),
                     "shed_dt_blocks_rg": _stat([s["arms"]["baseline"]["shed_dt_blocks_rg"] for s in per_seed]),
                     "advice_days": _stat([s["arms"]["baseline"]["advice_days"] for s in per_seed]),
                     "max_dt_loading_pct": _stat([s["arms"]["baseline"]["max_dt_loading_pct"] for s in per_seed])},
        "interaction": interaction(per_seed),
        "forecast": pooled_forecast(per_seed),
        "population_mean": {k: float(np.mean([s["population"][k] for s in per_seed])) for k in per_seed[0]["population"]},
        "per_seed": per_seed,
        "invariant_failures": inv_fail,
        "world_mutated_seeds": [s["seed"] for s in per_seed if not s["world_unchanged"]],
        "versions": versions(),
        "bootstrap": {"resamples": BOOTSTRAP_RESAMPLES, "seed": BOOTSTRAP_SEED, "method": "paired, seed-level, "
                      "percentile 95%"},
    }


def compact(res: dict[str, Any]) -> dict[str, Any]:
    """Result without per-seed detail (for committed summaries)."""
    return {k: v for k, v in res.items() if k != "per_seed"}


def write_experiment2(results: list[dict[str, Any]], tag: str, root: Path | None = None,
                      extra: dict[str, str] | None = None) -> Path:
    """Write experiment results with a manifest via the safe writer (never overwrites)."""
    from ..lab.provenance import environment_record, git_record
    from ..lab.safe_io import new_output_dir

    with new_output_dir("flex2", root=root) as d:  # SafeDir handle named d (repo raw-write scan)
        index = []
        for res in results:
            name = f"{res['scenario_name']}.json"
            d.write_text(name, json.dumps(res, indent=1, sort_keys=True, default=float))
            index.append({"file": name, "scenario": res["scenario_name"], "regime": res["regime"],
                          "seeds": [res["seeds"][0], res["seeds"][-1]], "n_seeds": len(res["seeds"]),
                          "config_hash": res["config_hash"], "invariant_failures": len(res["invariant_failures"])})
        for name, text in (extra or {}).items():
            d.write_text(name, text)
        d.write_manifest({"label": SIMULATION_LABEL, "tag": tag, "index": index, "versions": results[0]["versions"],
                          "git": git_record(), "environment": environment_record(),
                          "metric_definitions": "docs/prototype/03_EXPERIMENT_PROTOCOL.md Part II"})
    return d.path
