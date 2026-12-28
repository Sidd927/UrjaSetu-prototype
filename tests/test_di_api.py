"""di-5.0 workbench report and /api/di (SYNTHETIC). One demonstration world is computed once and shared; the report
must agree with the experiment's own evaluation of the same seed (API/report consistency)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from urjasetu.di import ACTION_STATUS
from urjasetu.di.api import app
from urjasetu.di.evaluate import evaluate_dataset
from urjasetu.di.experiment import world_dataset
from urjasetu.di.report import check_report_seed

SEED, WEEK = 975001, 80
client = TestClient(app)


@pytest.fixture(scope="module")
def report() -> dict[str, Any]:
    r = client.post("/runs", json={"seed": SEED, "week": WEEK})
    assert r.status_code == 201, r.text
    assert r.headers["x-urjasetu-mode"] == "SIMULATION"
    out: dict[str, Any] = r.json()
    return out


def test_meta_is_labelled_and_lists_no_live_integration() -> None:
    r = client.get("/meta")
    assert r.status_code == 200 and r.headers["x-urjasetu-mode"] == "SIMULATION"
    m = r.json()
    assert "SYNTHETIC" in m["label"] and "REAL PUBLIC DATA" in m["real_label"]
    assert m["live_integrations"].startswith("none") and m["status"] == ACTION_STATUS
    assert m["suggested_inspection"].startswith("PROPOSED")
    assert [d["world_type"] for d in m["demo_seeds"]] == ["I", "N", "G", "IW"]
    assert m["track_p"]["status"].startswith(("not run", "published"))


@pytest.mark.parametrize("seed", [979001, 979060, 970001, 969001, 961001, 123])
def test_reserved_and_unregistered_seeds_are_refused(seed: int) -> None:
    r = client.post("/runs", json={"seed": seed, "week": WEEK})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["code"] == "reserved_seed"
    with pytest.raises(ValueError):
        check_report_seed(seed)


def test_bad_requests_are_problems() -> None:
    r = client.post("/runs", json={"seed": SEED, "week": 12})
    assert r.status_code == 422 and r.json()["code"] == "invalid_request"
    r = client.post("/runs", json={"seed": SEED, "week": WEEK, "issue_work_order": True})
    assert r.status_code == 422 and r.json()["code"] == "invalid_request"


def test_unpublished_results_are_404_problems() -> None:
    for path in ("/track-p",):
        r = client.get(path)
        assert r.status_code in (200, 404)
        if r.status_code == 404:
            assert r.json()["code"] == "no_results"


def test_report_has_every_workbench_element(report: dict[str, Any]) -> None:
    assert report["evidence_class"] == "SYNTHETIC" and "SYNTHETIC" in report["label"]
    assert report["status"] == ACTION_STATUS
    prov = report["provenance"]
    for k in ("run_id", "engine", "protocol", "code_fingerprint", "config_hash", "seed", "world_type", "dataset",
              "unit", "horizon", "as_of", "latest_usable_day"):
        assert k in prov
    assert "not a DT" in prov["unit"]
    wk = report["week"]
    assert wk["new_problem_list_size"] == len(report["list"]) <= wk["budget_k"]
    assert wk["policy"].startswith(("M list", "H*"))
    assert sum(report["excluded"].values()) >= 0 and report["excluded_examples"] is not None
    for c in report["list"]:
        assert c["status"] == "PROPOSED" and c["suggested_inspection"].startswith("PROPOSED")
        assert c["reason_codes"] and c["confidence"] in ("normal", "downgraded")
        assert set(c["retrospective_outcome"]) == {"label_known", "evening_interruption", "severe",
                                                   "first_event_hours_after_as_of"}
    methods = {row["method"] for row in report["comparison"]}
    assert {"R", "H*", "M", "system", "Oracle"} <= methods
    assert {"picks", "true_positives", "false_alerts", "misses_in_quiet_set"} <= set(report["this_week_retrospective"])


def test_report_agrees_with_the_experiment(report: dict[str, Any]) -> None:
    res = evaluate_dataset(world_dataset(SEED), band=False)
    by = {row["method"]: row for row in report["comparison"]}
    assert by["M"]["p_at_k"] == res["methods"]["M"]["new"]["p_at_k"]
    assert by["H*"]["p_at_k"] == res["methods"]["H*"]["new"]["p_at_k"]
    assert by["system"]["p_at_k"] == res["system"]["new"]["p_at_k"]
    assert report["week"]["h_star"] == res["h_star"]["new"]["method"]


def test_cache_serves_identical_inputs(report: dict[str, Any]) -> None:
    again = client.post("/runs", json={"seed": SEED, "week": WEEK}).json()
    assert again["provenance"]["cache"].startswith("served from the in-process cache")
    assert again["list"] == report["list"]


def test_mounted_in_the_unified_server(tmp_path: Path) -> None:
    from urjasetu.api import RunRequest
    from urjasetu.server import RUN_PATHS, create_server

    assert "/api/di/runs" in RUN_PATHS   # counted against the server's concurrency cap
    synthetic = RunRequest(load="synthetic", outages="synthetic", prices="none")
    c = TestClient(create_server(synthetic, warm_start=False, web_dist=tmp_path / "w", console_dist=tmp_path / "c"))
    r = c.get("/api/di/meta")
    assert r.status_code == 200 and r.headers["x-urjasetu-mode"] == "SIMULATION"
    assert r.json()["status"] == ACTION_STATUS
