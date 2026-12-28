"""gate-v3 evaluator: the criteria of docs/phase3/02 §A5, computed exactly as §A10 registers them.

Every threshold below is copied from 02 Part A. None may be changed after a v3 result has been seen. The verdict rule
is protocol-v2's D2-8 (``mpe_verdict``, imported from the frozen v2 code).
"""

from __future__ import annotations

from typing import Any

from ..flex2.hypotheses import mpe_verdict
from .config import HOUSEHOLD_ARMS, NO_BENEFIT, QUALIFYING

THRESHOLDS3: dict[str, float] = {
    "G1_min_rel_effect": 0.01,           # 1% of baseline CLHI-RG (protocol-v2 H3 MPE)
    "G2_max_harmed_share": 0.01,
    "G2_max_harm_to_benefit": 0.10,
    "G2_max_harm_k_if_no_benefit": 0.5,
    "G2_max_battery_harm_seed_share": 0.05,
    "G3_compliance": 0.10,
    "G3_min_rel_effect": 0.005,          # half the primary MPE (protocol-v2 H4 logic)
    "G4_max_abs_effect_k": 0.5,
    "G4_max_harm_k": 0.5,
    "G5_bridge_tol_kwh": 1e-6,
    "G5_min_window_reduction_pct": 2.0,  # protocol-v2 H1 MPE
    "G6_min_segment_effect_k": -0.5,
    "G6_max_single_home_loss_h": 1.0,
    "G7_max_inr_per_avoided_h": 50.0,    # MERC draft SoP compensation anchor, "Rs 50 per hour or part"
    "G8_min_weak_dt_share": 0.90,
    "G8_max_messages_per_home_month": 0.5,
    "G9_max_harm_to_benefit": 0.10,
}
TARGETED_HOUSEHOLD = ("targeted", "targeted_specific")
GATE_SCENARIO_NAMES = ("P63", "P70", "M70", "N100", "N100-DCL")


def g2(sm: dict[str, Any]) -> tuple[bool, list[str]]:
    t = THRESHOLDS3
    ben, harm = sm["benefit_k_mean"], sm["gross_harm_k_mean"]
    harm_ok = harm <= t["G2_max_harm_to_benefit"] * ben if ben > 0 else harm <= t["G2_max_harm_k_if_no_benefit"]
    checks = {"more trips": sm["trip_change"]["mean"] > 0,
              "new over-rating blocks": sm["over_rating_common_change"]["mean"] > 0,
              "harmed share": sm["harmed_share_mean"] > t["G2_max_harmed_share"],
              "harm vs benefit": not harm_ok,
              "battery-side harm": sm["battery_side_harm_seeds_share"] > t["G2_max_battery_harm_seed_share"]}
    failed = [k for k, bad in checks.items() if bad]
    return not failed, failed


def g6(sm: dict[str, Any]) -> tuple[bool, list[str]]:
    t = THRESHOLDS3
    checks = {"segment effect": min(sm["effect_by_segment_k"].values()) < t["G6_min_segment_effect_k"],
              "single-home loss": sm["max_household_net_loss_h"] > t["G6_max_single_home_loss_h"],
              "medical requests": sm["medical_curtailment_requests_total"] != 0,
              "caps exceeded": sm["cap_violations_total"] != 0}
    failed = [k for k, bad in checks.items() if bad]
    return not failed, failed


def g4(gate: dict[str, dict[str, Any]], arm: str) -> tuple[bool, list[str]]:
    t = THRESHOLDS3
    failed = []
    for name in NO_BENEFIT:
        if name not in gate:
            failed.append(f"{name} missing")
            continue
        sm = gate[name]["summary"][arm]
        if abs(sm["improvement_k"]["mean"]) > t["G4_max_abs_effect_k"]:
            failed.append(f"{name} effect")
        if sm["gross_harm_k_mean"] > t["G4_max_harm_k"]:
            failed.append(f"{name} harm")
    for name, res in gate.items():
        if not res["summary"][arm]["scheduled_shedding_identical_all"]:
            failed.append(f"{name} schedule changed")
        if "forecast_only" in res["summary"] and not res["summary"]["forecast_only"]["identical_to_baseline_all"]:
            failed.append(f"{name} forecast_only differs from baseline")
    return not failed, failed


def g5a(gate: dict[str, dict[str, Any]], arm: str) -> tuple[bool, list[str]]:
    failed = [n for n, res in gate.items()
              if res["summary"][arm]["bridge_closure_max_abs_kwh"] > THRESHOLDS3["G5_bridge_tol_kwh"]
              or not res["summary"][arm]["invariants_ok_all"]]
    return not failed, [f"{n} bridge or invariants" for n in failed]


def g8(gate: dict[str, dict[str, Any]], arm: str) -> tuple[bool | None, dict[str, Any]]:
    if arm not in TARGETED_HOUSEHOLD:
        return None, {"note": "applies to targeted arms only (02 §A5)"}
    t = THRESHOLDS3
    share = gate["M70"]["summary"][arm]["messages_to_lowest_rated_dt_share"] if "M70" in gate else None
    per_home = gate["N100"]["summary"][arm]["messages_per_home_month_mean"] if "N100" in gate else None
    ok = (share is not None and share >= t["G8_min_weak_dt_share"]
          and per_home is not None and per_home <= t["G8_max_messages_per_home_month"])
    return bool(ok), {"M70_weak_dt_share": share, "N100_messages_per_home_month": per_home}


def _effect_verdict(res: dict[str, Any], arm: str, rel: float) -> dict[str, Any]:
    sm = res["summary"][arm]
    thr = rel * sm["clhi_rg_k_baseline_mean"]
    s = sm["improvement_k"]
    v, conf = mpe_verdict(s["mean"], s["ci95"][0], s["ci95"][1], thr)
    return {"verdict": v, "confidence": conf, "mean": s["mean"], "ci95": s["ci95"], "threshold_k": thr,
            "relative": sm["relative_improvement"]}


def _g9(variants: dict[str, dict[str, Any]], arm: str) -> tuple[bool, dict[str, Any]]:
    rows, ok = {}, bool(variants)
    for v, res in variants.items():
        sm = res["summary"][arm]
        hb = sm["harm_to_benefit"]
        good = sm["improvement_k"]["mean"] > 0 and hb is not None and hb <= THRESHOLDS3["G9_max_harm_to_benefit"]
        rows[v] = {"effect_k": sm["improvement_k"]["mean"], "harm_to_benefit": hb, "ok": good}
        ok &= good
    return ok, rows


def evaluate_household(suite: dict[str, Any], arm: str) -> dict[str, Any]:
    gate = suite["gate"]
    rows: dict[str, Any] = {}
    g2_rows = {n: g2(res["summary"][arm]) for n, res in gate.items()}
    g6_rows = {n: g6(res["summary"][arm]) for n, res in gate.items()}
    g2_ok = all(ok for ok, _ in g2_rows.values())
    g6_ok = all(ok for ok, _ in g6_rows.values())
    g4_ok, g4_failed = g4(gate, arm)
    g5a_ok, g5a_failed = g5a(gate, arm)
    g8_ok, g8_detail = g8(gate, arm)
    qualifies: dict[str, bool] = {}
    for q in QUALIFYING:
        if q not in gate:
            continue
        res = gate[q]
        sm = res["summary"][arm]
        g1 = _effect_verdict(res, arm, THRESHOLDS3["G1_min_rel_effect"])
        c10 = suite.get("compliance", {}).get(q, {}).get(f"{THRESHOLDS3['G3_compliance']:.2f}")
        if c10 is not None:
            g3v = _effect_verdict(c10, arm, THRESHOLDS3["G3_min_rel_effect"])
            g3_g2 = g2(c10["summary"][arm])
            g3 = {"effect": g3v, "g2_ok": g3_g2[0], "g2_failed": g3_g2[1],
                  "ok": g3v["verdict"] == "PASS" and g3_g2[0]}
        else:
            g3 = {"ok": False, "note": "compliance 0.10 run missing"}
        w = sm["window_demand_reduction_pct"]
        g5b_v, g5b_c = mpe_verdict(w["mean"], w["ci95"][0], w["ci95"][1], THRESHOLDS3["G5_min_window_reduction_pct"])
        cpa = sm["cost_per_avoided_h"]
        g7_ok = cpa is not None and cpa <= THRESHOLDS3["G7_max_inr_per_avoided_h"]
        g9_ok, g9_rows = _g9(suite.get("trip_variants", {}).get(q, {}), arm)
        qualifies[q] = bool(g1["verdict"] == "PASS" and g3["ok"] and g5b_v == "PASS" and g7_ok)
        rows[q] = {"G1": g1, "G3": g3, "G5b": {"verdict": g5b_v, "confidence": g5b_c, "mean": w["mean"],
                                              "ci95": w["ci95"], "threshold_pct": 2.0},
                   "G7": {"inr_per_avoided_h": cpa, "ci95": sm["cost_per_avoided_h_ci95"], "ok": g7_ok,
                          "annual_cost_inr": sm["annual_cost_inr_mean"],
                          "annual_avoided_h": sm["annual_avoided_h_mean"]},
                   "G9": {"ok": g9_ok, "variants": g9_rows}, "qualifies": qualifies[q]}
    common = g2_ok and g4_ok and g6_ok and g5a_ok and (g8_ok is not False)
    passing = [q for q, ok in qualifies.items() if ok] if common else []
    if passing:
        robust = [q for q in passing if rows[q]["G9"]["ok"]]
        status = "PASS" if robust else "PASS conditional on the v2 trip model"
    else:
        status = "FAIL"
    failed = []
    for q in rows:
        for g in ("G1", "G3", "G5b", "G7"):
            r = rows[q][g]
            if not (r.get("verdict") == "PASS" if g in ("G1", "G5b") else r.get("ok")):
                failed.append(f"{g} in {q}")
    failed += [f"G-2 in {n}: {', '.join(f)}" for n, (ok, f) in g2_rows.items() if not ok]
    failed += [f"G-6 in {n}: {', '.join(f)}" for n, (ok, f) in g6_rows.items() if not ok]
    failed += [f"G-4: {f}" for f in g4_failed] + [f"G-5a: {f}" for f in g5a_failed]
    if g8_ok is False:
        failed.append("G-8 targeting precision")
    best = max(passing, key=lambda q: rows[q]["G1"]["relative"]) if passing else None
    return {"arm": arm, "status": status, "qualifying": rows, "passing_scenarios": passing, "best_scenario": best,
            "G2": {n: {"ok": ok, "failed": f} for n, (ok, f) in g2_rows.items()},
            "G4": {"ok": g4_ok, "failed": g4_failed}, "G5a": {"ok": g5a_ok, "failed": g5a_failed},
            "G6": {n: {"ok": ok, "failed": f} for n, (ok, f) in g6_rows.items()},
            "G8": {"ok": g8_ok, **g8_detail}, "failed_criteria": failed}


def evaluate_operator(suite: dict[str, Any]) -> dict[str, Any]:
    arm = "operator_support"
    gate = suite["gate"]
    g2_rows = {n: g2(res["summary"][arm]) for n, res in gate.items()}
    g6_rows = {n: g6(res["summary"][arm]) for n, res in gate.items()}
    g4_ok, g4_failed = g4(gate, arm)
    rows: dict[str, Any] = {}
    for q in QUALIFYING:
        if q not in gate:
            continue
        g1 = _effect_verdict(gate[q], arm, THRESHOLDS3["G1_min_rel_effect"])
        pess = suite.get("operator_pessimistic", {}).get(q)
        if pess is not None:
            g3v = _effect_verdict(pess, arm, THRESHOLDS3["G3_min_rel_effect"])
            g3 = {"effect": g3v, "g2_ok": g2(pess["summary"][arm])[0],
                  "ok": g3v["verdict"] == "PASS" and g2(pess["summary"][arm])[0]}
        else:
            g3 = {"ok": False, "note": "pessimistic restoration run missing"}
        g9_ok, g9_rows = _g9(suite.get("trip_variants", {}).get(q, {}), arm)
        rows[q] = {"G1": g1, "G3_restoration_4_to_3": g3, "G9": {"ok": g9_ok, "variants": g9_rows},
                   "qualifies": g1["verdict"] == "PASS" and g3["ok"]}
    common = (all(ok for ok, _ in g2_rows.values()) and all(ok for ok, _ in g6_rows.values()) and g4_ok)
    passing = [q for q, r in rows.items() if r["qualifies"]] if common else []
    status = ("conditional on the restoration assumption and unpriced (G-7 not evaluable)" if passing else "FAIL")
    return {"arm": arm, "status": status, "qualifying": rows, "passing_scenarios": passing,
            "G2": {n: {"ok": ok, "failed": f} for n, (ok, f) in g2_rows.items()},
            "G4": {"ok": g4_ok, "failed": g4_failed},
            "G6": {n: {"ok": ok, "failed": f} for n, (ok, f) in g6_rows.items()},
            "G5b": "not applicable", "G7": "not evaluable: no sourced crew-standby cost", "G8": "not applicable",
            "selectable": False}


def compliance_curve(suite: dict[str, Any], arm: str) -> dict[str, Any]:
    """Where the policy stops working: effect, its CI and harm/benefit at each compliance level."""
    out: dict[str, Any] = {}
    for q, levels in suite.get("compliance", {}).items():
        rows = {}
        for c, res in sorted(levels.items(), key=lambda kv: float(kv[0])):
            sm = res["summary"][arm]
            g1 = _effect_verdict(res, arm, THRESHOLDS3["G1_min_rel_effect"])
            rows[c] = {"effect_k": sm["improvement_k"]["mean"], "ci95": sm["improvement_k"]["ci95"],
                       "relative": sm["relative_improvement"], "harm_to_benefit": sm["harm_to_benefit"],
                       "trip_change": sm["trip_change"]["mean"], "G1_verdict": g1["verdict"],
                       "g2_ok": g2(sm)[0], "window_demand_reduction_pct": sm["window_demand_reduction_pct"]["mean"],
                       "cost_per_avoided_h": sm["cost_per_avoided_h"]}
        passing = [float(c) for c, r in rows.items() if r["G1_verdict"] == "PASS" and r["g2_ok"]]
        out[q] = {"levels": rows, "lowest_compliance_passing_G1_and_G2": min(passing) if passing else None}
    return out


def evaluate_suite(suite: dict[str, Any]) -> dict[str, Any]:
    households = {a: evaluate_household(suite, a) for a in HOUSEHOLD_ARMS if a in suite["gate"]["P63"]["summary"]}
    operator = evaluate_operator(suite) if "operator_support" in suite["gate"]["P63"]["summary"] else None
    passing = [a for a, r in households.items() if r["status"] != "FAIL"]
    selected = (max(passing, key=lambda a: households[a]["qualifying"][households[a]["best_scenario"]]["G1"]["relative"])
                if passing else None)
    return {"thresholds": THRESHOLDS3, "household_arms": households, "operator_support": operator,
            "compliance_curves": {a: compliance_curve(suite, a) for a in households},
            "selected_household_arm": selected,
            "decision": (f"select {selected}" if selected else
                         "no household-advisory arm passes gate-v3: make no household-advisory reliability claim")}
