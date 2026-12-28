#!/usr/bin/env python3
"""Stage 5K: cross-platform numerical divergence tracer (NON-PRODUCTION diagnostic tool).

Everything here is SIMULATED on SYNTHETIC data. Nothing is real grid data or grid export.

The tool is read-only with respect to the lab. It imports the production modules and calls them unchanged, in the
production order (``make_world`` -> forecast -> ``simulate(baseline)`` -> ``simulate(urjasetu)`` -> measurement). The
only instrumentation is a set of thin wrappers, installed for the duration of one forecast call, that RECORD the
feature matrices and fitted models ``forecast._run_forecast`` builds. They return exactly what the production
functions return, and the first forecast of every forecast configuration is checked to be bit-identical to the plain
production forecast.

Subcommands
  fingerprint  the numerical environment: CPU, OS, Python, numpy/scipy/sklearn builds and SIMD dispatch, BLAS/LAPACK
               and OpenMP thread pools, numerical environment variables, SHA-256 of the compiled extensions
  kernels      deterministic probes: the synth RNG streams, RNG distributions, the transcendental functions the lab
               uses, reductions, BLAS (the synth and engine one-hot products), LAPACK (the ridge solve), quantiles
  trace        stage-by-stage SHA-256 hashes for (preset, seed) pairs: world -> forecast (feature matrices, targets,
               ridge parameters, every HistGradientBoosting tree, per-model predictions, evaluation, selection) ->
               baseline and UrjaSetu runs (arrays, plans, outcomes) -> benchmark rows (published and unrounded). The
               season forecasts are exported exactly (float64). ``--forecast-from DIR`` replays another trace's frozen
               forecasts through this platform's engine (the forecast stage is skipped). ``--reference DIR`` dumps the
               first differing GBM tree, feature-matrix day and world array so the difference can be localised.
  compare      compares two output directories (kernels and/or traces) stage by stage: equality, first differing
               element, absolute/relative/ULP error statistics; writes comparison.json

Every output goes to a NEW directory written through the lab's safe writer (no overwrite; protected paths refused):
``runs/stage5k_diagnostics/<UTC>-<hex>/`` by default, or ``<--root>/stage5k_diagnostics/<UTC>-<hex>/``.

Examples
  python scripts/stage5k_platform_trace.py fingerprint
  python scripts/stage5k_platform_trace.py kernels
  python scripts/stage5k_platform_trace.py trace --pairs subset-a
  python scripts/stage5k_platform_trace.py trace --pairs all --forecast-from <trace dir>
  python scripts/stage5k_platform_trace.py compare --a <reference dir> --b <candidate dir>
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import glob
import gzip
import hashlib
import io
import json
import math
import os
import platform
import re
import subprocess
import sys
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

TOOL_VERSION = "stage5k-trace-3"
BURNED_SEEDS = tuple(range(20261121, 20261131))
# Predeclared subset (Stage 5K §5): one preset per distinct forecast configuration, every burned seed. Together they
# cover all 30 distinct forecast computations of the 21-preset x 10-seed benchmark (19 presets share one forecast
# configuration). Chosen by forecast configuration only, before any result was seen.
SUBSET_A_PRESETS = ("normal", "asset_protection_policy", "stress_forecast_error")
# Lighter predeclared subset for metered runners (macOS, arm64): the most common forecast configuration, every seed.
SUBSET_N_PRESETS = ("normal",)
NUMERIC_ENV_PREFIXES = ("OMP_", "OPENBLAS_", "MKL_", "VECLIB_", "NPY_", "KMP_", "GOMP_", "ACCELERATE_", "BLIS_",
                        "NUMBA_", "PYTHONHASHSEED", "LOKY_", "SKLEARN_", "ARCHFLAGS", "MACOSX_")
DUMP_BUDGET_BYTES = 4_000_000


# ------------------------------------------------------------------------------------------------ hashing helpers

def ah(a: Any, n: int = 24) -> str:
    """SHA-256 of an array's dtype, shape and C-order bytes (a dtype or shape change is a difference)."""
    a = np.asarray(a)
    h = hashlib.sha256(f"{a.dtype.str}|{a.shape}|".encode())
    h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()[:n]


def _plain(o: Any) -> Any:
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        return dataclasses.asdict(o)
    if isinstance(o, tuple | set):
        return list(o)
    raise TypeError(f"not JSON-serialisable: {type(o)}")


def canon(obj: Any) -> str:
    """Canonical JSON. Python's float repr is the shortest exact round-trip, so floats are compared exactly."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=_plain)


def jh(obj: Any, n: int = 24) -> str:
    return hashlib.sha256(canon(obj).encode()).hexdigest()[:n]


def arr_rec(a: Any, slices: bool = False) -> dict[str, Any]:
    a = np.asarray(a)
    rec: dict[str, Any] = {"dtype": a.dtype.str, "shape": list(a.shape), "sha": ah(a)}
    if slices and a.ndim >= 1 and a.shape[0] > 1:
        rec["slices"] = [ah(a[i], 8) for i in range(a.shape[0])]
    return rec


def ulp_distance(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Number of representable float64 values between a and b (0 = identical bits; +0.0 vs -0.0 = 0)."""
    def ordered(x: np.ndarray) -> np.ndarray:
        i = np.ascontiguousarray(x, dtype=np.float64).view(np.int64).astype(object)
        return np.where(i < 0, -(i & 0x7FFFFFFFFFFFFFFF), i)
    d = np.abs(ordered(a) - ordered(b))
    return np.asarray(d, dtype=np.float64)


def diff_stats(a: Any, b: Any, rel_floor: float = 1e-9) -> dict[str, Any]:
    """Exact comparison of two numeric arrays of the same shape. Relative error uses max(|a|, |b|) and excludes
    elements where both are below ``rel_floor`` (counted separately)."""
    a = np.asarray(a)
    b = np.asarray(b)
    if a.shape != b.shape:
        return {"comparable": False, "shape_a": list(a.shape), "shape_b": list(b.shape)}
    out: dict[str, Any] = {"comparable": True, "n": int(a.size), "dtype_a": a.dtype.str, "dtype_b": b.dtype.str}
    if a.dtype.kind in "biu" or b.dtype.kind in "biu" or a.dtype.kind == "?" or b.dtype.kind == "?":
        neq = a != b
        out.update({"kind": "categorical", "n_diff": int(neq.sum())})
        if neq.any():
            idx = np.unravel_index(int(np.flatnonzero(neq.ravel())[0]), a.shape)
            out["first_diff_index"] = [int(i) for i in idx]
            out["first_diff_values"] = [a[idx].item(), b[idx].item()]
            if a.dtype.kind in "iu" and b.dtype.kind in "iu":
                out["max_abs"] = float(np.max(np.abs(a.astype(np.int64) - b.astype(np.int64))))
        return out
    af, bf = a.astype(np.float64), b.astype(np.float64)
    same = (af == bf) | (np.isnan(af) & np.isnan(bf))
    bits_same = np.ascontiguousarray(af).view(np.int64) == np.ascontiguousarray(bf).view(np.int64)
    neq = ~same
    out.update({"kind": "continuous", "n_diff": int(neq.sum()), "n_bitwise_diff": int((~bits_same).sum()),
                "frac_diff": float(neq.mean()) if a.size else 0.0})
    if not neq.any():
        return out
    idx = np.unravel_index(int(np.flatnonzero(neq.ravel())[0]), a.shape)
    out["first_diff_index"] = [int(i) for i in idx]
    out["first_diff_values"] = [float(af[idx]), float(bf[idx])]
    out["first_diff_hex"] = [float(af[idx]).hex(), float(bf[idx]).hex()]
    d = np.abs(af - bf)
    dd = d[neq]
    finite = np.isfinite(dd)
    dd = dd[finite]
    q = np.quantile(dd, [0.5, 0.95, 0.99]) if dd.size else [math.nan] * 3
    out.update({"max_abs": float(dd.max()) if dd.size else math.nan, "mean_abs_all": float(np.mean(d[np.isfinite(d)])),
                "mean_abs_differing": float(dd.mean()) if dd.size else math.nan,
                "median_abs_differing": float(q[0]), "p95_abs_differing": float(q[1]), "p99_abs_differing": float(q[2])})
    qa = np.quantile(d[np.isfinite(d)], [0.5, 0.95, 0.99])
    out.update({"median_abs_all": float(qa[0]), "p95_abs_all": float(qa[1]), "p99_abs_all": float(qa[2])})
    den = np.maximum(np.abs(af), np.abs(bf))
    ok = neq & (den >= rel_floor) & np.isfinite(den)
    out["rel_excluded_near_zero"] = int((neq & (den < rel_floor)).sum())
    if ok.any():
        rel = d[ok] / den[ok]
        rq = np.quantile(rel, [0.5, 0.95, 0.99])
        out.update({"max_rel": float(rel.max()), "median_rel_differing": float(rq[0]), "p95_rel_differing": float(rq[1]),
                    "p99_rel_differing": float(rq[2])})
    sel = np.flatnonzero(neq.ravel())[:200_000]
    ul = ulp_distance(af.ravel()[sel], bf.ravel()[sel])
    out.update({"max_ulp": float(ul.max()), "median_ulp_differing": float(np.median(ul)),
                "n_ulp_le_1": int((ul <= 1).sum()), "n_ulp_le_4": int((ul <= 4).sum()), "ulp_sampled": int(sel.size)})
    return out


# ------------------------------------------------------------------------------------------------ fingerprint

def _run(cmd: list[str]) -> str | None:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _cpu_info() -> dict[str, Any]:
    info: dict[str, Any] = {"os_cpu_count": os.cpu_count()}
    if hasattr(os, "sched_getaffinity"):
        info["affinity_cpus"] = len(os.sched_getaffinity(0))
    if sys.platform == "darwin":
        for k in ("machdep.cpu.brand_string", "hw.model", "hw.physicalcpu", "hw.logicalcpu", "hw.perflevel0.physicalcpu",
                  "hw.perflevel1.physicalcpu", "kern.osproductversion", "kern.osversion", "sysctl.proc_translated"):
            info[k] = _run(["sysctl", "-n", k])
        feats = _run(["sysctl", "hw.optional"])
        info["hw.optional"] = sorted(line for line in (feats or "").splitlines() if line.endswith(": 1"))
    else:
        try:
            text = Path("/proc/cpuinfo").read_text()
        except OSError:
            text = ""
        first = text.split("\n\n")[0]
        for line in first.splitlines():
            if ":" in line:
                k, v = (s.strip() for s in line.split(":", 1))
                if k in ("vendor_id", "model name", "cpu family", "model", "stepping", "microcode", "cache size",
                         "siblings", "cpu cores", "CPU implementer", "CPU architecture", "CPU variant", "CPU part",
                         "CPU revision"):
                    info[f"cpuinfo.{k}"] = v
                if k in ("flags", "Features"):
                    info[f"cpuinfo.{k}"] = sorted(v.split())
        info["lscpu"] = _run(["lscpu"])
        with contextlib.suppress(OSError):
            info["os_release"] = Path("/etc/os-release").read_text()
    return info


def _file_sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _binaries() -> dict[str, str]:
    """SHA-256 of the compiled numerical code actually installed. Identical version strings need not mean identical
    machine code (different targets, compilers, vendored BLAS)."""
    import numpy
    import scipy
    import sklearn

    out: dict[str, str] = {}
    roots = {"numpy": Path(numpy.__file__).parent, "sklearn": Path(sklearn.__file__).parent,
             "scipy": Path(scipy.__file__).parent}
    pats = {
        "numpy": ["_core/_multiarray_umath*", "linalg/_umath_linalg*", "random/_pcg64*", "random/_generator*",
                  "random/bit_generator*", "random/_common*", "random/_bounded_integers*"],
        "sklearn": ["ensemble/_hist_gradient_boosting/*.so", "ensemble/_hist_gradient_boosting/*.pyd",
                    "_loss/_loss*", "utils/_openmp_helpers*"],
        "scipy": ["linalg/_flapack*", "linalg/_fblas*"],
    }
    for pkg, plist in pats.items():
        for p in plist:
            for f in sorted(glob.glob(str(roots[pkg] / p))):
                if not f.endswith((".py", ".pyi", ".pxd", ".pyx")):
                    out[f"{pkg}/{Path(f).relative_to(roots[pkg])}"] = _file_sha(f)
    site = roots["numpy"].parent  # vendored shared libraries (OpenBLAS, libgfortran, libgomp, libomp)
    for d in (site / "numpy.libs", site / "scipy.libs", site / "scikit_learn.libs", roots["numpy"] / ".dylibs",
              roots["scipy"] / ".dylibs", roots["sklearn"] / ".dylibs"):
        if d.is_dir():
            for f in sorted(d.iterdir()):
                if f.is_file():
                    out[f"{d.relative_to(site)}/{f.name}"] = _file_sha(str(f))
    return out


def fingerprint() -> dict[str, Any]:
    from importlib.metadata import distributions

    import numpy
    import scipy
    import sklearn
    import threadpoolctl
    from numpy._core._multiarray_umath import __cpu_baseline__, __cpu_dispatch__, __cpu_features__
    from sklearn.utils._openmp_helpers import _openmp_effective_n_threads, _openmp_parallelism_enabled

    from urjasetu.lab.provenance import FINGERPRINTS, reference_platform_status
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.suppress(Exception):
        numpy.show_runtime()
    np_cfg: Any
    try:
        np_cfg = numpy.show_config(mode="dicts")
    except Exception as e:  # pragma: no cover
        np_cfg = f"unavailable: {e}"
    sp_cfg: Any
    try:
        sp_cfg = scipy.show_config(mode="dicts")
    except Exception as e:  # pragma: no cover
        sp_cfg = f"unavailable: {e}"
    dists = sorted(f"{d.metadata['Name']}=={d.version}" for d in distributions())
    return {
        "tool": TOOL_VERSION, "label": "SIMULATED diagnostic; synthetic data",
        # the host name is deliberately left out (privacy); it plays no part in any numerical result
        "uname": {k: v for k, v in platform.uname()._asdict().items() if k != "node"},
        "platform": platform.platform(), "libc": list(platform.libc_ver()),
        "mac_ver": platform.mac_ver()[0],
        "python": {"version": sys.version, "implementation": platform.python_implementation(),
                   "compiler": platform.python_compiler(), "build": list(platform.python_build())},
        "float_info": repr(sys.float_info), "byteorder": sys.byteorder,
        "cpu": _cpu_info(),
        "numpy": {"version": numpy.__version__, "cpu_baseline": list(__cpu_baseline__),
                  "cpu_dispatch": list(__cpu_dispatch__),
                  "cpu_features_available": sorted(k for k, v in __cpu_features__.items() if v),
                  "show_config": np_cfg, "show_runtime": buf.getvalue()},
        "scipy": {"version": scipy.__version__, "show_config": sp_cfg},
        "sklearn": {"version": sklearn.__version__, "openmp_enabled": bool(_openmp_parallelism_enabled()),
                    "openmp_effective_n_threads": int(_openmp_effective_n_threads())},
        "threadpoolctl": {"version": threadpoolctl.__version__, "info": threadpoolctl.threadpool_info()},
        "numeric_env": {k: v for k, v in sorted(os.environ.items()) if k.startswith(NUMERIC_ENV_PREFIXES)},
        "binaries_sha256": _binaries(),
        "distributions": dists, "distributions_sha256": hashlib.sha256("\n".join(dists).encode()).hexdigest(),
        "lab_fingerprints": FINGERPRINTS, "reference_platform": reference_platform_status(),
        "git_head": _run(["git", "-C", str(ROOT), "rev-parse", "HEAD"]),
        "git_status_porcelain": _run(["git", "-C", str(ROOT), "status", "--porcelain=v1"]),
    }


# ------------------------------------------------------------------------------------------------ kernels

_HOME = str(Path.home())
_NODE = platform.node()
_USERS_RE = re.compile(r"/Users/[^/\s\"']+")


def _public_text(s: str) -> str:
    """Privacy (Stage 5K): no output carries a home-directory path, a user name inside a /Users path or this host's
    name. Applied to every JSON/text output of the Stage 5K tools (including text copied from older fixtures)."""
    if _HOME not in ("", "/", "/root"):
        s = s.replace(_HOME, "~")
    s = _USERS_RE.sub("~", s)
    for n in sorted({_NODE, _NODE.split(".")[0]}, key=len, reverse=True):
        if len(n) >= 8 and n.lower() != "localhost":
            s = s.replace(n, "<host>")
    return s


def _public(o: Any) -> Any:
    if isinstance(o, str):
        return _public_text(o)
    if isinstance(o, dict):
        return {(_public_text(k) if isinstance(k, str) else k): _public(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_public(v) for v in o]
    return o


def public_json(o: Any) -> str:
    return _public_text(json.dumps(_public(o), indent=1, sort_keys=True, default=str))


def _no_node(u: Any) -> Any:
    """A uname record without the host name (older fixtures recorded it; it is never copied into new outputs)."""
    return {k: v for k, v in u.items() if k != "node"} if isinstance(u, dict) else u


def kernels() -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """Deterministic probes. Inputs are built from integer-exact RNG output (``random()`` is (raw >> 11) * 2**-53)
    and exact IEEE arithmetic, so an output difference with identical input hashes is the kernel's own."""
    from urjasetu.lab.config import BLOCKS_PER_DAY
    from urjasetu.lab.synth import stream

    N = 1 << 13
    arrays: dict[str, np.ndarray] = {}
    rec: dict[str, Any] = {}

    streams = {}
    for seed in BURNED_SEEDS:  # the synth.py streams of every burned seed: initial state and first 4096 raw outputs
        for key in ("population", "weather", "demand", "renewable", "outages", "behaviour"):
            g0 = stream(seed, key)
            streams[f"{seed}/{key}"] = {"state": jh(g0.bit_generator.state), "raw4096": ah(g0.bit_generator.random_raw(4096))}
    rec["rng_streams"] = streams

    def g(tag: str) -> np.random.Generator:
        return stream(20261121, "stage5k-probe", tag)

    dists = {
        "random": g("random").random(N), "standard_normal": g("sn").standard_normal(N),
        "normal_0_0.1": g("n01").normal(0.0, 0.10, N), "normal_0_0.25": g("n025").normal(0.0, 0.25, N),
        "exponential_3": g("exp").exponential(3.0, N), "poisson_0.05": g("p005").poisson(0.05, N),
        "poisson_2.5": g("p25").poisson(2.5, N), "integers_0_96": g("int").integers(0, BLOCKS_PER_DAY, N),
        "choice_p": g("choice").choice(3, size=N, p=np.array([0.5, 0.35, 0.15])),
        "uniform_0.28_0.5": g("unif").uniform(0.28, 0.50, N),
    }
    for k, v in dists.items():
        arrays[f"dist/{k}"] = v
    rec["distributions"] = {k: ah(v) for k, v in dists.items()}

    u = g("inputs").random(N)
    inputs = {"exp_pm1": 2.0 * u - 1.0, "exp_pm6": 12.0 * u - 6.0, "log_0_10": 10.0 * u + 1e-300,
              "sin_0_6pi": 6.0 * np.pi * u, "cos_0_6pi": 6.0 * np.pi * u}
    ufuncs = {"exp": np.exp, "log": np.log, "sin": np.sin, "cos": np.cos}
    lib = {"exp": math.exp, "log": math.log, "sin": math.sin, "cos": math.cos}
    trans: dict[str, Any] = {}
    for name, x in inputs.items():
        fn = name.split("_")[0]
        y = ufuncs[fn](x)
        ylib = np.array([lib[fn](float(v)) for v in x])
        arrays[f"trans/{name}/numpy"] = y
        arrays[f"trans/{name}/libm"] = ylib
        trans[name] = {"x": ah(x), "numpy": ah(y), "libm": ah(ylib), "numpy_vs_libm_differing": int(np.sum(y != ylib))}
    b = np.arange(BLOCKS_PER_DAY)
    harm = np.concatenate([np.sin(2 * np.pi * h * b / BLOCKS_PER_DAY)[:, None] for h in (1, 2, 3)]
                          + [np.cos(2 * np.pi * h * b / BLOCKS_PER_DAY)[:, None] for h in (1, 2, 3)], axis=1)
    doy = (152 - 420 + np.arange(450)) % 365
    clim = 30.5 + 11.0 * np.cos(2 * np.pi * (doy - 140) / 365.0) - 4.5 * np.exp(-0.5 * ((doy - 215) / 25.0) ** 2)
    arrays["trans/feature_harmonics"] = harm
    arrays["trans/weather_climatology"] = clim
    # the exact libm terms of synth.make_weather (season_start_doy 152, history 420, 450 days), for a transplant test
    arrays["trans/weather_cos_term"] = np.cos(2 * np.pi * (doy - 140) / 365.0)
    arrays["trans/weather_monsoon_term"] = np.exp(-0.5 * ((doy - 215) / 25.0) ** 2)
    trans["feature_harmonics"] = ah(harm)
    trans["weather_climatology"] = ah(clim)
    rec["transcendental"] = trans

    M = g("matrix").random((127488, 22))
    red = {"sum_1d": np.array([np.sum(u)]), "mean_axis0": M.mean(axis=0), "std_axis0": M.std(axis=0),
           "sum_axis1": M[:4096].sum(axis=1), "quantile_10_90": np.quantile(u, [0.1, 0.9])}
    for k, v in red.items():
        arrays[f"reduce/{k}"] = v
    rec["reductions"] = {k: ah(v) for k, v in red.items()}

    dt = np.repeat(np.arange(4), 100)
    onehot = np.eye(4)[dt]
    T = g("total").random((400, 96))
    v = g("vec").random(400)
    gemm = onehot.T @ T                       # synth.make_world: dt_under[d] = onehot.T @ total
    gemv = onehot.T @ v                       # engine.simulate: prosp = onehot.T @ imp_on
    seq_gemm = np.zeros((4, 96))
    for h in range(400):                      # strictly sequential accumulation order
        seq_gemm[dt[h]] += T[h]
    seq_gemv = np.zeros(4)
    for h in range(400):
        seq_gemv[dt[h]] += v[h]
    Z = np.column_stack([np.ones(len(M)), (M - M.mean(axis=0)) / M.std(axis=0)])
    ZtZ = Z.T @ Z
    rhs = Z.T @ g("y").random(len(M))
    reg = 3.0 * np.eye(Z.shape[1])
    reg[0, 0] = 0.0
    sol = np.linalg.solve(ZtZ + reg, rhs)
    blas = {"gemm_onehot": gemm, "gemv_onehot": gemv, "sequential_gemm": seq_gemm, "sequential_gemv": seq_gemv,
            "ztz": ZtZ, "zty": rhs, "solve": sol}
    for k, val in blas.items():
        arrays[f"blas/{k}"] = val
    rec["blas_lapack"] = {k: ah(val) for k, val in blas.items()}
    rec["blas_lapack"]["gemm_equals_sequential"] = bool(np.array_equal(gemm, seq_gemm))
    rec["blas_lapack"]["gemv_equals_sequential"] = bool(np.array_equal(gemv, seq_gemv))
    return rec, arrays


# ------------------------------------------------------------------------------------------------ trace

def pairs_for(spec: str) -> list[tuple[str, int]]:
    from urjasetu.lab.config import list_presets

    if spec == "all":
        return [(p, s) for p in list_presets() for s in BURNED_SEEDS]
    if spec == "subset-a":
        return [(p, s) for p in SUBSET_A_PRESETS for s in BURNED_SEEDS]
    if spec == "subset-n":
        return [(p, s) for p in SUBSET_N_PRESETS for s in BURNED_SEEDS]
    out = []
    for item in spec.split(","):
        p, s = item.split(":")
        out.append((p, int(s)))
    return out


def config_key(cfg: Any) -> str:
    """The forecast's configuration key without the seed (``forecast._forecast_key`` minus ``seed``)."""
    from urjasetu.lab.forecast import _forecast_key

    k = json.loads(_forecast_key(cfg))
    k.pop("seed")
    return hashlib.sha256(json.dumps(k, sort_keys=True).encode()).hexdigest()[:10]


FORECAST_INPUTS = ("temp_fc", "weekend", "dt_underlying_kw")


def world_record(world: Any, slices: bool) -> dict[str, Any]:
    rec: dict[str, Any] = {}
    for f in dataclasses.fields(world.pop):
        v = getattr(world.pop, f.name)
        rec[f"pop.{f.name}"] = {"sha": jh(v)} if isinstance(v, list) else arr_rec(v)
    for f in dataclasses.fields(world):
        if f.name == "pop":
            continue
        v = getattr(world, f.name)
        rec[f.name] = {"value": v} if isinstance(v, int) else arr_rec(v, slices=slices and f.name in FORECAST_INPUTS)
    return rec


WORLD_COUNTERFACTUALS = ("fused", "seqblas")


def _fused(a: np.ndarray | float, x: np.ndarray, c: np.ndarray | float) -> np.ndarray:
    """round(a*x + c) with ONE rounding (an exactly rounded fused multiply-add), element by element, via exact
    rational arithmetic. Used only for the three small location/scale draws of synth.py whose location is non-zero."""
    from fractions import Fraction

    a_, c_ = np.broadcast_to(np.asarray(a, dtype=np.float64), x.shape), np.broadcast_to(np.asarray(c, np.float64), x.shape)
    out = np.empty(x.shape, dtype=np.float64)
    for i in np.ndindex(x.shape):
        out[i] = float(Fraction(float(a_[i])) * Fraction(float(x[i])) + Fraction(float(c_[i])))
    return out


class _FusedGenerator:
    """DIAGNOSTIC: a numpy Generator whose normal(loc, scale) and uniform(low, high) evaluate loc + scale*z and
    low + (high - low)*u as an exactly rounded fused multiply-add when the location is non-zero (what the macOS arm64
    numpy build's C code does: Stage 5K, demonstrated bit for bit). The bit stream is consumed exactly as numpy does
    (standard_normal / random draw the same variates)."""

    def __init__(self, g: np.random.Generator) -> None:
        self._g = g

    def __getattr__(self, k: str) -> Any:
        return getattr(self._g, k)

    def normal(self, loc: Any = 0.0, scale: Any = 1.0, size: Any = None) -> Any:
        if np.all(np.asarray(loc) == 0.0):
            return self._g.normal(loc, scale, size)
        z = self._g.standard_normal(size)
        r = _fused(scale, np.atleast_1d(np.asarray(z, dtype=np.float64)), loc)
        return r if size is not None else float(r[0])

    def uniform(self, low: Any = 0.0, high: Any = 1.0, size: Any = None) -> Any:
        if np.all(np.asarray(low) == 0.0):
            return self._g.uniform(low, high, size)
        u = self._g.random(size)
        rng = np.asarray(high, dtype=np.float64) - np.asarray(low, dtype=np.float64)
        r = _fused(rng, np.atleast_1d(np.asarray(u, dtype=np.float64)), low)
        return r if size is not None else float(r[0])


def counterfactual_world(cfg: Any, parts: tuple[str, ...]) -> tuple[Any, dict[str, Any]]:
    """DIAGNOSTIC world counterfactuals (never used by the lab): ``fused`` evaluates the non-zero-location normal and
    uniform draws as an exactly rounded fused multiply-add; ``seqblas`` recomputes every day's per-DT underlying load
    (synth: ``onehot.T @ total``) by strictly sequential accumulation over homes instead of the BLAS product. On the
    reference Mac both must leave the World bit-identical (its numpy build fuses; its Accelerate result equals the
    sequential order); elsewhere the World fields that still differ afterwards are not explained by these two causes."""
    import urjasetu.lab.synth as S

    stats: dict[str, Any] = {"parts": list(parts)}
    totals: list[np.ndarray] = []
    orig_stream, orig_demand = S.stream, S.household_demand_day

    def demand(*a: Any, **k: Any) -> Any:
        total, backed = orig_demand(*a, **k)
        totals.append(total.copy())
        return total, backed

    if "fused" in parts:
        S.stream = lambda *a, **k: _FusedGenerator(orig_stream(*a, **k))
    if "seqblas" in parts:
        S.household_demand_day = demand
    try:
        world = S.make_world(cfg)
    finally:
        S.stream, S.household_demand_day = orig_stream, orig_demand
    if "seqblas" in parts:
        pop, n_dt = world.pop, cfg.fleet.n_transformers
        nonres_shape = cfg.fleet.non_residential_kw * (0.5 + 0.5 * (S._hourly_to_blocks(np.array(
            [1.0] * 6 + [0.3] * 12 + [1.0] * 6))))
        seq = np.zeros_like(world.dt_underlying_kw)
        for d, total in enumerate(totals):
            acc = np.zeros((n_dt, total.shape[1]))
            for h in range(total.shape[0]):
                acc[pop.dt[h]] += total[h]
            seq[d] = acc + nonres_shape[None, :]
        stats["seqblas_dt_underlying_elements_changed"] = int(np.sum(seq != world.dt_underlying_kw))
        world = dataclasses.replace(world, dt_underlying_kw=seq)
    return world, stats


HARMONIC_COLUMNS = slice(7, 13)  # forecast.feature_rows: lag2, lag7, mean4, t, t*evening, tmax, weekend, 6 harmonics, ...


@contextlib.contextmanager
def instrumented(harmonics: np.ndarray | None = None) -> Iterator[dict[str, list[Any]]]:
    """Record what ``_run_forecast`` builds. The wrappers return the production objects unchanged, except under the
    DIAGNOSTIC counterfactual ``harmonics``: the six time-of-day harmonic columns (computed by ``np.sin``/``np.cos``)
    are replaced, bit for bit, by another platform's values. Every other feature, the models and the data are the
    production ones. The number of replaced elements that actually changed is recorded."""
    from urjasetu.lab import forecast as F
    from urjasetu.lab.config import BLOCKS_PER_DAY

    cap: dict[str, list[Any]] = {"X": [], "gbm": [], "ridge": [], "injected_changed": []}
    orig_fr, orig_gbm, orig_ridge = F.feature_rows, F._gbm, F.RidgeModel

    def feature_rows(*a: Any, **k: Any) -> np.ndarray:
        X = orig_fr(*a, **k)
        if harmonics is not None:
            tiled = np.tile(harmonics, (len(X) // BLOCKS_PER_DAY, 1))
            cap["injected_changed"].append(int(np.sum(X[:, HARMONIC_COLUMNS] != tiled)))
            X = X.copy()
            X[:, HARMONIC_COLUMNS] = tiled
        cap["X"].append(X)
        return X

    def gbm() -> Any:
        m = orig_gbm()
        cap["gbm"].append(m)
        return m

    class RidgeModel(orig_ridge):  # type: ignore[valid-type, misc]
        def fit(self, X: np.ndarray, y: np.ndarray) -> Any:
            cap["ridge"].append(self)
            return super().fit(X, y)

    F.feature_rows, F._gbm, F.RidgeModel = feature_rows, gbm, RidgeModel  # type: ignore[misc, assignment]
    try:
        yield cap
    finally:
        F.feature_rows, F._gbm, F.RidgeModel = orig_fr, orig_gbm, orig_ridge  # type: ignore[misc]


STRUCT_FIELDS = ("count", "feature_idx", "bin_threshold", "missing_go_to_left", "left", "right", "depth", "is_leaf",
                 "is_categorical", "bitset_idx")


def tree_nodes(m: Any) -> list[np.ndarray]:
    return [p.nodes for it in m._predictors for p in it]


def gbm_record(m: Any) -> dict[str, Any]:
    trees = []
    for nodes in tree_nodes(m):
        struct = np.ascontiguousarray(nodes[list(STRUCT_FIELDS)]).tobytes()
        trees.append([ah(nodes, 10), hashlib.sha256(struct).hexdigest()[:10]])
    return {"n_iter": int(m.n_iter_), "n_threads": getattr(m, "_n_threads", None),
            "baseline_prediction": np.asarray(m._baseline_prediction).ravel().tolist(),
            "bin_thresholds": [ah(t, 10) for t in m._bin_mapper.bin_thresholds_],
            "n_bins_non_missing": np.asarray(m._bin_mapper.n_bins_non_missing_).tolist(),
            "trees": trees, "trees_sha": jh(trees)}


def forecast_stage(cfg: Any, world: Any, verify: bool, ref: dict[str, Any] | None, tag: str,
                   dumps: dict[str, np.ndarray], budget: list[int],
                   harmonics: np.ndarray | None = None) -> tuple[Any, dict[str, Any], dict[str, np.ndarray]]:
    from urjasetu.lab import forecast as F
    from urjasetu.lab.config import BLOCKS_PER_DAY

    t0 = time.perf_counter()
    with instrumented(harmonics) as cap:
        fc = F._run_forecast(cfg, world)
    secs = time.perf_counter() - t0
    hist, S = world.history_days, world.season_days
    usable = np.arange(F.FIRST_USABLE_DAY, hist)
    days = {"train": usable[:-60], "validation": usable[-60:-30], "test": usable[-30:], "season": np.arange(hist, hist + S)}
    names = ["train", "validation", "test", "season"]
    if len(cap["X"]) != 4:
        raise RuntimeError(f"expected 4 feature matrices, captured {len(cap['X'])}")
    rpd = cfg.fleet.n_transformers * BLOCKS_PER_DAY
    X = dict(zip(names, cap["X"], strict=True))
    y = {k: F.targets(world.dt_underlying_kw, d) for k, d in days.items()}
    rec: dict[str, Any] = {"seconds": round(secs, 2), "features": {}, "targets": {k: ah(v) for k, v in y.items()}}
    if harmonics is not None:
        rec["injected_harmonics"] = {"sha": ah(harmonics), "elements_changed_per_matrix": cap["injected_changed"]}
    for k, x in X.items():
        rec["features"][k] = {"dtype": x.dtype.str, "shape": list(x.shape), "sha": ah(x),
                              "columns": [ah(x[:, j], 10) for j in range(x.shape[1])],
                              "days": [ah(x[i:i + rpd], 8) for i in range(0, len(x), rpd)]}
    preds: dict[str, Any] = {}
    for name in cfg.forecast.models:
        if name in F.BASELINES:
            preds[name] = {k: ah(F.baseline_predict(name, X[k])) for k in names}
    for i, m in enumerate(cap["ridge"]):  # index 0: train-only evaluation fit; 1: operational refit (if selected)
        preds[f"ridge#{i}"] = {k: ah(m.predict(X[k])) for k in names}
    for i, m in enumerate(cap["gbm"]):
        preds[f"gbm#{i}"] = {k: ah(m.predict(X[k])) for k in names}
    rec["predictions"] = preds
    rec["ridge"] = [{"mean": m.mean_.tolist(), "std": m.std_.tolist(), "coef": m.coef_.tolist(), "sha": ah(m.coef_)}
                    for m in cap["ridge"]]
    rec["gbm"] = [gbm_record(m) for m in cap["gbm"]]
    for key in ("evaluation", "selected_model", "selection_reason", "residual_q10_kw", "residual_q90_kw",
                "interval_coverage_val"):
        rec[key] = getattr(fc, key)
    rec["season_evaluation"] = fc.season_eval
    rec["season_p50"] = arr_rec(fc.season_p50, slices=True)
    rec["season_p10"] = ah(fc.season_p10)
    rec["season_p90"] = ah(fc.season_p90)
    rec["test_series"] = jh(fc.test_series)
    if verify and harmonics is None:
        plain = F._run_forecast(cfg, world)
        same = (np.array_equal(plain.season_p50, fc.season_p50) and plain.selected_model == fc.selected_model
                and canon(plain.evaluation) == canon(fc.evaluation)
                and plain.residual_q10_kw == fc.residual_q10_kw and plain.residual_q90_kw == fc.residual_q90_kw)
        rec["instrumentation_verified_bit_identical"] = bool(same)
        if not same:
            raise RuntimeError("instrumented forecast differs from the plain production forecast")
    # Targeted dumps against a reference trace: the first differing feature-matrix day and GBM tree.
    rf = (ref or {}).get("forecasts", {}).get(tag)
    if rf:
        for k, x in X.items():
            mine, theirs = rec["features"][k]["days"], rf["features"][k]["days"]
            first = next((i for i, (p, q) in enumerate(zip(mine, theirs, strict=False)) if p != q), None)
            if first is not None and budget[0] > 0:
                chunk = x[first * rpd:(first + 1) * rpd]
                dumps[f"{tag}/X_{k}_day{first}"] = chunk
                budget[0] -= chunk.nbytes
        for i, m in enumerate(cap["gbm"]):
            if i >= len(rf["gbm"]):
                break
            theirs_t = rf["gbm"][i]["trees"]
            first = next((j for j, (p, q) in enumerate(zip(rec["gbm"][i]["trees"], theirs_t, strict=False))
                          if p[0] != q[0]), None)
            if first is not None:
                nodes = tree_nodes(m)[first]
                dumps[f"{tag}/gbm{i}_tree{first}_nodes"] = nodes
                budget[0] -= nodes.nbytes
    exported = {"p50": fc.season_p50, "q": np.array([fc.residual_q10_kw, fc.residual_q90_kw])}
    for i, m in enumerate(cap["ridge"]):
        exported[f"ridge{i}_coef"] = m.coef_
    return fc, rec, exported


def frozen_forecast(world: Any, src: dict[str, Any], tag: str, harmonic_features: str) -> Any:
    """A ForecastResult carrying another platform's exported season forecast, bit for bit. Only the season arrays
    are used by the engine; the evaluation fields are placeholders and are never measured. ``harmonic_features`` is the
    time-of-day feature version of the pair's configuration (part of ``tag``), recorded on the result (Stage 5M)."""
    from urjasetu.lab.forecast import ForecastResult

    hist, S = world.history_days, world.season_days
    p50 = src["arrays"][f"{tag}/p50"]
    q10, q90 = (float(x) for x in src["arrays"][f"{tag}/q"])
    return ForecastResult(selected_model=src["forecasts"][tag]["selected_model"],
                          selection_reason="REPLAYED frozen forecast", splits={}, evaluation=[], residual_q10_kw=q10,
                          residual_q90_kw=q90, interval_coverage_val=0.0, harmonic_features=harmonic_features,
                          season_p50=p50, season_p10=p50 + q10,
                          season_p90=p50 + q90, season_actual=world.dt_underlying_kw[hist:hist + S].copy(),
                          season_eval=[])


RUN_ARRAYS = ("dt_load_kw", "dt_prospective_kw", "dt_cause", "dt_unserved_kwh", "dt_critical_unserved_kwh",
              "dt_delivered_kwh", "dt_hold_delivered_kwh", "soc")


def run_record(r: Any, S: int) -> dict[str, Any]:
    rec: dict[str, Any] = {k: {"sha": ah(getattr(r, k)), "days": [ah(x, 8) for x in np.array_split(getattr(r, k), S)]}
                           for k in RUN_ARRAYS}
    rec["home"] = {k: ah(v) for k, v in sorted(r.home.items())}
    plans = [dataclasses.asdict(p) for p in r.plans]
    rec["plans"] = {"sha": jh(plans), "days": [jh(p, 8) for p in plans]}
    rec["outcomes"] = {"sha": jh(r.outcomes), "count": len(r.outcomes)}
    rec["audit"] = jh(r.audit)
    rec["trips"] = {"sha": jh(r.trips), "count": len(r.trips)}
    rec["estop_time"] = r.estop_time
    return rec


END_REASONS = ("COMPLETED", "OPT_OUT", "RESERVE_REACHED", "ESTOP", "OUTAGE_SUPERSEDED", "CANCELLED_PRESTART",
               "COMMAND_NOT_DELIVERED", "DEVICE_FAILED", "NO_RESPONSE", "OUTAGE_AT_START")


def decision_view(r: Any) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """The discrete decisions of a run, free of floating-point payloads: per day the plan status, window, selected
    (home, start, end) slots, veto count and every per-home decision with its reason codes; every event outcome as
    (home, start block, end reason, end block, reserve breach); every trip as (block, DT). Equal hashes mean the two
    runs took exactly the same decisions; the integer arrays allow an event-by-event comparison."""
    plans = [[p.day, p.status, list(p.window) if p.window else None,
              sorted([int(hp.h), int(hp.start_block), int(hp.end_block)] for hp in p.selected), len(p.vetoes),
              sorted([int(x["h"]), x["decision"], [c["code"] for c in x.get("reasons", [])]] for x in p.decisions)]
             for p in r.plans]
    code = {n: i for i, n in enumerate(END_REASONS)}
    outcomes = sorted([int(o["h"]), int(o["start_t"]), o["end_reason"],
                       -1 if o["actual_end_t"] is None else int(o["actual_end_t"]), bool(o["reserve_breach"])]
                      for o in r.outcomes)
    trips = sorted([int(x["t"]), int(x["dt"])] for x in r.trips)
    rec = {"sha": jh([plans, outcomes, trips]), "plans_sha": jh(plans), "plans_days": [jh(x, 8) for x in plans],
           "outcomes_sha": jh(outcomes), "trips_sha": jh(trips), "n_outcomes": len(outcomes),
           "n_selected": sum(len(x[3]) for x in plans), "n_acted": sum(o[2] in END_REASONS[:5] for o in outcomes)}
    arrays = {"selected": np.array([[x[0], *s] for x in plans for s in x[3]], dtype=np.int32).reshape(-1, 4),
              "outcomes": np.array([[o[0], o[1], code.get(o[2], 99), o[3], o[4]] for o in outcomes],
                                   dtype=np.int32).reshape(-1, 5),
              "trips": np.array(trips, dtype=np.int32).reshape(-1, 2)}
    return rec, arrays


def benchmark_row(cfg: Any, world: Any, base: Any, urja: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """The benchmark row exactly as ``runner.replicate`` publishes it (rounded; validation errors unrounded), and the
    unrounded row."""
    from urjasetu.lab.measure import UNROUNDED_ROW_PREFIX, extended_row, replicate_row
    from urjasetu.lab.runner import _r

    row = replicate_row(cfg, world, base, urja)
    row.update(extended_row(cfg, world, base, urja))
    published = _r(row)
    published.update({k: v for k, v in row.items() if k.startswith(UNROUNDED_ROW_PREFIX)})
    return published, json.loads(canon(row))


def _member(path: Path, name: str) -> Path:
    """``path/name`` for an output directory, or ``<path>name`` for a flattened evidence-archive prefix such as
    ``evidence/.../runs__stage5k_diagnostics__<UTC>-<hex>__``."""
    return path / name if path.is_dir() else Path(f"{path}{name}")


def load_dir(path: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"path": str(path)}
    if _member(path, "fingerprint.json").exists():
        out["fingerprint"] = json.loads(_member(path, "fingerprint.json").read_text())
    if _member(path, "trace.json.gz").exists():
        out["trace"] = json.loads(gzip.decompress(_member(path, "trace.json.gz").read_bytes()))
        with np.load(_member(path, "forecasts.npz")) as z:
            out["trace"]["arrays"] = {k: z[k] for k in z.files}
    if _member(path, "kernels.json").exists():
        out["kernels"] = json.loads(_member(path, "kernels.json").read_text())
        with np.load(_member(path, "kernels.npz")) as z:
            out["kernels"]["arrays"] = {k: z[k] for k in z.files}
    if len(out) == 1:
        raise SystemExit(f"no Stage 5K diagnostic output at {path}")
    return out


def trace(pairs: list[tuple[str, int]], forecast_from: Path | None, reference: Path | None, log: Any,
          inject_harmonics: Path | None = None, world_cf: tuple[str, ...] = ()
          ) -> tuple[dict[str, Any], dict[str, np.ndarray], dict[str, np.ndarray], dict[str, np.ndarray]]:
    from urjasetu.lab.config import load_preset
    from urjasetu.lab.engine import simulate
    from urjasetu.lab.synth import make_world

    src = load_dir(forecast_from)["trace"] if forecast_from else None
    ref = load_dir(reference).get("trace") if reference else None
    ref_pairs = {(p["preset"], p["seed"]): p for p in (ref or {}).get("pairs", [])}
    harm = None
    if inject_harmonics:
        k = load_dir(inject_harmonics).get("kernels")
        if not k:
            raise SystemExit(f"--inject-harmonics needs a kernels output: {inject_harmonics}")
        harm = k["arrays"]["trans/feature_harmonics"]
    mode = "replay" if src else ("native+injected-harmonics" if harm is not None else "native")
    if world_cf:
        mode += "+world-counterfactual:" + ",".join(world_cf)
    out: dict[str, Any] = {"tool": TOOL_VERSION, "label": "SIMULATED diagnostic; synthetic data", "mode": mode,
                           "pairs": [], "forecasts": {}}
    if harm is not None:
        out["injected_harmonics_from"] = {"path": str(inject_harmonics), "sha": ah(harm)}
    if src:
        out["replayed_from"] = {"path": str(forecast_from), "uname": _no_node(src.get("uname")), "self_sha": src.get("self_sha")}
    arrays: dict[str, np.ndarray] = {}
    dumps: dict[str, np.ndarray] = {}
    decisions: dict[str, np.ndarray] = {}
    budget = [DUMP_BUDGET_BYTES]
    cache: dict[str, Any] = {}
    verified_keys: set[str] = set()
    for preset, seed in pairs:
        t0 = time.perf_counter()
        # Stage 5K diagnoses the HISTORICAL features, so this tool requests v1 explicitly (Stage 5M: v2 is the default
        # for new runs). scripts/stage5l_ab.py trace --harmonic-features V runs it with another version.
        cfg = load_preset(preset, overrides={"forecast": {"harmonic_features": "tod-harmonics-libm-v1"}}
                          ).model_copy(update={"seed": seed})
        ckey = config_key(cfg)
        tag = f"{seed}_{ckey}"
        world, cf_stats = counterfactual_world(cfg, world_cf) if world_cf else (make_world(cfg), None)
        owner = not src and tag not in cache
        wrec = world_record(world, slices=owner)
        rp = ref_pairs.get((preset, seed))
        if rp and budget[0] > 0:  # dump world arrays that differ from the reference (bounded)
            for name, r in wrec.items():
                if name in rp["world"] and r.get("sha") != rp["world"][name].get("sha") and not name.startswith("pop.hh"):
                    v = getattr(world.pop, name[4:]) if name.startswith("pop.") else getattr(world, name)
                    if isinstance(v, np.ndarray) and v.nbytes <= budget[0] and f"{seed}/world/{name}" not in dumps:
                        dumps[f"{seed}_{preset}/world/{name}"] = v
                        budget[0] -= v.nbytes
        if src:
            fc = frozen_forecast(world, src, tag, cfg.forecast.harmonic_features)
        elif tag in cache:
            fc = cache[tag]
        else:
            fc, frec, exported = forecast_stage(cfg, world, verify=ckey not in verified_keys, ref=ref, tag=tag,
                                                dumps=dumps, budget=budget, harmonics=harm)
            verified_keys.add(ckey)
            cache[tag] = fc
            out["forecasts"][tag] = {"preset_first_seen": preset, "seed": seed, "config_key": ckey, **frec}
            for k, v in exported.items():
                arrays[f"{tag}/{k}"] = v
        base = simulate(cfg, world, fc, "baseline")
        urja = simulate(cfg, world, fc, "urjasetu")
        S = world.season_days
        row, row_unrounded = benchmark_row(cfg, world, base, urja)
        dec_b, _ = decision_view(base)
        dec_u, dec_arrays = decision_view(urja)
        for k, v in dec_arrays.items():
            decisions[f"{preset}/{seed}/urjasetu/{k}"] = v
        used = fc.season_p90 if cfg.dispatch.risk_quantile == "p90" else fc.season_p50
        out["pairs"].append({"preset": preset, "seed": seed, "config_key": ckey, "forecast": tag, "world": wrec,
                             "world_sha": jh({k: v.get("sha", v) for k, v in wrec.items()}),
                             "fc_used_sha": ah(used), "baseline": {**run_record(base, S), "decisions": dec_b},
                             "urjasetu": {**run_record(urja, S), "decisions": dec_u},
                             "row": row, "row_unrounded": row_unrounded, "seconds": round(time.perf_counter() - t0, 2)})
        if cf_stats:
            out["pairs"][-1]["world_counterfactual"] = cf_stats
        sel = out["forecasts"].get(tag, {}).get("selected_model", "replayed" if src else "cached")
        log(f"{preset:28s} {seed} cfg={ckey} fc={sel:8s} world={out['pairs'][-1]['world_sha'][:10]} "
            f"p50={ah(used, 10)} plans={out['pairs'][-1]['urjasetu']['plans']['sha'][:10]} "
            f"({time.perf_counter() - t0:.1f}s)")
    return out, arrays, dumps, decisions


# ------------------------------------------------------------------------------------------------ compare

def _first_diff(a: list[str], b: list[str]) -> int | None:
    if len(a) != len(b):
        return min(len(a), len(b))
    return next((i for i, (p, q) in enumerate(zip(a, b, strict=True)) if p != q), None)


def compare_kernels(ka: dict[str, Any], kb: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"rng_streams_differing": sorted(k for k in ka["rng_streams"]
                                                           if ka["rng_streams"][k] != kb["rng_streams"].get(k)),
                           "rng_streams_compared": len(ka["rng_streams"]), "arrays": {}}
    for k in sorted(set(ka["arrays"]) & set(kb["arrays"])):
        out["arrays"][k] = diff_stats(ka["arrays"][k], kb["arrays"][k])
    out["transcendental_inputs_equal"] = {k: v["x"] == kb["transcendental"][k]["x"]
                                          for k, v in ka["transcendental"].items() if isinstance(v, dict)}
    out["numpy_vs_libm_differing"] = {k: [v["numpy_vs_libm_differing"], kb["transcendental"][k]["numpy_vs_libm_differing"]]
                                      for k, v in ka["transcendental"].items() if isinstance(v, dict)}
    out["blas_flags"] = {k: [ka["blas_lapack"][k], kb["blas_lapack"][k]] for k in ka["blas_lapack"]
                         if isinstance(ka["blas_lapack"][k], bool)}
    return out


def compare_forecast(fa: dict[str, Any], fb: dict[str, Any], arr_a: dict[str, Any], arr_b: dict[str, Any],
                     tag: str) -> dict[str, Any]:
    o: dict[str, Any] = {}
    o["features_equal"] = {k: fa["features"][k]["sha"] == fb["features"][k]["sha"] for k in fa["features"]}
    o["features_columns_differing"] = {k: [j for j, (p, q) in enumerate(zip(fa["features"][k]["columns"],
                                                                            fb["features"][k]["columns"], strict=True))
                                           if p != q] for k in fa["features"]}
    o["features_first_differing_day"] = {k: _first_diff(fa["features"][k]["days"], fb["features"][k]["days"])
                                         for k in fa["features"]}
    o["targets_equal"] = {k: fa["targets"][k] == fb["targets"][k] for k in fa["targets"]}
    o["predictions_equal"] = {m: {k: fa["predictions"][m][k] == fb["predictions"].get(m, {}).get(k)
                                  for k in fa["predictions"][m]} for m in fa["predictions"]}
    o["ridge"] = [{"coef": diff_stats(np.array(ra["coef"]), np.array(rb["coef"])),
                   "mean": diff_stats(np.array(ra["mean"]), np.array(rb["mean"])),
                   "std": diff_stats(np.array(ra["std"]), np.array(rb["std"]))}
                  for ra, rb in zip(fa["ridge"], fb["ridge"], strict=False)]
    gb = []
    for ga, gbb in zip(fa["gbm"], fb["gbm"], strict=False):
        ta, tb = ga["trees"], gbb["trees"]
        full = [i for i, (p, q) in enumerate(zip(ta, tb, strict=False)) if p[0] != q[0]]
        struct = [i for i, (p, q) in enumerate(zip(ta, tb, strict=False)) if p[1] != q[1]]
        gb.append({"n_trees": [len(ta), len(tb)], "n_threads": [ga["n_threads"], gbb["n_threads"]],
                   "baseline_prediction": diff_stats(np.array(ga["baseline_prediction"]),
                                                     np.array(gbb["baseline_prediction"])),
                   "bin_thresholds_differing_features": [j for j, (p, q) in enumerate(
                       zip(ga["bin_thresholds"], gbb["bin_thresholds"], strict=True)) if p != q],
                   "n_bins_equal": ga["n_bins_non_missing"] == gbb["n_bins_non_missing"],
                   "trees_differing": len(full), "first_differing_tree": full[0] if full else None,
                   "trees_structure_differing": len(struct), "first_structure_differing_tree": struct[0] if struct else None})
    o["gbm"] = gb
    ev = {}
    for ea, eb in zip(fa["evaluation"], fb["evaluation"], strict=True):
        key = f"{ea['model']}/{ea['split']}"
        ev[key] = {"evening_mae_a": ea["evening"]["mae_kw"], "evening_mae_b": eb["evening"]["mae_kw"],
                   "equal": canon(ea) == canon(eb)}
    o["evaluation"] = ev
    o["selected_model"] = [fa["selected_model"], fb["selected_model"]]
    o["residual_q10_kw"] = [fa["residual_q10_kw"], fb["residual_q10_kw"]]
    o["residual_q90_kw"] = [fa["residual_q90_kw"], fb["residual_q90_kw"]]
    o["p50_equal"] = fa["season_p50"]["sha"] == fb["season_p50"]["sha"]
    o["p50_days_differing"] = [i for i, (p, q) in enumerate(zip(fa["season_p50"]["slices"], fb["season_p50"]["slices"],
                                                                strict=True)) if p != q]
    if f"{tag}/p50" in arr_a and f"{tag}/p50" in arr_b:
        o["p50_diff"] = diff_stats(arr_a[f"{tag}/p50"], arr_b[f"{tag}/p50"])
    return o


def compare_runs(ra: dict[str, Any], rb: dict[str, Any]) -> dict[str, Any]:
    o: dict[str, Any] = {"arrays_differing": {}, "home_differing": sorted(k for k in ra["home"]
                                                                         if ra["home"][k] != rb["home"].get(k))}
    for k in RUN_ARRAYS:
        if ra[k]["sha"] != rb[k]["sha"]:
            o["arrays_differing"][k] = {"first_day": _first_diff(ra[k]["days"], rb[k]["days"]),
                                        "days": sum(p != q for p, q in zip(ra[k]["days"], rb[k]["days"], strict=False))}
    o["plans_equal"] = ra["plans"]["sha"] == rb["plans"]["sha"]
    o["plans_first_differing_day"] = _first_diff(ra["plans"]["days"], rb["plans"]["days"])
    o["plans_days_differing"] = sum(p != q for p, q in zip(ra["plans"]["days"], rb["plans"]["days"], strict=False))
    o["outcomes_equal"] = ra["outcomes"]["sha"] == rb["outcomes"]["sha"]
    o["outcomes_count"] = [ra["outcomes"]["count"], rb["outcomes"]["count"]]
    o["audit_equal"] = ra["audit"] == rb["audit"]
    o["trips_count"] = [ra["trips"]["count"], rb["trips"]["count"]]
    o["identical"] = not o["arrays_differing"] and not o["home_differing"] and o["plans_equal"] and o["outcomes_equal"] \
        and o["audit_equal"] and ra["trips"] == rb["trips"]
    da, db = ra.get("decisions"), rb.get("decisions")
    if da and db:  # discrete decisions only (tool version 3 onwards)
        o["decisions_equal"] = da["sha"] == db["sha"]
        o["decision_plans_days_differing"] = sum(p != q for p, q in zip(da["plans_days"], db["plans_days"], strict=False))
        o["decision_outcomes_equal"] = da["outcomes_sha"] == db["outcomes_sha"]
        o["decision_trips_equal"] = da["trips_sha"] == db["trips_sha"]
        o["n_acted"] = [da["n_acted"], db["n_acted"]]
    return o


def compare_traces(ta: dict[str, Any], tb: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"modes": [ta["mode"], tb["mode"]], "forecasts": {}, "pairs": {}}
    for tag, fa in ta["forecasts"].items():
        fb = tb["forecasts"].get(tag)
        if fb:
            out["forecasts"][tag] = compare_forecast(fa, fb, ta["arrays"], tb["arrays"], tag)
    pb = {(p["preset"], p["seed"]): p for p in tb["pairs"]}
    summary = {"pairs_compared": 0, "world_identical": 0, "fc_used_identical": 0, "baseline_identical": 0,
               "urjasetu_identical": 0, "row_identical": 0, "row_unrounded_identical": 0,
               "urjasetu_identical_given_identical_fc": 0, "pairs_with_identical_fc": 0,
               "row_identical_except_unrounded_validation_residuals": 0}
    for p in ta["pairs"]:
        q = pb.get((p["preset"], p["seed"]))
        if not q:
            continue
        summary["pairs_compared"] += 1
        wd = sorted(k for k in p["world"] if p["world"][k] != q["world"].get(k) and
                    (p["world"][k].get("sha") != q["world"].get(k, {}).get("sha") or "value" in p["world"][k]))
        fc_same = p["fc_used_sha"] == q["fc_used_sha"]
        rb, ru = compare_runs(p["baseline"], q["baseline"]), compare_runs(p["urjasetu"], q["urjasetu"])
        row_keys = sorted(k for k in p["row"] if p["row"][k] != q["row"].get(k))
        rowu_keys = sorted(k for k in p["row_unrounded"] if p["row_unrounded"][k] != q["row_unrounded"].get(k))
        out["pairs"][f"{p['preset']}/{p['seed']}"] = {
            "world_fields_differing": wd, "fc_used_identical": fc_same, "baseline": rb, "urjasetu": ru,
            "row_keys_differing": row_keys, "row_unrounded_keys_differing": rowu_keys}
        summary["world_identical"] += not wd
        summary["fc_used_identical"] += fc_same
        summary["baseline_identical"] += rb["identical"]
        summary["urjasetu_identical"] += ru["identical"]
        summary["row_identical"] += not row_keys
        summary["row_unrounded_identical"] += not rowu_keys
        summary["row_identical_except_unrounded_validation_residuals"] += all(k.startswith("m_valid_") for k in row_keys)
        if "decisions_equal" in ru:
            summary["urjasetu_decisions_compared"] = summary.get("urjasetu_decisions_compared", 0) + 1
            summary["urjasetu_decisions_identical"] = summary.get("urjasetu_decisions_identical", 0) + ru["decisions_equal"]
            summary["baseline_decisions_identical"] = (summary.get("baseline_decisions_identical", 0)
                                                       + rb.get("decisions_equal", False))
            if fc_same:
                summary["urjasetu_decisions_identical_given_identical_fc"] = (
                    summary.get("urjasetu_decisions_identical_given_identical_fc", 0) + ru["decisions_equal"])
        if fc_same and not wd:
            summary["pairs_with_identical_fc"] += 1
            summary["urjasetu_identical_given_identical_fc"] += ru["identical"] and not rowu_keys
    fs = out["forecasts"].values()
    summary.update({
        "forecasts_compared": len(out["forecasts"]),
        "forecasts_features_all_equal": sum(all(f["features_equal"].values()) for f in fs),
        "forecasts_targets_all_equal": sum(all(f["targets_equal"].values()) for f in fs),
        "forecasts_p50_equal": sum(f["p50_equal"] for f in fs),
        "forecasts_selected_model_equal": sum(f["selected_model"][0] == f["selected_model"][1] for f in fs),
        "forecasts_gbm_all_trees_equal": sum(all(g["trees_differing"] == 0 for g in f["gbm"]) for f in fs),
        "forecasts_ridge_coef_equal": sum(all(r["coef"].get("n_diff", 1) == 0 for r in f["ridge"]) for f in fs),
    })
    out["summary"] = summary
    return out


def compare_dirs(a: Path, b: Path) -> dict[str, Any]:
    da, db = load_dir(a), load_dir(b)
    out: dict[str, Any] = {"tool": TOOL_VERSION, "a": str(a), "b": str(b),
                           "label": "SIMULATED diagnostic; synthetic data; a = reference, b = candidate"}
    fa, fb = da.get("fingerprint", {}), db.get("fingerprint", {})
    if fa and fb:
        ba, bb = fa.get("binaries_sha256", {}), fb.get("binaries_sha256", {})
        out["fingerprints"] = {
            "uname": [_no_node(fa["uname"]), _no_node(fb["uname"])], "cpu_a": fa["cpu"].get("machdep.cpu.brand_string") or
            fa["cpu"].get("cpuinfo.model name"), "cpu_b": fb["cpu"].get("machdep.cpu.brand_string") or
            fb["cpu"].get("cpuinfo.model name"),
            "numpy_cpu_features": [fa["numpy"]["cpu_features_available"], fb["numpy"]["cpu_features_available"]],
            "threadpools": [[(i.get("internal_api"), i.get("version"), i.get("num_threads"), i.get("architecture"))
                             for i in fa["threadpoolctl"]["info"]],
                            [(i.get("internal_api"), i.get("version"), i.get("num_threads"), i.get("architecture"))
                             for i in fb["threadpoolctl"]["info"]]],
            "sklearn_threads": [fa["sklearn"]["openmp_effective_n_threads"], fb["sklearn"]["openmp_effective_n_threads"]],
            "binaries_same_name_same_sha": sorted(k for k in ba if bb.get(k) == ba[k]),
            "binaries_same_name_different_sha": sorted(k for k in ba if k in bb and bb[k] != ba[k]),
            "binaries_only_a": sorted(set(ba) - set(bb)), "binaries_only_b": sorted(set(bb) - set(ba)),
            "distributions_equal": fa["distributions_sha256"] == fb["distributions_sha256"],
            "numeric_env": [fa["numeric_env"], fb["numeric_env"]],
        }
    if "kernels" in da and "kernels" in db:
        out["kernels"] = compare_kernels(da["kernels"], db["kernels"])
    if "trace" in da and "trace" in db:
        out["trace"] = compare_traces(da["trace"], db["trace"])
    return out


# ------------------------------------------------------------------------------------------------ main

def _npz_bytes(arrays: dict[str, np.ndarray]) -> bytes:
    """An .npz archive built in memory (the bytes are published through the safe writer, never written directly)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for k, v in arrays.items():
            with zf.open(f"{k}.npy", mode="w", force_zip64=True) as f:
                np.lib.format.write_array(f, np.asanyarray(v), allow_pickle=False)
    return buf.getvalue()


def main(argv: list[str] | None = None) -> int:
    from urjasetu.lab.provenance import invocation_record, utc_now
    from urjasetu.lab.safe_io import new_output_dir

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["fingerprint", "kernels", "trace", "compare"])
    ap.add_argument("--pairs", default="subset-a", help="subset-a | subset-n | all | preset:seed,preset:seed,...")
    ap.add_argument("--forecast-from", type=Path, default=None,
                    help="a previous trace directory whose exported season forecasts are replayed through this engine")
    ap.add_argument("--reference", type=Path, default=None,
                    help="a reference trace directory: the first differing tree/feature day/world array are dumped")
    ap.add_argument("--inject-harmonics", type=Path, default=None,
                    help="DIAGNOSTIC counterfactual: a kernels output whose exact feature harmonics replace this "
                         "platform's np.sin/np.cos harmonic columns in the forecast features")
    ap.add_argument("--world-counterfactual", default="",
                    help=f"DIAGNOSTIC: comma-separated subset of {','.join(WORLD_COUNTERFACTUALS)} applied when the World "
                         "is built (see counterfactual_world)")
    ap.add_argument("--a", type=Path, help="compare: reference directory")
    ap.add_argument("--b", type=Path, help="compare: candidate directory")
    ap.add_argument("--root", type=Path, default=None, help="output root (default runs/)")
    ap.add_argument("--label", default="", help="free-text label recorded in the output (e.g. a CI job name)")
    args = ap.parse_args(argv)
    started = utc_now()

    def log(msg: str) -> None:
        print(msg, flush=True)

    fp = fingerprint()
    with new_output_dir("stage5k_diagnostics", root=args.root) as d:
        d.write_text("fingerprint.json", public_json(fp))
        if args.command == "kernels":
            rec, arrays = kernels()
            rec["uname"] = fp["uname"]
            d.write_text("kernels.json", public_json(rec))
            d.write_bytes("kernels.npz", _npz_bytes(arrays))
            log(json.dumps({k: v for k, v in rec["transcendental"].items() if isinstance(v, dict)}, indent=1))
            log(json.dumps(rec["blas_lapack"], indent=1))
        elif args.command == "trace":
            world_cf = tuple(x for x in args.world_counterfactual.split(",") if x)
            if any(x not in WORLD_COUNTERFACTUALS for x in world_cf):
                ap.error(f"--world-counterfactual: choose from {WORLD_COUNTERFACTUALS}")
            out, arrays, dumps, decisions = trace(pairs_for(args.pairs), args.forecast_from, args.reference, log,
                                                  inject_harmonics=args.inject_harmonics, world_cf=world_cf)
            out["uname"] = fp["uname"]
            out["label"] = f"{out['label']}; {args.label}" if args.label else out["label"]
            out["pairs_spec"] = args.pairs
            out = _public(out)
            out["self_sha"] = hashlib.sha256(canon(out).encode()).hexdigest()
            d.write_bytes("trace.json.gz", gzip.compress(canon(out).encode(), mtime=0))
            d.write_bytes("forecasts.npz", _npz_bytes(arrays))
            if dumps:
                d.write_bytes("dumps.npz", _npz_bytes(dumps))
            d.write_bytes("decisions.npz", _npz_bytes(decisions))
        elif args.command == "compare":
            if not (args.a and args.b):
                ap.error("compare needs --a and --b")
            cmp = compare_dirs(args.a, args.b)
            d.write_text("comparison.json", public_json(cmp))
            if "trace" in cmp:
                log(json.dumps(cmp["trace"]["summary"], indent=1))
            if "kernels" in cmp:
                k = cmp["kernels"]
                log(json.dumps({"rng_streams_differing": len(k["rng_streams_differing"]),
                                "arrays_differing": {n: s.get("n_diff") for n, s in k["arrays"].items() if s.get("n_diff")},
                                "numpy_vs_libm_differing": k["numpy_vs_libm_differing"], "blas": k["blas_flags"]},
                               indent=1))
        d.write_text("invocation.json", public_json(invocation_record(started_utc=started)))
        d.write_manifest({"command": _public_text(" ".join(sys.argv)), "tool": TOOL_VERSION, "label": args.label,
                          "note": "SIMULATED diagnostic; synthetic data; not real grid data"})
    log(f"wrote {d.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
