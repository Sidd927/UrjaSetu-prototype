"""Indicative settlement and unit economics. No money moves, and no tariff or market here is a real contract.

HONESTY NOTES
- Prices are real all-India IEX day-ahead prices. Everything in SettlementAssumptions is a stated planning value;
  several are unverified and should be replaced before any figure is quoted as fact.
- Recharge is priced in solar hours, which needs recharge control. The reliability study shows what happens without it.
- Recharge in the study waits for quiet hours, a little later in the day than these solar hours. Prices barely differ.
- Shifting costs energy: a battery returns about 68% of what charges it in this model, and the household pays for
  those losses at its retail tariff.
- The household view is defined the same way here and in the scenario lab (lab/economics.py): credits received,
  less the extra electricity bought to refill the battery (round-trip losses at the retail tariff), less battery
  wear. A share of a flexibility incentive is shown separately, because it exists only if a DISCOM passes it on.
- A flexibility incentive pays for firm capacity, so it is priced on what the whole fleet relieves in an average
  event hour, shared across its homes, never on one home's event size (the same method as value_streams).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import pandas as pd

RECHARGE_HOURS = range(10, 16)  # solar hours: the recharge the plan calls "solar soak"


@dataclass(frozen=True)
class SettlementAssumptions:
    round_trip_efficiency: float = 0.68  # 85% inverter x 80% charging, as in the fleet battery model
    household_share: float = 0.5  # share of system value credited to the household
    retail_tariff_rs_kwh: float = 8.0  # unverified: varies by state and consumption slab
    battery_cost_rs: float = 12000.0  # unverified: indicative replacement price of a home inverter battery
    battery_kwh: float = 1.8  # mean of the simulated fleet
    battery_cycles: float = 3000.0  # repo research figure at 20% depth of discharge, marked indicative
    battery_depth: float = 0.2
    retrofit_cost_rs: float = 1050.0  # midpoint of the repo's preliminary Rs 900-1,200
    retrofit_life_years: float = 5.0
    messaging_rs_per_event: float = 1.0  # unverified: a short call or SMS
    flexibility_incentive_rs_per_kw_year: float = 2000.0  # Rs 0.20 crore/MW read as per year: verify in RERC text


def recharge_price(prices: pd.Series, event_at: pd.Timestamp) -> float:
    """Mean day-ahead price over the solar hours in which the battery can refill after an event: what is left of that
    day's solar hours once the event hour ends, otherwise the next day's. So a 21:00 event is repaid the next day.
    Where the next day has no prices (the end of the data), the event day's solar hours stand in."""
    day = event_at.normalize()
    later = [day + pd.Timedelta(hours=h) for h in RECHARGE_HOURS if day + pd.Timedelta(hours=h) > event_at]
    price = float(prices.reindex(later or [day + pd.Timedelta(days=1, hours=h) for h in RECHARGE_HOURS]).mean())
    if math.isnan(price):
        price = float(prices.reindex([day + pd.Timedelta(hours=h) for h in RECHARGE_HOURS]).mean())
    return price


def settle_events(events: list[dict], prices: pd.Series, a: SettlementAssumptions = SettlementAssumptions()) -> list[dict]:
    """One ledger row per home event. events need timestamp, household_id, kwh and drivers.

    System value is the peak price avoided less the cost of buying the replacement energy in solar hours, losses
    included. It can be negative: a morning feeder peak at a low price has local value that a price cannot show.
    """
    rows = []
    for e in events:
        ts = pd.Timestamp(e["timestamp"])
        peak, solar = float(prices.get(ts, float("nan"))), recharge_price(prices, ts)
        value = e["kwh"] * (peak - solar / a.round_trip_efficiency)
        rows.append(
            {
                **e,
                "price_rs_kwh": peak,
                "recharge_price_rs_kwh": solar,
                "system_value_rs": value,
                "credit_rs": a.household_share * max(value, 0.0),
                "household_loss_cost_rs": e["kwh"] * (1 / a.round_trip_efficiency - 1) * a.retail_tariff_rs_kwh,
            }
        )
    return rows


def unit_economics(ledger: list[dict], homes: int, days: int, a: SettlementAssumptions = SettlementAssumptions()) -> dict:
    """Scale this run to one home for one year. A rough sense of size from 3 days, not a forecast."""
    if not ledger or not homes or not days:
        return {}
    events_per_year = len(ledger) / (homes * days) * 365
    kwh_per_event = sum(r["kwh"] for r in ledger) / len(ledger)
    kwh_per_year = events_per_year * kwh_per_event
    scale = events_per_year / len(ledger)
    wear_high = a.battery_cost_rs / (a.battery_cycles * a.battery_depth * a.battery_kwh)

    energy_value = sum(r["system_value_rs"] for r in ledger) * scale
    credits = sum(r["credit_rs"] for r in ledger) * scale
    # Firm power: what the fleet relieves in an average event hour (one-hour events, so kWh equals kW), shared across
    # all its homes. A home's own event size would overstate it, since only some homes are called in any hour.
    event_hours = len({r["timestamp"] for r in ledger})
    firm_kw = sum(r["kwh"] for r in ledger) / event_hours / homes
    incentive = a.flexibility_incentive_rs_per_kw_year * firm_kw
    losses = sum(r["household_loss_cost_rs"] for r in ledger) * scale
    retrofit = a.retrofit_cost_rs / a.retrofit_life_years
    messaging = a.messaging_rs_per_event * events_per_year
    wear_max = wear_high * kwh_per_year
    programme_costs = retrofit + messaging
    return {
        "events_per_year": events_per_year,
        "kwh_per_event": kwh_per_event,
        "kwh_per_year": kwh_per_year,
        "energy_value_rs": energy_value,
        "firm_kw_per_home": firm_kw,
        "flexibility_incentive_rs": incentive,
        "credits_rs": credits,
        "household_losses_rs": losses,
        "retrofit_rs": retrofit,
        "messaging_rs": messaging,
        "battery_wear_low_rs": 0.0,  # shallow, infrequent cycles may never outlast the battery's calendar life
        "battery_wear_high_rs": wear_max,
        # Whole system: losses are already priced into energy value, so the retail charge is not subtracted again.
        "system_net_energy_only_rs": energy_value - programme_costs,
        "system_net_with_incentive_low_wear_rs": energy_value + incentive - programme_costs,
        "system_net_with_incentive_high_wear_rs": energy_value + incentive - programme_costs - wear_max,
        # Household: credits against the extra energy it buys, with and without its share of an incentive.
        # The credit per kWh shifted must at least cover the losses bought at retail before taking part pays at all.
        "break_even_credit_rs_per_kwh": (1 / a.round_trip_efficiency - 1) * a.retail_tariff_rs_kwh,
        "household_net_energy_only_rs": credits - losses,
        "household_net_with_incentive_low_wear_rs": credits + a.household_share * incentive - losses,
        "household_net_with_incentive_high_wear_rs": credits + a.household_share * incentive - losses - wear_max,
        "cost_per_kwh_shifted_rs": programme_costs / kwh_per_year if kwh_per_year else None,
    }


def yearly_spread(prices: pd.Series, a: SettlementAssumptions = SettlementAssumptions()) -> list[dict]:
    """Mean evening price against the solar-hour price it must repay, with losses, for each full year of data."""
    rows = []
    for year, p in prices.groupby(prices.index.year):
        evening = float(p[p.index.hour.isin([20, 21, 22])].mean())
        solar = float(p[p.index.hour.isin(list(RECHARGE_HOURS))].mean())
        rows.append({"year": int(year), "evening_rs_kwh": evening, "solar_rs_kwh": solar, "value_rs_kwh": evening - solar / a.round_trip_efficiency})
    return rows


def settlement_summary(ledger: list[dict], homes: int, days: int, a: SettlementAssumptions = SettlementAssumptions()) -> dict:
    """Totals, per-home credits and unit economics for a run."""
    per_home: dict[str, dict] = {}
    for r in ledger:
        h = per_home.setdefault(r["household_id"], {"household_id": r["household_id"], "events": 0, "kwh": 0.0, "credit_rs": 0.0, "household_loss_cost_rs": 0.0})
        h["events"] += 1
        h["kwh"] += r["kwh"]
        h["credit_rs"] += r["credit_rs"]
        h["household_loss_cost_rs"] += r["household_loss_cost_rs"]
    negative = [r for r in ledger if r["system_value_rs"] < 0]
    return {
        "kwh": sum(r["kwh"] for r in ledger),
        "system_value_rs": sum(r["system_value_rs"] for r in ledger),
        "credits_rs": sum(r["credit_rs"] for r in ledger),
        "household_loss_cost_rs": sum(r["household_loss_cost_rs"] for r in ledger),
        "events": len(ledger),
        "events_with_negative_value": len(negative),
        "negative_events_feeder_only": sum("grid_stress" not in r["drivers"] for r in negative),
        "homes": sorted(per_home.values(), key=lambda h: h["household_id"]),
        "ledger": ledger,
        "unit_economics": unit_economics(ledger, homes, days, a),
        "assumptions": asdict(a),
    }


@dataclass(frozen=True)
class ValueAssumptions:
    """Planning values for what might pay for the scheme. None is verified, and none is a real price or contract."""

    switch_cost_rs: float = 1050.0  # the automatic load switch, taken as the repo's retrofit midpoint
    switch_life_years: float = 5.0
    battery_life_years: float = 5.0  # for the bigger-battery yardstick
    backup_value_low_rs_per_hour: float = 2.0  # what a home might pay for an hour of lights, phone and fan
    backup_value_high_rs_per_hour: float = 10.0
    upgrade_rs_per_kw_year: float = 1000.0  # annualised cost of transformer capacity; only ever paid on a measured fall in peak
    reinforcement_rs: float = 300000.0  # replace 16 kVA with 25 kVA and restring the laterals with heavier conductor
    reinforcement_life_years: float = 25.0


def value_streams(group: dict, twin_group: dict | None, unit: dict, homes: int, extra_battery_factor: float = 1.5, a: SettlementAssumptions = SettlementAssumptions(), v: ValueAssumptions = ValueAssumptions()) -> dict:
    """Rs per home per year for backup-first on one outage record, stream by stream, from the year-long study rather
    than the 3-day demo. group: a reliability study group. twin_group: the same record in the feeder twin. unit: the
    demo's unit economics, used only for its energy value per kWh."""
    s = group["scenarios"]
    auto, prompted, battery = s["backup_first"], s["backup_first_prompted"], s["extra_battery"]
    gained = auto["critical_hours_gained_per_home_year"]["mean"]
    prompted_gained = prompted["critical_hours_gained_per_home_year"]["mean"]
    battery_gained = battery["critical_hours_gained_per_home_year"]["mean"]
    kwh_year = auto["kwh_shifted_per_home_per_year"]["mean"]
    events_year = auto["events_per_home_per_year"]["mean"]

    value_per_kwh = unit["energy_value_rs"] / unit["kwh_per_year"] if unit.get("kwh_per_year") else 0.0
    energy = value_per_kwh * kwh_year
    # Firm power is what the whole fleet relieves in an average stress hour, shared across its homes. A home's own event
    # size would overstate this, since only some homes are called in any hour.
    firm_kw = auto["stress_relief_kwh"]["mean"] / auto["stress_hours"]["mean"] / homes if auto.get("stress_hours") else 0.0
    flexibility = a.flexibility_incentive_rs_per_kw_year * firm_kw

    peak_fall_kw = 0.0
    if twin_group:
        twin = twin_group["designs"]["typical"]
        kva = twin["design"]["transformer_kva"]
        change = twin["scenarios"]["backup_first"]["peak_loading_percent"]["mean"] - twin["scenarios"]["no_coordination"]["peak_loading_percent"]["mean"]
        peak_fall_kw = max(-change, 0.0) / 100 * kva / homes
    upgrade = v.upgrade_rs_per_kw_year * peak_fall_kw

    switch = v.switch_cost_rs / v.switch_life_years
    messaging = a.messaging_rs_per_event * events_year
    # Whole system: losses are already priced into energy value, so the home's retail charge is shown, not subtracted again.
    losses = kwh_year * (1 / a.round_trip_efficiency - 1) * a.retail_tariff_rs_kwh
    wear = a.battery_cost_rs / (a.battery_cycles * a.battery_depth * a.battery_kwh) * kwh_year
    costs = switch + messaging + wear
    paid = energy + flexibility + upgrade
    gap = costs - paid

    battery_year = a.battery_cost_rs * (extra_battery_factor - 1) / v.battery_life_years
    reinforcement_year = v.reinforcement_rs / v.reinforcement_life_years / homes
    low_voltage = None
    if twin_group:
        weak = twin_group["designs"]["weak"]["scenarios"]
        typical = twin_group["designs"]["typical"]["scenarios"]
        low_voltage = {
            "weak_feeder": weak["no_coordination"]["low_voltage_home_hours"]["mean"],
            "after_reinforcement": typical["no_coordination"]["low_voltage_home_hours"]["mean"],
            "with_backup_first": weak["backup_first"]["low_voltage_home_hours"]["mean"],
            "with_backup_first_change_low": weak["backup_first"]["low_voltage_home_hours_change"]["low"],
            "with_backup_first_change_high": weak["backup_first"]["low_voltage_home_hours_change"]["high"],
        }
    return {
        "critical_hours_gained": gained,
        "streams": {
            "energy_value_rs": energy,
            "flexibility_payment_rs": flexibility,
            "deferred_upgrade_rs": upgrade,
        },
        "firm_kw_per_home": firm_kw,
        "peak_fall_kw_per_home": peak_fall_kw,
        "costs": {"switch_rs": switch, "messaging_rs": messaging, "battery_wear_high_rs": wear},
        "household_losses_rs": losses,
        "total_costs_rs": costs,
        "total_paid_rs": paid,
        "gap_rs": gap,
        "gap_no_wear_rs": gap - wear,
        "backup_value_low_rs": v.backup_value_low_rs_per_hour * gained,
        "backup_value_high_rs": v.backup_value_high_rs_per_hour * gained,
        # What an hour of critical load would have to be worth for the whole scheme to break even.
        "break_even_rs_per_hour": gap / gained if gained > 0 else None,
        "cost_per_critical_hour": {
            "automatic_switch_rs": switch / gained if gained > 0 else None,
            "ask_by_call_or_sms_rs": messaging / prompted_gained if prompted_gained > 0 else None,
            "bigger_battery_rs": battery_year / battery_gained if battery_gained > 0 else None,
        },
        "yearly_cost": {"automatic_switch_rs": switch, "bigger_battery_rs": battery_year, "reinforcement_rs": reinforcement_year},
        "low_voltage_home_hours": low_voltage,
        "assumptions": asdict(v),
    }

