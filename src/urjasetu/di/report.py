"""The operator workbench report (docs/phase5/08): one world, one week, every element the mission's §14 asks for.

HONESTY NOTES
- SYNTHETIC: a demonstration (or development) world only; never a gate and never ESMI or utility data.
- Every list entry is a PROPOSED inspection. Nothing is issued, simulated as completed, authorised or done in the
  field; the status block says so on every report.
- The outcome columns are retrospective (the week after as_of). An operator would not see them at decision time;
  they are shown so the list can be judged against what happened.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

import numpy as np

from . import ACTION_STATUS, SYNTHETIC_LABEL
from .config import EXCLUSION_CODES, LATENCY_DAYS, SUGGESTED_INSPECTION, SYN_EVAL
from .evaluate import SYN_SPLIT, evaluate_dataset, list_size, population
from .experiment import versions5, world_dataset
from .methods import METHOD_LABELS
from .seeds import DEMO_SEEDS, DEV_SEEDS, purpose_of, world_type

METRIC_DEFINITIONS = {
    "p_at_k": "Precision at the budget: true positives / picks with a known label (pooled over weeks)",
    "recall": "True positives / positives with a known label in the population",
    "false_alerts_per_100": "(Picks with a known label - true positives) per 100 population location-weeks",
    "severe_recall": "Severe positives picked / severe positives (an evening interruption week with >= 120 minutes "
                     "of evening no-supply)",
    "lead_h": "Hours from as_of (Monday 00:00) to the first evening interruption of a true positive",
    "earliness_weeks": "Consecutive earlier weeks the location was already on the same list",
    "bss": "Brier skill score against the training prevalence",
    "visits_per_finding": "Inspection visits per location that had an evening interruption the next week (1 / P@K)",
}
COMPARE = ("R", "Hrec", "H84", "Hall28", "H-LR", "H*", "Vrule", "V-LR", "M", "MG", "system", "Oracle")


def check_report_seed(seed: int) -> None:
    if seed not in DEMO_SEEDS and seed not in DEV_SEEDS:
        why = purpose_of(seed)
        raise ValueError(f"seed {seed} is not a demonstration or development seed"
                         + (f" (it is registered for {why}; calibration and holdout seeds are never served)"
                            if why else ""))


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def workbench_report(seed: int, week: int | None = None) -> dict[str, Any]:
    check_report_seed(seed)
    week = SYN_EVAL[len(SYN_EVAL) // 2] if week is None else int(week)
    if week not in SYN_EVAL:
        raise ValueError(f"week must be an evaluation week {SYN_EVAL[0]}-{SYN_EVAL[-1]}")
    t0 = time.time()
    ds = world_dataset(seed)
    res = evaluate_dataset(ds, SYN_SPLIT, keep_detail=True)
    det = res.pop("_detail")
    ctx, wk = det["ctx"], det["weeks"][week]
    p, i = ctx.panel, wk["i"]
    X = {f: p.X[f][i] for f in p.X}
    y, sev, lead = p.y[i], p.severe[i], p.lead_h[i]
    hs = det["hstar"]["new"][0]
    h_order = wk["orders"][f"{hs}|new"]
    h_rank = {int(loc): r + 1 for r, loc in enumerate(h_order)}
    m_order = wk["orders"]["M|new"]
    m_rank = {int(loc): r + 1 for r, loc in enumerate(m_order)}
    lo_b, hi_b = wk["band"]
    k_new = wk["k_new"]
    sys_list = [int(x) for x in wk["sys_order"][:k_new]]

    def outcome(loc: int) -> dict[str, Any]:
        known = bool(np.isfinite(y[loc]))
        return {"label_known": known, "evening_interruption": bool(y[loc] == 1) if known else None,
                "severe": bool(sev[loc] == 1) if known and np.isfinite(sev[loc]) else None,
                "first_event_hours_after_as_of": _r(lead[loc], 1)}

    def card(loc: int, rank: int) -> dict[str, Any]:
        downgraded = bool(wk["wide"][loc]) or bool(wk["oor"][loc]) or wk["calibration_degraded"]
        return {"rank": rank, "location": ds.keys[loc], "area": str(ds.attrs["area"][loc]),
                "region": str(ds.attrs["region"][loc]),
                "p_event_next_week": _r(wk["p_m"][loc]),
                "band_p10_p90": None if not np.isfinite(lo_b[loc]) else [_r(lo_b[loc]), _r(hi_b[loc])],
                "flags": [f for f, on in (("WIDE_BAND", bool(wk["wide"][loc])), ("OUT_OF_RANGE", bool(wk["oor"][loc])),
                                          ("CALIBRATION_DEGRADED", wk["calibration_degraded"]),
                                          ("DEFER_TO_HISTORY", wk["defer"])) if on],
                "confidence": "downgraded" if downgraded else "normal",
                "reason_codes": wk["reasons"].get(loc, []),
                "history_known_at_as_of": {"evening_rate_84d_per_week": _r(X["h_ev84"][loc], 3),
                                           "allhours_rate_28d_per_week": _r(X["h_all28"][loc], 3),
                                           "days_since_last_evening_interruption": int(X["h_rec"][loc])},
                "trend": {"low_voltage_share_7d": _r(X["v_low7"][loc], 4),
                          "low_voltage_share_change": _r(X["v_low_d"][loc], 4),
                          "evening_voltage_change_v": _r(X["v_drop"][loc], 2),
                          "brief_interruptions_7d_per_week": _r(X["v_brief7"][loc], 2),
                          "brief_change_per_week": _r(X["v_brief_d"][loc], 2)},
                "data_quality": {"observed_days_share_7d": _r(X["cov7"][loc], 3),
                                 "days_since_last_reading": int(X["stale_days"][loc]),
                                 "evening_coverage_84d": _r(X["ev_cov84"][loc], 3)},
                "h_star_rank": h_rank.get(loc), "m_rank": m_rank.get(loc),
                "suggested_inspection": SUGGESTED_INSPECTION, "status": ACTION_STATUS["recommendation"],
                "retrospective_outcome": outcome(loc)}

    cards = [card(loc, r + 1) for r, loc in enumerate(sys_list)]
    h_cards = [{"rank": r + 1, "location": ds.keys[int(loc)], "on_system_list": int(loc) in set(sys_list),
                "retrospective_outcome": outcome(int(loc))} for r, loc in enumerate(h_order[:k_new])]
    q = population(p, i, "new")
    pos_q = q & (y == 1)
    picked = np.zeros(ds.n_loc, bool)
    picked[sys_list] = True
    this_week = {"picks": len(sys_list), "true_positives": int((picked & (y == 1)).sum()),
                 "false_alerts": int((picked & (y == 0)).sum()), "unknown_outcome": int((picked & np.isnan(y)).sum()),
                 "misses_in_quiet_set": int((pos_q & ~picked).sum()), "quiet_positives": int(pos_q.sum())}
    excluded = {c: int(p.codes[c][i].sum()) for c in EXCLUSION_CODES}
    ex_examples = []
    for c in EXCLUSION_CODES:
        locs = np.flatnonzero(p.codes[c][i])[:2]
        ex_examples += [{"location": ds.keys[int(x)], "code": c} for x in locs]
    comparison = []
    labels = {**METHOD_LABELS, "system": "UrjaSetu policy: M, or H* when deferred",
              "H*": f"Event history comparator: {hs}, the best history rule on the inner validation weeks"}
    for m in COMPARE:
        src = res["system"]["new"] if m == "system" else res["methods"][m]["new"] if m in res["methods"] else None
        if src is None:
            continue
        comparison.append({"method": m, "label": labels.get(m, m),
                           "kind": ("comparator (event history)" if m in ("Hrec", "H84", "Hall28", "H-LR", "H*")
                                    else "no-skill control" if m == "R" else "upper bound (method check)"
                                    if m == "Oracle" else "UrjaSetu" if m in ("M", "MG", "system") else "baseline"),
                           "p_at_k": src["p_at_k"], "recall": src["recall"],
                           "false_alerts_per_100": src["false_alerts_per_100"], "severe_recall": src["severe_recall"],
                           "lead_h": src["lead_h"], "earliness_weeks": src["earliness_weeks"],
                           "visits_per_finding": src["visits_per_finding"], "bss": src.get("bss")})
    versions = versions5()
    run_id = uuid.uuid4().hex[:12]
    return {
        "label": SYNTHETIC_LABEL, "evidence_class": "SYNTHETIC", "status": ACTION_STATUS,
        "provenance": {"run_id": run_id, **versions, "seed": seed, "world_type": world_type(seed),
                       "dataset": f"SYN-{seed}", "unit": "synthetic monitored premise (not a DT, feeder or real "
                                                         "customer)",
                       "horizon": "the week after as_of: Monday 00:00 to Sunday 24:00",
                       "as_of": f"SYN-day-{7 * week} (Monday 00:00)", "latest_usable_day": f"SYN-day-{int(p.D[i])}",
                       "latency_days": LATENCY_DAYS, "seconds": round(time.time() - t0, 2),
                       "computed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
        "week": {"week": week, "eligible": int(p.E[i].sum()), "quiet": int(q.sum()), "budget_k": int(p.K[i]),
                 "new_problem_list_size": k_new, "full_list_size": list_size(p, i, "full"),
                 "deferred_to_history": wk["defer"], "calibration_degraded": wk["calibration_degraded"],
                 "trailing_window_weeks": len(wk["window"]), "trailing_tp_m": wk["tp_m_window"],
                 "trailing_tp_h_star": wk["tp_h_window"], "h_star": hs,
                 "policy": f"H* ({hs}) list, deferred" if wk["defer"] else "M list"},
        "excluded": excluded, "excluded_examples": ex_examples,
        "list": cards, "h_star_list": h_cards, "this_week_retrospective": this_week,
        "comparison": comparison, "subgroups": res["subgroups"], "abstention": res["abstention"],
        "world_summary": {"h_star": res["h_star"], "sizes": res["sizes"],
                          "defer_weeks": res["system"]["defer_weeks"]},
        "metric_definitions": METRIC_DEFINITIONS, "evaluation_weeks": [SYN_EVAL[0], SYN_EVAL[-1]],
    }
