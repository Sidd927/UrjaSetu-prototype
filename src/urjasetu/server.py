"""One local server for the whole prototype.

- ``/api/vpp/*``           the virtual power plant (``urjasetu.vpp.api``), SIMULATED; the product;
- ``/health``, ``/api/*``  the real-data pipeline API (``urjasetu.api``), warmed up at startup;
- ``/api/lab/*``           the scenario-lab API (``urjasetu.lab.api.app``), paired synthetic-feeder runs;
- ``/api/investigate/*``   the reliability investigation workbench API (``urjasetu.investigate.api``), SYNTHETIC fixture;
- ``/console/``            the operator console build (``console/dist``);
- ``/`` and the product pages, ``/research``, ``/workbench``, ``/stage5m``, ``/app/...``: the web build (``web/dist``).

Binds to 127.0.0.1 by default and has no login: it is a local demonstration server, not a public service. Nothing here contacts a household or device. Everything is SIMULATED.

Hardening that still matters on localhost, and would matter more if the live call flow were ever exposed:
- request bodies are capped at MAX_BODY_BYTES however they are sent, chunked included;
- every POST that runs a simulation, simulated replies included, shares the MAX_CONCURRENT_RUNS cap. A real keypress
  from the call flow is never refused (a person's reply must not be lost), but its rerun joins one coalesced background
  worker, so a burst of keypresses adds at most one simulation at a time;
- access logs never contain a query string, because the call flow's secret and the caller's number arrive in one.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from urjasetu import __version__
from urjasetu.api import RunRequest, create_app
from urjasetu.di.api import app as di_app
from urjasetu.flex.api import app as flex_app
from urjasetu.flex2.api import app as flex2_app
from urjasetu.flex4.api import app as flex4_app
from urjasetu.investigate.api import app as investigate_app
from urjasetu.lab.api.app import app as lab_app
from urjasetu.vpp.api import app as vpp_app

ROOT = Path(__file__).resolve().parents[2]
WEB_DIST = ROOT / "web" / "dist"
CONSOLE_DIST = ROOT / "console" / "dist"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "X-UrjaSetu-Mode": "SIMULATION",
}
# Everything the web app and console load is same-origin and bundled (fonts included). Inline style attributes are
# used by React for chart geometry. /docs and /redoc (FastAPI's Swagger UI) load from a CDN, so they are exempt.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
MAX_BODY_BYTES = 64_000
MAX_CONCURRENT_RUNS = 2  # simulation runs are CPU-heavy; a third concurrent request gets 429 rather than queueing
# POSTs here run, or wait for, a simulation
RUN_PATHS = ("/api/runs", "/api/lab/runs", "/api/flex/runs", "/api/flex2/runs", "/api/flex4/runs", "/api/di/runs",
             "/api/notify/replies")


class RedactQuery(logging.Filter):
    """Cuts the query string out of uvicorn's access-log lines. The live call flow sends its shared secret and the
    caller's number as query parameters, and neither may reach a log."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and "?" in args[2]:
            record.args = (*args[:2], args[2].split("?", 1)[0] + "?[redacted]", *args[3:])
        return True


# On the logger itself, so it holds however uvicorn is started: its logging setup replaces handlers, not filters.
logging.getLogger("uvicorn.access").addFilter(RedactQuery())


class BodyLimit:
    """ASGI middleware that refuses a request body over max_bytes, whether it is announced with Content-Length or sent
    chunked without one. The body is counted as it arrives, so an oversized one is never read in full or parsed."""

    def __init__(self, app: Any, max_bytes: int) -> None:
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH"):
            await self.app(scope, receive, send)
            return
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None:
            try:
                length = int(declared)
            except ValueError:
                await _problem(400, "Bad request", "invalid Content-Length", "bad_request")(scope, receive, send)
                return
            if length > self.max_bytes:
                await self._refuse(scope, receive, send)
                return
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_bytes:
                await self._refuse(scope, receive, send)
                return
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        replay = [{"type": "http.request", "body": b"".join(chunks), "more_body": False}]

        async def replayed() -> dict:
            return replay.pop() if replay else await receive()

        await self.app(scope, replayed, send)

    async def _refuse(self, scope: dict, receive: Any, send: Any) -> None:
        await _problem(413, "Request too large", f"max {self.max_bytes} bytes", "too_large")(scope, receive, send)


def _problem(status: int, title: str, detail: str, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, media_type="application/problem+json",
                        content={"type": f"https://urjasetu.local/problems/{code}", "title": title, "status": status,
                                 "detail": detail, "code": code})


def create_server(defaults: RunRequest | None = None, warm_start: bool = True,
                  web_dist: Path = WEB_DIST, console_dist: Path = CONSOLE_DIST) -> FastAPI:
    app = create_app(defaults, warm_start=warm_start)
    app.title = "UrjaSetu (SIMULATION)"
    app.version = __version__
    # Run bundles and timelines are around 1 MB of JSON; compress them in transit (content is unchanged).
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    # Added before _guard, so _guard wraps it and its refusals still carry the security headers.
    app.add_middleware(BodyLimit, max_bytes=MAX_BODY_BYTES)
    runs_in_flight = threading.BoundedSemaphore(MAX_CONCURRENT_RUNS)

    @app.middleware("http")
    async def _guard(request: Request, call_next: Any) -> Response:
        is_run = request.method == "POST" and request.url.path in RUN_PATHS
        if is_run and not runs_in_flight.acquire(blocking=False):
            return _problem(429, "Busy", f"{MAX_CONCURRENT_RUNS} simulations are already running; retry shortly",
                            "busy")
        try:
            response: Response = await call_next(request)
        finally:
            if is_run:
                runs_in_flight.release()
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers.setdefault("Content-Security-Policy", CSP)
        return response

    @app.get("/api/ready", include_in_schema=True)
    def ready() -> JSONResponse:
        """Readiness: 200 once the real-data pipeline has completed its first run, 503 before that."""
        is_ready = bool(app.state.pipeline_ready())
        return JSONResponse({"ready": is_ready, "version": __version__, "mode": "SIMULATION",
                             "web_built": (web_dist / "index.html").is_file(),
                             "console_built": (console_dist / "index.html").is_file()},
                            status_code=200 if is_ready else 503)

    app.mount("/api/vpp", vpp_app, name="vpp")
    app.mount("/api/lab", lab_app, name="lab")
    app.mount("/api/investigate", investigate_app, name="investigate")
    app.mount("/api/di", di_app, name="di")
    app.mount("/api/flex4", flex4_app, name="flex4")
    app.mount("/api/flex2", flex2_app, name="flex2")
    app.mount("/api/flex", flex_app, name="flex")
    if console_dist.is_dir():
        app.mount("/console", StaticFiles(directory=console_dist, html=True), name="console")
    if (web_dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=web_dist / "assets"), name="web-assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "unknown endpoint")
        # Top-level files of the web build (e.g. favicon.svg), confined to web_dist; anything else is a client route.
        if path and "/" not in path:
            candidate = (web_dist / path).resolve()
            if candidate.parent == web_dist.resolve() and candidate.is_file():
                return FileResponse(candidate)
        index = web_dist / "index.html"
        if index.is_file():
            return FileResponse(index)
        return HTMLResponse("<h1>UrjaSetu (SIMULATION)</h1><p>The web app is not built. Run <code>make build</code>. "
                            "API docs: <a href='/docs'>/docs</a>.</p>")

    return app


app = create_server()
