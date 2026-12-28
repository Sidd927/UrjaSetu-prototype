"""SENSE: turn the true state of a battery into what an operator would see. SIMULATED readings with error, age and gaps.

The quality score is ours, not a standard:

    0.5 x share of readings received in the last day + 0.3 x freshness + 0.2 x precision
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .config import Sensing
from .contracts import HomeRecord

if TYPE_CHECKING:
    from .twin import FleetState
    from .world import World

SIGMA = {Sensing.MONITOR: 0.05, Sensing.MAKER_APP: 0.03}  # ASSUMED one-sigma charge error
SURVEY_ERROR = 0.21  # relative error of the surveyed circuit load: 12% survey, 12% day to day, 12% within the day


def quality_score(completeness: float, age_min: float, sigma: float) -> float:
    return (
        0.5 * completeness
        + 0.3 * float(np.clip(1 - age_min / 60.0, 0, 1))
        + 0.2 * float(np.clip(1 - sigma / 0.15, 0, 1))
    )


def charge_error(world: World, i: int, z: float) -> float:
    """Error of one charge reading, share of capacity. Equals the stated error unless a sensitivity run changes it."""
    truth = world.cfg.sensor
    return SIGMA.get(world.fleet.sensing[i], 0.0) * truth.error_scale * float(z) + truth.charge_bias


def snapshot(
    world: World, state: FleetState, day: int, block: int, *, at_start: bool = False, homes: list[int] | None = None
) -> list[HomeRecord]:
    """Records for a decision at (day, block). ``at_start`` uses the second reading of the day, taken just before a slot."""
    f, u, z = world.fleet, world.u, world.z
    out = []
    usable = f.usable_kwh
    z_soc = z["soc_start"] if at_start else z["soc_plan"]
    outage_now = world.fault[day, f.dt, block] | world.home_cut[day, :, block]
    for i in range(f.n) if homes is None else homes:
        on = bool(f.enrolled[i])
        sense = f.sensing[i]
        soc = sigma = age = q = temp = None
        if sense != Sensing.NONE:
            sigma = SIGMA[sense]
            stale = u["stale"][day, i] < (0.05 if u["poor_link"][i] > 0.08 else 0.6)
            age = float(35 + 200 * u["age"][day, i]) if stale else float(1 + 14 * u["age"][day, i])
            if at_start and not stale:
                age = float(1 + 5 * u["age"][day, i])
            complete = (
                0.35 + 0.3 * u["complete"][day, i] if u["poor_link"][i] <= 0.08 else 0.88 + 0.12 * u["complete"][day, i]
            )
            q = quality_score(complete, age, sigma)
            if u["soc_missing"][day, i] >= 0.03:
                soc = float(np.clip(state.energy[i] / usable[i] + charge_error(world, i, z_soc[day, i]), 0.0, 1.0))
            if u["temp_missing"][day, i] >= 0.02:
                temp = float(world.temp[world.hist + day, block] + 1.5 + 1.5 * z["temp"][day, i])
        surveyed = on and u["surveyed"][i] >= 0.06
        out.append(
            HomeRecord(
                household_id=f.household_id[i],
                transformer=int(f.dt[i]),
                neighbourhood="N1",
                feeder="F1",
                chemistry=f.chemistry[i],
                nominal_kwh=float(f.nominal_kwh[i]) if f.has_inverter[i] else None,
                inverter_kw=float(f.inverter_kw[i]) if on else None,
                circuit_rating_kw=float(f.circuit_kw[i]) if surveyed else None,
                route=f.route[i],
                sensing=sense,
                enrolled=on,
                opted_out=bool(state.opted_out[i]),
                medical=bool(f.medical[i]),
                available=bool(u["available"][day, i] >= 0.05),
                reserve_pref=float(f.reserve_pref[i]) if on else None,
                essential_kw=float(f.essential_kw[i]) if on else None,
                language=f.language[i],
                backed_profile_kw=tuple(
                    (
                        world.backed_expected[i]
                        / world.cfg.sensor.circuit_scale
                        * (1 + 0.12 * float(np.clip(z["survey"][i], -2.5, 2.5)))
                    ).tolist()
                )
                if surveyed
                else None,
                backed_error=SURVEY_ERROR if surveyed else None,
                soc=soc,
                soc_sigma=sigma,
                soh=float(np.clip(f.soh[i] * (1 + 0.04 * z["soh"][i]), 0.3, 1.0)) if sense != Sensing.NONE else None,
                temp_c=temp,
                fault=bool(on and u["fault"][day, i] < 0.015),
                reading_age_min=age,
                quality=q,
                on_outage=bool(outage_now[i]),
                minutes_since_outage=None
                if state.last_outage_end[i] < 0
                else float((day * 96 + block - state.last_outage_end[i]) * 15),
                outage_risk=float(world.dt_risk[day, f.dt[i]]),
                events_today=sum(1 for d in state.event_days[i] if d == day),
                events_7d=sum(1 for d in state.event_days[i] if day - 7 < d <= day),
                events_365d=len(state.event_days[i]),
                consecutive_days=_streak(state.event_days[i], day),
                days_since_event=day - state.event_days[i][-1] if state.event_days[i] else None,
                efc_today=float(state.dc_today[i] / usable[i]) if usable[i] > 0 else 0.0,
            )
        )
    return out


def _streak(days: list[int], today: int) -> int:
    """Days in a row, ending yesterday, on which the home took part."""
    n, d, have = 0, today - 1, set(days)
    while d in have:
        n, d = n + 1, d - 1
    return n
