"""EXPLORATORY SYNTHETIC. What the comparison of evenings leaves out, and how often its "high end" was passed.

    python scripts/vpp_evenings_missed.py           the same 200 evenings, about a minute on six processes
    python scripts/vpp_evenings_missed.py --check   three of them again, against the published copy

The three evenings of the demonstration were picked among those on which the forecast asked for an event. This script looks
at all 200. For each it runs the evening without an event and writes down whether power really ran short. It also counts how
often the street and its phases went above the forecast's high end, and how often a home gave more than the safety check's
"highest likely load". It picks nothing and changes nothing: docs/vpp/results/demo_evenings.json stays as it was.

A run writes a new folder runs/vpp-evenings-missed/<stamp>/. The published copy is docs/vpp/results/demo_evenings_missed.json.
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
from urjasetu.vpp.ops import PRODUCT_VERSION
from urjasetu.vpp.ops.grid import EVENING, GRID_VERSION, power_flow
from urjasetu.vpp.service import Demo
from urjasetu.vpp.twin import baseline_day

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "docs" / "vpp" / "results" / "demo_evenings_missed.json"
SEEDS = range(987001, 987201)
SHORT = 0.1  # kWh. The same line below which demo_evenings.json gives no share of the shortage covered
HOURS = slice(72, 88)  # 18:00 to 22:00, the middle of the evening. An event may sit anywhere from 17:30 to 23:00


def one(seed: int) -> dict[str, Any]:
    d = Demo("n40", seed)
    w, day, g = d.setting.world, d.setting.today, d._grid
    base = baseline_day(w, d.setting.state, day)
    supply = w.supply(w.hist + day, forecast=False)
    gap = np.maximum(base.total_load - supply, 0.0)
    need = d.need()
    row: dict[str, Any] = {
        "seed": seed,
        "event": need.window is not None,
        "event_if_planned_for_high_demand": d.need("p90").window is not None,
        "shortage_kwh": float(gap[68:].sum()) / 4,
        "shortage_event_hours_kwh": float(gap[HOURS].sum()) / 4,
        "forecast_shortage_kwh": float(np.maximum(d.fc["p50"] - d.fc["supply"], 0.0)[68:].sum()) / 4,
        "demand_above_forecast_kw": float((base.total_load - d.fc["p50"])[HOURS].mean()),
        "supply_below_forecast_kw": float((d.fc["supply"] - supply)[HOURS].mean()),
        "street_above_high_end": float((base.total_load > d.fc["p90"])[HOURS].mean()),
    }
    assert g is not None and g.phases is not None
    s = w.cfg.scenario
    ph = [int(p or 0) for p in g.phases.phase]
    real = power_flow(w, base.home_import[:, EVENING] + s.non_residential_kw / s.homes_per_transformer, ph).loading
    row["phase_above_high_end"] = float((real > g.phase_high)[:, HOURS.start - 68 : HOURS.stop - 68].mean())
    if row["event"]:
        ev = d.create()
        row["grid_status"] = ev.grid["status"] if ev.grid else None
        runs = above = 0
        if row["grid_status"] != "refused":
            d.notify()
            d.dispatch()
            assert ev.result is not None
            for o in ev.result.outcomes:
                r = d._by_id(o.household_id)
                if o.status == "completed" and r is not None and r.backed_error is not None:
                    runs += 1
                    highest = o.slot.planned_kwh * (1.0 + d.setting.cfg.safety.load_z * r.backed_error)
                    above += o.delivered_kwh > highest
        row |= {"completed": runs, "gave_more_than_highest_likely": above}
    return row


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Every sentence in the documents and on the site about the evenings left out comes from here."""
    ev, no = [r for r in rows if r["event"]], [r for r in rows if not r["event"]]
    published = json.loads((FILE.parent / "demo_evenings.json").read_text(encoding="utf-8"))
    cut = {r["seed"]: r.get("shortage_cut_kwh") or 0.0 for r in published["rows"]}
    short = [r for r in rows if r["shortage_kwh"] > SHORT]
    total = sum(r["shortage_kwh"] for r in rows)

    def group(x: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "evenings": len(x),
            "short": sum(r["shortage_kwh"] > SHORT for r in x),
            "shortage_kwh": sum(r["shortage_kwh"] for r in x),
            "largest_shortage_kwh": max((r["shortage_kwh"] for r in x), default=0.0),
        }

    runs = sum(r.get("completed", 0) for r in ev)
    return {
        "with_event": group(ev),
        "without_event": group(no),
        "missed_but_planned_for_high_demand": sum(
            r["shortage_kwh"] > SHORT and r["event_if_planned_for_high_demand"] for r in no
        ),
        "median_cut_on_short_evenings_kwh": float(np.median([cut[r["seed"]] for r in short])),
        "share_of_all_shortage_cut": sum(cut.values()) / total,
        "street_above_high_end": float(np.mean([r["street_above_high_end"] for r in ev])),
        "phase_above_high_end": float(np.mean([r["phase_above_high_end"] for r in ev])),
        "completed_runs": runs,
        "gave_more_than_highest_likely": sum(r.get("gave_more_than_highest_likely", 0) for r in ev) / runs,
    }


def check() -> int:
    kept = {r["seed"]: r for r in json.loads(FILE.read_text(encoding="utf-8"))["rows"]}
    wrong = []
    for seed in (987071, 987002, 987142):
        new = json.loads(json.dumps(one(seed)))
        for k, a in kept[seed].items():
            b = new.get(k)
            if a != b and not (isinstance(a, float) and math.isclose(a, b, rel_tol=1e-4, abs_tol=1e-6)):
                wrong.append(f"{seed}.{k}: expected {a}, got {b}")
    print("\n".join(wrong) if wrong else "The evenings match their published figures.")
    return 1 if wrong else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    if ap.parse_args().check:
        return check()
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(one, SEEDS, chunksize=5))
    body = {
        "label": "EXPLORATORY SYNTHETIC. Simulated evenings, not field data and not a confirmatory test.",
        "what": "All 200 evenings of demo_evenings.json, also those on which the forecast asked for no event",
        "scenario": "n40",
        "seeds": [SEEDS.start, SEEDS.stop - 1],
        "versions": {
            "product": PRODUCT_VERSION,
            "engine": VPP_VERSION,
            "engine_fingerprint": code_fingerprint(),
            "grid": GRID_VERSION,
        },
        "short_means_more_than_kwh": SHORT,
        "summary": summary(rows),
        "rows": rows,
    }
    with new_output_dir("vpp-evenings-missed") as d:
        d.write_text("demo_evenings_missed.json", json.dumps(body, indent=1, ensure_ascii=False) + "\n")
        d.write_manifest({"purpose": "what the representative evenings leave out, exploratory"})
    print(f"Saved in {d.path}")
    print(json.dumps(body["summary"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
