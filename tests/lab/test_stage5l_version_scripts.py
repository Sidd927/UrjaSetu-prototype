"""Stage 5L: benchmark versions in the evidence scripts, the Tier-1 canonical regression, the platform compatibility
report, the feature-fixture comparison and the forecast A/B machinery.

* scripts/check_legacy_regression.py refuses a non-v1 candidate (exit 2) and compares it only in CROSS-VERSION
  REPORT-ONLY mode, so a benchmark-v2 file can never pass, fail or be presented as a regression of the historical
  (benchmark-v1) reference - on the reference Mac included;
* scripts/check_canonical_regression.py is STRICT within the canonical profile, which it re-derives from the
  candidate's recorded manifest; a non-canonical candidate is REPORT-ONLY (or fails with --require-canonical);
  another version or design is refused;
* scripts/summarise_paired_attribution.py checks the historical figures only for a v1 benchmark and checks that the
  benchmark and the derivation used the same feature version; scripts/validate_measurement_derivation.py records it;
* scripts/stage5l_canonical_env.py compare passes only if every canonical run of a version is identical and flags a
  run that claims to be canonical but is not;
* scripts/stage5l_features.py compare fails if the canonical table differs anywhere by one bit;
* scripts/stage5l_ab.py's forecast analysis reproduces production selection and errors exactly and computes the
  ranking diagnostics it reports.
SIMULATED, synthetic data only.
"""

from __future__ import annotations

import copy
import hashlib
import json
import runpy
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from conftest import small_cfg
from test_stage5l_canonical_env import canonical_manifest, canonical_math_library
from urjasetu.lab import provenance as pv
from urjasetu.lab import safe_io as sio
from urjasetu.lab import time_features as tf
from urjasetu.lab.canonical_env import PREVIOUS_PROFILE_ID, PROFILE_ID, PROFILES, profile_status

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "scripts"
V1, V2 = tf.LIBM_V1, tf.CANONICAL_V2
# A current-format benchmark-v1 file (the Stage 5J reference-Mac benchmark, archived and protected).
MAC_V1 = REPO / ("evidence/stage4-ws01-ws02/stage5j-hardening/20261210T045219Z-225ef148/"
                 "runs__benchmarks__20261210T044442Z-7b07b510__benchmark.json")
MAC_FIXTURE = REPO / ("evidence/stage4-ws01-ws02/stage5l-mac-reference/20261210T123316Z-b194b29a/"
                      "external__20261210T123225Z-f740ab8a__")


def load(name: str) -> dict[str, Any]:
    return runpy.run_path(str(SCRIPTS / name), run_name="stage5l_test")


@pytest.fixture(scope="module")
def mac_v1() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(MAC_V1.read_text())
    return data


def as_v2(bench: dict[str, Any], manifest: dict[str, Any] | None) -> dict[str, Any]:
    """``bench`` relabelled as a benchmark-v2 file with ``manifest`` as its recorded environment."""
    b = copy.deepcopy(bench)
    b["provenance"].update({"benchmark_version": pv.BENCHMARK_VERSIONS[V2], "forecast_harmonic_features": V2,
                            "forecast_harmonic_features_sha256": tf.CANONICAL_V2_SHA256})
    if manifest is not None:
        b["provenance"]["numerical_environment"] = manifest
        b["provenance"]["numerical_profile"] = profile_status(manifest)
    return b


def write(tmp: Path, name: str, obj: dict[str, Any]) -> Path:
    p = tmp / name
    p.write_text(json.dumps(obj, indent=1))
    return p


def new_dirs(root: Path, kind: str, before: set[Path]) -> list[Path]:
    return sorted(set(root.glob(f"{kind}/*")) - before)


# ------------------------------------------------------------------------------------------------ legacy regression

@pytest.mark.parametrize("is_reference", [True, False], ids=["reference-Mac", "other-platform"])
def test_legacy_regression_refuses_a_v2_candidate_and_compares_it_only_report_only(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, is_reference: bool) -> None:
    mod = load("check_legacy_regression.py")
    root = tmp_path / "runs"
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", root)
    monkeypatch.setattr(pv, "reference_platform_status", lambda: {"is_reference": is_reference, "mismatches": {}})
    ref = json.loads((REPO / "docs/results/benchmark.json").read_text())
    cand = as_v2(ref, None)
    cand["presets"]["normal"]["rows"][0]["delivered_kwh"] += 1.0  # a value difference that STRICT would fail
    path = write(tmp_path, "v2.json", cand)
    assert mod["main"]([str(path)]) == 2
    assert not root.exists() or not list(root.glob("regression/*")), "a refusal must write nothing"
    assert mod["main"]([str(path), "--cross-version"]) == 0
    (out,) = new_dirs(root, "regression", set())
    rep = json.loads((out / "legacy_regression.json").read_text())
    assert rep["mode"] == "CROSS-VERSION REPORT-ONLY" and rep["differences"] == 1 and rep["structural_faults"] == 0
    assert rep["candidate_feature_version"] == V2 and rep["reference_feature_version"] == V1
    # an explicitly v1 candidate is still the historical comparison (STRICT on the reference Mac)
    v1 = copy.deepcopy(cand)
    v1["provenance"]["forecast_harmonic_features"] = V1
    assert mod["main"]([str(write(tmp_path, "v1.json", v1))]) == (1 if is_reference else 0)


# ------------------------------------------------------------------------------------------------ canonical regression

def _canonical_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ref: dict[str, Any], cand: dict[str, Any],
                   *extra: str) -> tuple[int, dict[str, Any] | None]:
    mod = load("check_canonical_regression.py")
    root = tmp_path / "runs"
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", root)
    rp = write(tmp_path, f"ref-{len(list(tmp_path.glob('ref-*')))}.json", ref)
    cp = write(tmp_path, f"cand-{len(list(tmp_path.glob('cand-*')))}.json", cand)
    sha = hashlib.sha256(rp.read_bytes()).hexdigest()
    before = set(root.glob("regression_canonical/*"))
    code = int(mod["main"]([str(cp), "--reference", str(rp), "--reference-sha256", sha, *extra]))
    new = new_dirs(root, "regression_canonical", before)
    return code, (json.loads((new[0] / "canonical_regression.json").read_text()) if new else None)


def test_canonical_regression_is_strict_within_the_canonical_profile(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mac_v1: dict[str, Any]) -> None:
    ref = as_v2(mac_v1, canonical_manifest())
    code, rep = _canonical_run(tmp_path, monkeypatch, ref, copy.deepcopy(ref))
    assert code == 0 and rep and rep["exact"] and rep["mode"].startswith("STRICT")
    assert rep["values_checked"] > 210 * 300  # every key of every row, statistic and uncertainty block
    cand = copy.deepcopy(ref)
    cand["presets"]["normal"]["rows"][3]["m_valid_mae_kw_unrounded"] = 1e-300  # one unrounded residual
    cand["provenance"]["numerical_environment"]["cpu"]["model_name"] = "another x86_64 CPU"  # not pinned
    code, rep = _canonical_run(tmp_path, monkeypatch, ref, cand)
    assert code == 1 and rep and rep["differences"] == 1 and rep["rows_differing"] == 1
    assert rep["rows_differing_examples"] == ["normal#3"]


def test_a_non_canonical_candidate_is_report_only_and_its_claim_is_not_trusted(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mac_v1: dict[str, Any]) -> None:
    ref = as_v2(mac_v1, canonical_manifest())
    cand = copy.deepcopy(ref)
    cand["presets"]["normal"]["rows"][0]["delivered_kwh"] += 0.001
    cand["provenance"]["numerical_environment"]["environment"]["OMP_NUM_THREADS"] = "4"
    # it still CLAIMS to be canonical: the checker re-derives the profile from the manifest
    assert cand["provenance"]["numerical_profile"]["compatible"] is True
    code, rep = _canonical_run(tmp_path, monkeypatch, ref, cand)
    assert code == 0 and rep and rep["mode"].startswith("REPORT-ONLY") and rep["differences"] == 1
    assert "env:OMP_NUM_THREADS" in rep["candidate_profile_status"]["mismatches"]
    code, _ = _canonical_run(tmp_path, monkeypatch, ref, cand, "--require-canonical")
    assert code == 1
    del cand["provenance"]["numerical_environment"]  # no manifest at all: never canonical
    code, rep = _canonical_run(tmp_path, monkeypatch, ref, cand)
    assert code == 0 and rep and rep["mode"].startswith("REPORT-ONLY")


def test_canonical_regression_refuses_other_versions_and_designs_and_detects_a_changed_reference(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mac_v1: dict[str, Any]) -> None:
    ref = as_v2(mac_v1, canonical_manifest())
    assert _canonical_run(tmp_path, monkeypatch, ref, copy.deepcopy(mac_v1))[0] == 2      # a v1 benchmark
    wrong_table = copy.deepcopy(ref)
    wrong_table["provenance"]["forecast_harmonic_features_sha256"] = tf.table_sha256(V1)
    assert _canonical_run(tmp_path, monkeypatch, ref, wrong_table)[0] == 2
    seeds = copy.deepcopy(ref)
    seeds["presets"]["normal"]["seeds"] = [s + 1 for s in seeds["presets"]["normal"]["seeds"]]
    assert _canonical_run(tmp_path, monkeypatch, ref, seeds)[0] == 2
    mod = load("check_canonical_regression.py")
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", tmp_path / "runs2")
    rp = write(tmp_path, "r.json", ref)
    assert mod["main"]([str(rp), "--reference", str(rp), "--reference-sha256", "0" * 64]) == 1


def as_profile_2(bench: dict[str, Any]) -> dict[str, Any]:
    """An archived Stage 5L (-1) canonical benchmark as a NEW canonical run records it under -2: the same manifest plus
    the math-library section the canonical container reports, and its own re-derived profile status."""
    b = copy.deepcopy(bench)
    b["provenance"]["numerical_environment"]["math_library"] = canonical_math_library()
    b["provenance"]["numerical_profile"] = profile_status(b["provenance"]["numerical_environment"])
    return b


def test_the_pinned_canonical_reference_is_the_archived_canonical_run_and_passes_strict_against_itself(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """With no --reference, the checker uses the archived checkpoint-C reference (pinned path and SHA-256): a v2
    benchmark of the canonical execution profile -1, re-derived from its own manifest under the profile it recorded
    (Stage 5M: never relabelled -2). A -2 candidate with the same content passes STRICT; a single changed published
    value fails; the same file relabelled to the historical features is refused; the archived -1 file itself, as a
    candidate, is not canonical under -2 (it has no math-library section) and is compared REPORT-ONLY."""
    mod = load("check_canonical_regression.py")
    ref_path, ref_sha = mod["REFERENCE"], mod["REFERENCE_SHA256"]
    assert ref_path is not None and ref_path.is_file()
    assert hashlib.sha256(ref_path.read_bytes()).hexdigest() == ref_sha
    ref = json.loads(ref_path.read_text())
    assert ref["provenance"]["benchmark_version"] == pv.BENCHMARK_VERSIONS[V2]
    assert ref["provenance"]["forecast_harmonic_features_sha256"] == tf.CANONICAL_V2_SHA256
    man = ref["provenance"]["numerical_environment"]
    assert ref["provenance"]["numerical_profile"]["profile"] == PREVIOUS_PROFILE_ID
    assert profile_status(man, PROFILES[PREVIOUS_PROFILE_ID])["compatible"]
    assert set(profile_status(man)["mismatches"]) == {"math_library"}  # under -2: only the missing section
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", tmp_path / "runs")
    assert mod["main"]([str(write(tmp_path, "new.json", as_profile_2(ref)))]) == 0
    (out,) = sorted((tmp_path / "runs").glob("regression_canonical/*"))
    rep = json.loads((out / "canonical_regression.json").read_text())
    assert rep["mode"].startswith("STRICT") and rep["exact"] and rep["reference_unchanged"]
    assert rep["reference_profile"] == {
        "recorded": PREVIOUS_PROFILE_ID, "canonical_under_recorded_profile": True,
        "execution_profile_sha256": "138031e06319294025316ae1d848fc7a9ebe0e6fd0ad11c5bebc61f01a53bd05",
        "current_profile": PROFILE_ID, "current_profile_refines": PREVIOUS_PROFILE_ID, "comparable": True}
    changed = as_profile_2(ref)
    changed["presets"]["normal"]["rows"][0]["delivered_kwh"] += 0.001
    assert mod["main"]([str(write(tmp_path, "changed.json", changed))]) == 1
    v1 = copy.deepcopy(ref)
    v1["provenance"]["forecast_harmonic_features"] = V1
    assert mod["main"]([str(write(tmp_path, "v1.json", v1))]) == 2
    copy_path = tmp_path / "copy.json"
    shutil.copyfile(ref_path, copy_path)
    before = set((tmp_path / "runs").glob("regression_canonical/*"))
    assert mod["main"]([str(copy_path)]) == 0
    assert mod["main"]([str(copy_path), "--require-canonical"]) == 1
    (out,) = sorted(set((tmp_path / "runs").glob("regression_canonical/*")) - before)[:1]
    rep = json.loads((out / "canonical_regression.json").read_text())
    assert rep["mode"].startswith("REPORT-ONLY") and rep["exact"]
    assert set(rep["candidate_profile_status"]["mismatches"]) == {"math_library"}


def test_a_reference_that_is_not_canonical_under_its_own_profile_is_not_comparable(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mac_v1: dict[str, Any]) -> None:
    """Stage 5M lineage: the reference is re-derived under the profile IT recorded; if it is not canonical there, or
    that profile is neither the current one nor the one the current profile refines, the comparison fails."""
    good = as_v2(mac_v1, canonical_manifest())
    assert _canonical_run(tmp_path, monkeypatch, good, copy.deepcopy(good))[0] == 0
    bad = copy.deepcopy(good)
    bad["provenance"]["numerical_environment"]["environment"]["OMP_NUM_THREADS"] = "4"  # it still CLAIMS canonical
    code, rep = _canonical_run(tmp_path, monkeypatch, bad, copy.deepcopy(good))
    assert code == 1 and rep and rep["reference_profile"]["canonical_under_recorded_profile"] is False
    foreign = copy.deepcopy(good)
    foreign["provenance"]["numerical_profile"]["profile"] = "urjasetu-canonical-linux-amd64-0"
    code, rep = _canonical_run(tmp_path, monkeypatch, foreign, copy.deepcopy(good))
    assert code == 1 and rep and rep["reference_profile"]["comparable"] is False


# ------------------------------------------------------------------------------------------------ paired summary

def test_the_historical_figures_are_checked_only_for_a_v1_benchmark(mac_v1: dict[str, Any]) -> None:
    summarise = load("summarise_paired_attribution.py")["summarise"]
    hist = "historical observed figures unchanged (21 presets x burned seeds 20261121-20261130)"
    s1 = summarise([], None, mac_v1)
    assert s1["checks"][hist]["pass"] and s1["forecast_harmonic_features"] == V1
    assert s1["historical_observed"]["reference"] is not None
    s2 = summarise([], None, as_v2(mac_v1, None))
    assert hist not in s2["checks"] and s2["historical_observed"]["reference"] is None
    assert "different implementation version" in s2["historical_observed"]["note"]


def test_the_summary_requires_the_derivation_to_use_the_benchmark_feature_version(mac_v1: dict[str, Any]) -> None:
    summarise = load("summarise_paired_attribution.py")["summarise"]
    name = "benchmark and derivation used the same time-of-day feature version"
    deriv = {"paired_checkpoints_all_pairs": {"totals": {}, "per_preset": {}, "strata": {}, "invariant_failure_count": 0},
             "status": "PASS", "invocation": {"versions": {}}}
    assert summarise([], {**deriv, "forecast_harmonic_features": V1}, as_v2(mac_v1, None))["checks"][name]["pass"] is False
    assert summarise([], {**deriv, "forecast_harmonic_features": V2}, as_v2(mac_v1, None))["checks"][name]["pass"]
    assert summarise([], deriv, mac_v1)["checks"][name]["pass"]  # neither names a version: both historical


def test_the_derivation_records_the_requested_feature_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mod = load("validate_measurement_derivation.py")
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", tmp_path / "runs")
    assert mod["main"](["--seeds", "1", "--presets", "no_eligible", "--harmonic-features", V2]) == 0
    (d,) = (tmp_path / "runs").glob("derivation_validation/*")
    assert json.loads((d / "derivation_validation.json").read_text())["forecast_harmonic_features"] == V2


# ------------------------------------------------------------------------------------------------ compatibility report

def test_the_platform_compatibility_report(tmp_path: Path, mac_v1: dict[str, Any]) -> None:
    compare = load("stage5l_canonical_env.py")["compare"]
    zen4 = as_v2(mac_v1, canonical_manifest())
    xeon_m = canonical_manifest()
    xeon_m["cpu"]["model_name"] = "Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz"
    xeon = as_v2(mac_v1, xeon_m)
    native_m = canonical_manifest()
    native_m["numpy"]["dispatch_in_use"] = ["X86_V3", "X86_V4", "AVX512_ICL"]
    native = as_v2(mac_v1, native_m)
    native["presets"]["normal"]["rows"][2]["m_valid_mae_kw_unrounded"] = 0.5
    files = [(n, write(tmp_path, f"{n}.json", b)) for n, b in (("zen4", zen4), ("xeon", xeon), ("native", native))]
    res = compare(files, [("mac-v1", MAC_V1)], [])
    g = res["versions"][pv.BENCHMARK_VERSIONS[V2]]
    assert res["status"] == "PASS" and g["canonical_runs"] == ["zen4", "xeon"] and g["canonical_runs_identical"]
    assert g["validated_on_two_or_more_cpu_models"] and g["non_canonical_runs"] == ["native"]
    assert g["non_canonical_vs_first_canonical"]["native"]["counts"] == {"identical": 209, "only_m_valid": 1}
    assert res["references"]["mac-v1"]["zen4"]["counts"] == {"identical": 210}
    xeon["presets"]["normal"]["rows"][0]["delivered_kwh"] += 0.001
    files[1] = ("xeon", write(tmp_path, "xeon2.json", xeon))
    res = compare(files, [], [])
    assert res["status"] == "FAIL" and not res["versions"][pv.BENCHMARK_VERSIONS[V2]]["canonical_runs_identical"]
    native["provenance"]["numerical_profile"]["compatible"] = True  # a false claim
    files[2] = ("native", write(tmp_path, "native2.json", native))
    assert any("recorded as canonical" in p for p in compare(files[::2], [], [])["problems"])


# ------------------------------------------------------------------------------------------------ feature fixtures

def test_the_feature_comparison_fails_on_a_single_flipped_bit_of_the_canonical_table(tmp_path: Path) -> None:
    compare = load("stage5l_features.py")["compare"]
    same = tmp_path / "same"
    same.mkdir()
    for n in ("fixture.json", "fixture.npz"):
        shutil.copyfile(f"{MAC_FIXTURE}{n}", same / n)
    assert compare([MAC_FIXTURE, same])["status"] == "PASS"
    flipped = tmp_path / "flipped"
    flipped.mkdir()
    shutil.copyfile(f"{MAC_FIXTURE}fixture.json", flipped / "fixture.json")
    with np.load(f"{MAC_FIXTURE}fixture.npz") as z:
        arrays = {k: z[k].copy() for k in z.files}
    bits = arrays[f"{V2}/table"].view(np.uint64)
    bits[37, 4] ^= np.uint64(1)
    np.savez(flipped / "fixture.npz", **arrays)
    res = compare([MAC_FIXTURE, flipped])
    assert res["status"] == "FAIL" and "identical everywhere" in res["canonical_v2_requirements_failed"]
    assert res["versions"][V2]["pairs"][0]["bitwise_differing"] == 1


# ------------------------------------------------------------------------------------------------ forecast A/B

def test_the_ab_forecast_analysis_reproduces_production_and_its_ranking_diagnostics() -> None:
    ab = load("stage5l_ab.py")
    from urjasetu.lab import forecast as F
    from urjasetu.lab.synth import make_world

    cfg = ab["with_features"](small_cfg(), V2)
    world = make_world(cfg)
    fc, rec, arrays = ab["forecast_analysis"](cfg, world, 200)
    plain = F._run_forecast(cfg, world)
    assert np.array_equal(fc.season_p50, plain.season_p50) and rec["selected_model"] == plain.selected_model
    assert rec["winner"] == rec["ranking"][0] and rec["margin_kw"] >= 0
    assert set(rec["ranking"]) == set(cfg.forecast.models)
    assert sum(rec["bootstrap"]["p_best"].values()) == pytest.approx(1.0)
    assert 0.0 <= rec["bootstrap"]["p_winner_best"] <= 1.0
    lo, hi = rec["bootstrap"]["margin_ci95_kw"]
    assert lo <= hi
    c1 = rec["candidate_c1"]
    assert c1["selected"] in c1["within_one_se"] and rec["winner"] in c1["within_one_se"]
    assert c1["selected"] == next(m for m in ab["COMPLEXITY"] if m in c1["within_one_se"])
    assert rec["test"]["selected_regret_kw"] >= 0
    if rec["gbm"]:
        assert rec["gbm"][0]["n_bins_non_missing"][7:13] == list(tf.EXPECTED_DISTINCT)  # v2 bins on the table
    again = ab["forecast_analysis"](cfg, world, 200)[1]
    assert json.dumps(again, sort_keys=True, default=str) == json.dumps(rec, sort_keys=True, default=str)
    assert arrays["p50"].shape == fc.season_p50.shape


def test_the_ab_block_bootstrap_is_deterministic_and_wraps_blocks() -> None:
    bb = load("stage5l_ab.py")["_block_bootstrap"]
    rng = np.random.default_rng(1)
    day_err = {"a": rng.random(30), "b": rng.random(30) + 0.2}
    r1 = bb(day_err, 500, np.random.default_rng(20261210))
    r2 = bb(day_err, 500, np.random.default_rng(20261210))
    assert r1["wins"] == r2["wins"] and r1["se"] == r2["se"]
    assert r1["wins"]["a"] > 0.9  # a is clearly better
    assert r1["mae_samples"].shape == (2, 500)
