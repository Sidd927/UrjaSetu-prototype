"""EXPLORATORY SYNTHETIC. Chooses the typical, favourable and adverse evenings of the demonstration by a written protocol.

    python scripts/vpp_evenings.py            200 new evenings, with and without the grid check; about four minutes
    python scripts/vpp_evenings.py --check    runs the three published evenings again and compares every figure

Rules: docs/vpp/SCENARIO_PROTOCOL.md. A run writes a new folder runs/vpp-evenings/<stamp>/ and never touches the published copy,
docs/vpp/results/demo_evenings.json, which the website reads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from urjasetu.lab.safe_io import new_output_dir
from urjasetu.vpp import VPP_VERSION
from urjasetu.vpp.benchmark import code_fingerprint
from urjasetu.vpp.config import DEMO_SEED
from urjasetu.vpp.ops import PRODUCT_VERSION, evenings
from urjasetu.vpp.ops.accounts import ACCOUNTS_VERSION
from urjasetu.vpp.ops.grid import GRID_VERSION
from urjasetu.vpp.safety import SAFETY_VERSION
from urjasetu.vpp.service import Demo

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "docs" / "vpp" / "SCENARIO_PROTOCOL.md"
FILE = ROOT / "docs" / "vpp" / "results" / "demo_evenings.json"
SEEDS = range(987001, 987201)


def pair(seed: int) -> tuple[dict[str, Any], dict[str, Any]]:
    return tuple(evenings.run(Demo("n40", seed, grid_check=g)) for g in (True, False))  # type: ignore[return-value]


def check() -> int:
    """Whether this machine still gives the published evenings. Last digits may differ between processors."""
    kept = json.loads(FILE.read_text(encoding="utf-8"))
    wrong = []
    for name in ("typical", "favourable", "adverse"):
        old = kept["chosen"][name]["row"]
        new = json.loads(json.dumps(evenings.run(Demo("n40", old["seed"]))))
        for k in sorted(old.keys() | new.keys()):
            a, b = old.get(k), new.get(k)
            same = a == b or (
                isinstance(a, (int, float))
                and isinstance(b, (int, float))
                and math.isclose(a, b, rel_tol=1e-4, abs_tol=1e-6)
            )
            if not same:
                wrong.append(f"{name}.{k}: expected {a}, got {b}")
    print("\n".join(wrong) if wrong else "The three evenings match their published figures.")
    return 1 if wrong else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    if ap.parse_args().check:
        return check()
    with ProcessPoolExecutor(6) as pool:
        (demo, demo_plain), *rest = pool.map(pair, [DEMO_SEED, *SEEDS], chunksize=5)
    rows, plain = [a for a, _ in rest], [b for _, b in rest]
    got = evenings.choose(rows, demo)
    body = {
        "label": "EXPLORATORY SYNTHETIC. Simulated evenings, not field data and not a confirmatory test.",
        "protocol": "docs/vpp/SCENARIO_PROTOCOL.md",
        "protocol_sha256": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
        "scenario": "n40",
        "seeds": [SEEDS.start, SEEDS.stop - 1],
        "versions": {
            "product": PRODUCT_VERSION,
            "engine": VPP_VERSION,
            "engine_fingerprint": code_fingerprint(),
            "safety": SAFETY_VERSION,
            "grid": GRID_VERSION,
            "accounts": ACCOUNTS_VERSION,
        },
        "evenings": len(rows),
        "population": sum(r["event"] for r in rows),
        "nobody_asked": sum(r["event"] and r["asked"] == 0 for r in rows),
        "refused_by_grid_check": sum(r["event"] and r["grid_status"] == "refused" for r in rows),
        "primary": evenings.PRIMARY,
        "median": got["median"],
        "favourable_kept": got["favourable_kept"],
        "chosen": {
            k: {"row": got[k], "places": evenings.places(got[k], rows)} for k in ("typical", "favourable", "adverse")
        },
        "spread": evenings.spread(rows),
        "without_grid_check": {
            "what": "The same evenings by engine vpp-1.0 alone, so that the cost and the effect of the grid check can be seen",
            "spread": evenings.spread(plain),
            "seed_2026": demo_plain,
        },
        "rows": rows,
        "rows_without_grid_check": plain,
    }
    with new_output_dir("vpp-evenings") as d:
        d.write_text("demo_evenings.json", json.dumps(body, indent=1, ensure_ascii=False) + "\n")
        d.write_manifest({"purpose": "representative evenings, exploratory"})
    print(f"Saved in {d.path}")
    for k in ("typical", "favourable", "adverse"):
        r = got[k]
        print(f"{k}: seed {r['seed']}, shortage cut {r[evenings.PRIMARY]:.3f} kWh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
