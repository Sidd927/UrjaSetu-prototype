"""HTTP interface of the virtual power plant, mounted by ``urjasetu.server`` at ``/api/vpp``. SIMULATED.

Every answer has the same outer shape and says what it is:

    {"label": "...", "evidence": "SIMULATED", "engine": "vpp-1.0", "scenario": "n40", "seed": 2026, "data": {...}}

A browser sends ``X-Demo-Session`` so that two windows do not disturb each other. There is no login: the operator name is
whatever was typed, and the audit trail says so. Nothing here can reach a household, a device, a DISCOM or a payment
service. Errors are RFC 9457 problem+json, written for the operator, with no file paths.
"""

from __future__ import annotations

import csv
import io
import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__
from . import VPP_VERSION
from .config import SelectionRule
from .events import EventError
from .evidence import Evidence, Maturity, interface_register
from .ops import DEFAULT_SEED, PRODUCT_VERSION, evenings
from .service import SIM_LABEL, Demo, Sessions, scale_table, showcase
from .settlement import PriceBook

RESULTS = Path(__file__).resolve().parents[3] / "docs" / "vpp" / "results"
NOT_FOUND = {"unknown_home", "no_event"}
BAD_INPUT = {
    "bad_window",
    "bad_target",
    "incomplete_request",
    "unknown_scenario",
    "unknown_prices",
    "bad_reply",
    "bad_stop_time",
}
MAX_WAIT_S = 25

app = FastAPI(
    title="UrjaSetu virtual power plant API (SIMULATION)",
    version=__version__,
    description="Forecast, eligibility, dispatch, simulated operation and settlement for a synthetic neighbourhood of "
    "homes with inverter batteries. Simulation only: nothing is sent, switched or paid.",
)
sessions = Sessions()
_runs = threading.BoundedSemaphore(2)  # building a neighbourhood or running a day is CPU work
_comparing = (
    threading.Lock()
)  # the three sizes take some 13 s once; a second request waits here and takes no place in _runs


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Envelope(BaseModel):
    label: str = SIM_LABEL
    evidence: Evidence
    engine: str = VPP_VERSION
    product: str = PRODUCT_VERSION
    scenario: str | None = None
    seed: int | None = None
    data: Any


class CreateEvent(Body):
    operator: str = Field("Demo operator", max_length=60, description="Typed name. Not authenticated")
    note: str = Field("", max_length=300)
    rule: Literal["forecast", "fair", "random", "fixed"] = "forecast"
    rebound_aware: bool = True
    quantile: Literal["p50", "p90"] = Field(
        "p50", description="Plan for the expected need, or for the high end of the range"
    )
    start_block: int | None = Field(None, ge=0, le=95, description="Quarter hour of the day; 76 is 19:00")
    minutes: int | None = Field(None, ge=15, le=480)
    target_kw: float | None = Field(None, gt=0, le=100_000)


class Reply(Body):
    reply: Literal["accepted", "declined", "no_answer"]


class Dispatch(Body):
    stop_at_block: int | None = Field(None, ge=0, le=95, description="Simulate the emergency stop at this quarter hour")


class Settle(Body):
    price_book: Literal["low", "base", "high", "none"] = "base"
    custom: CustomPrices | None = None


class CustomPrices(Body):
    """Operator prices. Leave one out and everything that depends on it says 'awaiting input'."""

    evening_inr_per_kwh: float | None = Field(None, ge=0, le=100)
    recharge_inr_per_kwh: float | None = Field(None, ge=0, le=100)
    retail_inr_per_kwh: float | None = Field(None, ge=0, le=100)
    delivery_loss: float | None = Field(None, ge=0, lt=0.6)
    credit_inr_per_event: float | None = Field(None, ge=0, le=1000)
    credit_inr_per_kwh: float | None = Field(None, ge=0, le=1000)


class OptOut(Body):
    opted_out: bool


class Stop(Body):
    active: bool


class Reset(Body):
    scenario: Literal["n40", "n400", "n2000"] = "n40"
    seed: int = Field(DEFAULT_SEED, ge=0, le=2**32 - 1)


Settle.model_rebuild()

# --- errors and headers ----------------------------------------------------------------------------------------------


def problem(status: int, title: str, detail: Any, code: str) -> JSONResponse:
    body = {
        "type": f"https://urjasetu.local/problems/{code}",
        "title": title,
        "status": status,
        "detail": detail,
        "code": code,
    }
    return JSONResponse(status_code=status, media_type="application/problem+json", content=body)


@app.exception_handler(EventError)
async def _event_error(_: Request, exc: EventError) -> JSONResponse:
    status = 404 if exc.code in NOT_FOUND else 422 if exc.code in BAD_INPUT else 409
    return problem(status, "This step is not possible", str(exc), exc.code)


@app.exception_handler(StarletteHTTPException)
async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return problem(exc.status_code, "Request failed", exc.detail, "http_error")


@app.exception_handler(RequestValidationError)
async def _invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
    errs = [{"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
    return problem(422, "Invalid request", json.loads(json.dumps(errs, default=str)), "invalid_request")


@app.middleware("http")
async def _headers(request: Request, call_next: Callable[..., Any]) -> Response:
    response: Response = await call_next(request)
    response.headers["X-UrjaSetu-Mode"] = "SIMULATION"
    response.headers["X-UrjaSetu-Evidence"] = "SIMULATED"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers.setdefault("Cache-Control", "no-store")
    return response


Session = Annotated[str, Header(alias="X-Demo-Session", pattern=r"^[A-Za-z0-9_-]{1,64}$")]


@contextmanager
def _cpu() -> Iterator[None]:
    if not _runs.acquire(timeout=MAX_WAIT_S):
        raise StarletteHTTPException(429, "Other simulations are running. Try again in a moment.")
    try:
        yield
    finally:
        _runs.release()


@contextmanager
def _demo(key: str) -> Iterator[Demo]:
    with _cpu():
        demo = sessions.get(key)
    with demo.lock:
        yield demo


def _wrap(d: Demo, data: Any, evidence: Evidence = Evidence.SIMULATED) -> Envelope:
    return Envelope(evidence=evidence, scenario=d.scenario, seed=d.seed, data=data)


# --- read ------------------------------------------------------------------------------------------------------------


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "SIMULATION", "engine": VPP_VERSION}


@app.get("/meta")
def meta(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.meta())


@app.get("/overview")
def overview(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.overview(), Evidence.SYNTHETIC)


@app.get("/forecast")
def forecast(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.forecast_view() | {"many_neighbourhoods": _forecast_test()}, Evidence.SYNTHETIC)


@app.get("/fleet")
def fleet(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.fleet_view())


@app.get("/fleet/{home_id}")
def home(home_id: str, session: Session = "default") -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.home_view(home_id))


@app.get("/event")
def event(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.event_view())


@app.get("/event/messages")
def messages(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.messages_view())


@app.get("/event/results")
def results(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.results_view())


@app.get("/event/network")
def network(session: Session = "default") -> Envelope:
    with _demo(session) as d, _cpu():
        return _wrap(d, d.network_view())


@app.get("/event/lessons")
def lessons(session: Session = "default") -> Envelope:
    """What worked, what did not and what nobody has tested, in sentences made from this evening's figures."""
    with _demo(session) as d, _cpu():
        return _wrap(d, d.lessons_view())


@app.get("/event/settlement")
def settlement(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.settlement_view(), Evidence.ILLUSTRATIVE)


@app.get("/event/report")
def report(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.report())


@app.get("/event/report.csv")
def report_csv(session: Session = "default") -> Response:
    """One row per home that was asked. The first line says it is a simulation."""
    with _demo(session) as d:
        s = d.settlement_view()
        buf = io.StringIO()
        buf.write(f"# {SIM_LABEL} Event {s['event_id']}. Prices: {s['value']['price_book']['name']}.\n")
        cols = list(s["rows"][0]) if s["rows"] else ["household_id"]
        w = csv.DictWriter(buf, cols, lineterminator="\n")
        w.writeheader()
        w.writerows({k: _cell(k, v) for k, v in row.items()} for row in s["rows"])
        buf.write(f"# Rupees. {s['accounts']['rounding']}\n# {s['accounts']['boundary']}\n")
        for party, net in s["accounts"]["net"].items():
            buf.write(f"# {party} net: {_cell('net_inr', net)}\n")
        name = f"urjasetu-{s['event_id']}-SIMULATED.csv"
        return Response(
            buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )


def _cell(column: str, v: Any) -> Any:
    """None is written as "unknown": an empty cell could be read as zero. Money always has two decimals."""
    return "unknown" if v is None else f"{v:.2f}" if column.endswith("_inr") else v


@app.get("/economics")
def economics(
    session: Session = "default",
    events_per_year: Annotated[int, Query(ge=1, le=60)] = 40,
    capacity_inr_per_kw_year: Annotated[float | None, Query(ge=0, le=100_000)] = None,
) -> Envelope:
    with _demo(session) as d:
        return _wrap(d, d.economics_view(events_per_year, capacity_inr_per_kw_year), Evidence.ILLUSTRATIVE)


@app.get("/scenarios")
def scenarios() -> Envelope:
    """40, 400 and 2,000 homes, each planned and run. Takes a few seconds the first time."""
    with _comparing, _cpu():
        return Envelope(evidence=Evidence.SIMULATED, seed=DEFAULT_SEED, data=scale_table())


@app.get("/showcase")
def front_page() -> Envelope:
    """The evening shown on the front page. A private run of the demonstration: it never touches the visitor's session."""
    with _cpu():
        data = showcase()
    return Envelope(
        evidence=Evidence.SIMULATED,
        scenario="n40",
        seed=DEFAULT_SEED,
        data=data | {"average": _average(), "evenings": _evenings()},
    )


@app.get("/evenings")
def three_evenings() -> Envelope:
    """A typical, a favourable and an adverse evening, chosen by written rules among new random seeds. EXPLORATORY."""
    return Envelope(evidence=Evidence.SIMULATED, scenario="n40", data=_evenings())


def _evenings() -> dict[str, Any] | None:
    b, m = _published("demo_evenings.json"), _published("demo_manifest_vpp-1.1.json")
    if b is None:
        return None
    return evenings.for_site(
        b, m, _published("demo_evenings_missed.json"), _published("demo_evenings_high_demand.json")
    )


@app.get("/interfaces")
def interfaces() -> Envelope:
    return Envelope(
        evidence=Evidence.ASSUMED, data={"interfaces": interface_register(), "maturity": [m.value for m in Maturity]}
    )


def _published(name: str) -> Any:
    f = RESULTS / name
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None


def _forecast_test() -> dict[str, Any] | None:
    """How often the likely range held over many neighbourhoods. One neighbourhood can look better than it is."""
    b = _published("benchmark_confirmatory.json")
    if b is None:
        return None
    return {
        "coverage": b["summary"]["forecast"]["coverage_of_80_range"]["mean"],
        "neighbourhoods": b["provenance"]["seeds"][2],
        "result": next(v["result"] for v in b["verdicts"] if v["id"] == "H10b"),
    }


def _average() -> dict[str, Any] | None:
    """The same figures over many neighbourhoods, because the demonstration evening is kinder than most."""
    b = _published("benchmark_confirmatory.json") or _published("benchmark_development.json")
    if b is None:
        return None
    arm, none = b["summary"]["faults"]["forecast_rebound"], b["summary"]["faults"]["none"]
    cut = b["summary"]["cut_after_every_event"]["2 hours"]
    return {
        "gap_covered": arm["gap_reduction_share"],
        "homes_ran": arm["started"],
        "backup_lost_home_hours": arm["harm_home_hours"],
        "backup_short_without_home_hours": none["backup_short_home_hours"],
        "two_hour_cut": {
            "backup_lost_home_hours": cut["harm_home_hours"],
            "home_hours": cut["hours_without_supply_after_events"],
            "neighbourhoods_with_loss": cut["seeds_with_harm"],
            "neighbourhoods": cut["seeds"],
        },
        "claims_held": sum(v["result"] == "PASS" for v in b["verdicts"]),
        "claims": len(b["verdicts"]),
        "neighbourhoods": b["provenance"]["seeds"][2],
        "days": b["provenance"]["season_days"],
        "purpose": b["purpose"],
    }


@app.get("/evidence")
def evidence() -> Envelope:
    """The published experiment files, as they are in docs/vpp/results. A file that is missing is reported as missing."""
    names = {
        "confirmatory": "benchmark_confirmatory.json",
        "development": "benchmark_development.json",
        "sensitivity": "benchmark_sensitivity.json",
        "conditions": "benchmark_conditions.json",
        "circuit_limit": "circuit_limit_comparison.json",
    }
    out = {key: _published(name) for key, name in names.items()}
    return Envelope(evidence=Evidence.SIMULATED, data=out)


# --- steps -----------------------------------------------------------------------------------------------------------


@app.post("/event", status_code=201)
def create(body: CreateEvent, session: Session = "default") -> Envelope:
    rule: SelectionRule = body.rule
    with _demo(session) as d, _cpu():
        d.create(operator=body.operator, note=body.note, rule=rule, rebound_aware=body.rebound_aware, quantile=body.quantile,
                 start_block=body.start_block, minutes=body.minutes, target_kw=body.target_kw)  # fmt: skip
        return _wrap(d, d.event_view())


@app.post("/event/notify")
def notify(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        d.notify()
        return _wrap(d, d.event_view())


@app.post("/event/replies/{home_id}")
def reply(home_id: str, body: Reply, session: Session = "default") -> Envelope:
    with _demo(session) as d:
        d.set_reply(home_id, body.reply)
        return _wrap(d, d.event_view())


@app.post("/event/dispatch")
def dispatch(body: Dispatch, session: Session = "default") -> Envelope:
    with _demo(session) as d, _cpu():
        d.dispatch(body.stop_at_block)
        return _wrap(d, d.event_view())


@app.post("/event/settle")
def settle(body: Settle, session: Session = "default") -> Envelope:
    custom = None
    if body.custom is not None:
        typed = body.custom.model_dump()
        basis = {k: "Not supplied" if v is None else "Typed by the operator, not checked" for k, v in typed.items()}
        custom = PriceBook(name="Prices typed by the operator", **typed, basis=basis)
    with _demo(session) as d:
        d.settle(body.price_book, custom)
        return _wrap(d, d.settlement_view(), Evidence.ILLUSTRATIVE)


@app.post("/event/cancel")
def cancel(session: Session = "default") -> Envelope:
    with _demo(session) as d:
        d.cancel()
        return _wrap(d, d.event_view())


@app.post("/homes/{home_id}/opt-out")
def opt_out(home_id: str, body: OptOut, session: Session = "default") -> Envelope:
    with _demo(session) as d:
        d.opt_out(home_id, body.opted_out)
        return _wrap(d, d.home_view(home_id))


@app.post("/emergency-stop")
def emergency_stop(body: Stop, session: Session = "default") -> Envelope:
    with _demo(session) as d:
        d.set_estop(body.active)
        return _wrap(d, d.meta())


@app.post("/reset")
def reset(body: Reset, session: Session = "default") -> Envelope:
    """Back to 16:00 on the event day, or to another scenario or seed."""
    with _cpu():
        d = sessions.start(session, body.scenario, body.seed)
    return _wrap(d, d.meta())
