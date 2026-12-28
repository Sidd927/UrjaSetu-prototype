"""SIMULATED. Records what the demonstration must show, or checks that this machine still shows it.

    python scripts/vpp_demo_manifest.py            compares a fresh run with docs/vpp/results/demo_manifest.json
    python scripts/vpp_demo_manifest.py --product  the same for product vpp-1.1 and demo_manifest_vpp-1.1.json
    add --write                                    records a fresh run in a new folder runs/vpp-demo-manifest/<stamp>/

The first file belongs to engine vpp-1.0 as it was frozen: seed 2026, no grid check. It is history and is never replaced. The
second holds the evenings that the website shows now: typical, favourable and adverse, and the typical evening at 400 homes, in
which two homes are stopped at their start. Both run all steps, exactly as the buttons on the site do.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from urjasetu.lab.safe_io import new_output_dir
from urjasetu.vpp import VPP_VERSION
from urjasetu.vpp.benchmark import code_fingerprint
from urjasetu.vpp.config import DEMO_SEED
from urjasetu.vpp.ops import ADVERSE_SEED, DEFAULT_SEED, PRODUCT_VERSION
from urjasetu.vpp.ops.accounts import ACCOUNTS_VERSION
from urjasetu.vpp.ops.grid import GRID_VERSION
from urjasetu.vpp.safety import SAFETY_VERSION
from urjasetu.vpp.service import Demo

RESULTS = Path(__file__).resolve().parents[1] / "docs" / "vpp" / "results"
FILE = RESULTS / "demo_manifest.json"
PRODUCT_FILE = RESULTS / "demo_manifest_vpp-1.1.json"
EVENINGS = {
    "typical": ("n40", DEFAULT_SEED),
    "favourable": ("n40", DEMO_SEED),
    "adverse": ("n40", ADVERSE_SEED),
    "typical_400_homes": ("n400", DEFAULT_SEED),
}
SHOWN = ("delivered_kwh", "gap_kwh_without", "gap_kwh_with", "peak_kw_without", "peak_kw_with", "overload_minutes_without",
         "overload_minutes_with", "evening_kwh_without", "evening_kwh_with", "recharge_total_kwh", "rebound_kw_max", "reserve_breaches",
         "backup_harm_h", "export_kwh")  # fmt: skip


def run() -> dict[str, Any]:
    d = Demo("n40", DEMO_SEED, grid_check=False)  # the frozen engine alone
    d.create(operator="Demo operator")
    d.notify()
    d.dispatch()
    d.settle()
    report, phase = d.report(), d.network_view()["busiest_phase"]
    ev = report["event"]
    outcomes = Counter(o["status"] for o in d.results_view()["outcomes"])
    assert d.event is not None and d.event.settlement is not None
    value = d.event.settlement["value"]
    return {
        "label": "SIMULATED on SYNTHETIC homes. Not field data.",
        "scenario": "n40",
        "seed": DEMO_SEED,
        "engine": VPP_VERSION,
        "safety": SAFETY_VERSION,
        "code_fingerprint": code_fingerprint(),
        "config_hash": report["config_hash"],
        "date": report["date"],
        "window": [ev["need"]["start"], ev["need"]["end"]],
        "plan": {
            k: ev["summary"][k]
            for k in ("homes", "enrolled", "eligible", "selected", "requested_kwh", "planned_kwh", "expected_kwh")
        },
        "outcomes": dict(sorted(outcomes.items())),
        "result": {k: report["results"][k] for k in SHOWN},
        "busiest_phase_minutes_over_100_percent": [phase["minutes_over_without"], phase["minutes_over_with"]],
        "value_inr": {k: value[k] for k in ("whole_system_net_inr", "operator_net_inr", "household_net_inr")},
        "audit": {"entries": report["audit"]["count"], "verified": report["audit"]["verified"]},
    }


def shown(scenario: str, seed: int) -> dict[str, Any]:
    """One evening of the product, from the plan to the accounts."""
    d = Demo(scenario, seed)
    d.create(operator="Demo operator")
    d.notify()
    d.dispatch()
    d.settle()
    report, net = d.report(), d.network_view()
    accounts, ev = d.settlement_view()["accounts"], report["event"]
    assert d.event is not None and d.event.grid is not None
    g = d.event.grid
    rows = d.results_view()["outcomes"]
    return {
        "scenario": scenario,
        "seed": seed,
        "config_hash": report["config_hash"],
        "window": [ev["need"]["start"], ev["need"]["end"]],
        "plan": {
            k: ev["summary"][k]
            for k in ("homes", "enrolled", "eligible", "held_back", "selected", "requested_kwh", "planned_kwh")
        },
        "grid_check": {
            "status": g["status"],
            "phases_checked": g["phases_checked"],
            "held_back": [[h["id"], h["phase"], h["time"]] for h in g["held_back"]],
            "summary": g["summary"],
        },
        "homes": {o["id"]: o["state"] for o in rows} if scenario == "n40" else None,
        "states": dict(sorted(Counter(o["state"] for o in rows).items())),
        "protective_stops": {o["id"]: o["explanation"] for o in rows if o["state"] == "PROTECTIVE_STOP"},
        "result": {k: report["results"][k] for k in SHOWN},
        "phase_minutes_over_100_percent": {
            p["phase"]: {k: p[k] for k in ("over_without", "over_with", "new_over", "worse_while_over")}
            for p in net["phases"]
        },
        "network_summary": net["summary"],
        "net_inr": accounts["net"],
        "operator_net_without_bills_inr": accounts["operator_without_bills"],
        "audit": {"entries": report["audit"]["count"], "verified": report["audit"]["verified"]},
    }


def run_product() -> dict[str, Any]:
    return {
        "label": "SIMULATED on SYNTHETIC homes. Not field data.",
        "product": PRODUCT_VERSION,
        "engine": VPP_VERSION,
        "code_fingerprint": code_fingerprint(),
        "safety": SAFETY_VERSION,
        "grid": GRID_VERSION,
        "accounts": ACCOUNTS_VERSION,
        "evenings": {name: shown(*what) for name, what in EVENINGS.items()},
    }


def differences(a: Any, b: Any, at: str = "") -> list[str]:
    """Where two manifests differ. Numbers may differ in the last digits between processors, so 1 in 10,000 is allowed."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [
            x for k in sorted(a.keys() | b.keys()) for x in differences(a.get(k), b.get(k), f"{at}.{k}".lstrip("."))
        ]
    if isinstance(a, float) or isinstance(b, float):
        same = (
            isinstance(a, (int, float))
            and isinstance(b, (int, float))
            and math.isclose(a, b, rel_tol=1e-4, abs_tol=1e-6)
        )
        return [] if same else [f"{at}: expected {a}, got {b}"]
    return [] if a == b else [f"{at}: expected {a}, got {b}"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--product", action="store_true")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    file = PRODUCT_FILE if args.product else FILE
    now = json.loads(json.dumps(run_product() if args.product else run()))
    if args.write:
        with new_output_dir("vpp-demo-manifest") as d:
            d.write_text(file.name, json.dumps(now, indent=1, ensure_ascii=False) + "\n")
            d.write_manifest({"purpose": "demo manifest"})
        print(f"Saved in {d.path}")
        return 0
    wrong = differences(json.loads(file.read_text(encoding="utf-8")), now)
    print("\n".join(wrong) if wrong else "The demonstration matches its manifest.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
