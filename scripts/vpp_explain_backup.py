"""SIMULATED. After the one-time run: in which power cuts did an event cost a family backup?

    python scripts/vpp_explain_backup.py

Repeats the one-time seeds for the product and for no programme, and lists every home that lost backup because of an event,
with the length of the cut. It explains a published result. It tests nothing and nothing was changed because of it.
Writes a new folder runs/vpp-backup-losses/<stamp>/. The published copy is docs/vpp/results/backup_losses.json.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from urjasetu.lab.safe_io import new_output_dir
from urjasetu.vpp import benchmark as bm
from urjasetu.vpp.config import SCENARIOS, RunConfig
from urjasetu.vpp.world import make_world

RESULTS = Path(__file__).resolve().parents[1] / "docs" / "vpp" / "results"


def losses(seed: int) -> list[dict[str, Any]]:
    world = make_world(
        RunConfig(scenario=SCENARIOS["n400"], seed=seed, season_days=bm.SEASON_DAYS, stress_last_day=False)
    )
    f, out = world.fleet, []
    for shedding in (False, True):
        base = bm._season(world, bm.ARMS["none"], shedding)[0]
        days = bm._season(world, bm.ARMS[bm.PRODUCT], shedding)[0]
        dark = np.concatenate([x.dt_out[f.dt] | world.home_cut[d] for d, x in enumerate(days)], axis=1)
        extra = np.concatenate([x.backup_short & ~b.backup_short for x, b in zip(days, base, strict=True)], axis=1)
        extra &= f.enrolled[:, None]
        for i in np.flatnonzero(extra.any(axis=1)):
            edges = np.flatnonzero(np.diff(np.concatenate([[False], dark[i], [False]]).astype(int))).reshape(-1, 2)
            for a, b in edges:
                lost = float(extra[i, a:b].sum()) / 4
                if not lost:
                    continue
                ran = [
                    o for d in (a // 96 - 1, a // 96) if d >= 0 for o in days[d].outcomes if o.home == i and o.soc_start
                ]
                out.append(
                    {
                        "seed": seed,
                        "condition": "shedding" if shedding else "faults",
                        "home": f.household_id[i],
                        "home_hours_lost": lost,
                        "cut_hours": float(b - a) / 4,
                        "ran_an_event_that_day_or_the_day_before": bool(ran),
                        "returned_late": any(o.overrun_kwh > 0 for o in ran),
                    }
                )
    return out


def main() -> None:
    published = json.loads((RESULTS / "benchmark_confirmatory.json").read_text(encoding="utf-8"))
    if published["provenance"]["code_fingerprint"] != bm.code_fingerprint():
        sys.exit("Refused: the engine is not the one that produced the published result.")
    with ProcessPoolExecutor() as pool:
        rows = [x for part in pool.map(losses, bm.CONFIRM_SEEDS) for x in part]
    summary = {}
    for name in ("faults", "shedding"):
        x = [r for r in rows if r["condition"] == name]
        told = published["summary"][name][bm.PRODUCT]["harm_home_hours"]
        assert sum(r["home_hours_lost"] for r in x) == told, "does not add up to the published loss"
        took = [r for r in x if r["ran_an_event_that_day_or_the_day_before"]]
        summary[name] = {
            "home_hours_lost": told,
            "homes": len({(r["seed"], r["home"]) for r in x}),
            "homes_that_had_run_an_event": len({(r["seed"], r["home"]) for r in took}),
            "shortest_cut_hours_for_them": min((r["cut_hours"] for r in took), default=None),
            "longest_cut_hours_for_them": max((r["cut_hours"] for r in took), default=None),
            "returned_late": sum(r["returned_late"] for r in x),
        }
    body = {
        "label": "SIMULATED on SYNTHETIC neighbourhoods. Explains a published result; not a test.",
        "code_fingerprint": bm.code_fingerprint(),
        "summary": summary,
        "losses": rows,
    }
    with new_output_dir("vpp-backup-losses") as d:
        d.write_text("backup_losses.json", json.dumps(body, indent=1, ensure_ascii=False) + "\n")
        d.write_manifest({"purpose": "backup losses explained"})
    print(f"Saved in {d.path}")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
