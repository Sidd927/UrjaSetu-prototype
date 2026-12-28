"""Replay a year of real outages against the fleet with and without UrjaSetu. See urjasetu.reliability.

Needs the prepared eMARC, ESMI and IEX files. Output: data/reliability/study.json, shown by the demo, API and console.
Takes several minutes.

Run:
    python scripts/run_reliability_study.py
    python scripts/run_reliability_study.py --seeds 2   # quick check
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu import outage_risk as orisk
from urjasetu.fleet_simulator import generate_fleet
from urjasetu.forecast import QuantileForecaster, build_features
from urjasetu.grid_stress import load_iex_dam_hourly, plan_day_targets, stress_flags
from urjasetu.measurement import assign_meters, usual_load
from urjasetu.pipeline import (
    DEMO_DISTRICT,
    EMARC_FEEDER,
    EMARC_HOMES,
    ESMI_HOURLY,
    FLEET_AVAILABILITY,
    IEX_XLSX,
    N_HOUSEHOLDS,
    N_ZONES,
    RELIABILITY_STUDY,
    THRESHOLD_QUANTILE,
    _district_locations,
)
from urjasetu.reliability import (
    NO_COORDINATION,
    NO_SAFETY_RULES,
    URJASETU,
    URJASETU_SOLAR,
    FleetInputs,
    Scenario,
    ShedPolicy,
    compare,
    quiet_hours,
    simulate,
    summarise,
)
from urjasetu.schemas import SafetyConfig

STUDY_START = pd.Timestamp("2018-07-01")
STUDY_END = pd.Timestamp("2019-06-30 23:00")
SPINUP_DAYS = 7
RISK_HISTORY_DAYS = 120
MIN_COVERAGE = 0.8
METER_COVERAGE = 0.6  # a meter with no reading in an hour simply cannot be called, so gaps only reduce the benefit
HARSH_QUANTILE = 0.75
HARD_LOAD_FACTOR = 2.0  # hard case: homes back up twice the assumed load...
HARD_CAPACITY_FACTOR = 0.7  # ...on batteries that have aged to 70% of rated capacity
EXTRA_BATTERY_FACTOR = 1.5  # yardstick for shedding: what buying half as much battery again would do
PROMPTED_COMPLIANCE = 0.5  # planning value for asking by call or SMS; nobody has measured it
CRITICAL_SHARES = (0.25, 0.6)  # either side of ShedPolicy's 0.4


def walk_forward_forecast(feeder: pd.DataFrame, study: pd.DatetimeIndex) -> pd.DataFrame:
    """Each month is predicted by a model trained only on earlier months."""
    feats = build_features(feeder)
    parts = []
    for month, _ in pd.Series(0, index=study).groupby(study.to_period("M")):
        start = month.to_timestamp()
        test = feats[(feats.index >= start) & (feats.index < start + pd.offsets.MonthBegin(1))]
        if len(test):
            parts.append(QuantileForecaster.fit(feats[feats.index < start], seed=0).predict(test))
    return pd.concat(parts)


def plan_targets(pred: pd.DataFrame, threshold_kw: float, stress: pd.DataFrame, opted_in: int) -> list:
    cfg = SafetyConfig()
    targets = []
    for _, day in pred.groupby(pred.index.normalize()):
        budget = opted_in * FLEET_AVAILABILITY * float(day["p50"].mean()) / N_HOUSEHOLDS
        targets += plan_day_targets(day, threshold_kw, budget, stress, min_target_kwh=cfg.min_dispatchable_kwh)
    return targets


def zone_inputs(esmi: pd.DataFrame, locations: list[str], index: pd.DatetimeIndex, seed: int) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Outage and out-of-sample risk per zone for one random draw of locations."""
    history_index = pd.date_range(STUDY_START - pd.Timedelta(days=RISK_HISTORY_DAYS), STUDY_END, freq="h")
    hist = orisk.esmi_replay_history(esmi, history_index, N_ZONES, seed, min_coverage=MIN_COVERAGE, locations=locations, same_dates=True)
    feats = orisk.build_features(hist, require_label=False)
    train_end = STUDY_START - pd.Timedelta(hours=orisk.HORIZON_H)
    model = orisk.OutageRiskModel.fit(feats[feats.index < train_end].dropna(subset=["y"]), seed=seed)
    risk = {zone: model.predict_risk(g.reindex(index)) for zone, g in feats.groupby("zone")}
    outage = hist.pivot(columns="zone", values="outage").reindex(index).fillna(0).astype(bool)
    return outage, pd.DataFrame(risk).reindex(index).fillna(0.0), hist.groupby("zone")["esmi_location"].first().tolist()


@dataclass
class StudyData:
    feeder: pd.DataFrame
    meters: pd.DataFrame
    usual: pd.DataFrame
    esmi: pd.DataFrame
    study: pd.DatetimeIndex
    index: pd.DatetimeIndex
    threshold_kw: float
    quiet_recharge: Scenario
    pred: pd.DataFrame
    stress: pd.DataFrame
    groups: dict[str, list[str]]
    rates: pd.DataFrame


def load_study_data(began: float) -> StudyData:
    feeder = pd.read_csv(EMARC_FEEDER, index_col=0, parse_dates=True)
    feeder = feeder[feeder.index <= STUDY_END]
    meters = pd.read_csv(EMARC_HOMES, index_col=0, parse_dates=True)
    esmi = orisk.load_esmi_hourly_csv(str(ESMI_HOURLY))
    price = load_iex_dam_hourly(str(IEX_XLSX))
    study = pd.date_range(STUDY_START, STUDY_END, freq="h")
    threshold_kw = float(feeder.loc[feeder.index < STUDY_START, "net_load_kw"].quantile(THRESHOLD_QUANTILE))
    # Fixed from pre-study load before any scenario runs, so this rule cannot be tuned to the result.
    quiet = quiet_hours(feeder.loc[feeder.index < STUDY_START, "net_load_kw"].dropna())
    pred = walk_forward_forecast(feeder, study)
    stress = stress_flags(price[price.index >= STUDY_START - pd.Timedelta(days=30)]).reindex(study)
    print(f"forecast ready, {time.time() - began:.0f}s; threshold {threshold_kw:.1f} kW", flush=True)

    window = esmi[(esmi.index >= STUDY_START) & (esmi.index <= STUDY_END)]
    rates = window.groupby("zone")["outage"].agg(["mean", "size"])
    rates = rates[rates["size"] / len(study) >= MIN_COVERAGE]
    groups = {
        "pune": sorted(set(_district_locations(DEMO_DISTRICT)) & set(rates.index)),
        "harsh": sorted(rates[rates["mean"] >= rates["mean"].quantile(HARSH_QUANTILE)].index),
    }
    return StudyData(
        feeder=feeder, meters=meters, usual=usual_load(meters), esmi=esmi, study=study,
        index=pd.date_range(STUDY_START - pd.Timedelta(days=SPINUP_DAYS), STUDY_END, freq="h"),
        threshold_kw=threshold_kw, quiet_recharge=Scenario("urjasetu_quiet_recharge", SafetyConfig(), recharge_hours=quiet),
        pred=pred, stress=stress, groups=groups, rates=rates,
    )


def fleet_inputs(data: StudyData, locations: list[str], seed: int) -> tuple[list, dict]:
    """One random fleet on one outage record. The fleet is the same for every scenario run on it."""
    households = generate_fleet(N_HOUSEHOLDS, seed=seed)
    ids = [h.household_id for h in households]
    zone_of = {h.household_id: f"zone_{i % N_ZONES}" for i, h in enumerate(households)}
    outage, risk, _ = zone_inputs(data.esmi, locations, data.index, seed)
    meter_of = assign_meters(ids, data.meters, data.study, seed, min_coverage=METER_COVERAGE)
    ordered = [meter_of[i] for i in ids]
    targets = plan_targets(data.pred, data.threshold_kw, data.stress, sum(h.opted_in for h in households))
    return households, dict(
        zone_of=zone_of, index=data.index, study_start=STUDY_START, outage=outage, risk=risk,
        usual=data.usual[ordered].set_axis(ids, axis=1).reindex(data.index),
        actual=data.meters[ordered].set_axis(ids, axis=1).reindex(data.index),
        targets=targets, seed=seed,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    args = ap.parse_args()
    began = time.time()

    data = load_study_data(began)
    feeder, stress, threshold_kw, rates = data.feeder, data.stress, data.threshold_kw, data.rates
    quiet_recharge = data.quiet_recharge
    quiet = quiet_recharge.recharge_hours

    results: dict = {}
    for group, locations in data.groups.items():
        collected: dict[str, list[dict]] = {}
        for seed in range(args.seeds):
            households, common = fleet_inputs(data, locations, seed)
            inp = FleetInputs(households=households, **common)
            base = simulate(inp, NO_COORDINATION)
            default = Scenario("urjasetu_default", SafetyConfig(), recharge_hours=quiet, recharge_sooner_if_risky=True)
            backup_first = Scenario("backup_first", SafetyConfig(), recharge_hours=quiet, recharge_sooner_if_risky=True, shed=ShedPolicy())
            variants = [
                Scenario(f"backup_first_critical_{round(share * 100)}", SafetyConfig(), recharge_hours=quiet, recharge_sooner_if_risky=True, shed=ShedPolicy(critical_share=share))
                for share in CRITICAL_SHARES
            ]
            prompted = Scenario("backup_first_prompted", SafetyConfig(), recharge_hours=quiet, recharge_sooner_if_risky=True, shed=ShedPolicy(compliance=PROMPTED_COMPLIANCE))
            shed_only = Scenario("critical_shed_only", None, shed=ShedPolicy())
            for scenario in (URJASETU, URJASETU_SOLAR, quiet_recharge, NO_SAFETY_RULES, default, backup_first, prompted, shed_only, *variants):
                row = compare(inp, base, simulate(inp, scenario), feeder["net_load_kw"], threshold_kw, stress["stress"])
                collected.setdefault(scenario.name, []).append(row)
            aged = [h.model_copy(update={"battery_capacity_kwh": h.battery_capacity_kwh * HARD_CAPACITY_FACTOR}) for h in households]
            hard = FleetInputs(households=aged, load_factor=HARD_LOAD_FACTOR, **common)
            hard_base = simulate(hard, NO_COORDINATION)
            row = compare(hard, hard_base, simulate(hard, URJASETU), feeder["net_load_kw"], threshold_kw, stress["stress"])
            collected.setdefault("urjasetu_hard_case", []).append(row)
            row = compare(hard, hard_base, simulate(hard, backup_first), feeder["net_load_kw"], threshold_kw, stress["stress"])
            collected.setdefault("backup_first_hard_case", []).append(row)
            bigger = [h.model_copy(update={"battery_capacity_kwh": h.battery_capacity_kwh * EXTRA_BATTERY_FACTOR}) for h in households]
            big = FleetInputs(households=bigger, **common)
            row = compare(big, base, simulate(big, NO_COORDINATION), feeder["net_load_kw"], threshold_kw, stress["stress"])
            collected.setdefault("extra_battery", []).append(row)
            print(f"{group} seed {seed} done, {time.time() - began:.0f}s", flush=True)
        results[group] = {
            "locations_available": len(locations),
            "mean_outage_rate": float(rates.loc[locations, "mean"].mean()),
            "scenarios": {name: summarise(rows) for name, rows in collected.items()},
        }

    from urjasetu.lab.safe_io import write_new_file

    write_new_file(RELIABILITY_STUDY, json.dumps({
        "start": str(STUDY_START.date()),
        "end": str(STUDY_END.date()),
        "fleets": args.seeds,
        "homes": N_HOUSEHOLDS,
        "threshold_kw": threshold_kw,
        "quiet_hours": list(quiet),
        "hard_case": {"load_factor": HARD_LOAD_FACTOR, "capacity_factor": HARD_CAPACITY_FACTOR},
        "extra_battery_factor": EXTRA_BATTERY_FACTOR,
        "shed": {**asdict(ShedPolicy()), "prompted_compliance": PROMPTED_COMPLIANCE, "critical_shares": [*CRITICAL_SHARES]},
        "groups": results,
    }, indent=1))
    print(f"wrote {RELIABILITY_STUDY}, {time.time() - began:.0f}s")


if __name__ == "__main__":
    main()
