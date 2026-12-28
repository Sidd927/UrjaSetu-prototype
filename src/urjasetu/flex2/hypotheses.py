"""protocol-v2 hypotheses H1-H8: thresholds and decision rules frozen in code *before* the holdout
(docs/prototype/03 Part II §B6).

Each test returns PASS / FAIL / INCONCLUSIVE with the numbers it used and a stated confidence. Effect-size tests are
judged against the minimum practically meaningful effect (MPE), not against zero:

* PASS          the mean reaches the MPE and the 95% interval excludes zero;
* FAIL          the whole 95% interval lies below the MPE (confidently too small), or the effect is not positive;
* INCONCLUSIVE  the interval straddles the MPE.

``evaluate_all`` takes experiment results keyed by scenario name (as produced by ``run_experiment2``, with per-seed
detail) plus economics results. Changing anything here after the holdout has been opened requires a new protocol
version and new holdout seeds.
"""

from __future__ import annotations

from typing import Any

THRESHOLDS: dict[str, float] = {
    "H1_min_window_reduction_pct": 2.0,       # A at central assumptions, % of baseline window household demand
    "H2_min_inverter_crit_kwh_rel": 0.05,     # B: >= 5% less unserved critical kWh at inverter homes (in W)
    "H3_min_clhi_rel": 0.01,                  # >= 1% of baseline CLHI-RG under the fixed roster
    "H4_min_window_reduction_pct_at_10": 1.0,  # A at 10% compliance
    "H5_min_pod": 0.70, "H5_max_far": 0.50, "H5_min_lead_h": 6.0,
    "H6_max_interaction_share": 0.10,
    "H7_max_harmed_share": 0.01, "H7_max_harm_to_benefit": 0.10, "H7_max_harm_k_if_no_benefit": 0.5,
    "H7_max_battery_harm_seed_share": 0.05,
}
H1_SCENARIO = "V0_canonical_fixed_roster"
# H2 needs fixed interruptions long enough for inverter batteries to run down. Chosen from BASELINE scope only (dev
# phase): the Circular-56-shaped DCL slots have the largest baseline inverter-home critical shortfall among the
# purely exogenous-interruption scenarios. V0/V17/V18 are reported alongside, not used for the verdict.
H2_SCENARIO = "V2_dcl_slots_G1"
H2_SECONDARY = ("V0_canonical_fixed_roster", "V17_poor_battery_health", "V18_low_soc_slow_recharge")
H3_PRIMARY = "V0_canonical_fixed_roster"
H3_SCENARIOS = ("V0_canonical_fixed_roster", "V2_dcl_slots_G1", "V8_weak_dt_fixed_roster",
                "V1_quota_credit_hypothetical")
H4_SCENARIO = "comp_0.10"
H6_SCENARIOS = ("V0_canonical_fixed_roster", "V2_dcl_slots_G1", "V8_weak_dt_fixed_roster")
H7_SCENARIOS = ("V0_canonical_fixed_roster", "V6_local_overload_no_deficit", "V8_weak_dt_fixed_roster")


def _v(verdict: str, confidence: str, **kw: Any) -> dict[str, Any]:
    return {"verdict": verdict, "confidence": confidence, **kw}


def mpe_verdict(mean: float, lo: float, hi: float, mpe: float) -> tuple[str, str]:
    """Verdict and confidence for an effect (positive = better) against its minimum practically meaningful effect."""
    if mean >= mpe and lo > 0:
        return "PASS", ("high: the whole 95% interval is at or above the MPE" if lo >= mpe
                        else "moderate: mean at or above the MPE, interval reaches below it")
    if hi < mpe or mean <= 0:
        return "FAIL", ("high: the whole 95% interval is below the MPE" if hi < mpe
                        else "moderate: the mean effect is not positive")
    return "INCONCLUSIVE", "low: the 95% interval straddles the MPE"


def h1(res: dict[str, Any]) -> dict[str, Any]:
    s = res["summary"]["curtail"]["window_demand_reduction_pct"]
    thr = THRESHOLDS["H1_min_window_reduction_pct"]
    verdict, conf = mpe_verdict(s["mean"], s["ci95"][0], s["ci95"][1], thr)
    return _v(verdict, conf, metric="window household-demand reduction, arm A, % of baseline window demand",
              mean=s["mean"], ci95=s["ci95"], threshold=thr, scenario=res["scenario_name"])


def _h2_row(res: dict[str, Any]) -> dict[str, Any]:
    sm = res["summary"]["backup"]
    d = sm["secondary"]["critical_unserved_kwh_rg_inverter"]
    base = float(res["baseline"]["critical_unserved_kwh_rg_inverter"]["mean"])
    same = bool(sm["scheduled_shedding_identical_all"] and sm["shed_dt_blocks_change_max_abs"] == 0)
    rel = (d["mean"] / base, d["ci95"][0] / base, d["ci95"][1] / base) if base > 0 else None
    return {"scenario": res["scenario_name"], "improvement_kwh": d["mean"], "ci95": d["ci95"], "baseline_kwh": base,
            "relative": rel[0] if rel else None, "relative_ci95": [rel[1], rel[2]] if rel else None,
            "schedule_unchanged": same}


def h2(results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    thr = THRESHOLDS["H2_min_inverter_crit_kwh_rel"]
    secondary = [_h2_row(results[n]) for n in H2_SECONDARY if n in results]
    if H2_SCENARIO not in results:
        return _v("INCONCLUSIVE", "none: scenario not run", scenario=H2_SCENARIO, secondary=secondary)
    row = _h2_row(results[H2_SCENARIO])
    if not row["schedule_unchanged"]:
        verdict, conf = "FAIL", "high: the utility schedule changed, which B must never do"
    elif row["relative"] is None:
        verdict, conf = "INCONCLUSIVE", "none: no inverter battery ran out in the baseline (no scope)"
    else:
        verdict, conf = mpe_verdict(row["relative"], row["relative_ci95"][0], row["relative_ci95"][1], thr)
    return _v(verdict, conf, metric="relative reduction of unserved critical kWh at inverter homes in W, arm B",
              threshold=thr, **row, secondary=secondary)


def h3(results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    thr = THRESHOLDS["H3_min_clhi_rel"]
    rows = {}
    for name in H3_SCENARIOS:
        if name not in results:
            continue
        res = results[name]
        for arm in ("curtail", "backup", "combined"):
            sm = res["summary"][arm]
            imp, base = sm["improvement_k"], sm["clhi_rg_k_baseline_mean"]
            v, _ = mpe_verdict(imp["mean"], imp["ci95"][0], imp["ci95"][1], thr * base) if base > 0 else ("FAIL", "")
            rows[f"{name}:{arm}"] = {"regime": res["regime"], "improvement_k": imp["mean"], "ci95": imp["ci95"],
                                     "baseline_k": base, "relative": imp["mean"] / base if base > 0 else None,
                                     "row_verdict": v,
                                     "mechanism_h": {k: round(x, 3) for k, x in sm["attribution_mean_h"].items() if x}}
    primary = rows.get(f"{H3_PRIMARY}:curtail")
    if primary is None:
        return _v("INCONCLUSIVE", "none: primary scenario not run", rows=rows)
    imp = primary
    verdict, conf = mpe_verdict(imp["improvement_k"], imp["ci95"][0], imp["ci95"][1], thr * imp["baseline_k"])
    survives = sorted(k for k, r in rows.items() if r["row_verdict"] == "PASS" and r["regime"] != "quota_credit")
    return _v(verdict, conf, rule="primary: arm A in the canonical fixed-roster scenario must improve CLHI-RG by at "
              "least 1% of baseline (MPE rule); other rows show where a gain survives an exogenous schedule and "
              "through which mechanism. Quota-credit rows are HYPOTHETICAL and never support a claim.",
              threshold=thr, primary=primary, survives_exogenous=survives, rows=rows)


def h4(res: dict[str, Any]) -> dict[str, Any]:
    s = res["summary"]["curtail"]["window_demand_reduction_pct"]
    thr = THRESHOLDS["H4_min_window_reduction_pct_at_10"]
    verdict, conf = mpe_verdict(s["mean"], s["ci95"][0], s["ci95"][1], thr)
    return _v(verdict, conf, metric="arm A window demand reduction at 10% compliance, %", mean=s["mean"],
              ci95=s["ci95"], threshold=thr, scenario=res["scenario_name"])


def h5(res: dict[str, Any]) -> dict[str, Any]:
    f = res["forecast"]["system"]
    pod, far, lead = f["pod"], f["far"], f["lead_hours_median_of_seeds"]
    note = "SYNTHETIC forecast (truth x assumed error): model-internal skill only, not evidence of real skill"
    if pod is None or far is None or lead is None:
        return _v("INCONCLUSIVE", "none: no stress days", pod=pod, far=far, lead_h=lead, note=note)
    ok = pod >= THRESHOLDS["H5_min_pod"] and far <= THRESHOLDS["H5_max_far"] and lead >= THRESHOLDS["H5_min_lead_h"]
    return _v("PASS" if ok else "FAIL", f"model-internal only ({f['hits'] + f['misses']} stress days pooled)",
              pod=pod, far=far, lead_h=lead, note=note,
              thresholds={k: THRESHOLDS[k] for k in ("H5_min_pod", "H5_max_far", "H5_min_lead_h")})


def h6(results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    thr = THRESHOLDS["H6_max_interaction_share"]
    rows, closes_all = {}, True
    for name in H6_SCENARIOS:
        if name not in results or results[name].get("interaction") is None:
            continue
        res = results[name]
        it = res["interaction"]
        closes = bool(res["summary"]["combined"]["attribution_closes_all"])
        closes_all &= closes
        lo, hi = it["interaction_k"]["ci95"]
        share = it["interaction_share_of_combined"]
        vacuous = abs(it["combined_effect_k_mean"]) < 1e-9 and lo == 0 and hi == 0
        ok = (lo <= 0 <= hi) or (share is not None and abs(share) <= thr)
        rows[name] = {"interaction_k": it["interaction_k"], "share": share, "combined_effect_k": it[
            "combined_effect_k_mean"], "attribution_closes": closes, "vacuous": vacuous, "ok": ok}
    informative = [r for r in rows.values() if not r["vacuous"]]
    if not closes_all or any(not r["ok"] for r in informative):
        verdict, conf = "FAIL", "high: attribution does not close or the interaction is material"
    elif informative:
        verdict, conf = "PASS", f"moderate: {len(informative)} scenario(s) with a non-zero combined effect"
    else:
        verdict, conf = "INCONCLUSIVE", "none: the combined arm has no effect to attribute in any test scenario"
    return _v(verdict, conf, threshold=thr, rows=rows)


def h7(results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    rows, ok_all = {}, True
    for name in H7_SCENARIOS:
        if name not in results:
            continue
        res = results[name]
        n_homes = res["per_seed"][0]["arms"]["baseline"]["n_homes"] if res.get("per_seed") else 400
        for arm in ("curtail", "backup", "combined"):
            sm = res["summary"][arm]
            trip_up = sm["trip_change"]["mean"] > 0
            over_up = sm["over_rating_common_change"]["mean"] > 0
            harmed_share = sm["households_harmed_mean"] / n_homes
            ben, harm = sm["benefit_k_mean"], sm["gross_harm_k_mean"]
            harm_ok = (harm <= THRESHOLDS["H7_max_harm_to_benefit"] * ben) if ben > 0 else (
                harm <= THRESHOLDS["H7_max_harm_k_if_no_benefit"])
            batt_ok = sm["battery_side_harm_seeds_share"] <= THRESHOLDS["H7_max_battery_harm_seed_share"]
            ok = (not trip_up and not over_up and harmed_share <= THRESHOLDS["H7_max_harmed_share"] and harm_ok
                  and batt_ok)
            ok_all &= ok
            failed = [k for k, bad in (("more trips", trip_up), ("new over-rating blocks", over_up),
                                       ("harmed share", harmed_share > THRESHOLDS["H7_max_harmed_share"]),
                                       ("harm vs benefit", not harm_ok), ("battery-side harm", not batt_ok)) if bad]
            rows[f"{name}:{arm}"] = {"trip_change": sm["trip_change"]["mean"],
                                     "over_rating_common_change": sm["over_rating_common_change"]["mean"],
                                     "blocks_over_rating_change_raw": sm["dt_blocks_over_rating_change"]["mean"],
                                     "harmed_share": harmed_share, "benefit_k": ben, "gross_harm_k": harm,
                                     "harm_to_benefit": harm / ben if ben > 0 else None,
                                     "battery_harm_seed_share": sm["battery_side_harm_seeds_share"], "passes": ok,
                                     "failed_criteria": failed}
    verdict = "PASS" if ok_all and rows else ("FAIL" if rows else "INCONCLUSIVE")
    return _v(verdict, "moderate: means over seeds; any failing row fails the hypothesis", rows=rows,
              thresholds={k: v for k, v in THRESHOLDS.items() if k.startswith("H7")})


def h8(econ: dict[str, Any], payer_confirmed: bool = False) -> dict[str, Any]:
    with_dfpo = econ["discom_net_if_discom_pays_programme_with_dfpo"]
    without = econ["discom_net_if_discom_pays_programme_without_dfpo"]
    if with_dfpo < 0:
        verdict, conf = "FAIL", "high for this cost model: the DISCOM is worse off even with a DFPO credit"
    elif payer_confirmed and without >= 0:
        verdict, conf = "PASS", "moderate"
    else:
        verdict, conf = "INCONCLUSIVE", "low: no payer has been confirmed"
    return _v(verdict, conf, discom_net_with_dfpo=with_dfpo, discom_net_without_dfpo=without,
              societal_net=econ["societal_net"], payer_confirmed=payer_confirmed,
              rule="FAIL if the DISCOM is worse off even with a DFPO credit; PASS needs a confirmed payer "
                   "(none exists: no DISCOM or OEM has been contacted)")


def evaluate_all(results: dict[str, dict[str, Any]], econ: dict[str, Any]) -> dict[str, Any]:
    canon = results[H1_SCENARIO]
    out = {"H1": h1(canon), "H2": h2(results), "H3": h3(results), "H5": h5(canon), "H6": h6(results),
           "H7": h7(results), "H8": h8(econ)}
    if H4_SCENARIO in results:
        out["H4"] = h4(results[H4_SCENARIO])
    else:
        out["H4"] = _v("INCONCLUSIVE", "none", note=f"{H4_SCENARIO} not run")
    return {k: out[k] for k in sorted(out)}
