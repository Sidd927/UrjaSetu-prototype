"""Tier-1 canonical regression of a benchmark-v2 file against the archived canonical reference (Stage 5L).

The canonical benchmark (``benchmark-v2-canonical-harmonics``) is the 21-preset x 10-burned-seed design run with the
canonical time-of-day features (``tod-harmonics-canonical-v2``) in the canonical execution profile
(src/urjasetu/lab/canonical_env.py; ``urjasetu-canonical-linux-amd64-2`` since Stage 5M, which refines the Stage 5L
``-1`` by pinning the mathematical library and changes nothing else). Within that profile the benchmark is
exactly repeatable, so this check is STRICT: every value of every row (unrounded validation residuals included), every
statistic, verdict count and uncertainty block must be equal, with zero tolerance. It never touches the historical
benchmark-v1 reference (docs/results/benchmark.json, scripts/check_legacy_regression.py), which stays the immutable
reference-Mac record.

Checks, in order:
  1. the reference file is the archived one (SHA-256 pinned below);
  2. the candidate is well-formed JSON (no NaN/Infinity, no duplicate keys; the legacy checker's strict loader);
  3. the candidate is the same benchmark version, with the canonical feature table (its SHA-256), and the same design
     (base seed, seeds per preset, presets, each preset's seed list) - otherwise it is REFUSED (exit 2);
  4. the candidate's execution profile, RE-EVALUATED from the environment manifest recorded in its provenance against
     the current profile (never taken from its own claim). Canonical: STRICT. Not canonical (another OS, CPU
     dispatch, BLAS kernel, thread count, library build...): Tier 3, REPORT-ONLY - every difference is still counted
     and recorded, and the exit status is 0 unless ``--require-canonical``;
  5. the code fingerprints (physics, orchestration, measurement) against the reference's: recorded. A STRICT
     difference with changed fingerprints is a regression caused by a code change and still fails: re-baselining is
     a reviewed decision, never automatic.
  6. (Stage 5M) the reference's own profile: re-derived from ITS manifest under the profile it was recorded in (the
     archived reference is a ``-1`` run; it is never relabelled ``-2``). It must be canonical there, and the current
     profile must be that profile or declare it as the one it refines; otherwise the comparison fails (exit 1).

Exit status: 1 if the reference changed, the candidate is malformed, or (STRICT) any value differs, or
(--require-canonical) the candidate is not canonical; 2 if refused (step 3); otherwise 0. Writes its report into a NEW
directory runs/regression_canonical/<UTC>-<hex>/ via the safe writer. SIMULATED, synthetic data only.

Run:  .venv/bin/python scripts/check_canonical_regression.py runs/benchmarks/<dir>/benchmark.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import runpy
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

# The archived canonical reference: the slot-a benchmark of GitHub run 48550246147 (Stage 5L checkpoint C), identical
# in content to the two other canonical runs of that version (AMD EPYC 7763 and 9V45). Archived and protected.
REFERENCE: Path | None = ROOT / "evidence/stage4-ws01-ws02/stage5l-canonical-benchmark/20261210T153730Z-cb706b68" / "external__20261210T130521Z-66208a16__benchmark.json"
REFERENCE_SHA256: str | None = "d4a26d7402b5302704cff6ec8d003f4a475d360e32cd707ea1630d73b9cd27ae"
BENCHMARK_VERSION = "benchmark-v2-canonical-harmonics"
FEATURES = "tod-harmonics-canonical-v2"
EXCLUDED = {"provenance": "run metadata (timestamps, environment, fingerprints); recorded, compared separately",
            "note": "free-text label"}
DESIGN = ("base_seed", "seeds_per_preset")
FPS = ("physics_fp", "orchestration_fp", "measurement_fp")
MAX_LISTED = 50


def _diff(a: Any, b: Any, path: str, out: list[dict[str, Any]], counter: list[int]) -> None:
    """Every leaf difference between two parsed JSON values (type, key set or value), with its path."""
    counter[0] += 1
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append({"path": f"{path}/{k}", "reference": a.get(k, "<absent>"), "candidate": b.get(k, "<absent>")})
            else:
                _diff(a[k], b[k], f"{path}/{k}", out, counter)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append({"path": path, "reference": f"list of {len(a)}", "candidate": f"list of {len(b)}"})
        for i, (x, y) in enumerate(zip(a, b, strict=False)):
            _diff(x, y, f"{path}[{i}]", out, counter)
    elif type(a) is not type(b) or a != b:  # no NaN can reach here: the strict loader refuses NaN/Infinity tokens
        out.append({"path": path, "reference": a, "candidate": b})


def compare(ref: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    diffs: list[dict[str, Any]] = []
    counter = [0]
    _diff({k: v for k, v in ref.items() if k not in EXCLUDED}, {k: v for k, v in cand.items() if k not in EXCLUDED},
          "", diffs, counter)
    by_key: dict[str, int] = {}
    for d in diffs:
        leaf = d["path"].rsplit("/", 1)[-1].split("[")[0]
        by_key[leaf] = by_key.get(leaf, 0) + 1
    pairs_differing = sorted({"/".join(d["path"].split("/")[2:3]) + "#" + d["path"].split("/rows[")[1].split("]")[0]
                              for d in diffs if "/rows[" in d["path"]})
    return {"values_checked": counter[0], "differences": len(diffs), "first_differences": diffs[:MAX_LISTED],
            "differences_by_key": dict(sorted(by_key.items(), key=lambda kv: -kv[1])[:40]),
            "rows_differing": len(pairs_differing), "rows_differing_examples": pairs_differing[:20],
            "exact": not diffs}


def refusal(ref: dict[str, Any], cand: dict[str, Any]) -> list[str]:
    from urjasetu.lab.time_features import CANONICAL_V2_SHA256

    rp, cp = ref.get("provenance", {}), cand.get("provenance", {})
    out = []
    if cp.get("benchmark_version") != BENCHMARK_VERSION:
        out.append(f"benchmark_version {cp.get('benchmark_version')!r} is not {BENCHMARK_VERSION!r}")
    if cp.get("forecast_harmonic_features") != FEATURES or cp.get("forecast_harmonic_features_sha256") != CANONICAL_V2_SHA256:
        out.append(f"time-of-day features {cp.get('forecast_harmonic_features')!r} "
                   f"({cp.get('forecast_harmonic_features_sha256')}) are not {FEATURES!r} ({CANONICAL_V2_SHA256})")
    if rp.get("benchmark_version") != BENCHMARK_VERSION:
        out.append(f"the reference itself is {rp.get('benchmark_version')!r}")
    for k in DESIGN:
        if ref.get(k) != cand.get(k):
            out.append(f"design: {k} {cand.get(k)!r} != {ref.get(k)!r}")
    if sorted(ref.get("presets", {})) != sorted(cand.get("presets", {})):
        out.append("design: preset set differs")
    else:
        out += [f"design: {p} seeds differ" for p in ref["presets"]
                if ref["presets"][p].get("seeds") != cand["presets"][p].get("seeds")]
    return out


def main(argv: list[str] | None = None) -> int:
    from urjasetu.lab.canonical_env import CANONICAL_PROFILE, PROFILES, profile_status
    from urjasetu.lab.safe_io import new_output_dir

    legacy = runpy.run_path(str(ROOT / "scripts" / "check_legacy_regression.py"), run_name="canonical_regression")
    load_strict, malformed = legacy["load_strict"], legacy["MalformedInput"]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("candidate")
    ap.add_argument("--reference", type=Path, default=REFERENCE)
    ap.add_argument("--reference-sha256", default=REFERENCE_SHA256)
    ap.add_argument("--require-canonical", action="store_true", help="fail (exit 1) if the candidate is not canonical")
    args = ap.parse_args(argv)
    if args.reference is None or args.reference_sha256 is None:
        ap.error("no archived canonical reference is pinned yet: give --reference and --reference-sha256")
    ref_bytes = args.reference.read_bytes()
    ref_sha = hashlib.sha256(ref_bytes).hexdigest()
    ref = load_strict(ref_bytes)
    res: dict[str, Any] = {"reference": str(args.reference), "reference_sha256": ref_sha,
                           "reference_sha256_expected": args.reference_sha256,
                           "reference_unchanged": ref_sha == args.reference_sha256, "candidate": args.candidate,
                           "excluded": EXCLUDED, "tolerance": {"absolute": 0.0, "relative": 0.0},
                           "label": "SIMULATED benchmarks on synthetic data"}
    try:
        cand_bytes = Path(args.candidate).read_bytes()
        res["candidate_sha256"] = hashlib.sha256(cand_bytes).hexdigest()
        cand = load_strict(cand_bytes)
    except (OSError, malformed) as e:
        print(f"MALFORMED: {e}")
        return 1
    refused = refusal(ref, cand)
    if refused:
        print("REFUSED (not a comparable canonical benchmark):")
        for r in refused:
            print("  " + r)
        return 2
    man = cand.get("provenance", {}).get("numerical_environment")
    status = profile_status(man) if man else {"compatible": False, "mismatches": {"manifest": "absent"}}
    strict = bool(status["compatible"])
    res.update(compare(ref, cand))
    rv = ref.get("provenance", {}).get("invocation", {}).get("versions", {})
    cv = cand.get("provenance", {}).get("invocation", {}).get("versions", {})
    res.update({
        "mode": "STRICT (Tier 1, canonical)" if strict else "REPORT-ONLY (Tier 3, not the canonical profile)",
        "profile": CANONICAL_PROFILE["id"], "candidate_profile_status": status,
        "candidate_recorded_profile_status": cand.get("provenance", {}).get("numerical_profile"),
        "fingerprints": {"reference": {k: rv.get(k) for k in FPS}, "candidate": {k: cv.get(k) for k in FPS}},
    })
    res["code_changed"] = res["fingerprints"]["reference"] != res["fingerprints"]["candidate"]
    ref_prov = ref.get("provenance", {})
    ref_profile = (ref_prov.get("numerical_profile") or {}).get("profile")
    ref_status = (profile_status(ref_prov["numerical_environment"], PROFILES[ref_profile])
                  if ref_profile in PROFILES and ref_prov.get("numerical_environment") else None)
    lineage_ok = ref_profile in (CANONICAL_PROFILE["id"], CANONICAL_PROFILE.get("refines"))
    res["reference_profile"] = {
        "recorded": ref_profile, "canonical_under_recorded_profile": bool(ref_status and ref_status["compatible"]),
        "execution_profile_sha256": (ref_status or {}).get("execution_profile_sha256"),
        "current_profile": CANONICAL_PROFILE["id"], "current_profile_refines": CANONICAL_PROFILE.get("refines"),
        "comparable": bool(ref_status and ref_status["compatible"]) and lineage_ok}
    with new_output_dir("regression_canonical") as d:
        out = d.write_text("canonical_regression.json", json.dumps(res, indent=1, sort_keys=True, default=str))
        d.write_manifest()
    print(json.dumps({k: res[k] for k in ("mode", "exact", "values_checked", "differences", "rows_differing",
                                          "code_changed", "reference_unchanged", "reference_profile")}, indent=1))
    if not strict:
        print(f"NOT CANONICAL: {sorted(status['mismatches'])}")
    for k, n in list(res["differences_by_key"].items())[:10]:
        print(f"{'VALUE' if strict else 'VALUE (report-only)'}: {k} differs in {n} places")
    print(f"wrote {out}")
    if not res["reference_unchanged"]:
        return 1
    if not res["reference_profile"]["comparable"]:
        print(f"REFERENCE PROFILE NOT COMPARABLE: {json.dumps(res['reference_profile'])}")
        return 1
    if not strict:
        return 1 if args.require_canonical else 0
    return 0 if res["exact"] else 1


if __name__ == "__main__":
    sys.exit(main())
