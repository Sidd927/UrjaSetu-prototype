"""SIMULATED. Runs the VPP experiments registered in docs/vpp/EXPERIMENT_REGISTER.md.

    python scripts/vpp_benchmark.py development     seeds 985001 to 985020, any number of times
    python scripts/vpp_benchmark.py sensitivity     the same development seeds, one thing made worse at a time
    python scripts/vpp_benchmark.py conditions      the same seeds, exploratory: when the idea works and when it does not
    python scripts/vpp_benchmark.py confirmatory    seeds 986001 to 986040, ONCE, after the register is committed
    python scripts/vpp_benchmark.py reproduce       repeats the confirmatory seeds and compares with the published file

Each run writes a new folder runs/vpp-benchmark/<stamp>/ with results.json, per_seed.json and a SHA-256 manifest.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from urjasetu.lab.safe_io import new_output_dir
from urjasetu.vpp import benchmark as bm
from urjasetu.vpp.config import ResponseModel, SensorTruth

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs" / "vpp" / "EXPERIMENT_REGISTER.md"
LOCK = ROOT / "runs" / "vpp-confirmatory-started.json"
PUBLISHED = ROOT / "docs" / "vpp" / "results" / "benchmark_confirmatory.json"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def refuse_unless_registered() -> None:
    """The confirmatory seeds may be used once, and only with the code the committed register names."""
    if PUBLISHED.exists():
        sys.exit("Refused: the confirmatory run has been published. Use 'reproduce' to repeat it.")
    if LOCK.exists():
        sys.exit(f"Refused: a confirmatory run was already started: {LOCK.read_text(encoding='utf-8').strip()}")
    if git("status", "--porcelain", "--", "src/urjasetu", "scripts/vpp_benchmark.py", str(REGISTER.relative_to(ROOT))):
        sys.exit("Refused: commit the engine, this script and the register first.")
    if bm.code_fingerprint() not in REGISTER.read_text(encoding="utf-8"):
        sys.exit("Refused: the register does not name this version of the engine.")
    # Written before anything is computed, so a run that crashes or is stopped still counts as the one run.
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("x", encoding="utf-8") as fh:
        fh.write(json.dumps({"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "commit": git("rev-parse", "HEAD"),
                             "code_fingerprint": bm.code_fingerprint()}) + "\n")  # fmt: skip


def sensitivity() -> dict[str, Any]:
    r = ResponseModel()
    half = ResponseModel(accept={k: v / 2 for k, v in r.accept.items()})
    cases: dict[str, dict[str, Any]] = {
        "As labelled": {},
        "Charge error twice the stated error": {"sensor": SensorTruth(error_scale=2.0)},
        "Monitor reads 10 points too high": {"sensor": SensorTruth(charge_bias=0.10)},
        "Real circuit load 30% above the survey": {"sensor": SensorTruth(circuit_scale=1.3)},
        "Half as many homes say yes": {"response": half},
        "Three in ten phone homes return late": {"response": ResponseModel(forget_reconnect=0.30, forget_long=0.02)},
    }
    keys = ("asked", "started", "delivered_kwh", "gap_reduction_share", "reserve_breaches", "reserve_breach_rate",
            "harm_home_hours", "harm_seeds", "mean_rebound_kw", "starts_over_battery_rate", "starts_over_event_depth")  # fmt: skip
    out = {}
    for name, kw in cases.items():
        s = bm.summarise(bm.run_many(bm.DEV_SEEDS, arms=(bm.PRODUCT,), conditions=(False,), **kw))
        out[name] = {k: s["faults"][bm.PRODUCT][k] for k in keys}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("purpose", choices=("development", "sensitivity", "conditions", "confirmatory", "reproduce"))
    purpose = ap.parse_args().purpose
    if purpose == "confirmatory":
        refuse_unless_registered()
    if purpose == "reproduce" and not PUBLISHED.exists():
        sys.exit("Refused: nothing is published yet. This would show the confirmatory seeds before their one run.")
    t0 = time.perf_counter()
    seeds = bm.CONFIRM_SEEDS if purpose in ("confirmatory", "reproduce") else bm.DEV_SEEDS
    body: dict[str, Any] = {
        "purpose": purpose,
        "provenance": bm.provenance("n400", seeds) | {"commit": git("rev-parse", "HEAD")},
    }
    results: list[dict[str, Any]] = []
    if purpose == "sensitivity":
        body["cases"] = sensitivity()
    elif purpose == "conditions":
        body["conditions"] = bm.conditions_table(bm.run_many(seeds, kind="conditions"))
    else:
        results, stress = bm.run_many(seeds), bm.run_many(seeds, kind="stress")
        body["summary"], body["verdicts"] = bm.summarise(results), bm.verdicts(results, stress)
        body["summary"]["cut_after_every_event"] = bm.stress_table(stress)
    with new_output_dir("vpp-benchmark") as d:
        d.write_text("results.json", json.dumps(body, indent=1, ensure_ascii=False))
        if results:
            d.write_text("per_seed.json", json.dumps(results, ensure_ascii=False))
        if purpose == "confirmatory":
            d.write_text("started.json", LOCK.read_text(encoding="utf-8"))
        d.write_manifest({"purpose": purpose, "provenance": body["provenance"]})
    print(f"{purpose}: {time.perf_counter() - t0:.0f} s. Saved in {d.path}")
    for v in body.get("verdicts", []):
        print(f"  {v['id']:<5}{v['result']:<6}{v['claim']}")
    for name, row in body.get("cases", {}).items():
        print(f"  {name}: {row}")
    for name, row in body.get("conditions", {}).items():
        print(f"  {name}: {row}")
    if purpose == "reproduce":
        same = json.loads(PUBLISHED.read_text(encoding="utf-8"))["summary"] == json.loads(json.dumps(body["summary"]))
        print("Matches the published file" if same else "DIFFERS from the published file")
        sys.exit(0 if same else 1)


if __name__ == "__main__":
    main()
