"""The unified server: one address for both APIs, the console and the web app, with no path escapes."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from urjasetu.api import RunRequest
from urjasetu.lab.api import app as lab_mod
from urjasetu.server import create_server

SYNTHETIC = RunRequest(load="synthetic", outages="synthetic", prices="none")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, Path]:
    root = tmp_path_factory.mktemp("site")
    web, console = root / "web", root / "console"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<html>web-spa</html>")
    (web / "favicon.svg").write_text("<svg/>")
    (web / "assets" / "app.js").write_text("console.log(1)")
    console.mkdir()
    (console / "index.html").write_text("<html>operator-console</html>")
    (root / "secret.txt").write_text("outside both builds")
    return root, web, console


@pytest.fixture(scope="module")
def client(built: tuple[Path, Path, Path], tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    _, web, console = built
    lab_mod.RUNS_DIR = tmp_path_factory.mktemp("runs")
    return TestClient(create_server(SYNTHETIC, warm_start=False, web_dist=web, console_dist=console))


def test_both_apis_share_one_address(client: TestClient) -> None:
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/api/lab/health").json()["mode"] == "SIMULATION"
    assert "normal" in {p["name"] for p in client.get("/api/lab/presets").json()}


def test_readiness_turns_green_after_the_first_pipeline_run(client: TestClient) -> None:
    before = client.get("/api/ready")
    assert before.status_code == 503 and before.json()["ready"] is False
    client.get("/api/overview")  # triggers the first (synthetic) pipeline run
    after = client.get("/api/ready")
    assert after.status_code == 200 and after.json()["ready"] is True
    assert after.json()["web_built"] and after.json()["console_built"]


def test_static_builds_and_client_routes(client: TestClient) -> None:
    assert "web-spa" in client.get("/").text
    assert "web-spa" in client.get("/app/overview").text  # client-side route
    assert client.get("/favicon.svg").text == "<svg/>"
    assert client.get("/assets/app.js").status_code == 200
    assert "operator-console" in client.get("/console/").text


def test_no_escape_from_the_build_directories(client: TestClient) -> None:
    for path in ("/..%2Fsecret.txt", "/%2E%2E/secret.txt", "/assets/../../secret.txt", "/console/../secret.txt"):
        r = client.get(path)
        assert "outside both builds" not in r.text, path


def test_unknown_api_paths_are_404_not_the_spa(client: TestClient) -> None:
    assert client.get("/api/nope").status_code == 404
    assert client.get("/api").status_code == 404
    r = client.get("/api/lab/nope")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/problem+json")


def test_security_headers_and_gzip(client: TestClient) -> None:
    r = client.get("/api/timeline", headers={"Accept-Encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-urjasetu-mode"] == "SIMULATION"
    assert isinstance(r.json()["hours"], list)  # decoded content is unchanged


def test_csp_on_pages_but_not_on_api_docs(client: TestClient) -> None:
    csp = client.get("/").headers["content-security-policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "content-security-policy" not in client.get("/docs").headers


def test_oversized_bodies_are_refused_before_any_work(client: TestClient) -> None:
    big = {"load": "synthetic", "pad": "x" * 70_000}
    for path in ("/api/runs", "/api/lab/runs"):
        r = client.post(path, json=big)
        assert r.status_code == 413 and r.headers["content-type"].startswith("application/problem+json"), path


def test_a_chunked_body_cannot_slip_past_the_limit(client: TestClient) -> None:
    def chunks():  # no Content-Length: the server has to count what arrives
        yield b'{"load": "synthetic", "pad": "'
        for _ in range(8):
            yield b"x" * 10_000
        yield b'"}'

    r = client.post("/api/runs", content=chunks(), headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["code"] == "too_large"
    assert r.headers["x-content-type-options"] == "nosniff"  # refusals still carry the security headers


def test_the_body_limit_stops_reading_and_never_calls_the_app() -> None:
    import asyncio

    from urjasetu.server import BodyLimit

    called: list[bytes] = []

    async def app(scope, receive, send):  # type: ignore[no-untyped-def]
        called.append((await receive())["body"])

    def run(parts: list[bytes]) -> tuple[int, int]:
        messages = [{"type": "http.request", "body": p, "more_body": i < len(parts) - 1} for i, p in enumerate(parts)]
        read = {"n": 0}
        sent: list[dict] = []

        async def receive():  # type: ignore[no-untyped-def]
            read["n"] += 1
            return messages.pop(0)

        async def send(message):  # type: ignore[no-untyped-def]
            sent.append(message)

        scope = {"type": "http", "method": "POST", "headers": [], "path": "/api/runs"}
        asyncio.run(BodyLimit(app, max_bytes=100)(scope, receive, send))
        return (sent[0]["status"] if sent else 0), read["n"]

    status, reads = run([b"a" * 60, b"b" * 60, b"c" * 60, b"d" * 60])
    assert status == 413 and reads == 2 and not called  # stopped at the chunk that crossed the limit
    assert run([b"a" * 40, b"b" * 40]) == (0, 2) and called == [b"a" * 40 + b"b" * 40]  # replayed whole


def test_replies_share_the_simulation_cap(built: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    from urjasetu import server

    monkeypatch.setattr(server, "MAX_CONCURRENT_RUNS", 0)  # every slot taken
    _, web, console = built
    busy = TestClient(server.create_server(SYNTHETIC, warm_start=False, web_dist=web, console_dist=console))
    r = busy.post("/api/notify/replies", json={"household_id": "hh_000", "event_at": "2019-06-28T21:00:00", "choice": "skip"})
    assert r.status_code == 429 and r.json()["code"] == "busy"


def test_access_logs_never_carry_a_query_string() -> None:
    import logging

    from urjasetu.server import RedactQuery

    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                               ("127.0.0.1:5000", "GET", "/api/notify/exotel/keypress?key=SECRET&From=09999999999", "1.1", 200), None)
    assert RedactQuery().filter(record)
    line = record.getMessage()
    assert "SECRET" not in line and "0999" not in line and "/api/notify/exotel/keypress?[redacted]" in line
    assert any(isinstance(f, RedactQuery) for f in logging.getLogger("uvicorn.access").filters)


def test_concurrent_simulations_are_capped(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import threading
    import time

    from urjasetu.lab.api import app as lab_app_mod

    gate = threading.Event()
    real = lab_app_mod.run_scenario

    def slow(cfg):  # type: ignore[no-untyped-def]
        gate.wait(10)
        return real(cfg)

    monkeypatch.setattr(lab_app_mod, "run_scenario", slow)
    body = {"preset": "normal", "seed": 991, "overrides": {"season_days": 6, "history_days": 150,
            "fleet": {"n_transformers": 2, "homes_per_transformer": 30, "transformer_rating_kva": 30.0}}}
    results: list[int] = []
    workers = [threading.Thread(target=lambda i=i: results.append(client.post("/api/lab/runs", json={**body, "seed": 991 + i}).status_code))
               for i in range(2)]
    for w in workers:
        w.start()
    time.sleep(0.5)  # both runs are now inside the engine
    third = client.post("/api/lab/runs", json={**body, "seed": 999})
    gate.set()
    for w in workers:
        w.join(30)
    assert third.status_code == 429 and third.json()["code"] == "busy"
    assert sorted(results) == [201, 201]
