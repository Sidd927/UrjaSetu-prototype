"""One event day, with and without the event. Every number is a paired difference on the same draws. SIMULATED."""

from __future__ import annotations

from typing import Any

import numpy as np

from .config import BLOCK_HOURS
from .twin import DayResult
from .world import World

Array = np.ndarray


def compare(world: World, base: DayResult, ev: DayResult, window: tuple[int, int] | None) -> dict[str, Any]:
    """Effects of the event on import, the supply gap, transformers, rebound, batteries and backup."""
    f, sc = world.fleet, world.cfg.scenario
    rating = sc.rating_kw
    supply = world.supply(world.hist + base.day, forecast=False)
    a, b = window or (76, 84)
    inside = slice(a, b)
    after = slice(b, 96)
    evening = slice(68, 96)
    db, de = base.total_load, ev.total_load
    gap_b, gap_e = np.maximum(db - supply, 0.0), np.maximum(de - supply, 0.0)
    served = float(ev.event_ac.sum())
    delivered = float(sum(o.delivered_kwh for o in ev.outcomes))  # inside the agreed slots: what is settled
    clock_evening = slice(72, 92)  # 18:00 to 23:00
    in_window = float(ev.event_ac[:, inside].sum())
    recharge_extra = float(ev.recharge_ac.sum() - base.recharge_ac.sum())
    # energy still owed to the batteries at midnight, at the socket
    usable = np.maximum(f.usable_kwh, 1e-9)
    owed = float(((base.soc[:, -1] - ev.soc[:, -1]) * usable / np.maximum(f.eta_chg, 1e-9)).sum())
    needed = float(((ev.battery_dc - base.battery_dc) / np.maximum(f.eta_chg, 1e-9)).sum())
    over_b, over_e = base.dt_load > rating, ev.dt_load > rating
    worst = int(np.argmax(base.dt_load[:, evening].max(axis=1)))
    delta_after = (de - db)[after]
    # A home's import can never fall below the load that is not on its inverter. If it did, that power came from a battery
    # through the meter. This measures it instead of assuming it.
    unbacked = world.total[base.day] - world.backed[base.day] * f.has_inverter[:, None]
    lit = ~(ev.dt_out[f.dt] | world.home_cut[base.day])
    export = float(np.maximum(unbacked - ev.home_import, 0.0)[lit].sum()) * BLOCK_HOURS
    per_dt = [
        {
            "transformer": k + 1,
            "rating_kw": rating,
            "peak_kw_without": float(base.dt_load[k, evening].max()),
            "peak_kw_with": float(ev.dt_load[k, evening].max()),
            "minutes_over_without": int(over_b[k].sum()) * 15,
            "minutes_over_with": int(over_e[k].sum()) * 15,
            "reduction_kw_mean": float((base.dt_load[k, inside] - ev.dt_load[k, inside]).mean()),
            "rebound_kw_max": float(max(0.0, (ev.dt_load[k, after] - base.dt_load[k, after]).max())) if b < 96 else 0.0,
        }
        for k in range(sc.n_transformers)
    ]
    return {
        "delivered_kwh": delivered,
        "late_kwh": max(0.0, served - delivered),  # after the slot, in homes that switched back late: counted, not paid
        "evening_kwh_without": float(db[clock_evening].sum()) * BLOCK_HOURS,
        "evening_kwh_with": float(de[clock_evening].sum()) * BLOCK_HOURS,
        "delivered_in_window_kwh": in_window,
        "import_reduction_window_kwh": float((db - de)[inside].sum()) * BLOCK_HOURS,
        "mean_reduction_kw": float((db - de)[inside].mean()),
        "max_reduction_kw": float(max(0.0, (db - de)[inside].max())),
        "peak_kw_without": float(db[evening].max()),
        "peak_kw_with": float(de[evening].max()),
        "peak_block_without": int(68 + np.argmax(db[evening])),
        "peak_block_with": int(68 + np.argmax(de[evening])),
        "gap_kwh_without": float(gap_b.sum()) * BLOCK_HOURS,
        "gap_kwh_with": float(gap_e.sum()) * BLOCK_HOURS,
        "gap_minutes_without": int((gap_b > 0.02 * supply).sum()) * 15,
        "gap_minutes_with": int((gap_e > 0.02 * supply).sum()) * 15,
        "overload_minutes_without": int(over_b.sum()) * 15,
        "overload_minutes_with": int(over_e.sum()) * 15,
        "rebound_kw_max": float(max(0.0, delta_after.max())) if len(delta_after) else 0.0,
        "rebound_block": int(b + np.argmax(delta_after)) if len(delta_after) else None,
        "load_after_event_max_kw": float(de[after].max()) if len(delta_after) else 0.0,
        "new_peak_created": bool(len(delta_after) and de[after].max() > db[evening].max() + 1e-6),
        "recharge_extra_today_kwh": recharge_extra,
        "recharge_owed_kwh": max(0.0, owed),
        "recharge_total_kwh": needed,
        "battery_dc_kwh": float((ev.battery_dc - base.battery_dc).sum()),
        "loss_kwh": needed - served,
        "essential_unserved_h_without": float(base.essential_unserved_h.sum()),
        "essential_unserved_h_with": float(ev.essential_unserved_h.sum()),
        "backup_harm_h": float(
            np.maximum(ev.essential_unserved_h - base.essential_unserved_h, 0.0)[f.has_inverter].sum()
        ),
        "outage_home_h_without": float((base.dt_out[f.dt].sum()) * BLOCK_HOURS),
        "outage_home_h_with": float((ev.dt_out[f.dt].sum()) * BLOCK_HOURS),
        "reserve_breaches": sum(o.reserve_breach for o in ev.outcomes),
        "worst_transformer": worst + 1,
        "transformers": per_dt,
        "over_battery_rate": sum(o.over_rate for o in ev.outcomes),
        "over_event_depth": sum(o.over_depth for o in ev.outcomes),
        "export_kwh": 0.0 if export < 1e-9 else export,
    }


def fairness(events: list[list[int]], eligible_ever: Array) -> dict[str, float | int | None]:
    """How evenly events are spread over homes that could have been asked at least once."""
    from urjasetu.lab.fairness import gini, jain

    x = np.array([len(e) for e in events], dtype=float)[eligible_ever]
    if len(x) == 0 or x.sum() == 0:
        return {"homes": len(x), "jain": None, "gini": None, "max_events": 0, "mean_events": 0.0, "share_used": 0.0}
    return {
        "homes": len(x),
        "jain": jain(x),
        "gini": gini(x),
        "max_events": int(x.max()),
        "mean_events": float(x.mean()),
        "share_used": float((x > 0).mean()),
    }
