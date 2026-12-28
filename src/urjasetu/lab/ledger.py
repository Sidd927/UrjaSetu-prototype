"""Paired reliability ledger: baseline vs UrjaSetu on identical exogenous conditions (FR-REL-01).

Sign convention: "avoided" = baseline - urjasetu (positive is better for UrjaSetu).
Accounting boundary: the feeder (all DTs, all homes). Energy units kWh, power kW, 15-min blocks.

No double counting: "delivered" is grid import displaced during events (battery-served backed load
while mains was available). Reliability quantities are unserved demand (a different quantity).
Rebound is reported as its own line; it is already inside the paired net-import comparison and is
not subtracted a second time.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np

from .config import DT_H, ScenarioConfig
from .engine import CAUSE_SHED, CAUSE_TRIP, RunResult
from .synth import World

FAILURE_CODES = ("COMMAND_NOT_DELIVERED", "NO_RESPONSE", "DEVICE_FAILED", "OUTAGE_AT_START")
SAFETY_CANCEL_CODES = ("CANCELLED_PRESTART",)
CURTAIL_CODES = ("OUTAGE_SUPERSEDED", "OPT_OUT", "RESERVE_REACHED", "ESTOP")


def _reliability(cfg: ScenarioConfig, world: World, r: RunResult) -> dict[str, float]:
    rating = world.dt_rating_kw(cfg)
    a = r.home
    over = np.maximum(r.dt_prospective_kw - rating, 0.0) * (r.dt_cause == 0)
    return {
        "unserved_kwh": float(a["unserved_kwh"].sum()),
        "critical_unserved_kwh": float(a["critical_unserved_kwh"].sum()),
        "critical_interruption_household_hours": float(a["critical_interrupt_blocks"].sum() * DT_H),
        "dt_trips": len(r.trips),
        "shed_dt_hours": float((r.dt_cause == CAUSE_SHED).sum() * DT_H),
        "trip_outage_dt_hours": float((r.dt_cause == CAUSE_TRIP).sum() * DT_H),
        "dt_overload_kwh_above_rating": float(over.sum() * DT_H),
        "dt_overload_hours": float(((r.dt_prospective_kw > rating) & (r.dt_cause == 0)).sum() * DT_H),
        "feeder_peak_kw": float(r.dt_load_kw.sum(axis=1).max()),
        "event_caused_unserved_kwh": float(a["event_caused_unserved_kwh"].sum()),
        "reserve_breaches": int(a["reserve_breaches"].sum()),
        "grid_import_kwh": float(a["import_kwh"].sum()),
    }


def build_ledger(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult) -> dict[str, Any]:
    pop = world.pop
    rb, ru = _reliability(cfg, world, base), _reliability(cfg, world, urja)
    avoided = {k: (rb[k] - ru[k]) for k in rb if k not in ("reserve_breaches", "event_caused_unserved_kwh")}

    # --- flexibility funnel
    requested = expected = 0.0
    for p in urja.plans:
        for hp in p.selected:
            hrs = (hp.end_block - hp.start_block) * DT_H
            requested += hp.planned_kw * hrs
            expected += hp.expected_kw * hrs
    by_reason: Counter[str] = Counter()
    lost_by_reason: dict[str, float] = {}
    delivered = 0.0
    for o in urja.outcomes:
        req = o["planned_kw"] * (o["planned_end_t"] - o["start_t"]) * DT_H
        by_reason[o["end_reason"]] += 1
        delivered += o["delivered_kwh"]
        lost_by_reason[o["end_reason"]] = lost_by_reason.get(o["end_reason"], 0.0) + max(req - o["delivered_kwh"], 0.0)
    failed = sum(lost_by_reason.get(c, 0.0) for c in FAILURE_CODES)
    curtailed = sum(lost_by_reason.get(c, 0.0) for c in CURTAIL_CODES)
    cancelled = sum(lost_by_reason.get(c, 0.0) for c in SAFETY_CANCEL_CODES)

    # --- paired import comparison (only blocks where a DT is energised in both runs)
    both = (base.dt_cause == 0) & (urja.dt_cause == 0)
    diff = np.where(both, urja.dt_load_kw - base.dt_load_kw, 0.0)  # kW, + = more import with UrjaSetu
    ev_blocks = urja.dt_delivered_kwh > 1e-9
    reduction_kwh = float(-np.minimum(diff, 0.0)[ev_blocks].sum() * DT_H)
    rebound_kwh = float(np.maximum(diff, 0.0)[~ev_blocks].sum() * DT_H)
    rebound_peak_kw = float(np.maximum(diff, 0.0).sum(axis=1).max(initial=0.0))
    recharge_needed = float(sum(o["discharge_dc_kwh"] for o in urja.outcomes)
                            / max(float(np.mean(pop.eta_chg[pop.has_inverter])), 1e-9)) if urja.outcomes else 0.0
    net_import_change = float(diff.sum() * DT_H)

    # --- who bears the risk / who benefits (critical unserved by group)
    groups = {
        "participants": pop.participant,
        "inverter_non_participants": pop.has_inverter & ~pop.participant,
        "no_inverter_homes": ~pop.has_inverter,
    }
    by_group = {}
    for name, m in groups.items():
        cb, cu = float(base.home["critical_unserved_kwh"][m].sum()), float(urja.home["critical_unserved_kwh"][m].sum())
        by_group[name] = {"homes": int(m.sum()), "critical_unserved_kwh_baseline": cb, "critical_unserved_kwh_urjasetu": cu,
                          "critical_unserved_avoided_kwh": cb - cu,
                          "unserved_avoided_kwh": float(base.home["unserved_kwh"][m].sum() - urja.home["unserved_kwh"][m].sum())}
    harm = pop.participant & (urja.home["critical_unserved_kwh"] > base.home["critical_unserved_kwh"] + 1e-6)
    harm_kwh = float((urja.home["critical_unserved_kwh"] - base.home["critical_unserved_kwh"])[harm].sum())

    headline_value = avoided["critical_interruption_household_hours"]
    verdict = ("NET BENEFIT" if headline_value > 0.25 else "NET HARM" if headline_value < -0.25 else "NO MATERIAL CHANGE")
    return {
        "definition": {
            "headline_metric": "critical_interruption_household_hours avoided",
            "unit": "household-hours (15-min blocks in which a home's essential load was not served, x 0.25 h)",
            "baseline": "Same scenario, same seed, same weather/outages/behaviour draws, with UrjaSetu dispatch disabled",
            "sign": "avoided = baseline - urjasetu; positive favours UrjaSetu",
            "boundary": "Whole feeder: all DTs and all homes, including homes without inverters",
            "provenance": "SIMULATED (synthetic feeder); not a field measurement",
        },
        "verdict": verdict,
        "baseline": rb, "urjasetu": ru, "avoided": avoided,
        "flexibility": {
            "events_planned_days": sum(1 for p in urja.plans if p.status == "EVENT" and p.selected),
            "home_events_called": len(urja.outcomes),
            "requested_kwh": requested, "expected_kwh": expected, "delivered_kwh": delivered,
            "failed_kwh": failed, "curtailed_kwh": curtailed, "safety_cancelled_kwh": cancelled,
            "delivery_ratio": delivered / requested if requested > 0 else 0.0,
            "outcomes_by_reason": dict(by_reason),
            "lost_kwh_by_reason": {k: round(v, 4) for k, v in lost_by_reason.items()},
            "paired_import_reduction_during_events_kwh": reduction_kwh,
            "rebound_extra_import_kwh": rebound_kwh,
            "rebound_peak_kw": rebound_peak_kw,
            "recharge_energy_required_kwh": recharge_needed,
            "net_import_change_kwh": net_import_change,
            "note": "net_import_change > 0 means UrjaSetu increased total purchased energy (conversion losses, and fewer outages mean more demand is served)",
        },
        "risk": {
            "reserve_breaches": ru["reserve_breaches"],
            "event_caused_unserved_kwh": ru["event_caused_unserved_kwh"],
            "participants_with_more_critical_unserved": int(harm.sum()),
            "participant_added_critical_unserved_kwh": harm_kwh,
            "safety_vetoes": sum(len(p.vetoes) for p in urja.plans),
        },
        "by_group": by_group,
    }
