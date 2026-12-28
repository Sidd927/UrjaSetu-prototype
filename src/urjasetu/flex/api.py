"""Flex-lab HTTP API (mounted by ``urjasetu.server`` at ``/api/flex``). SIMULATION ONLY: no device, OEM, SMS/IVR or
utility system is contacted; every response is labelled. Errors are RFC 9457 problem+json."""

from __future__ import annotations

import json
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__
from . import FLEX_ENGINE_VERSION, SIMULATION_LABEL
from .config import ARMS
from .context import CALIBRATION_TARGETS, calibration_report
from .demo import bundle
from .experiment import BURNED_SEEDS, DEV_SEEDS, code_fingerprint
from .scenarios import all_names, named

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "docs" / "prototype" / "results" / "flex_holdout_summary.json"
CACHE_SIZE = 8

app = FastAPI(title="UrjaSetu flex lab API (SIMULATION)", version=__version__,
              description="Renewable-gap-aware inverter charging coordination. Synthetic data; no real devices.")
_cache: OrderedDict[tuple[str, int, str, int | None], dict[str, Any]] = OrderedDict()
_lock = threading.Lock()
_calibration: dict[str, Any] = {}


def problem(status: int, title: str, detail: Any, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, media_type="application/problem+json",
                        content={"type": f"https://urjasetu.local/problems/{code}", "title": title, "status": status,
                                 "detail": detail, "code": code})


@app.exception_handler(StarletteHTTPException)
async def _http_exc(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return problem(exc.status_code, "Request failed", exc.detail, "http_error")


@app.exception_handler(RequestValidationError)
async def _req_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
    return problem(422, "Invalid request", json.loads(json.dumps(exc.errors(), default=str)), "invalid_request")


@app.middleware("http")
async def _headers(request: Request, call_next: Any) -> Response:
    response: Response = await call_next(request)
    response.headers["X-UrjaSetu-Mode"] = "SIMULATION"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


class FlexRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: str = Field("S0_canonical", max_length=64)
    seed: int = Field(DEV_SEEDS[0], ge=1, le=2**31 - 1)
    arm: str = Field("coordinated", max_length=32)
    day: int | None = Field(None, ge=0, le=119)


@app.get("/meta")
def meta() -> dict[str, Any]:
    return {"label": SIMULATION_LABEL, "engine": FLEX_ENGINE_VERSION, "code_fingerprint": code_fingerprint(),
            "arms": [a for a in ARMS if a != "baseline"], "scenarios": all_names(),
            "dev_seeds": [DEV_SEEDS[0], DEV_SEEDS[-1]], "live_integrations": "none (simulated OEM adapter only)",
            "results_available": RESULTS.exists()}


@app.get("/calibration")
def calibration() -> dict[str, Any]:
    with _lock:
        if not _calibration:
            _calibration.update(calibration_report(named("S0").context, list(DEV_SEEDS[:10])))
            _calibration["label"] = SIMULATION_LABEL
            _calibration["targets"] = CALIBRATION_TARGETS
    return _calibration


@app.post("/runs", status_code=201, response_model=None)
def run(req: FlexRunRequest) -> dict[str, Any] | JSONResponse:
    if req.arm not in ARMS or req.arm == "baseline":
        return problem(422, "Unknown arm", f"arm must be one of {[a for a in ARMS if a != 'baseline']}", "bad_arm")
    if req.seed in BURNED_SEEDS:
        return problem(422, "Burned seed", "seeds 20261121-30 and 20261201-30 are reserved", "burned_seed")
    try:
        sc = named(req.scenario)
    except KeyError:
        return problem(422, "Unknown scenario", f"scenario must be one of {all_names()}", "bad_scenario")
    key = (sc.name, req.seed, req.arm, req.day)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    out = bundle(sc, req.seed, req.arm, req.day)
    with _lock:
        _cache[key] = out
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return out


@app.get("/results", response_model=None)
def results() -> dict[str, Any] | JSONResponse:
    if not RESULTS.exists():
        return problem(404, "No results", "holdout summary not generated yet (see RUNNING.md: make flex-holdout)",
                       "no_results")
    data: dict[str, Any] = json.loads(RESULTS.read_text())
    return data
