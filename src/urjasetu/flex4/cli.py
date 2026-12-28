"""Phase 4 command line (SIMULATED; nothing is sent anywhere).

    python -m urjasetu.flex4.cli calibrate                  # A2.4: rho_med on calibration seeds 960001-960010
    python -m urjasetu.flex4.cli dev                        # protocol-v4 matrix on development seeds 961001-961040
    python -m urjasetu.flex4.cli dev --blocks primary-d0 --seeds 10 --urja replays=48   # a development variant
    python -m urjasetu.flex4.cli holdout --confirm-holdout  # protocol-v4 holdout: ONCE, clean registered tree
    python -m urjasetu.flex4.cli publish runs/flex4/<dir> --purpose dev   # slim summary for docs/phase4/results/
    python -m urjasetu.flex4.cli demo --seed 965001         # the operator watch-list report for one subdivision

Every run writes a new ``runs/flex4/<UTC>-<hex>/`` directory with a SHA-256 manifest and never overwrites a result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from dataclasses import fields
from pathlib import Path
from typing import Any

from . import SIMULATION_LABEL

REPO = Path(__file__).resolve().parents[3]
PROTOCOL_DOC = REPO / "docs" / "phase4" / "02_PROTOCOL_V1.md"
RUNS = REPO / "runs" / "flex4"
# The published holdout summary. Once it exists the holdout refuses to run again, also in a fresh clone whose runs/ is
# empty (the run directory itself is git-ignored).
PUBLISHED_HOLDOUT = REPO / "docs" / "phase4" / "results" / "flex4_holdout_summary.json"
HOLDOUT_TAG = "protocol-v4-holdout"
CALIBRATION_TAG = "protocol-v4-calibration"
DEV_TAG = "protocol-v4-dev"
DEMO_TAG = "flex4-watchlist-report"
ALL_BLOCKS = ("primary", "truth", "data")


def write_outputs(files: dict[str, Any], tag: str, versions: dict[str, str], extra: dict[str, Any] | None = None,
                  root: Path | None = None) -> Path:
    from ..lab.provenance import environment_record, git_record
    from ..lab.safe_io import new_output_dir

    with new_output_dir("flex4", root=root) as d:  # SafeDir handle named d (repo raw-write scan)
        for name, obj in files.items():
            d.write_text(name, json.dumps(obj, indent=1, sort_keys=True, default=float))
        # SafeDir records each file's size and SHA-256 under "files"; nothing passed here may use that key (02 B8 of
        # Phase 3).
        d.write_manifest({"label": SIMULATION_LABEL, "tag": tag, "versions": versions, "git": git_record(),
                          "environment": environment_record(), "definitions": "docs/phase4/02_PROTOCOL_V1.md",
                          **(extra or {})})
    return d.path


def registered_fingerprint() -> str | None:
    """The flex-4.0 fingerprint registered in 02 Part B, or None before registration."""
    if not PROTOCOL_DOC.exists():
        return None
    m = re.search(r"Registered flex-4\.0 code fingerprint: `([0-9a-f]{16})`", PROTOCOL_DOC.read_text())
    return m.group(1) if m else None


def previous_holdout(root: Path = RUNS) -> Path | None:
    for mf in sorted(root.glob("*/MANIFEST.json")):
        try:
            if json.loads(mf.read_text()).get("tag") == HOLDOUT_TAG:
                return mf.parent
        except (OSError, ValueError):
            continue
    return None


def parse_urja(items: list[str]) -> dict[str, Any]:
    from .config import UrjaConfig

    known = {f.name: f for f in fields(UrjaConfig)}
    out: dict[str, Any] = {}
    for it in items:
        k, _, v = it.partition("=")
        if k not in known:
            raise SystemExit(f"unknown UrjaSetu parameter {k!r}; known: {sorted(known)}")
        default = getattr(UrjaConfig(), k)
        out[k] = (v.lower() in ("1", "true", "yes")) if isinstance(default, bool) else type(default)(v)
    UrjaConfig(**out)
    return out


def headline(results: list[dict[str, Any]], gate: dict[str, Any] | None) -> dict[str, Any]:
    """A short, printable digest: mean P@12 and mean avoided gap CIH per method in each context, and the verdicts."""
    import numpy as np

    from .experiment import METHODS

    rows: dict[str, Any] = {}
    names = sorted({k for r in results for k in r["contexts"]})
    for name in names:
        cs = [r["contexts"][name] for r in results if name in r["contexts"]]
        rows[name] = {"seeds": len(cs), "prevalence": round(float(np.mean([c["no_action"]["prevalence"] for c in cs])),
                                                            4),
                      "p_at_12": {m: round(float(np.mean([c["rank"][m]["k12"]["p_at_k"] for c in cs])), 3)
                                  for m in METHODS},
                      "avoided_gap_cih": {m: round(float(np.mean([c["outcome"]["base"][m]["avoided_gap_cih"]
                                                                  for c in cs])), 1) for m in METHODS}}
    out: dict[str, Any] = {"label": SIMULATION_LABEL, "contexts": rows}
    if gate:
        out["verdicts"] = gate["verdicts"]
        out["claim"] = gate["claim"]
        out["classification"] = gate["classification"]["label"]
    return out


def _calibrate(args: argparse.Namespace) -> int:
    from .experiment import calibrate_rho, versions4
    from .seeds import CALIBRATION_SEEDS, check_seeds4

    seeds = check_seeds4(CALIBRATION_SEEDS, "calibration")
    t = time.time()
    cal = calibrate_rho(seeds, args.workers)
    cal["seconds"] = round(time.time() - t, 1)
    versions = versions4()
    path = write_outputs({"calibration.json": cal}, CALIBRATION_TAG, versions, {"purpose": "calibration"})
    print(json.dumps({"out": str(path), "versions": versions, "ok": cal["ok"], "rho_med": cal.get("rho_med"),
                      "prevalence": cal.get("prevalence"),
                      "history": [(h["rho_med"], round(h["prevalence"], 4)) for h in cal["history"]]}, indent=1))
    return 0 if cal["ok"] else 1


def _run(args: argparse.Namespace, purpose: str) -> int:
    from .config import RHO_MED_CALIBRATED
    from .experiment import code_fingerprint4, run_seeds, versions4
    from .gate import PI_REGISTERED, gate
    from .seeds import CONTROL_SEEDS, DEV_CONTROL_SEEDS, DEV_SEEDS, HOLDOUT_SEEDS, check_seeds4

    urja = parse_urja(args.urja) if purpose == "dev" else {}
    rho = args.rho_med if purpose == "dev" and args.rho_med else RHO_MED_CALIBRATED
    if rho is None:
        print("refusing: rho_med is not calibrated (run `calibrate` and record RHO_MED_CALIBRATED)", file=sys.stderr)
        return 2
    if purpose == "holdout":
        from ..lab.provenance import git_record

        if not args.confirm_holdout:
            print("refusing: the protocol-v4 holdout runs once, from the registered commit; pass --confirm-holdout",
                  file=sys.stderr)
            return 2
        if PUBLISHED_HOLDOUT.exists():
            print(f"refusing: the protocol-v4 holdout result is already published ({PUBLISHED_HOLDOUT.name}); "
                  "it runs once, so it must not run again here or in a fresh clone", file=sys.stderr)
            return 2
        if git_record().get("git_dirty") is not False:
            print("refusing: the holdout must run from a clean, committed tree", file=sys.stderr)
            return 2
        reg, now = registered_fingerprint(), code_fingerprint4()
        if reg != now:
            print(f"refusing: registered fingerprint {reg} != current flex-4.0 code {now} (02 Part B)", file=sys.stderr)
            return 2
        if PI_REGISTERED is None:
            print("refusing: pi is not registered (02 Part B)", file=sys.stderr)
            return 2
        prev = previous_holdout()
        if prev is not None:
            print(f"refusing: a protocol-v4 holdout already exists in {prev}; it runs once", file=sys.stderr)
            return 2
        seeds, controls = check_seeds4(HOLDOUT_SEEDS, "holdout"), set(CONTROL_SEEDS)
        blocks: tuple[str, ...] = ALL_BLOCKS
    else:
        seeds = check_seeds4(DEV_SEEDS[: args.seeds] if args.seeds else DEV_SEEDS, "dev")
        controls = set(DEV_CONTROL_SEEDS) if not args.no_controls else set()
        blocks = tuple(b for b in args.blocks.split(",") if b) if args.blocks else ALL_BLOCKS
    blocks_of = {s: blocks + (("control",) if s in controls else ()) for s in seeds}
    t = time.time()
    results = run_seeds(seeds, rho, blocks_of, urja or None, args.workers)
    seconds = round(time.time() - t, 1)
    pi = PI_REGISTERED
    if purpose == "dev":
        import numpy as np

        d0 = [r["contexts"]["primary/D0"]["no_action"]["prevalence"] for r in results if "primary/D0" in r["contexts"]]
        pi = float(np.mean(d0)) if d0 else None
    g = gate(results, pi) if any("primary/D0" in r["contexts"] for r in results) else None
    versions = versions4()
    tag = HOLDOUT_TAG if purpose == "holdout" else (args.tag or DEV_TAG)
    run = {"purpose": purpose, "rho_med": rho, "pi": pi, "urja_overrides": urja, "blocks": list(blocks),
           "control_seeds": sorted(controls), "seeds": seeds, "seconds": seconds}
    head = headline(results, g)
    path = write_outputs({"results.json": results, "gate.json": g, "headline.json": head, "run.json": run}, tag,
                         versions, {"purpose": purpose})
    print(json.dumps({"out": str(path), "versions": versions, "run": run, "headline": head}, indent=1, default=float))
    return 0


def _demo(args: argparse.Namespace) -> int:
    """The 13-step watch-list report for one demonstration (or development) subdivision. Never a gate."""
    from .experiment import versions4
    from .report import watchlist_report

    try:
        rep = watchlist_report(args.seed, args.k, args.budget, args.data_variant)
    except ValueError as e:
        print(f"refusing: {e}", file=sys.stderr)
        return 2
    rid = rep["provenance"]["run_id"]
    path = write_outputs({"watchlist.json": rep}, DEMO_TAG, versions4(),
                         {"purpose": "demo-report", "run_id": rid, "seed": args.seed}, root=args.root)
    print(json.dumps({"out": str(path), "run_id": rid, "label": SIMULATION_LABEL, "status": rep["status"],
                      "watchlist": [[c["rank"], c["id"], c["p_event"], c["recommended"]["action"]]
                                    for c in rep["step4_watchlist"]],
                      "comparison": {c["method"]: {"p_at_k": c["p_at_k"], "avoided_gap_cih": c["avoided_gap_cih"]}
                                     for c in rep["step9_comparison"]}}, indent=1))
    return 0


PUBLISH_REQUIRED = {"calibration": ("calibration.json",), "dev": ("results.json", "gate.json", "headline.json",
                                                                  "run.json"),
                    "holdout": ("results.json", "gate.json", "headline.json", "run.json")}


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=float)


def publish(run_dir: str, purpose: str) -> str:
    """Slim summary for ``docs/phase4/results/flex4_<purpose>_summary.json``. The run's manifest must verify (every
    file's SHA-256); a holdout summary must also come from a clean tree and carry the holdout tag."""
    from ..lab.safe_io import verify_manifest

    rd = Path(run_dir)
    manifest_bytes = (rd / "MANIFEST.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    ok, why = verify_manifest(rd, required=PUBLISH_REQUIRED[purpose])
    if not ok:
        raise ValueError(f"{rd}: {why}")
    if manifest.get("purpose") != purpose:
        raise ValueError(f"{rd}: ran for {manifest.get('purpose')!r}, not {purpose!r}")
    source = {"run_dir": str(run_dir), "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
              "git": manifest.get("git"), "tag": manifest.get("tag"), "file_check": "manifest SHA-256 verified"}
    if purpose == "calibration":
        cal = json.loads((rd / "calibration.json").read_text())
        body: dict[str, Any] = {"label": SIMULATION_LABEL, "purpose": purpose, "versions": manifest["versions"],
                                "calibration": cal, "source": source}
        return _canonical(body) + "\n"
    if purpose == "holdout":
        if manifest.get("tag") != HOLDOUT_TAG:
            raise ValueError(f"{rd}: not a holdout run (tag {manifest.get('tag')!r})")
        if (manifest.get("git") or {}).get("git_dirty") is not False:
            raise ValueError(f"{rd}: a holdout summary must come from a clean, committed tree")
    results = json.loads((rd / "results.json").read_text())
    g = json.loads((rd / "gate.json").read_text())
    run = json.loads((rd / "run.json").read_text())
    if _canonical(json.loads((rd / "headline.json").read_text())) != _canonical(headline(results, g)):
        raise ValueError(f"{rd}: headline.json differs from the headline recomputed from results.json")
    body = {"label": SIMULATION_LABEL, "purpose": purpose, "versions": manifest["versions"], "run": run, "gate": g,
            "headline": headline(results, g), "source": source}
    return _canonical(body) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="urjasetu.flex4.cli", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate", help="A2.4 world calibration (no-action outcomes only)")
    c.add_argument("--workers", type=int, default=None)
    c.set_defaults(fn=_calibrate)
    v = sub.add_parser("dev", help="protocol-v4 matrix on development seeds")
    v.add_argument("--workers", type=int, default=None)
    v.add_argument("--seeds", type=int, default=0, help="use only the first N development seeds")
    v.add_argument("--blocks", default="", help="comma-separated subset of primary,primary-d0,truth,data")
    v.add_argument("--no-controls", action="store_true", help="skip the negative controls")
    v.add_argument("--urja", action="append", default=[], help="UrjaConfig override key=value (repeatable)")
    v.add_argument("--rho-med", type=float, default=None, help="override the calibrated rho_med (development only)")
    v.add_argument("--tag", default="")
    v.set_defaults(fn=lambda a: _run(a, "dev"))
    h = sub.add_parser("holdout", help="protocol-v4 holdout (once, from the registered clean commit)")
    h.add_argument("--workers", type=int, default=None)
    h.add_argument("--confirm-holdout", action="store_true")
    h.set_defaults(fn=lambda a: _run(a, "holdout"))
    w = sub.add_parser("demo", help="the operator watch-list report for one subdivision (demonstration seeds)")
    w.add_argument("--seed", type=int, default=965001)
    w.add_argument("--k", type=int, default=12)
    w.add_argument("--budget", type=float, default=300_000.0)
    w.add_argument("--data-variant", default="D0")
    w.add_argument("--root", type=Path, default=None, help="output root (default runs/)")
    w.set_defaults(fn=_demo)
    b = sub.add_parser("publish", help="print a slim summary of a verified run")
    b.add_argument("run_dir")
    b.add_argument("--purpose", choices=("calibration", "dev", "holdout"), required=True)
    b.set_defaults(fn=lambda a: (sys.stdout.write(publish(a.run_dir, a.purpose)), 0)[1])
    args = p.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
