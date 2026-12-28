"""protocol-v5 gates and verdicts (docs/phase5/05 A10, A14).

HONESTY NOTES
- Track S verdicts describe the method on SYNTHETIC known truth only ("behaves as designed"); never an accuracy.
- Track P verdicts apply to the ESMI monitored locations, 2018-2019, only. They permit no claim about DTs, feeders,
  causes, prevention, other periods or today's grid (05 A1).
- The holdout runs once per track; there are no interim looks and nothing here is tuned to a result.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .config import (
    BOOT_B,
    CI_PCT,
    MARGIN_P3,
    MARGIN_S2B,
    P_MIN_HOLDOUT_POSITIVES,
    S4_SLOPE,
    TAU_P,
    TAU_S1,
    TAU_S2A,
    TAU_S3,
    TAU_S5,
)
from .synth import rng_for


def three_way(mean: float, lo: float, hi: float, tau: float) -> str:
    """A10: PASS if mean >= tau and lo > 0; FAIL if hi < tau; otherwise INCONCLUSIVE."""
    if mean >= tau and lo > 0:
        return "PASS"
    if hi < tau:
        return "FAIL"
    return "INCONCLUSIVE"


def non_inferior(lo: float, hi: float, margin: float) -> str:
    if lo > -margin:
        return "PASS"
    if hi < -margin:
        return "FAIL"
    return "INCONCLUSIVE"


def seed_boot(values: list[float | None], label: str, b: int = BOOT_B) -> dict[str, Any]:
    """A10 Track S: the mean over seeds and a 95% seed-level percentile bootstrap."""
    v = np.array([x for x in values if x is not None and np.isfinite(x)], float)
    if v.size == 0:
        return {"n": 0, "mean": None, "lo": None, "hi": None}
    rng = rng_for("protocol-v5", label, "seed-bootstrap")
    idx = rng.integers(0, v.size, (b, v.size))
    means = v[idx].mean(axis=1)
    lo, hi = np.percentile(means, CI_PCT)
    return {"n": int(v.size), "mean": round(float(v.mean()), 6), "lo": round(float(lo), 6),
            "hi": round(float(hi), 6), "values": [round(float(x), 6) for x in v]}


def _pk(r: dict[str, Any], method: str, kind: str = "new") -> float | None:
    if method == "system":
        return r["system"]["new"]["p_at_k"]
    v = r["methods"][method][kind]["p_at_k"]
    return None if v is None else float(v)


def _delta(r: dict[str, Any], a: str, b: str) -> float | None:
    x, y = _pk(r, a), _pk(r, b)
    return None if x is None or y is None else x - y


def gate_s(results: list[dict[str, Any]]) -> dict[str, Any]:
    """A14 Track S gates over a list of per-world results (dev or holdout seeds)."""
    by = {t: [r for r in results if r["world_type"] == t] for t in ("I", "N", "G", "IW")}
    g: dict[str, Any] = {}
    s1 = seed_boot([_delta(r, "M", "H*") for r in by["I"]], "S-1")
    g["S-1"] = {**s1, "rule": "three-way, tau 0.05", "verdict": _v3(s1, TAU_S1)}
    s2a = seed_boot([_delta(r, "M", "H*") for r in by["N"]], "S-2a")
    g["S-2a"] = {**s2a, "rule": "PASS if hi < 0.05; FAIL if mean >= 0.05 and lo > 0",
                 "verdict": _s2a(s2a)}
    s2b = seed_boot([_delta(r, "system", "H*") for r in by["N"]], "S-2b")
    g["S-2b"] = {**s2b, "rule": "non-inferiority, margin 0.02",
                 "verdict": "INCONCLUSIVE" if s2b["n"] == 0 else non_inferior(s2b["lo"], s2b["hi"], MARGIN_S2B)}
    s3a = seed_boot([_delta(r, "MG", "M") for r in by["G"] if "MG" in r["methods"]], "S-3a")
    g["S-3a"] = {**s3a, "rule": "three-way, tau 0.03", "verdict": _v3(s3a, TAU_S3)}
    s3b = seed_boot([_delta(r, "MG", "M") for r in by["I"] if "MG" in r["methods"]], "S-3b")
    g["S-3b"] = {**s3b, "rule": "PASS if hi < 0.03, otherwise FAIL",
                 "verdict": "INCONCLUSIVE" if s3b["n"] == 0 else ("PASS" if s3b["hi"] < TAU_S3 else "FAIL")}
    bss = seed_boot([r["methods"]["M"]["new"].get("bss") for r in by["I"]], "S-4-bss")
    slopes = [r["methods"]["M"]["new"].get("cal_slope") for r in by["I"]]
    slopes_f = [float(x) for x in slopes if x is not None]
    mean_slope = float(np.mean(slopes_f)) if slopes_f else None
    ok4 = bss["n"] > 0 and bss["lo"] > 0 and mean_slope is not None and S4_SLOPE[0] <= mean_slope <= S4_SLOPE[1]
    g["S-4"] = {"bss": bss, "mean_slope": None if mean_slope is None else round(mean_slope, 4),
                "rule": "PASS if BSS lo > 0 and mean slope in [0.8, 1.25]", "verdict": "PASS" if ok4 else "FAIL"}
    s5 = seed_boot([r["control"]["delta_vs_R"] for r in results], "S-5")
    g["S-5"] = {**s5, "rule": "PASS if hi < 0.03 (plus the future-perturbation unit test)",
                "verdict": "INCONCLUSIVE" if s5["n"] == 0 else ("PASS" if s5["hi"] < TAU_S5 else "FAIL"),
                # erratum E2 (05 Part B), descriptive only; the verdict above is the registered rule
                "descriptive_no_label_null": seed_boot(
                    [(r["control"].get("no_label_null") or {}).get("delta_vs_R_mean") for r in results], "S-5-null"),
                "descriptive_gate_minus_null": seed_boot(
                    [(r["control"].get("no_label_null") or {}).get("gate_minus_null") for r in results],
                    "S-5-gate-minus-null")}
    exc = sum(r["integrity"]["excluded_on_list"] for r in results)
    nocode = sum(r["integrity"]["decisions_without_code"] + r["integrity"]["excluded_rows_without_code"]
                 for r in results)
    size_err = sum(r["integrity"]["list_size_errors"] for r in results)
    g["S-6"] = {"excluded_on_list": exc, "decisions_without_code": nocode, "list_size_errors": size_err,
                "rule": "exact: both 0", "verdict": "PASS" if exc == 0 and nocode == 0 and size_err == 0 else "FAIL"}
    s7 = seed_boot([_delta(r, "M", "H*") for r in by["IW"]], "S-7")
    g["S-7"] = {**s7, "rule": "descriptive only", "verdict": "DESCRIPTIVE"}
    needed = ("S-1", "S-2a", "S-2b", "S-3a", "S-3b", "S-4", "S-5", "S-6")
    failed = [k for k in needed if g[k]["verdict"] != "PASS"]
    verdict = ("The method behaves as designed on synthetic known truth" if not failed
               else "Not shown on synthetic known truth: " + ", ".join(f"{k} {g[k]['verdict']}" for k in failed))
    return {"gates": g, "verdict": verdict, "all_pass": not failed, "seeds": {t: len(v) for t, v in by.items()},
            "label": "SYNTHETIC known-truth method test; never an accuracy figure"}


def _v3(s: dict[str, Any], tau: float) -> str:
    return "INCONCLUSIVE" if s["n"] == 0 else three_way(s["mean"], s["lo"], s["hi"], tau)


def _s2a(s: dict[str, Any]) -> str:
    if s["n"] == 0:
        return "INCONCLUSIVE"
    if s["hi"] < TAU_S2A:
        return "PASS"
    if s["mean"] >= TAU_S2A and s["lo"] > 0:
        return "FAIL"
    return "INCONCLUSIVE"


# ------------------------------------------------------------------------------------------- Track P

def _tally(res: dict[str, Any], name: str) -> dict[str, np.ndarray]:
    return {k: np.asarray(v, float) for k, v in res["tallies"][name].items()}


def cluster_boot(res: dict[str, Any], stat: Any, label: str, b: int = BOOT_B,
                 mask: np.ndarray | None = None) -> dict[str, Any]:
    """A10 Track P: resample locations with replacement; ``stat(weights)`` sums per-location tallies."""
    n = len(res["group_b_mask"])
    base = np.ones(n) if mask is None else mask.astype(float)
    point = stat(base)
    rng = rng_for("protocol-v5", label, "location-bootstrap")
    idx = np.flatnonzero(base > 0)
    vals = []
    for _ in range(b):
        w = np.bincount(rng.choice(idx, size=idx.size, replace=True), minlength=n).astype(float)
        v = stat(w)
        if v is not None and np.isfinite(v):
            vals.append(v)
    if point is None or not vals:
        return {"point": point, "lo": None, "hi": None, "n_boot": len(vals)}
    lo, hi = np.percentile(vals, CI_PCT)
    return {"point": round(float(point), 6), "lo": round(float(lo), 6), "hi": round(float(hi), 6),
            "n_boot": len(vals)}


def _pk_stat(res: dict[str, Any], name: str, field_tp: str = "tp", field_n: str = "picks_known") -> Any:
    t = _tally(res, name)

    def f(w: np.ndarray) -> float | None:
        n = float(w @ t[field_n])
        return float(w @ t[field_tp]) / n if n else None
    return f


def _diff(fa: Any, fb: Any) -> Any:
    def f(w: np.ndarray) -> float | None:
        a, b = fa(w), fb(w)
        return None if a is None or b is None else a - b
    return f


def gate_p(res: dict[str, Any], label: str = "track-p") -> dict[str, Any]:
    """A14 Track P gates on one confirmatory run (with per-location tallies)."""
    hs_new = res["h_star"]["new"]["method"]
    hs_full = res["h_star"]["full"]["method"]
    pos = res["methods"]["M"]["new"]["pos_known"]
    out: dict[str, Any] = {"h_star": {"new": hs_new, "full": hs_full},
                           "holdout_q_positives": pos, "label": "REAL PUBLIC DATA (ESMI), monitored locations only"}
    if pos < P_MIN_HOLDOUT_POSITIVES:
        out.update({"usable": False, "verdict": f"No claim: only {pos} positives in the holdout Q population "
                                                f"(registered minimum {P_MIN_HOLDOUT_POSITIVES})"})
        return out
    out["usable"] = True
    m_new, h_new = _pk_stat(res, "M|new"), _pk_stat(res, f"{hs_new}|new")
    p1 = cluster_boot(res, _diff(m_new, h_new), f"{label}|P-1")
    v1 = "INCONCLUSIVE" if p1["lo"] is None else three_way(p1["point"], p1["lo"], p1["hi"], TAU_P)
    se = np.asarray(res["calibration_rows"]["se"], float)
    se_ref = np.asarray(res["calibration_rows"]["se_ref"], float)

    def bss(w: np.ndarray) -> float | None:
        r = float(w @ se_ref)
        return 1.0 - float(w @ se) / r if r else None
    p2 = cluster_boot(res, bss, f"{label}|P-2")
    v2 = ("INCONCLUSIVE" if p2["lo"] is None else
          "PASS" if p2["lo"] > 0 else "FAIL" if p2["hi"] < 0 else "INCONCLUSIVE")
    sev_m = _pk_stat(res, "M|new", "sev_tp", "sev_pos")
    sev_h = _pk_stat(res, f"{hs_new}|new", "sev_tp", "sev_pos")
    p3 = cluster_boot(res, _diff(sev_m, sev_h), f"{label}|P-3")
    v3 = "INCONCLUSIVE" if p3["lo"] is None else non_inferior(p3["lo"], p3["hi"], MARGIN_P3)
    out["gates"] = {"P-1": {**p1, "statistic": "dP@K (M - H*), new-problem list", "rule": "three-way, tau 0.05",
                            "verdict": v1},
                    "P-2": {**p2, "statistic": "BSS(M), new-problem list", "rule": "PASS if lo > 0, FAIL if hi < 0",
                            "verdict": v2},
                    "P-3": {**p3, "statistic": "severe recall (M - H*)", "rule": "non-inferiority, margin 0.05",
                            "verdict": v3}}
    if v1 == "PASS" and v2 == "PASS" and v3 != "FAIL":
        out["verdict"] = "Supported at the monitored locations"
    elif v1 == "FAIL":
        out["verdict"] = "Not supported"
    else:
        out["verdict"] = "Not shown"
    desc: dict[str, Any] = {}
    desc["full_list"] = cluster_boot(res, _diff(_pk_stat(res, "M|full"), _pk_stat(res, f"{hs_full}|full")),
                                     f"{label}|full")
    ev = _diff(m_new, h_new)
    allh = _diff(_pk_stat(res, "M-all|new"), _pk_stat(res, "H*all|new"))
    desc["evening_minus_all_hours"] = cluster_boot(res, _diff(ev, allh), f"{label}|gap-specific")
    desc["all_hours_delta"] = cluster_boot(res, allh, f"{label}|all-hours")
    for m in ("V-LR", "Vrule", "S", "HS-LR", "MG", "Full", "HG-LR", "G-LR"):
        if f"{m}|new" in res["tallies"]:
            desc[f"{m}_minus_H*"] = cluster_boot(res, _diff(_pk_stat(res, f"{m}|new"), h_new), f"{label}|{m}")
    gb = np.asarray(res["group_b_mask"], bool)
    desc["group_b_only"] = cluster_boot(res, _diff(m_new, h_new), f"{label}|group-b", mask=gb)
    for share in ("K2.5%", "K10%"):
        desc[f"sensitivity_{share}"] = cluster_boot(
            res, _diff(_pk_stat(res, f"M|new|{share}"), _pk_stat(res, f"H*|new|{share}")), f"{label}|{share}")
    out["descriptive"] = desc
    gap_ok = desc["evening_minus_all_hours"]["lo"] is not None and desc["evening_minus_all_hours"]["lo"] > 0
    out["gap_specific_claim"] = ("allowed: the evening-minus-all-hours difference has lo > 0" if gap_ok else
                                 "not allowed: the renewable-gap framing is context only")
    return out
