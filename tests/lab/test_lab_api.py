"""API contract tests (T-API-*): the API is a thin layer over the engine."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from urjasetu.lab.api import app as app_mod

SMALL = {"season_days": 6, "history_days": 150,
         "fleet": {"n_transformers": 2, "homes_per_transformer": 30, "transformer_rating_kva": 30.0}}


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    app_mod.RUNS_DIR = Path(tmp_path_factory.mktemp("runs"))
    host = FastAPI()
    host.mount("/api/lab", app_mod.app)  # same mount point as urjasetu.server
    return TestClient(host)


@pytest.fixture(scope="module")
def run_id(client: TestClient) -> str:
    r = client.post("/api/lab/runs", json={"preset": "normal", "overrides": SMALL})
    assert r.status_code == 201, r.text
    return str(r.json()["run_id"])


def test_health_and_presets(client: TestClient) -> None:
    h = client.get("/api/lab/health")
    assert h.json()["mode"] == "SIMULATION" and h.headers["X-UrjaSetu-Mode"] == "SIMULATION"
    names = {p["name"] for p in client.get("/api/lab/presets").json()}
    assert "normal" in names and "no_eligible" in names


def test_run_roundtrip_and_cache(client: TestClient, run_id: str) -> None:
    again = client.post("/api/lab/runs", json={"preset": "normal", "overrides": SMALL})
    assert again.json()["run_id"] == run_id and again.json()["cached"] is True
    full = client.get(f"/api/lab/runs/{run_id}").json()
    for k in ("summary", "ledger", "economics", "forecast", "timeseries", "households", "events", "fairness"):
        assert k in full
    assert "decisions" not in full and full["audit"]["verified"] is True


def test_decisions_households_exports(client: TestClient, run_id: str) -> None:
    full = client.get(f"/api/lab/runs/{run_id}").json()
    day = next((e["day"] for e in full["events"] if e["status"] == "EVENT"), 0)
    rows = client.get(f"/api/lab/runs/{run_id}/decisions", params={"day": day}).json()
    assert isinstance(rows, list)
    hh = full["households"][0]["hh_id"]
    assert client.get(f"/api/lab/runs/{run_id}/households/{hh}").json()["household"]["hh_id"] == hh
    assert client.get(f"/api/lab/runs/{run_id}/export/csv", params={"table": "households"}).text.startswith("# SIMULATION")
    assert "SIMULATION" in client.get(f"/api/lab/runs/{run_id}/export/html").text
    assert client.get(f"/api/lab/runs/{run_id}/export/json").json()["meta"]["run_id"] == run_id


@pytest.mark.parametrize("body,status", [
    ({"preset": "normal", "overrides": {"safety": {"min_soc_floor": 0.05}}}, 422),
    ({"preset": "normal", "overrides": {"fleet": {"homes_per_transformer": 500, "n_transformers": 12}}}, 422),
    ({"preset": "../etc"}, 422),
    ({"preset": "does_not_exist"}, 404),
    ({"preset": "normal", "extra": 1}, 422),
])
def test_invalid_requests_are_problem_json(client: TestClient, body: dict, status: int) -> None:
    r = client.post("/api/lab/runs", json=body)
    assert r.status_code == status
    assert r.headers["content-type"].startswith("application/problem+json")
    assert "Traceback" not in r.text


def test_unknown_run_and_oversized_body(client: TestClient) -> None:
    assert client.get("/api/lab/runs/run_0000000000000000").status_code == 404
    # Clients normalise '..'; the catch-all route only ever serves the dashboard index, never a file path.
    r = client.get("/api/lab/runs/../../etc/passwd")
    assert "root:" not in r.text
    assert client.get("/api/lab/runs/run_..%2F..%2Fetc").status_code == 404
    big = {"preset": "normal", "overrides": {"description": "x" * 70_000}}
    assert client.post("/api/lab/runs", json=big).status_code == 413
    assert client.get("/api/lab/runs/run_x/export/xml").status_code == 404


def test_zero_eligible_scenario_via_api(client: TestClient) -> None:
    r = client.post("/api/lab/runs", json={"preset": "no_eligible", "overrides": SMALL})
    assert r.status_code == 201
    s = r.json()["summary"]
    assert s["delivered_kwh"] == 0 and s["headline"]["verdict"] == "NO MATERIAL CHANGE"
