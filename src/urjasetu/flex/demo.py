"""Single-seed paired run packaged for the web view (SIMULATED; illustrative, not a confirmatory result)."""

from __future__ import annotations

from typing import Any

import numpy as np

from . import FLEX_ENGINE_VERSION, SIMULATION_LABEL
from .config import BLOCKS_PER_DAY, DT_H, FlexScenario
from .context import LABEL_NAMES
from .engine import CAUSE_NAMES, ArmResult, simulate
from .experiment import check_seeds, code_fingerprint
from .metrics import arm_metrics, home_mains, invariants, paired_metrics
from .policy import readiness_targets
from .world import World, make_world


def _r(x: np.ndarray, nd: int = 4) -> list[float]:
    return [round(float(v), nd) for v in np.asarray(x).reshape(-1)]


def _day_series(world: World, r: ArmResult, d: int) -> dict[str, Any]:
    fl = world.fleet
    sl = slice(d * BLOCKS_PER_DAY, (d + 1) * BLOCKS_PER_DAY)
    inv, enr = fl.has_inverter, fl.enrolled
    mains = home_mains(world, r)[sl]
    soc = r.soc[sl]
    return {
        "group_kw": _r(r.group_kw[sl], 2),
        "prospective_kw": _r(r.dt_prosp_kw[sl].sum(axis=1), 2),
        "charge_kw": _r(r.charge_kw[sl], 3),
        "charge_kw_enrolled": _r(r.charge_kw_enrolled[sl], 3),
        "homes_without_supply": [int(v) for v in (~mains).sum(axis=1)],
        "homes_critical_unserved": [int(v) for v in r.crit_flag[sl].sum(axis=1)],
        "mean_soc_inverter": _r(soc[:, inv].mean(axis=1) if inv.any() else np.zeros(BLOCKS_PER_DAY), 4),
        "mean_soc_enrolled": _r(soc[:, enr].mean(axis=1) if enr.any() else np.zeros(BLOCKS_PER_DAY), 4),
        "dt_cause": [[int(c) for c in row] for row in r.dt_cause[sl].T],
        "dt_load_kw": [_r(row, 2) for row in r.dt_load_kw[sl].T],
    }


def pick_day(world: World, base: ArmResult) -> int:
    """The day with the most critical-load interruption inside gap windows in the baseline (ties: earliest)."""
    W = world.ctx.gap_window.reshape(-1)
    per_day = (base.crit_flag & W[:, None]).sum(axis=1).reshape(world.season_days, BLOCKS_PER_DAY).sum(axis=1)
    return int(np.argmax(per_day))


def bundle(sc: FlexScenario, seed: int, arm: str = "coordinated", day: int | None = None) -> dict[str, Any]:
    check_seeds([seed])
    sc = sc.with_seed(seed)
    world = make_world(sc)
    base = simulate(sc, world, "baseline")
    res = simulate(sc, world, arm)  # type: ignore[arg-type]
    d = pick_day(world, base) if day is None else int(np.clip(day, 0, world.season_days - 1))
    ctx, fl = world.ctx, world.fleet
    sl = slice(d * BLOCKS_PER_DAY, (d + 1) * BLOCKS_PER_DAY)
    W = ctx.gap_window.reshape(-1)
    am_b, am_a = arm_metrics(sc, world, base), arm_metrics(sc, world, res)
    pm = paired_metrics(sc, world, base, res)
    daily_b = (base.crit_flag & W[:, None]).reshape(world.season_days, BLOCKS_PER_DAY, -1).sum(axis=(1, 2)) * DT_H
    daily_a = (res.crit_flag & W[:, None]).reshape(world.season_days, BLOCKS_PER_DAY, -1).sum(axis=(1, 2)) * DT_H
    ready = readiness_targets(fl.nominal_kwh, fl.cutoff, fl.eta_inv, fl.has_inverter, world.backed_night_p90_kw,
                              sc.policy)
    sample = np.flatnonzero(fl.enrolled & ~fl.medical)[:6]
    homes = [{"id": fl.hh_id[h], "dt": int(fl.dt[h]), "segment": ("LOW", "MIDDLE", "HIGHER")[int(fl.segment[h])],
              "battery_kwh": round(float(fl.nominal_kwh[h]), 2), "chemistry": "LFP" if fl.lfp[h] else "lead-acid",
              "readiness_soc": round(float(ready[h]), 3),
              "soc_baseline": _r(base.soc[sl, h], 3), "soc_arm": _r(res.soc[sl, h], 3)} for h in sample]
    keys = ("clhi_rg_k", "clhi_rg_no_inverter_k", "dt_shed_blocks_rg", "overload_trips", "charge_kwh_rg",
            "charge_kwh_solar_window", "solar_aligned_charging_share", "loss_proxy_kwh", "max_dt_loading_pct",
            "enrolled_blocks_below_readiness_share", "psoc_dwell_hours_per_lead_acid_home", "min_soc")
    return {
        "label": SIMULATION_LABEL,
        "note": "One seed, illustrative. Confirmatory results are the holdout experiment (docs/prototype/08).",
        "engine": FLEX_ENGINE_VERSION, "code_fingerprint": code_fingerprint(), "world_fingerprint": world.fingerprint(),
        "scenario": sc.name, "config_hash": sc.config_hash(), "seed": seed, "arm": arm, "day": d,
        "days": world.season_days,
        "fleet": {"homes": fl.n, "inverter_homes": int(fl.has_inverter.sum()), "enrolled": int(fl.enrolled.sum()),
                  "medical_exempt": int(fl.medical.sum()), "transformers": sc.feeder.n_transformers,
                  "rating_kw": sc.feeder.transformer_rating_kva * sc.feeder.power_factor},
        "context_day": {
            "hours": [round(b / 4, 2) for b in range(BLOCKS_PER_DAY)],
            "deficit_pct": _r(ctx.deficit[d] * 100, 3), "curtail_pct": _r(ctx.curtail[d] * 100, 3),
            "pool_shed_pct": _r(ctx.pool_shed[d] * 100, 2),
            "demand_pu": _r(ctx.demand[d], 4), "solar_pu": _r(ctx.solar[d], 4), "wind_pu": _r(ctx.wind[d], 4),
            "net_load_pu": _r(ctx.net_load[d], 4), "label": [int(v) for v in ctx.label[d]],
            "gap_window": [bool(v) for v in ctx.gap_window[d]], "forecast_gap_day": bool(ctx.fc_gap_day[d]),
        },
        "label_names": {str(k): v for k, v in LABEL_NAMES.items()},
        "cause_names": {str(k): v for k, v in CAUSE_NAMES.items()},
        "baseline": _day_series(world, base, d), "treatment": _day_series(world, res, d),
        "season": {
            "baseline": {k: am_b[k] for k in keys}, "treatment": {k: am_a[k] for k in keys},
            "paired": {k: pm[k] for k in ("effect_k", "benefit_k", "gross_harm_k", "relative_change", "verdict",
                                          "readiness_harm_hh", "readiness_harm_battery_hh",
                                          "prospective_reduction_kw_per_participant")},
            "daily_clhi_rg_baseline": _r(daily_b, 2), "daily_clhi_rg_treatment": _r(daily_a, 2),
            "ops": {"deferral_home_blocks": am_a["deferral_home_blocks"], "gate_vetoes": am_a["gate_vetoes"],
                    "gate_approved": am_a["gate_approved"], "planner": am_a["planner"]},
            "invariants": {"baseline": invariants(world, base, sc), "treatment": invariants(world, res, sc)},
        },
        "homes": homes,
    }
