"""Command line for flex v2 (SIMULATION ONLY).

    python -m urjasetu.flex2.cli calibrate          # deterministic context calibration + message-budget trigger
    python -m urjasetu.flex2.cli suite --seeds dev  # development suite on dev seeds 943001- (all scenarios)
    python -m urjasetu.flex2.cli suite --seeds holdout --confirm-holdout   # protocol-v2 holdout: run ONCE
    python -m urjasetu.flex2.cli demo --seed 943001 # one-seed operator bundle as JSON on stdout
    python -m urjasetu.flex2.cli scenarios
    python -m urjasetu.flex2.cli publish runs/flex2/<dir> --purpose holdout   # slim summary for docs/, on stdout

Everything is written through the safe writer to a new ``runs/flex2/<UTC>-<hex>/`` directory with a manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from typing import Any

from . import SIMULATION_LABEL
from .calibration import calibrate, trigger_for_budget
from .config import ARMS2, REGIMES, V2_CONTEXT, scenario2_with
from .demo import bundle2
from .economics import cost_tiers, evaluate11, population_counts
from .experiment import (
    CALIBRATION_SEEDS,
    CALIBRATION_VALIDATION_SEEDS,
    DEV_SEEDS,
    HOLDOUT_OTHER,
    HOLDOUT_S0,
    check_seeds,
    compact,
    run_experiment2,
    versions,
    write_experiment2,
)
from .hypotheses import THRESHOLDS, evaluate_all
from .scenarios import ADVISORY_ONLY_ARMS, CANONICAL2, all_names2, named2

CANON = CANONICAL2.name


def seeds_for(kind: str, scenario: str) -> tuple[list[int], str]:
    if kind == "dev":
        return (list(DEV_SEEDS) if scenario == CANON else list(DEV_SEEDS[:20])), "dev"
    if kind == "holdout":
        return (list(HOLDOUT_S0) if scenario == CANON else list(HOLDOUT_OTHER)), "holdout"
    raise ValueError("seeds must be dev or holdout")


def arms_for(name: str) -> tuple[str, ...]:
    return ADVISORY_ONLY_ARMS if name.startswith(("comp_", "sens_")) else ARMS2


def economics_for(res: dict[str, Any]) -> dict[str, Any]:
    out = {}
    pop = res["population_mean"]
    for arm, sm in res["summary"].items():
        if arm == "forecast_only":
            continue
        counts = population_counts(arm, sm["homes_messaged_mean"], pop["enrolled"], sm["device_control_users_mean"],
                                   sm["messages_sent_mean"]["SMS"], sm["messages_sent_mean"]["IVR"],
                                   sm["funnel_mean"]["delivered"])
        hours = sm["bridge_mean"].get("window_hours_dt_mean", 0.0)
        kw = sm["window_demand_reduction_kwh"]["mean"] / hours if hours > 0 else 0.0
        out[arm] = evaluate11(arm, counts, sm["bridge_mean"]["curtailed_kwh"], sm["bridge_mean"]["rebound_kwh"], kw,
                              sm["critical_kwh_all_improvement"]["mean"], sm["advice_days_mean"])
        out[arm]["cost_tiers"] = cost_tiers(counts["programme_homes"], counts["sms_sent"], counts["ivr_calls"])
    return out


def run_suite(kind: str, names: list[str], workers: int | None, tag: str) -> int:
    results = []
    for n in names:
        sc = named2(n)
        seeds, purpose = seeds_for(kind, sc.name)
        t0 = time.time()
        res = run_experiment2(sc, seeds, arms_for(sc.name), purpose=purpose, workers=workers)
        res["economics"] = economics_for(res)
        s = res["summary"]["curtail"]
        print(f"{sc.name:34s} {time.time() - t0:6.1f}s  A: CLHI-RG {s['improvement_k']['mean']:8.2f} "
              f"[{s['improvement_k']['ci95'][0]:.2f}, {s['improvement_k']['ci95'][1]:.2f}]  window "
              f"{s['window_demand_reduction_pct']['mean']:.2f}%  invariant failures {len(res['invariant_failures'])}",
              file=sys.stderr)
        results.append(res)
    by_name = {r["scenario_name"]: r for r in results}
    hyp = None
    if CANON in by_name:
        hyp = evaluate_all(by_name, by_name[CANON]["economics"]["curtail"])
    body = {"label": SIMULATION_LABEL, "seeds": kind, "versions": versions(), "thresholds": THRESHOLDS,
            "hypotheses": hyp, "results": [compact(r) for r in results]}
    path = write_experiment2(results, tag=tag or kind, extra={
        "summary_compact.json": json.dumps(body, indent=1, sort_keys=True, default=float)})
    print(f"wrote {path}", file=sys.stderr)
    if hyp:
        for k, v in hyp.items():
            print(f"{k}: {v['verdict']}", file=sys.stderr)
    return 0


PUBLISH_ECONOMICS = ("V0_canonical_fixed_roster", "V1_quota_credit_hypothetical", "V2_dcl_slots_G1",
                     "V6_local_overload_no_deficit", "V8_weak_dt_fixed_roster")


def publish(run_dir: str, purpose: str) -> str:
    """The slim summary committed as ``docs/prototype/results/flex2_<purpose>_summary.json``, returned as text (the CLI
    prints it; this module writes nothing). The run directory's manifest must verify, so a published summary always
    traces to an intact run; a holdout summary must also come from a clean, committed tree."""
    from pathlib import Path

    from ..lab.safe_io import verify_manifest
    rd = Path(run_dir)
    ok, why = verify_manifest(rd, required=("summary_compact.json",))
    if not ok:
        raise ValueError(f"{run_dir}: {why}")
    manifest_bytes = (rd / "MANIFEST.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    body = json.loads((rd / "summary_compact.json").read_text())
    if body.get("seeds") != purpose:
        raise ValueError(f"{run_dir} ran on {body.get('seeds')!r} seeds, not {purpose!r}")
    if purpose == "holdout" and (manifest.get("git") or {}).get("git_dirty") is not False:
        raise ValueError(f"{run_dir}: a holdout summary must come from a clean, committed tree")
    for r in body["results"]:
        r["description"] = r["scenario"].get("description", "")
        r.pop("scenario", None)
        if r["scenario_name"] not in PUBLISH_ECONOMICS:
            r.pop("economics", None)
    body["source"] = {"run_dir": str(run_dir), "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                      "git": manifest.get("git"), "purpose": purpose,
                      "slimmed": "scenario bodies omitted (rebuild with urjasetu.flex2.scenarios.named2(name)); "
                                 "economics kept for V0, V1, V2, V6, V8; full per-scenario files stay in the run "
                                 "directory"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), default=float) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="urjasetu.flex2", description=SIMULATION_LABEL)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("calibrate")
    e = sub.add_parser("suite")
    e.add_argument("--seeds", default="dev", choices=("dev", "holdout"))
    e.add_argument("--scenario", action="append", help="scenario name (repeatable); default: the full suite")
    e.add_argument("--workers", type=int, default=None)
    e.add_argument("--tag", default="")
    e.add_argument("--confirm-holdout", action="store_true", help="required with --seeds holdout (run once)")
    dm = sub.add_parser("demo")
    dm.add_argument("--scenario", default=CANON)
    dm.add_argument("--seed", type=int, default=DEV_SEEDS[0])
    dm.add_argument("--day", type=int, default=None)
    dm.add_argument("--regime", choices=REGIMES, default=None, help="override the scenario's shedding regime")
    dm.add_argument("--compliance", type=float, default=None, help="override P(act | understood), 0-1")
    sub.add_parser("scenarios")
    p = sub.add_parser("publish", help="slim summary of a verified suite run, printed for docs/prototype/results/")
    p.add_argument("run_dir")
    p.add_argument("--purpose", required=True, choices=("dev", "holdout"))
    args = ap.parse_args(argv)
    if args.cmd == "scenarios":
        print("\n".join(all_names2()))
        return 0
    if args.cmd == "publish":
        try:
            text = publish(args.run_dir, args.purpose)
        except (OSError, ValueError, KeyError) as e:
            print(f"refusing: {e}", file=sys.stderr)
            return 2
        sys.stdout.write(text)
        return 0
    if args.cmd == "demo":
        check_seeds([args.seed], "interactive")
        sc = named2(args.scenario)
        over: dict[str, Any] = {}
        if args.regime:
            over["regime"] = {"mode": args.regime}
        if args.compliance is not None:
            over["advisory"] = {"compliance": args.compliance}
        print(json.dumps(bundle2(scenario2_with(sc, over) if over else sc, args.seed, args.day), default=float))
        return 0
    if args.cmd == "calibrate":
        rep = calibrate(CALIBRATION_SEEDS, CALIBRATION_VALIDATION_SEEDS)
        rep["message_budget_trigger"] = trigger_for_budget(V2_CONTEXT, CALIBRATION_SEEDS, 8.0)
        rep["selected_equals_committed"] = all(
            abs(rep["selected_params"][k] - float(getattr(V2_CONTEXT, k))) < 1e-12 for k in rep["selected_params"])
        rep["label"] = SIMULATION_LABEL
        from ..lab.provenance import environment_record, git_record
        from ..lab.safe_io import new_output_dir
        with new_output_dir("flex2") as d:  # a safe_io SafeDir: the repo's raw-write scan accepts `d.write_text(`
            d.write_text("calibration.json", json.dumps(rep, indent=1, default=float))
            d.write_manifest({"label": SIMULATION_LABEL, "tag": "calibration", "versions": versions(),
                              "git": git_record(), "environment": environment_record()})
        print(json.dumps({k: rep[k] for k in ("selected_params", "start_objective", "selected_objective",
                                               "selected_equals_committed")}, indent=1), file=sys.stderr)
        print(f"wrote {d.path}", file=sys.stderr)
        return 0
    if args.seeds == "holdout" and not args.confirm_holdout:
        print("refusing: the protocol-v2 holdout is run once from a frozen, committed tree; pass --confirm-holdout",
              file=sys.stderr)
        return 2
    if args.seeds == "holdout":
        from ..lab.provenance import git_record
        if git_record().get("git_dirty") is not False:
            print("refusing: the holdout must run from a clean, committed (frozen) tree", file=sys.stderr)
            return 2
    names = args.scenario or all_names2()
    return run_suite(args.seeds, names, args.workers, args.tag)


if __name__ == "__main__":
    raise SystemExit(main())
