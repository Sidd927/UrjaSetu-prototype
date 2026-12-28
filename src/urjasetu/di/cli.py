"""Phase 5 command line (nothing is sent anywhere; no inspection is issued).

    python -m urjasetu.di.cli calibrate                   # A13: base-hazard check on calibration seeds 970001-970010
    python -m urjasetu.di.cli dev                         # protocol-v5 Track S on development seeds 971001-971040
    python -m urjasetu.di.cli holdout --confirm-holdout   # Track S holdout: ONCE, from the clean registered commit
    python -m urjasetu.di.cli diagnose                    # Gate 7 checks on development seeds (descriptive only)
    python -m urjasetu.di.cli demo --seed 975001 --week 80   # the workbench report for one demonstration world
    python -m urjasetu.di.cli esmi-audit --src dataverse_files [--iex FILE]       # Track P step 2 (owner's files)
    python -m urjasetu.di.cli esmi-confirm --src dataverse_files --confirm-track-p # Track P step 3: ONCE
    python -m urjasetu.di.cli publish runs/di/<dir> --purpose holdout             # slim summary on stdout

Every run writes a new ``runs/<kind>/<UTC>-<hex>/`` directory with a SHA-256 manifest and never overwrites a result.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

from . import REAL_LABEL, SYNTHETIC_LABEL

REPO = Path(__file__).resolve().parents[3]
PROTOCOL_DOC = REPO / "docs" / "phase5" / "05_BASELINES_AND_EVALUATION_PROTOCOL.md"
RESULTS = REPO / "docs" / "phase5" / "results"
PUBLISHED_HOLDOUT = RESULTS / "di_holdout_summary.json"
PUBLISHED_TRACK_P = RESULTS / "di_track_p_summary.json"
RUNS_ROOT = REPO / "runs"
HOLDOUT_TAG = "protocol-v5-holdout"
CALIBRATION_TAG = "protocol-v5-calibration"
DEV_TAG = "protocol-v5-dev"
DEMO_TAG = "di-workbench-report"
DIAGNOSE_TAG = "protocol-v5-dev-diagnostics"
AUDIT_TAG = "protocol-v5-esmi-audit"
TRACK_P_TAG = "protocol-v5-track-p"
LEDGER_SEEDS_HOLDOUT = (979001, 979002, 979003, 979004)   # one world of each type


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=float)


def write_outputs(files: dict[str, Any], tag: str, versions: dict[str, str], extra: dict[str, Any] | None = None,
                  root: Path | None = None, kind: str = "di", texts: dict[str, str] | None = None,
                  blobs: dict[str, bytes] | None = None, label: str = SYNTHETIC_LABEL) -> Path:
    from ..lab.provenance import environment_record, git_record
    from ..lab.safe_io import new_output_dir

    with new_output_dir(kind, root=root) as d:  # SafeDir handle named d (repo raw-write scan)
        for name, obj in files.items():
            d.write_text(name, json.dumps(obj, indent=1, sort_keys=True, default=float))
        for name, text in (texts or {}).items():
            d.write_text(name, text)
        for name, data in (blobs or {}).items():
            d.write_bytes(name, data)
        d.write_manifest({"label": label, "tag": tag, "versions": versions, "git": git_record(),
                          "environment": environment_record(),
                          "definitions": "docs/phase5/05_BASELINES_AND_EVALUATION_PROTOCOL.md", **(extra or {})})
    return d.path


def registered_fingerprint() -> str | None:
    """The di-5.0 fingerprint registered in 05 Part B, or None before registration."""
    if not PROTOCOL_DOC.exists():
        return None
    m = re.search(r"Registered di-5\.0 code fingerprint: `([0-9a-f]{16})`", PROTOCOL_DOC.read_text())
    return m.group(1) if m else None


def registered_fingerprint_501() -> str | None:
    """The di-5.0.1 (point-in-time Track P) fingerprint registered in 05 Part C, or None before registration."""
    if not PROTOCOL_DOC.exists():
        return None
    m = re.search(r"Registered di-5\.0\.1 code fingerprint: `([0-9a-f]{16})`", PROTOCOL_DOC.read_text())
    return m.group(1) if m else None


def _runs_with_tag(tag: str, root: Path | None = None) -> list[Path]:
    """Run directories whose manifest carries ``tag``, oldest first (by the UTC name, then the manifest's mtime)."""
    out: list[tuple[str, int, Path]] = []
    for mf in (root or RUNS_ROOT).glob("*/*/MANIFEST.json"):
        try:
            if json.loads(mf.read_text()).get("tag") == tag:
                out.append((mf.parent.name.split("-")[0], mf.stat().st_mtime_ns, mf.parent))
        except (OSError, ValueError):
            continue
    return [p for _, _, p in sorted(out)]


def previous_run(tag: str, root: Path | None = None) -> Path | None:
    """Some run with ``tag`` (the oldest), or None: used to refuse a second run-once run."""
    runs = _runs_with_tag(tag, root)
    return runs[0] if runs else None


def latest_run(tag: str, root: Path | None = None) -> Path | None:
    """The newest run with ``tag``, or None."""
    runs = _runs_with_tag(tag, root)
    return runs[-1] if runs else None


def _strip(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in r.items() if not k.startswith("_")} for r in results]


def headline(results: list[dict[str, Any]], gate: dict[str, Any] | None) -> dict[str, Any]:
    """Mean P@K (new-problem list) per method in each world type, and the verdicts."""
    import numpy as np

    rows: dict[str, Any] = {}
    for t in ("I", "N", "G", "IW"):
        rs = [r for r in results if r["world_type"] == t]
        if not rs:
            continue

        def mean(get: Any, rs: list[dict[str, Any]] = rs) -> float | None:
            v = [get(r) for r in rs]
            v = [x for x in v if x is not None]
            return round(float(np.mean(v)), 4) if v else None

        rows[t] = {"worlds": len(rs),
                   "prevalence_new": mean(lambda r: r["methods"]["R"]["new"]["prevalence"]),
                   "q_share": mean(lambda r: r["sizes"]["q_share"]),
                   "p_at_k_new": {m: mean(lambda r, m=m: (r["system"]["new"]["p_at_k"] if m == "system" else
                                                          r["methods"][m]["new"]["p_at_k"] if m in r["methods"]
                                                          else None))
                                  for m in ("R", "Hrec", "H84", "Hall28", "H-LR", "H*", "Vrule", "V-LR", "HS-LR",
                                            "M", "MG", "system", "Oracle")},
                   "h_star_choice": {k: sorted({r["h_star"][k]["method"] for r in rs}) for k in ("new", "full")},
                   "defer_weeks": mean(lambda r: r["system"]["defer_weeks"])}
    out: dict[str, Any] = {"label": SYNTHETIC_LABEL, "world_types": rows}
    if gate:
        out["verdict"] = gate["verdict"]
        out["gates"] = {k: {kk: v.get(kk) for kk in ("mean", "lo", "hi", "verdict", "mean_slope") if kk in v}
                        for k, v in gate["gates"].items()}
    return out


def _calibrate(args: argparse.Namespace) -> int:
    from .experiment import calibrate, versions5
    from .seeds import CALIBRATION_SEEDS, check_seeds5

    seeds = check_seeds5(CALIBRATION_SEEDS, "calibration")
    t = time.time()
    cal = calibrate(seeds, args.workers)
    cal["seconds"] = round(time.time() - t, 1)
    path = write_outputs({"calibration.json": cal}, CALIBRATION_TAG, versions5(), {"purpose": "calibration"})
    print(json.dumps({"out": str(path), "ok": cal["ok"], "changed": cal["changed"],
                      "chosen_medians": cal["chosen_medians"],
                      "history": [(h["multiplier"], {k: round(v, 4) for k, v in h["mean"].items()}, h["all_ok"])
                                  for h in cal["history"]]}, indent=1))
    return 0 if cal["ok"] else 1


def _run(args: argparse.Namespace, purpose: str) -> int:
    from .experiment import code_fingerprint5, run_seeds, versions5
    from .gate import gate_s
    from .ledger import build
    from .seeds import DEV_SEEDS, HOLDOUT_SEEDS, check_seeds5

    if purpose == "holdout":
        from ..lab.provenance import git_record

        if not args.confirm_holdout:
            print("refusing: the protocol-v5 Track S holdout runs once, from the registered commit; pass "
                  "--confirm-holdout", file=sys.stderr)
            return 2
        if PUBLISHED_HOLDOUT.exists():
            print(f"refusing: the protocol-v5 holdout result is already published ({PUBLISHED_HOLDOUT.name}); it runs "
                  "once, so it must not run again here or in a fresh clone", file=sys.stderr)
            return 2
        if git_record().get("git_dirty") is not False:
            print("refusing: the holdout must run from a clean, committed tree", file=sys.stderr)
            return 2
        reg, now = registered_fingerprint(), code_fingerprint5()
        if reg != now:
            print(f"refusing: registered fingerprint {reg} != current di-5.0 code {now} (05 Part B)", file=sys.stderr)
            return 2
        prev = previous_run(HOLDOUT_TAG)
        if prev is not None:
            print(f"refusing: a protocol-v5 holdout already exists in {prev}; it runs once", file=sys.stderr)
            return 2
        seeds = check_seeds5(HOLDOUT_SEEDS, "holdout")
        ledger_seeds = set(LEDGER_SEEDS_HOLDOUT)
    else:
        seeds = check_seeds5(DEV_SEEDS[: args.seeds] if args.seeds else DEV_SEEDS, "dev")
        ledger_seeds = {seeds[0]}
    t = time.time()
    results = run_seeds(seeds, ledger_seeds, args.workers)
    seconds = round(time.time() - t, 1)
    texts: dict[str, str] = {}
    ledgers: dict[str, Any] = {}
    for r in results:
        if "_ledger" in r:
            text, head_hash, n = build(r["_ledger"])
            texts[f"ledger_{r['seed']}.jsonl"] = text
            ledgers[str(r["seed"])] = {"head": head_hash, "count": n}
    results = _strip(results)
    g = gate_s(results)
    versions = versions5()
    tag = HOLDOUT_TAG if purpose == "holdout" else (args.tag or DEV_TAG)
    run = {"purpose": purpose, "seeds": seeds, "seconds": seconds, "ledgers": ledgers}
    head = headline(results, g)
    path = write_outputs({"results.json": results, "gate.json": g, "headline.json": head, "run.json": run}, tag,
                         versions, {"purpose": purpose, "ledgers": ledgers}, texts=texts)
    print(json.dumps({"out": str(path), "versions": versions, "seconds": seconds, "headline": head}, indent=1,
                     default=float))
    return 0


def _diagnose(args: argparse.Namespace) -> int:
    from .diagnose import run_diagnostics
    from .experiment import versions5
    from .seeds import DEV_SEEDS

    t = time.time()
    out = run_diagnostics(DEV_SEEDS[: args.seeds] if args.seeds else DEV_SEEDS, args.workers)
    out["seconds"] = round(time.time() - t, 1)
    path = write_outputs({"diagnostics.json": out}, DIAGNOSE_TAG, versions5(), {"purpose": "dev-diagnostics"})
    print(json.dumps({"out": str(path), "seconds": out["seconds"], "checks_by_world_type": out["checks_by_world_type"],
                      "robustness_by_variant_and_type": out["robustness_by_variant_and_type"]}, indent=1))
    return 0


def _demo(args: argparse.Namespace) -> int:
    from .experiment import versions5
    from .report import workbench_report

    try:
        rep = workbench_report(args.seed, args.week)
    except ValueError as e:
        print(f"refusing: {e}", file=sys.stderr)
        return 2
    rid = rep["provenance"]["run_id"]
    path = write_outputs({"workbench.json": rep}, DEMO_TAG, versions5(),
                         {"purpose": "demo-report", "run_id": rid, "seed": args.seed}, root=args.root)
    print(json.dumps({"out": str(path), "run_id": rid, "label": SYNTHETIC_LABEL, "week": rep["week"],
                      "list": [[c["rank"], c["location"], c["p_event_next_week"], c["reason_codes"],
                                c["retrospective_outcome"]["evening_interruption"]] for c in rep["list"]]}, indent=1))
    return 0


def _audit(args: argparse.Namespace) -> int:
    """A12 step 2 (with 05 Part C): identity, schema, SHA-256 manifest, quality report and the di-5.0.1 quality
    gate. No label or result is computed."""
    from .esmi import REGISTERED_VERSION, identity, iex_identity
    from .experiment import versions5
    from .interpret import quality_gate, track_p_state
    from .pit import TRACKP_ENGINE_VERSION, audit_counts, code_fingerprint501, cut_differences, esmi_dataset_pit

    src = Path(args.src)
    if args.dataset_version != REGISTERED_VERSION:
        print(f"refusing: ESMI version {args.dataset_version!r} is not the registered {REGISTERED_VERSION}",
              file=sys.stderr)
        return 2
    ident = identity(src)
    iex = iex_identity(Path(args.iex)) if args.iex else None
    report: dict[str, Any] = {"identity": ident, "iex": iex, "dataset_version": args.dataset_version,
                              "engine": TRACKP_ENGINE_VERSION, "fingerprint_501": code_fingerprint501()}
    if not ident["ok"]:
        report["verdict"] = "REFUSED: the files do not match the registered identity or layout (docs/phase5/03 §5)"
    elif iex is not None and not iex["ok"]:
        report["verdict"] = "REFUSED: the IEX file does not match the registered SHA-256"
    else:
        try:
            ds, cut, quality = esmi_dataset_pit(src, Path(args.iex) if args.iex else None)
        except (ValueError, KeyError) as e:
            report["schema_error"] = str(e)
            report["verdict"] = "REFUSED: a file cannot be read in the registered layout"
        else:
            import numpy as np

            from .minutes import QC_NAMES

            qc = ds.daily["qc"]
            quality["qc_location_days"] = {name: int(((qc & bit) > 0).sum()) for bit, name in QC_NAMES.items()}
            quality["location_days_with_data"] = int((ds.daily["known_min"] > 0).sum())
            quality["evening_observed_share"] = round(float(np.mean(ds.daily["ev_known_min"] >= 192)), 4)
            quality["cut_table_differences"] = cut_differences(ds, cut)
            report["quality"] = quality
            report["quality_counts"] = audit_counts(ds, quality)
            report["quality_gate"] = quality_gate(report["quality_counts"])
            if report["quality_gate"]["ok"]:
                report["verdict"] = "OK: identity, layout and quality gate pass; run esmi-confirm once"
            else:
                report["verdict"] = f"NO CLAIM: quality gate {report['quality_gate']['state']}"
    report["track_p_state"] = track_p_state(report).value
    path = write_outputs({"audit.json": report}, AUDIT_TAG, versions5(), {"purpose": "esmi-audit"},
                         kind="di-esmi-audit", label=REAL_LABEL)
    print(json.dumps({"out": str(path), "verdict": report["verdict"], "track_p_state": report["track_p_state"],
                      "missing_registered_sizes": ident["missing_registered_sizes"],
                      "unknown_tabular_files": ident["unknown_tabular_files"]}, indent=1))
    return 0 if report["verdict"].startswith("OK") else 2


def _confirm(args: argparse.Namespace) -> int:
    """A12 step 3: the one Track P run, on the di-5.0.1 point-in-time path (05 Part C, erratum E3)."""
    from ..lab.provenance import git_record
    from .config import LATENCY_SENSITIVITY, V_NO_SUPPLY_0V
    from .esmi import identity, iex_identity
    from .experiment import code_fingerprint5, versions5
    from .gate import gate_p
    from .interpret import decide, quality_gate, track_p_state, track_s_caveats, track_s_state
    from .ledger import build
    from .pit import TRACKP_ENGINE_VERSION, audit_counts, code_fingerprint501, esmi_dataset_pit, run_track_p_pit

    if not args.confirm_track_p:
        print("refusing: the Track P run happens once; pass --confirm-track-p", file=sys.stderr)
        return 2
    if PUBLISHED_TRACK_P.exists():
        print(f"refusing: a Track P summary is already published ({PUBLISHED_TRACK_P.name})", file=sys.stderr)
        return 2
    if git_record().get("git_dirty") is not False:
        print("refusing: Track P must run from a clean, committed tree", file=sys.stderr)
        return 2
    reg, now = registered_fingerprint(), code_fingerprint5()
    if reg != now:
        print(f"refusing: registered fingerprint {reg} != current di-5.0 code {now} (05 Part B)", file=sys.stderr)
        return 2
    reg501, now501 = registered_fingerprint_501(), code_fingerprint501()
    if reg501 is None or reg501 != now501:
        print(f"refusing: registered di-5.0.1 fingerprint {reg501} != current code {now501} (05 Part C, E3)",
              file=sys.stderr)
        return 2
    gate_s = json.loads(PUBLISHED_HOLDOUT.read_text())["gate"] if PUBLISHED_HOLDOUT.exists() else None
    s_state = track_s_state(gate_s)
    blocked = decide(s_state, track_p_state())
    if blocked.code.startswith("BLOCKED_"):
        print(f"refusing: {blocked.meaning} (05 A15, Part C A15b)", file=sys.stderr)
        return 2
    prev = previous_run(TRACK_P_TAG)
    if prev is not None:
        print(f"refusing: a Track P run already exists in {prev}; it runs once", file=sys.stderr)
        return 2
    audit_dir = latest_run(AUDIT_TAG)
    if audit_dir is None:
        print("refusing: run esmi-audit first", file=sys.stderr)
        return 2
    audit = json.loads((audit_dir / "audit.json").read_text())
    if audit.get("fingerprint_501") != now501:
        print(f"refusing: the latest audit ({audit_dir.name}) was made by di-5.0.1 code {audit.get('fingerprint_501')}, "
              f"not the registered {now501}; run esmi-audit again", file=sys.stderr)
        return 2
    if audit.get("engine") != TRACKP_ENGINE_VERSION or audit.get("track_p_state") != "AUDITED":
        print(f"refusing: the latest audit ({audit_dir.name}) did not pass the di-5.0.1 audit and quality gate "
              f"(state {audit.get('track_p_state')})", file=sys.stderr)
        return 2
    ident = identity(Path(args.src))
    if not ident["ok"] or {f["sha256"] for f in ident["files"]} != {f["sha256"] for f in audit["identity"]["files"]}:
        print("refusing: the files differ from the audited files", file=sys.stderr)
        return 2
    iex = Path(args.iex) if args.iex else None
    audited_iex = (audit.get("iex") or {}).get("sha256")
    if (iex_identity(iex)["sha256"] if iex else None) != audited_iex:
        print("refusing: the IEX file differs from the audited one (or one of the two runs had none)", file=sys.stderr)
        return 2
    t = time.time()
    ds, cut, quality = esmi_dataset_pit(Path(args.src), iex)
    counts = audit_counts(ds, quality)
    if not quality_gate(counts)["ok"] or counts != audit.get("quality_counts"):
        print("refusing: the quality gate recomputed now does not pass, or differs from the audit", file=sys.stderr)
        return 2
    res = run_track_p_pit(ds, cut)
    gate = gate_p(res)
    sens: dict[str, Any] = {}
    for name, kw in {"latency_3_days": {"latency": LATENCY_SENSITIVITY},
                     "no_supply_0V_only": {"no_supply_below": V_NO_SUPPLY_0V}}.items():
        ds2, cut2, _ = esmi_dataset_pit(Path(args.src), iex, **kw)  # type: ignore[arg-type]
        r2 = run_track_p_pit(ds2, cut2)
        r2.pop("_ledger", None)
        sens[name] = gate_p(r2, label=f"track-p|{name}")
    p_state = track_p_state(audit, gate, res)
    g = gate.get("gates") or {}
    p1, p2, p3 = ((g["P-1"]["verdict"], g["P-2"]["verdict"], g["P-3"]["verdict"])
                  if p_state.value == "RUN_COMPLETE" else (None, None, None))
    outcome = decide(s_state, p_state, p1, p2, p3, caveats=track_s_caveats(gate_s))
    interpretation = {"track_s_state": s_state.value, "track_p_state": p_state.value, **outcome.__dict__}
    text, head_hash, n = build(res.pop("_ledger"))
    versions = {**versions5(), "trackp_engine": TRACKP_ENGINE_VERSION, "fingerprint_501": now501}
    daily_csv = _daily_csv(ds)
    run = {"purpose": "track-p", "seconds": round(time.time() - t, 1), "ledger": {"head": head_hash, "count": n},
           "audit_dir": str(audit_dir), "engine": TRACKP_ENGINE_VERSION}
    path = write_outputs({"results.json": res, "gate.json": gate, "sensitivity.json": sens, "quality.json": quality,
                          "run.json": run, "interpretation.json": interpretation}, TRACK_P_TAG, versions,
                         {"purpose": "track-p", "ledger": {"head": head_hash, "count": n}}, kind="di-track-p",
                         texts={"ledger.jsonl": text}, blobs={"daily_table.csv.gz": gzip.compress(daily_csv.encode())},
                         label=REAL_LABEL)
    print(json.dumps({"out": str(path), "verdict": gate["verdict"], "gates": gate.get("gates"),
                      "interpretation": outcome.code}, indent=1, default=float))
    return 0


def _daily_csv(ds: Any) -> str:
    import numpy as np

    from .minutes import DAILY_FIELDS

    cols = ["location", "date", *DAILY_FIELDS, "available_date"]
    lines = [",".join(cols)]
    for i, k in enumerate(ds.keys):
        has = np.flatnonzero(ds.daily["known_min"][i] > 0)
        for d in has:
            date = str(np.datetime64(int(ds.day0) + int(d), "D"))
            avail = str(np.datetime64(int(ds.day0) + int(d) + 1 + int(ds.latency[i, d]), "D"))
            vals = [str(ds.daily[f][i, d]) for f in DAILY_FIELDS]
            lines.append(",".join([json.dumps(k), date, *vals, avail]))
    return "\n".join(lines) + "\n"


PUBLISH_REQUIRED = {"calibration": ("calibration.json",), "dev": ("results.json", "gate.json", "headline.json",
                                                                  "run.json"),
                    "holdout": ("results.json", "gate.json", "headline.json", "run.json"),
                    "track-p": ("results.json", "gate.json", "sensitivity.json", "quality.json", "run.json",
                                "interpretation.json")}


def publish(run_dir: str, purpose: str) -> str:
    """Slim summary for ``docs/phase5/results/di_<purpose>_summary.json``. The run's manifest must verify (every
    file's SHA-256); holdout and Track P summaries must also come from a clean tree and carry their tag."""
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
    if purpose in ("holdout", "track-p"):
        want = HOLDOUT_TAG if purpose == "holdout" else TRACK_P_TAG
        if manifest.get("tag") != want:
            raise ValueError(f"{rd}: not a {purpose} run (tag {manifest.get('tag')!r})")
        if (manifest.get("git") or {}).get("git_dirty") is not False:
            raise ValueError(f"{rd}: a {purpose} summary must come from a clean, committed tree")
    if purpose == "calibration":
        cal = json.loads((rd / "calibration.json").read_text())
        return _canonical({"label": SYNTHETIC_LABEL, "purpose": purpose, "versions": manifest["versions"],
                           "calibration": cal, "source": source}) + "\n"
    if purpose == "track-p":
        gate = json.loads((rd / "gate.json").read_text())
        res = json.loads((rd / "results.json").read_text())
        slim = {k: res[k] for k in ("dataset", "sizes", "h_star", "system", "subgroups", "abstention", "integrity",
                                    "methods_run", "methods_not_run")}
        slim["methods"] = {m: res["methods"][m] for m in ("R", "H*", "M", "V-LR", "Vrule", "S", "HS-LR", "MG")
                           if m in res["methods"]}
        return _canonical({"label": REAL_LABEL, "purpose": purpose, "versions": manifest["versions"], "gate": gate,
                           "sensitivity": json.loads((rd / "sensitivity.json").read_text()),
                           "quality": json.loads((rd / "quality.json").read_text()), "results": slim,
                           "interpretation": json.loads((rd / "interpretation.json").read_text()),
                           "ledger": manifest.get("ledger"), "source": source}) + "\n"
    results = json.loads((rd / "results.json").read_text())
    g = json.loads((rd / "gate.json").read_text())
    run = json.loads((rd / "run.json").read_text())
    if _canonical(json.loads((rd / "headline.json").read_text())) != _canonical(headline(results, g)):
        raise ValueError(f"{rd}: headline.json differs from the headline recomputed from results.json")
    return _canonical({"label": SYNTHETIC_LABEL, "purpose": purpose, "versions": manifest["versions"], "run": run,
                       "gate": g, "headline": headline(results, g), "source": source}) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="urjasetu.di.cli", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate", help="A13 base-hazard check (decision-time sets and labels only)")
    c.add_argument("--workers", type=int, default=None)
    c.set_defaults(fn=_calibrate)
    v = sub.add_parser("dev", help="protocol-v5 Track S on development seeds")
    v.add_argument("--workers", type=int, default=None)
    v.add_argument("--seeds", type=int, default=0, help="use only the first N development seeds")
    v.add_argument("--tag", default="")
    v.set_defaults(fn=lambda a: _run(a, "dev"))
    h = sub.add_parser("holdout", help="protocol-v5 Track S holdout (once, from the registered clean commit)")
    h.add_argument("--workers", type=int, default=None)
    h.add_argument("--confirm-holdout", action="store_true")
    h.set_defaults(fn=lambda a: _run(a, "holdout"))
    x = sub.add_parser("diagnose", help="Gate 7 checks on development seeds (descriptive; reads hidden truth)")
    x.add_argument("--workers", type=int, default=None)
    x.add_argument("--seeds", type=int, default=0, help="use only the first N development seeds")
    x.set_defaults(fn=_diagnose)

    w = sub.add_parser("demo", help="the workbench report for one demonstration (or development) world")
    w.add_argument("--seed", type=int, default=975001)
    w.add_argument("--week", type=int, default=None)
    w.add_argument("--root", type=Path, default=None, help="output root (default runs/)")
    w.set_defaults(fn=_demo)
    a = sub.add_parser("esmi-audit", help="Track P step 2: identity, layout, manifest and quality report")
    a.add_argument("--src", default=str(REPO / "dataverse_files"))
    a.add_argument("--iex", default=None)
    a.add_argument("--dataset-version", default="2.0")
    a.set_defaults(fn=_audit)
    f = sub.add_parser("esmi-confirm", help="Track P step 3: the one confirmatory run")
    f.add_argument("--src", default=str(REPO / "dataverse_files"))
    f.add_argument("--iex", default=None)
    f.add_argument("--confirm-track-p", action="store_true")
    f.set_defaults(fn=_confirm)
    b = sub.add_parser("publish", help="print a slim summary of a verified run")
    b.add_argument("run_dir")
    b.add_argument("--purpose", choices=("calibration", "dev", "holdout", "track-p"), required=True)
    b.set_defaults(fn=lambda a: (sys.stdout.write(publish(a.run_dir, a.purpose)), 0)[1])
    args = p.parse_args(argv)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
