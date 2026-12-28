"""Phase 3 command line (SIMULATED; nothing is sent anywhere).

    python -m urjasetu.flex3.cli diagnose                  # Phase B: frozen v2 on weak DTs, seeds 951001-951040
    python -m urjasetu.flex3.cli dev                       # protocol-v3 suite on development seeds 952001-952040
    python -m urjasetu.flex3.cli dev --policy restart_loading=0.9 --scenarios P63,P70   # a development variant
    python -m urjasetu.flex3.cli limiters                  # why G-5(b) fails: one limiter lifted at a time (dev seeds)
    python -m urjasetu.flex3.cli holdout --confirm-holdout # protocol-v3 holdout: ONCE, clean registered tree
    python -m urjasetu.flex3.cli publish runs/flex3/<dir> --purpose dev   # slim summary for docs/phase3/results/

Every run writes a new ``runs/flex3/<UTC>-<hex>/`` directory with a manifest and never overwrites a result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import SIMULATION_LABEL

REPO = Path(__file__).resolve().parents[3]
PROTOCOL_DOC = REPO / "docs" / "phase3" / "02_PROTOCOL_V3_AND_DECISION_GATE.md"
HOLDOUT_TAG = "protocol-v3-holdout"
LIMITERS_TAG = "protocol-v3-dev-limiters"


def write_outputs(files: dict[str, Any], tag: str, versions: dict[str, str], root: Path | None = None) -> Path:
    from ..lab.provenance import environment_record, git_record
    from ..lab.safe_io import new_output_dir

    with new_output_dir("flex3", root=root) as d:  # SafeDir handle named d (repo raw-write scan)
        for name, obj in files.items():
            d.write_text(name, json.dumps(obj, indent=1, sort_keys=True, default=float))
        # SafeDir records each file's size and SHA-256 under "files". Before 2026-12-23 this call also passed
        # "files": [names], which replaced those hashes (02 B8); nothing passed here may use that key.
        d.write_manifest({"label": SIMULATION_LABEL, "tag": tag, "versions": versions,
                          "git": git_record(), "environment": environment_record(),
                          "definitions": "docs/phase3/02_PROTOCOL_V3_AND_DECISION_GATE.md"})
    return d.path


def _diagnose(args: argparse.Namespace) -> int:
    from ..flex.experiment import code_fingerprint as v1_fingerprint
    from ..flex2.experiment import code_fingerprint as v2_fingerprint
    from . import DIAGNOSTIC_VERSION
    from .diagnose import diagnose, rating_sweep, trip_sensitivity
    from .seeds import DIAGNOSTIC_SEEDS

    seeds = list(DIAGNOSTIC_SEEDS)
    v8 = diagnose("V8_weak_dt_fixed_roster", seeds, args.workers)
    v0 = diagnose("V0_canonical_fixed_roster", seeds, args.workers)
    sens = trip_sensitivity(seeds, args.workers)
    sweep = rating_sweep(seeds, workers=args.workers)
    versions = {"diagnostic": DIAGNOSTIC_VERSION, "v1_fingerprint": v1_fingerprint(),
                "v2_fingerprint": v2_fingerprint()}
    path = write_outputs({"diagnostic_V8.json": v8, "diagnostic_V0.json": v0, "trip_sensitivity.json": sens,
                          "rating_sweep.json": sweep}, "phase3-diagnostic", versions)
    print(json.dumps({"out": str(path), "versions": versions, "V8": v8["aggregate"], "V0": v0["aggregate"],
                      "trip_sensitivity": sens, "rating_sweep": sweep}, indent=1, default=float))
    return 0


def _limiters(args: argparse.Namespace) -> int:
    from .limiters import limiter_decomposition

    res = limiter_decomposition(workers=args.workers)
    path = write_outputs({"limiters.json": res}, LIMITERS_TAG, res["versions"])
    brief = {q: {v: {a: (round(r["window_demand_reduction_pct"], 2), round(r["relative_effect_pct"], 2),
                         None if r["harm_to_benefit"] is None else round(r["harm_to_benefit"], 3))
                     for a, r in row["arms"].items()} for v, row in rows.items()} for q, rows in res["rows"].items()}
    print(json.dumps({"out": str(path), "versions": res["versions"],
                      "rows (window reduction %, relative effect %, harm/benefit)": brief}, indent=1, default=float))
    return 0


def _parse_policy(items: list[str]) -> dict[str, Any]:
    from .config import Phase3Policy

    out: dict[str, Any] = {}
    fields = Phase3Policy.model_fields
    for it in items:
        k, _, v = it.partition("=")
        if k not in fields:
            raise SystemExit(f"unknown policy key {k!r}; known: {sorted(fields)}")
        out[k] = int(v) if fields[k].annotation is int else float(v)
    Phase3Policy(**out)  # validate ranges now
    return out


def headline(suite: dict[str, Any]) -> dict[str, Any]:
    """A short, printable digest of a suite: per arm, effect and harm in the qualifying scenarios, and the verdict."""
    ev = suite["gate_evaluation"] or {}
    rows: dict[str, Any] = {}
    for name, res in suite["results"]["gate"].items():
        rows[name] = {a: {"effect_k": round(s["improvement_k"]["mean"], 1),
                          "ci95": [round(x, 1) for x in s["improvement_k"]["ci95"]],
                          "rel_pct": round(100 * s["relative_improvement"], 2),
                          "harm_to_benefit": None if s["harm_to_benefit"] is None else round(s["harm_to_benefit"], 3),
                          "trip_change": round(s["trip_change"]["mean"], 2),
                          "win_red_pct": round(s["window_demand_reduction_pct"]["mean"], 2),
                          "msgs_per_home_month": round(s["messages_per_home_month_mean"], 2),
                          "inr_per_h": None if s["cost_per_avoided_h"] is None else round(s["cost_per_avoided_h"], 1)}
                      for a, s in res["summary"].items()}
    status = {a: r["status"] for a, r in (ev.get("household_arms") or {}).items()}
    if ev.get("operator_support"):
        status["operator_support"] = ev["operator_support"]["status"]
    return {"gate": rows, "status": status, "selected": ev.get("selected_household_arm"), "decision": ev.get("decision")}


def registered_fingerprint() -> str | None:
    """The flex-3.0 fingerprint registered in 02 Part B, or None before registration."""
    if not PROTOCOL_DOC.exists():
        return None
    m = re.search(r"Registered flex-3\.0 code fingerprint: `([0-9a-f]{16})`", PROTOCOL_DOC.read_text())
    return m.group(1) if m else None


def _previous_holdout(root: Path) -> Path | None:
    for mf in sorted(root.glob("*/MANIFEST.json")):
        try:
            if json.loads(mf.read_text()).get("tag") == HOLDOUT_TAG:
                return mf.parent
        except (OSError, ValueError):
            continue
    return None


def _run_suite(args: argparse.Namespace, purpose: str) -> int:
    from .experiment import code_fingerprint3
    from .suite import run_suite3

    policy = _parse_policy(args.policy) if purpose == "dev" else {}
    scenarios = [s for s in args.scenarios.split(",") if s] if purpose == "dev" and args.scenarios else None
    if purpose == "holdout":
        from ..lab.provenance import git_record

        if not args.confirm_holdout:
            print("refusing: the protocol-v3 holdout runs once, from the registered commit; pass --confirm-holdout",
                  file=sys.stderr)
            return 2
        if git_record().get("git_dirty") is not False:
            print("refusing: the holdout must run from a clean, committed tree", file=sys.stderr)
            return 2
        reg, now = registered_fingerprint(), code_fingerprint3()
        if reg != now:
            print(f"refusing: registered fingerprint {reg} != current flex-3.0 code {now} (02 Part B)", file=sys.stderr)
            return 2
        prev = _previous_holdout(REPO / "runs" / "flex3")
        if prev is not None:
            print(f"refusing: a protocol-v3 holdout already exists in {prev}; it runs once", file=sys.stderr)
            return 2
    suite = run_suite3(purpose, args.workers, policy or None, scenarios)
    tag = HOLDOUT_TAG if purpose == "holdout" else (args.tag or "protocol-v3-dev")
    path = write_outputs({"suite.json": suite, "gate_evaluation.json": suite["gate_evaluation"],
                          "headline.json": headline(suite)}, tag, suite["versions"])
    print(json.dumps({"out": str(path), "versions": suite["versions"], "policy_overrides": policy,
                      "headline": headline(suite)}, indent=1, default=float))
    return 0


PUBLISH_REQUIRED = ("suite.json", "gate_evaluation.json", "headline.json")


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=float)


def _file_check(rd: Path, manifest: dict[str, Any], required: tuple[str, ...], pre_fix_manifest: bool,
                consistent: Callable[[], None] | None = None) -> dict[str, Any]:
    """How the run's files were checked before publication.

    A manifest from the fixed writer must hash-verify. A manifest written before the 2026-12-23 fix (02 B8) lists file
    names only, so its files cannot be verified against hashes recorded at run time. It is accepted only when asked
    for explicitly, only if it is complete and lists every required file, and only if ``consistent`` (when given)
    finds the derived files in agreement. The SHA-256 of each file is then computed now and recorded as such."""
    from ..lab.safe_io import utc_stamp, verify_manifest

    names = manifest.get("files")
    if not isinstance(names, list):
        ok, why = verify_manifest(rd, required=required)
        if not ok:
            raise ValueError(f"{rd}: {why}")
        return {"method": "manifest SHA-256 verified"}
    if not pre_fix_manifest:
        raise ValueError(f"{rd}: the manifest lists file names without hashes (written before the 02 B8 fix); "
                         "pass --pre-fix-manifest to publish it with hashes computed now")
    if manifest.get("complete") is not True:
        raise ValueError(f"{rd}: manifest not marked complete")
    missing = [n for n in required if n not in names]
    if missing:
        raise ValueError(f"{rd}: manifest does not list {missing}")
    if consistent is not None:
        consistent()
    return {"method": "pre-fix manifest (02 B8): file names only, no run-time hashes; SHA-256 computed at publication"
                      + ("; the derived files agree with suite.json" if consistent is not None else ""),
            "computed_utc": utc_stamp(),
            "sha256": {n: hashlib.sha256((rd / n).read_bytes()).hexdigest() for n in sorted(names)}}


def _publish_limiters(rd: Path, manifest: dict[str, Any], manifest_bytes: bytes, pre_fix_manifest: bool) -> str:
    if manifest.get("tag") != LIMITERS_TAG:
        raise ValueError(f"{rd}: not a limiter decomposition run (tag {manifest.get('tag')!r})")
    check = _file_check(rd, manifest, ("limiters.json",), pre_fix_manifest)
    lim = json.loads((rd / "limiters.json").read_text())
    if lim.get("purpose") != "dev":
        raise ValueError(f"{rd}: a limiter decomposition runs on development seeds only")
    body = {"label": SIMULATION_LABEL, "purpose": "limiters", "versions": lim["versions"], "limiters": lim,
            "source": {"run_dir": str(rd), "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                       "git": manifest.get("git"), "tag": manifest.get("tag"), "file_check": check}}
    return _canonical(body) + "\n"


def publish(run_dir: str, purpose: str, pre_fix_manifest: bool = False) -> str:
    """Slim summary for ``docs/phase3/results/flex3_<purpose>_summary.json``, returned as text. The run's files must
    pass ``_file_check``; a holdout summary must also come from a clean tree."""
    rd = Path(run_dir)
    manifest_bytes = (rd / "MANIFEST.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    if purpose == "limiters":
        return _publish_limiters(rd, manifest, manifest_bytes, pre_fix_manifest)
    if not (rd / "suite.json").is_file():
        raise ValueError(f"{rd}: not a protocol-v3 suite run (no suite.json)")
    suite = json.loads((rd / "suite.json").read_text())

    def consistent() -> None:
        if _canonical(json.loads((rd / "gate_evaluation.json").read_text())) != _canonical(suite["gate_evaluation"]):
            raise ValueError(f"{rd}: gate_evaluation.json differs from suite.json")
        if _canonical(json.loads((rd / "headline.json").read_text())) != _canonical(headline(suite)):
            raise ValueError(f"{rd}: headline.json differs from the headline recomputed from suite.json")

    check = _file_check(rd, manifest, PUBLISH_REQUIRED, pre_fix_manifest, consistent)
    if suite.get("purpose") != purpose:
        raise ValueError(f"{run_dir} ran on {suite.get('purpose')!r} seeds, not {purpose!r}")
    if purpose == "holdout" and (manifest.get("git") or {}).get("git_dirty") is not False:
        raise ValueError(f"{run_dir}: a holdout summary must come from a clean, committed tree")
    body = {"label": SIMULATION_LABEL, "purpose": purpose, "versions": suite["versions"],
            "policy_overrides": suite["policy_overrides"], "gate_evaluation": suite["gate_evaluation"],
            "headline": headline(suite), "results": suite["results"],
            "source": {"run_dir": str(run_dir), "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                       "git": manifest.get("git"), "tag": manifest.get("tag"), "file_check": check}}
    return _canonical(body) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="urjasetu.flex3.cli", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("diagnose", help="Phase B diagnosis of the frozen v2 engine")
    d.add_argument("--workers", type=int, default=None)
    d.set_defaults(fn=_diagnose)
    v = sub.add_parser("dev", help="protocol-v3 suite on development seeds")
    v.add_argument("--workers", type=int, default=None)
    v.add_argument("--policy", action="append", default=[], help="Phase3Policy override key=value (repeatable)")
    v.add_argument("--scenarios", default="", help="comma-separated subset of P63,P70,M70,N100,N100-DCL")
    v.add_argument("--tag", default="")
    v.set_defaults(fn=lambda a: _run_suite(a, "dev"))
    lim = sub.add_parser("limiters", help="one-at-a-time limiter decomposition on development seeds (explanatory)")
    lim.add_argument("--workers", type=int, default=None)
    lim.set_defaults(fn=_limiters)
    h = sub.add_parser("holdout", help="protocol-v3 holdout (once, from the registered clean commit)")
    h.add_argument("--workers", type=int, default=None)
    h.add_argument("--confirm-holdout", action="store_true")
    h.set_defaults(fn=lambda a: _run_suite(a, "holdout"))
    b = sub.add_parser("publish", help="print a slim summary of a verified run")
    b.add_argument("run_dir")
    b.add_argument("--purpose", choices=("dev", "holdout", "limiters"), required=True)
    b.add_argument("--pre-fix-manifest", action="store_true",
                   help="accept a run written before the 02 B8 fix (names only); its hashes are computed now")
    b.set_defaults(fn=lambda a: (sys.stdout.write(publish(a.run_dir, a.purpose, a.pre_fix_manifest)), 0)[1])
    args = p.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
