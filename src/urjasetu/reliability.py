"""Reliability study: replay a year of real outages against a closed-loop battery fleet, with and without UrjaSetu.

HONESTY NOTES
- Outages, load and prices are real. Homes, batteries and their response are simulated. Backed-up load, efficiency
  and charge rates are the fleet simulator's assumptions, not measurements.
- UrjaSetu cannot reduce grid outages in this model, and no data here links peak relief to fewer outages. So the
  study asks two separate questions: what does the fleet give the feeder, and what does that cost home backup?
- ESMI flags an hour if ANY minute had no supply, and the hourly file keeps no minute counts. Treating each as a full
  hour overstates battery use, so backup shortfalls here are on the pessimistic side.
- Hours with no ESMI reading count as supply on, which understates outages at less complete locations.
- The feeder threshold is the 85th percentile of past load, not a transformer rating.
- Shedding keeps only an assumed critical share of the backed-up load (lights, phone, one fan), so it serves critical
  loads longer almost by construction. That is not more supply: full-load backup falls, and the study reports both.
  How much it gains depends on the assumed share and compliance, so both are varied. Automatic shedding needs a switch
  in the home; asking people by call or SMS needs none, but nobody has measured whether they would.
- Charging ahead of a predicted cut cannot beat no coordination here, because those homes already charge whenever
  supply is on. Its use is to win back what holding the recharge costs.
- Peak calls here assume switched participation: every home the gate approves takes part, at any hour the planner picks.
  The pipeline's phone flow is stricter (only homes that press 1 count, an assumed 45% of those called, and events only
  09:00-21:00), so the study's peak-call figures bound from above what phone participation would deliver, and what it
  would cost home backup.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from urjasetu.dispatch_engine import FairnessTracker, run_dispatch_round
from urjasetu.fleet_simulator import battery_params
from urjasetu.safety_gate import GateLedger, gate_round
from urjasetu.schemas import BatteryState, HourlyTarget, Household, SafetyConfig

INVERTER_EFFICIENCY = 0.85
CHARGE_EFFICIENCY = 0.80
SOLAR_RECHARGE_HOUR = 10
STALE_RATE = 0.05
LOW_CONFIDENCE_RATE = 0.05
EVENING_HOURS = range(18, 23)  # the window the plan and the reported shortfalls call the evening problem


@dataclass(frozen=True)
class ShedPolicy:
    """During a cut, once usable charge falls below below_usable, complying homes keep only their critical load."""

    critical_share: float = 0.4  # assumed share of backed-up load
    compliance: float = 1.0  # share of homes that do it: 1.0 needs a switch, less stands for asking by call or SMS
    below_usable: float = 0.5


@dataclass(frozen=True)
class Scenario:
    name: str
    cfg: SafetyConfig | None  # None: no dispatch at all
    recharge_hours: tuple[int, ...] | None = None  # after an event, wait for one of these unless below reserve
    recharge_sooner_if_risky: bool = False  # end that wait as soon as the outage-risk model flags the home
    shed: ShedPolicy | None = None


NO_COORDINATION = Scenario("no_coordination", None)
URJASETU = Scenario("urjasetu", SafetyConfig())
URJASETU_SOLAR = Scenario("urjasetu_solar_recharge", SafetyConfig(), recharge_hours=(SOLAR_RECHARGE_HOUR,))
NO_SAFETY_RULES = Scenario("no_safety_rules", SafetyConfig(reserve_fraction=0.2, max_dod_fraction=0.8, max_outage_risk=1.0))


@dataclass
class FleetInputs:
    """Hourly inputs on one index that starts at midnight. Frames have one column per household, except outage and
    risk, which have one per zone. A pre-study spin-up is the leading part of the index, before study_start."""

    households: list[Household]
    zone_of: dict[str, str]
    index: pd.DatetimeIndex
    study_start: pd.Timestamp
    outage: pd.DataFrame
    risk: pd.DataFrame
    usual: pd.DataFrame
    actual: pd.DataFrame
    targets: list[HourlyTarget]
    seed: int
    load_factor: float = 1.0


@dataclass
class FleetRun:
    """Per-household, per-hour arrays over the whole index."""

    shifted: np.ndarray
    charge_kwh: np.ndarray
    backup_wanted: np.ndarray  # load-hours the home needed its battery for
    backup_missed: np.ndarray  # share of those hours the battery could not carry
    soc: np.ndarray
    critical_missed: np.ndarray  # share of the hour the critical load went unserved; equals backup_missed without shedding
    shed_hours: np.ndarray


def simulate(inp: FleetInputs, scenario: Scenario) -> FleetRun:
    """Hourly energy balance in which dispatch drains the battery. Telemetry draws depend only on the seed, so
    scenarios differ only by what dispatch did."""
    n_h, n_t = len(inp.households), len(inp.index)
    ids = [h.household_id for h in inp.households]
    noise_rng = np.random.default_rng(inp.seed)
    noise = noise_rng.normal(0, 0.02, (n_h, n_t))
    stale = noise_rng.random((n_h, n_t)) < STALE_RATE
    low_conf = noise_rng.random((n_h, n_t)) < LOW_CONFIDENCE_RATE

    params = [battery_params(h, inp.seed) for h in inp.households]
    load = np.array([p[0] for p in params]) * inp.load_factor
    rate = np.array([p[1] for p in params])
    cutoff = np.array([p[2] for p in params])
    capacity = np.array([h.battery_capacity_kwh for h in inp.households])
    soc = np.array([p[3] for p in params])
    zones = [inp.zone_of[i] for i in ids]
    outage = inp.outage[zones].to_numpy(dtype=bool)
    risk = inp.risk[zones].to_numpy(dtype=float)
    usual = inp.usual[ids].to_numpy(dtype=float)
    actual = inp.actual[ids].to_numpy(dtype=float)
    target_at = {pd.Timestamp(t.timestamp): t.target_kwh for t in inp.targets}

    run = FleetRun(*(np.zeros((n_h, n_t)) for _ in range(7)))
    complies = np.zeros(n_h, dtype=bool)
    if scenario.shed is not None:
        complies = np.random.default_rng([inp.seed, 7]).random(n_h) < scenario.shed.compliance
    hold_until = np.zeros(n_h, dtype=int)
    tracker = FairnessTracker(steps_per_day=24)
    gate = GateLedger(steps_per_day=24)
    rng = np.random.default_rng(inp.seed)
    position = {h: i for i, h in enumerate(ids)}
    for t, ts in enumerate(inp.index):
        out = outage[t]
        run.backup_wanted[out, t] = 1.0
        need = load[out] / INVERTER_EFFICIENCY / capacity[out]  # SOC this hour's backup would take
        available = np.maximum(soc[out] - cutoff[out], 0.0)
        shedding = np.zeros_like(need, dtype=bool)
        if scenario.shed is not None:
            shedding = complies[out] & (available < scenario.shed.below_usable * (1.0 - cutoff[out]))
            need = np.where(shedding, need * scenario.shed.critical_share, need)
        carried = np.minimum(available / need, 1.0)
        run.critical_missed[out, t] = 1.0 - carried
        run.backup_missed[out, t] = np.where(shedding, 1.0, 1.0 - carried)  # a shed hour is not a full-load hour
        run.shed_hours[out, t] = shedding
        soc[out] -= np.minimum(available, need)

        called = np.zeros(n_h, dtype=bool)
        if scenario.cfg is not None and ts in target_at and ts >= inp.study_start:
            states = [
                BatteryState(
                    household_id=ids[i],
                    timestep=t,
                    soc_fraction=float(np.clip(soc[i] + noise[i, t], 0.0, 1.0)),
                    telemetry_age_minutes=60.0 if stale[i, t] else 5.0,
                    telemetry_confidence=0.3 if low_conf[i, t] else 0.9,
                    grid_outage_active=bool(out[i]),
                )
                for i in range(n_h)
            ]
            limit = {ids[i]: 0.0 if np.isnan(usual[t, i]) else float(usual[t, i]) for i in range(n_h)}
            risk_now = {ids[i]: float(risk[t, i]) for i in range(n_h)}
            proposed = run_dispatch_round(
                inp.households, states, target_shift_kwh=target_at[ts], cfg=scenario.cfg, tracker=tracker,
                outage_risk=risk_now, max_per_household_kwh=limit, rng=rng,
            )
            result = gate_round(inp.households, states, proposed, scenario.cfg, gate, outage_risk=risk_now,
                                max_per_household_kwh=limit)
            for d in result.decisions:
                if not d.selected:
                    continue
                i = position[d.household_id]
                real = 0.0 if np.isnan(actual[t, i]) else actual[t, i]  # a home cannot shift more than it is using
                kwh = min(d.offered_kwh, real, max(soc[i] - cutoff[i], 0.0) * capacity[i] * INVERTER_EFFICIENCY)
                run.shifted[i, t] = kwh
                soc[i] -= kwh / INVERTER_EFFICIENCY / capacity[i]
                called[i] = True
                if scenario.recharge_hours:
                    hold_until[i] = t + min((h - ts.hour - 1) % 24 + 1 for h in scenario.recharge_hours)

        reserve = scenario.cfg.reserve_fraction if scenario.cfg is not None else 1.0
        waited = (t >= hold_until) | (soc < reserve)
        if scenario.recharge_sooner_if_risky and scenario.cfg is not None:
            waited |= risk[t] > scenario.cfg.max_outage_risk
        charging = ~out & ~called & waited
        before = soc[charging]
        soc[charging] = np.minimum(1.0, before + rate[charging] * CHARGE_EFFICIENCY)
        run.charge_kwh[charging, t] = (soc[charging] - before) * capacity[charging] / CHARGE_EFFICIENCY
        run.soc[:, t] = soc
    return run


def quiet_hours(feeder_kw: pd.Series, n: int = 6) -> tuple[int, ...]:
    """The n hours of the day with the lowest mean load. Pass only data from before the study."""
    return tuple(sorted(feeder_kw.groupby(feeder_kw.index.hour).mean().nsmallest(n).index.tolist()))


def compare(
    inp: FleetInputs, base: FleetRun, run: FleetRun, feeder_kw: pd.Series, threshold_kw: float, stress: pd.Series | None
) -> dict:
    """One scenario against no coordination, over the study hours only."""
    keep = inp.index >= inp.study_start
    months = keep.sum() / (24 * 365 / 12)
    wanted = base.backup_wanted[:, keep]
    missed_base, missed = base.backup_missed[:, keep], run.backup_missed[:, keep]
    extra_per_home = (missed - missed_base).sum(axis=1)
    critical_base, critical = base.critical_missed[:, keep], run.critical_missed[:, keep]
    evening = inp.index[keep].hour.isin(list(EVENING_HOURS))
    critical_gain = (critical_base - critical).sum(axis=1)

    shift = run.shifted[:, keep].sum(axis=0)
    rebound = (run.charge_kwh - base.charge_kwh)[:, keep].sum(axis=0)
    before = feeder_kw.reindex(inp.index[keep]).to_numpy()
    after = before - shift + rebound
    seen = ~np.isnan(before)
    over_before = np.maximum(before[seen] - threshold_kw, 0.0)
    over_after = np.maximum(after[seen] - threshold_kw, 0.0)
    out = {
        "outage_home_hours_per_month": float(wanted.sum() / len(inp.households) / months),
        "unserved_hours_per_home_month_base": float(missed_base.sum() / len(inp.households) / months),
        "unserved_hours_per_home_month": float(missed.sum() / len(inp.households) / months),
        "backup_served_share_base": float(1 - missed_base.sum() / wanted.sum()) if wanted.sum() else None,
        "backup_served_share": float(1 - missed.sum() / wanted.sum()) if wanted.sum() else None,
        "critical_served_share_base": float(1 - critical_base.sum() / wanted.sum()) if wanted.sum() else None,
        "critical_served_share": float(1 - critical.sum() / wanted.sum()) if wanted.sum() else None,
        "evening_critical_served_share_base": float(1 - critical_base[:, evening].sum() / wanted[:, evening].sum()) if wanted[:, evening].sum() else None,
        "evening_critical_served_share": float(1 - critical[:, evening].sum() / wanted[:, evening].sum()) if wanted[:, evening].sum() else None,
        "critical_hours_gained_per_home_year": float(critical_gain.mean() * 12 / months),
        "evening_critical_hours_gained_per_home_year": float((critical_base - critical)[:, evening].sum(axis=1).mean() * 12 / months),
        "worst_home_critical_hours_lost_per_year": float(max(-critical_gain.min(), 0.0) * 12 / months),
        "shed_hours_per_home_year": float(run.shed_hours[:, keep].sum() / len(inp.households) * 12 / months),
        "homes_worse_off_share": float(np.mean(extra_per_home > 0.05)),
        "worst_home_extra_hours_per_year": float(extra_per_home.max() * 12 / months),
        "events_per_home_per_year": float((run.shifted[:, keep] > 0).sum() / len(inp.households) * 12 / months),
        "kwh_shifted_per_home_per_year": float(shift.sum() / len(inp.households) * 12 / months),
        "feeder_hours_over_before": int((over_before > 0).sum()),
        "feeder_hours_over_after": int((over_after > 0).sum()),
        "feeder_new_hours_over": int(((over_after > 0) & (over_before == 0)).sum()),
        "feeder_kwh_over_before": float(over_before.sum()),
        "feeder_kwh_over_after": float(over_after.sum()),
    }
    if stress is not None:
        hot = stress.reindex(inp.index[keep]).fillna(False).to_numpy(dtype=bool) & seen
        out["stress_hours"] = int(hot.sum())
        out["stress_load_kwh"] = float(before[hot].sum())
        out["stress_relief_kwh"] = float((before[hot] - after[hot]).sum())
        out["outage_rate_stress_hours"] = float(wanted[:, hot].mean()) if hot.any() else None
        out["outage_rate_other_hours"] = float(wanted[:, ~hot].mean())
    return out


def summarise(runs: list[dict]) -> dict:
    """Mean and range across random fleets, metric by metric."""
    summary = {}
    for key in runs[0]:
        values = [r[key] for r in runs if r[key] is not None]
        summary[key] = {"mean": float(np.mean(values)), "low": float(np.min(values)), "high": float(np.max(values))} if values else None
    return summary
