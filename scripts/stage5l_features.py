#!/usr/bin/env python3
"""Stage 5L: canonical time-of-day feature derivation and cross-platform feature fixture (NON-PRODUCTION tool).

Everything here is SIMULATED on SYNTHETIC data. Nothing is real grid data or grid export.

Subcommands
  derive    Derives the canonical table INDEPENDENTLY of src/urjasetu/lab/time_features.py: the quarter wave
            sin(k*pi/48), k = 0..24, by two unrelated high-precision methods (stdlib ``decimal``, 80 digits):
              A. pi by Machin's formula, then the Taylor series of sin;
              B. half-angle recursion from the exact cos(pi/3) = 1/2 down to cos(pi/48), then angle addition.
            Both must agree to 1e-70; each value is rounded to the nearest binary64 (correctly rounded) and its
            distance to the rounding midpoint is reported, so the rounding is provably unambiguous. The full 96 x 6
            table follows by the documented symmetry. Writes canonical_table.json (hex bit patterns, SHA-256).
  fixture   The cross-platform feature fixture of THIS process: for every feature version, the table's bit patterns,
            dtype, shape, SHA-256, distinct values per column, symmetry and periodicity checks, the same SHA-256
            from N fresh interpreter processes (stability under repeated process execution), and the harmonic
            columns of a real forecast feature matrix (forecast.feature_rows) checked against the table. Also the
            Stage 5K environment fingerprint (CPU, OS, libm, numpy dispatch, BLAS), without host name or home path.
  compare   Compares two or more fixture directories bit for bit (v2 must be identical everywhere; v1 differences are
            reported per platform pair, as the known libm dependence).

Outputs go to NEW directories through the lab's safe writer: ``<--root or runs>/stage5l_features/<UTC>-<hex>/``.

Examples
  python scripts/stage5l_features.py derive
  python scripts/stage5l_features.py fixture --label mac-arm64
  python scripts/stage5l_features.py compare --dirs runs/stage5l_features/A runs/stage5l_features/B
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from decimal import Decimal, getcontext
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

TOOL_VERSION = "stage5l-features-1"
PREC = 80
COLUMNS = ("sin_h1", "sin_h2", "sin_h3", "cos_h1", "cos_h2", "cos_h3")


# ------------------------------------------------------------------------------------------------ derive

def _pi_machin() -> Decimal:
    def arctan_inv(x: int) -> Decimal:
        xd, s, n, sign = Decimal(x), Decimal(0), 1, 1
        t = 1 / xd
        while True:
            term = t / n
            if term < Decimal(10) ** -(PREC - 2):
                return s
            s += sign * term
            t /= xd * xd
            n += 2
            sign = -sign
    return 16 * arctan_inv(5) - 4 * arctan_inv(239)


def _sin_taylor(x: Decimal) -> Decimal:
    s, term, n = Decimal(0), x, 1
    while abs(term) > Decimal(10) ** -(PREC - 2):
        s += term
        term = -term * x * x / ((n + 1) * (n + 2))
        n += 2
    return s


def quarter_wave_high_precision() -> dict[str, Any]:
    """sin(k*pi/48), k = 0..24, by methods A and B; returns both, their agreement and the correctly rounded floats."""
    getcontext().prec = PREC
    pi = _pi_machin()
    a = [_sin_taylor(pi * k / 48) for k in range(25)]
    c = Decimal(1) / 2                                  # cos(pi/3), exact
    for _ in range(4):                                  # cos(pi/6), cos(pi/12), cos(pi/24), cos(pi/48)
        c = ((1 + c) / 2).sqrt()
    s1 = (1 - c * c).sqrt()
    b, cs = [Decimal(0), s1], [Decimal(1), c]
    for k in range(2, 25):
        b.append(b[k - 1] * c + cs[k - 1] * s1)
        cs.append(cs[k - 1] * c - b[k - 1] * s1)
    rows = []
    for k in range(25):
        fa, fb = float(a[k]), float(b[k])               # CPython's decimal -> binary64 conversion is correctly rounded
        if fa != fb:
            raise SystemExit(f"methods disagree on the rounded value of sin({k}*pi/48)")
        ulp = float(np.spacing(fa)) if fa else 0.0
        dist = float(abs(Fraction(a[k]) - Fraction(fa)) / Fraction(ulp)) if ulp else 0.0
        rows.append({"k": k, "hex": fa.hex(), "repr": repr(fa), "distance_to_value_ulp": dist,
                     "margin_to_rounding_midpoint_ulp": 0.5 - dist})
    agree = max(abs(x - y) for x, y in zip(a, b, strict=True))
    return {"method_a": "pi by Machin's formula; Taylor series of sin", "method_b": "half-angle recursion from "
            "cos(pi/3)=1/2 to cos(pi/48); angle addition", "precision_digits": PREC,
            "max_abs_difference_a_b": str(agree), "values": rows}


def full_table_from_quarter(q: list[float]) -> np.ndarray:
    """The documented symmetry (time_features.py), re-implemented here independently."""
    def s(m: int) -> float:
        m %= 96
        if m <= 24:
            return q[m]
        if m <= 48:
            return q[48 - m]
        if m <= 72:
            return -q[m - 48]
        return -q[96 - m]
    t = np.array([[s(h * b) for h in (1, 2, 3)] + [s(h * b + 24) for h in (1, 2, 3)] for b in range(96)],
                 dtype=np.float64)
    return t + 0.0                                      # -0.0 + 0.0 = +0.0 (S(48) is +0.0 already)


def table_sha256(t: np.ndarray) -> str:
    a = np.ascontiguousarray(t, dtype="<f8")
    return hashlib.sha256(f"float64-le|{a.shape[0]}x{a.shape[1]}|".encode() + a.tobytes(order="C")).hexdigest()


def hex_table(t: np.ndarray) -> list[list[str]]:
    return [[float(x).hex() for x in row] for row in t]


def derive() -> dict[str, Any]:
    hp = quarter_wave_high_precision()
    q = [float.fromhex(r["hex"]) for r in hp["values"]]
    t = full_table_from_quarter(q)
    return {"tool": TOOL_VERSION, "label": "canonical time-of-day harmonics, derived independently of the lab module",
            "version": "tod-harmonics-canonical-v2", "columns": list(COLUMNS), "quarter_wave": hp,
            "table_hex": hex_table(t), "sha256": table_sha256(t),
            "distinct_per_column": [int(np.unique(t[:, j]).size) for j in range(6)],
            "note": "deterministic binary64 APPROXIMATIONS of irrational numbers (exact only for 0, +-1/2, +-1)"}


# ------------------------------------------------------------------------------------------------ fixture

_CHILD = """
import hashlib, sys
sys.path.insert(0, {src!r})
import urjasetu.lab.time_features as tf
print(" ".join(tf.table_sha256(v) for v in tf.TIME_FEATURE_VERSIONS))
"""


def fixture(processes: int) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    import stage5k_platform_trace as k5

    import urjasetu.lab.time_features as tf
    from urjasetu.lab.config import ScenarioConfig
    from urjasetu.lab.forecast import HARMONIC_COLUMNS, feature_rows
    from urjasetu.lab.synth import make_world

    rec: dict[str, Any] = {"tool": TOOL_VERSION, "label": "SIMULATED diagnostic; synthetic data", "versions": {}}
    arrays: dict[str, np.ndarray] = {}
    ind = derive()
    child = [subprocess.run([sys.executable, "-I", "-c", _CHILD.format(src=str(ROOT / "src"))], capture_output=True,
                            text=True, check=True).stdout.split() for _ in range(processes)]
    cfg = ScenarioConfig(name="stage5l_fixture", seed=4242, season_days=3, history_days=150,
                         fleet={"n_transformers": 2, "homes_per_transformer": 10})
    world = make_world(cfg)
    days = np.arange(28, 40)
    for i, v in enumerate(tf.TIME_FEATURE_VERSIONS):
        t = tf.table(v)
        X = feature_rows(world.dt_underlying_kw, world.temp_fc, world.weekend, days, harmonic_features=v)
        tiled = np.tile(t, (len(X) // 96, 1))
        arrays[f"{v}/table"] = np.array(t)
        rec["versions"][v] = {
            "dtype": t.dtype.str, "shape": list(t.shape), "c_contiguous": bool(t.flags.c_contiguous),
            "read_only": not t.flags.writeable, "sha256": tf.table_sha256(v), "table_hex": hex_table(t),
            "distinct_per_column": [int(np.unique(t[:, j]).size) for j in range(6)],
            "canonical_problems": tf.canonical_problems(np.array(t)),
            "equals_independent_derivation": bool(np.array_equal(t, np.array(
                [[float.fromhex(x) for x in r] for r in ind["table_hex"]]))),
            "sha256_fresh_processes": [c[i] for c in child],
            "stable_across_processes": all(c[i] == tf.table_sha256(v) for c in child),
            "feature_matrix": {"dtype": X.dtype.str, "shape": list(X.shape),
                               "harmonic_columns_equal_table": bool(np.array_equal(
                                   X[:, HARMONIC_COLUMNS].view(np.uint64), tiled.view(np.uint64))),
                               "sha256_harmonic_columns": hashlib.sha256(
                                   np.ascontiguousarray(X[:, HARMONIC_COLUMNS], dtype="<f8").tobytes()).hexdigest(),
                               "sha256_other_columns": hashlib.sha256(np.ascontiguousarray(
                                   np.delete(X, np.r_[HARMONIC_COLUMNS], axis=1), dtype="<f8").tobytes()).hexdigest()},
        }
    rec["independent_derivation_sha256"] = ind["sha256"]
    rec["fingerprint"] = k5.fingerprint()
    return rec, arrays


# ------------------------------------------------------------------------------------------------ compare

def _ulp(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    def ordered(x: np.ndarray) -> np.ndarray:
        i = np.ascontiguousarray(x, dtype=np.float64).view(np.int64).astype(object)
        return np.where(i < 0, -(i & 0x7FFFFFFFFFFFFFFF), i)
    return np.asarray(np.abs(ordered(a) - ordered(b)), dtype=np.float64)


def _platform(fp: dict[str, Any]) -> str:
    cpu = fp.get("cpu", {})
    name = cpu.get("machdep.cpu.brand_string") or cpu.get("cpuinfo.model name") or cpu.get("cpuinfo.CPU part") or "?"
    return f"{fp['uname']['system']} {fp['uname']['machine']} ({name}; libc {'/'.join(fp.get('libc') or []) or '-'})"


def compare(dirs: list[Path]) -> dict[str, Any]:
    """``dirs``: fixture output directories, or flattened evidence-archive prefixes (``.../external__<UTC>-<hex>__``)."""
    from stage5k_platform_trace import _member

    loaded = []
    for d in dirs:
        rec = json.loads(_member(d, "fixture.json").read_text())
        with np.load(_member(d, "fixture.npz")) as z:
            arrays = {k: z[k] for k in z.files}
        loaded.append((d, rec, arrays))
    out: dict[str, Any] = {"tool": TOOL_VERSION, "label": "SIMULATED diagnostic; synthetic data",
                           "platforms": [{"dir": d.name, "platform": _platform(r["fingerprint"]),
                                          "label": r.get("run_label", "")} for d, r, _ in loaded], "versions": {}}
    for v in loaded[0][1]["versions"]:
        ref = loaded[0][2][f"{v}/table"]
        rows = []
        for d, r, a in loaded[1:]:
            t = a[f"{v}/table"]
            neq = t.view(np.uint64) != ref.view(np.uint64)
            rows.append({"a": loaded[0][0].name, "b": d.name, "dtype_equal": t.dtype == ref.dtype,
                         "shape_equal": t.shape == ref.shape, "bitwise_differing": int(neq.sum()),
                         "max_ulp": float(_ulp(t, ref).max()), "sha256_equal":
                         r["versions"][v]["sha256"] == loaded[0][1]["versions"][v]["sha256"]})
        recs = [r["versions"][v] for _, r, _ in loaded]
        out["versions"][v] = {
            "identical_everywhere": all(x["bitwise_differing"] == 0 and x["dtype_equal"] and x["shape_equal"]
                                        for x in rows),
            "pairs": rows, "sha256": sorted({x["sha256"] for x in recs}),
            "distinct_per_column": [x["distinct_per_column"] for x in recs],
            "canonical_problems_empty": [not x["canonical_problems"] for x in recs],
            "stable_across_processes": [x["stable_across_processes"] for x in recs],
            "feature_matrix_harmonics_equal_table": [x["feature_matrix"]["harmonic_columns_equal_table"] for x in recs],
            "sha256_harmonic_columns": sorted({x["feature_matrix"]["sha256_harmonic_columns"] for x in recs}),
        }
    # Required of the canonical version on every platform (the historical version's differences are only reported).
    import urjasetu.lab.time_features as tf

    v2 = out["versions"].get(tf.CANONICAL_V2, {})
    failures = [k for k, ok in (
        ("present", bool(v2)), ("identical everywhere", v2.get("identical_everywhere")),
        ("one sha256", v2.get("sha256") == [tf.CANONICAL_V2_SHA256]),
        ("mathematical distinct counts", all(c == list(tf.EXPECTED_DISTINCT) for c in v2.get("distinct_per_column", []))),
        ("no canonical problems", all(v2.get("canonical_problems_empty", [False]))),
        ("stable across processes", all(v2.get("stable_across_processes", [False]))),
        ("model input carries the table", all(v2.get("feature_matrix_harmonics_equal_table", [False]))),
        ("one harmonic-column hash", len(v2.get("sha256_harmonic_columns", [])) == 1)) if not ok]
    out["canonical_v2_requirements_failed"] = failures
    out["status"] = "PASS" if not failures else "FAIL"
    return out


# ------------------------------------------------------------------------------------------------ main

def main(argv: list[str] | None = None) -> int:
    from stage5k_platform_trace import _npz_bytes, public_json

    from urjasetu.lab.safe_io import new_output_dir

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["derive", "fixture", "compare"])
    ap.add_argument("--processes", type=int, default=3, help="fixture: fresh interpreters that recompute the hashes")
    ap.add_argument("--dirs", type=Path, nargs="+", help="compare: fixture directories (the first is the reference)")
    ap.add_argument("--root", type=Path, default=None, help="output root (default runs/)")
    ap.add_argument("--label", default="", help="free-text label recorded in the output (e.g. a CI job name)")
    args = ap.parse_args(argv)
    code = 0
    with new_output_dir("stage5l_features", root=args.root) as d:
        if args.command == "derive":
            res = derive()
            path = d.write_text("canonical_table.json", json.dumps(res, indent=1, sort_keys=True))
            print(f"sha256 {res['sha256']}  distinct {res['distinct_per_column']}  "
                  f"methods agree to {res['quarter_wave']['max_abs_difference_a_b']}")
        elif args.command == "fixture":
            rec, arrays = fixture(args.processes)
            rec["run_label"] = args.label
            d.write_bytes("fixture.npz", _npz_bytes(arrays))  # built in memory, published by the safe writer
            path = d.write_text("fixture.json", public_json(rec))
            for v, r in rec["versions"].items():
                print(f"{v:28s} sha256 {r['sha256'][:16]}  distinct {r['distinct_per_column']}  "
                      f"problems {len(r['canonical_problems'])}  equals derivation {r['equals_independent_derivation']}  "
                      f"stable {r['stable_across_processes']}  matrix {r['feature_matrix']['harmonic_columns_equal_table']}")
        else:
            if not args.dirs or len(args.dirs) < 2:
                raise SystemExit("compare needs --dirs A B [C ...]")
            res = compare(args.dirs)
            path = d.write_text("feature_comparison.json", public_json(res))
            for v, r in res["versions"].items():
                print(f"{v:28s} identical everywhere: {r['identical_everywhere']}  sha256 {r['sha256']}")
                for x in r["pairs"]:
                    print(f"    {x['a']} vs {x['b']}: {x['bitwise_differing']} of 576 differ (max {x['max_ulp']:g} ULP)")
            print(f"canonical v2 requirements: {res['status']} {res['canonical_v2_requirements_failed']}")
            code = 0 if res["status"] == "PASS" else 1
        d.write_manifest({"command": " ".join(["stage5l_features.py", *(argv if argv is not None else sys.argv[1:])])})
    print(f"wrote {path.parent}")
    return code


if __name__ == "__main__":
    sys.exit(main())
