"""flex-4.0 operator watch-list report: the 13-step decision-support journey for one synthetic subdivision
(docs/phase4/09). SIMULATED.

- The world is synthetic and is not claimed to match the MSEDCL fleet.
- No utility data is read and nothing is integrated: no work order, switching command or field action is created.
- Demonstration and development seeds only. The calibration and holdout seeds are refused. A report is never a gate.

The report keeps two views apart:
- the **decision view** (steps 1-9) uses only what UrjaSetu and the engineer could know at 00:00 IST on day 90;
- the **simulated outcome** (steps 10-12) is hindsight from the synthetic truth, which no method saw.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
from dataclasses import asdict, replace
from typing import Any

import numpy as np

from . import SIMULATION_LABEL
from .actions import CORRECTIVE, apply_many, isolated_benefits, plan_records
from .config import (
    AREA_TYPES,
    BLOCKS_PER_DAY,
    DATA_VARIANTS,
    RHO_MED_CALIBRATED,
    ActionConfig,
    DataConfig,
    TruthConfig,
    UrjaConfig,
    WorldConfig,
)
from .data import observe
from .experiment import CRITICAL_CIH, versions4
from .metrics import ranking_metrics
from .protection import run_truth
from .ranking import (
    METHOD_LABELS,
    TRANSPARENT,
    Ranking,
    baseline_ranking,
    oracle_benefit_order,
    oracle_rankings,
    predicted_costs,
    urja_ranking,
    urja_visit_order,
)
from .seeds import DEMO_SEEDS, DEV_SEEDS, check_seeds4, purpose_of
from .world import World, build_world

REPORT_VERSION = "flex4-report-1"
NOT_ISSUED = ("NOT ISSUED: decision support only. Not integrated with any utility system. No work order, switching "
              "command or field action has been created.")
CONFIDENCE = ("Low", "Medium", "High")
METHOD_KIND = {**{m: "transparent" for m in TRANSPARENT}, "U": "urjasetu", "U-allhours": "ablation",
               "U-risk": "ablation", "O-stress": "oracle", "O-benefit": "oracle"}

# The five actions (docs/phase4/01 section 6). Costs are the registered central values (02 A6); (A) = assumption.
ACTION_CATALOGUE: list[dict[str, Any]] = [
    {"action": "watch", "label": "Watch: no corrective work",
     "prerequisites": "None. The field rule finds no corrective work: no circuit-phase at >= 90% of its MCCB setting "
                      "that rebalancing can fix, and the DT below 95% of its full-load current",
     "who": "Subdivision engineer (reviews the list)", "time": "None", "cost": "The visit only (Rs 2,500, A)",
     "electrical_change": "None", "failure": "A stressed DT is left alone if the visit reads an unrepresentative "
                                             "block"},
    {"action": "inspect", "label": "Inspect and measure (every visit)",
     "prerequisites": "A crew slot. The DT is reachable; the LT distribution box can be opened safely",
     "who": "Line staff under the section engineer", "time": "2 visits a day in rank order",
     "cost": "Rs 2,500 per visit (A)", "electrical_change": "None by itself: it measures every circuit-phase",
     "failure": "The measurement is one block of the peak period, with clamp error (+-2%)"},
    {"action": "rebalance", "label": "Phase / circuit rebalancing",
     "prerequisites": "A circuit-phase at >= 90% of its MCCB setting, and an even split of the DT's load would bring "
                      "every circuit-phase to <= 85% of the setting",
     "who": "Line staff under the section engineer (planned 1 h outage of the DT)", "time": "3-7 days (A)",
     "cost": "Rs 8,000 (A)", "electrical_change": "Moves customers between phases and circuits: shares move 70% of "
                                                 "the way to equal",
     "failure": "Does nothing for a DT that is overloaded on every phase; the planned outage costs customer-hours"},
    {"action": "tie", "label": "Load transfer over an existing LT tie",
     "prerequisites": "Rebalancing does not fix it, and the DT is at >= 95% of its full-load current (or a "
                      "circuit-phase is still at >= 90% of its setting when the DT is balanced). A neighbour with a "
                      "normally-open tie whose estimated peak plus the moved load stays <= 85% of its full-load "
                      "current and of the receiving MCCB setting; at least 10% of the circuit can move",
     "who": "Section engineer approves; line staff switch the tie (planned 1 h outage of the moved customers)",
     "time": "2-5 days (A)", "cost": "Rs 5,000 (A)",
     "electrical_change": "Moves part of the donor's most loaded circuit to the receiver's least loaded circuit",
     "failure": "The receiver check uses the engineer's imperfect data and can be wrong: receiver harm is counted"},
    {"action": "link", "label": "Load transfer over a new LT link",
     "prerequisites": "As the tie, where no tie exists; the link is 0.10-0.40 km",
     "who": "Subdivision engineer approves; a contractor builds the link (planned 2 h outage)",
     "time": "14-28 days (A)", "cost": "Cost Data 2024-25 item 1401: Rs 3.332 lakh/km x length + Rs 10,000 (A)",
     "electrical_change": "As the tie, after the link is built", "failure": "The lead time can push the benefit "
                                                                           "out of the 30-day horizon"},
    {"action": "augment", "label": "Augmentation (proposed only)",
     "prerequisites": "DT at >= 95% of its full-load current and no neighbour passes the headroom check",
     "who": "Division / circle approval; capital works",
     "time": "60-180 days (A): never inside the horizon", "cost": "Cost Data 2024-25 items 1301 / 1302 / 1203",
     "electrical_change": "None in the horizon: it is a proposal, counted as capital and never as a benefit",
     "failure": "Capital the challenge asks to avoid; reported as the augmentation-reliance share"},
]

METRIC_DEFINITIONS = {
    "gap_cih": "Customer-interruption hours from local MCCB trips and fuse operations inside W_ext (the gap window "
               "plus 3 h after each rostered restoration of the DT's feeder); rostered blocks excluded (02 A7)",
    "avoided_gap_cih": "No-action gap CIH minus the method's gap CIH, summed over the subdivision (positive = better)",
    "avoided_all_cih": "The same over all hours, with planned-works customer-hours added to the method's side",
    "p_at_k": "Share of the top-K DTs that have a gap-window protection event in the 30-day horizon (no action)",
    "missed_critical": "Critical DTs (no-action gap CIH >= 88) outside the top K",
    "harmed_dts": "DTs with more unplanned CIH than with no action",
    "receiver_harm": "Executed transfers whose receiving DT gains a protection operation",
    "p_event": "UrjaSetu's P(gap-window protection event in 30 days): the share of the twin's replays with one",
}


def _r(x: float, nd: int = 3) -> float:
    return round(float(x), nd)


def check_report_seed(seed: int) -> str:
    """Only demonstration and development seeds may be reported; the calibration and holdout seeds are refused."""
    purpose = purpose_of(seed)
    if purpose not in ("demo", "dev"):
        raise ValueError(f"seed {seed} is reserved ({purpose or 'outside every registered range'}); reports use the "
                         f"demonstration seeds {DEMO_SEEDS[0]}-{DEMO_SEEDS[-1]} or the development seeds "
                         f"{DEV_SEEDS[0]}-{DEV_SEEDS[-1]}")
    check_seeds4([seed], purpose)
    return purpose


def _rho() -> float:
    if RHO_MED_CALIBRATED is None:
        raise RuntimeError("rho_med is not calibrated (docs/phase4/02 A2.4)")
    return float(RHO_MED_CALIBRATED)


def run_id_of(inputs: dict[str, Any], fingerprint: str) -> str:
    blob = json.dumps({"inputs": inputs, "code": fingerprint, "report": REPORT_VERSION}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def _gap_context(world: World, obs: Any) -> dict[str, Any]:
    """System and feeder context from the history only (days 62-89), plus the registered roster."""
    t0 = obs.roster_hist.shape[1]
    lo = t0 - 28 * BLOCKS_PER_DAY
    gap = obs.gap_hist[lo:t0].reshape(28, BLOCKS_PER_DAY)
    deficit = world.ctx.deficit[world.cfg.history_days - 28: world.cfg.history_days]
    curtail = world.ctx.curtail[world.cfg.history_days - 28: world.cfg.history_days]
    by_hour = gap.reshape(28, 24, 4).any(axis=2).mean(axis=0)
    feeders = []
    for f in range(obs.roster_hist.shape[0]):
        sh = obs.roster_hist[f, lo:t0].astype(np.int8)
        starts = int(((sh[1:] == 1) & (sh[:-1] == 0)).sum() + sh[0])
        ends = int(((sh[:-1] == 1) & (sh[1:] == 0)).sum())
        feeders.append({"feeder": f"SYN-F{f + 1}", "exempt": f == world.exempt_feeder,
                        "shed_events_28d": starts, "shed_hours_28d": _r(sh.sum() / 4, 1),
                        "restorations_28d": ends,
                        "w_ext_hours_28d": _r(obs.wext_hist[f, lo:t0].sum() / 4, 1)})
    return {
        "window": "days 62-89 (the 28 days before the decision); history only",
        "gap_days_28d": int(gap.any(axis=1).sum()), "gap_hours_28d": _r(gap.sum() / 4, 1),
        "mean_gap_hours_per_day": _r(gap.sum() / 4 / 28, 2),
        "share_of_days_with_gap_by_hour": [_r(v, 3) for v in by_hour],
        "peak_deficit_share_of_demand": _r(float(deficit.max()), 3),
        "curtailment_days_28d": int((curtail > 1e-12).any(axis=1).sum()),
        "roster": {"exempt_feeder": f"SYN-F{world.exempt_feeder + 1}",
                   "order": [f"SYN-F{f + 1}" for f in world.roster_order],
                   "rule": "At each SLDC curtailment event the next n feeders in a fixed cyclic order are shed for the "
                           "whole event, n = max(1, round(5 x the event's peak shed fraction)). Synthetic; not MSEDCL "
                           "policy (02 A2.3)"},
        "feeders": feeders,
        "caveat": "A system-level renewable gap does not mean that a given DT is overloaded. It reaches a DT only "
                  "through its feeder's rostered shedding and restoration surge, and through the DT's own evening "
                  "peak coinciding with the gap window.",
    }


def _population(world: World, obs: Any, um: Any, variant: str) -> dict[str, Any]:
    vs28 = obs.valid_share(28)
    rows = []
    for i in range(world.n):
        rows.append({"id": world.ids[i], "feeder": f"SYN-F{int(world.feeder[i]) + 1}",
                     "area": AREA_TYPES[int(world.area[i])], "kva": int(world.kva[i]), "circuits": int(world.n_circ[i]),
                     "customers": int(world.customers[i]), "metered": bool(obs.metered[i]),
                     "valid_share_28d": _r(vs28[i], 3), "reading_age_days": int(obs.read_age_days[i]),
                     "confidence": CONFIDENCE[int(um.confidence[i])]})
    feeders = []
    for f in range(int(world.feeder.max()) + 1):
        sel = world.feeder == f
        areas = [AREA_TYPES[int(a)] for a in world.area[sel]]
        feeders.append({"feeder": f"SYN-F{f + 1}", "dts": int(sel.sum()),
                        "dominant_area": max(set(areas), key=areas.count), "metered": int(obs.metered[sel].sum()),
                        "mean_valid_share_28d": _r(float(vs28[sel].mean()), 3),
                        "exempt": f == world.exempt_feeder})
    _model, share, lag = DATA_VARIANTS[variant]
    return {"dts": world.n, "feeders": feeders, "rows": rows,
            "completeness": {"data_variant": variant, "metered_share": _r(float(obs.metered.mean()), 3),
                             "registered_missing_share": share, "lag_days": lag,
                             "mean_valid_share_28d_metered": _r(float(vs28[obs.metered].mean()), 3)
                             if obs.metered.any() else 0.0,
                             "readings_older_than_90d": int((obs.read_age_days > 90).sum()),
                             "confidence_counts": {c: int((um.confidence == i).sum())
                                                   for i, c in enumerate(CONFIDENCE)}}}


def _card(i: int, rank: int, world: World, obs: Any, um: Any, acfg: ActionConfig) -> dict[str, Any]:
    d = um.decisions[i]
    snap = um.est_snap[i]
    setv, ifl = float(world.mccb_set[i]), float(world.i_fl[i])
    cp_peak = float(snap.max())
    lead = {"rebalance": acfg.lead_rebalance, "tie": acfg.lead_tie, "link": acfg.lead_link,
            "augment": acfg.lead_aug}.get(d.kind)
    cost = float(predicted_costs([d], acfg)[0])
    return {
        "rank": rank + 1, "id": world.ids[i], "feeder": f"SYN-F{int(world.feeder[i]) + 1}",
        "area": AREA_TYPES[int(world.area[i])], "kva": int(world.kva[i]),
        "archetype": (f"Urban LT distribution box (MMC:MSC/DB/01/2018): {int(world.n_circ[i])} outgoing circuits, "
                      f"single-pole MCCB {setv:.0f} A per circuit-phase, incoming gG fuse {float(world.fuse_in[i]):.0f} "
                      f"A, full-load current {ifl:.0f} A per phase"),
        "customers": int(world.customers[i]),
        "horizon": "30 days: days 90-119 from 00:00 IST on day 90",
        "p_event": _r(um.p_event[i]), "p_any": _r(um.p_any[i]), "consequence_gap_cih": _r(um.consequence[i], 1),
        "loading": {"phase_p95_of_full_load": _r(float(um.est_phase_p95[i].max()) / ifl),
                    "peak_period_phase_of_full_load": _r(float(snap.sum(axis=1).max()) / ifl),
                    "circuit_phase_peak_of_mccb": _r(cp_peak / setv),
                    "mccb_headroom_a": _r(setv - cp_peak, 1),
                    "full_load_headroom_a": _r(ifl - float(snap.sum(axis=1).max()), 1)},
        "gap_exposure": _r(um.gap_exposure[i]), "restorations_30d": int(um.restorations_30d[i]),
        "data": {"confidence": CONFIDENCE[int(um.confidence[i])], "metered": bool(obs.metered[i]),
                 "valid_share": _r(um.valid_share[i]), "lag_days": int(obs.lag_days),
                 "reading_age_days": int(obs.read_age_days[i]),
                 "recorded_complaints_90d": int(obs.complaint_count[i])},
        "reasons": list(um.reasons[i]),
        "recommended": {"action": d.kind, "note": d.note,
                        "receiver": world.ids[d.receiver] if d.receiver >= 0 else None,
                        "share_moved": _r(d.share), "link_km": _r(d.length_km, 2),
                        "estimated_cost": _r(cost, 0), "capex_proposed": _r(d.capex, 0),
                        "lead_days": list(lead) if lead else None,
                        "expected_avoided_gap_cih": _r(um.avoided_hat[i], 1),
                        "feasibility": ("feasible on the estimate; the field rule decides on the visit's measurement"
                                        if d.kind in CORRECTIVE else
                                        "capital proposal only: never completes inside the horizon"
                                        if d.kind == "augment" else "no corrective work expected")},
        "status": NOT_ISSUED,
    }


def _plan_rows(world: World, um: Any, plan: np.ndarray, acfg: ActionConfig) -> list[dict[str, Any]]:
    costs = predicted_costs(um.decisions, acfg)
    rows, spent = [], 0.0
    for r, i in enumerate(plan[: acfg.k]):
        d = um.decisions[int(i)]
        c = float(costs[int(i)])
        fits = d.kind in CORRECTIVE and spent + c <= acfg.budget + 1e-9
        if fits:
            spent += c
        rows.append({"visit": r + 1, "day": world.cfg.history_days + r // acfg.visits_per_day, "id": world.ids[int(i)],
                     "predicted_action": d.kind, "predicted_cost": _r(c, 0), "within_budget": bool(fits),
                     "cumulative_predicted_spend": _r(spent, 0),
                     "expected_avoided_gap_cih": _r(um.avoided_hat[int(i)], 1)})
    return rows


def watchlist_report(seed: int, k: int = 12, budget: float = 300_000.0, data_variant: str = "D0",
                     ucfg: UrjaConfig | None = None) -> dict[str, Any]:
    """Every section of the operator journey for one synthetic subdivision (SIMULATED)."""
    purpose = check_report_seed(seed)
    if data_variant not in DATA_VARIANTS:
        raise ValueError(f"data_variant must be one of {sorted(DATA_VARIANTS)}")
    if not 1 <= k <= 40:
        raise ValueError("k must be 1-40")
    if not 0.0 <= budget <= 2_000_000.0:
        raise ValueError("budget must be 0 - 20 lakh rupees")
    ucfg = ucfg or UrjaConfig()
    rho = _rho()
    wcfg, tcfg, dcfg = WorldConfig(rho_med=rho), TruthConfig(), DataConfig(data_variant)
    acfg = replace(ActionConfig(), k=k, budget=float(budget))
    versions = versions4()
    inputs = {"seed": seed, "k": k, "budget": float(budget), "data_variant": data_variant, "rho_med": rho,
              "world": wcfg.digest(), "truth": tcfg.digest(), "data": dcfg.digest(), "urja": ucfg.digest()}
    run_id = run_id_of(inputs, versions["code_fingerprint"])

    world = build_world(seed, wcfg)
    truth = run_truth(world, tcfg)
    obs = observe(world, truth, dcfg)
    ranks: dict[str, Ranking] = {m: baseline_ranking(m, world, obs) for m in TRANSPARENT}
    ranks["U"], um = urja_ranking(world, obs, ucfg, acfg)
    ranks["U-allhours"], uam = urja_ranking(world, obs, replace(ucfg, allhours=True), acfg, name="U-allhours")
    ranks["U-risk"] = Ranking("U-risk", ranks["U"].risk_order, ranks["U"].risk_order, ranks["U"].score)
    base = truth.horizon
    benefit, o_dec = isolated_benefits(world, truth, obs, acfg)
    ranks["O-stress"], ranks["O-benefit"] = oracle_rankings(base.cih_gap, base.cih_all, benefit, o_dec, acfg)
    plans: dict[str, np.ndarray] = {}
    for m, rk in ranks.items():
        if m == "U":
            plans[m] = urja_visit_order(um, acfg)
        elif m == "U-allhours":
            plans[m] = urja_visit_order(uam, acfg, allhours=True)
        elif m == "O-benefit":
            plans[m] = oracle_benefit_order(benefit, o_dec, ranks["O-stress"].risk_order, base.cih_gap, acfg)
        else:
            plans[m] = rk.visit_order
    names = list(plans)
    recs = {m: plan_records(world, obs, plans[m], acfg) for m in names}
    outs = dict(zip(names, apply_many(world, truth, [recs[m] for m in names], acfg), strict=True))

    y, gain = base.y_gap, base.cih_gap
    crit = gain >= CRITICAL_CIH
    top_u = ranks["U"].risk_order[:k]
    comparison = []
    for m in names:
        rm = ranking_metrics(ranks[m].risk_order, y, gain, crit, k)
        s = outs[m].summary(base)
        comparison.append({"method": m, "label": METHOD_LABELS[m], "kind": METHOD_KIND[m],
                           "p_at_k": _r(rm["p_at_k"]), "recall_at_k": _r(rm["r_at_k"]),
                           "missed_critical": int(rm["missed_critical"]),
                           "false_alerts": int((~y[ranks[m].risk_order[:k]]).sum()),
                           "avoided_gap_cih": _r(s["avoided_gap_cih"], 1),
                           "avoided_all_cih": _r(s["avoided_all_cih"], 1),
                           "spend_visits": _r(s["spend_visits"], 0), "spend_corrective": _r(s["spend_corrective"], 0),
                           "deferred": int(s["deferred"]), "capex_proposed": _r(s["capex_proposed"], 0),
                           "harmed_dts": int(s["harmed_dts"]), "receiver_harm": int(s["receiver_harm"]),
                           "transfers_executed": int(s["transfers_executed"]), "mix": s["mix"]})
    u_out = outs["U"]
    visited = [int(i) for i in plans["U"][:k]]
    per_dt = [{"id": world.ids[i], "no_action_gap_cih": _r(base.cih_gap[i], 1),
               "with_plan_gap_cih": _r(u_out.cih_gap[i], 1), "no_action_events": int(base.n_events[i]),
               "with_plan_events": int(u_out.n_events[i]), "no_action_hours_over_100pc": _r(base.over100_h[i], 2),
               "with_plan_hours_over_100pc": _r(u_out.over100_h[i], 2)}
              for i in sorted(set(visited) | {int(j) for j in u_out.affected})]
    rank_u = {int(i): r + 1 for r, i in enumerate(ranks["U"].risk_order)}
    false_pos = [{"id": world.ids[int(i)], "rank": rank_u[int(i)], "p_event": _r(um.p_event[int(i)]),
                  "confidence": CONFIDENCE[int(um.confidence[int(i)])], "reasons": um.reasons[int(i)][:3]}
                 for i in top_u if not y[int(i)]]
    in_top = {int(i) for i in top_u}
    missed = [{"id": world.ids[int(i)], "rank": rank_u[int(i)], "no_action_gap_cih": _r(gain[int(i)], 1),
               "p_event": _r(um.p_event[int(i)]), "metered": bool(obs.metered[int(i)]),
               "confidence": CONFIDENCE[int(um.confidence[int(i)])],
               "recorded_complaints_90d": int(obs.complaint_count[int(i)])}
              for i in np.flatnonzero(crit) if int(i) not in in_top]
    git = _git()
    return {
        "label": SIMULATION_LABEL,
        "simulated": True,
        "status": NOT_ISSUED,
        "provenance": {"run_id": run_id, "report_version": REPORT_VERSION, "seed": seed, "seed_purpose": purpose,
                       "inputs": inputs, "versions": versions, "git_commit": git.get("git_commit"),
                       "git_dirty": git.get("git_dirty"),
                       "computed_at_utc": _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "time_zone": "IST (UTC+05:30)", "interval": "15 min",
                       "protection_archetype": "urban LT distribution box, MMC:MSC/DB/01/2018; clause 7.2 MCCB band; "
                                               "IS 13703 gG fuse",
                       "ranking_action_version": versions["engine"], "budget": float(budget), "k": k,
                       "metric_definitions": METRIC_DEFINITIONS,
                       "configs": {"world": asdict(wcfg), "truth": asdict(tcfg), "data": asdict(dcfg),
                                   "action": _action_dict(acfg), "urja": asdict(ucfg)}},
        "step1_area": {"subdivision": f"SYN-SUBDIV-{seed}", "seed": seed, "purpose": purpose,
                       "feeders": int(world.feeder.max()) + 1, "dts": world.n,
                       "decision_time": "00:00 IST on day 90", "horizon_days": world.cfg.horizon_days,
                       "note": "A synthetic urban subdivision (02 A2). Not a real place, feeder or asset."},
        "step2_gap_context": _gap_context(world, obs),
        "step3_population": _population(world, obs, um, data_variant),
        "step4_watchlist": [_card(int(i), r, world, obs, um, acfg) for r, i in enumerate(top_u)],
        "step7_actions": ACTION_CATALOGUE,
        "step8_budget": {"k": k, "budget": float(budget), "visit_cost": acfg.costs.visit,
                         "rule": "Visit first the DTs with the largest expected avoided gap CIH whose predicted "
                                 "corrective cost fits the remaining budget; fill the remaining visits in risk order. "
                                 "The field rule decides the actual action on the visit's own measurement.",
                         "plan": _plan_rows(world, um, plans["U"], acfg)},
        "step9_comparison": comparison,
        "outcome_label": "SIMULATED OUTCOME: hindsight from the synthetic truth, which no method saw",
        "step10_simulation": {"records": [r.to_dict(world) for r in recs["U"]], "per_dt": per_dt},
        "step11_outcomes": {"no_action": {"gap_cih": _r(base.cih_gap.sum(), 1), "all_cih": _r(base.cih_all.sum(), 1),
                                          "events": int(base.n_events.sum()),
                                          "unserved_kwh": _r(base.unserved_kwh.sum(), 1),
                                          "dts_with_gap_event": int(y.sum()), "critical_dts": int(crit.sum())},
                            "urjasetu": u_out.summary(base)},
        "step12_adverse": {"false_alerts": false_pos, "missed_critical": missed,
                           "harmed_dts": [world.ids[int(i)] for i in u_out.harmed],
                           "receivers_with_more_operations": [world.ids[int(i)] for i in u_out.receiver_harm],
                           "note": "The registered holdout result decides the claim, not this one subdivision "
                                   "(docs/phase4/06)."},
    }


def _action_dict(acfg: ActionConfig) -> dict[str, Any]:
    d = asdict(acfg)
    return json.loads(json.dumps(d, default=str))


def _git() -> dict[str, Any]:
    try:
        from ..lab.provenance import git_record

        rec: dict[str, Any] = git_record()
        return rec
    except Exception:  # pragma: no cover - provenance is best effort outside a checkout
        return {"git_commit": None, "git_dirty": None}
