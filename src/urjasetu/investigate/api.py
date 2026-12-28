"""Reliability investigation workbench HTTP API, mounted by ``urjasetu.server`` at ``/api/investigate``. inv-1.0.

- The only dataset served is the SYNTHETIC fixture. ``dataset=esmi-v2`` gets an honest 409 with its real status.
- The queue is PROPOSED decision support. Nothing is sent to any utility, device or consumer.
- Errors are RFC 9457 problem+json and carry no paths or traces. Every response carries
  ``X-UrjaSetu-Mode: SIMULATION`` and ``X-UrjaSetu-Evidence: SYNTHETIC``.
- Reviews are stored in memory for this process only; ``POST /reset`` clears them (reset to demo state).
"""

from __future__ import annotations

import json
import threading
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__
from . import prioritise as pr
from .service import DATASET_ID, DECISIONS, ESMI_ID, Workbench, meta

app = FastAPI(title="UrjaSetu reliability investigation workbench API (SYNTHETIC)", version=__version__,
              description="Consumer-premise interruption and voltage episodes, data quality, an event-history "
                          "investigation queue with reasons and abstentions, and a hashed export. SYNTHETIC fixture "
                          "only; no utility data, no integration, nothing sent anywhere.")
_wb: Workbench | None = None
_wb_lock = threading.Lock()


def workbench() -> Workbench:
    global _wb
    with _wb_lock:
        if _wb is None:
            _wb = Workbench()
        return _wb


def problem(status: int, title: str, detail: Any, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, media_type="application/problem+json",
                        content={"type": f"https://urjasetu.local/problems/{code}", "title": title, "status": status,
                                 "detail": detail, "code": code})


@app.exception_handler(StarletteHTTPException)
async def _http_exc(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return problem(exc.status_code, "Request failed", exc.detail, "http_error")


@app.exception_handler(RequestValidationError)
async def _req_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
    errs = [{"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
    return problem(422, "Invalid request", json.loads(json.dumps(errs, default=str)), "invalid_request")


@app.middleware("http")
async def _headers(request: Request, call_next: Any) -> Response:
    response: Response = await call_next(request)
    response.headers["X-UrjaSetu-Mode"] = "SIMULATION"
    response.headers["X-UrjaSetu-Evidence"] = "SYNTHETIC"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers.setdefault("Cache-Control", "no-store")
    return response


# ------------------------------------------------------------------------------------------- schemas

class Code(BaseModel):
    code: str
    label: str
    detail: str
    ordering: bool | None = None
    next_step: str | None = None


class FeaturesOut(BaseModel):
    days: int
    observed_days: int
    trusted_share: float
    stale: bool
    offline_hours: int
    conflict_hours: int
    duplicate_hours: int
    implausible_hours: int
    stuck_days: int
    n_sustained: int
    sustained_min: int
    n_lower_bound: int
    n_brief: int
    n_ambiguous: int
    n_dropout: int
    n_low_episodes: int
    longest_min: int
    interruption_min: int
    evening_interruption_min: int
    evening_share: float | None
    low_min: int
    evening_low_share: float | None
    recent_sustained: bool
    last_sustained: str | None


class AssetMapping(BaseModel):
    transformer: None
    feeder: None
    status: str


class Card(BaseModel):
    id: str
    name: str
    district: str
    state: str
    category: str
    connection: str
    listed_from: str | None
    listed_to: str | None
    listed_offline: bool
    fixture_note: str | None
    asset_mapping: AssetMapping


class ReviewOut(BaseModel):
    location: str
    as_of: str
    decision: str
    decision_label: str
    note: str
    reviewed_at: str
    stored: str
    evidence: Literal["PROPOSED"]


class QueueItem(BaseModel):
    location: str
    rank: int | None
    status: Literal["INVESTIGATE", "WATCH", "NO_RECENT", "ABSTAIN"]
    status_label: str
    reasons: list[Code]
    caveats: list[Code]
    abstentions: list[Code] = []
    features: FeaturesOut
    next_steps: list[str]
    known: list[str]
    unknown: list[str]
    evidence_needed: list[str]
    card: Card
    review: ReviewOut | None


class Window(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    from_: str = Field(alias="from")
    to: str
    days: int | None = None


class QueueBlock(BaseModel):
    as_of: str
    cut_day: int
    window: Window
    budget: int
    in_scope: int
    eligible: int
    abstained: int
    investigate: int
    budget_note: str | None
    items: list[QueueItem]
    abstentions: list[QueueItem]
    hidden_by_search: int
    order_method: Literal["H"]


class MethodResult(BaseModel):
    method: str
    label: str
    role: str
    evidence: str
    top: list[str]
    hits: float | None
    unknown: int
    k: int
    precision: float | None


class Comparison(BaseModel):
    available: bool
    why: str | None = None
    outcome_week: Window | None = None
    eligible: int | None = None
    outcome_known: int | None = None
    positives: int | None = None
    outcomes: dict[str, bool | None] | None = None
    methods: list[MethodResult]
    overlap_H_V: int | None
    note: str | None = None
    weeks: list[dict[str, Any]] = []


class Times(BaseModel):
    observation_period: dict[str, str]
    as_of: str
    latest_day_used: str
    availability_rule: str
    ingested_at: str
    processed_at: str


class Provenance(BaseModel):
    engine: str
    code_fingerprint: str
    dataset: str
    fixture_version: str
    seed: int
    data_sha256: str
    locations_sha256: str
    generator: str
    evidence: Literal["SYNTHETIC"]


class Params(BaseModel):
    dataset: str
    as_of: str
    lookback: int
    budget: int
    category: str | None
    connection: str | None
    district: str | None
    q: str | None
    sort: str


class QueueResponse(BaseModel):
    evidence: Literal["SYNTHETIC"]
    label: str
    params: Params
    times: Times
    queue: QueueBlock
    comparison: Comparison
    research: dict[str, Any]
    provenance: Provenance


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")
    as_of: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    decision: Literal["confirm_field_check", "data_issue", "no_action", "defer"]
    note: str = Field("", max_length=280)


# ------------------------------------------------------------------------------------------- helpers

Dataset = Annotated[str, Query(max_length=32, description="dataset id; only the synthetic fixture is served")]
AsOf = Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}-\d{2}$", description="as-of Monday (decision time 06:00 IST)")]
Lookback = Annotated[int, Query(description="days of history before the cut: 7, 14 or 28")]
Budget = Annotated[int, Query(ge=pr.BUDGET_MIN, le=pr.BUDGET_MAX, description="locations the crew can look into")]
Filt = Annotated[str | None, Query(max_length=64)]
Search = Annotated[str | None, Query(max_length=64, description="search shown items; does not change the ranking")]
Sort = Annotated[str, Query(max_length=16)]


def _dataset_guard(dataset: str) -> JSONResponse | None:
    if dataset == DATASET_ID:
        return None
    wb = workbench()
    if dataset == ESMI_ID:
        card = wb.datasets()[1]
        return problem(409, "Dataset not available", f"{card['title']}: {card['status']}. {card['note']}",
                       "dataset_unavailable")
    return problem(404, "Unknown dataset", f"dataset must be {DATASET_ID!r} ({ESMI_ID!r} is listed, not loaded)",
                   "unknown_dataset")


def _params(as_of: str | None, lookback: int, budget: int, category: str | None = None,
            connection: str | None = None, district: str | None = None, q: str | None = None,
            sort: str = "priority") -> pr.Params:
    default = meta_cached()["defaults"]["as_of"]
    return pr.Params(as_of or default, lookback, budget, category or None, connection or None, district or None,
                     q or None, sort)


_meta: dict[str, Any] | None = None


def meta_cached() -> dict[str, Any]:
    global _meta
    if _meta is None:
        _meta = meta(workbench())
    return _meta


# ------------------------------------------------------------------------------------------- routes

@app.get("/meta")
def get_meta() -> dict[str, Any]:
    """Datasets and their real status, defaults, rules, thresholds, evidence classes and the registered decision."""
    return meta_cached()


@app.get("/queue", response_model=QueueResponse, responses={409: {"description": "dataset unavailable"}})
def get_queue(dataset: Dataset = DATASET_ID, as_of: AsOf = None, lookback: Lookback = 28, budget: Budget = 3,
              category: Filt = None, connection: Filt = None, district: Filt = None, q: Search = None,
              sort: Sort = "priority") -> Any:
    """The PROPOSED investigation queue at the as-of cut, its abstentions and the same-budget comparison."""
    if (g := _dataset_guard(dataset)) is not None:
        return g
    try:
        return workbench().queue(_params(as_of, lookback, budget, category, connection, district, q, sort))
    except ValueError as exc:
        return problem(422, "Invalid request", str(exc), "invalid_request")


@app.get("/coverage")
def get_coverage(dataset: Dataset = DATASET_ID, as_of: AsOf = None, lookback: Lookback = 28,
                 category: Filt = None, connection: Filt = None, district: Filt = None) -> Any:
    """Per location and day before the cut: observed, partial, missing, stuck, offline-marked or not listed."""
    if (g := _dataset_guard(dataset)) is not None:
        return g
    try:
        return workbench().coverage(_params(as_of, lookback, 3, category, connection, district))
    except ValueError as exc:
        return problem(422, "Invalid request", str(exc), "invalid_request")


@app.get("/locations/{location}")
def get_location(location: str, dataset: Dataset = DATASET_ID, as_of: AsOf = None,
                 lookback: Lookback = 28) -> Any:
    """One location in the window: features, reasons or abstentions, caveats, days and episodes."""
    if (g := _dataset_guard(dataset)) is not None:
        return g
    try:
        return workbench().location(location, _params(as_of, lookback, 3))
    except KeyError:
        return problem(404, "Unknown location", "no such location in this dataset", "unknown_location")
    except ValueError as exc:
        return problem(422, "Invalid request", str(exc), "invalid_request")


@app.get("/locations/{location}/days/{day}")
def get_day(location: str, day: str, dataset: Dataset = DATASET_ID, as_of: AsOf = None) -> Any:
    """Minute readings and classes for one day before the cut, with the episodes that touch it."""
    if (g := _dataset_guard(dataset)) is not None:
        return g
    try:
        return workbench().day(location, day, _params(as_of, 7, 3))
    except KeyError:
        return problem(404, "Unknown location", "no such location in this dataset", "unknown_location")
    except LookupError as exc:
        return problem(409, "After the as-of cut", str(exc), "after_cut")
    except ValueError as exc:
        return problem(422, "Invalid request", str(exc), "invalid_request")


@app.get("/report")
def get_report(dataset: Dataset = DATASET_ID, as_of: AsOf = None, lookback: Lookback = 28, budget: Budget = 3,
               category: Filt = None, connection: Filt = None, district: Filt = None, q: Search = None,
               sort: Sort = "priority", format: Literal["json", "csv"] = "json") -> Any:
    """The export of exactly what the queue view shows, with evidence classes, times, thresholds and hashes."""
    if (g := _dataset_guard(dataset)) is not None:
        return g
    try:
        p = _params(as_of, lookback, budget, category, connection, district, q, sort)
        wb = workbench()
        name = f"urjasetu-investigation-SYNTHETIC-{p.as_of}"
        if format == "csv":
            return Response(wb.report_csv(p), media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
        return JSONResponse(wb.report(p), headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    except ValueError as exc:
        return problem(422, "Invalid request", str(exc), "invalid_request")


@app.get("/reviews")
def get_reviews(as_of: AsOf = None) -> dict[str, Any]:
    return {"evidence": "PROPOSED", "stored": "in memory for this session only",
            "reviews": workbench().list_reviews(as_of), "decisions": DECISIONS}


@app.post("/reviews", status_code=201, response_model=ReviewOut)
def post_review(body: ReviewIn) -> Any:
    """Record an operator's review of one queue item for one as-of week. Nothing is sent anywhere."""
    try:
        return workbench().add_review(body.location, body.as_of, body.decision, body.note)
    except KeyError:
        return problem(404, "Unknown location", "no such location in this dataset", "unknown_location")
    except OverflowError as exc:
        return problem(409, "Too many reviews", str(exc), "review_limit")
    except ValueError as exc:
        return problem(422, "Invalid request", str(exc), "invalid_request")


@app.post("/reset")
def post_reset() -> dict[str, Any]:
    """Reset to the demo state: clears this session's reviews and returns the default parameters."""
    cleared = workbench().reset()
    return {"cleared_reviews": cleared, "defaults": meta_cached()["defaults"]}
