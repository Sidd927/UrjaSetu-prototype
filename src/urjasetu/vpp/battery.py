"""What one home can give: circuit-level power and energy limits.

This is the correction of the earlier overstatement (C-01 in docs/vpp/ENGINEERING_ASSUMPTIONS.md). The earlier pipeline
let a home "give" up to its whole average load, 0.8 to 1.1 kW. A battery can only replace what is wired to the inverter,
usually 0.1 to 0.4 kW.

    feasible power  = min(backed-up load, circuit rating, inverter rating, battery discharge limit)      kW, AC
    feasible energy = min(charge above the protected floor, depth limit, daily throughput left) x losses  kWh, AC
    feasible time   = feasible energy / highest likely load, rounded down to 15 minutes, inside the event limit;
                      less one hour in homes that switch back by hand, because people are sometimes late

The inverter moves the whole backed-up circuit or nothing. So a load above any rating is a refusal, not a clip.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

from .config import BLOCK_HOURS, BLOCK_MINUTES, CHEMISTRY, Chemistry, ChemistrySpec, Route, SafetyPolicy
from .contracts import HomeRecord


def drain_per_ac_kwh(ac_kw: float, nominal_kwh: float, spec: ChemistrySpec) -> float:
    """Battery-side kWh removed per kWh served at the sockets: conversion loss, plus the rate effect of lead-acid."""
    if ac_kw <= 0:
        return 1.0 / spec.eta_discharge
    rate = (ac_kw / spec.eta_discharge) / (nominal_kwh / 10.0)  # multiples of the 10-hour rate
    return max(1.0, rate ** (spec.peukert_k - 1.0)) / spec.eta_discharge


def floor_soc(record: HomeRecord, spec: ChemistrySpec, policy: SafetyPolicy, start_block: int, end_block: int) -> float:
    """Protected charge: the largest of the programme floor, the household's own choice, and two hours of the whole
    backed-up circuit after the event.

    The whole circuit, at its highest likely load, because that is what the family will find running if the power fails.
    An earlier version kept two hours of essential load only; a two-hour cut right after an event then left some homes
    short (docs/vpp/EXPERIMENT_REGISTER.md, development log).
    """
    assert record.nominal_kwh is not None and record.soh is not None and record.essential_kw is not None
    assert record.backed_profile_kw is not None and record.backed_error is not None
    usable = record.nominal_kwh * record.soh
    ahead = record.backed_profile_kw[start_block : end_block + math.ceil(policy.min_backup_hours / BLOCK_HOURS)]
    load = max(record.essential_kw, max(ahead) * (1.0 + policy.load_z * record.backed_error))
    backup = (
        spec.cutoff_soc + policy.min_backup_hours * load * drain_per_ac_kwh(load, record.nominal_kwh, spec) / usable
    )
    return max(policy.min_floor_soc, record.reserve_pref or 0.0, backup)


@dataclass(frozen=True, slots=True)
class Feasibility:
    power_kw: float  # smallest of the power limits
    power_limits: dict[str, float]
    power_binding: str
    whole_circuit_fits: bool  # the highest likely load is within every rating
    energy_ac_kwh: float
    energy_limits_dc: dict[str, float]
    energy_binding: str
    minutes: int
    floor_soc: float
    soc_low: float  # reported charge minus the error margin
    load_high_kw: float
    drain_factor: float  # battery kWh per kWh served


def feasibility(record: HomeRecord, start_block: int, blocks: int, policy: SafetyPolicy) -> Feasibility:
    """Limits for a home over a window. Call only for a record with no missing field (eligibility checks that first)."""
    r = record
    assert r.chemistry is not None and r.nominal_kwh is not None and r.soh is not None and r.soc is not None
    assert r.soc_sigma is not None and r.inverter_kw is not None and r.circuit_rating_kw is not None
    assert r.backed_profile_kw is not None and r.backed_error is not None
    spec = CHEMISTRY[Chemistry(r.chemistry)]
    usable = r.nominal_kwh * r.soh
    window = r.backed_profile_kw[start_block : start_block + blocks]
    load = sum(window) / len(window)
    load_high = max(window) * (1.0 + policy.load_z * r.backed_error)
    limits = {
        "backed-up load": load,
        "circuit rating": r.circuit_rating_kw,
        "inverter rating": r.inverter_kw,
        "battery discharge limit": spec.max_discharge_c * r.nominal_kwh * spec.eta_discharge,
    }
    binding = min(limits, key=lambda k: limits[k])
    fits = load_high <= min(v for k, v in limits.items() if k != "backed-up load") + 1e-12

    floor = floor_soc(r, spec, policy, start_block, start_block + blocks)
    soc_low = max(0.0, r.soc - policy.soc_z * r.soc_sigma)
    energy = {
        "charge above the protected floor": max(0.0, soc_low - floor) * usable,
        "depth limit for this chemistry": spec.max_event_depth * usable,
        "daily battery use left": max(0.0, policy.max_daily_efc - r.efc_today) * usable,
    }
    drain = drain_per_ac_kwh(load_high, r.nominal_kwh, spec)
    # Homes that switch back by hand are sometimes late, so the reserve must also survive an extra hour. The depth and
    # daily limits protect battery life, not backup, and apply to the planned slot.
    late = policy.late_return_minutes / 60.0 if r.route == Route.HOUSEHOLD else 0.0
    energy["charge above the protected floor"] = max(
        0.0, energy["charge above the protected floor"] - load_high * late * drain
    )
    e_binding = min(energy, key=lambda k: energy[k])
    ac = energy[e_binding] / drain
    minutes = 0
    if load_high > 0:
        minutes = math.floor(ac / load_high * 60.0 / BLOCK_MINUTES + 1e-9) * BLOCK_MINUTES
    minutes = min(minutes, policy.max_event_minutes, blocks * BLOCK_MINUTES)
    return Feasibility(
        power_kw=limits[binding],
        power_limits=limits,
        power_binding=binding,
        whole_circuit_fits=fits,
        energy_ac_kwh=ac,
        energy_limits_dc=energy,
        energy_binding=e_binding,
        minutes=minutes,
        floor_soc=floor,
        soc_low=soc_low,
        load_high_kw=load_high,
        drain_factor=drain,
    )


def cycles_at(depth: float, spec: ChemistrySpec) -> float:
    """Cycle life at a depth, by log-linear interpolation. Held flat outside the known points, never extrapolated up."""
    pts = spec.cycle_life
    if depth <= pts[0][0]:
        return pts[0][1]
    for (d0, c0), (d1, c1) in itertools.pairwise(pts):
        if depth <= d1:
            w = (depth - d0) / (d1 - d0)
            return math.exp(math.log(c0) * (1 - w) + math.log(c1) * w)
    return pts[-1][1]


def wear_inr(dc_kwh: float, nominal_kwh: float, soh: float, spec: ChemistrySpec, field_derate: float = 0.6) -> float:
    """Replacement cost used up by one discharge. A proxy: laboratory cycles, cut to 60% for heat and partial charge.

    It is not zero, and nothing here says battery life is unaffected.
    """
    usable = nominal_kwh * soh
    if dc_kwh <= 0 or usable <= 0:
        return 0.0
    depth = min(1.0, dc_kwh / usable)
    # The cost of one cycle at this depth; for shallow cycles below the first point, in proportion to energy.
    first = spec.cycle_life[0][0]
    share = depth / first if depth < first else 1.0
    return share * nominal_kwh * spec.replacement_inr_per_kwh / (cycles_at(max(depth, first), spec) * field_derate)


def backup_hours(soc: float, record: HomeRecord) -> float:
    """Hours of essential load left before the inverter cuts off."""
    assert record.chemistry is not None and record.nominal_kwh and record.soh and record.essential_kw
    spec = CHEMISTRY[Chemistry(record.chemistry)]
    dc = max(0.0, soc - spec.cutoff_soc) * record.nominal_kwh * record.soh
    return dc / (record.essential_kw * drain_per_ac_kwh(record.essential_kw, record.nominal_kwh, spec))


def slot_dc_kwh(kw: tuple[float, ...] | list[float], nominal_kwh: float, spec: ChemistrySpec) -> float:
    return sum(p * BLOCK_HOURS * drain_per_ac_kwh(p, nominal_kwh, spec) for p in kw)
