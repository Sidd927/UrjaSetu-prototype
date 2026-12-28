"""Advisory-first flex v2 HTTP API (mounted by ``urjasetu.server`` at ``/api/flex2``). SIMULATION ONLY: no household,
SMS/IVR gateway, OEM, device or utility system is contacted; every response is labelled. Errors are RFC 9457
problem+json. Holdout and calibration seeds are refused for interactive runs."""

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
from . import SIMULATION_LABEL
from .config import ARM_LABELS, REGIME_LABELS, REGIMES, scenario2_with
from .demo import bundle2
from .experiment import DEV_SEEDS, check_seeds, versions
from .scenarios import SUITE, all_names2, named2

ROOT = Path(__file__).resolve().parents[3]
RESULTS_DIR = ROOT / "docs" / "prototype" / "results"
HOLDOUT = RESULTS_DIR / "flex2_holdout_summary.json"
DEV = RESULTS_DIR / "flex2_dev_summary.json"
CALIBRATION = RESULTS_DIR / "flex2_calibration.json"
CACHE_SIZE = 8

app = FastAPI(title="UrjaSetu flex v2 API (SIMULATION)", version=__version__,
              description="Advisory-first neighbourhood flexibility intelligence. Synthetic data; simulated messages; "
                          "no real households, utility systems or devices.")
_cache: OrderedDict[tuple[Any, ...], dict[str, Any]] = OrderedDict()
_lock = threading.Lock()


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


class Flex2RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: str = Field("V0_canonical_fixed_roster", max_length=64)
    seed: int = Field(DEV_SEEDS[0], ge=1, le=2**31 - 1)
    regime: str | None = Field(None, max_length=32, description="override the scenario's shedding regime")
    compliance: float | None = Field(None, ge=0.0, le=1.0, description="override P(act | understood)")
    day: int | None = Field(None, ge=0, le=119)


@app.get("/meta")
def meta() -> dict[str, Any]:
    return {"label": SIMULATION_LABEL, "versions": versions(), "arm_labels": ARM_LABELS,
            "regime_labels": REGIME_LABELS, "default_arm": "curtail", "default_regime": "fixed_roster",
            "scenarios": [{"name": "V0_canonical_fixed_roster", "description": named2("V0").description}]
            + [{"name": k, "description": v[0]} for k, v in SUITE.items()],
            "all_scenarios": all_names2(), "dev_seeds": [DEV_SEEDS[0], DEV_SEEDS[-1]],
            "live_integrations": "none: messages, OEM adapter and utility data are simulated",
            "results_available": {"holdout": HOLDOUT.exists(), "dev": DEV.exists(), "calibration": CALIBRATION.exists()}}


def _file(path: Path, what: str) -> dict[str, Any] | JSONResponse:
    if not path.exists():
        return problem(404, "Not available", f"{what} not generated yet (see RUNNING.md, flex v2)", "no_results")
    data: dict[str, Any] = json.loads(path.read_text())
    return data


@app.get("/calibration", response_model=None)
def calibration() -> dict[str, Any] | JSONResponse:
    return _file(CALIBRATION, "calibration report")


@app.get("/results", response_model=None)
def results() -> dict[str, Any] | JSONResponse:
    return _file(HOLDOUT, "protocol-v2 holdout summary")


@app.get("/dev-results", response_model=None)
def dev_results() -> dict[str, Any] | JSONResponse:
    return _file(DEV, "development-suite summary")


@app.post("/runs", status_code=201, response_model=None)
def run(req: Flex2RunRequest) -> dict[str, Any] | JSONResponse:
    try:
        check_seeds([req.seed], "interactive")
    except ValueError as e:
        return problem(422, "Seed not available", str(e), "reserved_seed")
    try:
        sc = named2(req.scenario)
    except KeyError:
        return problem(422, "Unknown scenario", f"scenario must be one of {all_names2()}", "bad_scenario")
    over: dict[str, Any] = {}
    if req.regime is not None:
        if req.regime not in REGIMES:
            return problem(422, "Unknown regime", f"regime must be one of {list(REGIMES)}", "bad_regime")
        over["regime"] = {"mode": req.regime}
    if req.compliance is not None:
        over["advisory"] = {"compliance": req.compliance}
    if over:
        sc = scenario2_with(sc, over)
    key = (sc.config_hash(), sc.name, req.seed, req.day)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            hit = dict(_cache[key])
            hit["provenance"] = {**hit["provenance"], "cache": "served from the in-process cache: identical inputs "
                                 "and code; computed at computed_at_utc"}
            return hit
    out = bundle2(sc, req.seed, req.day)
    with _lock:
        _cache[key] = out
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return out
