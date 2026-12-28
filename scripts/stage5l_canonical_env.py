#!/usr/bin/env python3
"""Stage 5L: canonical numerical environment - manifest, profile check and cross-host comparison (NON-PRODUCTION tool).

Everything it describes is provenance for SIMULATED benchmark runs on SYNTHETIC data; nothing is real grid data.

Subcommands
  manifest  Writes ``environment.json`` (src/urjasetu/lab/canonical_env.py ``environment_manifest``: OS and kernel,
            architecture, CPU model and flags, Python and package versions, numpy build and SIMD dispatch, BLAS and
            OpenMP thread pools, numerical environment variables, SHA-256 of the compiled numerical code, the
            time-of-day feature tables and the code fingerprints) and ``profile_status.json`` (whether this process
            is the canonical execution profile, with every mismatch named) for THIS process.
            ``--require-canonical``: exit 1 if it is not.
  compare   The machine-readable PLATFORM COMPATIBILITY REPORT over benchmark files given as ``--benchmarks
            LABEL=PATH``. Every benchmark written since Stage 5L carries its own environment manifest and profile
            status in ``provenance``; the profile is RE-EVALUATED here from that manifest against the current
            profile, never taken on trust. Reports, per benchmark version: which runs were canonical, on which CPU
            models, and whether every canonical run produced identical content (STRICT: every key of every row,
            statistic, verdict and uncertainty block; provenance excluded). Each benchmark is also classified row
            by row against ``--reference LABEL=PATH`` files (e.g. the Stage 5J Linux benchmark, the historical Mac
            benchmark): identical / only unrounded validation residuals (m_valid_*) / substantive, with the keys.
            ``--manifests LABEL=PATH`` adds environment.json files of processes that ran no benchmark (e.g. the
            bare runner), to show that incompatible profiles are detected. Exit 1 if two canonical runs of one
            benchmark version differ, or if a run that claims to be canonical is not.

Outputs go to NEW directories through the lab's safe writer: ``<--root or runs>/stage5l_canonical_env/<UTC>-<hex>/``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

TOOL_VERSION = "stage5l-canonical-env-1"
CONTENT_EXCLUDED = ("provenance", "note")


def content_sha256(bench: dict[str, Any]) -> str:
    """SHA-256 of a benchmark's content: everything except its provenance and free-text note, canonical JSON."""
    body = {k: v for k, v in bench.items() if k not in CONTENT_EXCLUDED}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _rows(bench: dict[str, Any]) -> dict[tuple[str, int], dict[str, Any]]:
    return {(p, int(r["seed"])): r for p, v in bench["presets"].items() for r in v["rows"]}


def classify_rows(cand: dict[str, Any], ref: dict[str, Any]) -> dict[str, Any]:
    """Row-by-row: identical, only the unrounded validation residuals (``m_valid_*``) differ, or substantive."""
    a, b = _rows(ref), _rows(cand)
    counts: Counter[str] = Counter()
    keys: Counter[str] = Counter()
    substantive = []
    for k in sorted(set(a) | set(b)):
        if k not in a or k not in b:
            counts["missing_pair"] += 1
            continue
        diff = sorted(x for x in set(a[k]) | set(b[k]) if a[k].get(x) != b[k].get(x))
        keys.update(diff)
        if not diff:
            counts["identical"] += 1
        elif all(x.startswith("m_valid_") for x in diff):
            counts["only_m_valid"] += 1
        else:
            counts["substantive"] += 1
            substantive.append({"pair": f"{k[0]}/{k[1]}", "keys_differing": len(diff),
                                "examples": [x for x in diff if not x.startswith("m_valid_")][:6]})
    verdicts = sum(a[k].get("verdict") != b[k].get("verdict") for k in set(a) & set(b))
    return {"pairs": len(set(a) | set(b)), "counts": dict(counts), "verdict_changes": verdicts,
            "keys_differing_by_pairs": dict(keys.most_common(25)), "substantive_examples": substantive[:12],
            "content_identical": content_sha256(cand) == content_sha256(ref)}


def _load(spec: str) -> tuple[str, Path]:
    label, _, path = spec.partition("=")
    if not path:
        raise SystemExit(f"expected LABEL=PATH, got {spec!r}")
    return label, Path(path)


def run_record(label: str, bench: dict[str, Any]) -> dict[str, Any]:
    from urjasetu.lab.canonical_env import PROFILES, profile_status

    prov = bench.get("provenance", {})
    man = prov.get("numerical_environment")
    recorded = prov.get("numerical_profile") or {}
    status = profile_status(man) if man else None
    # Stage 5M: a run is also re-derived under the profile it RECORDED (e.g. a Stage 5L -1 run): its own claim is checked
    # against its own profile, and it is never relabelled under the current one.
    rec_profile = recorded.get("profile")
    rec_status = profile_status(man, PROFILES[rec_profile]) if man and rec_profile in PROFILES else None
    vers = prov.get("invocation", {}).get("versions", {})
    cpu = (man or {}).get("cpu", {})
    return {
        "label": label, "benchmark_version": prov.get("benchmark_version", "benchmark-v1-libm-harmonics (pre-Stage 5L)"),
        "forecast_harmonic_features": prov.get("forecast_harmonic_features", "tod-harmonics-libm-v1"),
        "forecast_harmonic_features_sha256": prov.get("forecast_harmonic_features_sha256"),
        "content_sha256": content_sha256(bench),
        "has_manifest": man is not None,
        "canonical": bool(status and status["compatible"]),
        "recorded_profile": rec_profile,
        "canonical_under_recorded_profile": bool(rec_status and rec_status["compatible"]),
        "recorded_canonical": recorded.get("compatible"),
        "claims_canonical_but_is_not": bool(recorded.get("compatible")) and not (rec_status and rec_status["compatible"]),
        "mismatches": (status or {}).get("mismatches"),
        "execution_profile_sha256": (status or {}).get("execution_profile_sha256"),
        "cpu_model": (status or {}).get("cpu_model") or cpu.get("model_name"),
        "cpu_has_avx512f": "avx512f" in (cpu.get("flags") or []),
        "machine": (man or {}).get("machine"), "os": ((man or {}).get("os") or {}).get("os_release"),
        "libc": ((man or {}).get("os") or {}).get("libc"),
        "python": ((man or {}).get("python") or {}).get("version"),
        "numpy_dispatch_in_use": ((man or {}).get("numpy") or {}).get("dispatch_in_use"),
        "thread_pools": (man or {}).get("thread_pools"),
        "numerical_binaries_sha256": (man or {}).get("numerical_binaries_sha256"),
        "image_platform_digest": ((man or {}).get("image") or {}).get("declared_platform_digest"),
        "fingerprints": {k: vers.get(k) for k in ("physics_fp", "orchestration_fp", "measurement_fp", "harness_fp")},
        "git_commit": prov.get("invocation", {}).get("git_commit") or ((man or {}).get("code") or {}).get("github_sha"),
    }


def compare(benchmarks: list[tuple[str, Path]], references: list[tuple[str, Path]],
            manifests: list[tuple[str, Path]]) -> dict[str, Any]:
    from urjasetu.lab.canonical_env import CANONICAL_PROFILE, profile_status

    loaded = {label: json.loads(p.read_text()) for label, p in benchmarks}
    refs = {label: json.loads(p.read_text()) for label, p in references}
    runs = [run_record(label, b) for label, b in loaded.items()]
    out: dict[str, Any] = {
        "tool": TOOL_VERSION, "report": "urjasetu-platform-compatibility-1",
        "label": "SIMULATED benchmarks on synthetic data; provenance and comparison only",
        "profile": CANONICAL_PROFILE, "runs": runs, "versions": {}, "references": {},
        "reference_files": {label: {"path": str(p), "content_sha256": content_sha256(refs[label]),
                                    "benchmark_version": refs[label].get("provenance", {}).get(
                                        "benchmark_version", "benchmark-v1-libm-harmonics (pre-Stage 5L)")}
                            for label, p in references},
        "manifests_without_benchmark": [], "problems": [],
    }
    for label, p in manifests:
        st = profile_status(json.loads(p.read_text()))
        out["manifests_without_benchmark"].append({"label": label, "canonical": st["compatible"],
                                                   "mismatches": st["mismatches"], "cpu_model": st["cpu_model"],
                                                   "execution_profile_sha256": st["execution_profile_sha256"]})
    for r in runs:
        if r["claims_canonical_but_is_not"]:
            out["problems"].append(f"{r['label']}: recorded as canonical, but its manifest is not: {r['mismatches']}")
    for v in sorted({r["benchmark_version"] for r in runs}):
        group = [r for r in runs if r["benchmark_version"] == v]
        canon = [r for r in group if r["canonical"]]
        shas = sorted({r["content_sha256"] for r in canon})
        cpus = sorted({str(r["cpu_model"]) for r in canon})
        ident = len(shas) <= 1
        if not ident:
            out["problems"].append(f"{v}: canonical runs differ: {[(r['label'], r['content_sha256'][:12]) for r in canon]}")
        first = loaded[canon[0]["label"]] if canon else None
        out["versions"][v] = {
            "runs": [r["label"] for r in group], "canonical_runs": [r["label"] for r in canon],
            "non_canonical_runs": [r["label"] for r in group if not r["canonical"]],
            "canonical_cpu_models": cpus, "canonical_distinct_cpu_models": len(cpus),
            "canonical_runs_with_avx512": sum(r["cpu_has_avx512f"] for r in canon),
            "canonical_runs_identical": ident and bool(canon), "canonical_content_sha256": shas,
            "execution_profile_sha256": sorted({str(r["execution_profile_sha256"]) for r in canon}),
            "numerical_binaries_sha256": sorted({str(r["numerical_binaries_sha256"]) for r in canon}),
            "non_canonical_vs_first_canonical": {r["label"]: classify_rows(loaded[r["label"]], first)
                                                 for r in group if not r["canonical"] and first is not None},
            "validated_on_two_or_more_cpu_models": ident and len(cpus) >= 2,
        }
    for label, ref in refs.items():
        out["references"][label] = {r["label"]: classify_rows(loaded[r["label"]], ref) for r in runs}
    out["status"] = "PASS" if not out["problems"] else "FAIL"
    return out


def main(argv: list[str] | None = None) -> int:
    from urjasetu.lab.canonical_env import current_status
    from urjasetu.lab.safe_io import new_output_dir
    from urjasetu.lab.time_features import TIME_FEATURE_VERSIONS

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["manifest", "compare"])
    ap.add_argument("--harmonic-features", choices=TIME_FEATURE_VERSIONS, default=None)
    ap.add_argument("--require-canonical", action="store_true")
    ap.add_argument("--benchmarks", nargs="*", default=[], help="compare: LABEL=benchmark.json ...")
    ap.add_argument("--reference", nargs="*", default=[], help="compare: LABEL=benchmark.json ...")
    ap.add_argument("--manifests", nargs="*", default=[], help="compare: LABEL=environment.json ...")
    ap.add_argument("--root", type=Path, default=None, help="output root (default runs/)")
    ap.add_argument("--label", default="")
    args = ap.parse_args(argv)
    code = 0
    with new_output_dir("stage5l_canonical_env", root=args.root) as d:
        if args.command == "manifest":
            m, st = current_status(args.harmonic_features)
            m["run_label"] = args.label
            d.write_text("environment.json", json.dumps(m, indent=1, sort_keys=True))
            path = d.write_text("profile_status.json", json.dumps(st, indent=1, sort_keys=True))
            print(f"profile {st['profile']}: {'CANONICAL' if st['compatible'] else 'NOT CANONICAL'}  "
                  f"cpu {st['cpu_model']}  execution profile {st['execution_profile_sha256'][:16]}")
            for k, v in st["mismatches"].items():
                print(f"  mismatch {k}: {json.dumps(v)[:200]}")
            print(f"  numerical binaries {m['numerical_binaries_sha256'][:16]}  dispatch in use "
                  f"{m['numpy']['dispatch_in_use']}  thread pools "
                  f"{[(p['internal_api'], p['architecture'], p['num_threads']) for p in m['thread_pools']]}")
            ml = m.get("math_library") or {}
            print(f"  math library {ml.get('provider')} {ml.get('family')} {ml.get('version')} sha256 "
                  f"{ml.get('sha256') or ml.get('uuid')} offsets {ml.get('resolved_offsets')} "
                  f"other definers {ml.get('other_definers')} error {ml.get('error')}")
            code = 1 if args.require_canonical and not st["compatible"] else 0
        else:
            res = compare([_load(s) for s in args.benchmarks], [_load(s) for s in args.reference],
                          [_load(s) for s in args.manifests])
            path = d.write_text("platform_compatibility.json", json.dumps(res, indent=1, sort_keys=True, default=str))
            for v, g in res["versions"].items():
                print(f"{v}: canonical runs {g['canonical_runs']} on {g['canonical_cpu_models']}; identical "
                      f"{g['canonical_runs_identical']}; non-canonical {g['non_canonical_runs']}")
            for label, per in res["references"].items():
                for run, c in per.items():
                    print(f"  {run} vs {label}: {c['counts']} verdict changes {c['verdict_changes']}")
            for x in res["manifests_without_benchmark"]:
                print(f"  manifest {x['label']}: canonical {x['canonical']} mismatches {sorted(x['mismatches'])}")
            for p in res["problems"]:
                print("PROBLEM:", p)
            code = 0 if res["status"] == "PASS" else 1
        d.write_manifest({"command": " ".join(["stage5l_canonical_env.py", *(argv if argv is not None else sys.argv[1:])]),
                          "tool": TOOL_VERSION})
    print(f"wrote {path.parent}")
    return code


if __name__ == "__main__":
    sys.exit(main())
