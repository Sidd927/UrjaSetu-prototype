"""Stage 5L: the canonical numerical execution profile and its environment manifest (src/urjasetu/lab/canonical_env.py).

What is pinned is checked against what the running process reports, never against a label: a manifest that meets
every pinned property is canonical, and any single deviation (Python, libc, architecture, an environment variable,
numpy's SIMD dispatch, a CPU instruction, the OpenBLAS kernel or thread count, the OpenMP thread count, the image
digest, a package version, the compiled numerical code) is reported by name. The CPU model is recorded, not pinned. The
image definition (docker/canonical-benchmark.Dockerfile) and the hash-pinned wheels (docker/canonical-requirements.txt)
must state exactly the profile's values. SIMULATED context only; no benchmark is run here.

Stage 5M: profile ``-2`` refines the Stage 5L ``-1`` by pinning the mathematical library the process resolves sin, cos,
exp and log to (glibc libm.so.6: its file hash, release, implementation offsets, and that no numerical binary defines
its own). A Stage 5L manifest is re-derived under ``-1``, the profile it recorded, never relabelled ``-2``.
"""

from __future__ import annotations

import copy
import json
import platform
import re
import struct
from pathlib import Path
from typing import Any

import pytest

from urjasetu.lab import canonical_env as ce
from urjasetu.lab import provenance as pv

REPO = Path(__file__).resolve().parents[2]
DOCKERFILE = REPO / "docker" / "canonical-benchmark.Dockerfile"
REQUIREMENTS = REPO / "docker" / "canonical-requirements.txt"
P = ce.CANONICAL_PROFILE
ML = P["math_library"]
STAGE5L_ARCHIVE = REPO / "evidence/stage4-ws01-ws02/stage5l-canonical-benchmark/20261210T153730Z-cb706b68"
STAGE5L_EXECUTION_PROFILE = "138031e06319294025316ae1d848fc7a9ebe0e6fd0ad11c5bebc61f01a53bd05"  # the -1 runs, archived
STAGE5M_MATH_ARCHIVE = REPO / "evidence/stage4-ws01-ws02/stage5m-math-library"  # the measurements the -2 pins come from


def canonical_math_library() -> dict[str, Any]:
    """A math_library section as the canonical container reports it (the pinned values where pinned)."""
    offsets = ML["resolved_offsets"] or {"sin": "0x2a1c0", "cos": "0x29c40", "exp": "0x1b3c0", "log": "0x1d940"}
    n = {"sin": 4289, "cos": 4289, "exp": 4001, "log": 5002}
    return {
        "functions": {f: {"object": "libm.so.6", "offset": offsets[f]} for f in ML["functions"]},
        "provider": ML["provider"], "family": ML["family"], "version": ML["version"],
        "resolved_offsets": dict(offsets), "in_system_directory": True, "mapped_into_process": True,
        "sha256": ML["sha256"] or "5" * 64, "size_bytes": 907560, "libm_like_objects_mapped": ["libm.so.6"],
        "numerical_binaries_math_symbols": {"numpy/_core/_multiarray_umath": {"sin": "imports", "cos": "imports"}},
        "other_definers": list(ML["other_definers"] or []),
        "agreement": {f: {"probe_values": n[f], "numpy_bitwise_equal": n[f], "python_math_bitwise_equal": n[f]}
                      for f in ML["functions"]}}


def canonical_manifest() -> dict[str, Any]:
    """This process's real manifest, with every pinned property set to the profile's value (an x86_64 Zen 4 host in
    the canonical container, as the manifest would report it)."""
    m = copy.deepcopy(ce.environment_manifest(None))
    m["os"].update({"system": "Linux", "libc": list(P["libc"])})
    m["machine"] = P["machine"]
    m["python"]["version"] = P["python"]
    m["packages"].update(P["packages"])
    m["environment"] = {**P["environment"], "URJASETU_CANONICAL_IMAGE": P["image"]}
    m["image"] = {"declared": P["image"], "declared_platform_digest": P["image_platform_digest"]}
    m["numpy"]["dispatch_in_use"] = ["X86_V3"]
    m["cpu"] = {"model_name": "AMD EPYC 9V74 80-Core Processor",
                "flags": sorted({*P["cpu_flags_required"], "sse4_2", "avx512f"})}
    m["thread_pools"] = [
        {"user_api": "blas", "internal_api": "openblas", "architecture": "Haswell", "num_threads": 1, "version": "0.3"},
        {"user_api": "blas", "internal_api": "openblas", "architecture": "Haswell", "num_threads": 1, "version": "0.3"},
        {"user_api": "openmp", "internal_api": "openmp", "architecture": None, "num_threads": 1, "version": None}]
    m["openmp_effective_threads"] = 1
    m["numerical_binaries_sha256"] = P["numerical_binaries_sha256"]
    m["math_library"] = canonical_math_library()
    return m


def test_a_manifest_meeting_every_pinned_property_is_canonical() -> None:
    st = ce.profile_status(canonical_manifest())
    assert st["compatible"] and st["tier"] == "canonical" and st["mismatches"] == {}, st["mismatches"]
    assert st["profile"] == ce.PROFILE_ID and st["cpu_model"].startswith("AMD EPYC")


def _set(path: str, value: Any) -> Any:
    def f(m: dict[str, Any]) -> None:
        *keys, last = path.split(".")
        d = m
        for k in keys:
            d = d[k]
        d[last] = value
    return f


def _pool(i: int, key: str, value: Any) -> Any:
    def f(m: dict[str, Any]) -> None:
        m["thread_pools"][i][key] = value
    return f


def _no_flag(flag: str) -> Any:
    def f(m: dict[str, Any]) -> None:
        m["cpu"]["flags"] = [x for x in m["cpu"]["flags"] if x != flag]
    return f


MUTATIONS = [
    ("python", _set("python.version", "3.12.13")),
    ("libc", _set("os.libc", ["glibc", "2.39"])),
    ("system", _set("os.system", "Darwin")),
    ("machine", _set("machine", "aarch64")),
    ("image_platform_digest", _set("image.declared_platform_digest", None)),
    ("package:numpy", _set("packages.numpy", "2.4.5")),
    ("package:scikit-learn", _set("packages.scikit-learn", "1.7.1")),
    ("env:OMP_NUM_THREADS", _set("environment.OMP_NUM_THREADS", "4")),
    ("env:OPENBLAS_CORETYPE", _set("environment.OPENBLAS_CORETYPE", "SkylakeX")),
    ("env:NPY_DISABLE_CPU_FEATURES", _set("environment.NPY_DISABLE_CPU_FEATURES", "AVX512_ICL")),
    ("env:PYTHONHASHSEED", _set("environment.PYTHONHASHSEED", "random")),
    ("numpy_dispatch_in_use", _set("numpy.dispatch_in_use", ["X86_V3", "X86_V4", "AVX512_ICL"])),
    ("cpu_flags_required", _no_flag("avx2")),
    ("cpu_flags_required", _no_flag("fma")),
    ("openblas", _pool(0, "architecture", "SkylakeX")),
    ("openblas", _pool(1, "num_threads", 4)),
    ("openmp_num_threads", _pool(2, "num_threads", 2)),
    ("openmp_effective_threads", _set("openmp_effective_threads", 2)),
    # Stage 5M, profile -2: the mathematical library
    ("math_library", lambda m: m.pop("math_library")),
    ("math_library", _set("math_library.error", "dlsym found no 'sin' in the process")),
    ("math_library.provider", _set("math_library.provider", "libopenlibm.so.4")),
    ("math_library.family", _set("math_library.family", "musl")),
    ("math_library.version", _set("math_library.version", "2.39")),
    ("math_library.in_system_directory", _set("math_library.in_system_directory", False)),
    ("math_library.mapped_into_process", _set("math_library.mapped_into_process", False)),
    ("math_library.functions", lambda m: m["math_library"]["functions"].pop("log")),
]


@pytest.mark.parametrize(("name", "mutate"), MUTATIONS, ids=[f"{n}-{i}" for i, (n, _) in enumerate(MUTATIONS)])
def test_every_single_deviation_is_detected_and_named(name: str, mutate: Any) -> None:
    m = canonical_manifest()
    mutate(m)
    st = ce.profile_status(m)
    assert not st["compatible"] and st["tier"] == "non-canonical"
    assert name in st["mismatches"], st["mismatches"]


def test_pinned_numerical_binaries_are_enforced_once_pinned() -> None:
    m = canonical_manifest()
    pinned = {**P, "numerical_binaries_sha256": m["numerical_binaries_sha256"]}
    assert ce.profile_status(m, pinned)["compatible"]
    other = {**P, "numerical_binaries_sha256": "0" * 64}
    assert "numerical_binaries_sha256" in ce.profile_status(m, other)["mismatches"]


def test_the_numerical_binaries_are_pinned_to_what_the_canonical_runs_measured() -> None:
    """The pinned hash is the one every canonical process of the archived checkpoint-C run measured, and those
    archived processes still re-derive as canonical under the profile they recorded (-1: the manifests, not their
    claims), with exactly the archived execution profile hash. They are never relabelled -2: they predate the
    math-library section, so under -2 they are not canonical, and that is the only reason."""
    assert re.fullmatch(r"[0-9a-f]{64}", P["numerical_binaries_sha256"])
    manifests = [json.loads(f.read_text()) for f in sorted(STAGE5L_ARCHIVE.glob("*__environment.json"))]
    canonical = [m for m in manifests if m["run_label"].startswith("canonical-")]
    assert len(canonical) == 6  # slots a-e and the A/B job
    for m in canonical:
        assert m["numerical_binaries_sha256"] == P["numerical_binaries_sha256"]
        st1 = ce.profile_status(m, ce.PROFILES[ce.PREVIOUS_PROFILE_ID])
        assert st1["compatible"], (m["run_label"], st1["mismatches"])
        assert st1["profile"] == ce.PREVIOUS_PROFILE_ID and st1["execution_profile_sha256"] == STAGE5L_EXECUTION_PROFILE
        st2 = ce.profile_status(m)
        assert not st2["compatible"] and set(st2["mismatches"]) == {"math_library"}
    assert len({m["cpu"]["model_name"] for m in canonical}) >= 2
    # the deliberately mis-set container and the bare runner: same wheels, still not canonical (under either profile)
    others = [m for m in manifests if not m["run_label"].startswith("canonical-")]
    assert {m["run_label"] for m in others} == {"deliberately-mis-set-omp4", "bare-runner-default",
                                                "bare-runner-profile-variables"}
    assert not any(ce.profile_status(m, prof)["compatible"] for m in others for prof in ce.PROFILES.values())


def test_the_math_library_is_pinned_to_what_the_stage5m_canonical_runs_measured() -> None:
    """Stage 5M A2: every pinned math-library value is exactly what each canonical process of the archived checkpoint-A
    run measured (GitHub run 48624199565, four CPU models), never a guess; those processes are canonical under the
    pinned -2 with one execution profile; and the processes that must not be canonical stay refused, each for its named
    reason (the substituted copy by its location and bytes, the bare runner by its glibc and libm among others)."""
    (archive,) = [p for p in STAGE5M_MATH_ARCHIVE.iterdir() if p.is_dir()]
    manifests = [json.loads(f.read_text()) for f in sorted(archive.glob("*__environment.json"))]
    canonical = [m for m in manifests if m["run_label"].startswith("canonical-")]
    assert len(canonical) == 6  # slots a-e and the A/B job
    pinned = ("provider", "family", "version", "sha256", "resolved_offsets", "other_definers")
    for m in canonical:
        assert {k: m["math_library"][k] for k in pinned} == {k: ML[k] for k in pinned}, m["run_label"]
        st = ce.profile_status(m)
        assert st["profile"] == ce.PROFILE_ID and st["compatible"], (m["run_label"], st["mismatches"])
    assert len({ce.profile_status(m)["execution_profile_sha256"] for m in canonical}) == 1
    assert len({m["cpu"]["model_name"] for m in canonical}) == 4
    others = {m["run_label"]: ce.profile_status(m)["mismatches"] for m in manifests
              if not m["run_label"].startswith("canonical-")}
    assert set(others) == {"deliberately-mis-set-omp4", "deliberately-substituted-libm", "bare-runner-default",
                           "bare-runner-profile-variables"}
    assert all(others.values())
    assert set(others["deliberately-substituted-libm"]) == {"math_library.in_system_directory", "math_library.sha256"}
    assert {"math_library.version", "math_library.sha256"} <= set(others["bare-runner-default"])


def test_profile_2_refines_profile_1_by_the_math_library_only() -> None:
    p1 = ce.PROFILES[ce.PREVIOUS_PROFILE_ID]
    assert ce.PROFILE_ID == "urjasetu-canonical-linux-amd64-2" and P["id"] == ce.PROFILE_ID
    assert ce.PREVIOUS_PROFILE_ID == "urjasetu-canonical-linux-amd64-1" == p1["id"] == P["refines"]
    assert {ce.PREVIOUS_PROFILE_ID: p1, ce.PROFILE_ID: P} == ce.PROFILES
    assert {k: v for k, v in P.items() if k not in ("id", "refines", "math_library")} == {
        k: v for k, v in p1.items() if k != "id"}
    assert "math_library" not in p1 and "refines" not in p1
    assert ML["provider"] == "libm.so.6" and ML["family"] == "glibc" and ML["version"] == P["libc"][1]
    assert tuple(ML["functions"]) == ce.MATH_FUNCTIONS == ("sin", "cos", "exp", "log")


def test_the_math_library_is_part_of_the_profile_2_execution_profile_only() -> None:
    a = canonical_manifest()
    h2 = ce.profile_status(a)["execution_profile_sha256"]
    b = canonical_manifest()
    b["math_library"]["sha256"] = "6" * 64
    assert ce.profile_status(b)["execution_profile_sha256"] != h2
    c = canonical_manifest()
    c["math_library"]["resolved_offsets"] = {**c["math_library"]["resolved_offsets"], "sin": "0x1"}
    assert ce.profile_status(c)["execution_profile_sha256"] != h2
    p1 = ce.PROFILES[ce.PREVIOUS_PROFILE_ID]  # -1 ignores the section: its archived hashes re-derive exactly
    assert ce.profile_status(a, p1)["execution_profile_sha256"] == ce.profile_status(b, p1)["execution_profile_sha256"]


@pytest.mark.parametrize(("key", "value"), [
    ("sha256", "7" * 64),
    ("resolved_offsets", {"sin": "0x1", "cos": "0x2", "exp": "0x3", "log": "0x4"}),
    ("other_definers", ["scipy/special/_ufuncs"]),
])
def test_pinned_math_library_values_are_enforced_once_pinned(key: str, value: Any) -> None:
    m = canonical_manifest()
    pinned = copy.deepcopy(P)
    pinned["math_library"].update({k: m["math_library"][k] for k in ("sha256", "resolved_offsets", "other_definers")})
    pinned["math_library"]["numpy_agrees"] = list(ML["functions"])
    pinned["math_library"]["python_math_agrees"] = list(ML["functions"])
    assert ce.profile_status(m, pinned)["compatible"], ce.profile_status(m, pinned)["mismatches"]
    m["math_library"][key] = value
    st = ce.profile_status(m, pinned)
    assert not st["compatible"] and set(st["mismatches"]) == {f"math_library.{key}"}
    assert st["mismatches"][f"math_library.{key}"]["diagnostic"]


def test_numpy_or_python_disagreeing_with_the_library_is_detected_once_pinned() -> None:
    m = canonical_manifest()
    pinned = copy.deepcopy(P)
    pinned["math_library"].update(numpy_agrees=["cos", "exp", "log", "sin"], python_math_agrees=["cos", "exp", "log",
                                                                                                  "sin"])
    assert ce.profile_status(m, pinned)["compatible"]
    m["math_library"]["agreement"]["exp"]["numpy_bitwise_equal"] -= 1  # numpy used its own SIMD exp somewhere
    st = ce.profile_status(m, pinned)
    assert set(st["mismatches"]) == {"math_library.numpy_agrees"}
    assert st["mismatches"]["math_library.numpy_agrees"]["actual"] == ["cos", "log", "sin"]


def _elf64(symbols: list[tuple[str, int]]) -> bytes:
    """A minimal ELF64 little-endian shared object with only a .dynstr and a .dynsym section."""
    strtab = b"\0" + b"".join(n.encode() + b"\0" for n, _ in symbols)
    offs, pos = [], 1
    for n, _ in symbols:
        offs.append(pos)
        pos += len(n) + 1
    syms = bytes(24) + b"".join(struct.pack("<IBBHQQ", o, 0x12, 0, shndx, 0, 0) for o, (_, shndx) in zip(offs, symbols,
                                                                                                      strict=True))
    str_off = 64
    sym_off = str_off + len(strtab)
    sh_off = sym_off + len(syms)
    header = b"\x7fELF" + bytes([2, 1, 1, 0]) + bytes(8) + struct.pack("<HHIQQQIHHHHHH", 3, 62, 1, 0, 0, sh_off, 0, 64,
                                                                        0, 0, 64, 3, 1)
    sh = (bytes(64)
          + struct.pack("<IIQQQQIIQQ", 0, 3, 0, 0, str_off, len(strtab), 0, 0, 1, 0)
          + struct.pack("<IIQQQQIIQQ", 0, 11, 0, 0, sym_off, len(syms), 1, 1, 8, 24))
    return header + strtab + syms + sh


def test_the_elf_dynamic_symbol_parser(tmp_path: Path) -> None:
    so = tmp_path / "lib.so"
    so.write_bytes(_elf64([("sin", 0), ("cos@GLIBC_2.2.5", 0), ("exp", 7), ("sinf", 0), ("log10", 7)]))
    assert ce.elf_math_symbols(str(so)) == {"sin": "imports", "cos": "imports", "exp": "defines"}
    so.write_bytes(_elf64([("log", 0), ("log", 9)]))  # imported and defined: it defines its own
    assert ce.elf_math_symbols(str(so)) == {"log": "defines"}
    other = tmp_path / "not-elf.so"
    other.write_bytes(b"\xcf\xfa\xed\xfe" + bytes(60))  # a Mach-O header
    assert ce.elf_math_symbols(str(other)) == {}


def test_this_process_math_library_is_resolved_and_attributed() -> None:
    ml = ce.math_library()
    assert not ml.get("error"), ml.get("error")
    assert sorted(ml["functions"]) == sorted(ce.MATH_FUNCTIONS)
    assert len({f["object"] for f in ml["functions"].values()}) == 1 and ml["provider"]
    assert ml["resolved_offsets"] == {k: v["offset"] for k, v in ml["functions"].items()}
    assert set(ml["agreement"]) == set(ce.MATH_FUNCTIONS)
    for a in ml["agreement"].values():
        assert a["probe_values"] > 1000 and 0 <= a["numpy_bitwise_equal"] <= a["probe_values"]
    if platform.system() == "Darwin":
        assert ml["provider"] == "libsystem_m.dylib" and re.fullmatch(r"[0-9a-f-]{36}", ml["uuid"]) and ml["sha256"] is None
    elif platform.system() == "Linux":
        assert re.fullmatch(r"[0-9a-f]{64}", ml["sha256"]) and ml["mapped_into_process"] is True
        assert isinstance(ml["other_definers"], list)
    # only base names: no directory, so no home directory or user name, is ever recorded
    assert "/" not in ml["provider"] and all("/" not in f["object"] for f in ml["functions"].values())
    assert "/" not in json.dumps(ml.get("libm_like_objects_mapped", []))


def test_the_execution_profile_hash_ignores_the_cpu_model_but_not_the_numerics() -> None:
    a = canonical_manifest()
    b = canonical_manifest()
    b["cpu"]["model_name"] = "Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz"
    b["cpu"]["flags"] = [f for f in b["cpu"]["flags"] if f != "avx512f"]
    ha, hb = (ce.profile_status(x)["execution_profile_sha256"] for x in (a, b))
    assert ha == hb  # the same numerical profile on two CPU models
    c = canonical_manifest()
    c["numpy"]["dispatch_in_use"] = ["X86_V3", "X86_V4"]
    assert ce.profile_status(c)["execution_profile_sha256"] != ha


def test_this_process_is_reported_honestly() -> None:
    m, st = ce.current_status("tod-harmonics-canonical-v2")
    in_canonical_container = m["image"]["declared_platform_digest"] == P["image_platform_digest"]
    if not in_canonical_container:
        assert not st["compatible"] and st["mismatches"]
        assert "image_platform_digest" in st["mismatches"]
    if platform.system() != "Linux":
        assert {"system", "libc"} <= set(st["mismatches"])
    assert m["features"]["requested"] == "tod-harmonics-canonical-v2"
    assert set(m["features"]["tables_sha256"]) == {"tod-harmonics-libm-v1", "tod-harmonics-canonical-v2"}
    assert m["code"]["lab_fingerprints"] == pv.FINGERPRINTS
    for k in ("os", "machine", "cpu", "python", "packages", "numpy", "thread_pools", "environment",
              "numerical_binaries", "numerical_binaries_sha256", "image", "code"):
        assert k in m


def test_the_manifest_carries_no_host_name_or_home_directory() -> None:
    text = json.dumps(ce.environment_manifest(None))
    node = platform.node()
    if node and len(node) > 3:
        assert node not in text
    home = str(Path.home())
    if home not in ("", "/", "/root", "/tmp"):
        assert home not in text


# ------------------------------------------------------------------------------------------------ image definition

def _dockerfile_env() -> dict[str, str]:
    text = DOCKERFILE.read_text()
    block = text.split("\nENV ", 1)[1].split("\n\n", 1)[0].replace("\\\n", " ")
    return dict(re.findall(r'([A-Z_]+)=("[^"]*"|\S+)', block))


def test_the_dockerfile_pins_the_profile_image_by_digest() -> None:
    (base,) = re.findall(r"^FROM (\S+)$", DOCKERFILE.read_text(), flags=re.M)
    image, digest = base.split("@")
    assert image == P["image"] and digest == P["image_platform_digest"]
    env = {k: v.strip('"') for k, v in _dockerfile_env().items()}
    assert env["URJASETU_CANONICAL_IMAGE_DIGEST"] == P["image_platform_digest"]
    assert env["URJASETU_CANONICAL_IMAGE"] == P["image"]
    assert env["URJASETU_CANONICAL_PROFILE"] == ce.PROFILE_ID


def test_the_dockerfile_sets_exactly_the_profile_environment() -> None:
    env = {k: v.strip('"') for k, v in _dockerfile_env().items()}
    for k, v in P["environment"].items():
        assert env.get(k) == v, k


def _requirements() -> dict[str, tuple[str, str]]:
    out = {}
    for line in REQUIREMENTS.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            m = re.fullmatch(r"([A-Za-z0-9_.-]+)==(\S+) --hash=sha256:([0-9a-f]{64})", line.strip())
            assert m, f"not an exact, hash-pinned requirement: {line!r}"
            out[m.group(1).lower().replace("_", "-")] = (m.group(2), m.group(3))
    return out


def test_the_canonical_wheels_are_hash_pinned_at_the_constraints_versions() -> None:
    req = _requirements()
    constraints = {}
    for line in (REPO / "constraints.txt").read_text().splitlines():
        if "==" in line and not line.startswith("#"):
            n, v = line.strip().split("==")
            constraints[n.lower().replace("_", "-")] = v
    for name, (version, _) in req.items():
        assert constraints.get(name) == version, name
    for name, version in P["packages"].items():
        assert req[name.lower()][0] == version
    # the lab's whole runtime closure, and nothing for the server, feeder twin or LightGBM
    assert set(req) == {"numpy", "scipy", "scikit-learn", "joblib", "cloudpickle", "threadpoolctl", "pydantic",
                        "pydantic-core", "annotated-types", "typing-extensions", "typing-inspection", "pyyaml"}


def test_the_canonical_wheel_set_is_closed_under_its_declared_dependencies() -> None:
    """The image installs with --no-deps and then runs `pip check`, so a dependency missing from the file breaks the
    build (joblib 1.6 requires cloudpickle). Checked here against the installed distributions' own metadata (the same
    versions, by the test above), with environment markers evaluated for the canonical CPython 3.12 linux x86_64."""
    import importlib.metadata as md

    from packaging.requirements import Requirement

    env = {"extra": "", "sys_platform": "linux", "platform_system": "Linux", "platform_machine": "x86_64",
           "os_name": "posix", "python_version": P["python"].rsplit(".", 1)[0], "python_full_version": P["python"],
           "implementation_name": "cpython", "platform_python_implementation": "CPython"}
    req = _requirements()
    missing = {}
    for name in req:
        deps = [Requirement(r) for r in md.requires(name) or []]
        need = {d.name.lower().replace("_", "-") for d in deps if d.marker is None or d.marker.evaluate(env)}
        if need - set(req):
            missing[name] = sorted(need - set(req))
    assert missing == {}, missing


def test_canonical_env_is_a_harness_module() -> None:
    assert "canonical_env.py" in pv.HARNESS_MODULES  # recorded provenance; not in run_id
