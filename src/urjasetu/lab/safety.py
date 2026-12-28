"""Independent SafetyGate (SI-01..SI-20): re-validates every planned home with its own code.

Deliberately does NOT import ``eligibility`` or ``dispatch`` (defence in depth: a bug in the
selector or the eligibility rules cannot silently approve an unsafe plan). Any violation vetoes
that home; the plan proceeds without it (fail-closed per home).

This is a SOFTWARE POLICY check inside a simulation. It is not, and must never be described as,
certified electrical protection.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from .config import DT_H, SafetyPolicy
from .domain import HomePlan, Snapshot

GATE_VERSION = "safety-gate-1.1"  # 1.1: NaN readings fail closed


@dataclass(frozen=True)
class Violation:
    rule: str
    detail: str


def check_home(p: HomePlan, s: Snapshot, policy: SafetyPolicy, estop_active: bool) -> list[Violation]:
    h = p.h
    v: list[Violation] = []
    if estop_active:
        v.append(Violation("SI-15", "emergency stop active"))
    if not (s.has_inverter[h] and s.participant[h]):
        v.append(Violation("SI-01", "no valid consent / no inverter"))
    if s.medical[h]:
        v.append(Violation("SI-01", "critical/medical load exemption"))
    if s.events_today[h] >= 1 or s.events_today[h] >= policy.max_events_per_day:
        v.append(Violation("SI-04", "daily event cap"))
    if s.events_week[h] >= policy.max_events_per_week or s.events_year[h] >= policy.max_events_per_year:
        v.append(Violation("SI-12", "event budget"))
    if not s.telemetry_fresh[h]:
        v.append(Violation("SI-07", "telemetry not fresh"))
    if s.on_outage[h] or s.recovering[h]:
        v.append(Violation("SI-08", "outage or recovery in progress"))
    # Every numeric check below is written as "not (within limits)", so a NaN reading fails closed.
    if not s.soc_sigma[h] <= policy.soc_sigma_max:
        v.append(Violation("SI-05", "SOC estimate too uncertain"))
    if not s.soh_est[h] >= policy.soh_min:
        v.append(Violation("SI-06", "battery health below minimum"))
    duration_h = (p.end_block - p.start_block) * DT_H
    if not 0 < duration_h <= policy.max_event_hours + 1e-9:
        v.append(Violation("SI-02", f"duration {duration_h:.2f} h outside (0, max]"))
    if not 0 <= p.planned_kw <= float(s.inverter_kw[h]) + 1e-9:
        v.append(Violation("SI-17", "planned kW outside device capability"))
    # Energy: recompute independently from the lower-confidence SOC.
    emax = float(s.emax_est_kwh[h])
    soc_est, sigma, eta = float(s.soc_est[h]), float(s.soc_sigma[h]), float(s.eta_inv[h])
    if not emax > 0:
        v.append(Violation("SI-02", "unknown capacity"))
        return v
    if not (math.isfinite(soc_est) and math.isfinite(sigma) and 0 < eta <= 1):
        v.append(Violation("SI-02", "charge estimate or inverter efficiency missing"))
        return v
    soc_lb = max(0.0, soc_est - policy.confidence_z * sigma)
    draw_dc = p.planned_kw * duration_h / eta
    remaining = soc_lb * emax - draw_dc
    max_dod = policy.max_dod_lfp if s.lfp[h] else policy.max_dod_lead_acid
    if not draw_dc / emax <= max_dod + 1e-9:
        v.append(Violation("SI-02", f"depth of discharge {draw_dc / emax:.2f} > {max_dod:.2f}"))
    if not remaining / emax >= policy.min_soc_floor - 1e-9:
        v.append(Violation("SI-02", f"post-event SOC {remaining / emax:.2f} < floor {policy.min_soc_floor:.2f}"))
    critical_kw = float(s.critical_kw[h])
    backup_h = max(0.0, remaining - float(s.cutoff_frac[h]) * emax) * eta / max(critical_kw, 1e-9)
    if not (math.isfinite(critical_kw) and backup_h >= policy.backup_floor_hours - 1e-9):
        v.append(Violation("SI-03", f"post-event backup {backup_h:.2f} h < {policy.backup_floor_hours:.2f} h"))
    return v
    soc_lb = max(0.0, float(s.soc_est[h]) - policy.confidence_z * float(s.soc_sigma[h]))
    draw_dc = p.planned_kw * duration_h / float(s.eta_inv[h])
    remaining = soc_lb * emax - draw_dc
    max_dod = policy.max_dod_lfp if s.lfp[h] else policy.max_dod_lead_acid
    if draw_dc / emax > max_dod + 1e-9:
        v.append(Violation("SI-02", f"depth of discharge {draw_dc / emax:.2f} > {max_dod:.2f}"))
    if remaining / emax < policy.min_soc_floor - 1e-9:
        v.append(Violation("SI-02", f"post-event SOC {remaining / emax:.2f} < floor {policy.min_soc_floor:.2f}"))
    backup_h = max(0.0, remaining - float(s.cutoff_frac[h]) * emax) * float(s.eta_inv[h]) / max(float(s.critical_kw[h]), 1e-9)
    if backup_h < policy.backup_floor_hours - 1e-9:
        v.append(Violation("SI-03", f"post-event backup {backup_h:.2f} h < {policy.backup_floor_hours:.2f} h"))
    return v


def validate_plan(selected: list[HomePlan], s: Snapshot, policy: SafetyPolicy,
                  estop_active: bool) -> tuple[list[HomePlan], list[dict[str, Any]]]:
    approved: list[HomePlan] = []
    vetoes: list[dict[str, Any]] = []
    for p in selected:
        viol = check_home(p, s, policy, estop_active)
        if viol:
            vetoes.append({"h": p.h, "violations": [{"rule": x.rule, "detail": x.detail} for x in viol]})
        else:
            approved.append(p)
    return approved, vetoes
