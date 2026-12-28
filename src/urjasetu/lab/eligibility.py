"""Hard eligibility rules with reason codes (SI-01..SI-08, SI-12). Runs BEFORE selection.

A home failing any mandatory rule is excluded regardless of how much it could contribute.
These are SOFTWARE POLICY checks inside a simulation, not certified electrical protection.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import DT_H, SafetyPolicy
from .domain import Snapshot, reason

MIN_USEFUL_KW = 0.03


@dataclass
class Assessment:
    eligible: bool
    reasons: list[dict[str, Any]]
    est_kw: float
    planned_dc_kwh: float
    reserve_kwh: float
    reserve_soc: float
    post_soc_lb: float
    post_backup_h: float
    soc_lb: float


def energy_terms(s: Snapshot, h: int, duration_h: float, policy: SafetyPolicy) -> dict[str, float]:
    """Conservative (lower-confidence) energy budget for one home. Planner units, kWh."""
    emax = float(s.emax_est_kwh[h])
    soc_lb = max(0.0, float(s.soc_est[h] - policy.confidence_z * s.soc_sigma[h]))
    e_lb = soc_lb * emax
    est_kw = float(min(s.est_backed_kw[h], s.inverter_kw[h]))
    planned_dc = est_kw * duration_h / float(s.eta_inv[h])
    e_cut = float(s.cutoff_frac[h]) * emax
    backup_need = policy.backup_floor_hours * float(s.critical_kw[h]) / float(s.eta_inv[h])
    reserve = max(policy.min_soc_floor * emax, e_cut + backup_need)
    post = e_lb - planned_dc
    return {
        "emax": emax, "soc_lb": soc_lb, "e_lb": e_lb, "est_kw": est_kw, "planned_dc": planned_dc,
        "reserve": reserve, "post_soc_lb": post / emax if emax > 0 else 0.0,
        "post_backup_h": max(0.0, post - e_cut) * float(s.eta_inv[h]) / max(float(s.critical_kw[h]), 1e-9),
        "dod": planned_dc / emax if emax > 0 else 1.0,
    }


def assess(s: Snapshot, h: int, duration_h: float, policy: SafetyPolicy) -> Assessment:
    rs: list[dict[str, Any]] = []
    if not s.has_inverter[h]:
        return Assessment(False, [reason("EXCL_NO_INVERTER")], 0, 0, 0, 0, 0, 0, 0)
    if not s.participant[h]:
        return Assessment(False, [reason("EXCL_NO_CONSENT")], 0, 0, 0, 0, 0, 0, 0)
    if s.medical[h]:
        rs.append(reason("EXCL_CRITICAL_LOAD"))
    if s.events_today[h] >= policy.max_events_per_day:
        rs.append(reason("EXCL_DAILY_CAP", s.events_today[h], policy.max_events_per_day, "events"))
    if s.events_week[h] >= policy.max_events_per_week:
        rs.append(reason("EXCL_EVENT_BUDGET", s.events_week[h], policy.max_events_per_week, "events/7d"))
    if s.events_year[h] >= policy.max_events_per_year:
        rs.append(reason("EXCL_EVENT_BUDGET", s.events_year[h], policy.max_events_per_year, "events/yr"))
    if not s.telemetry_fresh[h]:
        rs.append(reason("EXCL_TELEMETRY_STALE"))
    if s.on_outage[h]:
        rs.append(reason("EXCL_ON_OUTAGE"))
    if s.recovering[h]:
        rs.append(reason("EXCL_RECOVERING"))
    if s.soc_sigma[h] > policy.soc_sigma_max:
        rs.append(reason("EXCL_SOC_UNCERTAIN", s.soc_sigma[h], policy.soc_sigma_max, "SOC sigma"))
    if s.soh_est[h] < policy.soh_min:
        rs.append(reason("EXCL_BATTERY_DEGRADED", s.soh_est[h], policy.soh_min, "SOH"))
    t = energy_terms(s, h, duration_h, policy)
    max_dod = policy.max_dod_lfp if s.lfp[h] else policy.max_dod_lead_acid
    if t["est_kw"] < MIN_USEFUL_KW:
        rs.append(reason("EXCL_NEGLIGIBLE_LOAD", t["est_kw"], MIN_USEFUL_KW, "kW"))
    if t["dod"] > max_dod:
        rs.append(reason("EXCL_DOD_CAP", t["dod"], max_dod, "DoD"))
    if t["post_soc_lb"] < policy.min_soc_floor:
        rs.append(reason("EXCL_SOC_FLOOR", t["post_soc_lb"], policy.min_soc_floor, "SOC"))
    if t["post_backup_h"] < policy.backup_floor_hours:
        rs.append(reason("EXCL_BACKUP_FLOOR", t["post_backup_h"], policy.backup_floor_hours, "h"))
    emax = t["emax"]
    return Assessment(
        eligible=not rs, reasons=rs, est_kw=t["est_kw"], planned_dc_kwh=t["planned_dc"], reserve_kwh=t["reserve"],
        reserve_soc=t["reserve"] / emax if emax > 0 else 1.0, post_soc_lb=t["post_soc_lb"],
        post_backup_h=t["post_backup_h"], soc_lb=t["soc_lb"],
    )


def window_hours(start: int, end: int) -> float:
    return (end - start) * DT_H


MIN_SLOT_BLOCKS = 2  # 30 min: shortest useful interruption


def max_feasible_blocks(s: Snapshot, h: int, max_blocks: int, policy: SafetyPolicy) -> tuple[int, str | None]:
    """Longest interruption (blocks) that keeps every energy constraint (SI-02/03/05) satisfied.

    Returns (n_blocks, binding_code). n_blocks < MIN_SLOT_BLOCKS means the home must be excluded.
    """
    best, code = 0, None
    for n in range(max_blocks, 0, -1):
        t = energy_terms(s, h, n * DT_H, policy)
        max_dod = policy.max_dod_lfp if s.lfp[h] else policy.max_dod_lead_acid
        fails = []
        if t["dod"] > max_dod:
            fails.append("EXCL_DOD_CAP")
        if t["post_soc_lb"] < policy.min_soc_floor:
            fails.append("EXCL_SOC_FLOOR")
        if t["post_backup_h"] < policy.backup_floor_hours:
            fails.append("EXCL_BACKUP_FLOOR")
        if not fails:
            return n, code
        if code is None:
            code = fails[0]
    return best, code
