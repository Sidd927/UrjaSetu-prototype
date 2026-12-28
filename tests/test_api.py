"""API contract tests, on the synthetic pipeline so they need no datasets or network."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from urjasetu import api as api_module
from urjasetu import notify, pipeline, telephony
from urjasetu.api import RunRequest, create_app

SYNTHETIC = RunRequest(load="synthetic", outages="synthetic", prices="none")


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(SYNTHETIC, warm_start=False))


@pytest.mark.parametrize(
    "path", ["/api/overview", "/api/forecast", "/api/grid-stress", "/api/fleet", "/api/fleet/state/0", "/api/measurement", "/api/reliability", "/api/feeder-twin", "/api/targeting", "/api/value-streams", "/api/notifications", "/api/settlement", "/api/dispatch/rounds", "/api/timeline"]
)
def test_every_data_endpoint_states_its_sources_and_is_strict_json(client, path):
    res = client.get(path)
    assert res.status_code == 200
    body = res.json()
    assert "SYNTHETIC" in body["sources"]["load"]
    assert "SIMULATED" in body["sources"]["fleet"] and "SIMULATED" in body["sources"]["dispatch"]
    json.dumps(body, allow_nan=False)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_forecast_covers_three_days_with_ordered_bands(client):
    hours = client.get("/api/forecast").json()["hours"]
    assert len(hours) == 72
    assert all(h["p10_kw"] <= h["p50_kw"] <= h["p90_kw"] for h in hours)


def test_grid_stress_reports_unavailable_without_prices(client):
    body = client.get("/api/grid-stress").json()
    assert body["available"] is False and body["hours"] == []


def test_every_household_decision_has_a_reason(client):
    timestep = client.get("/api/dispatch/rounds").json()["rounds"][0]["timestep"]
    decisions = client.get(f"/api/dispatch/rounds/{timestep}").json()["decisions"]
    assert len(decisions) == 40
    assert all(d["reason"] for d in decisions)


def test_unknown_steps_return_404(client):
    assert client.get("/api/fleet/state/999").status_code == 404
    assert client.get("/api/dispatch/rounds/999").status_code == 404


def test_new_run_rejects_bad_source_and_reports_missing_data(client, monkeypatch, tmp_path):
    assert client.post("/api/runs", json={"load": "made_up"}).status_code == 422
    monkeypatch.setattr(pipeline, "EMARC_FEEDER", tmp_path / "missing.csv")
    assert client.post("/api/runs", json={"load": "emarc"}).status_code == 409


def test_new_run_replaces_current_run(client):
    res = client.post("/api/runs", json=SYNTHETIC.model_dump())
    assert res.status_code == 201
    assert res.json()["rounds"] == len(client.get("/api/dispatch/rounds").json()["rounds"])


def test_no_household_is_asked_for_more_than_its_load(client):
    overview = client.get("/api/overview").json()
    forecast = {h["timestamp"]: h for h in client.get("/api/forecast").json()["hours"]}
    for round_ in client.get("/api/dispatch/rounds").json()["rounds"]:
        cap = forecast[round_["timestamp"]]["p50_kw"] / overview["households"]
        for d in client.get(f"/api/dispatch/rounds/{round_['timestep']}").json()["decisions"]:
            assert d["offered_kwh"] <= cap + 1e-9


def test_timeline_has_every_hour_and_home_and_matches_the_rounds(client):
    body = client.get("/api/timeline").json()
    assert len(body["hours"]) == 72
    assert all(len(h["homes"]) == 40 and all(home["reason"] for home in h["homes"]) for h in body["hours"])
    assert set(body["zones"]) == {home["zone"] for home in body["hours"][0]["homes"]}
    for round_ in client.get("/api/dispatch/rounds").json()["rounds"]:
        hour = body["hours"][round_["timestep"]]
        assert hour["target_kwh"] == round_["target_kwh"]
        assert abs(hour["delivered_kwh"] - round_["delivered_kwh"]) < 1e-9
        assert [h["id"] for h in hour["homes"] if h["selected"]] == round_["selected_households"]


def test_timeline_marks_homes_used_earlier_that_day_outside_rounds(client):
    hours = client.get("/api/timeline").json()["hours"]
    used = set()
    for hour in hours[:24]:
        if hour["target_kwh"] == 0:
            for home in hour["homes"]:
                if home["id"] in used and home["reason"] == "ready":
                    raise AssertionError(f"{home['id']} shown ready after its daily event")
        used.update(h["id"] for h in hour["homes"] if h["selected"])


def test_module_level_app_exists_for_uvicorn():
    # uvicorn's entry point is the unified server, which carries this API's routes plus the lab and static files.
    from urjasetu import server

    paths = {getattr(r, "path", "") for r in server.app.routes}
    assert {"/health", "/api/overview", "/api/timeline", "/api/lab"} <= paths


def test_settlement_endpoints_are_empty_rather_than_invented_without_prices(client):
    assert client.get("/api/settlement").json()["settlement"] is None
    assert client.get("/api/measurement").json()["measurement"] is None
    assert client.get("/api/reliability").json()["reliability"] is None
    assert client.get("/api/feeder-twin").json()["feeder_twin"] is None
    assert client.get("/api/value-streams").json()["value_streams"] is None


def test_nested_results_become_strict_json():
    cleaned = api_module._clean_tree({"a": [float("nan"), 1.5], "b": {"c": float("nan")}, "d": "text"})
    assert cleaned == {"a": [None, 1.5], "b": {"c": None}, "d": "text"}


def test_safety_gate_results_are_reported(client):
    gate = client.get("/api/overview").json()["safety_gate"]
    assert gate["gate_version"] and gate["approved_calls"] > 0
    assert gate["reserve_breaches"] == 0 and gate["worst_end_soc"] is None
    detail = client.get("/api/safety").json()
    assert detail["vetoes"] == [] and detail["reserve_breaches"] == [] and "sources" in detail


def test_notifications_cover_every_called_home_and_carry_no_phone_numbers(client):
    body = client.get("/api/notifications").json()
    assert body["label"].startswith("SIMULATED")
    rounds = client.get("/api/dispatch/rounds").json()["rounds"]
    called = {h for x in rounds for h in x["selected_households"] + x["unanswered_households"]}
    calls = {m["household_id"] for m in body["messages"] if m["kind"] == "event_call"}
    assert calls == called
    assert all("phone" not in m for m in body["messages"])


def test_silence_is_not_a_yes_and_only_homes_that_join_are_thanked(client):
    body = client.get("/api/notifications").json()
    rounds = client.get("/api/dispatch/rounds").json()["rounds"]
    joined = {(x["timestamp"], h) for x in rounds for h in x["selected_households"]}
    silent = {(x["timestamp"], h) for x in rounds for h in x["unanswered_households"]}
    assert joined and silent, "the assumed answer rate should leave some homes on each side"
    calls = {(m["event_at"], m["household_id"]): m for m in body["messages"] if m["kind"] == "event_call"}
    assert all(calls[k]["reply"] == {"choice": "join", "source": "assumed"} for k in joined)
    assert all(calls[k]["reply"] == {"choice": "no_answer", "source": "assumed"} for k in silent)
    thanked = {(m["event_at"], m["household_id"]) for m in body["messages"] if m["kind"] == "credit_sms"}
    assert thanked <= joined
    assert body["assumed_join_rate"] == pytest.approx(0.45)


def test_no_call_or_text_is_planned_outside_the_send_window(client):
    messages = client.get("/api/notifications").json()["messages"]
    assert messages
    for m in messages:
        assert notify.in_hours(pd.Timestamp(m["send_at"]), notify.send_hours(m["kind"])), m


def test_notifications_filter_to_one_home(client):
    one = client.get("/api/notifications", params={"household_id": "hh_001"}).json()["messages"]
    assert all(m["household_id"] == "hh_001" for m in one)


@pytest.fixture
def replying(tmp_path):
    """A fresh app per test, since replies change the run, with its reply log kept out of the repo."""
    return TestClient(create_app(SYNTHETIC, warm_start=False, replies_log=tmp_path / "replies.jsonl", background_reruns=False)), tmp_path / "replies.jsonl"


def first_call(client):
    return next(m for m in client.get("/api/notifications").json()["messages"] if m["kind"] == "event_call")


def test_a_simulated_skip_refills_the_hour_and_the_home_keeps_its_call(replying):
    client, log = replying
    call = first_call(client)
    res = client.post("/api/notify/replies", json={"household_id": call["household_id"], "event_at": call["event_at"], "choice": "skip"})
    assert res.status_code == 201
    body = res.json()
    assert body["reply"]["source"] == "simulated" and body["run_version"] == 1
    assert call["household_id"] not in body["round"]["selected_households"]
    decisions = client.get(f"/api/dispatch/rounds/{body['round']['timestep']}").json()["decisions"]
    assert next(d for d in decisions if d["household_id"] == call["household_id"])["reason"] == "excluded: declined_by_phone"
    kept = [m for m in client.get(f"/api/notifications?household_id={call['household_id']}").json()["messages"] if m["event_at"] == call["event_at"] and m["kind"] == "event_call"]
    assert kept and kept[0]["reply"]["choice"] == "skip"
    assert json.loads(log.read_text())["choice"] == "skip"
    # Pressing 1 afterwards takes the latest reply, and the home is called again.
    again = client.post("/api/notify/replies", json={"household_id": call["household_id"], "event_at": call["event_at"], "choice": "join"}).json()
    assert call["household_id"] in again["round"]["selected_households"]


def test_pressing_1_turns_an_assumed_silence_into_a_counted_home(replying):
    client, _ = replying
    silent = next(m for m in client.get("/api/notifications").json()["messages"]
                  if m["kind"] == "event_call" and m["reply"] == {"choice": "no_answer", "source": "assumed"})
    body = client.post("/api/notify/replies", json={"household_id": silent["household_id"], "event_at": silent["event_at"], "choice": "join"}).json()
    assert silent["household_id"] in body["round"]["selected_households"]
    assert silent["household_id"] not in body["round"]["unanswered_households"]


def test_a_burst_of_replies_shares_one_rerun(tmp_path, monkeypatch):
    """Three replies that arrive while a rerun is running share one more rerun.

    Events order the threads, not sleeps: the other three replies are sent only once the first reply's rerun has
    started, and that rerun finishes only once all three have asked for a rerun and are waiting for it. The timeouts
    only stop a broken build from hanging; a passing run never waits on them."""
    import threading
    import types

    hang = 30  # seconds
    real, runs, first = api_module.run_pipeline, [], {}
    slow_started, gate = threading.Event(), threading.Event()

    def counted(**kw):
        runs.append(dict(kw.get("replies") or {}))
        if "run" not in first:
            first["run"] = real(**kw)
        elif len(runs) == 2:  # the first reply's rerun is slow: it holds here while the other three replies arrive
            slow_started.set()
            gate.wait(hang)
        return first["run"]

    asked, queues = threading.Semaphore(0), []

    class ReplyQueue(threading.Condition):
        """The app's reply queue. A request waits on it only after asking for its rerun, so each wait is one ask."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            queues.append(self)

        def wait_for(self, predicate, timeout=None):
            asked.release()
            return super().wait_for(predicate, timeout)

    monkeypatch.setattr(api_module, "run_pipeline", counted)
    # Only api.py sees this threading module, whose Condition is the reply queue above.
    monkeypatch.setattr(api_module, "threading", types.SimpleNamespace(**{**vars(threading), "Condition": ReplyQueue}))
    client = TestClient(create_app(SYNTHETIC, warm_start=False, replies_log=tmp_path / "replies.jsonl", background_reruns=False))
    assert len(queues) == 1, "the app should make one Condition, its reply queue"
    calls = [m for m in client.get("/api/notifications").json()["messages"] if m["kind"] == "event_call"][:4]
    keys = [(m["event_at"], m["household_id"]) for m in calls]
    assert len(set(keys)) == 4
    answers: dict[int, tuple[int, int | None]] = {}

    def press(i, m):
        res = client.post("/api/notify/replies", json={"household_id": m["household_id"], "event_at": m["event_at"], "choice": "join"})
        answers[i] = (res.status_code, res.json().get("run_version"))

    workers = [threading.Thread(target=press, args=(i, m)) for i, m in enumerate(calls)]
    try:
        workers[0].start()
        assert slow_started.wait(hang), "the first reply never started its rerun"
        for w in workers[1:]:
            w.start()
        for _ in workers[1:]:
            assert asked.acquire(timeout=hang), "a reply in the burst never asked for its rerun"
        assert len(runs) == 2, "nothing else may run while the burst waits on the slow rerun"
    finally:
        gate.set()
        for w in workers:
            w.join(hang)
    assert not any(w.is_alive() for w in workers)
    assert len(runs) == 3  # the first run, the slow rerun, and one shared rerun for the other three replies
    assert runs[1] == {keys[0]: "join"}
    assert runs[2] == dict.fromkeys(keys, "join")
    # All four replies are answered from that shared rerun: version 2 (the slow rerun was version 1).
    assert [answers.get(i) for i in range(4)] == [(201, 2)] * 4


def test_a_simulated_reply_needs_a_call_in_this_run(replying):
    client, _ = replying
    res = client.post("/api/notify/replies", json={"household_id": "hh_none", "event_at": "2019-06-28T21:00:00", "choice": "skip"})
    assert res.status_code == 404


def exotel(tmp_path, monkeypatch):
    """An app with one placed call in its registry, as scripts/notify_send.py leaves it, and the flow's secret set."""
    monkeypatch.setenv(telephony.SECRET_ENV, "s3cret")
    registry, log = tmp_path / "calls.json", tmp_path / "replies.jsonl"
    client = TestClient(create_app(SYNTHETIC, warm_start=False, replies_log=log, background_reruns=False, calls_registry=registry))
    call = first_call(client)
    registry.write_text(json.dumps({"c1": {"household_id": call["household_id"], "event_at": call["event_at"], "language": "hi", "prompt": call["texts"]["hi"], "sent_at": "x"}}))
    return client, log, call


def test_the_flow_reads_the_prompt_for_a_call_placed_here(tmp_path, monkeypatch):
    client, _, call = exotel(tmp_path, monkeypatch)
    res = client.get(telephony.PROMPT_PATH, params={"key": "s3cret", "CallSid": "c1"})
    assert res.status_code == 200 and res.json()["gather_prompt"]["text"] == call["texts"]["hi"]
    assert client.get(telephony.PROMPT_PATH, params={"key": "s3cret", "CallSid": "other"}).status_code == 404


def test_a_real_keypress_is_recorded_and_reruns_dispatch(tmp_path, monkeypatch):
    client, log, call = exotel(tmp_path, monkeypatch)
    res = client.get(telephony.KEYPRESS_PATH, params={"key": "s3cret", "CallSid": "c1", "digits": '"2"', "CallFrom": "09999999999"})
    assert res.status_code == 200
    replies = client.get("/api/notify/replies").json()
    assert replies["run_version"] == 1 and replies["replies"][0]["source"] == "real"
    assert (replies["replies"][0]["household_id"], replies["replies"][0]["event_at"]) == (call["household_id"], call["event_at"])
    assert "09999999999" not in log.read_text()
    round_ = next(r for r in client.get("/api/dispatch/rounds").json()["rounds"] if r["timestamp"] == call["event_at"])
    assert call["household_id"] not in round_["selected_households"]


def test_an_unused_key_records_nothing_and_takes_the_other_branch(tmp_path, monkeypatch):
    client, log, _ = exotel(tmp_path, monkeypatch)
    res = client.get(telephony.KEYPRESS_PATH, params={"key": "s3cret", "CallSid": "c1", "digits": '"7"'}, follow_redirects=False)
    assert res.status_code == 302 and not log.exists()


@pytest.mark.parametrize("params,status", [({"CallSid": "c1", "digits": '"2"'}, 403), ({"key": "guess", "CallSid": "c1", "digits": '"2"'}, 403), ({"key": "s3cret", "CallSid": "forged", "digits": '"2"'}, 404)])
def test_a_keypress_without_the_secret_or_for_another_call_is_refused(tmp_path, monkeypatch, params, status):
    client, log, _ = exotel(tmp_path, monkeypatch)
    assert client.get(telephony.KEYPRESS_PATH, params=params).status_code == status
    assert not log.exists()


def test_the_flow_endpoints_are_off_until_a_secret_is_set(replying, monkeypatch):
    client, _ = replying
    monkeypatch.delenv(telephony.SECRET_ENV, raising=False)
    assert client.get(telephony.KEYPRESS_PATH, params={"CallSid": "c1", "digits": '"2"'}).status_code == 503
