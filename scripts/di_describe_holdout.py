"""Phase 5 DESCRIPTIVE figures from the protocol-v5 Track S holdout run (SYNTHETIC). Never a gate.

HONESTY NOTES
- Reads one finished run directory (its ``results.json``) after its ``MANIFEST.json`` verifies, and only a clean-tree
  holdout run. It re-runs nothing, builds no world and touches no seed.
- Every figure here was computed after the holdout and is descriptive. The registered verdicts are the gates in the
  run's ``gate.json`` and in ``docs/phase5/results/di_holdout_summary.json``; nothing here changes them.
- Intervals are 95% seed-level bootstraps (B = 2000) from the frozen ``urjasetu.di.gate.seed_boot``, each with its
  own label, so they are reproducible and independent of the gates' random streams.
- The worlds are SYNTHETIC known-truth worlds with ASSUMED parameters, not ESMI, utility or customer data. A "find" is
  a next-week evening interruption at a listed location, not a confirmed defect (``docs/phase5/07`` §5.5).

    .venv/bin/python scripts/di_describe_holdout.py runs/di/<holdout dir> \
        > docs/phase5/results/di_holdout_descriptive.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

from urjasetu.di.gate import seed_boot

TYPES = ("I", "N", "G", "IW")
HOLDOUT_TAG = "protocol-v5-holdout"
METRICS = ("p_at_k", "prevalence", "recall", "false_alerts_per_100", "severe_recall", "auprc", "bss", "cal_slope",
           "cal_intercept", "visits_per_finding")
COUNTS = ("picks", "picks_known", "tp", "pos_known", "sev_tp", "sev_pos")
COEF_MODELS = ("M|new", "H-LR|new", "MG|new")
SUBGROUP_ATTRS = ("area", "region", "connection", "coverage_tercile")


def _num(x: Any) -> float | None:
    return float(x) if isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x) else None


def _r(x: float | None, d: int = 6) -> float | None:
    return None if x is None else round(x, d)


def _mean(values: list[Any]) -> float | None:
    v = [y for y in (_num(x) for x in values) if y is not None]
    return _r(float(np.mean(v))) if v else None


def _range(values: list[Any]) -> list[float | None]:
    v = [y for y in (_num(x) for x in values) if y is not None]
    return [_r(min(v)), _r(max(v))] if v else [None, None]


def _boot(values: list[Any], label: str) -> dict[str, float | None]:
    b = seed_boot([_num(x) for x in values], label)
    return {k: _r(_num(b.get(k))) for k in ("mean", "lo", "hi")}


def _stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {k: _mean([r.get(k) for r in rows]) for k in METRICS}
    out["lead_median_h_mean_of_world_medians"] = _mean([(r.get("lead_h") or {}).get("median") for r in rows])
    out["lead_share_ge48_mean"] = _mean([(r.get("lead_h") or {}).get("share_ge48") for r in rows])
    out["earliness_weeks_mean"] = _mean([(r.get("earliness_weeks") or {}).get("mean") for r in rows])
    out["cal_slope_range_over_worlds"] = _range([r.get("cal_slope") for r in rows])
    out["cal_intercept_range_over_worlds"] = _range([r.get("cal_intercept") for r in rows])
    out["pooled"] = {k: int(sum(int(r.get(k) or 0) for r in rows)) for k in COUNTS}
    return out


def describe_type(ws: list[dict[str, Any]], t: str) -> dict[str, Any]:
    def new(w: dict[str, Any], m: str) -> dict[str, Any]:
        return dict(w["system"]["new"]) if m == "system" else dict(w["methods"][m]["new"])

    def diff(metric: str, a: str, b: str) -> list[float | None]:
        out = []
        for w in ws:
            x, y = _num(new(w, a).get(metric)), _num(new(w, b).get(metric))
            out.append(None if x is None or y is None else x - y)
        return out

    methods = sorted(ws[0]["methods"])
    row: dict[str, Any] = {"worlds": len(ws)}
    row["new_list"] = {m: _stats([new(w, m) for w in ws]) for m in [*methods, "system"]}
    row["full_list_p_at_k"] = {m: _mean([w["methods"][m]["full"]["p_at_k"] for w in ws]) for m in methods}
    row["intervals"] = {
        "M_minus_Hstar": _boot(diff("p_at_k", "M", "H*"), f"desc07-M-Hstar-{t}"),
        "system_minus_Hstar": _boot(diff("p_at_k", "system", "H*"), f"desc07-sys-Hstar-{t}"),
        "M_minus_HLR": _boot(diff("p_at_k", "M", "H-LR"), f"desc-M-HLR-{t}"),
        "HLR_minus_Hstar": _boot(diff("p_at_k", "H-LR", "H*"), f"desc-HLR-Hstar-{t}"),
        "MG_minus_M": _boot(diff("p_at_k", "MG", "M"), f"desc07-MG-M-{t}"),
        "severe_recall_M_minus_Hstar": _boot(diff("severe_recall", "M", "H*"), f"desc-sev-{t}"),
        "false_alerts_M_minus_Hstar": _boot(diff("false_alerts_per_100", "M", "H*"), f"desc-fa-{t}"),
        "full_list_M_minus_Hstar": _boot([w["methods"]["M"]["full"]["p_at_k"] - w["methods"]["H*"]["full"]["p_at_k"]
                                          for w in ws], f"desc-full-{t}"),
        "allhours_Mall_minus_Hstar_all": _boot([w["all_hours"]["M-all"]["new"]["p_at_k"]
                                                - w["all_hours"]["H*all"]["new"]["p_at_k"] for w in ws],
                                               f"desc-allhours-{t}"),
        "evening_minus_allhours": _boot([(w["methods"]["M"]["new"]["p_at_k"] - w["methods"]["H*"]["new"]["p_at_k"])
                                         - (w["all_hours"]["M-all"]["new"]["p_at_k"]
                                            - w["all_hours"]["H*all"]["new"]["p_at_k"]) for w in ws],
                                        f"desc-ev-minus-all-{t}"),
        "bss_M": _boot([w["methods"]["M"]["new"]["bss"] for w in ws], f"desc07-bss-{t}"),
    }
    for k in ("K2.5%", "K10%"):
        row["intervals"][f"{k}_M_minus_Hstar"] = _boot(
            [w["sensitivity"][k]["M"]["new"]["p_at_k"] - w["sensitivity"][k]["H*"]["new"]["p_at_k"] for w in ws],
            f"desc-{k}-{t}")
    row["sensitivity_p_at_k"] = {k: {m: _mean([w["sensitivity"][k][m]["new"]["p_at_k"] for w in ws])
                                     for m in ("H*", "M")} for k in ("K2.5%", "K10%")}
    c = [w["control"] for w in ws]
    row["s5_controls"] = {
        "reference": "the new-list prevalence (the expected P@K of a random order), as the engine computes S-5",
        "all_rows_minus_prevalence_mean": _mean([x["delta_vs_R"] for x in c]),
        "within_weeks_minus_prevalence_mean": _mean([x["delta_vs_R_within_weeks_descriptive"] for x in c]),
        "no_label_null_minus_prevalence_mean": _mean([(x.get("no_label_null") or {}).get("delta_vs_R_mean")
                                                      for x in c]),
        "all_rows_minus_realised_R_mean": _mean([x["M_permuted_all_rows_new"]["p_at_k"]
                                                 - w["methods"]["R"]["new"]["p_at_k"] for x, w in zip(c, ws, strict=True)]),
        "within_weeks_minus_realised_R_mean": _mean([x["M_permuted_within_weeks_new"]["p_at_k"]
                                                     - w["methods"]["R"]["new"]["p_at_k"]
                                                     for x, w in zip(c, ws, strict=True)]),
    }
    ab = [w["abstention"] for w in ws]
    row["abstention"] = {k: _mean([a.get(k) for a in ab]) for k in (
        "eligible_share", "quiet_share", "defer_to_history_weeks", "calibration_degraded_weeks",
        "wide_band_share_q", "out_of_range_share_q", "wide_band_share_picks", "out_of_range_share_picks")}
    row["exclusion_rates"] = {k: _mean([a["rates_of_location_weeks"][k] for a in ab])
                              for k in sorted(ab[0]["rates_of_location_weeks"])}
    row["sizes"] = {k: _mean([w["sizes"].get(k) for w in ws]) for k in sorted(ws[0]["sizes"])
                    if _num(ws[0]["sizes"].get(k)) is not None}
    sub: dict[str, Any] = {}
    for attr in SUBGROUP_ATTRS:
        for g in sorted(ws[0]["subgroups"].get(attr, {})):
            vals = [w["subgroups"][attr][g]["M"]["p_at_k"] - w["subgroups"][attr][g]["H*"]["p_at_k"]
                    for w in ws if w["subgroups"][attr][g].get("reported")]
            sub[f"{attr}:{g}"] = {"worlds_reported": len(vals), "M_minus_Hstar_mean": _mean(vals)}
    row["subgroups"] = sub
    choice: dict[str, int] = {}
    for w in ws:
        choice[w["h_star"]["new"]["method"]] = choice.get(w["h_star"]["new"]["method"], 0) + 1
    row["h_star_choice_new"] = dict(sorted(choice.items()))
    coef: dict[str, Any] = {}
    for key in COEF_MODELS:
        names = sorted({f for w in ws for f in (w["models"].get(key) or {}).get("coef", {})})
        coef[key] = {f: _mean([(w["models"].get(key) or {}).get("coef", {}).get(f) for w in ws]) for f in names}
    row["mean_standardised_coefficients"] = coef
    return row


def describe(run_dir: Path) -> dict[str, Any]:
    from urjasetu.lab.safe_io import verify_manifest

    manifest_bytes = (run_dir / "MANIFEST.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    ok, why = verify_manifest(run_dir, required=("results.json",))
    if not ok:
        raise ValueError(f"{run_dir}: {why}")
    if manifest.get("tag") != HOLDOUT_TAG or (manifest.get("git") or {}).get("git_dirty") is not False:
        raise ValueError(f"{run_dir}: not a clean-tree protocol-v5 holdout run")
    results = json.loads((run_dir / "results.json").read_text())
    script = Path(__file__).read_bytes()
    return {
        "label": "SYNTHETIC - DESCRIPTIVE, computed after the protocol-v5 Track S holdout; never a gate",
        "purpose": "holdout-descriptive",
        "unit": "mean over the worlds of each type; P@K is the share of picks with a known label that had a next-week "
                "evening interruption; false alerts per 100 population location-weeks; lead time in hours",
        "note": "Gate verdicts are in gate.json and di_holdout_summary.json. Intervals: seed_boot, B = 2000, own labels",
        "versions": manifest.get("versions"),
        "source": {"run_dir": str(run_dir), "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                   "file_check": "manifest SHA-256 verified", "git": manifest.get("git"),
                   "script": "scripts/di_describe_holdout.py", "script_sha256": hashlib.sha256(script).hexdigest()},
        "types": {t: describe_type([w for w in results if w["dataset"]["world_type"] == t], t) for t in TYPES},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("run_dir", help="the protocol-v5 holdout run directory, e.g. runs/di/<UTC>-<hex>")
    args = ap.parse_args(argv)
    try:
        out = describe(Path(args.run_dir))
    except (OSError, ValueError, KeyError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(out, indent=1, sort_keys=True, allow_nan=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
