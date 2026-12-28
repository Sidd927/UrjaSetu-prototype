"""Command line for the flex lab (SIMULATION ONLY).

    python -m urjasetu.flex.cli calibrate              # context statistics vs MSLDC Sep-2026 targets (dev seeds)
    python -m urjasetu.flex.cli experiment --seeds dev  # paired experiment, canonical scenario, dev seeds
    python -m urjasetu.flex.cli experiment --seeds holdout --all   # the confirmatory suite (run once, frozen commit)
    python -m urjasetu.flex.cli demo --seed 910001      # one-seed bundle as JSON on stdout
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

from . import SIMULATION_LABEL
from .config import ARMS
from .context import calibration_report
from .demo import bundle
from .economics import evaluate
from .experiment import DEV_SEEDS, HOLDOUT_OTHER, HOLDOUT_S0, run_experiment, write_experiment
from .scenarios import DOSE_SHARES, SENSITIVITIES, all_names, named

PRIMARY_ARMS = ("stagger", "solar_window", "coordinated", "advisory", "hybrid")


def _seeds(kind: str, scenario: str) -> list[int]:
    if kind == "dev":
        return list(DEV_SEEDS)
    if kind == "holdout":
        return list(HOLDOUT_S0 if scenario == "S0_canonical" else HOLDOUT_OTHER)
    a, b = (int(x) for x in kind.split("-"))
    return list(range(a, b + 1))


def compact(res: dict[str, Any]) -> dict[str, Any]:
    """The committed form of a result: summary + per-seed effects (no per-seed metric dumps)."""
    per = [{"seed": s["seed"], "world": s["world_fingerprint"],
            "effect_k": {a: round(p["effect_k"], 3) for a, p in s["paired"].items()},
            "readiness_harm_hh": {a: round(p["readiness_harm_hh"], 3) for a, p in s["paired"].items()},
            "baseline_clhi_rg_k": round(s["arms"]["baseline"]["clhi_rg_k"], 3)} for s in res["per_seed"]]
    return {k: v for k, v in res.items() if k != "per_seed"} | {"per_seed": per}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="urjasetu.flex", description=SIMULATION_LABEL)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate")
    c.add_argument("--seeds", default="dev")
    e = sub.add_parser("experiment")
    e.add_argument("--seeds", default="dev", help="dev | holdout | A-B")
    e.add_argument("--scenario", action="append", help="scenario name (repeatable); default canonical")
    e.add_argument("--all", action="store_true", help="S0-S6, dose sweep and sensitivities")
    e.add_argument("--workers", type=int, default=None)
    e.add_argument("--tag", default="")
    d = sub.add_parser("demo")
    d.add_argument("--scenario", default="S0_canonical")
    d.add_argument("--seed", type=int, default=DEV_SEEDS[0])
    d.add_argument("--arm", default="coordinated", choices=[a for a in ARMS if a != "baseline"])
    d.add_argument("--day", type=int, default=None)
    sub.add_parser("scenarios")
    args = ap.parse_args(argv)

    if args.cmd == "scenarios":
        print("\n".join(all_names()))
        return 0
    if args.cmd == "calibrate":
        rep = calibration_report(named("S0").context, _seeds(args.seeds, "S0_canonical"))
        print(json.dumps(rep, indent=1, default=float))
        return 0
    if args.cmd == "demo":
        print(json.dumps(bundle(named(args.scenario), args.seed, args.arm, args.day), default=float))
        return 0

    names = args.scenario or ["S0_canonical"]
    if args.all:
        names = (["S0_canonical", "S1_today_fleet", "S2_roster_no_credit", "S3_night_fault_stress",
                  "S4_cloudy_monsoon", "S5_weak_dt_midday", "S6_comms_degraded"]
                 + [f"dose_{s:.2f}" for s in DOSE_SHARES] + [f"sens_{k}" for k in SENSITIVITIES])
    results = []
    for n in names:
        sc = named(n)
        arms = ARMS if n.startswith("S") else ("baseline", *PRIMARY_ARMS)
        t0 = time.time()
        res = run_experiment(sc, _seeds(args.seeds, sc.name), arms, workers=args.workers)
        s = res["summary"]["coordinated"]
        print(f"{sc.name:28s} {time.time() - t0:6.1f}s  coordinated E={s['effect_k_mean']:8.2f} "
              f"CI=[{s['effect_k_ci95'][0]:.2f}, {s['effect_k_ci95'][1]:.2f}]  invariant failures="
              f"{len(res['invariant_failures'])}", file=sys.stderr)
        days = res["per_seed"][0]["arms"]["baseline"]["blocks"] / 96
        res["economics"] = {a: evaluate(res["summary"][a], a, gap_days_per_month=_gap_days(sc, res["seeds"]),
                                        n_homes=res["per_seed"][0]["arms"]["baseline"]["n_homes"])
                            for a in res["summary"]}
        res["season_days"] = days
        results.append(res)
    body = {"label": SIMULATION_LABEL, "seeds": args.seeds, "results": [compact(r) for r in results]}
    path = write_experiment(results, tag=args.tag or f"{args.seeds}",
                            extra={"summary_compact.json": json.dumps(body, indent=1, sort_keys=True, default=float)})
    print(f"wrote {path}", file=sys.stderr)
    return 0


def _gap_days(sc: Any, seeds: list[int]) -> float:
    from .context import make_context

    vals = [float(make_context(sc.context, s, sc.season_days).fc_gap_day.sum()) for s in seeds[:5]]
    return sum(vals) / len(vals) * 30.0 / sc.season_days


if __name__ == "__main__":
    raise SystemExit(main())
