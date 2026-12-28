"""End-to-end run: forecast -> grid stress -> outage risk -> battery state -> dispatch. Used by the demo and the API.

Data provenance depends on what has been prepared, and PipelineResult.sources states it on every run:
- With the prepared eMARC, ESMI and IEX files: real Pune load, real Pune-district outages, real weather and real
  all-India day-ahead prices, all on their true dates, ending 30 June 2019.
- Otherwise: synthetic load and/or synthetic outages, feeder peaks only, so it runs from a clean checkout.
The fleet, its batteries and dispatch itself are always simulated.

A called home counts only once it presses 1: silence is not consent. With no reply recorded, the run assumes an answer,
at the scenario lab's EP-1 compliance (an unmeasured assumption), and calls enough homes to cover that expected
non-response. Events are planned only at hours whose call can go out inside the send window (notify.py).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd

from urjasetu import outage_risk as orisk
from urjasetu.dispatch_engine import NO_ANSWER, FairnessTracker, run_dispatch_round
from urjasetu.fleet_simulator import ClosedLoopFleet, battery_params, generate_fleet
from urjasetu.forecast import QuantileForecaster, build_features, evaluate, synthetic_feeder_history
from urjasetu.grid_stress import STRESS_QUANTILE, TRAILING_DAYS, load_iex_dam_hourly, plan_day_targets, stress_flags
from urjasetu.lab.config import DeviceConfig
from urjasetu.measurement import Experiment, assign_meters, estimate, usual_load
from urjasetu.notify import Message, callable_event_hours, plan_messages
from urjasetu.reliability import quiet_hours
from urjasetu.safety_gate import GATE_VERSION, GateLedger, gate_round
from urjasetu.schemas import BatteryState, DispatchDecision, DispatchRoundResult, HourlyTarget, Household, SafetyConfig
from urjasetu.settlement import settle_events, settlement_summary, value_streams, yearly_spread

SEED = 42
N_HOUSEHOLDS = 40
STEPS_PER_DAY = 24
N_DAYS = 3
N_TIMESTEPS = STEPS_PER_DAY * N_DAYS
HISTORY_DAYS = 120
N_ZONES = 8  # supply zones; each household is assigned to one
THRESHOLD_QUANTILE = 0.85  # feeder "stress" level: 85th percentile of training net load
FLEET_AVAILABILITY = 0.6  # planning margin, not a measurement: share of opted-in homes usable after safety exclusions
# Share of called homes that press 1 and switch over: the scenario lab's EP-1 compliance (EA-12). Nobody has measured it.
ASSUMED_JOIN_RATE = DeviceConfig().ep1_compliance
CALLABLE_HOURS = callable_event_hours()  # event start hours whose call, 30 minutes ahead, is inside the send window
SPINUP_STEPS = 24 * 7  # hours of outage history that settle battery SOC before the first demo step
DEMO_END = "2019-06-30 23:00"  # real data: pre-COVID, complete load, last date with valid ESMI Hour columns
DEMO_DISTRICT = "Pune"
# How much of a home's load one call may move. A battery can only replace what is wired to the inverter, so the limit is
# the backed-up circuit. "whole_home_legacy" repeats the earlier, wrong limit (the home's whole average load) and exists
# only so the overstatement can be reproduced: see C-01 in docs/vpp/ENGINEERING_ASSUMPTIONS.md.
LoadLimit = Literal["backed_circuit", "backed_circuit_old_target", "whole_home_legacy"]

ROOT = Path(__file__).resolve().parents[2]
ESMI_HOURLY = ROOT / "data" / "esmi" / "hourly_outages.csv"
ESMI_LOCATIONS = ROOT / "dataverse_files" / "ESMI location information.csv"
EMARC_FEEDER = ROOT / "data" / "emarc" / "feeder_hourly.csv"
EMARC_HOMES = ROOT / "data" / "emarc" / "homes_hourly.csv"
MEASUREMENT_VALIDATION = ROOT / "data" / "emarc" / "measurement_validation.json"
RELIABILITY_STUDY = ROOT / "data" / "reliability" / "study.json"
FEEDER_TWIN = ROOT / "data" / "reliability" / "feeder_twin.json"
TARGETING = ROOT / "data" / "reliability" / "targeting.json"
ESMI_VOLTAGE = ROOT / "data" / "esmi" / "hourly_voltage.csv"
IEX_XLSX = ROOT / "data" / "iex" / "raw" / "iex_dam.xlsx"


@dataclass
class PipelineResult:
    households: list[Household]
    zone_of: dict[str, str]
    zone_names: dict[str, str]  # zone -> real ESMI location when replaying ESMI, else the zone id
    cfg: SafetyConfig
    forecast: pd.DataFrame  # p10, p50, p90 and actual net_load_kw on the demo hours
    forecast_metrics: dict
    threshold_kw: float
    outage_metrics: dict
    stress: pd.DataFrame | None  # price, threshold and flag on the demo hours; None without price data
    targets: list[HourlyTarget]
    states: dict[int, list[BatteryState]]
    risk_by_step: list[dict[str, float]]
    rounds: list[DispatchRoundResult]
    sources: dict[str, str]
    events: list[dict] | None = None  # one row per called home, with the energy its real load allowed
    measurement: dict | None = None  # method test on real meters with an injected response
    settlement: dict | None = None  # indicative credits and unit economics; needs prices
    reliability: dict | None = None  # year-long replay from scripts/run_reliability_study.py, when it has been run
    feeder_twin: dict | None = None  # power flow on an assumed feeder from scripts/run_feeder_twin.py, when it has been run
    value_streams: dict | None = None  # what might pay for backup-first, per outage record; planning values
    twin_hours: dict | None = None  # this run's hours on the same assumed feeder, without and with its calls
    messages: list[Message] | None = None  # what each home would hear and read; nothing is sent
    targeting: dict | None = None  # real ESMI locations ranked by poor supply, from scripts/prepare_esmi_voltage.py
    safety: dict | None = None  # independent gate vetoes and reserve breaches measured on true (simulated) charge

    @property
    def start(self) -> pd.Timestamp:
        return self.forecast.index[0]


def _district_locations(district: str) -> list[str]:
    loc = pd.read_csv(ESMI_LOCATIONS)
    return loc.loc[loc["District"] == district, "Location name"].map(orisk.normalise_location).tolist()


def _use(choice: str, name: str, path: Path) -> bool:
    if choice == name and not path.exists():
        shown = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name  # never expose local paths
        raise FileNotFoundError(f"{shown} not found; see RUNNING.md")
    return choice == name or (choice == "auto" and path.exists())


def _twin_hours(households, zone_of, horizon, meter_load, shifted_at, charged_at, no_call_charged_at, outage_wide) -> dict:
    """Transformer loading, lowest home voltage and losses per demo hour, without and with the calls. Imported here
    because pandapower is slow to load and only this path needs it."""
    from urjasetu import feeder_twin as ft

    ids = [h.household_id for h in households]
    n_hours = len(horizon)
    actual = meter_load.reindex(horizon.index)[ids].to_numpy(dtype=float).T
    fallback = np.tile(horizon["net_load_kw"].to_numpy() / len(ids), (len(ids), 1))
    shifted, charge, base_charge = (np.zeros((len(ids), n_hours)) for _ in range(3))
    for row, hid in enumerate(ids):
        for t in range(n_hours):
            shifted[row, t] = shifted_at.get((t, hid), 0.0)
            charge[row, t] = charged_at[t].get(hid, 0.0)
            base_charge[row, t] = no_call_charged_at[t].get(hid, 0.0)
    off = outage_wide.reindex(horizon.index)[[zone_of[i] for i in ids]].to_numpy(dtype=bool).T
    head = None
    if ESMI_VOLTAGE.exists():
        voltage = pd.read_csv(ESMI_VOLTAGE, index_col=0, parse_dates=True)
        voltage = voltage[(voltage.index >= horizon.index[0]) & (voltage.index <= horizon.index[-1])]
        head = ft.head_voltage(voltage, _district_locations(DEMO_DISTRICT), horizon.index)
    zero = np.zeros_like(shifted)
    without_calls = ft.home_loads(actual, fallback, zero, zero, zero, off)
    with_calls = ft.home_loads(actual, fallback, shifted, charge, base_charge, off)
    views = {}
    for design in (ft.TYPICAL, ft.WEAK):
        net = ft.build_network(design, len(ids))
        before = ft.solve(net, without_calls, head, off)
        after = ft.solve(net, with_calls, head, off, reuse=(without_calls, before))
        views[design.name] = {"design": ft.design_summary(design, len(ids)), "hours": ft.hour_views(before, after)}
    return {"real_voltage": head is not None, "designs": views}


def assumed_answer(event_at: str, household_id: str) -> str:
    """The answer the run assumes for a call nobody has replied to: "join" at ASSUMED_JOIN_RATE, else "no_answer".
    Drawn from the hour and the home alone, so it stays the same when other homes reply and dispatch reruns."""
    draw = int(hashlib.sha256(f"{SEED}|{event_at}|{household_id}".encode()).hexdigest()[:12], 16) / 16**12
    return "join" if draw < ASSUMED_JOIN_RATE else "no_answer"


def _keep_joined(round_: DispatchRoundResult, event_at: str, target_kwh: float, replies: dict[tuple[str, str], str]) -> DispatchRoundResult:
    """Only a called home that pressed 1 takes part. A home that did not answer keeps its call but counts for nothing."""
    decisions = []
    for d in round_.decisions:
        if d.selected and (replies.get((event_at, d.household_id)) or assumed_answer(event_at, d.household_id)) != "join":
            d = DispatchDecision(household_id=d.household_id, timestep=d.timestep, selected=False, reason=NO_ANSWER, offered_kwh=0.0)
        decisions.append(d)
    return DispatchRoundResult(timestep=round_.timestep, target_shift_kwh=target_kwh, decisions=decisions)


def run_pipeline(
    load: str = "auto",
    outages: str = "auto",
    prices: str = "auto",
    replies: dict[tuple[str, str], str] | None = None,
    load_limit: LoadLimit = "backed_circuit",
) -> PipelineResult:
    """load: auto|synthetic|emarc. outages: auto|synthetic|esmi. prices: auto|none|iex. replies: the key each home pressed
    on a call, "join" or "skip", by (event timestamp, household); a skip takes the home out of that hour, and only a
    home that joins counts. Calls nobody replied to get assumed_answer(). load_limit: what one call may move; keep the
    default. "backed_circuit_old_target" keeps the earlier, too large daily target, to compare like with like."""
    replies = replies or {}
    households = generate_fleet(N_HOUSEHOLDS, seed=SEED)
    backed_kw = {h.household_id: battery_params(h, SEED)[0] for h in households}  # ASSUMED 0.10 to 0.35 kW per home
    cfg = SafetyConfig()

    # Forecast: train on history, hold out the final N_DAYS as the days we dispatch against.
    use_emarc = _use(load, "emarc", EMARC_FEEDER)
    if use_emarc:
        feeder = pd.read_csv(EMARC_FEEDER, index_col=0, parse_dates=True)
        history = feeder[feeder.index <= DEMO_END]
        load_label = "REAL Pune eMARC load scaled to a 40-home pseudo-feeder, real reanalysis weather"
    else:
        history = synthetic_feeder_history(HISTORY_DAYS, seed=SEED, n_homes=N_HOUSEHOLDS)
        load_label = "SYNTHETIC load and weather"
    forecast_metrics = evaluate(history, seed=SEED)
    feats = build_features(history)
    cut = feats.index[-1] - pd.Timedelta(days=N_DAYS)
    train, horizon = feats[feats.index <= cut], feats[feats.index > cut]
    if len(horizon) != N_TIMESTEPS:
        raise ValueError(f"demo needs {N_TIMESTEPS} forecast hours but the load data has {len(horizon)}")
    pred = QuantileForecaster.fit(train, seed=SEED).predict(horizon)
    threshold_kw = float(train["net_load_kw"].quantile(THRESHOLD_QUANTILE))
    opted_in = sum(h.opted_in for h in households)

    # Grid stress: real day-ahead prices, only when their dates cover the demo days.
    stress = None
    price = None
    price_label = "none: feeder peaks only"
    if _use(prices, "iex", IEX_XLSX) and use_emarc:
        price = load_iex_dam_hourly(str(IEX_XLSX))
        lookback = horizon.index[0] - pd.Timedelta(days=TRAILING_DAYS)
        flags = stress_flags(price[(price.index >= lookback) & (price.index <= horizon.index[-1])])
        stress = flags.reindex(horizon.index)
        price_label = (
            "REAL all-India IEX day-ahead prices; stress = at or above the "
            f"{STRESS_QUANTILE:.0%} quantile of the previous {TRAILING_DAYS} days. A scarcity proxy"
        )

    # Outage risk: per-zone classifier, trained before the holdout, scored on the holdout hours.
    use_esmi = _use(outages, "esmi", ESMI_HOURLY)
    outage_index = history.index[-HISTORY_DAYS * STEPS_PER_DAY :]
    if use_esmi:
        esmi = orisk.load_esmi_hourly_csv(str(ESMI_HOURLY))
        if use_emarc:
            outage_hist = orisk.esmi_replay_history(
                esmi, outage_index, N_ZONES, SEED, locations=_district_locations(DEMO_DISTRICT), same_dates=True
            )
            outage_label = f"REAL ESMI outages, {DEMO_DISTRICT} district, true dates"
        else:
            outage_hist = orisk.esmi_replay_history(esmi, outage_index, N_ZONES, SEED)
            outage_label = "REAL ESMI outages, relabelled onto the synthetic timeline"
    else:
        outage_hist = orisk.synthetic_outage_history(history.loc[outage_index], N_ZONES, seed=SEED)
        outage_label = "SYNTHETIC outages, not ESMI-calibrated"
    outage_metrics = orisk.evaluate(outage_hist, seed=SEED)
    ofeats = orisk.build_features(outage_hist, require_label=False)
    train_end = horizon.index[0] - pd.Timedelta(hours=orisk.HORIZON_H)
    omodel = orisk.OutageRiskModel.fit(ofeats[ofeats.index < train_end].dropna(subset=["y"]), seed=SEED)
    # Align to the forecast holdout by timestamp: step k <-> horizon.index[k].
    risk_by_step: list[dict[str, float]] = [{} for _ in range(N_TIMESTEPS)]
    for zone, g in ofeats.groupby("zone"):
        for step, r in enumerate(omodel.predict_risk(g.reindex(horizon.index))):
            risk_by_step[step][zone] = float(r)
    zone_of = {h.household_id: f"zone_{i % N_ZONES}" for i, h in enumerate(households)}
    zone_names = {f"zone_{i}": f"Zone {i + 1}" for i in range(N_ZONES)}
    if "esmi_location" in outage_hist.columns:
        zone_names = outage_hist.groupby("zone")["esmi_location"].first().to_dict()

    sim_index = pd.date_range(horizon.index[0] - pd.Timedelta(hours=SPINUP_STEPS), horizon.index[-1], freq="h")
    # An hour with no ESMI reading is unknown, not "supply on": the battery model keeps the last state seen, and
    # dispatch treats the zone's outage risk as unknown that hour, which fails closed.
    seen = outage_hist["observed"] if "observed" in outage_hist.columns else pd.Series(True, index=outage_hist.index)
    read = outage_hist.assign(outage=outage_hist["outage"].where(seen)).pivot(columns="zone", values="outage").reindex(sim_index)
    unobserved = read.isna()
    outage_wide = read.ffill().fillna(0).astype(bool)
    gaps = int(unobserved.loc[horizon.index].to_numpy().sum())
    if gaps:
        outage_label += (f"; {gaps} of {unobserved.loc[horizon.index].size} zone-hours in the demo days have no reading, "
                         "so they keep the last state seen and no home in that zone is called then")

    targets: list[HourlyTarget] = []
    for day_i in range(N_DAYS):
        day = pred.iloc[day_i * STEPS_PER_DAY : (day_i + 1) * STEPS_PER_DAY]
        # One event per home per day, each limited to that home's load, so homes rather than batteries set the budget.
        # Only the homes that answer deliver, so the budget is what the expected joiners can shift.
        per_home_kw = float(day["p50"].mean()) / N_HOUSEHOLDS
        if load_limit == "backed_circuit":
            per_home_kw = min(per_home_kw, float(np.mean([backed_kw[h.household_id] for h in households if h.opted_in])))
        budget_kwh = opted_in * FLEET_AVAILABILITY * ASSUMED_JOIN_RATE * per_home_kw
        targets += plan_day_targets(
            day, threshold_kw, budget_kwh, stress, min_target_kwh=cfg.min_dispatchable_kwh, event_hours=CALLABLE_HOURS
        )

    # Real meters, when prepared: each simulated home takes one meter's real load, which limits what it can shift.
    meter_load = usual = None
    if use_emarc and EMARC_HOMES.exists():
        meters = pd.read_csv(EMARC_HOMES, index_col=0, parse_dates=True)
        meter_of = assign_meters([h.household_id for h in households], meters, horizon.index, SEED)
        ordered = [meter_of[h.household_id] for h in households]
        ids = [h.household_id for h in households]
        meter_load = meters[ordered].set_axis(ids, axis=1)
        usual = usual_load(meters)[ordered].set_axis(ids, axis=1)

    # Battery state follows this same outage series, so SOC, the live outage flag and the risk model agree. A call drains
    # the battery, and recharge waits for quiet hours unless the home falls below reserve or a cut looks likely.
    recharge_hours = quiet_hours(train["net_load_kw"].dropna())
    fleet = ClosedLoopFleet(households, zone_of, SEED, recharge_hours=recharge_hours, reserve_fraction=cfg.reserve_fraction)
    no_calls = ClosedLoopFleet(households, zone_of, SEED)
    by_id = {h.household_id: h for h in households}
    target_at = {pd.Timestamp(t.timestamp): t for t in targets}
    drivers = {ts: t.drivers for ts, t in target_at.items()}
    tracker = FairnessTracker(steps_per_day=STEPS_PER_DAY)
    gate = GateLedger(steps_per_day=STEPS_PER_DAY)
    breaches: list[dict] = []
    rng = np.random.default_rng(SEED)  # random among equal fairness ranks, so uncalled homes are a fair control group
    states: dict[int, list[BatteryState]] = {}
    rounds = []
    events = []
    shifted_at: dict[tuple[int, str], float] = {}
    charged_at: list[dict[str, float]] = []
    no_call_charged_at: list[dict[str, float]] = []
    for i, (ts, zone_outage) in enumerate(zip(sim_index, outage_wide.to_dict("records"), strict=True)):
        timestep = i - SPINUP_STEPS
        if timestep < 0:
            fleet.step(zone_outage)
            no_calls.step(zone_outage)
            continue
        flagged = {hid for hid, z in zone_of.items() if risk_by_step[timestep][z] > cfg.max_outage_risk}
        states[timestep], charged = fleet.step(zone_outage, timestep, flagged)
        charged_at.append(charged)
        no_call_charged_at.append(no_calls.step(zone_outage)[1])
        target = target_at.get(ts)
        if target is None:
            continue
        risk = {hid: float("nan") if unobserved.at[ts, z] else risk_by_step[timestep][z] for hid, z in zone_of.items()}
        if usual is not None:
            limit = usual.loc[ts].fillna(0.0).to_dict()  # one-hour rounds: kW equals kWh
        else:
            limit = dict.fromkeys(backed_kw, target.p50_kw / N_HOUSEHOLDS)
        if load_limit != "whole_home_legacy":
            limit = {hid: min(kw, backed_kw[hid]) for hid, kw in limit.items()}
        declined = {hid for (at, hid), choice in replies.items() if choice == "skip" and at == ts.isoformat()}
        # Call enough homes that the expected joiners meet the target.
        proposed = run_dispatch_round(
            households,
            states[timestep],
            target_shift_kwh=target.target_kwh / ASSUMED_JOIN_RATE,
            cfg=cfg,
            tracker=tracker,
            outage_risk=risk,
            max_per_household_kwh=limit,
            rng=rng,
            declined=declined,
            record=False,
        )
        # The independent gate re-checks every selected home; a veto never counts as a call, nor uses up the home's day.
        round_ = gate_round(
            households, states[timestep], proposed, cfg, gate, outage_risk=risk, max_per_household_kwh=limit, declined=declined
        )
        tracker.record_round(round_)  # every home called, whether or not it answers
        round_ = _keep_joined(round_, ts.isoformat(), target.target_kwh, replies)
        rounds.append(round_)
        # Energy each called home could really shift: its plan, limited by what its meter shows it was using.
        for d in round_.decisions:
            if d.selected:
                real = None if meter_load is None else meter_load.loc[ts, d.household_id]
                kwh = d.offered_kwh if real is None or pd.isna(real) else min(d.offered_kwh, float(real))
                kwh = fleet.discharge(by_id[d.household_id], kwh, ts.hour)
                end_soc = fleet.true_soc[d.household_id]
                if end_soc < cfg.reserve_fraction - 1e-9:
                    # Measured on the simulated TRUE charge, which the planner never sees.
                    breaches.append({"timestamp": ts.isoformat(), "household_id": d.household_id, "end_soc": end_soc})
                shifted_at[(timestep, d.household_id)] = kwh
                events.append({"timestamp": ts.isoformat(), "household_id": d.household_id, "planned_kwh": d.offered_kwh, "kwh": kwh, "drivers": drivers[ts]})

    # The same run on the feeder twin, hour by hour, when there are meters to run it on.
    twin_hours = None
    if meter_load is not None:
        twin_hours = _twin_hours(households, zone_of, horizon, meter_load, shifted_at, charged_at, no_call_charged_at, outage_wide)

    measurement = None
    if meter_load is not None and rounds:
        stamps = [horizon.index[x.timestep] for x in rounds]
        ids = list(meter_load.columns)
        load_kwh = meter_load.reindex(stamps).to_numpy().T
        assert usual is not None  # set together with meter_load
        expected = usual.reindex(stamps).to_numpy().T
        called = np.zeros_like(load_kwh, dtype=bool)
        control = np.zeros_like(load_kwh, dtype=bool)
        shifted = np.zeros_like(load_kwh)
        for col, round_ in enumerate(rounds):
            for d in round_.decisions:
                row = ids.index(d.household_id)
                if d.selected:
                    called[row, col] = True
                    shifted[row, col] = min(d.offered_kwh, np.nan_to_num(load_kwh[row, col]))
                elif "target_shift_already_met" in d.reason and expected[row, col] >= cfg.min_dispatchable_kwh:
                    control[row, col] = True  # could have been called, and left out only by the rotation
        measurement = {
            "run": estimate(Experiment(load_kwh - shifted - expected, called, control), seed=SEED),
            "injected_kwh_per_event": float(shifted[called].mean()) if called.any() else 0.0,
            "planned_kwh": sum(e["planned_kwh"] for e in events),
            "physically_possible_kwh": sum(e["kwh"] for e in events),
            "validation": json.loads(MEASUREMENT_VALIDATION.read_text()) if MEASUREMENT_VALIDATION.exists() else None,
        }

    settlement = None
    if price is not None:
        settlement = settlement_summary(settle_events(events, price), len(households), N_DAYS)
        settlement["yearly_spread"] = yearly_spread(price)

    reliability = json.loads(RELIABILITY_STUDY.read_text()) if use_emarc and use_esmi and RELIABILITY_STUDY.exists() else None
    feeder_twin = json.loads(FEEDER_TWIN.read_text()) if use_emarc and use_esmi and FEEDER_TWIN.exists() else None
    values = None
    if reliability and settlement and "backup_first" in reliability["groups"]["pune"]["scenarios"]:
        values = {
            name: value_streams(group, (feeder_twin or {}).get("groups", {}).get(name), settlement["unit_economics"], len(households), reliability["extra_battery_factor"])
            for name, group in reliability["groups"].items()
        }

    credits = None
    if settlement:
        credits = {(e["timestamp"], e["household_id"]): e["credit_rs"] for e in settlement["ledger"] if e["credit_rs"] is not None}
    cutoffs = {h.household_id: battery_params(h, SEED)[2] for h in households}
    messages = plan_messages(rounds, horizon.index, states, cutoffs, credits)

    return PipelineResult(
        households=households,
        zone_of=zone_of,
        zone_names=zone_names,
        cfg=cfg,
        forecast=pred.join(horizon["net_load_kw"]),
        forecast_metrics=forecast_metrics,
        threshold_kw=threshold_kw,
        outage_metrics=outage_metrics,
        stress=stress,
        targets=targets,
        states=states,
        risk_by_step=risk_by_step,
        rounds=rounds,
        events=events,
        measurement=measurement,
        settlement=settlement,
        reliability=reliability,
        feeder_twin=feeder_twin,
        value_streams=values,
        twin_hours=twin_hours,
        messages=messages,
        targeting=json.loads(TARGETING.read_text()) if use_esmi and TARGETING.exists() else None,
        safety={
            "gate_version": GATE_VERSION,
            "vetoes": [{"household_id": v.household_id, "timestep": v.timestep, "rules": list(v.rules), "detail": v.detail,
                        "proposed_kwh": v.proposed_kwh} for v in gate.vetoes],
            "approved_calls": sum(gate.approved.values()),
            "reserve_breaches": breaches,
            "reserve_fraction": cfg.reserve_fraction,
            "note": "Breaches are measured on the simulated true charge after a call; the planner and the gate only "
                    "see reported charge, judged on a lower-confidence estimate.",
        },
        sources={
            "load": load_label,
            "outages": outage_label,
            "grid_stress": price_label,
            "fleet": "SIMULATED households, batteries and telemetry",
            "dispatch": "SIMULATED: no household or device is contacted",
            "replies": f"SIMULATED: a called home counts only if it presses 1; without a reply, {ASSUMED_JOIN_RATE:.0%} are "
            "assumed to (an unmeasured assumption shared with the scenario lab)",
            "meters": "REAL Pune eMARC meters, one per simulated home; the response to a call is injected"
            if meter_load is not None
            else "none: homes are limited by mean feeder load",
        },
    )
