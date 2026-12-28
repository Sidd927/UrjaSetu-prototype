"""Paired experiments: every arm on identical world draws, many seeds, paired-bootstrap confidence intervals.

Results are SIMULATED on SYNTHETIC inputs and are written only through the lab's safe writer
(``runs/flex/<UTC>-<hex>/`` with a manifest); nothing here overwrites an existing result.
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

from . import FLEX_ENGINE_VERSION, SIMULATION_LABEL
from .config import ARMS, FlexScenario
from .context import CALIBRATION_TARGETS, calibration_report
from .engine import simulate
from .metrics import METRIC_VERSION, arm_metrics, invariants, paired_metrics
from .world import WORLD_VERSION, make_world

BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 20261222
BURNED_SEEDS = frozenset(range(20261121, 20261131)) | frozenset(range(20261201, 20261231))
DEV_SEEDS = tuple(range(910001, 910021))
HOLDOUT_S0 = tuple(range(920001, 920041))
HOLDOUT_OTHER = tuple(range(920001, 920021))
FLEX_DIR = Path(__file__).resolve().parent


# Modules whose code can change a result. The API, CLI and demo packaging are deliberately excluded, so presentation
# changes after the holdout run do not alter the fingerprint recorded with the confirmatory results.
ENGINE_MODULES = ("__init__.py", "config.py", "context.py", "world.py", "policy.py", "engine.py", "metrics.py",
                  "experiment.py", "scenarios.py", "economics.py")


def code_fingerprint() -> str:
    h = hashlib.sha256()
    for name in ENGINE_MODULES:
        h.update(name.encode())
        h.update((FLEX_DIR / name).read_bytes())
    return h.hexdigest()[:16]


def check_seeds(seeds: Iterable[int]) -> list[int]:
    out = [int(s) for s in seeds]
    burned = sorted(set(out) & BURNED_SEEDS)
    if burned:
        raise ValueError(f"burned seeds may not be used: {burned[:5]}")
    return out


def run_seed(scenario_json: dict[str, Any], seed: int, arms: Sequence[str]) -> dict[str, Any]:
    sc = FlexScenario.model_validate(scenario_json).with_seed(seed)
    world = make_world(sc)
    fp0 = world.fingerprint()
    base = simulate(sc, world, "baseline")
    out: dict[str, Any] = {"seed": seed, "world_fingerprint": fp0, "arms": {}, "paired": {}, "invariants": {}}
    out["arms"]["baseline"] = arm_metrics(sc, world, base)
    out["invariants"]["baseline"] = invariants(world, base, sc)
    for arm in arms:
        if arm == "baseline":
            continue
        r = simulate(sc, world, arm)  # type: ignore[arg-type]
        am = arm_metrics(sc, world, r)
        pm = paired_metrics(sc, world, base, r)
        pm["loss_proxy_change_kwh"] = am["loss_proxy_kwh"] - out["arms"]["baseline"]["loss_proxy_kwh"]
        out["arms"][arm] = am
        out["paired"][arm] = pm
        out["invariants"][arm] = invariants(world, r, sc)
    out["world_fingerprint_after"] = world.fingerprint()
    out["world_unchanged"] = out["world_fingerprint_after"] == fp0
    return out


def bootstrap_ci(x: np.ndarray, resamples: int = BOOTSTRAP_RESAMPLES, seed: int = BOOTSTRAP_SEED) -> tuple[float, float]:
    x = np.asarray(x, dtype=float)
    if x.size == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, x.size, (resamples, x.size))
    means = x[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def summarise_arm(per_seed: list[dict[str, Any]], arm: str) -> dict[str, Any]:
    P = [s["paired"][arm] for s in per_seed]
    A = [s["arms"][arm] for s in per_seed]
    B = [s["arms"]["baseline"] for s in per_seed]
    eff_k = np.array([p["effect_k"] for p in P])
    base_k = np.array([b["clhi_rg_k"] for b in B])
    lo, hi = bootstrap_ci(eff_k)
    verdicts = {v: sum(p["verdict"] == v for p in P) for v in ("NET BENEFIT", "NO MATERIAL CHANGE", "NET HARM")}
    harm = np.array([p["readiness_harm_hh"] for p in P])
    harm_b = np.array([p["readiness_harm_battery_hh"] for p in P])

    def mean(key: str, src: list[dict[str, Any]] = A) -> float:
        return float(np.mean([s[key] for s in src]))

    def diff(key: str) -> dict[str, Any]:
        d = np.array([a[key] - b[key] for a, b in zip(A, B, strict=True)], dtype=float)
        lo_d, hi_d = bootstrap_ci(d)
        return {"mean": float(d.mean()), "ci95": [lo_d, hi_d]}

    return {
        "n_seeds": len(P),
        "clhi_rg_k_baseline_mean": float(base_k.mean()),
        "clhi_rg_k_arm_mean": mean("clhi_rg_k"),
        "effect_k_mean": float(eff_k.mean()),
        "effect_k_ci95": [lo, hi],
        "relative_change": float(-eff_k.sum() / base_k.sum()) if base_k.sum() > 0 else 0.0,
        "verdicts": verdicts,
        "benefit_k_mean": float(np.mean([p["benefit_k"] for p in P])),
        "gross_harm_k_mean": float(np.mean([p["gross_harm_k"] for p in P])),
        "readiness_harm_hh_mean": float(harm.mean()),
        "readiness_harm_seeds_positive_share": float((harm > 0).mean()),
        "readiness_harm_battery_hh_mean": float(harm_b.mean()),
        "readiness_harm_battery_seeds_positive_share": float((harm_b > 0).mean()),
        "secondary": {k: diff(k) for k in (
            "clhi_all_k", "clhi_outside_rg_k", "clhi_rg_no_inverter_k", "clhi_rg_inverter_k",
            "shed_household_hours_rg_k", "dt_shed_blocks_rg", "interrupted_household_hours_rg_k", "overload_trips",
            "charge_kwh_rg", "charge_kwh_solar_window", "charge_kwh_surplus_blocks", "solar_aligned_charging_share",
            "group_drawal_kwh_rg", "prospective_load_kwh_rg", "post_restoration_peak_kw_mean", "max_dt_loading_pct",
            "dt_blocks_over_rating", "dt_blocks_over_rating_solar_hours", "loss_proxy_kwh",
            "enrolled_blocks_below_readiness_share", "psoc_dwell_hours_per_lead_acid_home", "min_soc",
            "critical_unserved_kwh")},
        "by_segment_effect_k": {seg: float(np.mean([b["clhi_rg_by_segment_k"][seg] - a["clhi_rg_by_segment_k"][seg]
                                                    for a, b in zip(A, B, strict=True)]))
                                for seg in ("LOW", "MIDDLE", "HIGHER")},
        "system_translation_mw_per_lakh_participants": float(np.mean(
            [p["system_translation_mw_per_lakh_participants"] for p in P])),
        "prospective_reduction_kw_per_participant": float(np.mean(
            [p["prospective_reduction_kw_per_participant"] for p in P])),
        "participants_mean": float(np.mean([p["participants"] for p in P])),
        "ops": {
            "deferral_home_blocks_mean": mean("deferral_home_blocks"),
            "gate_vetoes_total": int(sum(sum(a["gate_vetoes"].values()) for a in A)),
            "gate_vetoes_by_rule": {r: int(sum(a["gate_vetoes"][r] for a in A)) for r in A[0]["gate_vetoes"]},
            "planner_totals": {k: int(sum(a["planner"][k] for a in A)) for k in A[0]["planner"]},
            "overrides_enrolled_home_days_mean": mean("overrides_enrolled_home_days"),
        },
        "n_enrolled_mean": mean("n_enrolled"), "n_inverter_mean": mean("n_inverter"),
    }


def run_experiment(sc: FlexScenario, seeds: Sequence[int], arms: Sequence[str] = ARMS,
                   workers: int | None = None) -> dict[str, Any]:
    seeds = check_seeds(seeds)
    body = sc.model_dump(mode="json")
    workers = workers or max(1, min(len(seeds), (os.cpu_count() or 2) - 1))
    if workers == 1:
        per_seed = [run_seed(body, s, arms) for s in seeds]
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            per_seed = list(ex.map(run_seed, [body] * len(seeds), seeds, [tuple(arms)] * len(seeds)))
    inv_fail = [(s["seed"], a) for s in per_seed for a, v in s["invariants"].items() if not v["ok"]]
    world_changed = [s["seed"] for s in per_seed if not s["world_unchanged"]]
    summary = {a: summarise_arm(per_seed, a) for a in arms if a != "baseline"}
    return {
        "label": SIMULATION_LABEL,
        "scenario": body, "scenario_name": sc.name, "config_hash": sc.config_hash(), "seeds": seeds,
        "arms": list(arms), "summary": summary, "per_seed": per_seed,
        "invariant_failures": inv_fail, "world_mutated_seeds": world_changed,
        "versions": {"engine": FLEX_ENGINE_VERSION, "world": WORLD_VERSION, "metrics": METRIC_VERSION,
                     "code_fingerprint": code_fingerprint()},
        "bootstrap": {"resamples": BOOTSTRAP_RESAMPLES, "seed": BOOTSTRAP_SEED},
    }


def calibration_block(sc: FlexScenario, seeds: Sequence[int]) -> dict[str, Any]:
    rep = calibration_report(sc.context, list(seeds), sc.season_days)
    rep["targets_version"] = hashlib.sha256(json.dumps(CALIBRATION_TARGETS, sort_keys=True, default=str)
                                            .encode()).hexdigest()[:12]
    return rep


def write_experiment(results: list[dict[str, Any]], tag: str, root: Path | None = None,
                     extra: dict[str, str] | None = None) -> Path:
    """Write one or more experiment results with a manifest via the safe writer (never overwrites)."""
    from ..lab.provenance import environment_record, git_record
    from ..lab.safe_io import new_output_dir

    with new_output_dir("flex", root=root) as d:  # SafeDir handle named d (repo raw-write scan)
        index = []
        for res in results:
            name = f"{res['scenario_name']}.json"
            d.write_text(name, json.dumps(res, indent=1, sort_keys=True, default=float))
            index.append({"file": name, "scenario": res["scenario_name"], "seeds": [res["seeds"][0], res["seeds"][-1]],
                          "n_seeds": len(res["seeds"]), "config_hash": res["config_hash"],
                          "invariant_failures": len(res["invariant_failures"])})
        for name, text in (extra or {}).items():
            d.write_text(name, text)
        canon = results[0]
        sc = FlexScenario.model_validate(canon["scenario"])
        d.write_text("calibration.json", json.dumps(calibration_block(sc, canon["seeds"]), indent=1, default=float))
        d.write_manifest({"label": SIMULATION_LABEL, "tag": tag, "index": index,
                            "versions": canon["versions"], "git": git_record(), "environment": environment_record(),
                            "metric_definitions": "docs/prototype/03_EXPERIMENT_PROTOCOL.md §3"})
    return d.path
