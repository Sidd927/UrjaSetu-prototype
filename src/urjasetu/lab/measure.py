"""Measurement sequencing for one paired run (measurement_fp).

Moved verbatim out of ``runner.py`` at 878e182: the ``run_scenario`` measurement calls (lines 95-99 and 130) and the
``replicate`` per-seed measurement and legacy row values (lines 270-287). The legacy measurement modules
(``ledger``, ``fairness``, ``economics``) are called unchanged, in the original order. New WS-01/WS-02 metrics are
computed separately (``metrics``, ``safety_metrics``) and only after the legacy values, so they cannot affect them.

Stage 5B (F-11): the CHOICE of which new measurements are emitted, and under which keys, lives here
(``extended_measurement``, ``extended_row``, ``across_seed_measurement``) and is therefore covered by ``measurement_fp``
and ``run_id``. The harness (``runner``) only assembles, rounds and serialises.
"""

from __future__ import annotations

from typing import Any

from .config import ScenarioConfig
from .economics import economic_cases, evaluate, tornado, wear_cost_inr
from .engine import RunResult
from .fairness import fairness_report
from .ledger import build_ledger
from .metrics import compute as compute_metrics
from .metrics import flat as flat_metrics
from .safety_metrics import across_seeds
from .safety_metrics import compute as compute_safety
from .safety_metrics import flat as flat_safety
from .synth import World

# Keys of the extended measurement whose values are validation errors: never rounded in published artefacts (F-14).
UNROUNDED_ROW_PREFIX = "m_valid_"

HEADLINE_KEYS = ("critical_interruption_household_hours", "unserved_kwh", "critical_unserved_kwh",
                 "dt_overload_kwh_above_rating", "dt_trips", "shed_dt_hours")


def measure_pair(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult) -> dict[str, Any]:
    """Legacy measurement of one paired run, in the 878e182 order: ledger, fairness, economics (base, cases,
    tornado), then per-home wear."""
    ledger = build_ledger(cfg, world, base, urja)
    fair = fairness_report(world, urja)
    econ = evaluate(cfg, world, base, urja, ledger)
    cases = {k: evaluate(cfg, world, base, urja, ledger, e) for k, e in economic_cases(cfg).items()}
    torn = tornado(cfg, world, base, urja, ledger)
    wear_h = wear_cost_inr(world, urja, cfg.economics)
    return {"ledger": ledger, "fairness": fair, "econ": econ, "cases": cases, "tornado": torn, "wear_h": wear_h}


def replicate_row(c: ScenarioConfig, world: World, b: RunResult, u: RunResult) -> dict[str, Any]:
    """The legacy replicate row (21 numeric keys + seed + verdict), exactly as at 878e182."""
    led = build_ledger(c, world, b, u)
    econ = evaluate(c, world, b, u, led)
    return {"seed": c.seed, **{f"avoided_{k}": led["avoided"][k] for k in HEADLINE_KEYS},
            "avoided_feeder_peak_kw": led["avoided"]["feeder_peak_kw"],
            "requested_kwh": led["flexibility"]["requested_kwh"],
            "delivered_kwh": led["flexibility"]["delivered_kwh"],
            "failed_kwh": led["flexibility"]["failed_kwh"],
            "curtailed_kwh": led["flexibility"]["curtailed_kwh"],
            "rebound_extra_import_kwh": led["flexibility"]["rebound_extra_import_kwh"],
            "rebound_peak_kw": led["flexibility"]["rebound_peak_kw"],
            "recharge_energy_required_kwh": led["flexibility"]["recharge_energy_required_kwh"],
            "net_import_change_kwh": led["flexibility"]["net_import_change_kwh"],
            "home_events_called": led["flexibility"]["home_events_called"],
            "reserve_breaches": led["risk"]["reserve_breaches"],
            "event_caused_unserved_kwh": led["risk"]["event_caused_unserved_kwh"],
            "participant_added_critical_unserved_kwh": led["risk"]["participant_added_critical_unserved_kwh"],
            "resource_inr_per_year": econ["perspectives"]["resource_trc_like"],
            "societal_inr_per_year": econ["perspectives"]["societal"], "verdict": led["verdict"]}


def extended_measurement(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult) -> dict[str, Any]:
    """The WS-01/WS-02 bundle sections (``measurement``, ``safety_measurement``), computed after every legacy value."""
    m, pd_ = compute_metrics(cfg, world, base, urja)
    return {"measurement": m, "safety_measurement": compute_safety(cfg, world, base, urja, pd_)}


def extended_row(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult) -> dict[str, float]:
    """The WS-01/WS-02 replicate-row keys (m_*, s0*/s1*); never overlaps a legacy row key."""
    m, pd_ = compute_metrics(cfg, world, base, urja)
    return {**flat_metrics(m), **flat_safety(compute_safety(cfg, world, base, urja, pd_))}


def across_seed_measurement(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Across-seed safety uncertainty (S11) for one replicate set."""
    return across_seeds(rows)
