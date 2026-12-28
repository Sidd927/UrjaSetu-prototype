"""Experiments: many seeds, whole seasons, every arm on the same draws. SIMULATED on SYNTHETIC neighbourhoods.

The plan is registered in docs/vpp/EXPERIMENT_REGISTER.md before the confirmatory seeds are used. Arms differ only in how
homes are chosen and how recharge is handled. The safety limits and the independent check are the same in all of them.

Each season runs under two conditions:

    faults only   supply cuts come from faults, the same in every arm. Any extra shortfall is caused by the event itself.
    shedding      the operator also cuts transformers in turn when supply is short, so events can prevent cuts.
"""

from __future__ import annotations

import hashlib
import os
import platform
from collections.abc import Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from . import VPP_VERSION
from .battery import wear_inr
from .config import CHEMISTRY, SCENARIOS, Chemistry, DispatchPolicy, ResponseModel, RunConfig, SensorTruth
from .forecast import fit, requirement
from .metrics import fairness
from .safety import SAFETY_VERSION
from .season import autopilot_day
from .settlement import PRICE_BOOKS, refill_in_evening, system_value
from .twin import DayResult, FleetState
from .world import World, make_world

DEV_SEEDS = tuple(range(985001, 985021))
CONFIRM_SEEDS = tuple(range(986001, 986041))
SEASON_DAYS = 28
ARMS: dict[str, DispatchPolicy] = {
    "none": DispatchPolicy(rule="none"),
    "fixed": DispatchPolicy(rule="fixed", rebound_aware=False, use_forecast_window=False),
    "random": DispatchPolicy(rule="random", rebound_aware=False),
    "rotation": DispatchPolicy(rule="fair", rebound_aware=False),
    "forecast": DispatchPolicy(rule="forecast", rebound_aware=False),
    "forecast_rebound": DispatchPolicy(rule="forecast", rebound_aware=True),
}
ARM_LABEL = {
    "none": "No programme",
    "fixed": "Fixed list, fixed 19:00 to 21:00",
    "random": "Random eligible homes",
    "rotation": "Safe rotation",
    "forecast": "Forecast-led",
    "forecast_rebound": "Forecast-led, recharge managed",
}
RESAMPLES, BOOT_SEED = 10_000, 20261227
EVENING = slice(68, 96)


def _season(
    world: World, arm: DispatchPolicy, shedding: bool, *, cut_after: int | None = None
) -> tuple[list[DayResult], list[Any], FleetState]:
    """One season. ``cut_after``: every transformer fails for this many blocks from the end of each day's event window."""
    fc = _forecaster(world).fresh()  # each season reads its own meters
    st = FleetState.fresh(world)
    rng = np.random.default_rng([world.cfg.seed, 77])
    days, plans = [], []
    for d in range(world.cfg.season_days):
        if cut_after is not None and (w := requirement(fc.day(d), world, policy=arm).window) is not None:
            for t in range(d * 96 + w[1], min(d * 96 + w[1] + cut_after, len(world.fault) * 96)):
                world.fault[t // 96, :, t % 96] = True
        res, st, plan, _ = autopilot_day(world, fc, st, d, arm, shedding=shedding, rng=rng)
        days.append(res)
        plans.append(plan)
    return days, plans, st


_FC: dict[int, Any] = {}


def _forecaster(world: World) -> Any:
    if id(world) not in _FC:
        _FC.clear()
        _FC[id(world)] = fit(world)
    return _FC[id(world)]


def _season_error(world: World, base: list[DayResult]) -> float:
    """Average error against what the meters recorded in the season without events, power cuts left out. kW."""
    fc = _forecaster(world).fresh()
    errors = []
    for d, x in enumerate(base):
        lit = ~x.dt_out.any(axis=0)
        errors.append(np.abs(fc.day(d)["p50"] - x.total_load)[lit])
        fc.observe(d, x.dt_load, x.dt_out)
    return float(np.concatenate(errors).mean())


def _arm_row(
    world: World, days: list[DayResult], plans: list[Any], st: FleetState, base: list[DayResult], shedding: bool
) -> dict[str, Any]:
    """One arm over one season, against the season with no programme on the same draws."""
    f, sc = world.fleet, world.cfg.scenario
    enrolled = f.enrolled
    row: dict[str, Any] = dict.fromkeys(
        ("events", "asked", "started", "breaches", "refused_at_start", "requested_kwh", "feasible_kwh", "planned_kwh",
         "delivered_kwh", "overrun_kwh", "battery_kwh", "recharge_kwh", "recharge_evening_kwh", "wear_inr", "over_rate",
         "over_depth", "cut_after_event_h", "gap_kwh", "gap_kwh_none", "overload_min", "overload_min_none", "peak_kw_sum", "peak_kw_sum_none", "rebound_kw_sum",
         "new_peak_days", "harm_h", "harm_same_cut_h", "backup_gain_h", "short_h", "shed_home_h", "shed_home_h_none",
         "essential_unserved_h", "essential_unserved_h_none", "export_kwh", "run_h", "eligible_home_events",
         "enrolled_home_events", "ever_eligible_home_events", "ever_eligible"),
        0.0,
    )  # fmt: skip
    depth: list[float] = []
    # Every home on one unbroken time line, so that exposure after a late event runs past midnight.
    dark = np.concatenate([x.dt_out[f.dt] | world.home_cut[d] for d, x in enumerate(days)], axis=1)
    for d, (x, plan, b0) in enumerate(zip(days, plans, base, strict=True)):
        supply = world.supply(world.hist + d, forecast=False)
        le, lb = x.total_load, b0.total_load
        ge, gb = np.maximum(le - supply, 0)[EVENING], np.maximum(lb - supply, 0)[EVENING]
        row["gap_kwh"] += float(ge.sum()) / 4
        row["gap_kwh_none"] += float(gb.sum()) / 4
        row["overload_min"] += int((x.dt_load > sc.rating_kw).sum()) * 15
        row["overload_min_none"] += int((b0.dt_load > sc.rating_kw).sum()) * 15
        extra = x.backup_short & ~b0.backup_short
        row["harm_h"] += float(extra[enrolled].sum()) / 4
        cut = world.home_cut[d]
        both = (x.dt_out[f.dt] | cut) & (b0.dt_out[f.dt] | cut)
        row["harm_same_cut_h"] += float((extra & both)[enrolled].sum()) / 4
        row["backup_gain_h"] += float((b0.backup_short & ~x.backup_short)[enrolled].sum()) / 4
        row["short_h"] += float(x.backup_short[enrolled].sum()) / 4
        row["shed_home_h"] += float(x.shed.sum()) * sc.homes_per_transformer / 4
        row["shed_home_h_none"] += float(b0.shed.sum()) * sc.homes_per_transformer / 4
        row["essential_unserved_h"] += float(x.essential_unserved_h.sum())
        row["essential_unserved_h_none"] += float(b0.essential_unserved_h.sum())
        if plan is None:
            continue
        z = plan.window[1]
        row["events"] += 1
        row["peak_kw_sum"] += float(le[EVENING].max())
        row["peak_kw_sum_none"] += float(lb[EVENING].max())
        after = (le - lb)[z:]
        row["rebound_kw_sum"] += float(max(0.0, after.max())) if len(after) else 0.0
        row["new_peak_days"] += int(len(after) > 0 and le[z:].max() > lb[EVENING].max() + 1e-6)
        for k in ("requested_kwh", "feasible_kwh", "planned_kwh"):
            row[k] += plan.summary[k]
        row["eligible_home_events"] += plan.summary["eligible"]
        row["enrolled_home_events"] += plan.summary["enrolled"]
        for o in x.outcomes:
            row["asked"] += 1
            row["refused_at_start"] += o.status == "refused_at_start"
            if o.soc_start is None:
                continue
            i = o.home
            spec = CHEMISTRY[Chemistry(f.chemistry[i])]  # type: ignore[arg-type]
            row["started"] += 1
            row["breaches"] += o.reserve_breach
            row["over_rate"] += o.over_rate
            row["over_depth"] += o.over_depth
            # Exposure: hours without supply, in the four hours after the event, in homes that took part.
            e = d * 96 + (o.end_block or z)
            row["cut_after_event_h"] += float(dark[i, e : e + 16].sum()) / 4
            row["delivered_kwh"] += o.delivered_kwh
            row["run_h"] += ((o.end_block or z) - o.slot.start_block) / 4
            row["overrun_kwh"] += o.overrun_kwh
            row["battery_kwh"] += o.discharge_dc_kwh
            total = o.discharge_dc_kwh / float(f.eta_chg[i])
            row["recharge_kwh"] += total
            row["recharge_evening_kwh"] += float(
                refill_in_evening(x.recharge_ac[[i]], b0.recharge_ac[[i]], np.array([total]))[0]
            )
            row["wear_inr"] += wear_inr(o.discharge_dc_kwh, float(f.nominal_kwh[i]), float(f.soh[i]), spec)
            depth.append(o.discharge_dc_kwh / float(f.usable_kwh[i]))
        unbacked = world.total[d] - world.backed[d] * f.has_inverter[:, None]
        lit = ~(x.dt_out[f.dt] | world.home_cut[d])
        row["export_kwh"] += float(np.maximum(unbacked - x.home_import, 0)[lit].sum()) / 4
    row["export_kwh"] = 0.0 if row["export_kwh"] < 1e-6 else row["export_kwh"]
    row["mean_depth"] = float(np.mean(depth)) if depth else None
    row["max_depth"] = float(np.max(depth)) if depth else None
    could = np.zeros(f.n, bool)
    for p in plans:
        if p is not None:
            could |= np.array([q.status in ("selected", "standby", "refused") for q in p.decisions])
    row["ever_eligible"] = int(could.sum())
    row["ever_eligible_home_events"] = int(could.sum()) * row["events"]
    row |= {f"fair_{k}": v for k, v in fairness(st.event_days, could).items()}
    v = system_value(row["delivered_kwh"], row["recharge_kwh"], row["recharge_evening_kwh"], row["wear_inr"],
                     int(row["asked"]), PRICE_BOOKS["base"])  # fmt: skip
    row["net_inr"] = v["net_inr"]
    row["avoided_evening_inr"], row["refill_cost_inr"] = v["avoided_evening_inr"], v["refill_cost_inr"]
    row["enrolled"], row["homes"], row["shedding"] = int(enrolled.sum()), f.n, shedding
    return row


def run_seed(
    seed: int,
    scenario: str = "n400",
    arms: Sequence[str] = tuple(ARMS),
    conditions: Sequence[bool] = (False, True),
    sensor: SensorTruth | None = None,
    response: ResponseModel | None = None,
    season_days: int = SEASON_DAYS,
) -> dict[str, Any]:
    cfg = RunConfig(scenario=SCENARIOS[scenario], seed=seed, season_days=season_days, stress_last_day=False,
                    sensor=sensor or SensorTruth(), response=response or ResponseModel())  # fmt: skip
    world = make_world(cfg)
    fc = _forecaster(world)
    m = fc.metrics
    out: dict[str, Any] = {
        "seed": seed,
        "config_hash": cfg.config_hash(),
        "forecast": {
            "method": m["method"],
            "mae": {k: v["mae"] for k, v in m["test"].items()},
            "evening_mae": {k: v["evening_mae"] for k, v in m["test"].items()},
            "coverage": m["coverage_p10_p90"],
            "mean_evening_kw": m["mean_evening_kw"],
            "peak_error_kw": m["peak_error_kw"],
            "solar_mae": {k: v["mae"] for k, v in m["solar"]["test"].items()},
            "solar_method": m["solar"]["method"],
        },
        "rows": {},
    }
    for shedding in conditions:
        base, _, _ = _season(world, ARMS["none"], shedding)
        rows = {}
        for name in arms:
            days, plans, st = _season(world, ARMS[name], shedding)
            rows[name] = _arm_row(world, days, plans, st, base, shedding)
        out["rows"]["shedding" if shedding else "faults"] = rows
        if not shedding:
            out["forecast"]["season_mae"] = _season_error(world, base)
    _FC.clear()
    return out


STRESS_BLOCKS = {"75 minutes": 5, "2 hours": 8, "3 hours": 12}


def run_stress(seed: int, scenario: str = "n400", season_days: int = SEASON_DAYS) -> dict[str, Any]:
    """The worst moment for a power cut: every transformer fails as the event window ends, on every event day.

    All other faults are removed, so the harm found here comes from the event and this cut alone. The season with events is
    run first and places the cuts; the season without events then gets exactly the same ones.
    """
    cfg = RunConfig(scenario=SCENARIOS[scenario], seed=seed, season_days=season_days, stress_last_day=False)
    world = make_world(cfg)
    arm = ARMS[PRODUCT]
    out: dict[str, Any] = {"seed": seed}
    for name, n in STRESS_BLOCKS.items():
        world.fault[:] = False
        world.home_cut[:] = False
        days, plans, st = _season(world, arm, False, cut_after=n)
        base, _, _ = _season(world, ARMS["none"], False)
        r = _arm_row(world, days, plans, st, base, False)
        out[name] = {k: r[k] for k in ("events", "started", "harm_h", "short_h", "cut_after_event_h")}
        out[name]["enrolled"] = r["enrolled"]
    _FC.clear()
    return out


def stress_table(results: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        name: {
            "events": int(sum(r[name]["events"] for r in results)),
            "homes_took_part": int(sum(r[name]["started"] for r in results)),
            "hours_without_supply_after_events": float(sum(r[name]["cut_after_event_h"] for r in results)),
            "harm_home_hours": float(sum(r[name]["harm_h"] for r in results)),
            "seeds_with_harm": int(sum(r[name]["harm_h"] > 0 for r in results)),
            "seeds": int(sum(r[name]["events"] > 0 for r in results)),
        }
        for name in STRESS_BLOCKS
    }


SHARES = (0.2, 0.4, 0.8)  # homes with an inverter battery; 0.8 is the assumption used everywhere else
LENGTHS = (("up to 1 hour", 0, 4), ("over 1, up to 2 hours", 4, 8), ("over 2 hours", 8, 96))


def run_conditions(seed: int, scenario: str = "n400", season_days: int = SEASON_DAYS) -> dict[str, Any]:
    """EXPLORATORY. When the idea works and when it does not: share of homes with a battery, length of the shortage,
    battery type, and how much of the shortage is due to weak wind. Development seeds only; nothing here is a test."""
    out: dict[str, Any] = {"share": {}, "length": {n: [0.0, 0.0, 0] for n, _, _ in LENGTHS}, "battery": {}}
    arm = ARMS[PRODUCT]
    for share in SHARES:
        sc = SCENARIOS[scenario].model_copy(update={"inverter_share": share})
        world = make_world(RunConfig(scenario=sc, seed=seed, season_days=season_days, stress_last_day=False))
        base, _, _ = _season(world, ARMS["none"], False)
        days, plans, _ = _season(world, arm, False)
        f, total = world.fleet, [0.0, 0.0]
        out["wind"] = [0.0, 0.0]
        for d, (x, plan, b0) in enumerate(zip(days, plans, base, strict=True)):
            supply = world.supply(world.hist + d, forecast=False)
            without = float(np.maximum(b0.total_load - supply, 0)[EVENING].sum()) / 4
            with_ = float(np.maximum(x.total_load - supply, 0)[EVENING].sum()) / 4
            total[0] += without
            total[1] += without - with_
            # The same day with at least average wind: what is left has other causes.
            more = world.wind_kw * max(0.0, 1.0 - float(world.wind[world.hist + d]))
            out["wind"][0] += without
            out["wind"][1] += float(np.maximum(b0.total_load - supply - more, 0)[EVENING].sum()) / 4
            if share != max(SHARES) or plan is None:
                continue
            n = plan.window[1] - plan.window[0]
            cell = out["length"][next(name for name, lo, hi in LENGTHS if lo < n <= hi)]
            cell[0], cell[1], cell[2] = cell[0] + without, cell[1] + without - with_, cell[2] + 1
            for o in x.outcomes:
                if o.soc_start is None:
                    continue
                kind = CHEMISTRY[Chemistry(f.chemistry[o.home])].label  # type: ignore[arg-type]
                row = out["battery"].setdefault(kind, [0, 0.0, 0.0])
                row[0] += 1
                row[1] += o.delivered_kwh
                row[2] += o.discharge_dc_kwh / float(f.eta_chg[o.home])
        out["share"][str(share)] = total
        _FC.clear()
    return out


def conditions_table(results: list[dict[str, Any]]) -> dict[str, Any]:
    def add(part: str, key: str) -> list[float]:
        rows = [r[part][key] for r in results if key in r[part]]
        return [float(sum(x)) for x in zip(*rows, strict=True)]

    share = {k: add("share", k) for k in results[0]["share"]}
    length = {k: add("length", k) for k in results[0]["length"]}
    kinds = sorted({k for r in results for k in r["battery"]})
    battery = {k: add("battery", k) for k in kinds}
    wind = [float(sum(r["wind"][i] for r in results)) for i in (0, 1)]
    return {
        "note": "EXPLORATORY, on the development neighbourhoods, chosen after seeing them. Not a registered result.",
        "homes_with_a_battery": {k: {"shortage_covered": _ratio(v[1], v[0])} for k, v in share.items()},
        "length_of_the_shortage": {
            k: {"evenings": int(v[2]), "shortage_covered": _ratio(v[1], v[0])} for k, v in length.items()
        },
        "battery_type": {
            k: {"starts": int(v[0]), "kwh_per_start": _ratio(v[1], v[0]), "refill_per_kwh_given": _ratio(v[2], v[1])}
            for k, v in battery.items()
        },
        "shortage_due_to_weak_wind": 1 - (_ratio(wind[1], wind[0]) or 1.0),
    }


def _job(args: dict[str, Any]) -> dict[str, Any]:
    kind = args.pop("kind", None)
    if kind == "stress":
        return run_stress(args["seed"])
    return run_conditions(args["seed"]) if kind == "conditions" else run_seed(**args)


def run_many(seeds: Iterable[int], workers: int | None = None, **kw: Any) -> list[dict[str, Any]]:
    jobs = [{"seed": s, **kw} for s in seeds]
    with ProcessPoolExecutor(workers or max(1, min(6, (os.cpu_count() or 2) - 2))) as pool:
        return list(pool.map(_job, jobs))


# --- statistics ------------------------------------------------------------------------------------------------------


def interval(x: Sequence[float] | np.ndarray, confidence: float = 0.95) -> dict[str, float]:
    """Mean and a percentile bootstrap interval over seeds. A seed is one neighbourhood, so it is the unit."""
    a = np.asarray(x, dtype=float)
    rng = np.random.default_rng(BOOT_SEED)
    means = a[rng.integers(0, len(a), (RESAMPLES, len(a)))].mean(axis=1)
    tail = (1 - confidence) / 2
    lo, hi = np.quantile(means, [tail, 1 - tail])
    return {"mean": float(a.mean()), "low": float(lo), "high": float(hi), "n": len(a)}


def upper_rate(events: int, trials: int, confidence: float = 0.95) -> float:
    """One-sided exact (Clopper-Pearson) upper bound of a rate."""
    from scipy.stats import beta

    return 1.0 if events >= trials else float(beta.ppf(confidence, events + 1, trials - events))


def col(results: list[dict[str, Any]], condition: str, arm: str, key: str) -> np.ndarray:
    return np.array([r["rows"][condition][arm][key] or 0.0 for r in results], dtype=float)


def summarise(results: list[dict[str, Any]]) -> dict[str, Any]:
    """The table of arms for each condition: totals, and per-seed effects with intervals."""
    out: dict[str, Any] = {}
    for cond in results[0]["rows"]:
        table = {}
        for arm in results[0]["rows"][cond]:
            g = lambda k, c=cond, a=arm: col(results, c, a, k)  # noqa: E731
            started, asked = g("started").sum(), g("asked").sum()
            gap0, gap1 = g("gap_kwh_none"), g("gap_kwh")
            table[arm] = {
                "label": ARM_LABEL[arm],
                "event_days": int(g("events").sum()),
                "asked": int(asked),
                "started": int(started),
                "requested_kwh": float(g("requested_kwh").sum()),
                "feasible_kwh": float(g("feasible_kwh").sum()),
                "delivered_kwh": float(g("delivered_kwh").sum()),
                "delivered_share_of_request": _ratio(g("delivered_kwh").sum(), g("requested_kwh").sum()),
                "kwh_per_home_event": _ratio(g("delivered_kwh").sum(), started),
                "kw_per_home_event": _ratio(g("delivered_kwh").sum(), g("run_h").sum()),
                "eligible_share_of_enrolled": _ratio(g("eligible_home_events").sum(), g("enrolled_home_events").sum()),
                # Homes that passed every check at least once: the ones it would make sense to fit with a monitor.
                "eligible_share_of_ever_eligible": _ratio(
                    g("eligible_home_events").sum(), g("ever_eligible_home_events").sum()
                ),
                "ever_eligible_share_of_enrolled": _ratio(
                    g("ever_eligible_home_events").sum(), g("enrolled_home_events").sum()
                ),
                "gap_reduction_kwh_per_season": interval(gap0 - gap1),
                "gap_reduction_share": _ratio((gap0 - gap1).sum(), gap0.sum()),
                "overload_minutes_change_per_season": interval(g("overload_min") - g("overload_min_none")),
                "peak_reduction_share_on_event_days": _ratio(
                    (g("peak_kw_sum_none") - g("peak_kw_sum")).sum(), g("peak_kw_sum_none").sum()
                ),
                "mean_rebound_kw": _ratio(g("rebound_kw_sum").sum(), g("events").sum()),
                "new_peak_day_share": _ratio(g("new_peak_days").sum(), g("events").sum()),
                "reserve_breaches": int(g("breaches").sum()),
                "reserve_breach_rate": _ratio(g("breaches").sum(), started),
                "reserve_breach_rate_upper95": upper_rate(int(g("breaches").sum()), int(started)) if started else None,
                "harm_home_hours": float(g("harm_h").sum()),
                "harm_same_cut_home_hours": float(g("harm_same_cut_h").sum()),
                "harm_seeds": int((g("harm_h") > 0).sum()),
                "backup_gain_home_hours": float(g("backup_gain_h").sum()),
                "backup_short_home_hours": float(g("short_h").sum()),
                "shed_home_hours_avoided_per_season": interval(g("shed_home_h_none") - g("shed_home_h")),
                "shed_home_hours_none": float(g("shed_home_h_none").sum()),
                "essential_unserved_hours_avoided_per_season": interval(
                    g("essential_unserved_h_none") - g("essential_unserved_h")
                ),
                "mean_depth": float(np.mean([x for x in g("mean_depth") if x > 0] or [0])),
                "max_depth": float(g("max_depth").max()),
                "recharge_per_delivered": _ratio(g("recharge_kwh").sum(), g("delivered_kwh").sum()),
                "wear_inr_per_kwh": _ratio(g("wear_inr").sum(), g("delivered_kwh").sum()),
                "jain": float(np.mean([x for x in g("fair_jain") if x > 0] or [0])),
                "gini": float(np.mean(g("fair_gini"))),
                "max_events_per_home": int(g("fair_max_events").max()),
                "share_of_homes_used": float(np.mean(g("fair_share_used"))),
                "starts_over_battery_rate": int(g("over_rate").sum()),
                "starts_over_event_depth": int(g("over_depth").sum()),
                "hours_without_supply_after_events": float(g("cut_after_event_h").sum()),
                "recharge_before_23_share": _ratio(g("recharge_evening_kwh").sum(), g("recharge_kwh").sum()),
                "net_inr_per_season": interval(g("net_inr")),
                "exported_kwh": float(g("export_kwh").sum()),
            }
        out[cond] = table
    out["forecast"] = _forecast_summary(results)
    return out


def _ratio(a: float, b: float) -> float | None:
    return float(a / b) if b else None


def _forecast_summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    f = [r["forecast"] for r in results]
    names = list(f[0]["mae"])
    picked = np.array([x["mae"][x["method"]] for x in f])
    return {
        "mae_kw": {n: interval([x["mae"][n] for x in f]) for n in names},
        "evening_mae_kw": {n: interval([x["evening_mae"][n] for x in f]) for n in names},
        "chosen": {n: sum(x["method"] == n for x in f) for n in names},
        "chosen_mae_kw": interval(picked),
        "skill_against_last_week": interval([1 - x["mae"][x["method"]] / x["mae"]["last_week"] for x in f]),
        "skill_against_7_day_mean": interval([1 - x["mae"][x["method"]] / x["mae"]["mean_7_days"] for x in f]),
        "coverage_of_80_range": interval([x["coverage"] for x in f]),
        "season_mae_kw": interval([x["season_mae"] for x in f]) if all("season_mae" in x for x in f) else None,
        "peak_error_kw": interval([x["peak_error_kw"] for x in f if x["peak_error_kw"] is not None]),
        "mean_evening_kw": float(np.mean([x["mean_evening_kw"] for x in f])),
        "solar_mae_kw": {n: interval([x["solar_mae"][n] for x in f]) for n in f[0]["solar_mae"]},
    }


PRODUCT = "forecast_rebound"
STRICT = 0.995  # each superiority test uses a 99.5% interval, because more than ten hypotheses are read together
MIN_GAIN = 0.01  # a gain in the gap covered counts only from 1% of the gap upwards


def verdicts(results: list[dict[str, Any]], stress: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The registered decision rules, applied as written in docs/vpp/EXPERIMENT_REGISTER.md."""

    def g(cond: str, arm: str, key: str) -> np.ndarray:
        return col(results, cond, arm, key)

    def per_event(cond: str, arm: str, key: str) -> np.ndarray:
        return g(cond, arm, key) / np.maximum(g(cond, arm, "events"), 1)

    out: list[dict[str, Any]] = []

    def add(hid: str, claim: str, rule: str, passed: bool | None, **values: Any) -> None:
        out.append({"id": hid, "claim": claim, "rule": rule, "result": "PASS" if passed else "FAIL", "values": values})

    # One condition only: the shedding seasons repeat mostly the same home-days, so adding them would count twice.
    starts = int(g("faults", PRODUCT, "started").sum())
    breaches = int(g("faults", PRODUCT, "breaches").sum())
    bound = upper_rate(breaches, starts)
    add(
        "H1", "Batteries almost never go below the protected reserve", "95% upper bound of the breach rate at most 1%",
        bound <= 0.01, breaches=breaches, starts=starts, rate=breaches / max(starts, 1), upper95=bound,
    )  # fmt: skip
    for hid, cond, claim in (
        ("H2", "faults", "Events do not shorten backup in power cuts"),
        ("H2b", "shedding", "The same when the operator also sheds load in turn"),
    ):
        harm = g(cond, PRODUCT, "harm_h")
        # A season without events cannot show harm, so it does not count.
        n = int((g(cond, PRODUCT, "events") > 0).sum())
        add(
            hid, claim, "Any harm is reported; harm in more than 5% of the seeds that had events fails", int((harm > 0).sum()) <= 0.05 * n,
            home_hours=float(harm.sum()), seeds_with_harm=int((harm > 0).sum()), seeds=n,
            same_cut_home_hours=float(g(cond, PRODUCT, "harm_same_cut_h").sum()),
            home_hours_gained=float(g(cond, PRODUCT, "backup_gain_h").sum()),
            hours_without_supply_after_events=float(g(cond, PRODUCT, "cut_after_event_h").sum()),
        )  # fmt: skip
    table = stress_table(stress)
    worst = table["2 hours"]
    add(
        "H2c", "The same when a two-hour cut starts the moment the event window ends",
        "Any harm is reported; harm in more than 5% of the seeds that had events fails", worst["seeds_with_harm"] <= 0.05 * worst["seeds"],
        **{k.replace(" ", "_"): x for k, x in table.items()},
    )  # fmt: skip
    cut = g("faults", PRODUCT, "gap_kwh_none") - g("faults", PRODUCT, "gap_kwh")
    iv, share = interval(cut, STRICT), float(cut.sum() / max(g("faults", PRODUCT, "gap_kwh_none").sum(), 1e-9))
    add(
        "H3", "Events cover a material part of the evening supply gap", "Interval above 0 and at least 10% of the gap",
        iv["low"] > 0 and share >= 0.10, kwh_per_season=iv, share=share,
    )  # fmt: skip
    p0, p1 = max(g("faults", PRODUCT, "peak_kw_sum_none").sum(), 1e-9), g("faults", PRODUCT, "peak_kw_sum").sum()
    add(
        "H4", "Events cut the evening peak by a material amount", "At least 2% on event days",
        (p0 - p1) / p0 >= 0.02, share=float((p0 - p1) / p0),
        kw_per_event_day=interval((g("faults", PRODUCT, "peak_kw_sum_none") - g("faults", PRODUCT, "peak_kw_sum")) / np.maximum(g("faults", PRODUCT, "events"), 1)),
    )  # fmt: skip
    d = interval(
        per_event("faults", "forecast", "rebound_kw_sum") - per_event("faults", PRODUCT, "rebound_kw_sum"), STRICT
    )
    add("H5", "Managed recharge lowers the rebound", "Interval of the difference above 0", d["low"] > 0, kw_lower=d)
    d = interval(g("shedding", PRODUCT, "shed_home_h_none") - g("shedding", PRODUCT, "shed_home_h"), STRICT)
    add(
        "H6", "Events avoid some load shedding", "Interval of home-hours avoided above 0", d["low"] > 0,
        home_hours_avoided_per_season=d,
        share=float(1 - g("shedding", PRODUCT, "shed_home_h").sum() / max(g("shedding", PRODUCT, "shed_home_h_none").sum(), 1e-9)),
    )  # fmt: skip
    gap = float(g("faults", PRODUCT, "gap_kwh_none").sum())
    for hid, arm, other, claim in (
        (
            "H7",
            "forecast",
            "random",
            "Ordering homes by the forecast rule covers more of the gap than drawing them at random",
        ),
        ("H11", PRODUCT, "fixed", "The product covers more of the gap than a fixed list called at 19:00 to 21:00"),
    ):
        more = g("faults", other, "gap_kwh") - g("faults", arm, "gap_kwh")
        d, share = interval(more, STRICT), float(more.sum() / max(gap, 1e-9))
        add(hid, claim, "Interval above 0 and at least 1% of the gap", d["low"] > 0 and share >= MIN_GAIN, kwh_more=d,
            share_of_gap=share, homes_asked=[int(g("faults", arm, "asked").sum()), int(g("faults", other, "asked").sum())])  # fmt: skip
    d = interval(g("faults", "rotation", "fair_jain") - g("faults", "random", "fair_jain"), STRICT)
    add("H8", "Rotation spreads events more evenly than random choice", "Interval of Jain index above 0", d["low"] > 0,
        jain_higher=d, jain_fixed_list=float(g("faults", "fixed", "fair_jain").mean()))  # fmt: skip
    d = interval(g("faults", PRODUCT, "net_inr"), STRICT)
    add("H9", "Energy alone pays for the event and the battery wear", "Interval above 0 at base prices", d["low"] > 0,
        inr_per_season=d)  # fmt: skip
    f = [r["forecast"] for r in results]
    d = interval([x["mae"]["mean_7_days"] - x["mae"][x["method"]] for x in f], STRICT)
    add("H10", "The chosen forecast beats a 7-day average", "Interval above 0", d["low"] > 0, kw_lower_error=d)
    c = interval([x["coverage"] for x in f])
    add("H10b", "The 80% range is honest", "Mean coverage between 75% and 85%", 0.75 <= c["mean"] <= 0.85, coverage=c)
    return out


OUTSIDE = ("src/urjasetu/lab/synth.py", "src/urjasetu/lab/fairness.py", "scripts/vpp_benchmark.py")


def code_fingerprint() -> str:
    """SHA-256 over every file of ours that decides a result: the engine, the random streams, the fairness measures and the
    script that runs the experiments. API and presentation files are left out."""
    here = Path(__file__).parent
    skip = {"api.py", "service.py", "network.py", "economics.py", "notifications.py", "events.py", "evidence.py"}
    skip |= {"__init__.py"}
    h = hashlib.sha256()
    for p in sorted(here.glob("*.py")):
        if p.name not in skip:
            h.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    for name in OUTSIDE:
        h.update(name.encode() + b"\0" + (here.parents[2] / name).read_bytes() + b"\0")
    return h.hexdigest()


def provenance(scenario: str, seeds: Sequence[int]) -> dict[str, Any]:
    import lightgbm
    import scipy

    cfg = RunConfig(scenario=SCENARIOS[scenario], seed=seeds[0], season_days=SEASON_DAYS, stress_last_day=False)
    return {
        "label": "SIMULATED on SYNTHETIC neighbourhoods. Not field data.",
        "engine": VPP_VERSION,
        "safety": SAFETY_VERSION,
        "code_fingerprint": code_fingerprint(),
        "config_hash_first_seed": cfg.config_hash(),
        "scenario": scenario,
        "seeds": [seeds[0], seeds[-1], len(seeds)],
        "season_days": SEASON_DAYS,
        "data": "Generated by src/urjasetu/vpp/world.py. No real data is read.",
        "bootstrap": {"resamples": RESAMPLES, "seed": BOOT_SEED, "unit": "seed"},
        "python": platform.python_version(),
        "machine": platform.machine(),
        "numpy": np.__version__,
        "lightgbm": lightgbm.__version__,
        "scipy": scipy.__version__,
    }
