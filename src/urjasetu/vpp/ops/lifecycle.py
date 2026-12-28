"""What happened to each home, with the decision made at planning kept apart from the one made at the start.

The same 38 rules run twice: at 16:00 on the reading of that time, and again on a fresh reading as the slot starts. A home
can pass the first and fail the second. That is what the second is for. Nothing here changes either check: this module
reads their results and says which numbers were known when.

Chain of states, in order. A home stops at the first one it does not pass:

    ELIGIBILITY_APPROVED     the rules for taking part, at planning
    SAFETY_PRECHECK_PASSED   the 38 rules, at planning
    GRID_CHECK_PASSED        room on its phase and transformer, at planning
    DISPATCH_REQUESTED       the household said yes and the slot is due
    RUNTIME_RECHECK          the 38 rules again, on the reading taken at the start
    and one end: COMPLETED, PROTECTIVE_STOP, INSUFFICIENT_TELEMETRY, FAILED, ENDED_BY_HOUSEHOLD, EMERGENCY_STOP,
    POWER_CUT, DECLINED, NO_ANSWER
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from typing import Any

from ..battery import Feasibility, drain_per_ac_kwh, floor_soc, slot_dc_kwh
from ..config import CHEMISTRY, Chemistry, Route, SafetyPolicy
from ..contracts import HomeRecord, Reason, Slot
from ..notifications import clock
from ..safety import N_RULES, check_slot
from ..telemetry import snapshot
from ..twin import FleetState, Outcome
from ..world import World

# The rules that fail because something is not known, rather than because it is known to be bad.
CLOSE = 0.15
UNKNOWN = {"reading_old", "quality_low", "charge_uncertain", "unknown_equipment", "check_failed", "unknown_home"}


@dataclass(frozen=True)
class Projection:
    """The reserve rule of the safety check, with its numbers. Shares of usable capacity. Not a measurement: ``end`` is
    how low the charge could be at the end of the slot if the reading is too high and the load is one standard error above
    the survey. A cautious estimate and not a worst case: about one run in four uses more than that load."""

    reading: float
    error: float  # one standard error of the reading
    low: float  # the reading less the allowance for its error
    use: float  # most the slot may take, a late return included
    end: float
    floor: float  # what must be left
    floor_from: str  # which of the three limits sets it
    margin: float  # end - floor; below zero means no

    def view(self) -> dict[str, Any]:
        return asdict(self)


def project(r: HomeRecord, s: Slot, pol: SafetyPolicy) -> Projection | None:
    """None when a number is missing. tests/vpp/test_vpp_lifecycle.py ties this to the rule in safety.py."""
    if (
        r.chemistry is None
        or r.backed_profile_kw is None
        or not (r.nominal_kwh and r.soh)
        or r.soc is None
        or r.soc_sigma is None
        or r.backed_error is None
        or r.essential_kw is None
    ):
        return None
    c = CHEMISTRY[Chemistry(r.chemistry)]
    usable = r.nominal_kwh * r.soh
    high = 1.0 + pol.load_z * r.backed_error
    worst = [k * high for k in r.backed_profile_kw[s.start_block : s.end_block]]
    late = math.ceil(pol.late_return_minutes / 15) if r.route == Route.HOUSEHOLD else 0
    use = slot_dc_kwh([*worst, *[max(worst)] * late], r.nominal_kwh, c) / usable
    low = r.soc - pol.soc_z * r.soc_sigma
    floor = floor_soc(r, c, pol, s.start_block, s.end_block)
    ahead = r.backed_profile_kw[s.start_block : s.end_block + math.ceil(pol.min_backup_hours * 4)]
    load = max(r.essential_kw, max(ahead) * high)
    two_hours = c.cutoff_soc + pol.min_backup_hours * load * drain_per_ac_kwh(load, r.nominal_kwh, c) / usable
    parts = {
        f"{pol.min_backup_hours:.0f} hours of the whole backed-up circuit": two_hours,
        "the reserve the household chose": r.reserve_pref or 0.0,
        "the lowest charge the programme allows": pol.min_floor_soc,
    }
    source = max(parts, key=lambda k: parts[k])
    return Projection(r.soc, r.soc_sigma, low, use, low - use, floor, source, low - use - floor)


def close_to_reserve(p: Projection | None) -> bool | None:
    """Whether a second reading could well fail the reserve rule, given the stated error of both readings.

    A flag and not a percentage: on the development evenings the percentage behind it was too high (36 stops foreseen,
    20 seen in 241 starts), but all 20 were in homes with this flag (docs/vpp/BATTERY_RUNTIME_SAFETY_VALIDATION.md).
    """
    if p is None or p.error <= 0:
        return None
    return 0.5 * math.erfc(p.margin / (2.0 * p.error)) >= CLOSE


def recheck(
    world: World, at_start: FleetState, day: int, o: Outcome, pol: SafetyPolicy
) -> tuple[HomeRecord, list[Reason]]:
    """The record and the verdict of the check at the start, worked out again as the simulator did it."""
    b = o.slot.start_block
    rec = snapshot(world, at_start, day, b, at_start=True, homes=[o.home])[0]
    fresh = replace(o.slot, approved_at_block=b, valid_until_block=min(95, b + pol.approval_valid_minutes // 15))
    return rec, check_slot(fresh, rec, pol, now_block=b, estop=False).violations


def end_state(status: str, detail: str, codes: Sequence[str]) -> str:
    if status == "refused_at_start":
        return "INSUFFICIENT_TELEMETRY" if set(codes) & UNKNOWN else "PROTECTIVE_STOP"
    if status == "ended_early":
        return "PROTECTIVE_STOP" if "reserve" in detail else "ENDED_BY_HOUSEHOLD"
    return {
        "completed": "COMPLETED",
        "declined": "DECLINED",
        "no_answer": "NO_ANSWER",
        "device_failed": "FAILED",
        "stopped": "EMERGENCY_STOP",
        "power_cut": "POWER_CUT",
    }[status]


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def apart(a: float, b: float) -> tuple[str, str]:
    """Two shares in whole percents, or with a decimal or two when they differ and whole percents would hide it."""
    for digits in (0, 1, 2):
        x, y = (f"{100 * v:.{digits}f}%" for v in (a, b))
        if x != y:
            break
    return x, y


def clearer(text: str, f: Feasibility | None, now: Projection | None = None) -> str:
    """The same reason with enough digits to make sense: "0.36 kW, above the limit of 0.36 kW" reads like a mistake.

    The engine writes the sentence with fixed digits and stays as it was tested. Only what people read is changed.
    """
    if f is not None and f.power_limits:
        high, limit = f.load_high_kw, min(v for k, v in f.power_limits.items() if k != "backed-up load")
        same = f"{high:.2f} kW, above the "
        if high > limit and f"{high:.2f}" == f"{limit:.2f}" and same in text:
            digits = next((d for d in (3, 4) if f"{high:.{d}f}" != f"{limit:.{d}f}"), 4)
            head, tail = text.split(same, 1)
            tail = tail.replace(f"{limit:.2f} kW", f"{limit:.{digits}f} kW", 1)
            text = f"{head}{high:.{digits}f} kW, above the {tail}"
    if now is not None and _pct(now.end) == _pct(now.floor):
        end, floor = apart(now.end, now.floor)
        text = text.replace(
            f"fall to {_pct(now.end)}, below the protected {_pct(now.floor)}",
            f"fall to {end}, below the protected {floor}",
        )
    return text


def why_stopped(before: Projection | None, now: Projection | None, violations: Sequence[Reason]) -> str:
    """The refusal at the start, in words that cannot be read as a measured charge."""
    codes = {v.code for v in violations}
    if codes == {"reserve"} and now is not None:
        was = f", against {_pct(before.reading)} at planning" if before is not None else ""
        end, floor = apart(now.end, now.floor)
        return (
            f"The battery read {_pct(now.reading)} at the start{was}. Allowing for the reading's error and a higher "
            f"load than the survey says, it could have ended at {end}, below its protected {floor}. The event did not "
            "start in this home, and its battery gave nothing."
        )
    return f"{clearer('; '.join(v.text for v in violations), None, now)}. The event did not start in this home."


def journey(
    o: Outcome,
    before: Projection | None,
    now: Projection | None,
    violations: Sequence[Reason],
    planned_at: int,
    grid_checked: str | None,
) -> dict[str, Any]:
    """One home from planning to the end, for the operator. `grid_checked` says what the grid check could look at."""
    codes = [v.code for v in violations]
    end = end_state(o.status, o.detail, codes)
    plan_text = f"All {N_RULES} rules passed on the reading of that time"
    if before is not None:
        end_share, floor = apart(before.end, before.floor)
        plan_text = (
            f"All {N_RULES} rules passed. Battery read {_pct(before.reading)}; it could end at {end_share}, "
            f"above its protected {floor}"
        )
    steps = [
        _step("ELIGIBILITY_APPROVED", "planning", planned_at, True, "Meets every rule for taking part"),
        _step("SAFETY_PRECHECK_PASSED", "planning", planned_at, True, plan_text),
    ]
    if grid_checked:
        steps.append(_step("GRID_CHECK_PASSED", "planning", planned_at, True, grid_checked))
    start = o.slot.start_block
    if end in ("DECLINED", "NO_ANSWER"):
        steps.append(_step(end, "planning", planned_at, False, o.detail))
        return _out(end, codes, before, None, steps)
    if end == "EMERGENCY_STOP" and o.soc_start is None:
        steps.append(_step(end, "start", start, False, "The emergency stop came before its start"))
        return _out(end, codes, before, None, steps)
    steps.append(_step("DISPATCH_REQUESTED", "start", start, True, "The household said yes and its time has come"))
    if o.status == "refused_at_start":
        text = why_stopped(before, now, violations)
        steps.append(
            _step("RUNTIME_RECHECK", "start", start, False, f"Failed {len(codes)} of {N_RULES} rules on a new reading")
        )
        steps.append(_step(end, "start", start, False, text))
        return _out(end, codes, before, now, steps)
    text = f"All {N_RULES} rules passed on a new reading"
    if now is not None:
        text += f" of {_pct(now.reading)}"
    steps.append(_step("RUNTIME_RECHECK", "start", start, True, text))
    at = start if o.end_block is None else o.end_block
    steps.append(_step(end, "event" if o.soc_start is not None else "start", at, end == "COMPLETED", o.detail))
    return _out(end, codes, before, now, steps)


def _step(state: str, phase: str, block: int, ok: bool, text: str) -> dict[str, Any]:
    return {"state": state, "phase": phase, "time": clock(block), "passed": ok, "text": text}


def _out(
    end: str, codes: list[str], before: Projection | None, now: Projection | None, steps: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "state": end,
        "codes": codes,
        "at_planning": before.view() if before else None,
        "at_start": now.view() if now else None,
        "steps": steps,
        "explanation": steps[-1]["text"],
    }
