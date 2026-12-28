"""Scenario-lab HTTP API over the paired simulation engine (no business logic here).

A sub-application: the unified server (``urjasetu.server``) mounts it at ``/api/lab``, so the routes below are
relative (``/runs`` is served as ``/api/lab/runs``). Every response concerns SIMULATED runs on SYNTHETIC data.
Errors are RFC 9457 problem+json. Scenario overrides are validated by ``ScenarioConfig``.
"""

from __future__ import annotations

import json
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import __version__
from ..config import (
    DEFAULT_HARMONIC_FEATURES,
    HISTORICAL_HARMONIC_FEATURES,
    ScenarioConfig,
    deep_merge,
    list_presets,
    load_preset,
)
from ..provenance import BENCHMARK_VERSIONS, BUNDLE_SCHEMA, FINGERPRINTS, RUN_ID_SCHEME, artifact_id_for
from ..report import CSV_TABLES, RUN_ID_RE, csv_table, html_report, latest_bundle_path, write_bundle
from ..runner import CODE_FINGERPRINT, run_id_for, run_scenario

ROOT = Path(__file__).resolve().parents[4]
RUNS_DIR = ROOT / "runs"
BENCHMARK = ROOT / "docs" / "results" / "benchmark.json"
MAX_HOMES = 2000
MAX_SEASON_DAYS = 60
MAX_BODY_BYTES = 64_000
CACHE_SIZE = 6  # ~60 MB per bundle in memory (docs/results/performance.json); older runs reload from runs/ on disk

app = FastAPI(title="UrjaSetu scenario lab API (SIMULATION)", version=__version__,
              description="Paired synthetic-feeder stress tests. Synthetic data only; no real devices.")
_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
_lock = threading.Lock()


def problem(status: int, title: str, detail: Any, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, media_type="application/problem+json",
                        content={"type": f"https://urjasetu.local/problems/{code}", "title": title, "status": status,
                                 "detail": detail, "code": code})


@app.exception_handler(StarletteHTTPException)  # also catches unmatched routes, which Starlette raises itself
async def _http_exc(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return problem(exc.status_code, "Request failed", exc.detail, "http_error")


@app.exception_handler(RequestValidationError)
async def _req_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
    return problem(422, "Invalid request", json.loads(json.dumps(exc.errors(), default=str)), "invalid_request")


@app.exception_handler(ValidationError)
async def _cfg_validation(_: Request, exc: ValidationError) -> JSONResponse:
    errs = [{"path": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()]
    return problem(422, "Invalid scenario configuration", errs, "invalid_config")


@app.middleware("http")
async def _limits(request: Request, call_next: Any) -> Response:
    if request.method == "POST":
        length = int(request.headers.get("content-length") or 0)
        if length > MAX_BODY_BYTES:
            return problem(413, "Request too large", f"max {MAX_BODY_BYTES} bytes", "too_large")
    response: Response = await call_next(request)
    response.headers["X-UrjaSetu-Mode"] = "SIMULATION"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preset: str = Field("normal", max_length=60, pattern=r"^[a-z0-9_]+$")
    seed: int | None = Field(None, ge=0, le=2**32 - 1)
    overrides: dict[str, Any] = Field(default_factory=dict)


def _get(run_id: str) -> dict[str, Any]:
    """A bundle for run_id produced by THIS code: the cache key is the artifact identity (run_id + harness_fp + bundle
    schema), never run_id alone, so a harness or schema change can never serve a stale bundle (F-11)."""
    if not RUN_ID_RE.match(run_id):
        raise HTTPException(404, f"unknown run {run_id!r}")
    art = artifact_id_for(run_id)
    with _lock:
        b = _cache.get(art)
        if b is not None:
            _cache.move_to_end(art)
            return b
    # Persisted runs live in RUNS_DIR/<run_id>/<UTC>-<hex>/ (atomic safe writer; never overwritten). Read the newest
    # COMPLETE attempt (verified manifest) written for this artifact identity.
    path = latest_bundle_path(RUNS_DIR, run_id, artifact_id=art)
    if path is not None:
        b = json.loads(path.read_text())
        if b.get("meta", {}).get("artifact_id") == art:
            _remember(b)
            return b
    raise HTTPException(404, f"unknown run {run_id!r}")


def _remember(b: dict[str, Any]) -> None:
    art = b["meta"]["artifact_id"]
    with _lock:
        _cache[art] = b
        _cache.move_to_end(art)
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "version": __version__, "code_fingerprint": CODE_FINGERPRINT,
            "fingerprints": FINGERPRINTS, "run_id_scheme": RUN_ID_SCHEME, "bundle_schema": BUNDLE_SCHEMA,
            "mode": "SIMULATION",
            "forecast_harmonic_features_default": DEFAULT_HARMONIC_FEATURES,
            "benchmark_available": BENCHMARK.exists()}


@app.get("/presets")
def presets() -> list[dict[str, str]]:
    return [{"name": p, "description": load_preset(p).description} for p in list_presets()]


@app.get("/config/{preset}")
def preset_config(preset: str) -> dict[str, Any]:
    try:
        return load_preset(preset).model_dump(mode="json")
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from e


@app.post("/runs", status_code=201)
def create_run(req: RunRequest) -> dict[str, Any]:
    try:
        base = load_preset(req.preset).model_dump(mode="json")
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from e
    merged = deep_merge(base, req.overrides)
    if req.seed is not None:
        merged["seed"] = req.seed
    # ``base`` is a SERIALISED preset: a preset that names the historical v1 serialises without the key, so it is
    # restored as v1 (never as the default); an override that names a version still wins (Stage 5M).
    cfg = ScenarioConfig.from_record(merged)
    if cfg.n_homes > MAX_HOMES or cfg.season_days > MAX_SEASON_DAYS:
        raise HTTPException(422, f"interactive runs are limited to {MAX_HOMES} homes and {MAX_SEASON_DAYS} days")
    rid = run_id_for(cfg)
    cached = False
    try:
        b = _get(rid)
        cached = True
    except HTTPException:
        t0 = time.perf_counter()
        b = run_scenario(cfg)
        b["meta"]["compute_seconds"] = round(time.perf_counter() - t0, 2)
        write_bundle(b, RUNS_DIR)
        _remember(b)
    return {"run_id": rid, "cached": cached, "summary": b["summary"], "meta": b["meta"],
            "forecast_harmonic_features": b["meta"]["versions"]["forecast_harmonic_features"]}


@app.get("/runs")
def list_runs() -> list[dict[str, Any]]:
    with _lock:
        items = list(_cache.values())
    return [{"run_id": b["meta"]["run_id"], "scenario": b["meta"]["scenario"], "seed": b["meta"]["seed"],
             "verdict": b["summary"]["headline"]["verdict"]} for b in reversed(items)]


HEAVY = ("decisions", "outcomes", "audit")


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    b = _get(run_id)
    out = {k: v for k, v in b.items() if k not in HEAVY}
    out["audit"] = {"verified": b["audit"]["verified"], "entries": len(b["audit"]["entries"]),
                    "first_bad_index": b["audit"]["first_bad_index"]}
    return out


@app.get("/runs/{run_id}/decisions")
def decisions(run_id: str, day: int, decision: str | None = None) -> list[dict[str, Any]]:
    b = _get(run_id)
    rows = [d for d in b["decisions"] if d["day"] == day]
    if decision:
        rows = [d for d in rows if d["decision"] == decision]
    return rows


@app.get("/runs/{run_id}/outcomes")
def outcomes(run_id: str, day: int | None = None) -> list[dict[str, Any]]:
    b = _get(run_id)
    return [o for o in b["outcomes"] if day is None or o["day"] == day]


@app.get("/runs/{run_id}/households/{hh_id}")
def household(run_id: str, hh_id: str) -> dict[str, Any]:
    b = _get(run_id)
    row = next((h for h in b["households"] if h["hh_id"] == hh_id), None)
    if row is None:
        raise HTTPException(404, f"unknown household {hh_id!r}")
    return {"household": row, "decisions": [d for d in b["decisions"] if d["hh_id"] == hh_id],
            "outcomes": [o for o in b["outcomes"] if o["hh_id"] == hh_id]}


@app.get("/runs/{run_id}/audit")
def audit(run_id: str) -> dict[str, Any]:
    return _get(run_id)["audit"]


@app.get("/runs/{run_id}/export/{fmt}")
def export(run_id: str, fmt: str, table: str | None = None) -> Response:
    b = _get(run_id)
    if fmt == "json":
        return Response(json.dumps(b, sort_keys=True), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{run_id}.json"'})
    if fmt == "html":
        return HTMLResponse(html_report(b))
    if fmt == "csv":
        if table not in CSV_TABLES:
            raise HTTPException(422, f"table must be one of {list(CSV_TABLES)}")
        return PlainTextResponse(csv_table(b, table), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="{run_id}_{table}.csv"'})
    raise HTTPException(422, "fmt must be json, html or csv")


@app.get("/benchmark")
def benchmark() -> dict[str, Any]:
    if not BENCHMARK.exists():
        raise HTTPException(404, "no benchmark has been generated; run `make benchmark`")
    data: dict[str, Any] = json.loads(BENCHMARK.read_text())
    # The served file is the published historical benchmark (reference Mac, benchmark-v1). It predates Stage 5L, so it
    # carries no feature version; say which one it is, because new runs of this API default to v2 (Stage 5M). The file
    # itself is never modified.
    version = data.get("provenance", {}).get("forecast_harmonic_features", HISTORICAL_HARMONIC_FEATURES)
    data["served_benchmark_identity"] = {
        "benchmark_version": BENCHMARK_VERSIONS[version], "forecast_harmonic_features": version,
        "new_runs_default": DEFAULT_HARMONIC_FEATURES,
        "note": "historical reference-Mac benchmark (SIMULATED, synthetic data); runs started through this API use "
                "the default feature version unless a request names another"}
    return data
