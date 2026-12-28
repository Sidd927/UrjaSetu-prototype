"""The HTTP interface: same outer shape everywhere, readable errors, separate sessions, nothing that acts for real."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from urjasetu.api import RunRequest
from urjasetu.server import create_server
from urjasetu.vpp import api as vpp_api
from urjasetu.vpp.api import app
from urjasetu.vpp.evidence import Evidence
from urjasetu.vpp.notifications import TEXT

SCRIPT = Path(__file__).parents[2] / "scripts/vpp_verify_report.py"


@pytest.fixture
def api():
    c = TestClient(app, headers={"X-Demo-Session": "test"})
    assert c.post("/reset", json={}).status_code == 200
    return c


def flow(c: TestClient) -> None:
    assert c.post("/event", json={"operator": "Asha"}).status_code == 201
    for path in ("/event/notify",):
        assert c.post(path).status_code == 200
    assert c.post("/event/dispatch", json={}).status_code == 200
    assert c.post("/event/settle", json={}).status_code == 200


def test_the_whole_workflow_over_http(api):
    flow(api)
    e = api.get("/event").json()["data"]["event"]
    assert e["state"] == "settled" and e["operator"] == "Asha"
    s = api.get("/event/settlement").json()["data"]
    assert s["energy"]["delivered_kwh"] > 0 and s["energy"]["exported_kwh"] == 0
    r = api.get("/event/report").json()["data"]
    assert r["audit"]["verified"] and len(r["content_sha256"]) == 64
    assert api.get("/event/network").json()["data"]["rows"]


def test_every_answer_says_what_it_is(api):
    flow(api)
    paths = ("/meta", "/overview", "/forecast", "/fleet", "/event", "/event/messages", "/event/results", "/event/network",
             "/event/settlement", "/event/report", "/economics", "/interfaces", "/evidence")  # fmt: skip
    for p in paths:
        r = api.get(p)
        body = r.json()
        assert r.status_code == 200, p
        assert body["label"].startswith("SIMULATION") and body["evidence"] in {e.value for e in Evidence}, p
        assert r.headers["x-urjasetu-mode"] == "SIMULATION" and r.headers["cache-control"] == "no-store"


def test_the_front_page_evening_is_the_demo_and_leaves_no_trace(api):
    """The front page runs its own private copy. It shows the same evening as the demo and does not plan anything in it."""
    before = api.get("/event").json()["data"]
    show = api.get("/showcase").json()
    assert show["evidence"] == "SIMULATED" and show["data"] == api.get("/showcase").json()["data"]
    assert api.get("/event").json()["data"] == before and before["event"] is None
    flow(api)
    m = api.get("/event/results").json()["data"]["metrics"]
    assert show["data"]["metrics"]["delivered_kwh"] == m["delivered_kwh"]
    assert len(show["data"]["homes"]) == 40 and not any(
        h["on_battery"] for h in show["data"]["homes"] if h["kind"] != "eligible"
    )


def test_the_three_evenings_and_the_closing_lists_over_http(api):
    e = api.get("/evenings").json()
    assert "EXPLORATORY" in e["data"]["label"] and set(e["data"]["chosen"]) == {"typical", "favourable", "adverse"}
    assert api.get("/event/lessons").json()["code"] == "no_event"
    for x in api.get("/meta").json()["data"]["evenings"]:
        assert api.post("/reset", json={"seed": x["seed"]}).json()["data"]["seed"] == x["seed"]
        flow(api)
        shown = api.get("/event/results").json()["data"]["metrics"]
        told = e["data"]["chosen"][x["key"]]["row"]
        assert shown["delivered_kwh"] == pytest.approx(told["delivered_kwh"], rel=1e-4)
        lists = api.get("/event/lessons").json()["data"]
        assert lists["did_not"] and lists["untested"]


def test_steps_out_of_order_are_explained(api):
    r = api.post("/event/dispatch", json={})
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["detail"] == "No event yet. Plan one first."
    api.post("/event", json={})
    r = api.post("/event/dispatch", json={})
    assert r.status_code == 409 and "notifications first" in r.json()["detail"]
    assert api.get("/event/results").status_code == 409


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/event", {"rule": "everyone"}),
        ("/event", {"target_kw": -1, "start_block": 76, "minutes": 60}),
        ("/event", {"start_block": 76}),
        ("/event", {"unknown": 1}),
        ("/reset", {"scenario": "n9"}),
        ("/reset", {"seed": -1}),
        ("/event/settle", {"price_book": "free"}),
        ("/emergency-stop", {}),
    ],
)
def test_bad_input_is_a_422_with_no_paths(api, path, body):
    r = api.post(path, json=body)
    assert r.status_code == 422
    assert "/Users" not in r.text and "Traceback" not in r.text


def test_two_browsers_do_not_share_an_event(api):
    api.post("/event", json={})
    other = {"X-Demo-Session": "someone-else"}
    assert api.get("/event", headers=other).json()["data"]["event"] is None
    assert api.get("/event", headers={"X-Demo-Session": "bad session!"}).status_code == 422


def test_reset_brings_everything_back(api):
    before = api.get("/overview").json()
    flow(api)
    api.post("/homes/T01-H001/opt-out", json={"opted_out": True})
    api.post("/reset", json={})
    assert api.get("/overview").json() == before
    assert api.get("/event").json()["data"]["event"] is None


def test_the_emergency_stop_over_http(api):
    api.post("/event", json={})
    assert api.post("/emergency-stop", json={"active": True}).json()["data"]["estop"] is True
    r = api.post("/event/notify")
    assert r.status_code == 409 and "cancelled" in r.json()["detail"]
    assert api.post("/event", json={}).json()["code"] == "emergency_stop"


def test_a_missing_price_stays_missing_over_http(api):
    flow(api)
    s = api.post("/event/settle", json={"custom": {"evening_inr_per_kwh": 8}}).json()["data"]
    assert s["value"]["status"] == "awaiting input"
    assert s["accounts"]["net"] == {"operator": None, "households": None, "combined": None}


def test_a_typed_price_does_not_borrow_the_source_of_ours(api):
    flow(api)
    r = api.post("/event/settle", json={"custom": {"evening_inr_per_kwh": 50}}).json()["data"]["value"]["price_book"]
    assert r["evening_inr_per_kwh"] == 50 and r["basis"]["evening_inr_per_kwh"] == "Typed by the operator, not checked"
    assert r["retail_inr_per_kwh"] is None and r["basis"]["retail_inr_per_kwh"] == "Not supplied"


def test_pages_that_show_a_kind_evening_also_carry_the_failed_claims(api):
    """The demonstration looks better than the registered test, so its pages get the published figures next to it."""
    results = Path(__file__).parents[2] / "docs/vpp/results/benchmark_confirmatory.json"
    b = json.loads(results.read_text(encoding="utf-8"))
    cut = b["summary"]["cut_after_every_event"]["2 hours"]
    seen = api.get("/showcase").json()["data"]["average"]
    assert seen["two_hour_cut"]["backup_lost_home_hours"] == cut["harm_home_hours"] > 0
    assert seen["backup_lost_home_hours"] == b["summary"]["faults"]["forecast_rebound"]["harm_home_hours"] > 0
    many = api.get("/forecast").json()["data"]["many_neighbourhoods"]
    assert many["result"] == "FAIL" and many["coverage"] < 0.75
    # A message plans a charge. It does not promise a family that its backup stays.
    assert all("{reserve}%" in t for t in TEXT["invite"].values())
    assert "plan to leave" in TEXT["invite"]["en"] and "stays" not in TEXT["invite"]["en"]


def test_the_csv_says_it_is_simulated_and_never_leaves_a_blank(api):
    flow(api)
    r = api.get("/event/report.csv")
    lines = r.text.strip().splitlines()
    assert lines[0].startswith("# SIMULATION") and "SIMULATED" in r.headers["content-disposition"]
    assert all(",," not in line and not line.endswith(",") for line in lines[1:])


def test_no_route_can_act_on_the_world():
    """The full list of things this interface can do. A new route must be added here on purpose."""
    posts = {r.path for r in app.routes if "POST" in getattr(r, "methods", set())}
    assert posts == {"/event", "/event/notify", "/event/replies/{home_id}", "/event/dispatch", "/event/settle", "/event/cancel",
                     "/homes/{home_id}/opt-out", "/emergency-stop", "/reset"}  # fmt: skip


def test_it_is_mounted_on_the_main_server(tmp_path):
    main = TestClient(
        create_server(
            RunRequest(load="synthetic", outages="synthetic", prices="none"),
            warm_start=False,
            web_dist=tmp_path,
            console_dist=tmp_path,
        )
    )
    assert main.get("/api/vpp/health").json()["engine"].startswith("vpp-")
    r = main.get("/api/vpp/meta")
    assert r.status_code == 200 and "default-src 'self'" in r.headers["content-security-policy"]


def test_a_downloaded_report_can_be_checked_offline(api, tmp_path: Path):
    """The checker must accept the file exactly as the browser saves it, and notice a change to any part of it."""
    flow(api)
    saved = api.get("/event/report").content

    def run(content: bytes) -> subprocess.CompletedProcess[str]:
        file = tmp_path / "report.json"
        file.write_bytes(content)
        return subprocess.run([sys.executable, str(SCRIPT), str(file)], capture_output=True, text=True, check=False)

    good = run(saved)
    assert good.returncode == 0 and "SIMULATED" in good.stdout, good.stdout + good.stderr

    energy = json.loads(saved)
    energy["data"]["results"]["delivered_kwh"] += 1.0
    assert "does not match its digest" in run(json.dumps(energy).encode()).stdout

    trail = json.loads(saved)
    del trail["data"]["audit"]["entries"][2]
    broken = run(json.dumps(trail).encode())
    assert broken.returncode == 1 and "breaks at entry 2" in broken.stdout
    assert run(b"not json").returncode == 2
    assert run(b"{}").returncode == 1


def test_a_second_comparison_waits_without_blocking_the_console(monkeypatch):
    """The page can ask twice while the three sizes are still being worked out. The console must keep one place in _runs."""
    started, finish = threading.Event(), threading.Event()

    def slow() -> dict[str, list]:
        started.set()
        assert finish.wait(10)
        return {"rows": []}

    monkeypatch.setattr(vpp_api, "scale_table", slow)
    asks = [threading.Thread(target=vpp_api.scenarios) for _ in range(2)]
    asks[0].start()
    assert started.wait(5)
    asks[1].start()
    asks[1].join(0.3)  # long enough to take a place, if it took one
    try:
        assert vpp_api._runs.acquire(timeout=1), "both places are taken by the same calculation"
        vpp_api._runs.release()
    finally:
        finish.set()
        for t in asks:
            t.join(5)
