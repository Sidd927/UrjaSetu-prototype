"""Stage 5M owner decision 1: the canonical v2 time-of-day features are the default for every NEW run; the historical
v1 is an explicit legacy mode; historical records are never reinterpreted.

* every entry point that starts a run (presets, the CLI, the lab API) runs v2 unless v1 is requested, and says which
  version it ran (CLI summary line, API response, API health);
* a request that names v1 runs v1, with the historical configuration hash; v1 and v2 runs never share a run_id;
* the API restores a SERIALISED preset as a record, so an override that names a version always wins;
* a benchmark is one implementation version: presets resolving to several versions are refused before any compute;
* the served historical benchmark is labelled as benchmark-v1, never as a default run.
SIMULATED, synthetic data only.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import historical_v1
from urjasetu.lab import cli
from urjasetu.lab import safe_io as sio
from urjasetu.lab.api import app as app_mod
from urjasetu.lab.config import ScenarioConfig, list_presets, load_preset
from urjasetu.lab.provenance import BENCHMARK_VERSIONS, run_id_for
from urjasetu.lab.time_features import CANONICAL_V2, DEFAULT_VERSION, HISTORICAL_VERSION, LIBM_V1

SMALL = {"season_days": 6, "history_days": 150,
         "fleet": {"n_transformers": 2, "homes_per_transformer": 30, "transformer_rating_kva": 30.0}}


def test_every_preset_runs_v2_by_default_and_v1_only_when_requested() -> None:
    assert DEFAULT_VERSION == CANONICAL_V2 and HISTORICAL_VERSION == LIBM_V1
    for name in list_presets():
        cfg = load_preset(name)
        assert cfg.forecast.harmonic_features == CANONICAL_V2, name
        v1 = historical_v1(cfg)
        assert v1.forecast.harmonic_features == LIBM_V1 and run_id_for(v1) != run_id_for(cfg)
        assert "harmonic_features" not in v1.canonical_json()  # the historical serialisation, unchanged


def test_the_cli_names_the_version_it_ran(bundle: dict[str, Any], bundle_v1: dict[str, Any],
                                          capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.feature_label(CANONICAL_V2) == "tod-harmonics-canonical-v2 (default for new runs)"
    assert cli.feature_label(LIBM_V1) == "tod-harmonics-libm-v1 (historical v1, explicit legacy mode)"
    cli._print_summary(bundle)
    assert "features     tod-harmonics-canonical-v2 (default for new runs)" in capsys.readouterr().out
    cli._print_summary(bundle_v1)
    assert "features     tod-harmonics-libm-v1 (historical v1, explicit legacy mode)" in capsys.readouterr().out


def test_with_harmonic_features_requests_exactly_one_version() -> None:
    cfg = load_preset("normal")
    assert cli.with_harmonic_features(cfg, None) is cfg
    assert cli.with_harmonic_features(cfg, LIBM_V1) == historical_v1(cfg)
    assert cli.with_harmonic_features(historical_v1(cfg), CANONICAL_V2) == cfg


def test_a_benchmark_of_mixed_versions_is_refused_before_any_compute(tmp_path: Path,
                                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", tmp_path / "runs")
    real = cli.load_preset

    def mixed(name: str, **kw: Any) -> ScenarioConfig:
        cfg = real(name, **kw)
        return historical_v1(cfg) if name == "weak_transformers" else cfg

    def no_compute(*_: Any, **__: Any) -> Any:
        raise AssertionError("a refused benchmark must not run anything")

    monkeypatch.setattr(cli, "load_preset", mixed)
    monkeypatch.setattr(cli, "replicate", no_compute)
    with pytest.raises(SystemExit, match="several time-of-day feature versions"):
        cli.main(["benchmark", "--seeds", "1", "--presets", "normal,weak_transformers"])
    assert not (tmp_path / "runs").exists() or not list((tmp_path / "runs").glob("benchmarks/*"))


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    app_mod.RUNS_DIR = Path(tmp_path_factory.mktemp("runs"))
    host = FastAPI()
    host.mount("/api/lab", app_mod.app)
    return TestClient(host)


def test_the_api_runs_the_default_and_honours_an_explicit_version(client: TestClient) -> None:
    assert client.get("/api/lab/health").json()["forecast_harmonic_features_default"] == CANONICAL_V2
    r2 = client.post("/api/lab/runs", json={"preset": "normal", "overrides": SMALL})
    assert r2.status_code == 201, r2.text
    body2 = r2.json()
    assert body2["forecast_harmonic_features"] == CANONICAL_V2
    assert body2["meta"]["versions"]["forecast_harmonic_features"] == CANONICAL_V2
    r1 = client.post("/api/lab/runs", json={"preset": "normal", "overrides": {
        **SMALL, "forecast": {"harmonic_features": LIBM_V1}}})
    assert r1.status_code == 201, r1.text
    body1 = r1.json()
    assert body1["forecast_harmonic_features"] == LIBM_V1 and body1["run_id"] != body2["run_id"]
    # the v1 run is the historical configuration (no version key), so its hash is the pre-Stage 5L one
    data = load_preset("normal").model_dump(mode="json")
    data.update({k: v for k, v in SMALL.items() if k != "fleet"})
    data["fleet"] = {**data["fleet"], **SMALL["fleet"]}
    expected = historical_v1(ScenarioConfig.model_validate(data))
    assert body1["meta"]["config_hash"] == expected.config_hash() and body1["run_id"] == run_id_for(expected)


def test_the_served_benchmark_is_labelled_historical(client: TestClient) -> None:
    r = client.get("/api/lab/benchmark")
    if r.status_code == 404:
        pytest.skip("no published benchmark in this checkout")
    ident = r.json()["served_benchmark_identity"]
    assert ident["forecast_harmonic_features"] == LIBM_V1
    assert ident["benchmark_version"] == BENCHMARK_VERSIONS[LIBM_V1]
    assert ident["new_runs_default"] == CANONICAL_V2 and "SIMULATED" in ident["note"]
