"""Programme cost and value per fitted home and year, low / base / high, with a source or an "assumed" on every line.

The result is not flattering and is shown as it is. Energy alone does not pay for the programme at these sizes. A value
for avoided capacity or avoided shedding would have to carry it, and that value has not been agreed with anyone.

What a home gives comes from whole simulated seasons, not from the evening on the screen: one evening can be lucky. Most
homes that join cannot help on a given evening, so a kilowatt that can be counted on needs many more homes than one that
is only installed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

ACCESS = "2026-12-27"


@dataclass(frozen=True)
class Line:
    key: str
    label: str
    unit: str
    low: float
    base: float
    high: float
    basis: str  # SOURCED, DERIVED or ASSUMED
    source: str
    per: str  # "home, once" or "home, year"


# Hardware. Three ways to take part. The deck's ₹900 to ₹1,200 "sensor" is checked against PLUG and MONITOR below.
# fmt: off
PLUG: tuple[Line, ...] = (
    Line("plug", "16 A energy-metering smart plug", "₹", 800, 950, 1700, "SOURCED", "S-40, Oct 2026 prices", "home, once"),
    Line("plug_fit", "Visit: check the inverter plugs in, fit, explain", "₹", 150, 300, 500, "ASSUMED", "One short visit, several homes a day", "home, once"),
    Line("plug_spare", "Spares and returns", "₹", 60, 100, 200, "ASSUMED", "About 10% of hardware", "home, once"),
)
MONITOR: tuple[Line, ...] = (
    Line("meter", "DC meter with 100 A shunt", "₹", 909, 2399, 5545, "SOURCED", "S-41. The ₹909 unit was out of stock", "home, once"),
    Line("board", "Wireless controller board", "₹", 350, 500, 700, "ASSUMED", "No current Indian price was found", "home, once"),
    Line("power", "Isolated supply from the 12 V battery", "₹", 120, 250, 450, "ASSUMED", "", "home, once"),
    Line("fuse", "Battery-terminal fuse and holder, lugs, cable", "₹", 150, 300, 500, "ASSUMED", "", "home, once"),
    Line("temp", "Temperature probe", "₹", 60, 100, 180, "ASSUMED", "", "home, once"),
    Line("case", "Enclosure and assembly", "₹", 200, 400, 800, "ASSUMED", "Small batch", "home, once"),
    Line("mon_fit", "Qualified installer visit", "₹", 400, 700, 1200, "ASSUMED", "Work at the battery terminal", "home, once"),
    Line("mon_spare", "Spares and returns", "₹", 150, 400, 900, "ASSUMED", "About 10% of hardware", "home, once"),
)
ONBOARD: tuple[Line, ...] = (
    Line("onboard", "Enrolment, consent and circuit survey", "₹", 80, 150, 300, "ASSUMED", "Call plus a short form; more if a visit is needed", "home, once"),
)
YEARLY: tuple[Line, ...] = (
    Line("messages", "Calls and texts", "₹/year", 25, 60, 160, "DERIVED", "S-43: 40 events, one call of about a minute and two texts each", "home, year"),
    Line("cloud", "Computing and data", "₹/year", 10, 30, 80, "ASSUMED", "", "home, year"),
    Line("link", "Data link for the monitor", "₹/year", 0, 0, 300, "ASSUMED", "Home Wi-Fi is free; a SIM is not", "home, year"),
    Line("support", "Helpline, field visits and repairs", "₹/year", 60, 150, 300, "ASSUMED", "One visit per 5 to 10 homes a year", "home, year"),
    Line("settle", "Settlement and reporting", "₹/year", 15, 40, 90, "ASSUMED", "", "home, year"),
)
TIERS: dict[str, dict[str, Any]] = {
    "phone": {
        "label": "Phone request only",
        "lines": ONBOARD,
        "measures": "Nothing. Charge is a guess, so the safety rules would refuse the home",
        "usable_today": False,
    },
    "plug": {
        "label": "Smart plug",
        "lines": ONBOARD + PLUG,
        "measures": "Power into the inverter. Shows charging and the event itself. Does not show state of charge",
        "usable_today": False,
    },
    "monitor": {
        "label": "Smart plug and battery monitor",
        "lines": ONBOARD + PLUG + MONITOR,
        "measures": "Battery voltage, current and temperature, so charge can be counted with drift. Shows backed-up load during an event",
        "usable_today": True,
    },
    "maker": {
        "label": "Maker's app or firmware",
        "lines": (
            *ONBOARD,
            Line("licence", "Maker's integration fee", "₹", 0, 200, 700, "ASSUMED", "No maker has been asked", "home, once"),
        ),
        "measures": "Whatever the maker reports. Not confirmed for any model, so this row is a hope, not an option",
        "usable_today": True,
    },
}
# fmt: on
LIFE_YEARS = 5
DISCOUNT = 0.10


@dataclass(frozen=True)
class SeasonAverages:
    """What a home gives, averaged over 40 synthetic neighbourhoods of 400 homes and 28 days each. SIMULATED.

    From docs/vpp/results/benchmark_confirmatory.json, the one-time run, the product's arm. A test compares the two.
    """

    kw_per_home: float = 0.186  # while it runs
    kwh_per_event: float = 0.203
    recharge_per_kwh: float = 1.676
    recharge_evening_share: float = 0.744
    wear_inr_per_kwh: float = 21.21
    response: float = 0.643  # share of asked homes that run
    ready_share: float = 0.625  # of the homes that ever pass every check, the share that passes on an event evening
    qualify_share: float = 0.358  # of enrolled homes, the share that ever passes every check in the season


SEASON = SeasonAverages()


def annuity(rate: float = DISCOUNT, years: int = LIFE_YEARS) -> float:
    return rate / (1 - (1 + rate) ** -years)


def _sum(lines: tuple[Line, ...], case: str) -> float:
    return float(sum(getattr(x, case) for x in lines))


def programme(
    avg: SeasonAverages = SEASON, *, events_per_year: int = 40, capacity_inr_per_kw_year: float | None = None
) -> dict[str, Any]:
    """Cost and value per fitted home and year for each tier and case.

    A home is fitted only after the survey shows that it can qualify, so each fitted home carries the enrolment cost of the
    homes that did not. On an event evening it helps only if it passes every check that day and then answers. The energy
    value is the evening price minus the cost of refilling, both raised by network losses; the part of the refill that
    falls before 23:00 costs the evening price.
    """
    prices = {"low": (6.5, 3.56), "base": (8.0, 3.56), "high": (10.0, 3.56)}
    loss = 1.0 / 0.85
    runs = events_per_year * avg.ready_share * avg.response
    delivered = avg.kwh_per_event * runs
    dependable_kw = avg.kw_per_home * avg.ready_share * avg.response
    enrolled_per_fitted = 1.0 / avg.qualify_share
    out: dict[str, Any] = {}
    for key, tier in TIERS.items():
        cases = {}
        for case, cost_case in (("pessimistic", "high"), ("base", "base"), ("optimistic", "low")):
            price = prices["low" if case == "pessimistic" else "base" if case == "base" else "high"]
            enrol = _sum(ONBOARD, cost_case)
            capex = _sum(tier["lines"], cost_case) + enrol * (enrolled_per_fitted - 1.0)
            opex = _sum(YEARLY, cost_case)
            yearly = capex * annuity() + opex
            refill = avg.recharge_evening_share * price[0] + (1 - avg.recharge_evening_share) * price[1]
            energy = delivered * (price[0] - avg.recharge_per_kwh * refill) * loss
            wear = delivered * avg.wear_inr_per_kwh
            net = energy - wear - yearly
            cases[case] = {
                "capex_inr": capex,
                "opex_inr_year": opex,
                "cost_inr_year": yearly,
                "energy_value_inr_year": energy,
                "wear_inr_year": wear,
                "net_without_capacity_inr_year": net,
                "break_even_capacity_inr_per_kw_year": max(0.0, -net / dependable_kw),
                "break_even_events_per_year": _break_even_events(yearly, energy - wear, events_per_year),
                "net_with_capacity_inr_year": None
                if capacity_inr_per_kw_year is None
                else net + dependable_kw * capacity_inr_per_kw_year,
            }
        out[key] = {
            "label": tier["label"],
            "measures": tier["measures"],
            "usable_today": tier["usable_today"],
            "cases": cases,
            "lines": [asdict(x) for x in tier["lines"]],
        }
    return {
        "evidence": "ILLUSTRATIVE. Public prices where cited, otherwise assumed. Delivered energy comes from the simulation.",
        "inputs": {
            **asdict(avg),
            "events_per_year": events_per_year,
            "runs_per_home_year": runs,
            "delivered_kwh_year": delivered,
            "dependable_kw_per_fitted_home": dependable_kw,
            "fitted_homes_per_kw": 1.0 / dependable_kw,
            "enrolled_homes_per_kw": enrolled_per_fitted / dependable_kw,
            "life_years": LIFE_YEARS,
            "discount_rate": DISCOUNT,
            "price_access_date": ACCESS,
        },
        "yearly_lines": [asdict(x) for x in YEARLY],
        "tiers": out,
        "reference_capacity_values": [
            {
                "label": "Regulatory incentive paid to the distribution licensee, only above its target",
                "inr_per_kw_year": 2000.0,
                "note": "₹0.20 crore per MW (S-03, S-04). It is not UrjaSetu's income and is not guaranteed",
            },
            {
                "label": "Two-hour grid battery, tariffs awarded in 2026",
                "inr_per_kw_year": 2820.0,
                "note": "₹2.32 to ₹3.44 lakh per MW a month is ₹2,784 to ₹4,128 per kW a year (S-46); ₹2.35 lakh shown. "
                "That buys availability every day, not 40 evenings a year, so it is a ceiling and not a like-for-like price",
            },
        ],
        "deck_claim": deck_claim(),
    }


def _break_even_events(yearly: float, margin_at_n: float, n: int) -> float | None:
    """Events a year at which the energy margin alone covers the yearly cost. None when each event loses money."""
    if margin_at_n <= 0:
        return None
    return yearly / (margin_at_n / n)


def deck_claim() -> dict[str, Any]:
    """The Round 1 deck said a ₹900 to ₹1,200 sensor per home. What that buys, item by item."""
    return {
        "claim": "₹900 to ₹1,200 per home",
        "covers": "A 16 A metering smart plug with its fitting visit: ₹{:,.0f} to ₹{:,.0f}, ₹{:,.0f} in the base case".format(
            *(_sum(PLUG, c) for c in ("low", "high", "base"))
        ),
        "does_not_cover": "A battery monitor that shows state of charge: ₹{:,.0f} to ₹{:,.0f}, ₹{:,.0f} in the base case, on top of the plug".format(
            *(_sum(MONITOR, c) for c in ("low", "high", "base"))
        ),
        "verdict": "True for the plug alone in the low case. Not true for the readings the safety rules need",
    }
