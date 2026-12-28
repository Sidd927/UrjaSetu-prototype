"""di-5.0 inspection-priority workbench HTTP API (mounted by ``urjasetu.server`` at ``/api/di``). SIMULATION ONLY.

- Track S worlds are SYNTHETIC. No utility system, meter-data system or device is contacted.
- No inspection is issued: every list entry is PROPOSED, and the status block says no action was simulated,
  authorised or completed.
- Errors are RFC 9457 problem+json. Every response carries ``X-UrjaSetu-Mode: SIMULATION``.
- Only demonstration and development seeds run; the calibration and holdout seeds are refused.
- Track P (ESMI) results are served only once the owner's one confirmatory run is published.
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
from . import ACTION_STATUS, REAL_LABEL, SYNTHETIC_LABEL
from .config import BUDGET_SHARE, EXCLUSION_CODES, SUGGESTED_INSPECTION, SYN_EVAL
from .experiment import versions5
from .methods import METHOD_LABELS
from .report import METRIC_DEFINITIONS, check_report_seed, workbench_report
from .seeds import DEMO_SEEDS, DEV_SEEDS, world_type

ROOT = Path(__file__).resolve().parents[3]
RESULTS_DIR = ROOT / "docs" / "phase5" / "results"
HOLDOUT = RESULTS_DIR / "di_holdout_summary.json"
DEV = RESULTS_DIR / "di_dev_summary.json"
CALIBRATION = RESULTS_DIR / "di_calibration.json"
TRACK_P = RESULTS_DIR / "di_track_p_summary.json"
CACHE_SIZE = 8

app = FastAPI(title="UrjaSetu di-5.0 inspection-priority workbench API (SIMULATION)", version=__version__,
              description="Weekly preventive-inspection list for monitored premises, compared with event history at "
                          "the same budget. SYNTHETIC worlds; decision support only: no utility data, no "
                          "integration, no inspection issued.")
_cache: OrderedDict[tuple[int, int], dict[str, Any]] = OrderedDict()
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


class DIRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seed: int = Field(DEMO_SEEDS[0], ge=1, le=2**31 - 1, description="a demonstration or development seed")
    week: int = Field(SYN_EVAL[len(SYN_EVAL) // 2], ge=SYN_EVAL[0], le=SYN_EVAL[-1],
                      description="an evaluation week of the synthetic world")


@app.get("/meta")
def meta() -> dict[str, Any]:
    return {"label": SYNTHETIC_LABEL, "real_label": REAL_LABEL, "versions": versions5(), "status": ACTION_STATUS,
            "methods": [{"method": m, "label": lbl} for m, lbl in METHOD_LABELS.items()],
            "metric_definitions": METRIC_DEFINITIONS, "exclusion_codes": list(EXCLUSION_CODES),
            "suggested_inspection": SUGGESTED_INSPECTION, "budget_share": BUDGET_SHARE,
            "demo_seeds": [{"seed": s, "world_type": world_type(s)} for s in DEMO_SEEDS],
            "dev_seeds": [DEV_SEEDS[0], DEV_SEEDS[-1]], "weeks": [SYN_EVAL[0], SYN_EVAL[-1]],
            "defaults": {"seed": DEMO_SEEDS[0], "week": SYN_EVAL[len(SYN_EVAL) // 2]},
            "live_integrations": "none: synthetic worlds; no utility, meter-data or SCADA system; no inspection issued",
            "track_p": {"status": "published" if TRACK_P.exists() else
                        "not run: the point-in-time fix to the ESMI minute path and the reading of the result are "
                        "registered (05 Part C; P5-16, P5-17); the owner downloads ESMI v2.0 through the Dataverse "
                        "guestbook (docs/phase5/12)"},
            "results_available": {"holdout": HOLDOUT.exists(), "dev": DEV.exists(),
                                  "calibration": CALIBRATION.exists(), "track_p": TRACK_P.exists()}}


def _file(path: Path, what: str) -> dict[str, Any] | JSONResponse:
    if not path.exists():
        return problem(404, "Not available", f"{what} not published yet (see RUNNING.md, Phase 5)", "no_results")
    data: dict[str, Any] = json.loads(path.read_text())
    return data


@app.get("/results", response_model=None)
def results() -> dict[str, Any] | JSONResponse:
    return _file(HOLDOUT, "protocol-v5 Track S holdout summary")


@app.get("/dev-results", response_model=None)
def dev_results() -> dict[str, Any] | JSONResponse:
    return _file(DEV, "development summary")


@app.get("/calibration", response_model=None)
def calibration() -> dict[str, Any] | JSONResponse:
    return _file(CALIBRATION, "base-hazard calibration")


@app.get("/track-p", response_model=None)
def track_p() -> dict[str, Any] | JSONResponse:
    return _file(TRACK_P, "Track P (ESMI) confirmatory result")


@app.post("/runs", status_code=201, response_model=None)
def run(req: DIRunRequest) -> dict[str, Any] | JSONResponse:
    try:
        check_report_seed(req.seed)
    except ValueError as e:
        return problem(422, "Seed not available", str(e), "reserved_seed")
    key = (req.seed, req.week)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            hit = dict(_cache[key])
            hit["provenance"] = {**hit["provenance"], "cache": "served from the in-process cache: identical inputs "
                                 "and code; computed at computed_at_utc"}
            return hit
    out = workbench_report(req.seed, req.week)
    out["provenance"]["cache"] = "computed for this request"
    with _lock:
        _cache[key] = out
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return out
