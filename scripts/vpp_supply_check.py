"""SIMULATED, exploratory. How much does the result depend on the power we assume to be available?

    python scripts/vpp_supply_check.py

No real supply plan was available, so the engine takes the street's usual evening peak times a ratio, 1.06. This runs the
product on the development seeds with other ratios. It has no pass mark.
Writes a new folder runs/vpp-supply-check/<stamp>/. The published copy is docs/vpp/results/supply_ratio.json.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from typing import Any

from urjasetu.lab.safe_io import new_output_dir
from urjasetu.vpp import benchmark as bm
from urjasetu.vpp.config import SCENARIOS

RATIOS = (1.00, 1.03, 1.06, 1.10, 1.15)


def one(job: tuple[float, int]) -> dict[str, Any]:
    ratio, seed = job
    name = f"n400 at {ratio}"
    SCENARIOS[name] = SCENARIOS["n400"].model_copy(update={"firm_supply_ratio": ratio})  # type: ignore[index]
    row = bm.run_seed(seed, name, arms=(bm.PRODUCT,), conditions=(False,))["rows"]["faults"][bm.PRODUCT]
    keys = ("events", "started", "delivered_kwh", "gap_kwh", "gap_kwh_none", "breaches", "harm_h")
    return {"ratio": ratio} | {k: float(row[k]) for k in keys}


def main() -> None:
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(one, product(RATIOS, bm.DEV_SEEDS)))
    table = []
    for ratio in RATIOS:
        x = [r for r in rows if r["ratio"] == ratio]
        t = {k: sum(r[k] for r in x) for k in x[0] if k != "ratio"}
        covered = 1 - t["gap_kwh"] / t["gap_kwh_none"] if t["gap_kwh_none"] else None
        table.append(
            {
                "ratio": ratio,
                "neighbourhoods_with_events": sum(r["events"] > 0 for r in x),
                "shortage_covered": covered,
                **t,
            }
        )
    body = {
        "label": "SIMULATED on SYNTHETIC neighbourhoods. Exploratory, development seeds, no pass mark.",
        "code_fingerprint": bm.code_fingerprint(),
        "seeds": [bm.DEV_SEEDS[0], bm.DEV_SEEDS[-1], len(bm.DEV_SEEDS)],
        "ratios": table,
    }
    with new_output_dir("vpp-supply-check") as d:
        d.write_text("supply_ratio.json", json.dumps(body, indent=1, ensure_ascii=False) + "\n")
        d.write_manifest({"purpose": "supply ratio"})
    print(f"Saved in {d.path}")
    for r in table:
        print({k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()})


if __name__ == "__main__":
    main()
