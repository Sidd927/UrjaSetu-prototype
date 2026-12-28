"""Orchestrates one reproducible run: synth -> forecast -> paired simulations -> ledger -> economics.

The result bundle is a plain JSON-serialisable dict. ``run_id`` is derived from the canonical config,
the code/model versions and the seed only, so identical inputs give identical IDs and identical results.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

import numpy as np

from .audit import chain, verify
from .audit import head as audit_head
from .config import BLOCKS_PER_DAY, DT_H, SEGMENTS, ScenarioConfig
from .domain import MECH_LABELS, MECH_NAMES, OUTCOMES, REASONS
from .engine import CAUSE_NAMES
from .measure import (
    HEADLINE_KEYS,
    UNROUNDED_ROW_PREFIX,
    across_seed_measurement,
    extended_measurement,
    extended_row,
    measure_pair,
    replicate_row,
)
from .messages import previews
from .orchestration import execute_pair, execute_replicates
from .provenance import (
    BUNDLE_SCHEMA,
    LEGACY_CODE_FINGERPRINT,
    artifact_id_for,
    forecast_feature_versions,
    run_id_for,
    versions_block,
)
from .summary_stats import summarise

__all__ = ["CODE_FINGERPRINT", "HEADLINE_KEYS", "replicate", "result_hash", "run_id_for", "run_scenario"]

LIMITATIONS = [
    "All household, feeder, weather and behaviour data are SYNTHETIC; nothing is calibrated to a real feeder.",
    "No real device, inverter, smart plug, SMS or IVR is controlled or contacted; commands are simulated.",
    "Interrupting an inverter's mains input (EP-2/EP-3) is an EXPERIMENTAL HYPOTHESIS that requires qualified bench validation; it is not a production control strategy.",
    "EP-4 (OEM-controlled inverter) assumes a documented manufacturer interface that has NOT been verified to exist.",
    "The safety gate is a software policy check inside a simulation, not certified electrical protection.",
    "Battery wear uses vendor cycle-life claims with a derate; real degradation depends on heat, charging and chemistry.",
    "Economic values are assumptions applied to simulated quantities; the DFPO incentive accrues to DISCOMs, not to UrjaSetu.",
    "Transformer protection thresholds and the shortfall-shedding rule are stylised assumptions.",
]


def _r(x: Any, nd: int = 3) -> Any:
    if isinstance(x, float):
        return None if np.isnan(x) else round(x, nd)
    if isinstance(x, dict):
        return {k: _r(v, nd) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_r(v, nd) for v in x]
    if isinstance(x, np.floating):
        return _r(float(x), nd)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


# Fingerprints and run identity live in provenance.py (Stage 4 v1.3, four fingerprints). The legacy 12-hex
# fingerprint is kept under its old name for continuity (health endpoint, benchmark provenance); it is not in run_id.
CODE_FINGERPRINT = LEGACY_CODE_FINGERPRINT


def assumptions_table(cfg: ScenarioConfig) -> list[dict[str, Any]]:
    rows = []
    for section in ("fleet", "devices", "grid", "safety", "dispatch", "faults", "forecast", "economics"):
        model = getattr(cfg, section)
        serialised = model.model_dump()  # the table mirrors the serialised configuration (a v1 feature version is
        for name, field in type(model).model_fields.items():  # omitted there, so historical bundles are unchanged)
            if name not in serialised:
                continue
            val = getattr(model, name)
            if isinstance(val, list) and len(val) > 6:
                val = f"{len(val)} entries"
            rows.append({"section": section, "parameter": name, "value": val,
                         "description": field.description or "", "status": "ASSUMPTION" if section != "safety"
                         else "POLICY (candidate default, D-14)"})
    return rows


def run_scenario(cfg: ScenarioConfig, include_timeseries: bool = True) -> dict[str, Any]:
    pair = execute_pair(cfg)  # orchestration_fp: world -> forecast -> baseline -> UrjaSetu
    world, fc, base, urja = pair.world, pair.fc, pair.base, pair.urja
    m = measure_pair(cfg, world, base, urja)  # measurement_fp: legacy measurement, original order
    ledger, fair, econ, cases, torn = m["ledger"], m["fairness"], m["econ"], m["cases"], m["tornado"]
    pop = world.pop
    ids = pop.hh_id
    rating = world.dt_rating_kw(cfg)
    S, n_dt = cfg.season_days, cfg.fleet.n_transformers

    # --- events (per day)
    events = []
    for p in urja.plans:
        d = p.day
        dl = urja.dt_delivered_kwh[d * BLOCKS_PER_DAY:(d + 1) * BLOCKS_PER_DAY]
        oc = [o for o in urja.outcomes if o["day"] == d]
        events.append({
            "day": d, "status": p.status, "status_reason": p.status_reason,
            "window": list(p.window) if p.window else None,
            "dt_required_kw": p.dt_required_kw, "dt_target_kw": p.dt_target_kw, "dt_expected_kw": p.dt_expected_kw,
            "dt_delivered_peak_kw": [round(float(x), 3) for x in (dl.max(axis=0) / DT_H)],
            "delivered_kwh": round(float(dl.sum()), 4), "selected": len(p.selected), "vetoes": len(p.vetoes),
            "forecast_peak_kw": [round(x, 2) for x in p.forecast_peak_kw], "shortfall_announced": p.shortfall_announced,
            "shortfall_actual": bool(world.shortfall_depth[d] > 0),
            "predicted_rebound_kw": p.predicted_rebound_kw,
            "outcomes": dict(sorted({k: sum(1 for o in oc if o["end_reason"] == k) for k in
                                     {o["end_reason"] for o in oc}}.items())),
        })
    decisions = []
    for p in urja.plans:
        for rec in p.decisions:
            decisions.append({"day": p.day, "hh_id": ids[rec["h"]], **{k: v for k, v in rec.items() if k != "h"}})
    outcomes = [{"hh_id": ids[o["h"]], **{k: v for k, v in o.items() if k != "h"}} for o in urja.outcomes]

    # --- households
    wear_h = m["wear_h"]
    households = []
    for h in range(pop.n):
        households.append({
            "hh_id": ids[h], "dt": int(pop.dt[h]), "segment": SEGMENTS[pop.segment[h]],
            "has_inverter": bool(pop.has_inverter[h]), "participant": bool(pop.participant[h]),
            "mechanism": MECH_NAMES[pop.mechanism[h]] if pop.mechanism[h] >= 0 else None,
            "plug_connected": bool(pop.plug_connected[h]), "chemistry": "LFP" if pop.lfp[h] else ("LEAD_ACID" if pop.has_inverter[h] else None),
            "nominal_kwh": float(pop.nominal_kwh[h]), "soh_sim_truth": round(float(pop.soh[h]), 3),
            "critical_kw": round(float(pop.critical_kw[h]), 3), "medical_flag": bool(pop.medical[h]),
            "events_called": int(urja.home["events_called"][h]), "events_delivered": int(urja.home["events_delivered"][h]),
            "delivered_kwh": round(float(urja.home["delivered_kwh"][h]), 4),
            "critical_unserved_kwh_baseline": round(float(base.home["critical_unserved_kwh"][h]), 4),
            "critical_unserved_kwh_urjasetu": round(float(urja.home["critical_unserved_kwh"][h]), 4),
            "reserve_breaches": int(urja.home["reserve_breaches"][h]),
            "wear_inr_season": round(float(wear_h[h]), 2),
        })

    # --- timeseries (per DT per block)
    ts: dict[str, Any] = {}
    if include_timeseries:
        ts = {
            "rating_kw": rating, "blocks_per_day": BLOCKS_PER_DAY,
            "baseline_load_kw": np.round(base.dt_load_kw.T, 2).tolist(),
            "urjasetu_load_kw": np.round(urja.dt_load_kw.T, 2).tolist(),
            "baseline_prospective_kw": np.round(base.dt_prospective_kw.T, 2).tolist(),
            "urjasetu_prospective_kw": np.round(urja.dt_prospective_kw.T, 2).tolist(),
            "baseline_cause": base.dt_cause.T.tolist(), "urjasetu_cause": urja.dt_cause.T.tolist(),
            "delivered_kw": np.round(urja.dt_delivered_kwh.T / DT_H, 3).tolist(),
            "forecast_p50_kw": np.round(fc.season_p50.transpose(1, 0, 2).reshape(n_dt, -1), 2).tolist(),
            "forecast_p10_kw": np.round(fc.season_p10.transpose(1, 0, 2).reshape(n_dt, -1), 2).tolist(),
            "forecast_p90_kw": np.round(fc.season_p90.transpose(1, 0, 2).reshape(n_dt, -1), 2).tolist(),
            "underlying_kw": np.round(fc.season_actual.transpose(1, 0, 2).reshape(n_dt, -1), 2).tolist(),
            "feeder_unserved_kwh_baseline": np.round(base.dt_unserved_kwh.sum(axis=1), 3).tolist(),
            "feeder_unserved_kwh_urjasetu": np.round(urja.dt_unserved_kwh.sum(axis=1), 3).tolist(),
            "cause_names": CAUSE_NAMES,
            "participant_soc_mean_urjasetu": np.round(urja.soc[:, pop.participant].mean(axis=1), 4).tolist()
            if pop.participant.any() else [],
            "participant_soc_mean_baseline": np.round(base.soc[:, pop.participant].mean(axis=1), 4).tolist()
            if pop.participant.any() else [],
        }

    # --- messages for one representative selected home (first event day)
    sample = None
    for p in urja.plans:
        if p.selected:
            hp = p.selected[0]
            o = next((x for x in urja.outcomes if x["h"] == hp.h and x["day"] == p.day), None)
            kwh = o["delivered_kwh"] if o else 0.0
            sample = {"hh_id": ids[hp.h], "day": p.day, "mechanism": MECH_NAMES[pop.mechanism[hp.h]],
                      "messages": previews(int(pop.mechanism[hp.h]), hp.start_block, hp.end_block,
                                           cfg.safety.backup_floor_hours, kwh,
                                           cfg.economics.credit_inr_per_event + cfg.economics.credit_inr_per_kwh * kwh)}
            break

    audit_entries = [{"run": "baseline", **e} for e in base.audit] + [{"run": "urjasetu", **e} for e in urja.audit]
    audit_entries += [{"run": "urjasetu", "t": tr["t"], "type": "DT_TRIP", "dt": tr["dt"], "loading_pct": tr["loading_pct"]}
                      for tr in urja.trips]
    chained = chain(_r(audit_entries))
    ok, bad = verify(chained)

    led = ledger
    flex = led["flexibility"]
    summary = {
        "simulated_homes": pop.n, "inverter_homes": int(pop.has_inverter.sum()),
        "participating_homes": int(pop.participant.sum()),
        "participants_by_mechanism": {m: int(((pop.mechanism == i) & pop.participant).sum()) for i, m in enumerate(MECH_NAMES)},
        "transformers": n_dt, "transformer_rating_kw": rating, "season_days": S,
        "event_days": flex["events_planned_days"], "home_events_called": flex["home_events_called"],
        "forecast_model": fc.selected_model,
        "forecast_peak_kw_max": round(float(fc.season_p50.max()), 2),
        "forecast_peak_block_mode": int(np.bincount(fc.season_p50.argmax(axis=2).ravel()).argmax()),
        "requested_kwh": flex["requested_kwh"], "delivered_kwh": flex["delivered_kwh"],
        "delivery_ratio": flex["delivery_ratio"], "rebound_extra_import_kwh": flex["rebound_extra_import_kwh"],
        "headline": {
            "metric": led["definition"]["headline_metric"],
            "baseline": led["baseline"]["critical_interruption_household_hours"],
            "urjasetu": led["urjasetu"]["critical_interruption_household_hours"],
            "avoided": led["avoided"]["critical_interruption_household_hours"],
            "verdict": led["verdict"],
        },
        "unserved_kwh_avoided": led["avoided"]["unserved_kwh"],
        "overload_kwh_avoided": led["avoided"]["dt_overload_kwh_above_rating"],
        "trips_avoided": led["avoided"]["dt_trips"],
        "safety_vetoes": led["risk"]["safety_vetoes"], "reserve_breaches": led["risk"]["reserve_breaches"],
        "estop_triggered": urja.estop_time is not None,
        "resource_value_inr_per_year": econ["perspectives"]["resource_trc_like"],
        "societal_value_inr_per_year": econ["perspectives"]["societal"],
        "mode": "SIMULATION",
    }
    rid = run_id_for(cfg)
    bundle: dict[str, Any] = {
        "meta": {
            "run_id": rid, "artifact_id": artifact_id_for(rid), "bundle_schema": BUNDLE_SCHEMA, "scenario": cfg.name, "description": cfg.description, "seed": cfg.seed,
            "config_hash": cfg.config_hash(),
            "versions": {**versions_block(), "forecast_model": fc.selected_model,
                         **forecast_feature_versions(cfg)},
            "mode": "SIMULATION — synthetic data; no real devices or households",
            "provenance": {"data": "SYNTHETIC", "results": "SIMULATED", "prices_costs": "ASSUMPTION"},
        },
        "config": cfg.model_dump(mode="json"),
        "summary": summary,
        "forecast": {"selected_model": fc.selected_model, "selection_reason": fc.selection_reason,
                     "splits_season_day_index": fc.splits, "evaluation": fc.evaluation, "season_evaluation": fc.season_eval,
                     "residual_q10_kw": fc.residual_q10_kw, "residual_q90_kw": fc.residual_q90_kw,
                     "interval_coverage_validation": fc.interval_coverage_val, "test_series": fc.test_series,
                     "provenance": fc.provenance},
        "ledger": ledger, "fairness": fair,
        "economics": {"base": econ, "cases": {k: {"perspectives": v["perspectives"], "per_participant": v["per_participant"],
                                                  "viable": v["viable"], "break_even": v["break_even"]} for k, v in cases.items()},
                      "tornado": torn},
        "events": events, "decisions": decisions, "outcomes": outcomes, "households": households,
        "timeseries": ts, "messages_sample": sample,
        "audit": {"verified": ok, "first_bad_index": bad, "entries": chained, "head_hash": audit_head(chained),
                  "count": len(chained)},
        "reference": {"reasons": REASONS, "outcomes": OUTCOMES, "mechanisms": MECH_LABELS},
        "assumptions": assumptions_table(cfg), "limitations": LIMITATIONS,
    }
    # WS-01/WS-02 (Stage 4 v1.3): new sections only, computed post hoc after every legacy value. Which sections are
    # emitted is decided in measure.py (measurement_fp); see docs/provenance/WS01_WS02_IMPLEMENTATION_REPORT.md.
    extended = extended_measurement(cfg, world, base, urja)
    bundle.update(extended)
    bundle = _r(bundle)
    # Validation errors are evidence: published unrounded (F-14). 3-dp rounding would show ~1e-6 kWh as 0.0.
    bundle["measurement"]["validation"] = extended["measurement"]["validation"]
    # The paired checkpoint section (SOC values, thresholds, deficits) is published unrounded too, so every
    # classification can be re-derived from the bundle (Stage 5F).
    bundle["safety_measurement"]["paired_checkpoints"] = extended["safety_measurement"]["paired_checkpoints"]
    bundle["meta"]["result_hash"] = result_hash(bundle)
    return bundle


def result_hash(bundle: dict[str, Any]) -> str:
    body = {k: v for k, v in bundle.items() if k != "meta"}
    return "sha256:" + hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def replicate(cfg: ScenarioConfig, n: int) -> dict[str, Any]:
    """Paired runs over n seeds -> distribution of avoided quantities (uncertainty from replicates).

    Execution (orchestration_fp) and measurement (measurement_fp) are delegated; this function only assembles and
    rounds the output (harness_fp). Rows and statistics of the legacy keys are unchanged from 878e182.
    """
    rows = []
    for pair in execute_replicates(cfg, n):
        row = replicate_row(pair.cfg, pair.world, pair.base, pair.urja)  # legacy keys first, unchanged
        new = extended_row(pair.cfg, pair.world, pair.base, pair.urja)
        if set(new) & set(row):
            raise RuntimeError("new metric keys must never shadow legacy row keys")
        row.update(new)
        rows.append(row)
    stats, verdicts = summarise(rows)
    out = _r({"replicates": n, "seeds": [r["seed"] for r in rows], "rows": rows, "stats": stats, "verdicts": verdicts,
              "safety_uncertainty": across_seed_measurement(rows)})
    for rounded, exact in zip(out["rows"], rows, strict=True):  # validation errors stay unrounded (F-14)
        rounded.update({k: v for k, v in exact.items() if k.startswith(UNROUNDED_ROW_PREFIX)})
    return out
