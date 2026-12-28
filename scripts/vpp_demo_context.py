"""SIMULATED. Where the demonstration evening stands among other evenings of the same kind.

    python scripts/vpp_demo_context.py

Runs the 40-home demonstration for seed 2026 and for seeds 1 to 120, with the same scripted hot and still evening, so that
nobody takes one good evening for a normal one. Writes a new folder runs/vpp-demo-context/<stamp>/. The published copy is docs/vpp/results/demo_context.json.
The website quotes that copy.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from typing import Any

import numpy as np

from urjasetu.lab.safe_io import new_output_dir
from urjasetu.vpp import VPP_VERSION
from urjasetu.vpp.benchmark import code_fingerprint
from urjasetu.vpp.config import DEMO_SEED
from urjasetu.vpp.service import Demo

OTHERS = range(1, 121)


def one(seed: int) -> dict[str, Any] | None:
    d = Demo("n40", seed, grid_check=False)  # the published file is about engine vpp-1.0 alone
    if d.need().window is None:
        return None
    d.create()
    d.notify()
    ev = d.dispatch()
    assert ev.metrics is not None
    m, short = ev.metrics, ev.metrics["gap_kwh_without"]
    return {
        "seed": seed,
        "delivered_kwh": m["delivered_kwh"],
        "delivered_share_of_request": m["delivered_kwh"] / ev.plan.summary["requested_kwh"],
        "shortage_cut_kwh": short - m["gap_kwh_with"],
        "shortage_covered": (short - m["gap_kwh_with"]) / short if short > 0.1 else None,
    }


def main() -> None:
    with ProcessPoolExecutor(6) as pool:
        demo, *rest = pool.map(one, [DEMO_SEED, *OTHERS])
    ran = [x for x in rest if x is not None]
    assert demo is not None
    keys = [k for k in demo if k != "seed"]

    def values(k: str) -> list[float]:
        return [x[k] for x in ran if x[k] is not None]

    body = {
        "label": "SIMULATED on SYNTHETIC homes. Not field data.",
        "engine": VPP_VERSION,
        "code_fingerprint": code_fingerprint(),
        "what": "The scripted 40-home evening, run for the demonstration seed and for 120 other seeds",
        "others": len(rest),
        "others_with_an_event": len(ran),
        "demo": demo,
        "median": {k: float(np.median(values(k))) for k in keys},
        "best_other": {k: float(np.max(values(k))) for k in keys},
        "others_that_deliver_more": sum(x["delivered_kwh"] > demo["delivered_kwh"] for x in ran),
        "others_made_worse": sum(x["shortage_cut_kwh"] < 0 for x in ran),
    }
    with new_output_dir("vpp-demo-context") as d:
        d.write_text("demo_context.json", json.dumps(body, indent=1, ensure_ascii=False) + "\n")
        d.write_manifest({"purpose": "demo context"})
    print(f"Saved in {d.path}")
    print(json.dumps(body, indent=1))


if __name__ == "__main__":
    main()
