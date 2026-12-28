"""CSV/JSON export and a human-readable run report for a dispatch simulation run.

Everything exported here is labelled as simulated output; no field/deployment claim
is made by this module.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from urjasetu.lab.safe_io import write_new_file
from urjasetu.schemas import DispatchRoundResult


def rounds_to_rows(rounds: list[DispatchRoundResult]) -> list[dict]:
    rows: list[dict] = []
    for r in rounds:
        for d in r.decisions:
            rows.append(
                {
                    "timestep": d.timestep,
                    "household_id": d.household_id,
                    "selected": d.selected,
                    "offered_kwh": d.offered_kwh,
                    "reason": d.reason,
                    "target_shift_kwh": r.target_shift_kwh,
                }
            )
    return rows


def export_csv(rounds: list[DispatchRoundResult], path: str | Path) -> Path:
    """Write a NEW CSV (safe writer: protected paths refused, never overwrites, atomic, SHA-256 sidecar manifest)."""
    rows = rounds_to_rows(rounds)
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()) if rows else [])
    writer.writeheader()
    writer.writerows(rows)
    return write_new_file(Path(path), buf.getvalue(), manifest={"label": "SIMULATED OUTPUT"})


def export_json(rounds: list[DispatchRoundResult], path: str | Path) -> Path:
    """Write a NEW JSON file (safe writer: protected paths refused, never overwrites, atomic, sidecar manifest)."""
    payload = {
        "label": "SIMULATED OUTPUT — synthetic fleet, no field data, no grid export implied",
        "rounds": [r.model_dump() for r in rounds],
    }
    return write_new_file(Path(path), json.dumps(payload, indent=2), manifest={"label": "SIMULATED OUTPUT"})


def exclusion_counts(rounds: list[DispatchRoundResult]) -> dict[str, int]:
    """Household-rounds excluded per reason, most common first."""
    counts: dict[str, int] = {}
    for r in rounds:
        for d in r.decisions:
            if not d.selected:
                tag = d.reason.split("(")[0].strip()
                counts[tag] = counts.get(tag, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def build_run_report(rounds: list[DispatchRoundResult]) -> str:
    """A short human-readable summary suitable for a judge-facing demo."""
    total_rounds = len(rounds)
    total_offered = sum(r.total_offered_kwh for r in rounds)
    total_selected_events = sum(len(r.selected_household_ids) for r in rounds)

    lines = [
        "UrjaSetu simulated dispatch run report",
        "SIMULATED OUTPUT ONLY — synthetic fleet and telemetry, no field data, no grid export implied.",
        "",
        f"Dispatch rounds evaluated: {total_rounds}",
        f"Total dispatch events (selections): {total_selected_events}",
        f"Total energy offered across run: {total_offered:.3f} kWh",
        "",
        "Exclusion reasons (count of household-rounds):",
    ]
    for tag, count in exclusion_counts(rounds).items():
        lines.append(f"  - {tag}: {count}")
    return "\n".join(lines)
