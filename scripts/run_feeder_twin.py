"""Run a year of the reliability study's fleets through a power flow on an assumed feeder. See urjasetu.feeder_twin.

Needs the prepared eMARC, ESMI and IEX files, and data/esmi/hourly_voltage.csv from scripts/prepare_esmi_voltage.py.
Output: data/reliability/feeder_twin.json, shown by the demo, API and console. Takes roughly 2 to 3 hours on 10 cores if the machine stays awake.

Run:
    python scripts/run_feeder_twin.py
    python scripts/run_feeder_twin.py --seeds 1 --hours 200   # quick check; do not quote its figures
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

# One process per case, so numeric libraries should not also start threads of their own.
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from run_reliability_study import STUDY_END, STUDY_START, fleet_inputs, load_study_data  # noqa: E402

from urjasetu import feeder_twin as ft  # noqa: E402
from urjasetu.pipeline import ESMI_VOLTAGE, FEEDER_TWIN, N_HOUSEHOLDS  # noqa: E402
from urjasetu.reliability import NO_COORDINATION, URJASETU, FleetInputs, Scenario, ShedPolicy, simulate, summarise  # noqa: E402
from urjasetu.schemas import SafetyConfig  # noqa: E402

DESIGNS = (ft.TYPICAL, ft.WEAK)


def solve_base(job: dict) -> tuple:
    hours = ft.solve(ft.build_network(job["design"], N_HOUSEHOLDS), job["load"], job["head"], job["off"])
    return job, hours


def solve_case(job: dict) -> tuple:
    hours = ft.solve(ft.build_network(job["design"], N_HOUSEHOLDS), job["load"], job["head"], job["off"], reuse=job["reuse"])
    return job, hours


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--hours", type=int, default=None, help="first N study hours only, for a quick check")
    args = ap.parse_args()
    began = time.time()

    data = load_study_data(began)
    voltage = pd.read_csv(ESMI_VOLTAGE, index_col=0, parse_dates=True)
    quiet = data.quiet_recharge.recharge_hours
    default = Scenario("urjasetu_default", SafetyConfig(), recharge_hours=quiet, recharge_sooner_if_risky=True)
    backup_first = Scenario("backup_first", SafetyConfig(), recharge_hours=quiet, recharge_sooner_if_risky=True, shed=ShedPolicy())
    scenarios = (URJASETU, default, backup_first)

    base_jobs, case_jobs = [], []
    heads = {}
    for group, locations in data.groups.items():
        for seed in range(args.seeds):
            households, common = fleet_inputs(data, locations, seed)
            inp = FleetInputs(households=households, **common)
            keep = inp.index >= inp.study_start
            study_index = inp.index[keep]
            feeder_kw = data.feeder["net_load_kw"].reindex(study_index).to_numpy()
            seen = np.where(~np.isnan(feeder_kw))[0][: args.hours]  # hours with no feeder reading are skipped, as in the study
            stress = data.stress["stress"].reindex(study_index).fillna(False).to_numpy(dtype=bool)[seen]
            head = ft.head_voltage(voltage, locations, study_index[seen])
            heads[group] = float(np.median(head))
            fallback = np.tile(feeder_kw / N_HOUSEHOLDS, (N_HOUSEHOLDS, 1))[:, seen]
            actual = inp.actual.to_numpy(dtype=float).T[:, keep][:, seen]
            zones = [inp.zone_of[h.household_id] for h in households]
            off = inp.outage[zones].to_numpy(dtype=bool).T[:, keep][:, seen]
            base = simulate(inp, NO_COORDINATION)
            base_charge = base.charge_kwh[:, keep][:, seen]
            zero = np.zeros_like(actual)
            base_load = ft.home_loads(actual, fallback, zero, zero, zero, off)
            common_job = dict(group=group, seed=seed, stress=stress, head=head, off=off)
            base_jobs += [dict(common_job, design=design, scenario=NO_COORDINATION.name, load=base_load) for design in DESIGNS]
            for scenario in scenarios:
                run = simulate(inp, scenario)
                load = ft.home_loads(actual, fallback, run.shifted[:, keep][:, seen], run.charge_kwh[:, keep][:, seen], base_charge, off)
                case_jobs += [dict(common_job, design=design, scenario=scenario.name, load=load) for design in DESIGNS]
            print(f"{group} fleet {seed} simulated, {time.time() - began:.0f}s", flush=True)

    rows: dict = {}
    base_results: dict = {}
    with ProcessPoolExecutor() as pool:
        for done, (job, hours) in enumerate(pool.map(solve_base, base_jobs), start=1):
            key = (job["group"], job["design"].name, job["seed"])
            base_results[key] = (job["load"], hours)
            rows.setdefault(job["group"], {}).setdefault(job["design"].name, {}).setdefault(job["scenario"], {})[job["seed"]] = ft.metrics(hours, job["stress"])
            print(f"base {done}/{len(base_jobs)} {key}, {time.time() - began:.0f}s", flush=True)
        for job in case_jobs:
            job["reuse"] = base_results[(job["group"], job["design"].name, job["seed"])]
        for done, (job, hours) in enumerate(pool.map(solve_case, case_jobs), start=1):
            rows[job["group"]][job["design"].name].setdefault(job["scenario"], {})[job["seed"]] = ft.metrics(hours, job["stress"])
            print(f"case {done}/{len(case_jobs)} {job['group']} {job['design'].name} {job['scenario']} fleet {job['seed']}, {time.time() - began:.0f}s", flush=True)

    groups = {}
    for group, by_design in rows.items():
        designs = {}
        for design in DESIGNS:
            by_scenario = by_design[design.name]
            summary = {
                name: summarise([{**row, **ft.changes(row, by_scenario[NO_COORDINATION.name][seed])} for seed, row in sorted(per_seed.items())])
                for name, per_seed in by_scenario.items()
            }
            designs[design.name] = {"design": ft.design_summary(design, N_HOUSEHOLDS), "scenarios": summary}
        groups[group] = {"median_supply_voltage_v": heads[group], "designs": designs}

    from urjasetu.lab.safe_io import write_new_file

    write_new_file(FEEDER_TWIN, json.dumps({
        "start": str(STUDY_START.date()),
        "end": str(STUDY_END.date()),
        "fleets": args.seeds,
        "homes": N_HOUSEHOLDS,
        "partial_hours": args.hours,
        "low_voltage_limit_v": ft.LOW_VOLTAGE_LIMIT_V,
        "declared_v": ft.DECLARED_V,
        "power_factor": ft.POWER_FACTOR,
        "watch_percent": ft.OVERLOAD_WATCH_PERCENT,
        "quiet_hours": list(quiet),
        "groups": groups,
    }, indent=1))
    print(f"wrote {FEEDER_TWIN}, {time.time() - began:.0f}s")


if __name__ == "__main__":
    main()
