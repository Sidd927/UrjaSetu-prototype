"""gate-v4: the registered Phase 4 criteria (docs/phase4/02 A8), controls (A9), verdict rules (A10) and product
classification (A13). Every input is a SIMULATED per-seed result from ``experiment.run_seed``.

Nothing here may change after a development run except bug fixes (A12). ``PI_REGISTERED`` is the development mean
prevalence, fixed in Part B before the holdout.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np

from .experiment import BASELINES, METHODS
from .metrics import boot_index, ci_mean, combine, d28, level, limit, noninferior

PI_REGISTERED: float | None = 731 / 4800  # 02 Part B: development mean prevalence, primary/D0 (731 of 4,800 DT-cycles)
DELTA_R = 1.0 / 12.0
DELTA_O = 44.0
NI_MARGIN = 0.5
THETA_FALSE_ALERTS = 0.5
HARM_MAX = 1.2
RECEIVER_HARM_MAX = 0.10
THETA_FAIR = 0.8
DELTA_K, DELTA_B = 2, 5_000
N1_P_MAX = 0.05
TOL = 1e-6
EPS_CIH = 1e-6
ECON_ALTERNATIVES = {                       # name: (dK, dB) for the registered economics sensitivity (02 A14)
    "central (platform 5,000, visit 2,500)": (2, 5_000),
    "platform 2,000": (1, 2_000),
    "platform 15,000": (6, 15_000),
    "visit 1,500": (4, 5_000),
    "visit 4,000": (2, 5_000),
}


def _ctx(results: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    return [r["contexts"][name] for r in results if name in r["contexts"]]


def _arr(cs: list[dict[str, Any]], f: Callable[[dict[str, Any]], float]) -> np.ndarray:
    return np.array([float(f(c)) for c in cs])


def _p12(m: str) -> Callable[[dict[str, Any]], float]:
    return lambda c: c["rank"][m]["k12"]["p_at_k"]


def _avoided(m: str, variant: str = "base", key: str = "avoided_gap_cih") -> Callable[[dict[str, Any]], float]:
    return lambda c: c["outcome"][variant][m][key]


def _at(variant: str) -> Callable[[str], Callable[[dict[str, Any]], float]]:
    """The avoided gap CIH of method m under an action variant, as a function of m."""
    def f(m: str) -> Callable[[dict[str, Any]], float]:
        return _avoided(m, variant)
    return f


def _vs_each(cs: list[dict[str, Any]], f: Callable[[str], Callable[[dict[str, Any]], float]], rule: Callable[..., Any],
             arg: float, idx: np.ndarray, u: str = "U", fx: Callable[[str], Callable[[dict[str, Any]], float]] | None
             = None) -> dict[str, Any]:
    fx = fx or f
    ua = _arr(cs, f(u))
    per = {x: rule(ua - _arr(cs, fx(x)), arg, idx) for x in BASELINES}
    return {"per_comparator": per, "verdict": combine([v["verdict"] for v in per.values()])}


def _recall_ratio(cs: list[dict[str, Any]], group: str, idx: np.ndarray) -> tuple[float, float, float]:
    tp_g = _arr(cs, lambda c: c["groups"]["U"][group]["tp"])
    pos_g = _arr(cs, lambda c: c["groups"]["U"][group]["positives"])
    tp = _arr(cs, lambda c: c["rank"]["U"]["k12"]["tp"])
    pos = _arr(cs, lambda c: c["rank"]["U"]["k12"]["positives"])

    def ratio(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> np.ndarray:
        with np.errstate(divide="ignore", invalid="ignore"):
            return (a / b) / (c / d)

    point = float(ratio(tp_g.sum(), pos_g.sum(), tp.sum(), pos.sum())) if pos_g.sum() and tp.sum() else math.nan
    boots = ratio(tp_g[idx].sum(1), pos_g[idx].sum(1), tp[idx].sum(1), pos[idx].sum(1))
    boots = boots[np.isfinite(boots)]
    if not len(boots):
        return point, math.nan, math.nan
    return point, float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


# ------------------------------------------------------------------------------------------------ controls (A9)
def _check(ok: bool, detail: dict[str, Any]) -> dict[str, Any]:
    return {"verdict": "PASS" if ok else "FAIL", **detail}


def _all_methods_zero(cs: list[dict[str, Any]], keys: tuple[str, ...] = ("avoided_gap_cih", "avoided_all_cih")
                      ) -> tuple[bool, float]:
    worst = 0.0
    for c in cs:
        for m in METHODS:
            for k in keys:
                worst = max(worst, abs(c["outcome"]["base"][m][k]))
    return worst <= EPS_CIH, worst


def controls(results: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    cs = _ctx(results, "control/N1")
    if cs:
        zero_na = all(c["no_action"]["gap_cih"] <= EPS_CIH and c["no_action"]["all_cih"] <= EPS_CIH for c in cs)
        ok_av, worst = _all_methods_zero(cs)
        p_mean = float(np.mean([c["urja"]["p_mean"] for c in cs]))
        out["N1"] = _check(zero_na and ok_av and p_mean < N1_P_MAX,
                           {"no_action_cih_zero": zero_na, "max_abs_avoided": worst, "u_mean_p": p_mean,
                            "u_max_seed_mean_p": max(c["urja"]["p_mean"] for c in cs)})
    cs = _ctx(results, "control/N2")
    if cs:
        gap_zero = all(c["no_action"]["gap_cih"] <= EPS_CIH and all(c["outcome"]["base"][m]["gap_cih"] <= EPS_CIH
                                                                    for m in METHODS) for c in cs)
        p_zero = all(c["urja"]["p_max"] == 0.0 for c in cs)
        out["N2"] = _check(gap_zero and p_zero, {"gap_cih_zero_every_method": gap_zero, "u_p_zero_every_dt": p_zero})
    cs = _ctx(results, "control/N3")
    if cs:
        spend = max(c["outcome"]["base"][m]["spend_corrective"] for c in cs for m in METHODS)
        ok_av, worst = _all_methods_zero(cs)
        out["N3"] = _check(spend == 0.0 and ok_av, {"max_corrective_spend": spend, "max_abs_avoided": worst,
                                                    "executed_works": sum(
                                                        c["outcome"]["base"][m]["mix"][k] for c in cs
                                                        for m in METHODS for k in ("rebalance", "tie", "link"))})
    cs = _ctx(results, "control/N4")
    if cs:
        high = sum(c["urja"]["confidence"]["high"] for c in cs)
        out["N4"] = _check(high == 0, {"high_confidence_dts": high,
                                       "u_p_at_12_mean": float(np.mean([c["rank"]["U"]["k12"]["p_at_k"] for c in cs])),
                                       "q_p_at_12_mean": float(np.mean([c["rank"]["Q"]["k12"]["p_at_k"] for c in cs]))})
    cs = _ctx(results, "control/N5")
    if cs:
        tr = sum(c["outcome"]["base"][m]["transfers_executed"] for c in cs for m in METHODS)
        rh = sum(c["outcome"]["base"][m]["receiver_harm"] for c in cs for m in METHODS)
        out["N5"] = _check(tr == 0 and rh == 0, {"executed_transfers": tr, "receiver_harm": rh})
    cs = _ctx(results, "control/N6")
    if cs:
        spend = max(c["outcome"]["base"][m]["spend_corrective"] for c in cs for m in METHODS)
        ok_av, worst = _all_methods_zero(cs)
        deferred = sum(c["outcome"]["base"][m]["deferred"] for c in cs for m in METHODS)
        out["N6"] = _check(spend == 0.0 and ok_av, {"max_corrective_spend": spend, "max_abs_avoided": worst,
                                                    "deferred_works_reported": deferred})
    seeds_n7 = [r for r in results if "control/N1" in r["contexts"] and "primary/D0" in r["contexts"]]
    if seeds_n7:
        cs = [r["contexts"]["primary/D0"] for r in seeds_n7]
        x = _arr(cs, lambda c: c["rank"]["R"]["k12"]["p_at_k"] - c["no_action"]["prevalence"])
        mean, lo, hi = ci_mean(x, boot_index(len(x)))
        out["N7"] = _check(lo <= 0.0 <= hi, {"mean": mean, "ci95": [lo, hi], "seeds": len(x)})
    cs = _ctx(results, "control/N8a")
    if cs:
        zero = all(c["no_action"]["gap_cih"] <= EPS_CIH and c["no_action"]["all_cih"] <= EPS_CIH
                   and all(c["outcome"]["base"][m]["gap_cih"] <= EPS_CIH and c["outcome"]["base"][m]["all_cih"]
                           <= EPS_CIH for m in METHODS) for c in cs)
        planned = max(c["outcome"]["base"][m]["planned_cih"] for c in cs for m in METHODS)
        out["N8a"] = _check(zero, {"unplanned_cih_zero_everywhere": zero, "max_planned_cih_reported": planned})
    cs = _ctx(results, "control/N8b")
    if cs:
        ok_av, worst = _all_methods_zero(cs)
        out["N8b"] = _check(ok_av, {"max_abs_avoided": worst})
    return out


# ------------------------------------------------------------------------------------------------ the gate (A8)
def gate(results: list[dict[str, Any]], pi: float | None = None) -> dict[str, Any]:
    results = sorted(results, key=lambda r: r["seed"])
    pi = PI_REGISTERED if pi is None else pi
    d0 = _ctx(results, "primary/D0")
    n = len(d0)
    if n == 0:
        raise ValueError("no primary/D0 results")
    idx = boot_index(n)
    crit: dict[str, Any] = {}
    crit["G-R1"] = _vs_each(d0, _p12, d28, DELTA_R, idx)
    r2 = {}
    for d in ("D4", "D5"):
        cs = _ctx(results, f"primary/{d}")
        r2[d] = _vs_each(cs, _p12, d28, DELTA_R, boot_index(len(cs))) if cs else {"verdict": "INCONCLUSIVE",
                                                                                 "note": "not run"}
    crit["G-R2"] = {"per_variant": r2, "verdict": combine([v["verdict"] for v in r2.values()])}
    crit["G-R3"] = _vs_each(d0, lambda m: (lambda c: c["rank"][m]["k12"]["missed_critical"]), noninferior,
                            NI_MARGIN, idx)
    crit["G-R4"] = level(_arr(d0, _p12("U")), THETA_FALSE_ALERTS, idx)
    if pi is None or not 0.0 < pi < 1.0:
        crit["G-R5"] = {"verdict": "INCONCLUSIVE", "note": "pi not registered"}
    else:
        bss = 1.0 - _arr(d0, lambda c: c["urja"]["brier"]) / (pi * (1.0 - pi))
        reasons = all(c["urja"]["reasons_ok"] for c in d0)
        b = d28(bss, 0.0, idx)
        crit["G-R5"] = {"bss": b, "pi": pi, "reasons_every_top12": reasons,
                        "verdict": combine([b["verdict"], "PASS" if reasons else "FAIL"])}
    crit["G-O1"] = _vs_each(d0, _avoided, d28, DELTA_O, idx)
    a = d28(_arr(d0, _avoided("U", key="avoided_all_cih")), 0.0, idx)
    harmed = float(np.mean(_arr(d0, lambda c: c["outcome"]["base"]["U"]["harmed_dts"])))
    tr = float(_arr(d0, lambda c: c["outcome"]["base"]["U"]["transfers_executed"]).sum())
    tr_eff = float(_arr(d0, lambda c: c["outcome"]["base"]["U"]["transfers_effective"]).sum())
    rh = float(_arr(d0, lambda c: c["outcome"]["base"]["U"]["receiver_harm"]).sum())
    share = rh / tr if tr else 0.0
    b_ = limit(harmed, HARM_MAX)
    c_ = limit(share, RECEIVER_HARM_MAX)
    crit["G-O2"] = {"a_all_hours": a, "b_harmed_mean": b_,
                    "c_receiver_harm_share": {**c_, "executed_transfers": tr, "effective_transfers": tr_eff,
                                              "receivers_harmed": rh,
                                              "share_of_effective": rh / tr_eff if tr_eff else 0.0},
                    "verdict": combine([a["verdict"], b_["verdict"], c_["verdict"]])}
    ctl = controls(results)
    expected = ("N1", "N2", "N3", "N4", "N5", "N6", "N7", "N8a", "N8b")
    missing = [k for k in expected if k not in ctl]
    crit["G-O3"] = {"controls": ctl, "missing": missing,
                    "verdict": "INCONCLUSIVE" if missing else combine([v["verdict"] for v in ctl.values()])}
    e1 = {}
    for alt, variant in (("more_visits", f"K+{DELTA_K}"), ("more_budget", f"B+{DELTA_B}")):
        e1[alt] = _vs_each(d0, _avoided, d28, 0.0, idx, fx=_at(variant))
    crit["G-E1"] = {**e1, "verdict": combine([v["verdict"] for v in e1.values()])}
    crit["G-F"] = level(_recall_ratio(d0, "area:dense_li", idx), THETA_FAIR)
    verdicts = {k: v["verdict"] for k, v in crit.items()}
    claim = combine(list(verdicts.values()))
    return {"criteria": crit, "verdicts": verdicts, "claim": claim, "seeds": [r["seed"] for r in results],
            "n_primary_seeds": n, "classification": classify(results, crit, claim, idx),
            "reported": reported(results)}


def classify(results: list[dict[str, Any]], crit: dict[str, Any], claim: str, idx: np.ndarray) -> dict[str, Any]:
    d0 = _ctx(results, "primary/D0")
    gr = [crit[k]["verdict"] for k in ("G-R1", "G-R2", "G-R3", "G-R4", "G-R5")]
    if claim == "PASS":
        spec = d28(_arr(d0, _avoided("U")) - _arr(d0, _avoided("U-allhours")), 0.0, idx)
        label = ("supported: gap-specific" if spec["verdict"] == "PASS"
                 else "supported: generic DT-stress prioritisation that reports gap windows")
    elif any(v == "FAIL" for v in gr):
        label = "not supported: the best transparent method is the honest recommendation"
    elif all(v == "PASS" for v in gr) and crit["G-O1"]["verdict"] != "PASS":
        label = "inspection-prioritisation aid only (no reliability claim)"
    else:
        label = "not demonstrated"
    best_rank = max(BASELINES, key=lambda x: float(np.mean(_arr(d0, _p12(x)))))
    best_out = max(BASELINES, key=lambda x: float(np.mean(_arr(d0, _avoided(x)))))
    out: dict[str, Any] = {"label": label, "best_transparent_ranking": best_rank,
                           "best_transparent_outcome": best_out,
                           "gap_specific_test": d28(_arr(d0, _avoided("U")) - _arr(d0, _avoided("U-allhours")), 0.0,
                                                    idx)}
    sn = _ctx(results, "truth/surge_none")
    if sn:
        best = max(BASELINES, key=lambda x: float(np.mean(_arr(sn, _avoided(x)))))
        gain = float(np.mean(_arr(sn, _avoided("U")) - _arr(sn, _avoided(best))))
        out["surge_none"] = {"best_baseline": best, "u_gain_mean": gain, "conditional_on_surge": gain <= 0.0}
    capex = float(_arr(d0, lambda c: c["outcome"]["base"]["U"]["capex_proposed"]).sum())
    spend = float(_arr(d0, lambda c: c["outcome"]["base"]["U"]["spend_corrective"]).sum())
    share = capex / (capex + spend) if capex + spend > 0 else 0.0
    out["augmentation_reliance"] = {"capital_share_of_recommended_rupees": share, "flagged": share > 0.5}
    return out


def reported(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Registered sensitivities (02 A14): reported, never gates."""
    out: dict[str, Any] = {}
    names = sorted({k for r in results for k in r["contexts"]})
    for name in names:
        cs = _ctx(results, name)
        idx = boot_index(len(cs))
        row: dict[str, Any] = {"seeds": len(cs),
                               "prevalence": ci_mean(_arr(cs, lambda c: c["no_action"]["prevalence"]), idx),
                               "p_at_12": {m: ci_mean(_arr(cs, _p12(m)), idx) for m in METHODS},
                               "avoided_gap": {m: ci_mean(_arr(cs, _avoided(m)), idx) for m in METHODS},
                               "avoided_all": {m: ci_mean(_arr(cs, _avoided(m, key="avoided_all_cih")), idx)
                                               for m in METHODS},
                               "u_minus_best_p12": None, "u_minus_best_avoided": None}
        best_p = max(BASELINES, key=lambda x: row["p_at_12"][x][0])
        best_a = max(BASELINES, key=lambda x: row["avoided_gap"][x][0])
        row["u_minus_best_p12"] = {"best": best_p, **dict(zip(("mean", "lo", "hi"), ci_mean(
            _arr(cs, _p12("U")) - _arr(cs, _p12(best_p)), idx), strict=True))}
        row["u_minus_best_avoided"] = {"best": best_a, **dict(zip(("mean", "lo", "hi"), ci_mean(
            _arr(cs, _avoided("U")) - _arr(cs, _avoided(best_a)), idx), strict=True))}
        out[name] = row
    d0 = _ctx(results, "primary/D0")
    if d0 and "K+1" in d0[0]["outcome"]:
        idx = boot_index(len(d0))
        econ: dict[str, Any] = {}
        for alt, (dk, db) in ECON_ALTERNATIVES.items():
            econ[alt] = {
                "more_visits": _vs_each(d0, _avoided, d28, 0.0, idx, fx=_at(f"K+{dk}")),
                "more_budget": _vs_each(d0, _avoided, d28, 0.0, idx, fx=_at(f"B+{db}"))}
        for v in ("K6", "K24", "B1L", "B6L", "DPR"):
            econ[v] = {"avoided_gap": {m: ci_mean(_arr(d0, _avoided(m, v)), idx) for m in METHODS},
                       "u_vs_each": _vs_each(d0, _at(v), d28, DELTA_O, idx)}
        out["economics"] = econ
    return out
