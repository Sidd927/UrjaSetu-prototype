"""Independent safety check. It tests every chosen home again and can only say no.

It imports the records and the policy, and nothing from the modules that choose homes: no battery, eligibility or
dispatch code. Its arithmetic is written out here on purpose, so an error in the selection cannot also hide in the
check. tests/vpp/test_vpp_safety.py asserts that import rule and breaks the selection to show the check still holds.

Fail closed: every comparison is written so that a missing, NaN or impossible value is a violation, and an error inside
the check itself is a refusal of that home, not the end of the plan.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

from .config import CHEMISTRY, Chemistry, Route, SafetyPolicy
from .contracts import HomeRecord, Reason, Slot, Verdict

SAFETY_VERSION = "vpp-safety-2"
_EPS = 1e-9
N_RULES = 38  # distinct rules below; tests/vpp/test_vpp_safety.py counts them


MAX_NOMINAL_KWH = 15.0  # above this a household battery is more likely a unit mistake (Ah or Wh typed as kWh)
MAX_KW = 10.0  # the same for an inverter, a circuit or a load typed in watts


def _ok(x: float | None) -> bool:
    return x is not None and math.isfinite(x)


def _in(x: float | None, lo: float, hi: float) -> bool:
    return x is not None and math.isfinite(x) and lo <= x <= hi


def check_slot(
    slot: Slot,
    r: HomeRecord | None,
    policy: SafetyPolicy,
    *,
    now_block: int,
    estop: bool,
    already_running: bool = False,
) -> Verdict:
    """Every rule the slot breaks. An empty list is the only approval. A record that cannot be read is refused."""
    try:
        return _check(slot, r, policy, now_block=now_block, estop=estop, already_running=already_running)
    except (ValueError, TypeError, ArithmeticError, KeyError, IndexError) as e:
        why = Reason("check_failed", f"The record could not be checked ({type(e).__name__})")
        return Verdict(slot.household_id, False, [why], N_RULES)


def _check(
    slot: Slot, r: HomeRecord | None, policy: SafetyPolicy, *, now_block: int, estop: bool, already_running: bool
) -> Verdict:
    v: list[Reason] = []

    def bad(code: str, text: str) -> None:
        v.append(Reason(code, text))

    if r is None:
        return Verdict(slot.household_id, False, [Reason("unknown_home", "No record for this home")], N_RULES)
    if r.household_id != slot.household_id:
        bad("wrong_record", f"Record belongs to {r.household_id}")
    if estop:
        bad("emergency_stop", "Emergency stop is active")
    if already_running:
        bad("already_running", "This home is already in an event")
    if not (slot.approved_at_block <= now_block <= slot.valid_until_block):
        bad("approval_expired", "The approval is not valid at this time")
    if (slot.valid_until_block - slot.approved_at_block) * 15 > policy.approval_valid_minutes + _EPS:
        bad("approval_too_long", "The approval lasts longer than the policy allows")
    # permission
    if not r.enrolled:
        bad("not_enrolled", "The home is not enrolled")
    if r.opted_out:
        bad("opted_out", "The household has opted out")
    if r.medical:
        bad("medical", "Medical or critical load")
    if not r.available:
        bad("not_available", "The household is not available")
    if r.route is None:
        bad("no_route", "No agreed way to run an event")
    # knowledge
    if not _in(r.reading_age_min, 0.0, policy.max_reading_age_min):
        bad("reading_old", "No fresh reading")
    if not _in(r.quality, policy.min_quality, 1.0):
        bad("quality_low", "Data quality too low or unknown")
    if not _in(r.soc_sigma, 0.0, policy.max_soc_sigma):
        bad("charge_uncertain", "Charge reading too uncertain or missing")
    if r.fault:
        bad("fault", "Battery fault reported")
    if not _in(r.temp_c, policy.min_temp_c, policy.max_temp_c):
        bad("temperature", "Battery temperature outside limits or unknown")
    # supply
    if r.on_outage:
        bad("on_outage", "The home is in a power cut")
    if r.minutes_since_outage is not None and not r.minutes_since_outage >= policy.recovery_minutes:
        bad("recovering", "Too soon after a power cut")
    if not _in(r.outage_risk, 0.0, policy.max_outage_risk):
        bad("outage_risk", "Chance of a cut too high or unknown")
    # frequency
    if not r.events_today < policy.max_events_per_day:
        bad("daily_limit", "Daily event limit")
    if not r.events_7d < policy.max_events_per_week:
        bad("weekly_limit", "Weekly event limit")
    if not r.events_365d < policy.max_events_per_year:
        bad("yearly_limit", "Yearly event limit")
    if not r.consecutive_days < policy.max_consecutive_days:
        bad("consecutive_limit", "Too many days in a row")
    if slot.start_block < now_block:
        bad("starts_in_past", "The slot starts before now")
    # shape and units of the request
    kws = slot.planned_kw
    if (
        slot.blocks < 1
        or len(kws) != slot.blocks
        or slot.start_block < 0
        or slot.start_block + slot.blocks > 96
        or not all(math.isfinite(k) and k >= 0 for k in kws)
        or not math.isfinite(slot.planned_kwh)
    ):
        bad("malformed", "Slot is malformed")
        return Verdict(slot.household_id, False, v, N_RULES)
    if abs(slot.planned_kwh - math.fsum(kws) / 4.0) > 1e-6:
        bad("units", f"{slot.planned_kwh:.3f} kWh does not match the planned power over {slot.blocks * 15} minutes")
    if not policy.min_event_minutes <= slot.blocks * 15 <= policy.max_event_minutes:
        bad("duration", f"{slot.blocks * 15} minutes is outside the allowed length")
    # equipment and battery, from the raw record
    needed = (r.nominal_kwh, r.soh, r.soc, r.inverter_kw, r.circuit_rating_kw, r.essential_kw, r.backed_error)
    if r.chemistry is None or r.backed_profile_kw is None or not all(_ok(x) for x in needed):
        bad("unknown_equipment", "Battery, inverter or circuit data is missing")
        return Verdict(slot.household_id, False, v, N_RULES)
    if not _in(r.reserve_pref, 0.0, 1.0):
        bad("reserve_unknown", "The reserve the household chose is missing or impossible")
    if len(r.backed_profile_kw) != 96 or not all(_in(x, 0.0, MAX_KW) for x in r.backed_profile_kw):
        bad("profile_shape", "The load profile is not 96 quarter hours of possible values")
        return Verdict(slot.household_id, False, v, N_RULES)
    c = CHEMISTRY[Chemistry(r.chemistry)]
    nominal, soh, soc = float(r.nominal_kwh or 0), float(r.soh or 0), float(r.soc or 0)
    inverter, circuit = float(r.inverter_kw or 0), float(r.circuit_rating_kw or 0)
    if not (
        0 < nominal <= MAX_NOMINAL_KWH
        and 0 < soh <= 1.0
        and 0 <= soc <= 1.0 + _EPS
        and 0 < inverter <= MAX_KW
        and 0 < circuit <= MAX_KW
        and _in(r.essential_kw, 0.0, MAX_KW)
        and _in(r.backed_error, 0.0, 1.0)
        and _in(r.efc_today, 0.0, 10.0)
        and min(r.events_today, r.events_7d, r.events_365d, r.consecutive_days) >= 0
    ):
        bad("implausible", "A battery or inverter value is outside its possible range")
        return Verdict(slot.household_id, False, v, N_RULES)
    if not soh >= policy.min_soh:
        bad("health_low", "Battery health too low")
    lo, hi = slot.start_block, slot.start_block + slot.blocks
    expected = r.backed_profile_kw[lo:hi]
    if any(k > e + 1e-6 for k, e in zip(kws, expected, strict=True)):
        # More than the circuit uses could only go to the grid.
        bad("would_export", "Planned power is above the load on the backed-up circuit")
    worst = [e * (1.0 + policy.load_z * float(r.backed_error or 0)) for e in expected]
    peak = max(worst)
    if not peak <= circuit + _EPS:
        bad("circuit_rating", f"{peak:.2f} kW could exceed the circuit rating of {circuit:.2f} kW")
    if not peak <= inverter + _EPS:
        bad("inverter_rating", f"{peak:.2f} kW could exceed the inverter rating of {inverter:.2f} kW")
    if not peak / c.eta_discharge <= c.max_discharge_c * nominal + _EPS:
        bad("discharge_rate", "Battery discharge rate too high")
    # energy, battery side, at the highest likely load all the way through
    usable = nominal * soh
    c10 = nominal / 10.0

    def drawn(loads: list[float]) -> float:
        total = 0.0
        for p in loads:
            side = p / c.eta_discharge
            total += side / 4.0 * (max(1.0, (side / c10) ** (c.peukert_k - 1.0)) if side > 0 else 1.0)
        return total

    dc = drawn(worst)
    # A home that must switch back by hand may do so late. Its reserve has to survive that time as well.
    late_blocks = math.ceil(policy.late_return_minutes / 15) if r.route == Route.HOUSEHOLD else 0
    dc_late = dc + drawn([peak] * late_blocks)
    # The planner sizes at the peak rate for the whole slot, so this sum is never larger than the planner's own.
    if not dc <= c.max_event_depth * usable + 1e-6:
        bad("depth", f"Would use {dc / usable:.0%} of the battery, limit {c.max_event_depth:.0%}")
    if not r.efc_today + dc / usable <= policy.max_daily_efc + 1e-6:
        bad("daily_cycle", "Daily battery use limit")
    # What the family would find running if the power failed as the event ends: the whole circuit, at its highest load.
    ahead = r.backed_profile_kw[lo : hi + math.ceil(policy.min_backup_hours * 4)]
    circuit_after = max(float(r.essential_kw or 0), max(ahead) * (1.0 + policy.load_z * float(r.backed_error or 0)))
    side = circuit_after / c.eta_discharge
    backup_dc = policy.min_backup_hours * side * (max(1.0, (side / c10) ** (c.peukert_k - 1.0)) if side > 0 else 1.0)
    floor = max(policy.min_floor_soc, float(r.reserve_pref or 0), c.cutoff_soc + backup_dc / usable)
    low = soc - policy.soc_z * float(r.soc_sigma or 0) if _ok(r.soc_sigma) else -1.0
    if not low - dc_late / usable >= floor - 1e-6:
        bad("reserve", f"Could fall to {low - dc_late / usable:.0%}, below the protected {floor:.0%}")
    return Verdict(slot.household_id, not v, v, N_RULES)


@dataclass(slots=True)
class SafetyReport:
    approved: list[Slot] = field(default_factory=list)
    refused: list[tuple[Slot, Verdict]] = field(default_factory=list)


def check_all(
    slots: Iterable[Slot],
    records: dict[str, HomeRecord],
    policy: SafetyPolicy,
    *,
    now_block: int,
    estop: bool,
    running: frozenset[str] = frozenset(),
) -> SafetyReport:
    out = SafetyReport()
    seen: set[str] = set()
    for s in slots:
        verdict = check_slot(
            s,
            records.get(s.household_id),
            policy,
            now_block=now_block,
            estop=estop,
            already_running=s.household_id in running or s.household_id in seen,
        )
        if verdict.approved:
            out.approved.append(s)
            seen.add(s.household_id)
        else:
            out.refused.append((s, verdict))
    return out
