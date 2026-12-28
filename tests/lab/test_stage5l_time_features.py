"""Stage 5L: deterministic, versioned time-of-day harmonic features (lab/time_features.py).

What is asserted, and why it is not vacuous:
* the canonical (v2) table is the correctly rounded binary64 value of every entry, re-derived HERE by a method that
  shares no code with the module (half-angle recursion and a Taylor series in stdlib ``decimal``), and equal bit for bit
  to a committed fixture that was derived by the Stage 5L tool from two further-independent methods;
* periodicity, odd/even symmetry and the mathematical distinct-value counts (49, 25, 17, 49, 25, 17) hold EXACTLY, and
  the checker that enforces them detects a single-ULP perturbation;
* the historical (v1) path is the verbatim pre-Stage 5L expression, equal on the reference Mac to the archived Stage 5K
  reference kernels, and a v1 configuration is byte-identical to a pre-Stage 5L configuration (hash, run identity);
* the forecast feature matrix carries exactly the table in columns 7..12 and nothing else changes; HistGradientBoosting
  then bins each harmonic column into exactly its mathematical number of values;
* the engine takes identical decisions from an identical (frozen) v2 forecast on every platform (Stage 5L Tier 2).

All data are SYNTHETIC and every result SIMULATED.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from decimal import Decimal, getcontext
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from conftest import small_cfg
from urjasetu.lab import forecast as F
from urjasetu.lab import provenance as pv
from urjasetu.lab import time_features as tf
from urjasetu.lab.config import (
    BLOCKS_PER_DAY,
    DEFAULT_HARMONIC_FEATURES,
    HISTORICAL_HARMONIC_FEATURES,
    ForecastConfig,
    ScenarioConfig,
    load_preset,
)
from urjasetu.lab.engine import simulate
from urjasetu.lab.synth import make_world

REPO = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"
CANONICAL_FIXTURE = json.loads((FIXTURES / "stage5l_tod_harmonics_canonical_v2.json").read_text())
FROZEN = FIXTURES / "stage5l_frozen_forecast_small_v2.npz"
FROZEN_META = json.loads((FIXTURES / "stage5l_frozen_forecast_small_v2.json").read_text())
MAC_KERNELS = (REPO / "evidence/stage4-ws01-ws02/stage5k-mac-reference/20261210T064151Z-377e151c/"
               "runs__stage5k_diagnostics__20261210T063718Z-d40b63fe__kernels.npz")
V1, V2 = tf.LIBM_V1, tf.CANONICAL_V2
ON_REFERENCE = pv.reference_platform_status()["is_reference"]


def bits(a: np.ndarray) -> np.ndarray:
    return np.ascontiguousarray(a, dtype=np.float64).view(np.uint64)


def with_features(cfg: ScenarioConfig, version: str) -> ScenarioConfig:
    data = cfg.model_dump(mode="json")
    data["forecast"] = {**data["forecast"], "harmonic_features": version}
    return ScenarioConfig.model_validate(data)


def small(version: str) -> ScenarioConfig:
    return with_features(small_cfg(), version)  # the shared stressed test feeder (seed 4242)


# ------------------------------------------------------------------------------------------------ versions

def test_versions_are_consistent_everywhere() -> None:
    from typing import get_args

    from urjasetu.lab.config import HarmonicFeatures

    assert get_args(HarmonicFeatures) == tf.TIME_FEATURE_VERSIONS == (V1, V2)
    assert HISTORICAL_HARMONIC_FEATURES == tf.HISTORICAL_VERSION == V1
    # Stage 5M owner decision: every NEW run defaults to the canonical v2; v1 is the explicit legacy mode
    assert DEFAULT_HARMONIC_FEATURES == tf.DEFAULT_VERSION == V2
    assert ScenarioConfig().forecast.harmonic_features == V2 == ForecastConfig().harmonic_features
    assert all(load_preset(p).forecast.harmonic_features == V2 for p in ("normal", "estop_demo", "no_eligible"))
    assert tf.PERIOD_BLOCKS == BLOCKS_PER_DAY == 96
    assert set(pv.BENCHMARK_VERSIONS) == set(tf.TIME_FEATURE_VERSIONS)
    assert len(set(pv.BENCHMARK_VERSIONS.values())) == 2
    assert "time_features.py" in pv.PHYSICS_MODULES  # in physics_fp, hence in run_id


# ------------------------------------------------------------------------------------------------ bit patterns

def _quarter_wave_by_half_angles() -> list[Decimal]:
    """sin(k*pi/48), k = 0..24, from cos(pi/3) = 1/2 by half-angle recursion and the double-angle Chebyshev
    recurrence sin((k+1)x) = 2cos(x)sin(kx) - sin((k-1)x). Independent of the module and of the Stage 5L tool."""
    getcontext().prec = 70
    c = Decimal(1) / 2
    for _ in range(4):
        c = ((1 + c) / 2).sqrt()
    s = [Decimal(0), (1 - c * c).sqrt()]
    for k in range(1, 24):
        s.append(2 * c * s[k] - s[k - 1])
    return s


def test_quarter_wave_is_correctly_rounded() -> None:
    q = tf.quarter_wave()
    hp = _quarter_wave_by_half_angles()
    for k in range(25):
        nearest = float(hp[k])  # CPython converts Decimal -> binary64 with correct rounding
        assert q[k] == nearest, f"sin({k}*pi/48): module {q[k].hex()} != correctly rounded {nearest.hex()}"
        assert q[k].hex() == CANONICAL_FIXTURE["quarter_wave"]["values"][k]["hex"]
        # the true value is far from a rounding midpoint, so 70 digits decide the rounding unambiguously
        assert CANONICAL_FIXTURE["quarter_wave"]["values"][k]["margin_to_rounding_midpoint_ulp"] > 1e-3
    exact = {0: 0.0, 8: 0.5, 24: 1.0}
    assert all(q[k] == v for k, v in exact.items())
    assert q[12] == float(Decimal(2).sqrt() / 2) and q[16] == float(Decimal(3).sqrt() / 2)


def test_canonical_table_equals_the_committed_bit_patterns() -> None:
    """Cross-platform feature fixture: the same 576 bit patterns on every platform the suite runs on."""
    t = tf.table(V2)
    assert t.dtype == np.float64 and t.shape == (96, 6) and t.flags.c_contiguous and not t.flags.writeable
    expected = np.array([[float.fromhex(x) for x in row] for row in CANONICAL_FIXTURE["table_hex"]])
    assert np.array_equal(bits(t), bits(expected))
    assert [[float(x).hex() for x in row] for row in t] == CANONICAL_FIXTURE["table_hex"]
    assert CANONICAL_FIXTURE["version"] == V2 and CANONICAL_FIXTURE["columns"] == list(tf.COLUMN_NAMES)


def test_table_sha256_is_pinned_and_stable_across_processes() -> None:
    assert tf.table_sha256(V2) == tf.CANONICAL_V2_SHA256 == CANONICAL_FIXTURE["sha256"]
    child = (f"import sys; sys.path.insert(0, {str(REPO / 'src')!r}); import urjasetu.lab.time_features as tf; "
             "print(tf.table_sha256(tf.CANONICAL_V2), tf.table_sha256(tf.LIBM_V1))")
    outs = {subprocess.run([sys.executable, "-I", "-c", child], capture_output=True, text=True, check=True).stdout
            for _ in range(2)}
    assert outs == {f"{tf.CANONICAL_V2_SHA256} {tf.table_sha256(V1)}\n"}
    # the hash covers dtype-independent little-endian bytes with a shape header: one changed bit changes it
    t = np.array(tf.table(V2))
    t[5, 1] = np.nextafter(t[5, 1], 2.0)
    assert hashlib.sha256(tf.table_bytes(t)).hexdigest() != tf.CANONICAL_V2_SHA256


# ------------------------------------------------------------------------------------------------ symmetry, counts

def test_periodicity_symmetry_and_distinct_counts_hold_exactly() -> None:
    t = tf.table(V2)
    assert tf.canonical_problems(np.array(t)) == []
    assert tuple(int(np.unique(t[:, j]).size) for j in range(6)) == tf.EXPECTED_DISTINCT == (49, 25, 17, 49, 25, 17)
    s = tf.full_wave()
    for m in range(96):
        assert s[(96 - m) % 96] == -s[m] or (s[m] == 0.0 and s[(96 - m) % 96] == 0.0)   # odd
        assert s[(48 - m) % 96] == s[m]                                                    # sin(pi - x)
    for h in (1, 2, 3):
        for b in range(96):
            assert t[b, h - 1] == s[(h * b) % 96] and t[b, 2 + h] == s[(h * b + 24) % 96]  # periodic in h*b
    assert not np.any(bits(t) == np.uint64(1 << 63)), "no negative zero"


@pytest.mark.parametrize("cell", [(0, 0), (8, 0), (17, 1), (40, 2), (77, 3), (95, 5)])
def test_checker_detects_a_single_ulp_change(cell: tuple[int, int]) -> None:
    t = np.array(tf.table(V2))
    t[cell] = np.nextafter(t[cell], np.inf)
    assert tf.canonical_problems(t), f"a 1-ULP change at {cell} went undetected"


def test_negative_zero_is_rejected() -> None:
    t = np.array(tf.table(V2))
    t[48, 0] = -0.0
    assert any("negative zero" in p for p in tf.canonical_problems(t))


# ------------------------------------------------------------------------------------------------ invalid input

@pytest.mark.parametrize("blocks, match", [
    (np.array([-1]), "0..95"), (np.array([96]), "0..95"), (np.array([0, 10**9]), "0..95"),
    (np.array([0.0]), "integers"), (np.array([True]), "integers"), (np.array(["3"]), "integers"),
])
def test_invalid_block_indices_fail_clearly(blocks: np.ndarray, match: str) -> None:
    for version in (V1, V2):
        with pytest.raises(tf.TimeFeatureError, match=match):
            tf.harmonic_features(blocks, version)


def test_unknown_version_fails_clearly_and_valid_shapes_work() -> None:
    with pytest.raises(tf.TimeFeatureError, match="unknown"):
        tf.table("tod-harmonics-v3")
    with pytest.raises(ValueError):
        with_features(ScenarioConfig(), "tod-harmonics-v3")  # rejected by the configuration schema too
    out = tf.harmonic_features(np.array([[0, 24], [48, 95]], dtype=np.uint8), V2)
    assert out.shape == (2, 2, 6) and out[0, 1, 0] == 1.0 and out[1, 0, 0] == 0.0 and out[1, 0, 3] == -1.0
    assert tf.harmonic_features(np.array([], dtype=np.int64), V2).shape == (0, 6)


# ------------------------------------------------------------------------------------------------ v1 = history

def test_v1_is_the_verbatim_historical_expression() -> None:
    b = np.arange(BLOCKS_PER_DAY)
    historical = np.concatenate([np.sin(2 * np.pi * h * b / BLOCKS_PER_DAY)[:, None] for h in (1, 2, 3)]
                                + [np.cos(2 * np.pi * h * b / BLOCKS_PER_DAY)[:, None] for h in (1, 2, 3)], axis=1)
    assert np.array_equal(bits(tf.table(V1)), bits(historical))


@pytest.mark.skipif(not ON_REFERENCE, reason="the archived Stage 5K kernels are the reference Mac's own libm values")
def test_v1_equals_the_archived_stage5k_reference_mac_harmonics() -> None:
    with np.load(MAC_KERNELS) as z:
        archived = z["trans/feature_harmonics"]
    assert np.array_equal(bits(tf.table(V1)), bits(archived))
    assert tuple(int(np.unique(archived[:, j]).size) for j in range(6)) == (87, 85, 79, 87, 81, 81)


def test_v1_configuration_is_byte_identical_to_a_pre_stage5l_configuration() -> None:
    """The explicit legacy v1 serialises exactly as every pre-Stage 5L configuration did (no version key: same
    config_hash), so historical records keep their configuration identity. Since Stage 5M the DEFAULT is v2."""
    v2 = load_preset("normal")
    assert v2.forecast.harmonic_features == V2
    assert '"harmonic_features":"tod-harmonics-canonical-v2"' in v2.canonical_json()
    v1 = with_features(v2, V1)
    assert "harmonic_features" not in v1.canonical_json()
    assert "harmonic_features" not in v1.model_dump()["forecast"]
    pre_5l = {**json.loads(v2.canonical_json())}
    pre_5l["forecast"] = {k: v for k, v in pre_5l["forecast"].items() if k != "harmonic_features"}
    assert v1.canonical_json() == json.dumps(pre_5l, sort_keys=True, separators=(",", ":"))
    assert v2.config_hash() != v1.config_hash()
    assert pv.run_id_for(v2) != pv.run_id_for(v1)
    assert F._forecast_key(v2) != F._forecast_key(v1)
    assert json.loads(F._forecast_key(v1))["forecast"] == {k: v for k, v in v1.forecast.model_dump(mode="json").items()}
    # round trips keep the version (a serialised v2 can never be read back as v1, nor v1 as v2) - provided a RECORD is
    # read as a record: from_record restores v1 where the key is absent; a specification without it means v2
    assert ScenarioConfig.model_validate(v2.model_dump()).forecast.harmonic_features == V2
    assert ScenarioConfig.from_record(v2.model_dump(mode="json")).forecast.harmonic_features == V2
    assert ScenarioConfig.from_record(json.loads(v1.canonical_json())).forecast.harmonic_features == V1
    assert ScenarioConfig.from_record(json.loads(v1.canonical_json())).config_hash() == v1.config_hash()
    assert ScenarioConfig.model_validate(json.loads(v1.canonical_json())).forecast.harmonic_features == V2


def test_a_record_is_never_silently_reinterpreted_under_the_new_default() -> None:
    """Stage 5M: a stored configuration (a bundle's meta, a benchmark's provenance) without the version key was run
    with v1, and ``from_record`` says so, for the scenario and for the forecast section alone; with the key it is kept
    whatever it is. A specification (preset, YAML, API request without the key) runs the default, v2."""
    for v in (V1, V2):
        cfg = with_features(load_preset("weak_transformers"), v)
        rec = json.loads(cfg.canonical_json())
        back = ScenarioConfig.from_record(rec)
        assert back == cfg and back.config_hash() == cfg.config_hash() and pv.run_id_for(back) == pv.run_id_for(cfg)
        assert ForecastConfig.from_record(rec["forecast"]).harmonic_features == v
    assert ForecastConfig.from_record({}).harmonic_features == V1
    assert ScenarioConfig.from_record({}).forecast.harmonic_features == V1
    assert ScenarioConfig().forecast.harmonic_features == V2
    rec = {"forecast": {"temp_forecast_bias_c": 0.5}}
    assert ScenarioConfig.from_record(rec) == ScenarioConfig.model_validate(
        {"forecast": {"temp_forecast_bias_c": 0.5, "harmonic_features": V1}})
    assert rec == {"forecast": {"temp_forecast_bias_c": 0.5}}  # the caller's record is not modified


# ------------------------------------------------------------------------------------------------ forecast input

def test_feature_matrix_carries_exactly_the_table(world) -> None:  # type: ignore[no-untyped-def]
    days = np.arange(F.FIRST_USABLE_DAY, F.FIRST_USABLE_DAY + 9)
    X1 = F.feature_rows(world.dt_underlying_kw, world.temp_fc, world.weekend, days, harmonic_features=V1)
    X2 = F.feature_rows(world.dt_underlying_kw, world.temp_fc, world.weekend, days, harmonic_features=V2)
    assert X1.dtype == X2.dtype == np.float64 and X1.shape == X2.shape and X2.flags.c_contiguous
    others = np.delete(np.arange(X1.shape[1]), np.r_[F.HARMONIC_COLUMNS])
    assert np.array_equal(bits(X1[:, others]), bits(X2[:, others])), "only the harmonic columns may change"
    for X, v in ((X1, V1), (X2, V2)):
        assert np.array_equal(bits(X[:, F.HARMONIC_COLUMNS]), bits(np.tile(tf.table(v), (len(X) // 96, 1))))
    with pytest.raises(TypeError, match="harmonic_features"):  # Stage 5M: no implicit version at this level
        F.feature_rows(world.dt_underlying_kw, world.temp_fc, world.weekend, days)  # type: ignore[call-arg]


def _instrumented_forecast(cfg: ScenarioConfig, world: Any) -> tuple[F.ForecastResult, list[Any]]:
    fitted: list[Any] = []
    orig = F._gbm

    def gbm() -> Any:
        m = orig()
        fitted.append(m)
        return m

    F._gbm = gbm  # type: ignore[assignment]
    try:
        fc = F._run_forecast(cfg, world)
    finally:
        F._gbm = orig  # type: ignore[assignment]
    return fc, fitted


def test_gbm_bins_each_canonical_harmonic_into_its_mathematical_values() -> None:
    cfg = small(V2)
    world = make_world(cfg)
    fc, gbms = _instrumented_forecast(cfg, world)
    assert fc.harmonic_features == V2 and gbms
    for m in gbms:
        assert tuple(np.asarray(m._bin_mapper.n_bins_non_missing_)[F.HARMONIC_COLUMNS]) == tf.EXPECTED_DISTINCT
    _, gbms1 = _instrumented_forecast(small(V1), world)
    v1_counts = tuple(int(np.unique(tf.table(V1)[:, j]).size) for j in range(6))
    assert tuple(np.asarray(gbms1[0]._bin_mapper.n_bins_non_missing_)[F.HARMONIC_COLUMNS]) == v1_counts
    assert v1_counts != tf.EXPECTED_DISTINCT  # the historical amplifier (Stage 5K, D4)


def test_versions_change_only_harmonic_driven_models() -> None:
    """Baselines ignore the harmonics, so they are bit-identical across versions; the selection procedure is the same."""
    world = make_world(small(V1))
    a, b = F._run_forecast(small(V1), world), F._run_forecast(small(V2), world)
    ev = {(r["model"], r["split"]): r for r in a.evaluation}
    canon = lambda r: json.dumps(r, sort_keys=True)  # noqa: E731  (NaN-safe exact comparison: repr is round-trip)
    for r in b.evaluation:
        if r["is_baseline"]:
            assert canon(r) == canon(ev[(r["model"], r["split"])])
    assert {(r["model"], r["split"]) for r in a.evaluation} == set(ev)
    assert a.selected_model in F.MODEL_LABELS and b.selected_model in F.MODEL_LABELS
    assert a.harmonic_features == V1 and b.harmonic_features == V2
    gbm_val = {fc.harmonic_features: next(r for r in fc.evaluation if r["model"] == "gbm" and r["split"] == "validation")
               for fc in (a, b)}
    assert gbm_val[V1] != gbm_val[V2], "the GBM must see the new features"


# ------------------------------------------------------------------------------------------------ frozen replay

def decision_record(run: Any) -> dict[str, Any]:
    """The discrete decisions of a run, free of float payloads (Stage 5K decision record, re-implemented): per day the
    plan status, window, selected (home, start, end) slots, veto count and every per-home decision with its reason
    codes; every event outcome (home, start block, end reason, end block, reserve breach); every trip (block, DT)."""
    plans = [[p.day, p.status, list(p.window) if p.window else None,
              sorted([int(hp.h), int(hp.start_block), int(hp.end_block)] for hp in p.selected), len(p.vetoes),
              sorted([int(x["h"]), x["decision"], [c["code"] for c in x.get("reasons", [])]] for x in p.decisions)]
             for p in run.plans]
    outcomes = sorted([int(o["h"]), int(o["start_t"]), o["end_reason"],
                       -1 if o["actual_end_t"] is None else int(o["actual_end_t"]), bool(o["reserve_breach"])]
                      for o in run.outcomes)
    trips = sorted([int(x["t"]), int(x["dt"])] for x in run.trips)
    body = json.dumps([plans, outcomes, trips], sort_keys=True, separators=(",", ":"))
    return {"sha256": hashlib.sha256(body.encode()).hexdigest(), "n_outcomes": len(outcomes), "n_trips": len(trips),
            "n_selected": sum(len(x[3]) for x in plans)}


def frozen_forecast(world: Any, p50: np.ndarray, q: np.ndarray) -> F.ForecastResult:
    hist, S = world.history_days, world.season_days
    return F.ForecastResult(selected_model=FROZEN_META["selected_model"], selection_reason="REPLAYED frozen forecast",
                            splits={}, evaluation=[], residual_q10_kw=float(q[0]), residual_q90_kw=float(q[1]),
                            interval_coverage_val=0.0, season_p50=p50, season_p10=p50 + q[0], season_p90=p50 + q[1],
                            season_actual=world.dt_underlying_kw[hist:hist + S].copy(), season_eval=[],
                            harmonic_features=V2)


def test_frozen_v2_forecast_gives_the_reference_decisions_on_every_platform() -> None:
    """Tier 2: given the reference Mac's exact v2 forecast, this platform's engine takes exactly its decisions."""
    cfg = small(V2)
    world = make_world(cfg)
    with np.load(FROZEN) as z:
        p50, q = z["p50"], z["q"]
    fc = frozen_forecast(world, p50, q)
    for mode in ("baseline", "urjasetu"):
        assert decision_record(simulate(cfg, world, fc, mode)) == FROZEN_META["decisions"][mode], mode
    assert FROZEN_META["decisions"]["urjasetu"]["n_outcomes"] > 0, "the fixture must exercise dispatch"


def test_native_v2_forecast_on_the_reference_platform_equals_the_frozen_fixture() -> None:
    cfg = small(V2)
    world = make_world(cfg)
    fc = F._run_forecast(cfg, world)
    with np.load(FROZEN) as z:
        p50 = z["p50"]
    if ON_REFERENCE:
        assert np.array_equal(bits(fc.season_p50), bits(p50))
        assert fc.selected_model == FROZEN_META["selected_model"]
    else:  # Tier 3: reported, never asserted to be equal off the reference platform
        diff = float(np.max(np.abs(fc.season_p50 - p50)))
        print(f"native v2 p50 vs reference Mac fixture: max |diff| {diff:.3g} kW, selected {fc.selected_model}")


# ------------------------------------------------------------------------------------------------ provenance

def test_bundles_and_benchmarks_record_the_feature_version(tmp_path: Path) -> None:
    from urjasetu.lab.cli import main as cli
    from urjasetu.lab.runner import run_scenario

    b1 = run_scenario(small(V1), include_timeseries=False)
    b2 = run_scenario(small(V2), include_timeseries=False)
    assert b1["meta"]["versions"]["forecast_harmonic_features"] == V1
    assert b2["meta"]["versions"]["forecast_harmonic_features"] == V2
    assert b2["meta"]["versions"]["forecast_harmonic_features_sha256"] == tf.CANONICAL_V2_SHA256
    assert "harmonic_features" not in b1["config"]["forecast"]
    assert b2["config"]["forecast"]["harmonic_features"] == V2
    assert b1["meta"]["run_id"] != b2["meta"]["run_id"]
    assert not any(r["parameter"] == "harmonic_features" for r in b1["assumptions"])
    assert any(r["parameter"] == "harmonic_features" and r["value"] == V2 for r in b2["assumptions"])
    out = tmp_path / "bm.json"
    assert cli(["benchmark", "--seeds", "1", "--presets", "no_eligible", "--harmonic-features", V2,
                "--out", str(out)]) == 0
    prov = json.loads(out.read_text())["provenance"]
    assert prov["forecast_harmonic_features"] == V2 and prov["benchmark_version"] == pv.BENCHMARK_VERSIONS[V2]
    assert prov["forecast_harmonic_features_sha256"] == tf.CANONICAL_V2_SHA256
    assert prov["command"].endswith(f"--harmonic-features {V2}")
    # the numerical environment travels with every benchmark, and its profile status is the one re-derived from it
    from urjasetu.lab.canonical_env import profile_status

    assert prov["numerical_environment"]["features"]["requested"] == V2
    assert prov["numerical_profile"] == profile_status(prov["numerical_environment"])


def test_the_published_historical_benchmark_is_v1_and_untouched() -> None:
    path = REPO / "docs" / "results" / "benchmark.json"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == \
        "d681869fb5db91b060525891cbf0f1d0602c42e966035447fe54242b29fbc6ee"
    prov = json.loads(path.read_text())["provenance"]
    assert "forecast_harmonic_features" not in prov and "benchmark_version" not in prov  # pre-5L, hence v1
