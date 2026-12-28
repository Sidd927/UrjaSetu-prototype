"""flex-4.0 transformer watch-list HTTP API (mounted by ``urjasetu.server`` at ``/api/flex4``). SIMULATION ONLY.

- The world is synthetic. No utility system, SCADA, meter-data system or device is contacted.
- No work order, switching command or field action is created: every card says NOT ISSUED.
- Errors are RFC 9457 problem+json. Every response carries ``X-UrjaSetu-Mode: SIMULATION``.
- Only demonstration and development seeds run; the calibration and holdout seeds are refused.
"""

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
from .config import DATA_VARIANTS
from .experiment import versions4
from .ranking import METHOD_LABELS
from .report import ACTION_CATALOGUE, METHOD_KIND, METRIC_DEFINITIONS, NOT_ISSUED, check_report_seed, watchlist_report
from .seeds import DEMO_SEEDS, DEV_SEEDS

ROOT = Path(__file__).resolve().parents[3]
RESULTS_DIR = ROOT / "docs" / "phase4" / "results"
HOLDOUT = RESULTS_DIR / "flex4_holdout_summary.json"
DEV = RESULTS_DIR / "flex4_dev_summary.json"
CALIBRATION = RESULTS_DIR / "flex4_calibration.json"
CACHE_SIZE = 8

app = FastAPI(title="UrjaSetu flex-4.0 transformer watch-list API (SIMULATION)", version=__version__,
              description="Renewable-gap-aware DT stress prioritisation on a synthetic subdivision. Decision support "
                          "only: no utility data, no integration, no work orders, no switching.")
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


class Flex4RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seed: int = Field(DEMO_SEEDS[0], ge=1, le=2**31 - 1, description="a demonstration or development seed")
    k: int = Field(12, ge=1, le=40, description="field visits in the cycle")
    budget: float = Field(300_000.0, ge=0.0, le=2_000_000.0, description="corrective budget, rupees")
    data_variant: str = Field("D0", max_length=4)


@app.get("/meta")
def meta() -> dict[str, Any]:
    return {"label": SIMULATION_LABEL, "versions": versions4(), "status": NOT_ISSUED,
            "methods": [{"method": m, "label": lbl, "kind": METHOD_KIND[m]} for m, lbl in METHOD_LABELS.items()],
            "actions": ACTION_CATALOGUE, "metric_definitions": METRIC_DEFINITIONS,
            "data_variants": {k: {"model": v[0], "missing_share": v[1], "lag_days": v[2]}
                              for k, v in DATA_VARIANTS.items()},
            "demo_seeds": [DEMO_SEEDS[0], DEMO_SEEDS[-1]], "dev_seeds": [DEV_SEEDS[0], DEV_SEEDS[-1]],
            "defaults": {"seed": DEMO_SEEDS[0], "k": 12, "budget": 300_000.0, "data_variant": "D0"},
            "horizon_days": 30,
            "live_integrations": "none: synthetic subdivision; no utility, meter-data or SCADA system; no work orders",
            "results_available": {"holdout": HOLDOUT.exists(), "dev": DEV.exists(),
                                  "calibration": CALIBRATION.exists()}}


def _file(path: Path, what: str) -> dict[str, Any] | JSONResponse:
    if not path.exists():
        return problem(404, "Not available", f"{what} not published yet (see RUNNING.md, Phase 4)", "no_results")
    data: dict[str, Any] = json.loads(path.read_text())
    return data


@app.get("/results", response_model=None)
def results() -> dict[str, Any] | JSONResponse:
    return _file(HOLDOUT, "protocol-v4 holdout summary")


@app.get("/dev-results", response_model=None)
def dev_results() -> dict[str, Any] | JSONResponse:
    return _file(DEV, "development summary")


@app.get("/calibration", response_model=None)
def calibration() -> dict[str, Any] | JSONResponse:
    return _file(CALIBRATION, "world calibration")


@app.post("/runs", status_code=201, response_model=None)
def run(req: Flex4RunRequest) -> dict[str, Any] | JSONResponse:
    try:
        check_report_seed(req.seed)
    except ValueError as e:
        return problem(422, "Seed not available", str(e), "reserved_seed")
    if req.data_variant not in DATA_VARIANTS:
        return problem(422, "Unknown data variant", f"data_variant must be one of {sorted(DATA_VARIANTS)}",
                       "bad_variant")
    key = (req.seed, req.k, round(req.budget, 2), req.data_variant)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            hit = dict(_cache[key])
            hit["provenance"] = {**hit["provenance"], "cache": "served from the in-process cache: identical inputs "
                                 "and code; computed at computed_at_utc"}
            return hit
    out = watchlist_report(req.seed, req.k, req.budget, req.data_variant)
    out["provenance"]["cache"] = "computed for this request"
    with _lock:
        _cache[key] = out
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return out
