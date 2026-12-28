"""WS-01: moving execution and measurement out of runner.py changes nothing (Stage 4 v1.3, 02 D.3, REQ-REG-02).

The fixture was captured by running the PRISTINE 878e182 code (before any WS-01 change): per-section SHA-256 of every
legacy top-level bundle section plus the non-volatile meta fields, for the five legacy-projection presets at seed
20261121 and for the small test configuration. Equality here means execution order, seeds, random-stream consumption,
floating-point results and legacy outputs are all unchanged.

The fixture predates Stage 5L, so it is the HISTORICAL v1 time-of-day features; since Stage 5M v2 is the default for
new runs, every comparison here requests v1 explicitly.

Platform policy (DEC-12, REQ-REG-04; Stage 5B F-01; Stage 5M identity). The fixture was captured on the pinned
reference identity (``provenance.REFERENCE_IDENTITY``: macOS arm64, Python 3.12, numpy 2.4.6, scipy 1.18.1,
scikit-learn 1.7.2, the compiled numerical code and math library, no numeric runtime variables, and the macOS version
and build). There the comparison is a STRICT assertion of every section hash. On any other platform floating-point results legitimately
differ (the published Linux subset differs in 320 of 690 values), so the comparison is REPORT-ONLY: the differing
sections are reported as a warning and as a test property, and only platform-independent facts are asserted (the same
legacy sections exist and the configuration-derived meta fields are identical). The pytest session header states which
mode ran. The reference mode can never be weakened by an option or an environment variable.
"""

from __future__ import annotations

import hashlib
import json
import warnings
from pathlib import Path
from typing import Any

import pytest

from conftest import historical_v1
from urjasetu.lab.config import load_preset
from urjasetu.lab.orchestration import execute_pair, execute_replicates, seed_sequence
from urjasetu.lab.provenance import reference_platform_status
from urjasetu.lab.runner import replicate, run_scenario

REPO = Path(__file__).resolve().parents[2]
REF = json.loads((Path(__file__).parent / "fixtures" / "legacy_projection_878e182.json").read_text())
META_KEEP = ("scenario", "description", "seed", "config_hash", "mode", "provenance")


def canon(x: Any) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


PLATFORM = reference_platform_status()


def projection_report(b: dict[str, Any], ref: dict[str, Any]) -> dict[str, Any]:
    """Compare a bundle's legacy projection with the reference fixture; never raises."""
    missing = [k for k in ref["top_level_keys"] if k not in b]
    diff = [k for k in ref["top_level_keys"] if k in b and canon(b[k]) != ref["sections"][k]]
    meta = {k: b["meta"].get(k) for k in META_KEEP}
    proj = canon({"sections": {k: canon(b[k]) for k in ref["top_level_keys"] if k in b}, "meta": ref["meta"]})
    return {"missing_sections": missing, "differing_sections": diff, "meta_equal": meta == ref["meta"],
            "projection_equal": proj == ref["projection_sha256"]}


def local_projection(b: dict[str, Any], ref: dict[str, Any]) -> dict[str, Any]:
    """The legacy projection of bundle ``b`` in the fixture's layout (same keys and hashing as the audited fixture)."""
    keys = list(ref["top_level_keys"])
    sections = {k: canon(b[k]) for k in keys}
    meta = {k: b["meta"].get(k) for k in META_KEEP}
    return {"top_level_keys": keys, "sections": sections, "meta": meta,
            "projection_sha256": canon({"sections": sections, "meta": meta})}


def check_legacy_projection(b: dict[str, Any], ref: dict[str, Any], strict: bool | None = None,
                            record: Any = None) -> dict[str, Any]:
    """STRICT on the reference platform; REPORT-ONLY elsewhere (platform-independent facts still asserted)."""
    rep = projection_report(b, ref)
    strict = PLATFORM["is_reference"] if strict is None else strict
    assert not rep["missing_sections"], f"legacy sections missing: {rep['missing_sections']}"
    assert rep["meta_equal"], "configuration-derived meta fields changed"
    if strict:
        assert not rep["differing_sections"], f"legacy sections changed: {rep['differing_sections']}"
        assert rep["projection_equal"]
    elif rep["differing_sections"]:
        warnings.warn(f"REPORT-ONLY (non-reference platform {PLATFORM['actual']}): legacy sections differ from the "
                      f"reference fixture: {rep['differing_sections']}", stacklevel=2)
    if record is not None:
        record("legacy_projection_mode", "STRICT" if strict else "REPORT-ONLY")
        record("legacy_projection_differing_sections", ",".join(rep["differing_sections"]))
    return rep


def assert_legacy_projection(b: dict[str, Any], ref: dict[str, Any]) -> None:
    check_legacy_projection(b, ref)


def test_fixture_is_from_the_audited_commit() -> None:
    assert REF["reference_commit"].startswith("878e182")


def test_small_config_legacy_projection_exact(bundle_v1, record_property) -> None:  # type: ignore[no-untyped-def]
    check_legacy_projection(bundle_v1, REF["small_cfg_4242"], record=record_property)


@pytest.mark.parametrize("preset", sorted(REF["presets"]))
def test_preset_legacy_projection_exact(preset: str, record_property) -> None:  # type: ignore[no-untyped-def]
    b = run_scenario(historical_v1(load_preset(preset)).model_copy(update={"seed": 20261121}))
    check_legacy_projection(b, REF["presets"][preset], record=record_property)


def test_the_default_v2_differs_from_the_historical_fixture_only_by_its_version(bundle) -> None:  # type: ignore[no-untyped-def]
    """Stage 5M: a default (v2) run is NOT the historical configuration: its config_hash (hence run_id) differs from
    the fixture's, so it can never be mistaken for a v1 result; every legacy section is still present."""
    rep = projection_report(bundle, REF["small_cfg_4242"])
    assert not rep["missing_sections"] and not rep["meta_equal"] and not rep["projection_equal"]
    assert bundle["meta"]["config_hash"] != REF["small_cfg_4242"]["meta"]["config_hash"]
    assert bundle["meta"]["versions"]["forecast_harmonic_features"] == "tod-harmonics-canonical-v2"


def test_reference_mode_is_strict_and_report_only_mode_reports(bundle_v1) -> None:  # type: ignore[no-untyped-def]
    """The gate is real in both directions: strict mode fails on a changed legacy section; report-only mode reports
    the same change without failing, but still fails on a missing section or changed configuration meta."""
    import copy

    # The gate's logic is tested against a projection of THIS platform's own bundle (Stage 5J): off the reference Mac the
    # simulated values differ from the Mac fixture everywhere, so the fixture could not show that only the injected
    # change is reported. On the reference platform the local projection must equal the audited fixture.
    ref = local_projection(bundle_v1, REF["small_cfg_4242"])
    if PLATFORM["is_reference"]:
        assert ref == {k: REF["small_cfg_4242"][k] for k in ref}
    changed = copy.deepcopy(bundle_v1)
    changed["ledger"]["avoided"]["critical_interruption_household_hours"] += 0.001
    with pytest.raises(AssertionError, match="legacy sections changed"):
        check_legacy_projection(changed, ref, strict=True)
    with pytest.warns(UserWarning, match="REPORT-ONLY"):
        rep = check_legacy_projection(changed, ref, strict=False)
    assert rep["differing_sections"] == ["ledger"]
    del changed["ledger"]
    with pytest.raises(AssertionError, match="missing"):
        check_legacy_projection(changed, ref, strict=False)
    meta_changed = copy.deepcopy(bundle_v1)
    meta_changed["meta"]["config_hash"] = "x"
    with pytest.raises(AssertionError, match="meta"):
        check_legacy_projection(meta_changed, ref, strict=False)


IDENTITY_MUTATIONS = [
    ("system", "Linux"), ("machine", "x86_64"), ("python", "3.13"), ("numpy", "2.5.0"), ("scipy", "1.19.0"),
    ("scikit-learn", "1.8.0"), ("numerical_binaries_sha256", "0" * 64),
    ("math_library", "libsystem_m.dylib 00000000-0000-0000-0000-000000000000"),
    ("numeric_runtime_variables", {"OMP_NUM_THREADS": "1", "VECLIB_MAXIMUM_THREADS": "1"}),
    ("os_version", "26.7.2"), ("os_build", "25H999"), ("kernel_release", "26.0.0")]


@pytest.mark.parametrize("field, value", IDENTITY_MUTATIONS, ids=[f for f, _ in IDENTITY_MUTATIONS])
def test_any_single_identity_mismatch_makes_the_run_non_reference(field: str, value: Any,
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    """Stage 5D, extended in Stage 5M: starting from a fully matching identity, changing ANY ONE pinned field - of the
    platform, the numerical environment or the OS build tier - flips the classification to non-reference, names that
    field and that tier only."""
    import copy

    from urjasetu.lab import provenance as pv

    actual = copy.deepcopy(pv.REFERENCE_PLATFORM)
    monkeypatch.setattr(pv, "observed_identity", lambda: actual)
    st = pv.reference_platform_status()
    assert st["is_reference"] is True and st["mismatches"] == {} and st["scheme"] == pv.REFERENCE_IDENTITY_SCHEME
    actual[field] = value
    st = pv.reference_platform_status()
    assert st["is_reference"] is False and set(st["mismatches"]) == {field}
    (tier,) = [t for t, fields in pv.REFERENCE_IDENTITY.items() if field in fields]
    assert st["tiers"][tier]["mismatches"] == [field]
    assert all(st["tiers"][t]["compatible"] for t in st["tiers"] if t != tier)


def test_an_unrecorded_identity_field_is_never_assumed_to_match() -> None:
    from urjasetu.lab import provenance as pv

    for field in pv.REFERENCE_PLATFORM:
        partial = {k: v for k, v in pv.REFERENCE_PLATFORM.items() if k != field}
        c = pv.classify_identity(partial)
        assert c["verdict"] == "unverifiable" and c["not_recorded"] == [field] and not c["mismatches"]
    assert pv.classify_identity({})["verdict"] == "unverifiable"
    assert pv.classify_identity(dict(pv.REFERENCE_PLATFORM))["verdict"] == "reference"


def test_the_identity_tiers_partition_the_pinned_fields() -> None:
    from urjasetu.lab import provenance as pv

    tiers = pv.REFERENCE_IDENTITY
    assert set(tiers) == {"platform", "numerical_environment", "os_build"}
    assert {"os_version", "os_build"} <= set(tiers["os_build"])  # Stage 5M owner decision 2
    assert {"numerical_binaries_sha256", "math_library", "numeric_runtime_variables"} <= set(
        tiers["numerical_environment"])
    flat = [k for fields in tiers.values() for k in fields]
    assert len(flat) == len(set(flat)) and {k: v for f in tiers.values() for k, v in f.items()} == pv.REFERENCE_PLATFORM


def test_the_observed_identity_is_read_from_the_running_process() -> None:
    import importlib.metadata
    import os
    import platform

    from urjasetu.lab import provenance as pv

    a = pv.observed_identity()
    assert set(a) == set(pv.REFERENCE_PLATFORM)
    assert (a["system"], a["machine"], a["kernel_release"]) == (platform.system(), platform.machine(), platform.release())
    assert a["numpy"] == importlib.metadata.version("numpy")
    assert a["numeric_runtime_variables"] == {k: v for k, v in os.environ.items()
                                              if k.startswith(pv.NUMERIC_RUNTIME_PREFIXES)}
    if platform.system() == "Darwin":
        assert a["os_version"] == platform.mac_ver()[0] and a["os_build"] and a["math_library"].startswith(
            "libsystem_m.dylib ")


ARCHIVE = REPO / "evidence" / "stage4-ws01-ws02"
OLD_POLICY = ("system", "machine", "python", "numpy", "scipy", "scikit-learn")  # the pre-Stage 5M six fields


@pytest.mark.parametrize("record, verdict, old_policy_reference, mismatches", [
    # the reference Mac's own Stage 5K trace: nothing differs, but the build and binary hashes were not recorded
    ("stage5k-mac-reference/20261210T064151Z-377e151c/runs__stage5k_diagnostics__20261210T063718Z-d40b63fe__"
     "fingerprint.json", "unverifiable", True, []),
    # GitHub macOS arm64 runners: bit-identical wheels, same six fields, yet numerically different (Stage 5K) - the
    # old policy called them reference; the OS version and kernel now exclude them
    ("stage5k-platform-divergence/20261210T105956Z-9a65fb71/external__r1-macos-arm64-light-kernels-vs-mac."
     "20261210T064642Z-a8a9049e__fingerprint.json", "not reference", True, ["kernel_release", "os_version"]),
    ("stage5l-canonical-benchmark/20261210T153730Z-cb706b68/external__20261210T124457Z-86feb730__fingerprint.json",
     "not reference", True, ["kernel_release", "os_version"]),
    # the reference Mac with thread variables set: a numeric runtime variable now excludes it
    ("stage5k-platform-divergence/20261210T105956Z-9a65fb71/external__mac-reference-mac-subset-a-veclib-maximum-"
     "threads-1-omp-num-threads-1.20261210T100752Z-ebbc9b44__fingerprint.json", "not reference", True,
     ["numeric_runtime_variables"]),
    ("stage5k-platform-divergence/20261210T105956Z-9a65fb71/external__r2-macos-x86-64-medium-kernels-vs-mac."
     "20261210T100645Z-6082cab5__fingerprint.json", "not reference", False, ["kernel_release", "machine", "os_version"]),
    ("stage5k-platform-divergence/20261210T105956Z-9a65fb71/external__r1-linux-x86-64-native-all-kernels-vs-mac."
     "20261210T064648Z-8e63b86b__fingerprint.json", "not reference", False, ["kernel_release", "machine", "system"]),
], ids=["reference-mac-5k", "macos-arm64-26.7.2", "macos-arm64-15.8.2", "reference-mac-thread-vars", "macos-x86_64",
        "linux-x86_64"])
def test_archived_records_under_the_old_and_the_new_identity_policy(record: str, verdict: str,
                                                                    old_policy_reference: bool,
                                                                    mismatches: list[str]) -> None:
    """Stage 5M decision 2, tested against archived Mac and Linux evidence (read only, never modified)."""
    from urjasetu.lab import provenance as pv

    rec = json.loads((ARCHIVE / record).read_text())
    ident = pv.identity_from_record(rec)
    assert all(ident.get(k) == pv.REFERENCE_PLATFORM[k] for k in OLD_POLICY) is old_policy_reference
    c = pv.classify_identity(ident)
    assert c["verdict"] == verdict and sorted(c["mismatches"]) == mismatches


def test_a_published_benchmark_record_is_classified_without_relabelling() -> None:
    from urjasetu.lab import provenance as pv

    mac_5j = json.loads((ARCHIVE / "stage5j-hardening/20261210T045219Z-225ef148/runs__benchmarks__20261210T044442Z-"
                                   "7b07b510__benchmark.json").read_text())
    inv = mac_5j["provenance"]["invocation"]
    assert inv["reference_platform"]["is_reference"] is True  # what it recorded under the old policy
    c = pv.classify_identity(pv.identity_from_record(inv))
    assert c["verdict"] == "unverifiable" and not c["mismatches"]  # nothing differs; the build was not recorded
    assert {"os_build", "os_version", "math_library", "numerical_binaries_sha256"} <= set(c["not_recorded"])


def test_seed_sequence_unchanged(cfg) -> None:  # type: ignore[no-untyped-def]
    assert seed_sequence(cfg, 4) == [cfg.seed, cfg.seed + 1, cfg.seed + 2, cfg.seed + 3]


def test_execute_replicates_matches_execute_pair(cfg) -> None:  # type: ignore[no-untyped-def]
    reps = list(execute_replicates(cfg, 2))
    assert [p.cfg.seed for p in reps] == [cfg.seed, cfg.seed + 1]
    single = execute_pair(cfg)
    for a, b in ((reps[0].base, single.base), (reps[0].urja, single.urja)):
        assert (a.dt_load_kw == b.dt_load_kw).all() and (a.soc == b.soc).all()
        assert all((a.home[k] == b.home[k]).all() for k in a.home)


def test_replicate_legacy_rows_unchanged_and_new_keys_do_not_perturb_stats(cfg) -> None:  # type: ignore[no-untyped-def]
    r = replicate(cfg, 2)
    legacy = {"seed", "verdict", "avoided_critical_interruption_household_hours", "resource_inr_per_year",
              "reserve_breaches", "rebound_extra_import_kwh"}
    assert legacy <= set(r["rows"][0])
    # Per-key bootstrap uses its own default_rng(0): recomputing one key alone gives identical statistics.
    from urjasetu.lab.summary_stats import summarise

    k = "avoided_critical_interruption_household_hours"
    alone, _ = summarise([{"seed": row["seed"], "verdict": row["verdict"], k: row[k]} for row in r["rows"]])
    assert round(alone[k]["ci95_mean"][0], 3) == r["stats"][k]["ci95_mean"][0]
    assert round(alone[k]["mean"], 3) == r["stats"][k]["mean"]
