"""Phase 4 EXPLORATORY analysis: not registered, not part of any gate, development seeds only.

Question: how do event history (H) and UrjaSetu (U) compare when fewer local protection operations are recorded as
complaints than the registered 75% (docs/phase4/02 A4)? Event history ranked best in the registered runs, and its
strength depends on that assumption. The analysis uses the frozen flex-4.0 engine read-only, the primary world and
D0 data. It changes only ``DataConfig.complaint_record_prob``. 0.75 reproduces the registered primary/D0 context, as
a check. It was run after the protocol-v4 holdout and changes nothing registered. Everything is SIMULATED.

    .venv/bin/python scripts/flex4_explore_recording.py                    # -> runs/flex4/<UTC>-<hex>/recording.json
    .venv/bin/python scripts/flex4_explore_recording.py --summary runs/flex4/<dir> \
        > docs/phase4/results/flex4_explore_recording.json                   # slim copy after the manifest verifies
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from urjasetu.flex4 import SIMULATION_LABEL
from urjasetu.flex4.config import RHO_MED_CALIBRATED, ActionConfig, DataConfig, TruthConfig, UrjaConfig, WorldConfig
from urjasetu.flex4.experiment import evaluate, versions4, workers_default
from urjasetu.flex4.metrics import boot_index, ci_mean
from urjasetu.flex4.protection import run_truth
from urjasetu.flex4.seeds import DEV_SEEDS, check_seeds4
from urjasetu.flex4.world import build_world

RATES = (0.10, 0.25, 0.50, 0.75)
METHODS = ("Q", "S", "G", "H", "U", "U-allhours", "O-benefit")
TAG = "explore-complaint-recording"


def _job(seed: int) -> dict[str, Any]:
    assert RHO_MED_CALIBRATED is not None
    world = build_world(seed, WorldConfig(rho_med=RHO_MED_CALIBRATED))
    truth = run_truth(world, TruthConfig())
    out: dict[str, Any] = {"seed": seed, "rates": {}}
    for rate in RATES:
        res = evaluate(world, truth, DataConfig("D0", complaint_record_prob=rate), UrjaConfig(),
                       {"base": ActionConfig()})
        out["rates"][str(rate)] = {
            "prevalence": res["no_action"]["prevalence"],
            "methods": {m: {"p_at_12": res["rank"][m]["k12"]["p_at_k"],
                            "missed_critical": res["rank"][m]["k12"]["missed_critical"],
                            "avoided_gap_cih": res["outcome"]["base"][m]["avoided_gap_cih"],
                            "visit_p_at_12": res["visit"][m]["p_at_k"]} for m in METHODS}}
    return out


def summarise(per_seed: list[dict[str, Any]]) -> dict[str, Any]:
    idx = boot_index(len(per_seed))
    table: dict[str, Any] = {}
    for rate in RATES:
        r = [s["rates"][str(rate)]["methods"] for s in per_seed]
        row: dict[str, Any] = {m: {k: float(np.mean([x[m][k] for x in r]))
                                   for k in ("p_at_12", "missed_critical", "avoided_gap_cih")} for m in METHODS}
        for key in ("p_at_12", "avoided_gap_cih"):
            mean, lo, hi = ci_mean(np.array([x["U"][key] - x["H"][key] for x in r]), idx)
            row[f"U_minus_H_{key}"] = {"mean": mean, "ci95": [lo, hi]}
        table[str(rate)] = row
    return table


def run(workers: int | None) -> Path:
    from urjasetu.flex4.cli import write_outputs

    seeds = check_seeds4(list(DEV_SEEDS), "dev")
    t = time.time()
    with ProcessPoolExecutor(max_workers=workers or workers_default()) as ex:
        per_seed = list(ex.map(_job, seeds))
    body = {"label": SIMULATION_LABEL, "status": "EXPLORATORY: not registered, not a gate, development seeds only",
            "question": "event history (H) versus UrjaSetu (U) when fewer trips are recorded as complaints",
            "rates": list(RATES), "registered_rate": 0.75, "seeds": seeds, "seconds": round(time.time() - t, 1),
            "summary": summarise(per_seed), "per_seed": per_seed}
    return write_outputs({"recording.json": body}, TAG, versions4(), {"purpose": "explore"})


def slim(run_dir: str) -> str:
    from urjasetu.lab.safe_io import verify_manifest

    rd = Path(run_dir)
    manifest_bytes = (rd / "MANIFEST.json").read_bytes()
    ok, why = verify_manifest(rd, required=("recording.json",))
    if not ok:
        raise ValueError(f"{rd}: {why}")
    manifest = json.loads(manifest_bytes)
    if manifest.get("tag") != TAG:
        raise ValueError(f"{rd}: not an exploratory recording run (tag {manifest.get('tag')!r})")
    body = json.loads((rd / "recording.json").read_text())
    body.pop("per_seed")
    body["source"] = {"run_dir": run_dir, "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                      "git": manifest.get("git"), "versions": manifest.get("versions"),
                      "file_check": "manifest SHA-256 verified"}
    return json.dumps(body, indent=1, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--summary", metavar="RUN_DIR", help="print a slim copy of a verified run instead of running")
    ap.add_argument("--workers", type=int, default=None)
    a = ap.parse_args(argv)
    if a.summary:
        sys.stdout.write(slim(a.summary))
        return 0
    path = run(a.workers)
    print(json.dumps({"out": str(path), "summary": json.loads((path / "recording.json").read_text())["summary"]},
                     indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
