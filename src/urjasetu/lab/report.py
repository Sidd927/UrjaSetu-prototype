"""Exports: JSON bundle, CSV tables, and a self-contained HTML report (FR-RPT-01).

Paths are always built from a validated run_id under an output root. Since Stage 4 v1.3 (WS-01) every write goes
through ``safe_io``: each call creates a NEW directory ``<root>/<run_id>/<UTC>-<hex>/``, every file is created
exclusively, and protected or published paths are refused. Nothing is ever overwritten.

Stage 5B (F-08, F-11, INV-14): an attempt directory is published atomically (staged, completed by MANIFEST.json, then
renamed), and a reader selects only an attempt whose manifest is complete and whose SHA-256 values match, and, when an
``artifact_id`` is given, whose manifest records that artifact identity. A bundle is refused before writing unless it
passes the study-report validator (S02/S04 exposure present).
"""

from __future__ import annotations

import csv
import html
import io
import json
import re
from pathlib import Path
from typing import Any

from .audit import verify
from .runner import result_hash
from .safe_io import SafeDir, check_not_protected, read_manifest, unique_name, verify_manifest
from .study_report import validate_study_report

# 32 hex since the v1.3 run_id scheme; 16 hex accepted for reading legacy runs.
RUN_ID_RE = re.compile(r"^run_[0-9a-f]{16}(?:[0-9a-f]{16})?$")
ATTEMPT_RE = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{8}$")
CSV_TABLES = ("households", "decisions", "outcomes", "events", "ledger", "economics", "dt_timeseries")


def safe_run_dir(root: Path, run_id: str) -> Path:
    if not RUN_ID_RE.match(run_id):
        raise ValueError("invalid run id")
    p = (root / run_id).resolve()
    if p.parent != root.resolve():
        raise ValueError("invalid run path")
    return p


def _flatten(prefix: str, obj: Any, out: list[tuple[str, Any]]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            _flatten(f"{prefix}.{k}" if prefix else str(k), v, out)
    else:
        out.append((prefix, obj))


def csv_table(bundle: dict[str, Any], name: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    rows: list[dict[str, Any]]
    if name in ("households", "outcomes", "events"):
        rows = bundle[name]
    elif name == "decisions":
        rows = [{**{k: v for k, v in d.items() if k not in ("reasons", "violations")},
                 "reason_codes": ";".join(r["code"] for r in d.get("reasons", []))} for d in bundle["decisions"]]
    elif name == "ledger":
        flat: list[tuple[str, Any]] = []
        for sec in ("baseline", "urjasetu", "avoided", "flexibility", "risk"):
            _flatten(sec, bundle["ledger"][sec], flat)
        rows = [{"quantity": k, "value": v} for k, v in flat]
    elif name == "economics":
        rows = [{"stream": ln["stream"], "inr_per_year": ln["inr_per_year"], "basis": ln["basis"], "kind": ln["kind"],
                 "perspectives": ";".join(ln["perspectives"])} for ln in bundle["economics"]["base"]["lines"]]
        for p, v in bundle["economics"]["base"]["perspectives"].items():
            rows.append({"stream": f"TOTAL {p}", "inr_per_year": v, "basis": "", "kind": "total", "perspectives": p})
    elif name == "dt_timeseries":
        ts = bundle["timeseries"]
        rows = []
        n_dt = len(ts["baseline_load_kw"])
        T = len(ts["baseline_load_kw"][0])
        for t in range(T):
            for k in range(n_dt):
                rows.append({"block": t, "day": t // 96, "block_of_day": t % 96, "dt": k,
                             "baseline_load_kw": ts["baseline_load_kw"][k][t], "urjasetu_load_kw": ts["urjasetu_load_kw"][k][t],
                             "baseline_cause": ts["baseline_cause"][k][t], "urjasetu_cause": ts["urjasetu_cause"][k][t],
                             "delivered_kw": ts["delivered_kw"][k][t], "forecast_p50_kw": ts["forecast_p50_kw"][k][t]})
    else:
        raise KeyError(name)
    if not rows:
        return ""
    cols = list(dict.fromkeys(k for r in rows for k in r))
    w.writerow(["# SIMULATION: synthetic data; run_id=" + bundle["meta"]["run_id"]])
    w.writerow(cols)
    for r in rows:
        w.writerow([json.dumps(r.get(c)) if isinstance(r.get(c), list | dict) else r.get(c) for c in cols])
    return buf.getvalue()


def write_bundle(bundle: dict[str, Any], root: Path) -> Path:
    """Write the bundle into a NEW directory ``<root>/<run_id>/<UTC>-<hex>/``, published atomically with a complete
    MANIFEST.json (exclusive create, never overwrites). Re-running the same configuration creates a second attempt
    directory and leaves the first untouched. Refuses a bundle without S02/S04 exposure (INV-14)."""
    validate_study_report(bundle)
    check_not_protected(Path(root))
    meta = bundle["meta"]
    run_dir = safe_run_dir(Path(root), meta["run_id"])
    with SafeDir(run_dir / unique_name()) as d:
        d.write_text("bundle.json", json.dumps(bundle, sort_keys=True, separators=(",", ":")))
        d.write_text("config.json", json.dumps(bundle["config"], indent=2, sort_keys=True))
        for name in CSV_TABLES:
            d.write_text(f"{name}.csv", csv_table(bundle, name))
        d.write_text("report.html", html_report(bundle))
        d.write_manifest({"run_id": meta["run_id"], "result_hash": meta.get("result_hash"),
                          "artifact_id": meta.get("artifact_id"), "bundle_schema": meta.get("bundle_schema")})
    return d.path


def latest_bundle_path(root: Path, run_id: str, artifact_id: str | None = None) -> Path | None:
    """The newest COMPLETE persisted bundle for run_id: ``<root>/<run_id>/<attempt>/bundle.json``. Read-only.

    An attempt is eligible only if its MANIFEST.json is complete, lists bundle.json, and every listed SHA-256 matches;
    staging directories (``.partial-*``) and interrupted or tampered attempts are never selected. If ``artifact_id`` is
    given, the manifest must record exactly that artifact identity, so a bundle written by different harness code or
    an older bundle schema is never returned. Legacy flat ``<run_id>/bundle.json`` files (pre-WS-01, no manifest) are
    not eligible."""
    run_dir = safe_run_dir(Path(root), run_id)
    if not run_dir.is_dir():
        return None
    for p in sorted((p for p in run_dir.iterdir() if ATTEMPT_RE.match(p.name) and p.is_dir() and not p.is_symlink()),
                    reverse=True):
        ok, _ = verify_manifest(p, required=("bundle.json",))
        if not ok:
            continue
        if artifact_id is not None and read_manifest(p).get("artifact_id") != artifact_id:
            continue
        return p / "bundle.json"
    return None


def validate_bundle(data: dict[str, Any]) -> tuple[bool, str]:
    """Re-import check: structure present and result hash matches content."""
    for key in ("meta", "config", "summary", "ledger", "economics", "events", "households"):
        if key not in data:
            return False, f"missing section {key}"
    expected = data["meta"].get("result_hash")
    actual = result_hash(data)
    if expected != actual:
        return False, f"result hash mismatch: {expected} != {actual}"
    trail = data.get("audit", {})
    ok, bad = verify(trail.get("entries", []), expected_head=trail.get("head_hash"), expected_count=trail.get("count"))
    if not ok:
        return False, f"audit trail broken at entry {bad}"
    return True, "ok"


def _fmt(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}"
    return html.escape(str(v))


def _svg_line(series: list[tuple[str, list[float], str]], height: int = 180, width: int = 760,
              hline: float | None = None) -> str:
    vals = [x for _, s, _ in series for x in s] + ([hline] if hline else [])
    lo, hi = min(vals), max(vals)
    hi = hi if hi > lo else lo + 1
    n = max(len(s) for _, s, _ in series)

    def pt(i: int, v: float) -> str:
        return f"{40 + i * (width - 50) / max(n - 1, 1):.1f},{height - 20 - (v - lo) * (height - 30) / (hi - lo):.1f}"

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" style="width:100%;max-width:{width}px">',
             f'<text x="2" y="12" font-size="10">{hi:.0f} kW</text><text x="2" y="{height - 22}" font-size="10">{lo:.0f}</text>']
    if hline is not None:
        y = pt(0, hline).split(",")[1]
        parts.append(f'<line x1="40" x2="{width - 10}" y1="{y}" y2="{y}" stroke="#b91c1c" stroke-dasharray="4"/>'
                     f'<text x="{width - 120}" y="{float(y) - 4}" font-size="10" fill="#b91c1c">DT rating</text>')
    for i, (label, s, color) in enumerate(series):
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="1.6" points="{" ".join(pt(j, v) for j, v in enumerate(s))}"/>')
        parts.append(f'<text x="{50 + i * 170}" y="{height - 4}" font-size="11" fill="{color}">— {html.escape(label)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def html_report(b: dict[str, Any]) -> str:
    m, s, led, eco = b["meta"], b["summary"], b["ledger"], b["economics"]["base"]
    ts = b.get("timeseries") or {}
    rows = lambda d: "".join(f"<tr><td>{html.escape(str(k))}</td><td>{_fmt(v)}</td></tr>" for k, v in d.items())  # noqa: E731
    chart = ""
    if ts:
        # busiest event day on the most loaded DT
        ev_days = [e["day"] for e in b["events"] if e["status"] == "EVENT" and e["selected"]]
        day = ev_days[0] if ev_days else 0
        k = max(range(len(ts["baseline_load_kw"])), key=lambda i: max(ts["baseline_prospective_kw"][i][day * 96:(day + 1) * 96]))
        sl = slice(day * 96, (day + 1) * 96)
        chart = (f"<h2>Transformer DT{k}, day {day}: baseline vs UrjaSetu (SIMULATED)</h2>"
                 + _svg_line([("baseline", ts["baseline_prospective_kw"][k][sl], "#64748b"),
                              ("UrjaSetu", ts["urjasetu_prospective_kw"][k][sl], "#0f766e"),
                              ("forecast P50", ts["forecast_p50_kw"][k][sl], "#d97706")], hline=ts["rating_kw"]))
    lines = "".join(f"<tr><td>{html.escape(ln['stream'])}</td><td>{ln['kind']}</td><td style='text-align:right'>{ln['inr_per_year']:,.0f}</td></tr>"
                    for ln in eco["lines"])
    lim = "".join(f"<li>{html.escape(x)}</li>" for x in b["limitations"])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>UrjaSetu run {m['run_id']}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;color:#0f172a;line-height:1.45}}
.banner{{background:#fef3c7;border:1px solid #d97706;padding:.6rem 1rem;border-radius:6px}}table{{border-collapse:collapse;width:100%;margin:.5rem 0 1.2rem}}
td,th{{border-bottom:1px solid #e2e8f0;padding:.25rem .5rem;font-size:.9rem;vertical-align:top}}h2{{margin-top:1.6rem;font-size:1.1rem}}</style></head><body>
<p class="banner"><strong>SIMULATION.</strong> Synthetic feeder and households; no real devices, homes or utility data. Prices and costs are assumptions.</p>
<h1>UrjaSetu run report</h1>
<table>{rows({"run_id": m["run_id"], "scenario": m["scenario"], "seed": m["seed"], "config_hash": m["config_hash"],
              "result_hash": m["result_hash"], "versions": m["versions"]})}</table>
<p>{html.escape(m.get("description") or "")}</p>
<h2>Headline reliability (paired baseline vs UrjaSetu)</h2>
<p><strong>{html.escape(led["verdict"])}</strong>: {html.escape(led["definition"]["headline_metric"])} =
{s["headline"]["avoided"]:,.2f} ({html.escape(led["definition"]["unit"])}). Baseline: {html.escape(led["definition"]["baseline"])}.</p>
<table><tr><th>Quantity</th><th>Baseline</th><th>UrjaSetu</th><th>Avoided</th></tr>
{"".join(f"<tr><td>{k}</td><td>{_fmt(led['baseline'][k])}</td><td>{_fmt(led['urjasetu'][k])}</td><td>{_fmt(v)}</td></tr>" for k, v in led["avoided"].items())}</table>
<h2>Flexibility funnel</h2><table>{rows({k: v for k, v in led["flexibility"].items() if not isinstance(v, dict) and k != "note"})}</table>
<p>{html.escape(led["flexibility"]["note"])}</p>
<h2>Risk</h2><table>{rows(led["risk"])}</table>
{chart}
<h2>Economics (base case, ₹/year, ASSUMPTIONS)</h2><table><tr><th>Stream</th><th>Kind</th><th>₹/yr</th></tr>{lines}</table>
<table>{rows(eco["perspectives"])}</table>
<h2>Fairness</h2><table>{rows({k: v for k, v in b["fairness"].items() if not isinstance(v, dict)})}</table>
<h2>Limitations</h2><ul>{lim}</ul>
<p style="font-size:.8rem;color:#475569">Reproduce: <code>urjasetu run --config config.json</code> with the same code version. Result hash covers every section except meta.</p>
</body></html>"""
