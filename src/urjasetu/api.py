"""Read-mostly HTTP API over one pipeline run, for the operator console.

Every response carries `sources`, so a client can always show which numbers are real and which are simulated.
Three endpoints change state, and each only reruns the simulated pipeline:
- POST /api/runs picks the data sources;
- POST /api/notify/replies records a SIMULATED keypress from the console's phone mock;
- GET /api/notify/exotel/keypress records a real keypress from a live call, for a call this project placed. Exotel's
  flow makes GET requests, so this one GET changes state; it needs the shared secret.
No endpoint here can place a call, send a text or switch a device: live sending is only from scripts/notify_send.py.
Settlement figures are indicative: no money moves.
Replies rerun dispatch through one coalescing worker: replies that arrive during a run share the next run, so a burst
of keypresses costs at most two runs, never one each.
"""

from __future__ import annotations

import json
import math
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from urjasetu.dispatch_engine import NO_ANSWER, FairnessTracker, evaluate_household
from urjasetu.grid_stress import GRID_SHIFT_FRACTION, STRESS_QUANTILE, TRAILING_DAYS
from urjasetu.lab.safe_io import append_log
from urjasetu.notify import ADVICE_HOURS, ALLOWED_HOURS, LANGUAGES, sms_segments
from urjasetu.pipeline import ASSUMED_JOIN_RATE, CALLABLE_HOURS, FLEET_AVAILABILITY, ROOT, PipelineResult, run_pipeline
from urjasetu.reporting import exclusion_counts
from urjasetu.telephony import (
    CALLS_REGISTRY,
    KEYPRESS_PATH,
    PROMPT_PATH,
    SECRET_ENV,
    TIMEZONE,
    gather_prompt,
    pressed,
    read_registry,
    secret_ok,
)

REPLIES_LOG = ROOT / "out" / "replies.jsonl"


class RunRequest(BaseModel):
    load: Literal["auto", "synthetic", "emarc"] = "auto"
    outages: Literal["auto", "synthetic", "esmi"] = "auto"
    prices: Literal["auto", "none", "iex"] = "auto"


class ReplyRequest(BaseModel):
    household_id: str
    event_at: str
    choice: Literal["join", "skip"]


def _clean(value: float | None) -> float | None:
    """JSON has no NaN: missing numbers become null."""
    return None if value is None or math.isnan(value) else float(value)


def _clean_tree(value):
    """_clean for nested results."""
    if isinstance(value, dict):
        return {k: _clean_tree(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean_tree(v) for v in value]
    return _clean(value) if isinstance(value, float) else value


def _settlement_view(r: PipelineResult) -> dict | None:
    """Settlement without the ledger, which has its own endpoint."""
    if r.settlement is None:
        return None
    return _clean_tree({k: v for k, v in r.settlement.items() if k != "ledger"})


def _safety_summary(r: PipelineResult) -> dict | None:
    if r.safety is None:
        return None
    return {k: r.safety[k] for k in ("gate_version", "approved_calls", "reserve_fraction", "note")} | {
        "vetoes": len(r.safety["vetoes"]),
        "reserve_breaches": len(r.safety["reserve_breaches"]),
        "worst_end_soc": min((b["end_soc"] for b in r.safety["reserve_breaches"]), default=None),
    }


def _timeline(r: PipelineResult) -> list[dict]:
    """Every demo hour with every home's status, so a client can scrub the run without further requests."""
    targets = {t.timestamp: t for t in r.targets}
    rounds = {x.timestep: x for x in r.rounds}
    ledger = r.settlement["ledger"] if r.settlement else r.events or []
    settled = {(e["timestamp"], e["household_id"]): e for e in ledger}
    by_id = {h.household_id: h for h in r.households}
    used_today: set[str] = set()
    hours = []
    for step, (ts, row) in enumerate(r.forecast.iterrows()):
        if step % 24 == 0:
            used_today = set()
        round_ = rounds.get(step)
        decisions = {d.household_id: d for d in round_.decisions} if round_ else {}
        homes: list[dict[str, Any]] = []
        for s in r.states[step]:
            zone = r.zone_of[s.household_id]
            risk = r.risk_by_step[step][zone]
            decision = decisions.get(s.household_id)
            if decision is not None:
                selected, reason, kwh = decision.selected, decision.reason, decision.offered_kwh
            else:
                # No round this hour: the same safety rules still say whether this home could have been called.
                ok, why, _ = evaluate_household(by_id[s.household_id], s, r.cfg, FairnessTracker(24), risk)
                selected, kwh = False, 0.0
                reason = why if not ok else ("excluded: daily_event_cap_reached" if s.household_id in used_today else "ready")
            event = settled.get((ts.isoformat(), s.household_id))
            homes.append(
                {
                    "id": s.household_id,
                    "zone": zone,
                    "soc": s.soc_fraction,
                    "outage_risk": risk,
                    "selected": selected,
                    "kwh": kwh,
                    "possible_kwh": event["kwh"] if event else 0.0,
                    "credit_rs": _clean(event.get("credit_rs")) if event else None,
                    "reason": reason,
                }
            )
        if round_:
            used_today.update(round_.selected_household_ids)
        target = targets.get(ts.to_pydatetime())
        stress = r.stress.loc[ts] if r.stress is not None else None
        hours.append(
            {
                "step": step,
                "timestamp": ts.isoformat(),
                "p10_kw": _clean(row["p10"]),
                "p50_kw": _clean(row["p50"]),
                "p90_kw": _clean(row["p90"]),
                "actual_kw": _clean(row["net_load_kw"]),
                "price_rs_kwh": _clean(stress["price_rs_kwh"]) if stress is not None else None,
                "stress": bool(stress["stress"]) if stress is not None else False,
                "target_kwh": target.target_kwh if target else 0.0,
                "delivered_kwh": round_.total_offered_kwh if round_ else 0.0,
                "possible_kwh": sum(h["possible_kwh"] for h in homes),
                "drivers": target.drivers if target else [],
                "twin": {name: _clean_tree(x["hours"][step]) for name, x in r.twin_hours["designs"].items()} if r.twin_hours else None,
                "homes": homes,
            }
        )
    return hours


def create_app(
    defaults: RunRequest | None = None,
    warm_start: bool = True,
    replies_log: Path = REPLIES_LOG,
    background_reruns: bool = True,
    calls_registry: Path = CALLS_REGISTRY,
) -> FastAPI:
    lock = threading.Lock()
    rerun_lock = threading.Lock()  # one rerun at a time; reads keep serving the last run meanwhile
    pending = threading.Condition()  # guards queue: reply reruns asked for, finished, and whether a worker is running
    queue: dict = {"asked": 0, "done": 0, "worker": False, "failed": None}
    state: dict = {"request": defaults or RunRequest(), "version": 0}
    replies: dict[tuple[str, str], dict] = {}  # (event timestamp, household) -> latest reply; kept in memory only

    def choices() -> dict[tuple[str, str], str]:
        return {key: reply["choice"] for key, reply in replies.items()}

    def result() -> PipelineResult:
        with lock:
            if "run" not in state:
                state["run"] = run_pipeline(**state["request"].model_dump(), replies=choices())
            return state["run"]

    def rerun(request: RunRequest | None = None) -> PipelineResult:
        """The same sources, or new ones, with every reply so far. Raises FileNotFoundError for missing data."""
        with rerun_lock:
            with lock:
                request = request or state["request"]
                chosen = choices()
            fresh = run_pipeline(**request.model_dump(), replies=chosen)
            with lock:
                state["run"], state["request"] = fresh, request
                state["version"] += 1
            return fresh

    def drain() -> None:
        """Rerun until every reply asked for is in a finished run. Each run takes all replies recorded before it starts."""
        while True:
            with pending:
                if queue["done"] >= queue["asked"]:
                    queue["worker"] = False
                    pending.notify_all()
                    return
                upto = queue["asked"]
            failed = None
            try:
                rerun()
            except Exception as err:  # reported to every waiting request, never swallowed
                failed = err
            with pending:
                queue["done"], queue["failed"] = upto, failed
                pending.notify_all()

    def refresh(wait: bool) -> None:
        """Ask for a rerun that includes every reply recorded so far. Requests made while a run is going are served by
        one more run, not one each. wait=True returns once such a run has finished."""
        with pending:
            queue["asked"] += 1
            ticket = queue["asked"]
            start = not queue["worker"]
            queue["worker"] = True
        if start and not wait:
            threading.Thread(target=drain, daemon=True).start()
            return
        if start:
            drain()
        if wait:
            with pending:
                pending.wait_for(lambda: queue["done"] >= ticket)
                if queue["failed"] is not None:
                    raise HTTPException(503, "dispatch could not be rerun with this reply; the reply is recorded") from queue["failed"]

    def record_reply(household_id: str, event_at: str, choice: str, source: str, provider: str) -> dict:
        """Keeps the latest reply per home and hour, and logs every reply without any phone number."""
        reply = {
            "household_id": household_id,
            "event_at": event_at,
            "choice": choice,
            "source": source,
            "provider": provider,
            "received_at": datetime.now(ZoneInfo(TIMEZONE)).isoformat(timespec="seconds"),
        }
        with lock:
            replies[(event_at, household_id)] = reply
        append_log(replies_log, json.dumps(reply) + "\n")  # append-only; protected paths refused
        return reply

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if warm_start:
            result()
        yield

    app = FastAPI(title="UrjaSetu API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],  # Vite dev server for the console
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    def payload(r: PipelineResult, **body) -> dict:
        return {"sources": r.sources, **body}

    def round_summary(r: PipelineResult, timestep: int) -> dict:
        target = next(t for t in r.targets if t.timestamp == r.forecast.index[timestep])
        dispatch = next(x for x in r.rounds if x.timestep == timestep)
        return {
            "timestep": timestep,
            "timestamp": target.timestamp.isoformat(),
            "target_kwh": target.target_kwh,
            "delivered_kwh": dispatch.total_offered_kwh,
            "drivers": target.drivers,
            "price_rs_kwh": target.price_rs_kwh,
            "selected_households": dispatch.selected_household_ids,
            "unanswered_households": [d.household_id for d in dispatch.decisions if d.reason == NO_ANSWER],
        }

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/overview")
    def overview() -> dict:
        r = result()
        return payload(
            r,
            start=r.forecast.index[0].isoformat(),
            end=r.forecast.index[-1].isoformat(),
            households=len(r.households),
            rounds=len(r.rounds),
            target_kwh=sum(t.target_kwh for t in r.targets),
            delivered_kwh=sum(x.total_offered_kwh for x in r.rounds),
            events=sum(len(x.selected_household_ids) for x in r.rounds),
            exclusions=exclusion_counts(r.rounds),
            forecast_metrics=r.forecast_metrics,
            outage_metrics={k: _clean(v) for k, v in r.outage_metrics.items()},
            safety=r.cfg.model_dump(),
            safety_gate=_safety_summary(r),
        )

    @app.get("/api/safety")
    def safety() -> dict:
        """Every veto by the independent gate and every call that ended below reserve on true (simulated) charge."""
        r = result()
        return payload(r, safety_gate=_safety_summary(r), vetoes=(r.safety or {}).get("vetoes", []),
                       reserve_breaches=(r.safety or {}).get("reserve_breaches", []))

    @app.get("/api/forecast")
    def forecast() -> dict:
        r = result()
        hours = [
            {
                "timestamp": ts.isoformat(),
                "p10_kw": _clean(row["p10"]),
                "p50_kw": _clean(row["p50"]),
                "p90_kw": _clean(row["p90"]),
                "actual_kw": _clean(row["net_load_kw"]),
            }
            for ts, row in r.forecast.iterrows()
        ]
        return payload(r, threshold_kw=r.threshold_kw, metrics=r.forecast_metrics, hours=hours)

    @app.get("/api/grid-stress")
    def grid_stress() -> dict:
        r = result()
        if r.stress is None:
            return payload(r, available=False, hours=[])
        hours = [
            {
                "timestamp": ts.isoformat(),
                "price_rs_kwh": _clean(row["price_rs_kwh"]),
                "threshold_rs_kwh": _clean(row["threshold"]),
                "stress": bool(row["stress"]),
            }
            for ts, row in r.stress.iterrows()
        ]
        return payload(r, available=True, hours=hours)

    @app.get("/api/notifications")
    def notifications(household_id: str | None = None) -> dict:
        """What homes would hear and read, and any key pressed. Nothing is sent from here, and no phone number is returned."""
        r = result()
        chosen = [m for m in r.messages or [] if household_id is None or m.household_id == household_id]
        with lock:
            pressed = dict(replies)
        # Without a keypress the run assumed an answer; show it, so nobody reads silence as a yes.
        decided = {(r.forecast.index[x.timestep].isoformat(), d.household_id): d for x in r.rounds for d in x.decisions}

        def reply_for(m: Any) -> dict | None:
            if m.kind != "event_call":
                return None
            if (m.event_at, m.household_id) in pressed:
                return pressed[(m.event_at, m.household_id)]
            d = decided.get((m.event_at, m.household_id))
            if d is not None and (d.selected or d.reason == NO_ANSWER):
                return {"choice": "join" if d.selected else "no_answer", "source": "assumed"}
            return None

        return payload(
            r,
            label=(
                "SIMULATED: the console sends nothing. Keys pressed here are simulated replies; a reply marked real came from a "
                f"live call. A home counts only once it presses 1; with no reply, the run assumes {ASSUMED_JOIN_RATE:.0%} of "
                "called homes do. Hindi and Marathi are drafts awaiting a native speaker's review."
            ),
            assumed_join_rate=ASSUMED_JOIN_RATE,
            send_hours={"calls_and_texts": list(ALLOWED_HOURS), "safety_advice": list(ADVICE_HOURS)},
            languages=list(LANGUAGES),
            messages=[
                {
                    "household_id": m.household_id,
                    "kind": m.kind,
                    "channel": m.channel,
                    "send_at": m.send_at,
                    "event_at": m.event_at,
                    "language": m.language,
                    "texts": m.texts,
                    "keys": m.keys,
                    "sms_segments": {lang: sms_segments(text) for lang, text in m.texts.items()} if m.channel == "sms" else None,
                    "reply": reply_for(m),
                }
                for m in chosen
            ],
            counts={kind: sum(m.kind == kind for m in r.messages or []) for kind in ("event_call", "event_sms", "credit_sms", "shed_advice_sms")},
        )

    @app.get("/api/notify/replies")
    def list_replies() -> dict:
        """Every reply so far, and the run version, which changes whenever a reply or a new run reruns dispatch."""
        r = result()
        with lock:
            rows, version = list(replies.values()), state["version"]
        return payload(r, run_version=version, replies=rows)

    @app.post("/api/notify/replies", status_code=201)
    def simulated_reply(reply: ReplyRequest) -> dict:
        """A key pressed on the console's phone mock: a SIMULATED reply. Reruns dispatch so a skipped hour refills."""
        r = result()
        if not any(m.kind == "event_call" and m.household_id == reply.household_id and m.event_at == reply.event_at for m in r.messages or []):
            raise HTTPException(404, "that home has no call for that hour in this run")
        recorded = record_reply(reply.household_id, reply.event_at, reply.choice, "simulated", "console")
        refresh(wait=True)
        fresh = result()
        timestep = next(x.timestep for x in fresh.rounds if fresh.forecast.index[x.timestep].isoformat() == reply.event_at)
        return payload(fresh, reply=recorded, run_version=state["version"], round=round_summary(fresh, timestep))

    def placed_call(key: str | None, call_sid: str | None) -> dict:
        """The registry entry for a call this project placed, once the flow's request shows the shared secret."""
        secret = os.environ.get(SECRET_ENV)
        if not secret:
            raise HTTPException(503, f"set {SECRET_ENV} to answer the call flow")
        if not secret_ok(secret, key):
            raise HTTPException(403, "wrong or missing key")
        call = read_registry(calls_registry).get(call_sid or "")
        if call is None:
            raise HTTPException(404, "not a call this project placed")
        return call

    @app.get(PROMPT_PATH)
    def exotel_prompt(key: str | None = None, call_sid: str | None = Query(None, alias="CallSid")) -> dict:
        """What the flow's Gather step reads out: the message planned for this home, in its language."""
        return gather_prompt(placed_call(key, call_sid)["prompt"])

    @app.get(KEYPRESS_PATH)
    def exotel_keypress(
        key: str | None = None, call_sid: str | None = Query(None, alias="CallSid"), digits: str | None = None
    ) -> Response:
        """The flow's Passthru step, in sync mode, sends the key pressed. 200 means a reply was recorded and 302 that it was
        not, so the flow can branch to a thank-you or a sorry. Answers at once; dispatch reruns afterwards."""
        call = placed_call(key, call_sid)
        choice = pressed(digits)
        if choice is None:
            return Response(status_code=302)
        record_reply(call["household_id"], call["event_at"], choice, "real", "exotel")
        refresh(wait=not background_reruns)
        return Response(status_code=200)

    @app.get("/api/fleet")
    def fleet() -> dict:
        r = result()
        return payload(
            r, households=[{**h.model_dump(mode="json"), "zone": r.zone_of[h.household_id]} for h in r.households]
        )

    @app.get("/api/fleet/state/{timestep}")
    def fleet_state(timestep: int) -> dict:
        r = result()
        if timestep not in r.states:
            raise HTTPException(404, f"timestep must be 0-{len(r.states) - 1}")
        rows = [
            {**s.model_dump(), "zone": r.zone_of[s.household_id], "outage_risk": r.risk_by_step[timestep][r.zone_of[s.household_id]]}
            for s in r.states[timestep]
        ]
        return payload(r, timestep=timestep, timestamp=r.forecast.index[timestep].isoformat(), households=rows)

    @app.get("/api/dispatch/rounds")
    def dispatch_rounds() -> dict:
        r = result()
        return payload(r, rounds=[round_summary(r, x.timestep) for x in r.rounds])

    @app.get("/api/dispatch/rounds/{timestep}")
    def dispatch_round(timestep: int) -> dict:
        r = result()
        found = next((x for x in r.rounds if x.timestep == timestep), None)
        if found is None:
            raise HTTPException(404, f"no dispatch round at timestep {timestep}")
        return payload(r, **round_summary(r, timestep), decisions=[d.model_dump() for d in found.decisions])

    @app.get("/api/timeline")
    def timeline() -> dict:
        r = result()
        return payload(
            r,
            hours=_timeline(r),
            zones=r.zone_names,
            opted_out=[h.household_id for h in r.households if not h.opted_in],
            threshold_kw=r.threshold_kw,
            forecast_metrics=r.forecast_metrics,
            outage_metrics={k: _clean(v) for k, v in r.outage_metrics.items()},
            exclusions=exclusion_counts(r.rounds),
            safety=r.cfg.model_dump(),
            safety_gate=_safety_summary(r),
            measurement=_clean_tree(r.measurement),
            settlement=_settlement_view(r),
            reliability=_clean_tree(r.reliability),
            feeder_twin=_clean_tree(r.feeder_twin),
            targeting=_clean_tree(r.targeting),
            value_streams=_clean_tree(r.value_streams),
            assumptions={
                "grid_shift_fraction": GRID_SHIFT_FRACTION,
                "fleet_availability": FLEET_AVAILABILITY,
                "assumed_join_rate": ASSUMED_JOIN_RATE,
                "callable_event_hours": list(CALLABLE_HOURS),
                "stress_quantile": STRESS_QUANTILE,
                "stress_trailing_days": TRAILING_DAYS,
            },
        )

    @app.get("/api/measurement")
    def measurement() -> dict:
        r = result()
        return payload(r, measurement=_clean_tree(r.measurement))

    @app.get("/api/reliability")
    def reliability() -> dict:
        r = result()
        return payload(r, reliability=_clean_tree(r.reliability))

    @app.get("/api/feeder-twin")
    def feeder_twin() -> dict:
        r = result()
        return payload(r, feeder_twin=_clean_tree(r.feeder_twin))

    @app.get("/api/targeting")
    def targeting() -> dict:
        r = result()
        return payload(r, targeting=_clean_tree(r.targeting))

    @app.get("/api/value-streams")
    def value_streams() -> dict:
        r = result()
        return payload(r, value_streams=_clean_tree(r.value_streams))

    @app.get("/api/settlement")
    def settlement() -> dict:
        r = result()
        return payload(r, settlement=_settlement_view(r), ledger=_clean_tree(r.settlement["ledger"]) if r.settlement else [])

    @app.post("/api/runs", status_code=201)
    def new_run(request: RunRequest) -> dict:
        """Rerun the simulated pipeline on the chosen data sources, keeping replies. Contacts no household or device."""
        try:
            fresh = rerun(request)
        except FileNotFoundError as err:
            raise HTTPException(409, str(err)) from err
        return payload(fresh, rounds=len(fresh.rounds), delivered_kwh=sum(x.total_offered_kwh for x in fresh.rounds))

    # Static files (landing page, simulator, this console) are served by urjasetu.server, which mounts this app's
    # routes alongside the scenario lab. The routes above stay at /health and /api/*.
    app.state.pipeline_ready = lambda: "run" in state
    return app
