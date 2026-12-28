"""Can this home be asked, and what could it give? Every "no" has a code and a sentence for the operator.

Missing information is a "no". It is never filled in.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .battery import Feasibility, feasibility
from .config import SafetyPolicy, Sensing
from .contracts import HomeRecord, Reason


@dataclass(slots=True)
class Assessment:
    household_id: str
    eligible: bool
    reasons: list[Reason] = field(default_factory=list)
    feasible: Feasibility | None = None


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def _missing(r: HomeRecord) -> list[Reason]:
    out = []
    if r.sensing == Sensing.NONE:
        out.append(Reason("no_battery_reading", "No battery monitor, so its charge is unknown"))
    elif r.soc is None or r.soc_sigma is None:
        out.append(Reason("charge_unknown", "The monitor sent no charge reading"))
    if r.backed_profile_kw is None or r.backed_error is None or r.circuit_rating_kw is None:
        out.append(Reason("circuit_unknown", "The backed-up circuit has not been surveyed"))
    if r.inverter_kw is None:
        out.append(Reason("inverter_unknown", "The inverter rating is not recorded"))
    if r.chemistry is None or r.nominal_kwh is None:
        out.append(Reason("battery_unknown", "Battery type or size is not recorded"))
    if r.soh is None:
        out.append(Reason("health_unknown", "Battery health has not been estimated"))
    if r.essential_kw is None:
        out.append(Reason("essential_load_unknown", "Essential load is not recorded, so the backup need is unknown"))
    if r.route is None:
        out.append(Reason("route_unknown", "No agreed way to run an event in this home"))
    if r.reading_age_min is None and r.sensing != Sensing.NONE:
        out.append(Reason("never_reported", "The monitor has never reported"))
    if r.temp_c is None and r.sensing != Sensing.NONE:
        out.append(Reason("temperature_unknown", "Battery temperature is missing"))
    if r.outage_risk is None:
        out.append(Reason("outage_risk_unknown", "The chance of a power cut is unknown"))
    return out


def assess(r: HomeRecord, start_block: int, blocks: int, policy: SafetyPolicy) -> Assessment:
    """One unreadable record leaves out one home. It never stops the plan for the others."""
    try:
        return _assess(r, start_block, blocks, policy)
    except (ValueError, TypeError, ArithmeticError, KeyError, IndexError):
        return Assessment(r.household_id, False, [Reason("record_invalid", "Its record cannot be read")])


def _assess(r: HomeRecord, start_block: int, blocks: int, policy: SafetyPolicy) -> Assessment:
    out: list[Reason] = []
    if not r.enrolled:
        return Assessment(r.household_id, False, [Reason("not_enrolled", "Not in the programme")])
    if r.opted_out:
        out.append(Reason("opted_out", "The household has opted out"))
    if r.medical:
        out.append(Reason("medical", "Medical or critical load at home: never asked"))
    if not r.available:
        out.append(Reason("not_available", "The household is not available today"))
    out += _missing(r)
    if r.fault:
        out.append(Reason("battery_fault", "The monitor reports a battery fault"))
    if r.on_outage:
        out.append(Reason("on_outage", "The home is already running on its battery in a power cut"))
    if r.minutes_since_outage is not None and r.minutes_since_outage < policy.recovery_minutes:
        out.append(
            Reason("recovering", f"Power came back {r.minutes_since_outage:.0f} minutes ago; the battery is recovering")
        )
    if r.outage_risk is not None and r.outage_risk > policy.max_outage_risk:
        out.append(
            Reason(
                "outage_risk",
                f"Chance of a cut is {_pct(r.outage_risk)}, above the {_pct(policy.max_outage_risk)} limit",
            )
        )
    if r.reading_age_min is not None and r.reading_age_min > policy.max_reading_age_min:
        out.append(
            Reason(
                "reading_old",
                f"Last reading is {r.reading_age_min:.0f} minutes old, limit {policy.max_reading_age_min:.0f}",
            )
        )
    if r.quality is not None and r.quality < policy.min_quality:
        out.append(Reason("quality_low", f"Data quality {r.quality:.2f}, below {policy.min_quality:.2f}"))
    if r.soc_sigma is not None and r.soc_sigma > policy.max_soc_sigma:
        out.append(Reason("charge_uncertain", f"Charge is only known to ±{_pct(r.soc_sigma)}"))
    if r.soh is not None and r.soh < policy.min_soh:
        out.append(Reason("health_low", f"Battery health {_pct(r.soh)}, below {_pct(policy.min_soh)}"))
    if r.temp_c is not None and not policy.min_temp_c <= r.temp_c <= policy.max_temp_c:
        out.append(
            Reason(
                "temperature",
                f"Battery at {r.temp_c:.0f} °C, outside {policy.min_temp_c:.0f} to {policy.max_temp_c:.0f} °C",
            )
        )
    if r.events_today >= policy.max_events_per_day:
        out.append(Reason("daily_limit", "Already used today"))
    if r.events_7d >= policy.max_events_per_week:
        out.append(
            Reason("weekly_limit", f"Already used {r.events_7d} times in 7 days, limit {policy.max_events_per_week}")
        )
    if r.consecutive_days >= policy.max_consecutive_days:
        out.append(Reason("consecutive_limit", f"Used on each of the last {r.consecutive_days} days"))
    if r.events_365d >= policy.max_events_per_year:
        out.append(Reason("yearly_limit", f"Yearly limit of {policy.max_events_per_year} events reached"))
    if out and any(x.code.endswith("_unknown") or x.code in ("no_battery_reading", "never_reported") for x in out):
        return Assessment(r.household_id, False, out)

    f = feasibility(r, start_block, blocks, policy)
    if f.power_kw <= 0:
        out.append(Reason("no_load", "Nothing is expected to be running on the backed-up circuit"))
    elif not f.whole_circuit_fits:
        name = min((k for k in f.power_limits if k != "backed-up load"), key=lambda k: f.power_limits[k])
        out.append(
            Reason(
                "circuit_too_large",
                f"Load could reach {f.load_high_kw:.2f} kW, above the {name} of {f.power_limits[name]:.2f} kW",
            )
        )
    if f.minutes < policy.min_event_minutes:
        if not f.energy_binding.startswith("charge"):
            text = f"Only {f.minutes} minutes fit inside the {f.energy_binding}"
        elif f.floor_soc >= 1.0:
            text = "Even a full battery is too small to keep this home's backup and give anything"
        else:
            text = f"{f'Only {f.minutes} minutes' if f.minutes else 'Nothing'} can be spared above its {_pct(f.floor_soc)} reserve"
        out.append(Reason("too_little_spare", text))
    return Assessment(r.household_id, not out, out, f)
