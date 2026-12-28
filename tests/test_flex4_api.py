"""flex-4.0 watch-list report, CLI demo and /api/flex4 (SIMULATED). One demonstration subdivision is computed once and
shared; the report must agree with the experiment's own evaluation of the same seed (API/report consistency)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from urjasetu.flex4 import cli
from urjasetu.flex4.api import app
from urjasetu.flex4.config import RHO_MED_CALIBRATED, ActionConfig, DataConfig, TruthConfig, UrjaConfig, WorldConfig
from urjasetu.flex4.experiment import evaluate
from urjasetu.flex4.protection import run_truth
from urjasetu.flex4.report import ACTION_CATALOGUE, NOT_ISSUED, check_report_seed
from urjasetu.flex4.world import build_world

SEED = 965003
client = TestClient(app)
pytestmark = pytest.mark.skipif(RHO_MED_CALIBRATED is None, reason="rho_med is not calibrated")


@pytest.fixture(scope="module")
def bundle() -> dict[str, Any]:
    r = client.post("/runs", json={"seed": SEED})
    assert r.status_code == 201, r.text
    assert r.headers["x-urjasetu-mode"] == "SIMULATION"
    out: dict[str, Any] = r.json()
    return out


def test_meta_is_labelled_and_lists_no_live_integration() -> None:
    r = client.get("/meta")
    assert r.status_code == 200
    assert r.headers["x-urjasetu-mode"] == "SIMULATION"
    m = r.json()
    assert "SIMULATED" in m["label"]
    assert m["live_integrations"].startswith("none")
    assert m["status"] == NOT_ISSUED
    assert {a["action"] for a in m["actions"]} == {"watch", "inspect", "rebalance", "tie", "link", "augment"}
    assert any(x["kind"] == "oracle" for x in m["methods"])


@pytest.mark.parametrize("seed", [969001, 969060, 960001, 949001, 959030, 123])
def test_reserved_and_unregistered_seeds_are_refused(seed: int) -> None:
    r = client.post("/runs", json={"seed": seed})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["code"] == "reserved_seed"
    with pytest.raises(ValueError):
        check_report_seed(seed)


def test_bad_requests_are_problems() -> None:
    assert client.post("/runs", json={"seed": SEED, "data_variant": "D9"}).json()["code"] == "bad_variant"
    r = client.post("/runs", json={"seed": SEED, "work_order": True})
    assert r.status_code == 422 and r.json()["code"] == "invalid_request"
    assert client.post("/runs", json={"seed": SEED, "k": 0}).status_code == 422


def test_results_are_absent_or_published() -> None:
    for path in ("/results", "/dev-results", "/calibration"):
        r = client.get(path)
        assert r.status_code in (200, 404)
        if r.status_code == 404:
            assert r.json()["code"] == "no_results"
        else:
            assert "SIMULATED" in r.json()["label"]


def test_watchlist_cards_carry_every_required_field(bundle: dict[str, Any]) -> None:
    assert bundle["simulated"] is True and "SIMULATED" in bundle["label"]
    cards = bundle["step4_watchlist"]
    assert len(cards) == 12
    for c in cards:
        assert re.fullmatch(r"SYN-F\d-DT\d\d", c["id"])
        assert c["status"] == NOT_ISSUED
        assert "MMC:MSC/DB/01/2018" in c["archetype"]
        assert c["horizon"].startswith("30 days")
        assert 0.0 <= c["p_event"] <= 1.0
        assert {"phase_p95_of_full_load", "circuit_phase_peak_of_mccb", "mccb_headroom_a"} <= set(c["loading"])
        assert c["data"]["confidence"] in ("Low", "Medium", "High")
        assert c["reasons"]
        assert c["recommended"]["action"] in ("rebalance", "tie", "link", "augment", "watch")
    assert [c["rank"] for c in cards] == list(range(1, 13))
    assert bundle["step7_actions"] == ACTION_CATALOGUE


def test_every_method_gets_the_same_visits_and_budget(bundle: dict[str, Any]) -> None:
    rows = {c["method"]: c for c in bundle["step9_comparison"]}
    assert set(rows) == {"Q", "B", "R", "S", "G", "H", "U", "U-allhours", "U-risk", "O-stress", "O-benefit"}
    for c in rows.values():
        assert c["spend_visits"] == 12 * 2_500
        assert c["spend_corrective"] <= 300_000
    assert rows["O-stress"]["kind"] == rows["O-benefit"]["kind"] == "oracle"
    plan = bundle["step8_budget"]["plan"]
    assert len(plan) == 12 and plan[-1]["cumulative_predicted_spend"] <= 300_000


def test_report_matches_the_experiment_evaluation(bundle: dict[str, Any]) -> None:
    assert RHO_MED_CALIBRATED is not None
    world = build_world(SEED, WorldConfig(rho_med=RHO_MED_CALIBRATED))
    truth = run_truth(world, TruthConfig())
    res = evaluate(world, truth, DataConfig("D0"), UrjaConfig(), {"base": ActionConfig()})
    rows = {c["method"]: c for c in bundle["step9_comparison"]}
    for m in ("H", "U", "O-benefit"):
        assert rows[m]["avoided_gap_cih"] == pytest.approx(res["outcome"]["base"][m]["avoided_gap_cih"], abs=0.06)
        assert rows[m]["p_at_k"] == pytest.approx(res["rank"][m]["k12"]["p_at_k"], abs=1e-3)
    assert bundle["step11_outcomes"]["no_action"]["dts_with_gap_event"] == res["no_action"]["positives"]


def test_provenance_and_cache(bundle: dict[str, Any]) -> None:
    pv = bundle["provenance"]
    assert re.fullmatch(r"[0-9a-f]{12}", pv["run_id"])
    assert re.fullmatch(r"[0-9a-f]{16}", pv["versions"]["code_fingerprint"])
    assert pv["time_zone"].startswith("IST") and pv["interval"] == "15 min"
    assert pv["seed"] == SEED and pv["seed_purpose"] == "demo"
    assert "SIMULATED OUTCOME" in bundle["outcome_label"]
    again = client.post("/runs", json={"seed": SEED}).json()
    assert again["provenance"]["run_id"] == pv["run_id"]
    assert again["provenance"]["cache"].startswith("served from the in-process cache")


def test_cli_demo_refuses_holdout_seeds(tmp_path: Path) -> None:
    assert cli.main(["demo", "--seed", "969001", "--root", str(tmp_path)]) == 2
    assert not any(tmp_path.rglob("watchlist.json"))
