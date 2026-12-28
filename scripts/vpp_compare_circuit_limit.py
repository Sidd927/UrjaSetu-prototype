"""SYNTHETIC / SIMULATED. Old against corrected per-home limit on the same three synthetic days (correction C-01).

The earlier pipeline let one call move a home's whole average load. A battery can only replace the backed-up circuit.
Four rows, all from the shipped three-day synthetic demo:

    old            the earlier limit and the earlier daily target
    old, clipped   the same events, each cut to what its backed-up circuit could really have used
    corrected      the correct limit with the earlier target, so the engine may call other homes instead
    current        the correct limit and a daily target based on it; this is what the pipeline does now

Writes runs/vpp-circuit-limit/<stamp>/comparison.json with a manifest. Usage: python scripts/vpp_compare_circuit_limit.py
"""

from __future__ import annotations

import json
from typing import Any

from urjasetu import pipeline as p
from urjasetu.lab.safe_io import new_output_dir


def summary(r: p.PipelineResult, limit: str) -> dict[str, Any]:
    backed = {h.household_id: p.battery_params(h, p.SEED)[0] for h in r.households}
    events = r.events or []
    return {
        "limit": limit,
        "hours_with_a_target": len(r.targets),
        "target_kwh": round(sum(t.target_kwh for t in r.targets), 2),
        "approved_calls": (r.safety or {})["approved_calls"],
        "events": len(events),
        "delivered_kwh": round(sum(e["kwh"] for e in events), 2),
        "kwh_per_event": round(sum(e["kwh"] for e in events) / max(1, len(events)), 3),
        "events_above_the_backed_up_load": sum(e["kwh"] > backed[e["household_id"]] + 1e-9 for e in events),
        "clipped_to_the_backed_up_load_kwh": round(sum(min(e["kwh"], backed[e["household_id"]]) for e in events), 2),
        "reserve_breaches": len((r.safety or {})["reserve_breaches"]),
    }


def compare() -> dict[str, Any]:
    common: dict[str, Any] = {"load": "synthetic", "outages": "synthetic", "prices": "none"}
    old = summary(p.run_pipeline(**common, load_limit="whole_home_legacy"), "whole home (earlier, wrong)")
    same = summary(
        p.run_pipeline(**common, load_limit="backed_circuit_old_target"), "backed-up circuit, earlier target"
    )
    new = summary(p.run_pipeline(**common), "backed-up circuit, target based on it")
    return {
        "label": "SYNTHETIC AND SIMULATED. Three synthetic days, 40 homes, seed 42. Not a benchmark and not field data.",
        "correction": "C-01",
        "rows": {"old": old, "corrected_same_target": same, "current": new},
        "old_events_clipped_kwh": old["clipped_to_the_backed_up_load_kwh"],
        "old_overstatement_factor": round(old["delivered_kwh"] / old["clipped_to_the_backed_up_load_kwh"], 2),
    }


if __name__ == "__main__":
    out = compare()
    text = json.dumps(out, indent=1, ensure_ascii=False)
    print(text)
    with new_output_dir("vpp-circuit-limit") as d:
        d.write_text("comparison.json", text)
    print(f"Saved in {d.path}")
