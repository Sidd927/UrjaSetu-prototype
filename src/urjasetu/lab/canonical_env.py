"""Canonical numerical execution profile for benchmarks, and the machine-readable environment manifest (Stage 5L).

Stage 5K showed that identical package VERSIONS do not mean identical numerics: the compiled wheels, the C library's
libm, numpy's run-time SIMD dispatch, the OpenBLAS kernel and its thread count each change last bits. A container
image or a ``linux/amd64`` label alone therefore does not pin the numerical environment. The canonical profile pins
every one of those, and ``profile_status`` checks them on the RUNNING process, from what the libraries report:

* the container image ``python:3.12-slim`` by its linux/amd64 manifest digest (Debian trixie, glibc 2.41, CPython
  3.12.16), declared by the image itself (``docker/canonical-benchmark.Dockerfile``);
* the exact versions AND the SHA-256 of the compiled numerical code (numpy, scipy, scikit-learn extensions and their
  vendored OpenBLAS / libgomp), as installed from the pinned wheels;
* numpy's dispatch: every AVX-512 group (``X86_V4``, ``AVX512_ICL``, ``AVX512_SPR``) disabled, ``X86_V3`` (AVX2/FMA)
  in use, so AVX-512 and AVX2-only CPUs run the same kernels (the Stage 5K "AVX2 emulation", validated there to
  reproduce the Stage 5J Linux benchmark and Linux arm64 exactly);
* OpenBLAS forced to its ``Haswell`` kernel, one OpenBLAS thread and one OpenMP thread;
* a CPU that offers the x86-64-v3 instructions those kernels need (AVX, AVX2, FMA, F16C, BMI1, BMI2, LZCNT, MOVBE).

* (profile ``-2``, Stage 5M) the MATHEMATICAL LIBRARY: the object that ``sin``, ``cos``, ``exp`` and ``log`` actually
  resolve to in the running process (resolved the way the dynamic linker binds them, not guessed from a path), its
  SHA-256 over the real file's bytes, its glibc release, the implementation each function resolves to inside it
  (glibc selects one by CPU features), that the hashed file is the one mapped into the process, that no pinned
  numerical binary defines these functions itself, and whether numpy's and Python's results agree bit for bit with
  that library on a fixed probe set (``math_library``).

Profile ``urjasetu-canonical-linux-amd64-1`` (Stage 5L) stays defined, unchanged, so a manifest recorded under it is
still re-derived exactly as it was (``PROFILES``); ``-2`` refines it: every ``-1`` property is identical and the
mathematical library is added. A ``-1`` manifest has no ``math_library`` section, so it is canonical under ``-1`` and,
correctly, not under ``-2``: an old run is never relabelled.

The CPU model is RECORDED but not pinned: the profile's claim is that CPUs meeting it give identical results, and that
claim is what the Stage 5L canonical-benchmark workflow tests on several GitHub-hosted CPU models. A process that does
not meet the profile is reported as INCOMPATIBLE with every mismatch named; its results are never presented as
canonical. This module records; it never changes the environment. Deployment architecture is a separate decision.
"""

from __future__ import annotations

import contextlib
import copy
import ctypes
import glob
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import struct
import sys
import uuid
from pathlib import Path
from typing import Any

PROFILE_ID = "urjasetu-canonical-linux-amd64-2"
PREVIOUS_PROFILE_ID = "urjasetu-canonical-linux-amd64-1"
MANIFEST_ID = "urjasetu-numerical-environment-2"   # -1 (Stage 5L) had no math_library section
LAB_DIR = Path(__file__).resolve().parent
REPO_ROOT = LAB_DIR.parents[2]
NUMERIC_ENV_PREFIXES = ("OMP_", "OPENBLAS_", "MKL_", "VECLIB_", "NPY_", "KMP_", "GOMP_", "BLIS_", "PYTHONHASHSEED",
                        "URJASETU_CANONICAL_")
# Compiled numerical code whose SHA-256 is pinned (paths relative to site-packages; Linux x86_64 wheels).
PINNED_BINARY_PATTERNS = {
    "numpy": ["_core/_multiarray_umath*.so", "linalg/_umath_linalg*.so", "random/_pcg64*.so", "random/_generator*.so",
              "random/bit_generator*.so", "random/_common*.so", "random/_bounded_integers*.so"],
    "sklearn": ["ensemble/_hist_gradient_boosting/*.so", "_loss/_loss*.so", "utils/_openmp_helpers*.so"],
    "scipy": ["linalg/_flapack*.so", "linalg/_fblas*.so"],
}
VENDORED_LIB_DIRS = ("numpy.libs", "scipy.libs", "scikit_learn.libs")

_PROFILE_1: dict[str, Any] = {
    "id": PREVIOUS_PROFILE_ID,
    "image": "docker.io/library/python:3.12-slim",
    # resolved from the registry on 2026-12-10: the multi-arch index and its linux/amd64 manifest
    "image_index_digest": "sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016",
    "image_platform_digest": "sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217",
    "system": "Linux", "machine": "x86_64", "python": "3.12.16", "libc": ["glibc", "2.41"],
    "packages": {"numpy": "2.4.6", "scipy": "1.18.1", "scikit-learn": "1.7.2", "threadpoolctl": "3.7.0",
                 "joblib": "1.6.0", "pydantic": "2.14.1"},
    "environment": {"NPY_DISABLE_CPU_FEATURES": "X86_V4 AVX512_ICL AVX512_SPR", "OPENBLAS_CORETYPE": "Haswell",
                    "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
                    "PYTHONHASHSEED": "0"},
    "numpy_dispatch_in_use": ["X86_V3"],            # of numpy's x86 dispatch targets, exactly this one is active
    "cpu_flags_required": ["avx", "avx2", "fma", "f16c", "bmi1", "bmi2", "abm", "movbe"],
    "openblas": {"architecture": "Haswell", "num_threads": 1},
    "openmp_num_threads": 1,
    # SHA-256 over the sorted (path, sha256) list of the pinned compiled code (numpy, scipy and scikit-learn
    # extension modules and their vendored OpenBLAS/gfortran/OpenMP libraries), as measured in the canonical image by
    # every process of GitHub run 48550246147 (five benchmarks, the A/B and the profile checks; AMD EPYC 7763, AMD
    # EPYC 9V45, Intel Xeon 6975P-C; Stage 5L checkpoint C, evidence/stage4-ws01-ws02/stage5l-canonical-benchmark/
    # 20261210T153730Z-cb706b68). It pins the wheels' compiled code, not the image: the bare runner's pip-installed
    # wheels give the same value.
    "numerical_binaries_sha256": "7dae6d47c88d7fb746b0225ae482d440a930e9a6db1425babab82a56ba764831",
}

MATH_FUNCTIONS = ("sin", "cos", "exp", "log")
# Directories a system C library is installed in (Debian merged-/usr: /lib is a link to /usr/lib).
SYSTEM_LIBRARY_DIRS = ("/usr/lib/", "/lib/", "/usr/lib64/", "/lib64/")

# Stage 5M: profile -2 = profile -1, unchanged in every property, plus the mathematical library. The library ships in
# the pinned image (glibc 2.41), so it was already fixed by the image digest; -2 measures and pins it in the process.
CANONICAL_PROFILE: dict[str, Any] = {
    **copy.deepcopy(_PROFILE_1),
    "id": PROFILE_ID,
    "refines": PREVIOUS_PROFILE_ID,
    "math_library": {
        "functions": list(MATH_FUNCTIONS),
        # the one object every function resolves to (basename of the real file), in a system library directory
        "provider": "libm.so.6",
        "family": "glibc",
        "version": "2.41",
        # SHA-256 of that real file's bytes, and the implementation (offset in the file's mapping) each function
        # resolves to (glibc selects it by CPU features: the x86-64-v3 variants). Pinned in Stage 5M checkpoint A2
        # from what every canonical process of GitHub run 48624199565 (commit a66e064) measured, identical on AMD
        # EPYC 7763, 9V45 and 9V74 and Intel Xeon 6973P-C; archived in evidence/stage4-ws01-ws02/stage5m-math-library/.
        # Never guessed: a value of None means recorded, not enforced.
        "sha256": "6d567d53e895273ca14a1f9dc164fc6c8d39aed2f60aa46a733c2784228915f3",
        "resolved_offsets": {"cos": "0x81f50", "exp": "0x4f840", "log": "0x4f980", "sin": "0x81740"},
        # pinned numerical binaries that define one of the functions themselves: none (they all import them)
        "other_definers": [],
        # functions whose numpy (float64) and Python results equal the library's bit for bit on the probe set
        "numpy_agrees": ["cos", "exp", "log", "sin"],
        "python_math_agrees": ["cos", "exp", "log", "sin"],
    },
}
PROFILES: dict[str, dict[str, Any]] = {PREVIOUS_PROFILE_ID: _PROFILE_1, PROFILE_ID: CANONICAL_PROFILE}


def _version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _file_sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def numerical_binary_paths() -> dict[str, str]:
    """The compiled numerical code (pinned extension modules and vendored shared libraries): name -> file path."""
    import numpy
    import scipy
    import sklearn

    out: dict[str, str] = {}
    roots = {"numpy": Path(numpy.__file__).parent, "sklearn": Path(sklearn.__file__).parent,
             "scipy": Path(scipy.__file__).parent}
    for pkg, pats in PINNED_BINARY_PATTERNS.items():
        for pat in pats:
            for f in sorted(glob.glob(str(roots[pkg] / pat))):
                out[f"{pkg}/{Path(f).relative_to(roots[pkg]).as_posix()}"] = f
    site = roots["numpy"].parent
    for d in VENDORED_LIB_DIRS:
        libs = site / d
        if libs.is_dir():
            for lib in sorted(libs.iterdir()):
                if lib.is_file():
                    out[f"{d}/{lib.name}"] = str(lib)
    return out


def numerical_binaries() -> dict[str, str]:
    """SHA-256 of the compiled numerical code actually loaded (and of the vendored shared libraries)."""
    return {k: _file_sha(p) for k, p in numerical_binary_paths().items()}


# ------------------------------------------------------------------------------------ the mathematical library

class MathLibraryError(RuntimeError):
    """The mathematical library could not be resolved, read or identified."""


class _DlInfo(ctypes.Structure):
    _fields_ = [("dli_fname", ctypes.c_char_p), ("dli_fbase", ctypes.c_void_p),
                ("dli_sname", ctypes.c_char_p), ("dli_saddr", ctypes.c_void_p)]


def _resolve(name: str) -> tuple[str, int, int]:
    """(object, object base, address) of the definition of ``name`` that the dynamic linker binds in this process's
    global scope: what every extension module's undefined ``name`` resolves to. For a glibc IFUNC symbol (sin, cos, exp
    and log are) ``dlsym`` returns the implementation the resolver selected for this CPU."""
    lib = ctypes.CDLL(None)
    try:
        fn = getattr(lib, name)
    except AttributeError as e:
        raise MathLibraryError(f"{name!r} is not defined in the process's global scope") from e
    addr = ctypes.cast(fn, ctypes.c_void_p).value
    dladdr = lib.dladdr
    dladdr.argtypes = [ctypes.c_void_p, ctypes.POINTER(_DlInfo)]
    dladdr.restype = ctypes.c_int
    info = _DlInfo()
    if not addr or not dladdr(ctypes.c_void_p(addr), ctypes.byref(info)) or not info.dli_fname:
        raise MathLibraryError(f"dladdr could not attribute {name!r} to a loaded object")
    return os.fsdecode(info.dli_fname), int(info.dli_fbase or 0), int(addr)


def _mapped_objects() -> list[str]:
    """Real paths of every file mapped into this process (Linux /proc/self/maps); empty elsewhere."""
    out: set[str] = set()
    with contextlib.suppress(OSError):
        for line in Path("/proc/self/maps").read_text().splitlines():
            parts = line.split(maxsplit=5)
            if len(parts) == 6 and parts[5].startswith("/"):
                out.add(os.path.realpath(parts[5].removesuffix(" (deleted)")))
    return sorted(out)


def _macho_uuid(install_name: str) -> str | None:
    """LC_UUID of a loaded Mach-O image (macOS system libraries live in the dyld shared cache, with no file to hash)."""
    lib = ctypes.CDLL(None)
    lib._dyld_image_count.restype = ctypes.c_uint32
    lib._dyld_get_image_name.restype = ctypes.c_char_p
    lib._dyld_get_image_name.argtypes = [ctypes.c_uint32]
    lib._dyld_get_image_header.restype = ctypes.c_void_p
    lib._dyld_get_image_header.argtypes = [ctypes.c_uint32]
    for i in range(lib._dyld_image_count()):
        if os.fsdecode(lib._dyld_get_image_name(i) or b"") != install_name:
            continue
        h = lib._dyld_get_image_header(i)
        magic, _cpu, _sub, _type, ncmds = struct.unpack("<IiiII", ctypes.string_at(h, 20))
        off = 32 if magic == 0xFEEDFACF else 28
        for _ in range(ncmds):
            cmd, size = struct.unpack("<II", ctypes.string_at(h + off, 8))
            if cmd == 0x1B:  # LC_UUID
                return str(uuid.UUID(bytes=ctypes.string_at(h + off + 8, 16)))
            off += size
    return None


def elf_math_symbols(path: str) -> dict[str, str]:
    """For an ELF64 little-endian shared object: which of ``MATH_FUNCTIONS`` its dynamic symbol table IMPORTS (undefined,
    bound by the dynamic linker at run time) or DEFINES (its own implementation). Not an ELF64 LE file: {}."""
    data = Path(path).read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return {}
    shoff, = struct.unpack_from("<Q", data, 0x28)
    shentsize, shnum = struct.unpack_from("<HH", data, 0x3A)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize) for i in range(shnum)]
    out: dict[str, str] = {}
    for _name, sh_type, _flags, _addr, off, size, link, _info, _align, ent in sections:
        if sh_type != 11 or not ent:  # SHT_DYNSYM
            continue
        stroff = sections[link][4]
        for j in range(size // ent):
            st_name, _st_info, _other, st_shndx = struct.unpack_from("<IBBH", data, off + j * ent)
            end = data.index(b"\0", stroff + st_name)
            base = data[stroff + st_name:end].decode(errors="replace").split("@")[0]
            if base in MATH_FUNCTIONS:
                kind = "defines" if st_shndx != 0 else "imports"
                out[base] = "defines" if out.get(base) == "defines" else kind
    return out


def _probe_inputs() -> dict[str, Any]:
    import numpy as np

    harm = [2 * np.pi * h * np.arange(96) / 96 for h in (1, 2, 3)]  # exactly the v1 harmonic arguments
    trig = np.concatenate([np.linspace(-60.0, 60.0, 4001), *harm])
    return {"sin": trig, "cos": trig, "exp": np.linspace(-30.0, 30.0, 4001),
            "log": np.concatenate([np.logspace(-12, 12, 4001), np.linspace(0.5, 2.0, 1001)])}


def _agreement(functions: dict[str, Any]) -> dict[str, Any]:
    """Whether numpy's float64 ufunc and Python's ``math`` give exactly the resolved library's bits on a fixed probe
    set. numpy may use its own SIMD implementation for some functions on some CPUs; this measures it, it never assumes
    every package uses the library."""
    import math

    import numpy as np

    out: dict[str, Any] = {}
    for name, x in _probe_inputs().items():
        f = functions.get(name)
        if not f or "address" not in f:
            continue
        c = ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_double)(f["address"])
        ref = np.array([c(float(v)) for v in x], dtype=np.float64).view(np.uint64)
        npy = getattr(np, name)(x).view(np.uint64)
        py = np.array([getattr(math, name)(float(v)) for v in x], dtype=np.float64).view(np.uint64)
        out[name] = {"probe_values": int(x.size), "numpy_bitwise_equal": int(np.sum(npy == ref)),
                     "python_math_bitwise_equal": int(np.sum(py == ref))}
    return out


def math_library() -> dict[str, Any]:
    """The mathematical library this process ACTUALLY uses for ``MATH_FUNCTIONS``, resolved at run time.

    Linux: the real file behind the resolved object, its SHA-256 (the bytes, not a link or a name), its glibc release,
    each function's implementation offset, whether the file is mapped into the process, every other libm-like object
    mapped, and which pinned numerical binaries import or define the functions. macOS: the library's install name and
    image UUID (it lives in the dyld shared cache; there is no file to hash, and the OS build identifies it). Both:
    whether numpy and Python agree with the library bit for bit on a fixed probe set. Only base names are recorded,
    never a home directory or user name. A failure is recorded as ``error`` (and is a profile mismatch), never hidden.
    """
    out: dict[str, Any] = {"functions": {}}
    try:
        for name in MATH_FUNCTIONS:
            obj, base, addr = _resolve(name)
            out["functions"][name] = {"object": obj, "offset": hex(addr - base), "address": addr}
    except (MathLibraryError, OSError, AttributeError) as e:
        out["error"] = str(e)
    objects = sorted({f["object"] for f in out["functions"].values()})
    if len(objects) > 1:
        out["error"] = f"the functions resolve to different objects: {[Path(o).name for o in objects]}"
    with contextlib.suppress(Exception):  # recorded when available; a failure here is reported below, not raised
        out["agreement"] = _agreement(out["functions"])
    if objects:
        obj = objects[0]
        real = os.path.realpath(obj)
        out["provider"] = Path(real).name
        out["resolved_offsets"] = {k: v["offset"] for k, v in out["functions"].items()}
        if sys.platform == "darwin":
            out["install_name"] = obj
            out["uuid"] = _macho_uuid(obj)
            out["sha256"] = None
            out["sha256_note"] = ("macOS system libraries live in the dyld shared cache: there is no file to hash; the "
                                  "image UUID and the OS build identify the library")
        else:
            out["in_system_directory"] = real.startswith(SYSTEM_LIBRARY_DIRS)
            try:
                out["sha256"] = _file_sha(real)
                out["size_bytes"] = os.path.getsize(real)
            except OSError as e:
                out["sha256"] = None
                out["error"] = f"the resolved library cannot be read: {e.strerror}"
            mapped = _mapped_objects()
            out["mapped_into_process"] = real in mapped
            out["libm_like_objects_mapped"] = sorted(
                {Path(m).name + ("" if m.startswith(SYSTEM_LIBRARY_DIRS) else " (outside the system directories)")
                 for m in mapped if re.match(r"^libm(vec)?[.-]", Path(m).name)})
            libc = platform.libc_ver()
            out["family"], out["version"] = (libc[0], libc[1]) if libc[0] else (None, None)
            users: dict[str, dict[str, str]] = {}
            with contextlib.suppress(Exception):
                for key, path in numerical_binary_paths().items():
                    syms = elf_math_symbols(path)
                    if syms:
                        users[key] = syms
            out["numerical_binaries_math_symbols"] = users
            out["other_definers"] = sorted(k for k, syms in users.items() if "defines" in syms.values())
    for f in out["functions"].values():
        f["object"] = Path(f["object"]).name
        f.pop("address", None)
    return out


def _cpu() -> dict[str, Any]:
    info: dict[str, Any] = {"cpu_count": os.cpu_count()}
    if hasattr(os, "sched_getaffinity"):
        info["affinity_cpus"] = len(os.sched_getaffinity(0))
    text = ""
    with contextlib.suppress(OSError):
        text = Path("/proc/cpuinfo").read_text()
    first = text.split("\n\n")[0]
    for line in first.splitlines():
        if ":" in line:
            k, v = (s.strip() for s in line.split(":", 1))
            if k in ("vendor_id", "model name", "cpu family", "model", "stepping", "microcode", "CPU implementer",
                     "CPU part"):
                info[k.replace(" ", "_")] = v
            elif k in ("flags", "Features"):
                info["flags"] = sorted(v.split())
    if sys.platform == "darwin":
        import subprocess

        for k in ("machdep.cpu.brand_string",):
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                info[k] = subprocess.run(["sysctl", "-n", k], capture_output=True, text=True, timeout=10).stdout.strip()
    return info


def _os_release() -> dict[str, str]:
    out: dict[str, str] = {}
    with contextlib.suppress(OSError):
        for line in Path("/etc/os-release").read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                if k in ("PRETTY_NAME", "ID", "VERSION_ID", "VERSION_CODENAME"):
                    out[k] = v.strip('"')
    return out


def _numpy_dispatch() -> dict[str, Any]:
    import numpy
    from numpy._core._multiarray_umath import __cpu_baseline__, __cpu_dispatch__, __cpu_features__

    cfg: Any
    try:
        cfg = numpy.show_config(mode="dicts")
    except Exception as e:  # pragma: no cover - recorded, not fatal
        cfg = f"unavailable: {e}"
    return {"baseline": list(__cpu_baseline__), "dispatch": list(__cpu_dispatch__),
            "dispatch_in_use": [f for f in __cpu_dispatch__ if __cpu_features__.get(f)],
            "features_available": sorted(k for k, v in __cpu_features__.items() if v),
            "build": cfg if isinstance(cfg, str) else {k: cfg.get(k) for k in ("Compilers", "Build Dependencies",
                                                                               "Machine Information")}}


def _thread_pools() -> list[dict[str, Any]]:
    from threadpoolctl import threadpool_info

    keep = ("user_api", "internal_api", "version", "architecture", "num_threads", "threading_layer", "prefix")
    return [{k: i.get(k) for k in keep} for i in threadpool_info()]


def _public(s: str) -> str:
    home = str(Path.home())
    return s.replace(home, "~") if home not in ("", "/", "/root", "/tmp") else s


def environment_manifest(harmonic_features: str | None = None) -> dict[str, Any]:
    """Everything that can change the benchmark's numerics, as reported by the running process. No host name; the
    home directory is written as ``~``."""
    from sklearn.utils._openmp_helpers import _openmp_effective_n_threads

    from .provenance import FINGERPRINTS, git_record
    from .time_features import TIME_FEATURE_VERSIONS, table_sha256

    binaries = numerical_binaries()
    presets = sorted((REPO_ROOT / "scenarios").glob("*.yaml"))
    m: dict[str, Any] = {
        "manifest": MANIFEST_ID,
        "label": "provenance of SIMULATED benchmark runs on synthetic data",
        "os": {"system": platform.system(), "release": platform.release(), "version": platform.version(),
               "os_release": _os_release(), "libc": list(platform.libc_ver()),
               "in_container": Path("/.dockerenv").exists() or bool(os.environ.get("URJASETU_CANONICAL_IMAGE"))},
        "machine": platform.machine(), "cpu": _cpu(),
        "python": {"version": platform.python_version(), "implementation": platform.python_implementation(),
                   "compiler": platform.python_compiler(), "build": list(platform.python_build())},
        "packages": {k: _version(k) for k in ("numpy", "scipy", "scikit-learn", "threadpoolctl", "joblib", "pydantic",
                                              "pandas", "PyYAML", "lightgbm")},
        "numpy": _numpy_dispatch(),
        "thread_pools": _thread_pools(), "openmp_effective_threads": int(_openmp_effective_n_threads()),
        "environment": {k: v for k, v in sorted(os.environ.items()) if k.startswith(NUMERIC_ENV_PREFIXES)},
        "numerical_binaries": binaries,
        "numerical_binaries_sha256": hashlib.sha256(json.dumps(sorted(binaries.items())).encode()).hexdigest(),
        "math_library": math_library(),
        "image": {"declared": os.environ.get("URJASETU_CANONICAL_IMAGE"),
                  "declared_platform_digest": os.environ.get("URJASETU_CANONICAL_IMAGE_DIGEST")},
        "features": {"requested": harmonic_features,
                     "tables_sha256": {v: table_sha256(v) for v in TIME_FEATURE_VERSIONS}},
        "code": {"lab_fingerprints": FINGERPRINTS, **git_record(),
                 "github_sha": os.environ.get("GITHUB_SHA"),
                 "constraints_txt_sha256": _sha_or_none(REPO_ROOT / "constraints.txt"),
                 "presets_sha256": hashlib.sha256(b"".join(p.name.encode() + b"\0" + p.read_bytes() for p in presets))
                 .hexdigest()},
    }
    return json.loads(_public(json.dumps(m)))


def _sha_or_none(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def profile_status(manifest: dict[str, Any], profile: dict[str, Any] = CANONICAL_PROFILE) -> dict[str, Any]:
    """Whether ``manifest`` is the canonical execution profile. Every mismatch is named; nothing is inferred."""
    mm: dict[str, Any] = {}

    def need(key: str, expected: Any, actual: Any) -> None:
        if expected != actual:
            mm[key] = {"expected": expected, "actual": actual}

    need("system", profile["system"], manifest["os"]["system"])
    need("machine", profile["machine"], manifest["machine"])
    need("python", profile["python"], manifest["python"]["version"])
    need("libc", profile["libc"], manifest["os"]["libc"])
    need("image_platform_digest", profile["image_platform_digest"], manifest["image"]["declared_platform_digest"])
    for k, v in profile["packages"].items():
        need(f"package:{k}", v, manifest["packages"].get(k))
    for k, v in profile["environment"].items():
        need(f"env:{k}", v, manifest["environment"].get(k))
    need("numpy_dispatch_in_use", profile["numpy_dispatch_in_use"],
         [f for f in manifest["numpy"]["dispatch_in_use"] if f.startswith(("X86_", "AVX512"))])
    flags = set(manifest["cpu"].get("flags") or [])
    missing = [f for f in profile["cpu_flags_required"] if f not in flags]
    if missing:
        mm["cpu_flags_required"] = {"expected": profile["cpu_flags_required"], "missing": missing}
    blas = [p for p in manifest["thread_pools"] if p.get("internal_api") == "openblas"]
    need("openblas", [profile["openblas"]] * max(len(blas), 1),
         [{"architecture": p.get("architecture"), "num_threads": p.get("num_threads")} for p in blas] or None)
    omp = sorted({p.get("num_threads") for p in manifest["thread_pools"] if p.get("user_api") == "openmp"})
    need("openmp_num_threads", [profile["openmp_num_threads"]], omp)
    need("openmp_effective_threads", profile["openmp_num_threads"], manifest["openmp_effective_threads"])
    if profile.get("numerical_binaries_sha256") is not None:
        need("numerical_binaries_sha256", profile["numerical_binaries_sha256"], manifest["numerical_binaries_sha256"])
    if "math_library" in profile:
        _math_library_status(profile["math_library"], manifest.get("math_library"), mm)
    signature = {"system": manifest["os"]["system"], "libc": manifest["os"]["libc"], "machine": manifest["machine"],
                 "python": manifest["python"]["version"], "packages": manifest["packages"],
                 "binaries": manifest["numerical_binaries_sha256"],
                 "dispatch_in_use": manifest["numpy"]["dispatch_in_use"],
                 "blas": sorted([str(p.get("internal_api")), str(p.get("architecture")), str(p.get("num_threads"))]
                                for p in manifest["thread_pools"]),
                 "openmp": manifest["openmp_effective_threads"],
                 "env": {k: manifest["environment"].get(k) for k in profile["environment"]}}
    if "math_library" in profile:  # -2 only, so a -1 manifest re-derives the -1 execution profile hash exactly
        ml = manifest.get("math_library") or {}
        signature["math_library"] = {k: ml.get(k) for k in ("provider", "sha256", "resolved_offsets")}
    return {"profile": profile["id"], "compatible": not mm,
            "tier": "canonical" if not mm else "non-canonical",
            "mismatches": mm,
            # what determines the numerics, as observed (equal on every compatible host; the CPU model is not in it)
            "execution_profile_sha256": hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest(),
            "cpu_model": manifest["cpu"].get("model_name") or manifest["cpu"].get("machdep.cpu.brand_string"),
            "note": "canonical = every pinned property observed in the running process; the CPU model is recorded, "
                    "not pinned. Results of a non-canonical process are never presented as canonical"}


def _math_library_status(pin: dict[str, Any], ml: dict[str, Any] | None, mm: dict[str, Any]) -> None:
    """Every math-library property the profile pins, each mismatch named with an actionable diagnostic."""
    if not ml:
        mm["math_library"] = {"expected": "a math_library section", "actual": "absent",
                              "diagnostic": "this manifest predates profile -2 (or the library could not be "
                                            "introspected); it cannot be canonical under -2"}
        return
    if ml.get("error"):
        mm["math_library"] = {"expected": "the library resolved and readable", "actual": ml["error"],
                              "diagnostic": "the mathematical library is missing, unreadable or not attributable"}
    if sorted(ml.get("functions", {})) != sorted(pin["functions"]):
        mm["math_library.functions"] = {"expected": pin["functions"], "actual": sorted(ml.get("functions", {}))}
    for key in ("provider", "family", "version"):
        if ml.get(key) != pin[key]:
            mm[f"math_library.{key}"] = {"expected": pin[key], "actual": ml.get(key)}
    if ml.get("in_system_directory") is not True:
        mm["math_library.in_system_directory"] = {
            "expected": True, "actual": ml.get("in_system_directory"),
            "diagnostic": "the functions resolve to a library outside the system directories (LD_LIBRARY_PATH, "
                          "LD_PRELOAD or a bundled copy?)"}
    if ml.get("mapped_into_process") is not True:
        mm["math_library.mapped_into_process"] = {"expected": True, "actual": ml.get("mapped_into_process"),
                                                  "diagnostic": "the hashed file is not the one mapped"}
    for key, diag in (("sha256", "the library binary differs from the pinned one"),
                      ("resolved_offsets", "the functions resolve to other implementations (CPU features, or "
                                           "another build)"),
                      ("other_definers", "a numerical binary defines its own sin/cos/exp/log"),
                      ("numpy_agrees", "numpy no longer agrees with the library on the probe set"),
                      ("python_math_agrees", "Python's math module no longer agrees with the library")):
        if pin.get(key) is None:
            continue  # recorded, not pinned
        agreement = key in ("numpy_agrees", "python_math_agrees")
        actual = _agreeing(ml, key) if agreement else ml.get(key)
        expected = sorted(pin[key]) if agreement else pin[key]
        if actual != expected:
            mm[f"math_library.{key}"] = {"expected": expected, "actual": actual, "diagnostic": diag}


def _agreeing(ml: dict[str, Any], key: str) -> list[str]:
    field = "numpy_bitwise_equal" if key == "numpy_agrees" else "python_math_bitwise_equal"
    return sorted(f for f, a in (ml.get("agreement") or {}).items() if a.get(field) == a.get("probe_values"))


def current_status(harmonic_features: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    m = environment_manifest(harmonic_features)
    return m, profile_status(m)
