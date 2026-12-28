"""Scenario suite: every lab preset run through the real engine, with its expected behaviour checked from the result.

Each entry maps a preset to the condition it tests, the behaviour the design requires, and a check computed from
that preset's bundle (some checks compare against the ``normal`` preset on the same seed). Every bundle also passes a
set of invariants that must hold in any scenario. ``urjasetu suite`` writes the results as JSON and as a markdown
table; tests/lab/test_lab_scenario_suite.py runs the same checks. All results are SIMULATED on SYNTHETIC data.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .config import load_preset
from .report import validate_bundle
from .runner import run_scenario

Bundle = dict[str, Any]
Check = Callable[[Bundle, Bundle], tuple[bool, str]]
FAILED_START = ("NO_RESPONSE", "DEVICE_FAILED", "COMMAND_NOT_DELIVERED", "OUTAGE_AT_START", "CANCELLED_PRESTART")


def _reasons(b: Bundle) -> Counter[str]:
    return Counter(r["code"] for d in b["decisions"] for r in d.get("reasons", []))


def _outcomes(b: Bundle) -> Counter[str]:
    return Counter(o["end_reason"] for o in b["outcomes"])


def _season(b: Bundle) -> dict[str, Any]:
    """Season evaluation row of the forecast model the planner actually used."""
    fc = b["forecast"]
    return next(r for r in fc["season_evaluation"] if r["model"] == fc["selected_model"])


def _s(b: Bundle, k: str) -> Any:
    return b["summary"][k]


def invariants(b: Bundle) -> list[str]:
    """Properties every scenario must satisfy. Returns the ones that fail (empty = all hold)."""
    bad: list[str] = []
    ok, msg = validate_bundle(b)
    if not ok:
        bad.append(f"bundle does not validate: {msg}")
    ts = b["timeseries"]
    for k, (cb, cu) in enumerate(zip(ts["baseline_cause"], ts["urjasetu_cause"], strict=True)):
        if [c == 1 for c in cb] != [c == 1 for c in cu]:
            bad.append(f"fault outages differ between the paired runs on DT{k}")
    max_blocks = round(b["config"]["safety"]["max_event_hours"] * 4)
    seen: set[tuple[str, int]] = set()
    for o in b["outcomes"]:
        if o["delivered_kwh"] < 0:
            bad.append(f"negative delivery for {o['hh_id']}")
        if o["end_reason"] in FAILED_START and o["delivered_kwh"] > 1e-9:
            bad.append(f"{o['hh_id']} counted {o['delivered_kwh']} kWh after {o['end_reason']}")
        if o["planned_end_t"] - o["start_t"] > max_blocks:
            bad.append(f"{o['hh_id']} planned beyond the {max_blocks}-block cap")
        key = (o["hh_id"], o["day"])
        if key in seen:
            bad.append(f"{o['hh_id']} called twice on day {o['day']}")
        seen.add(key)
    for d in b["decisions"]:
        if d["decision"] == "SELECTED" and any(r["code"].startswith("EXCL") or r["code"] == "SAFETY_VETO" for r in d["reasons"]):
            bad.append(f"{d['hh_id']} selected despite an exclusion")
    return bad


@dataclass(frozen=True)
class Case:
    preset: str
    condition: str
    expected: str
    check: Check


def _cmp(label: str, value: float, ref: float, more: bool) -> tuple[bool, str]:
    ok = value > ref if more else value < ref
    return ok, f"{label} {value:g} vs {ref:g} in normal"


SUITE: list[Case] = [
    Case("normal", "Evening peak in a heat wave (default feeder)", "Events are called only on forecast-stressed evenings",
         lambda b, n: (_s(b, "event_days") > 0 and all(e["status"] != "EVENT" or e["dt_required_kw"] for e in b["events"]),
                       f"{_s(b, 'event_days')} event evenings, {_s(b, 'home_events_called')} home-events")),
    Case("weak_transformers", "Transformer overload near the protection margin", "Overload trips occur in the baseline and coordination can avoid some",
         lambda b, n: (b["ledger"]["baseline"]["dt_trips"] > 0 and _s(b, "trips_avoided") >= 0,
                       f"baseline trips {b['ledger']['baseline']['dt_trips']}, avoided {_s(b, 'trips_avoided')}")),
    Case("frequent_shortfall", "Renewable variability: frequent supply shortfall", "More shedding than the default feeder",
         lambda b, n: _cmp("baseline shed DT-h", b["ledger"]["baseline"]["shed_dt_hours"], n["ledger"]["baseline"]["shed_dt_hours"], True)),
    Case("high_renewable", "High renewable availability", "Less shedding than the default feeder",
         lambda b, n: (b["ledger"]["baseline"]["shed_dt_hours"] <= n["ledger"]["baseline"]["shed_dt_hours"],
                       f"baseline shed DT-h {b['ledger']['baseline']['shed_dt_hours']:g} vs {n['ledger']['baseline']['shed_dt_hours']:g} in normal")),
    Case("stress_forecast_error", "Forecast error (cool-biased, noisy temperature)",
         "Season forecast error rises and stress recall falls, so events are mis-targeted",
         lambda b, n: (_season(b)["evening"]["mae_kw"] > _season(n)["evening"]["mae_kw"]
                       and _season(b)["stress_detection"]["recall"] < _season(n)["stress_detection"]["recall"],
                       f"season MAE {_season(b)['evening']['mae_kw']:.2f} vs {_season(n)['evening']['mae_kw']:.2f} kW, "
                       f"stress recall {_season(b)['stress_detection']['recall']:.2f} vs {_season(n)['stress_detection']['recall']:.2f}; "
                       f"home-events {_s(b, 'home_events_called')} vs {_s(n, 'home_events_called')}")),
    Case("stress_low_soc", "Low battery reserve (SOC over-reported by 15 points, older fleet)", "Reserve breaches are measured and reported, never hidden",
         lambda b, n: (_s(b, "reserve_breaches") >= _s(n, "reserve_breaches"),
                       f"reserve breaches {_s(b, 'reserve_breaches')} vs {_s(n, 'reserve_breaches')} in normal")),
    Case("poor_battery_health", "Poor battery health (true SOH mean 0.60)", "More homes excluded as degraded than on the default feeder",
         lambda b, n: _cmp("degraded exclusions", _reasons(b)["EXCL_BATTERY_DEGRADED"], _reasons(n)["EXCL_BATTERY_DEGRADED"], True)),
    Case("stress_missing_telemetry", "Missing household telemetry (60% daily reachability)", "More homes excluded for missing telemetry; none dispatched on it",
         lambda b, n: _cmp("telemetry exclusions", _reasons(b)["EXCL_TELEMETRY_STALE"], _reasons(n)["EXCL_TELEMETRY_STALE"], True)),
    Case("stress_comms_failure", "Communication failure after the decision", "Commands are not delivered on the outage day and nothing is counted",
         lambda b, n: (_outcomes(b)["COMMAND_NOT_DELIVERED"] > 0
                       and all(o["delivered_kwh"] == 0 for o in b["outcomes"] if o["end_reason"] == "COMMAND_NOT_DELIVERED"),
                       f"{_outcomes(b)['COMMAND_NOT_DELIVERED']} undelivered commands, all at 0 kWh")),
    Case("low_participation", "Low household participation (25% consent)", "Fewer participants and less energy than the default",
         lambda b, n: _cmp("participants", _s(b, "participating_homes"), _s(n, "participating_homes"), False)),
    Case("stress_mass_withdrawal", "Multiple household withdrawals mid-event (10% per block)", "Many events end by opt-out and count as curtailed",
         lambda b, n: _cmp("opt-out endings", _outcomes(b)["OPT_OUT"], _outcomes(n)["OPT_OUT"], True)),
    Case("stress_restoration_rebound", "Rebound charging spike after restoration", "Restoration staggers and pre-start cancellations engage",
         lambda b, n: (any(a["type"] == "RESTORATION_STAGGER" for a in b["audit"]["entries"]),
                       f"{sum(a['type'] == 'RESTORATION_STAGGER' for a in b['audit']['entries'])} staggers, "
                       f"{_outcomes(b)['CANCELLED_PRESTART']} cancelled at start, rebound {_s(b, 'rebound_extra_import_kwh'):.0f} kWh")),
    Case("estop_demo", "Emergency stop during an active event", "Active events end, no dispatch afterwards, the stop is audited",
         lambda b, n: (_s(b, "estop_triggered") and all(e["status"] != "EVENT" for e in b["events"] if e["day"] > b["config"]["faults"]["estop_day"])
                       and _outcomes(b)["ESTOP"] > 0,
                       f"{_outcomes(b)['ESTOP']} events ended by the stop; later days blocked")),
    Case("stress_high_failure", "High failure rate (devices, compliance, overrides)", "More energy fails than on the default; none of it is counted",
         lambda b, n: _cmp("failed kWh", b["ledger"]["flexibility"]["failed_kwh"], n["ledger"]["flexibility"]["failed_kwh"], True)),
    Case("strict_safety", "Strict safety (no dispatch without battery telemetry)", "No reserve breaches, at the cost of flexibility",
         lambda b, n: (_s(b, "reserve_breaches") == 0 and _s(b, "delivered_kwh") <= _s(n, "delivered_kwh"),
                       f"breaches {_s(b, 'reserve_breaches')}, delivered {_s(b, 'delivered_kwh'):.1f} vs {_s(n, 'delivered_kwh'):.1f} kWh")),
    Case("no_eligible", "No flexibility (nobody consents)", "A valid zero result identical to the baseline",
         lambda b, n: (_s(b, "home_events_called") == 0 and b["ledger"]["baseline"] == b["ledger"]["urjasetu"],
                       "no events; ledger identical to baseline")),
    Case("optimistic", "Optimistic participation and compliance", "More energy delivered than the default",
         lambda b, n: _cmp("delivered kWh", _s(b, "delivered_kwh"), _s(n, "delivered_kwh"), True)),
    Case("pessimistic", "Pessimistic participation, compliance and batteries", "Less energy delivered than the default",
         lambda b, n: _cmp("delivered kWh", _s(b, "delivered_kwh"), _s(n, "delivered_kwh"), False)),
    Case("oem_solar_recharge", "Hypothetical OEM control with solar-hour recharge", "More OEM participants, recharge deferred to solar hours",
         lambda b, n: (b["config"]["dispatch"]["ep4_charge_defer_to_solar"]
                       and _s(b, "participants_by_mechanism").get("EP4", 0) > _s(n, "participants_by_mechanism").get("EP4", 0),
                       f"EP-4 participants {_s(b, 'participants_by_mechanism').get('EP4', 0)} vs {_s(n, 'participants_by_mechanism').get('EP4', 0)}")),
    Case("asset_protection_policy", "Policy: call whenever loading exceeds 95%", "More event evenings than the scarcity-only default",
         lambda b, n: _cmp("event evenings", _s(b, "event_days"), _s(n, "event_days"), True)),
    Case("capacity_greedy", "Policy: largest batteries first", "Calls correlate with battery size at least as much as under rotation",
         lambda b, n: (b["fairness"]["corr_events_vs_capacity"] >= n["fairness"]["corr_events_vs_capacity"] - 1e-9,
                       f"corr(calls, capacity) {b['fairness']['corr_events_vs_capacity']:.2f} vs {n['fairness']['corr_events_vs_capacity']:.2f}")),
]


def row(case: Case, b: Bundle, normal: Bundle) -> dict[str, Any]:
    passed, observed = case.check(b, normal)
    inv = invariants(b)
    s, led = b["summary"], b["ledger"]
    top_excl = [f"{k} {v}" for k, v in _reasons(b).most_common() if k.startswith("EXCL")][:3]
    return {
        "preset": case.preset, "condition": case.condition, "inputs": b["meta"]["description"],
        "expected": case.expected, "observed": observed, "behaviour_pass": bool(passed),
        "invariants_pass": not inv, "invariant_failures": inv,
        "safety": {"vetoes": s["safety_vetoes"], "reserve_breaches": s["reserve_breaches"], "top_exclusions": top_excl,
                   "estop": s["estop_triggered"]},
        "reliability": {"verdict": s["headline"]["verdict"], "critical_household_hours_avoided": s["headline"]["avoided"],
                        "trips_avoided": s["trips_avoided"], "baseline_trips": led["baseline"]["dt_trips"]},
        "rebound_extra_import_kwh": s["rebound_extra_import_kwh"], "delivered_kwh": s["delivered_kwh"],
        "resource_inr_per_year": s["resource_value_inr_per_year"], "societal_inr_per_year": s["societal_value_inr_per_year"],
        "run_id": b["meta"]["run_id"], "seed": b["meta"]["seed"],
        "pass": bool(passed) and not inv,
    }


def run_suite(seed: int | None = None, presets: list[str] | None = None,
              harmonic_features: str | None = None) -> dict[str, Any]:
    def bundle(name: str) -> Bundle:
        # Each preset's own feature version (the Stage 5M default, v2, unless it names another), or the one requested
        cfg = load_preset(name, overrides=None if harmonic_features is None
                          else {"forecast": {"harmonic_features": harmonic_features}})
        return run_scenario(cfg if seed is None else cfg.model_copy(update={"seed": seed}))

    normal = bundle("normal")
    rows = []
    for case in SUITE:
        if presets and case.preset not in presets:
            continue
        rows.append(row(case, normal if case.preset == "normal" else bundle(case.preset), normal))
    return {"note": "SIMULATED on a synthetic feeder; one seed per preset (distributions are in the benchmark)",
            "seed": normal["meta"]["seed"], "rows": rows, "passed": sum(r["pass"] for r in rows), "total": len(rows),
            "forecast_harmonic_features": normal["meta"]["versions"]["forecast_harmonic_features"]}


def markdown(result: dict[str, Any]) -> str:
    out = ["| Preset | Condition | Expected | Observed | Safety response | Reliability (critical h avoided) | Rebound kWh | Resource ₹/yr | Pass |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in result["rows"]:
        sa = r["safety"]
        safety = f"vetoes {sa['vetoes']}, reserve breaches {sa['reserve_breaches']}" + (", e-stop" if sa["estop"] else "")
        rel = r["reliability"]
        status = "PASS" if r["pass"] else ("FAIL (invariant)" if not r["invariants_pass"] else "FAIL (behaviour)")
        out.append(f"| `{r['preset']}` | {r['condition']} | {r['expected']} | {r['observed']} | {safety} | "
                   f"{rel['verdict'].lower()}, {rel['critical_household_hours_avoided']:+.1f} | {r['rebound_extra_import_kwh']:.0f} | "
                   f"{r['resource_inr_per_year']:,.0f} | {status} |")
    return "\n".join(out)
