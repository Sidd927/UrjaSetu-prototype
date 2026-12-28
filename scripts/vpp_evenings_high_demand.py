"""EXPLORATORY SYNTHETIC. What planning for the high end of demand gives on the evenings the middle forecast calls quiet.

    python scripts/vpp_evenings_high_demand.py           84 evenings, about a minute on six processes
    python scripts/vpp_evenings_high_demand.py --check   three of them again, against the published copy

The operator may tick "Plan for the high end of the range" when the middle forecast asks for no event. This runs every such
evening among the 200 of docs/vpp/results/demo_evenings_missed.json with the box ticked, from plan to settlement, also those
that were not short in the end. It picks nothing.

A run writes a new folder runs/vpp-evenings-high-demand/<stamp>/. The published copy is
docs/vpp/results/demo_evenings_high_demand.json, which the website reads.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from urjasetu.lab.safe_io import new_output_dir
from urjasetu.vpp import VPP_VERSION
from urjasetu.vpp.benchmark import code_fingerprint
from urjasetu.vpp.ops import PRODUCT_VERSION, evenings
from urjasetu.vpp.ops.accounts import ACCOUNTS_VERSION
from urjasetu.vpp.ops.grid import GRID_VERSION
from urjasetu.vpp.service import Demo

RESULTS = Path(__file__).resolve().parents[1] / "docs" / "vpp" / "results"
FILE = RESULTS / "demo_evenings_high_demand.json"
SHORT = 0.1  # kWh, the same line as in demo_evenings_missed.json


def one(seed: int) -> dict[str, Any]:
    d = Demo("n40", seed)
    row = evenings.run(d, "p90")
    high = d.event_view()["event"]["effect"]["high"]
    return row | {"warned": high["worse"]}


def summary(rows: list[dict[str, Any]], quiet: dict[int, float]) -> dict[str, Any]:
    """``quiet`` holds the shortage of each evening without an event; a refused plan has none in its own row."""
    cut = {r["seed"]: r[evenings.PRIMARY] for r in rows}
    short = [s for s in cut if quiet[s] > SHORT]
    needless = [r for r in rows if quiet[r["seed"]] <= SHORT]

    def add(k: str, x: list[dict[str, Any]] = rows) -> float:
        return sum(r.get(k) or 0 for r in x)

    return {
        "evenings": len(rows),
        "short": len(short),
        "shortage_kwh": sum(quiet[r["seed"]] for r in rows),
        "shortage_cut_kwh": add(evenings.PRIMARY),
        "median_cut_on_short_evenings_kwh": float(np.median([cut[s] for s in short])),
        "shortage_grew": [r["seed"] for r in rows if cut[r["seed"]] < -1e-9],
        "shortage_grew_and_warned": sum(r["warned"] for r in rows if cut[r["seed"]] < -1e-9),
        "asked": add("asked"),
        "started": add("started"),
        "nobody_asked": sum(r["asked"] == 0 for r in rows),
        "nobody_started": sum(r["started"] == 0 for r in rows),
        "phase_new_over_minutes": add("phase_new_over_minutes"),
        "phase_worse_minutes": add("phase_worse_minutes"),
        "reserve_breaches": add("reserve_breaches"),
        "backup_harm_h": add("backup_harm_h"),
        "combined_net_inr": add("combined_net_inr"),
        "not_short": {
            "evenings": len(needless),
            "asked": add("asked", needless),
            "combined_net_inr": add("combined_net_inr", needless),
        },
    }


def check() -> int:
    kept = {r["seed"]: r for r in json.loads(FILE.read_text(encoding="utf-8"))["rows"]}
    wrong = []
    for seed in (987142, 987143, 987173):
        new = json.loads(json.dumps(one(seed)))
        for k in sorted(kept[seed].keys() | new.keys()):
            a, b = kept[seed].get(k), new.get(k)
            if a != b and not (
                isinstance(a, float) and b is not None and math.isclose(a, b, rel_tol=1e-4, abs_tol=1e-6)
            ):
                wrong.append(f"{seed}.{k}: expected {a}, got {b}")
    print("\n".join(wrong) if wrong else "The evenings match their published figures.")
    return 1 if wrong else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    if ap.parse_args().check:
        return check()
    missed = json.loads((RESULTS / "demo_evenings_missed.json").read_text(encoding="utf-8"))["rows"]
    quiet = {r["seed"]: r["shortage_kwh"] for r in missed if not r["event"] and r["event_if_planned_for_high_demand"]}
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(one, quiet, chunksize=4))
    body = {
        "label": "EXPLORATORY SYNTHETIC. Simulated evenings, not field data and not a confirmatory test.",
        "what": "Every evening of the 200 on which the middle forecast asks for no event and the high end does, "
        "planned for the high end",
        "scenario": "n40",
        "versions": {
            "product": PRODUCT_VERSION,
            "engine": VPP_VERSION,
            "engine_fingerprint": code_fingerprint(),
            "grid": GRID_VERSION,
            "accounts": ACCOUNTS_VERSION,
        },
        "short_means_more_than_kwh": SHORT,
        "summary": summary(rows, quiet),
        "rows": rows,
    }
    with new_output_dir("vpp-evenings-high-demand") as d:
        d.write_text("demo_evenings_high_demand.json", json.dumps(body, indent=1, ensure_ascii=False) + "\n")
        d.write_manifest({"purpose": "planning for the high end of demand, exploratory"})
    print(f"Saved in {d.path}")
    print(json.dumps(body["summary"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
