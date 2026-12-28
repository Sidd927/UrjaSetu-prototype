"""Three evenings instead of one: an ordinary one, the good one shown before, and a bad one.

The rules were written before the seeds were run (docs/vpp/SCENARIO_PROTOCOL.md). EXPLORATORY SYNTHETIC: they say which
simulated evening is ordinary, not what a real neighbourhood would see.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

import numpy as np

from . import grid

if TYPE_CHECKING:
    from ..service import Demo

PRIMARY = "shortage_cut_kwh"
Row = dict[str, Any]


def run(d: Demo, quantile: str = "p50") -> Row:
    """One evening from plan to settlement, by the steps of the site, as one row of figures.

    ``quantile`` is the forecast the plan is made for: the middle one, or the high end ("p90").
    """
    seed = {"seed": d.seed}
    if d.need(quantile).window is None:
        return seed | {"event": False}
    ev = d.create(quantile=quantile)
    assert ev.need.window is not None
    plan = ev.plan.summary
    row: Row = seed | {
        "event": True,
        "window_blocks": list(ev.need.window),
        "homes": plan["homes"],
        "enrolled": plan["enrolled"],
        "eligible": plan["eligible"],
        "held_back": plan.get("held_back", 0),
        "asked": plan["selected"],
        "requested_kwh": plan["requested_kwh"],
        "feasible_kwh": plan["feasible_kwh"],
        "planned_kwh": plan["planned_kwh"],
        "expected_kwh": plan["expected_kwh"],
        "grid_status": ev.grid["status"] if ev.grid else None,
    }
    if ev.grid is not None and ev.grid["status"] == "refused":
        return row | {"started": 0, "delivered_kwh": 0.0, PRIMARY: 0.0}
    d.notify()
    d.dispatch()
    d.settle()
    m = ev.metrics
    assert m is not None and ev.base is not None and ev.result is not None
    # The same power flow for the engine alone, so that the two can be compared.
    net = d.network_view() if ev.grid is not None else grid.outcome_view(d._grid_forecast(), ev.base, ev.result, {})
    states = [j["state"] for j in ev.journeys.values()]
    short = m["gap_kwh_without"]
    cut = short - m["gap_kwh_with"]
    row |= {
        "started": sum(j["steps"][-1]["phase"] == "event" for j in ev.journeys.values()),
        "completed": states.count("COMPLETED"),
        "protective_stops": states.count("PROTECTIVE_STOP") + states.count("INSUFFICIENT_TELEMETRY"),
        "delivered_kwh": m["delivered_kwh"],
        "delivered_share": m["delivered_kwh"] / plan["requested_kwh"],
        "shortage_kwh": short,
        PRIMARY: cut,
        "shortage_covered": cut / short if short > 0.1 else None,
        "peak_kw_without": m["peak_kw_without"],
        "peak_kw_with": m["peak_kw_with"],
        "refill_kwh": m["recharge_total_kwh"],
        "rebound_kw_max": m["rebound_kw_max"],
        "backup_harm_h": m["backup_harm_h"],
        "reserve_breaches": m["reserve_breaches"],
        **{f"{k}_net_inr": v for k, v in d.settlement_view()["accounts"]["net"].items()},
    }
    b = net["busiest_phase"] if net else None
    if net is not None and b is not None:
        row |= {
            "phase_minutes_without": b["minutes_over_without"],
            "phase_minutes_with": b["minutes_over_with"],
            "phase_new_over_minutes": sum(p["new_over"] for p in net["phases"]),
            "phase_worse_minutes": sum(p["worse_while_over"] for p in net["phases"]),
            "phase_peak_without": max(p["peak_without"] for p in net["phases"]),
            "phase_peak_with": max(p["peak_with"] for p in net["phases"]),
        }
    return row


TITLES = {
    "typical": ("Typical evening", "The one closest to the middle of the evenings we ran. The demo opens with it"),
    "favourable": (
        "Favourable evening",
        "The evening we used to show. The shortage shrank more than on nine evenings in ten",
    ),
    "adverse": ("Adverse evening", "The one on which the shortage grew most because of the event"),
}
SUMS = (
    "delivered_kwh",
    PRIMARY,
    "phase_new_over_minutes",
    "phase_worse_minutes",
    "asked",
    "started",
    "combined_net_inr",
)


def _quiet(missed: dict[str, Any]) -> dict[str, dict[str, int]]:
    """Evenings without an event, apart by what the high end of the forecast says. The two kinds run short at different rates."""
    out = {}
    for name, high in (("high_end_short", True), ("high_end_clear", False)):
        x = [r for r in missed["rows"] if not r["event"] and r["event_if_planned_for_high_demand"] == high]
        out[name] = {
            "evenings": len(x),
            "short": sum(r["shortage_kwh"] > missed["short_means_more_than_kwh"] for r in x),
        }
    return out


def for_site(
    body: dict[str, Any],
    manifest: dict[str, Any] | None = None,
    missed: dict[str, Any] | None = None,
    high: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The published file without its 400 rows, and the totals that show what the grid check costs and prevents.

    ``manifest`` holds the minutes of each single phase on the three evenings. With it the table can say that an event
    relieved one phase while the minutes with any phase over its rating stayed the same. ``missed`` holds the evenings that
    are not in the comparison because the forecast asked for no event (scripts/vpp_evenings_missed.py). ``high`` holds the
    same evenings planned for the high end of demand (scripts/vpp_evenings_high_demand.py).
    """
    pop = [r for r in body["rows"] if r["event"]]
    single = {k: x["phase_minutes_over_100_percent"] for k, x in (manifest or {}).get("evenings", {}).items()}
    plain = [r for r in body["rows_without_grid_check"] if r["event"]]
    return {k: v for k, v in body.items() if k not in ("rows", "rows_without_grid_check")} | {
        "titles": {k: {"title": t, "text": x} for k, (t, x) in TITLES.items()},
        "relieved": {
            k: {
                p: m["over_without"] - m["over_with"]
                for p, m in (single.get(k) or {}).items()
                if m["over_with"] < m["over_without"]
            }
            for k in body["chosen"]
        },
        "all": missed["summary"] if missed else None,
        "quiet": _quiet(missed) if missed else None,
        "high_demand": high["summary"] if high else None,
        "settled": sum(r.get("combined_net_inr") is not None for r in pop),
        "better_than_favourable": sum(r[PRIMARY] > body["chosen"]["favourable"]["row"][PRIMARY] for r in pop),
        # Counted from the rows. The first published file gives 5 evenings under the second name; one of them had no
        # usable slot and was not refused, see SCENARIO_REPRESENTATIVENESS.md.
        "nobody_asked": sum(r["asked"] == 0 for r in pop),
        "refused_by_grid_check": sum(r["grid_status"] == "refused" for r in pop),
        "nobody_started": sum(r["started"] == 0 for r in pop),
        "made_worse": sum(r[PRIMARY] < 0 for r in pop),
        "totals": {
            name: {k: float(sum(r.get(k) or 0 for r in rows)) for k in SUMS}
            for name, rows in (("with_grid_check", pop), ("without_grid_check", plain))
        },
    }


def standing(value: float, population: Sequence[float]) -> float:
    """Share of the population below ``value``, plus half of those equal to it."""
    x = np.asarray(population, dtype=float)
    return float(((x < value - 1e-12).sum() + 0.5 * (np.abs(x - value) <= 1e-12).sum()) / len(x))


def choose(rows: Sequence[Row], favourable: Row) -> dict[str, Any]:
    """Section 5 of the protocol. ``rows`` are the new seeds, ``favourable`` is the evening shown until now."""
    pop = [r for r in rows if r["event"]]
    x = [r[PRIMARY] for r in pop]
    median = float(np.median(x))
    typical = min((r for r in pop if r["asked"] > 0), key=lambda r: (abs(r[PRIMARY] - median), r["seed"]))
    adverse = min((r for r in pop if r["started"] > 0), key=lambda r: (r[PRIMARY], r["combined_net_inr"], r["seed"]))
    kept = favourable["event"] and favourable[PRIMARY] >= float(np.percentile(x, 75))
    good = favourable
    if not kept:
        p90 = float(np.percentile(x, 90))
        good = min((r for r in pop if r["asked"] > 0), key=lambda r: (abs(r[PRIMARY] - p90), r["seed"]))
    return {
        "median": median,
        "favourable_kept": bool(kept),
        "typical": typical,
        "favourable": good,
        "adverse": adverse,
    }


def places(row: Row, rows: Sequence[Row]) -> dict[str, float]:
    """Where one evening stands in the population on every measure it has."""
    pop = [r for r in rows if r["event"]]
    out = {}
    for k, v in row.items():
        if k in ("seed", "event", "window_blocks", "grid_status") or v is None:
            continue
        others = [r[k] for r in pop if r.get(k) is not None]
        if others:
            out[k] = standing(float(v), others)
    return out


def spread(rows: Sequence[Row]) -> dict[str, dict[str, float]]:
    """Lowest, quartiles and highest of every measure over the population."""
    pop = [r for r in rows if r["event"]]
    out = {}
    for k in sorted({k for r in pop for k in r} - {"seed", "event", "window_blocks", "grid_status"}):
        x = [float(r[k]) for r in pop if r.get(k) is not None]
        q = np.percentile(x, [0, 10, 25, 50, 75, 90, 100])
        out[k] = dict(zip(("min", "p10", "p25", "median", "p75", "p90", "max"), map(float, q), strict=True)) | {
            "n": len(x)
        }
    return out
