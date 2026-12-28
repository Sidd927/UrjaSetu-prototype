"""The money of one event, for each party and for all of them together, so that every column adds up to the paisa.

Three accounts, one boundary each:

    operator     the DISCOM that runs the programme. It buys less electricity in the evening and more for the refill,
                 pays for messages and credits, and is paid by the homes for the extra electricity they use
    households   the homes that were asked, together. They receive credits, pay for the extra electricity and own the
                 battery that wears
    combined     operator plus households. Credits and bills go from one to the other, so they cancel here

What is left in ``combined`` is what the event cost or saved in resources: electricity bought, messages and battery wear.

Until 27 December 2026 the operator's account left out the bill payments. Operator and households then added to less than
the combined figure, by exactly that amount (docs/vpp/SETTLEMENT_ACCOUNTING_RECONCILIATION.md).

Rounding, one rule for the site, the API, the report and the CSV: each amount is rounded once to the paisa, halves away
from zero, in decimal arithmetic. Household amounts are rounded per home. Every total adds rounded amounts and is never
rounded again. A missing price stays missing in every total that needs it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from ..config import CHEMISTRY
from ..settlement import MESSAGE_INR

ACCOUNTS_VERSION = "vpp-accounts-1"
PAISA = Decimal("0.01")
ROUNDING = (
    "Each amount is rounded once to the paisa, halves away from zero, and household amounts are rounded per home. "
    "Totals add the rounded amounts."
)
PARTIES = ("operator", "households", "combined")
BOUNDARY = (
    "The running costs of one evening at illustrative prices. Left out: equipment and fitting it, enrolling homes, staff, "
    "taxes, what a smaller shortage is worth to the people it reaches, and any payment for being available."
)
# Two costs that are the same in every price set, so the price set does not list them.
OTHER_PRICES = [
    {
        "key": "messages",
        "label": "Calls and texts",
        "value": f"₹{MESSAGE_INR:.2f} for each home asked",
        "basis": "ASSUMED from S-43, one call and two texts",
    },
    {
        "key": "wear",
        "label": "Battery wear",
        "value": "; ".join(f"{c.label.lower()} ₹{c.replacement_inr_per_kwh:,.0f}" for c in CHEMISTRY.values())
        + " for each kWh of battery size",
        "basis": "ASSUMED battery prices, spread over a cycle life from sellers' laboratory figures or assumed, cut to 60% for heat",
    },
]
Money = Decimal | None


def paise(x: float | None) -> Money:
    """One amount, rounded once. None stays None; it never becomes zero."""
    if x is None:
        return None
    return Decimal(repr(float(x))).quantize(PAISA, ROUND_HALF_UP) + Decimal(0)  # the sum turns -0.00 into 0.00


def total(xs: Iterable[Money]) -> Money:
    out = Decimal("0.00")
    for x in xs:
        if x is None:
            return None
        out += x
    return out


def _neg(x: Money) -> Money:
    return None if x is None else Decimal(0) - x


def _num(x: Money) -> float | None:
    return None if x is None else float(x)


def reconcile(settlement: Mapping[str, Any]) -> dict[str, Any]:
    """Build the three accounts from the engine's unrounded settlement (settlement.settle)."""
    v, rows = settlement["value"], settlement["rows"]
    homes = []
    for r in rows:
        credit, bill, wear = paise(r["credit_inr"]), paise(r["extra_bill_inr"]), paise(r["wear_inr"])
        homes.append((r["household_id"], credit, bill, wear, total([credit, _neg(bill), _neg(wear)])))
    credits = total(h[1] for h in homes)
    bills = total(h[2] for h in homes)
    wear = total(h[3] for h in homes)
    avoided, refill, messages = (paise(v[k]) for k in ("avoided_evening_inr", "refill_cost_inr", "messages_inr"))
    lines: list[tuple[str, str, str, dict[str, Money]]] = [
        (
            "avoided",
            "Evening electricity the DISCOM did not have to buy",
            "outside",
            {"operator": avoided, "combined": avoided},
        ),
        (
            "refill",
            "Electricity bought to refill the batteries",
            "outside",
            {"operator": _neg(refill), "combined": _neg(refill)},
        ),
        ("messages", "Calls and texts", "outside", {"operator": _neg(messages), "combined": _neg(messages)}),
        ("wear", "Battery wear", "outside", {"households": _neg(wear), "combined": _neg(wear)}),
        ("credits", "Credits to homes", "transfer", {"operator": _neg(credits), "households": credits}),
        ("bills", "Extra electricity on household bills", "transfer", {"operator": bills, "households": _neg(bills)}),
    ]
    net = {p: total(amounts[p] for _, _, _, amounts in lines if p in amounts) for p in PARTIES}
    parties = total([net["operator"], net["households"]])
    complete = all(x is not None for x in net.values())
    e = settlement["energy"]
    return {
        "version": ACCOUNTS_VERSION,
        # The engine calls a settlement illustrative as soon as the evening price is known. Here every total must be known.
        "status": v["status"] if complete else "awaiting input",
        "boundary": BOUNDARY,
        "rounding": ROUNDING,
        "lines": [
            {"key": k, "label": label, "kind": kind, "amounts": {p: _num(x) for p, x in amounts.items()}}
            for k, label, kind, amounts in lines
        ],
        "net": {p: _num(x) for p, x in net.items()},
        "check": {
            "operator_plus_households": _num(parties),
            "combined": _num(net["combined"]),
            "equal": None if parties is None or net["combined"] is None else parties == net["combined"],
        },
        "other_prices": OTHER_PRICES,
        "operator_without_bills": _num(
            total(a["operator"] for k, _, _, a in lines if "operator" in a and k != "bills")
        ),
        "resources": {
            "evening_kwh_off_the_grid": e["delivered_kwh"] + e["overrun_kwh"],
            "refill_kwh": e["recharge_kwh"],
            "extra_kwh": e["loss_kwh"],
            "wear_inr": _num(wear),
        },
        "homes": [
            {
                "household_id": h,
                "credit_inr": _num(c),
                "extra_bill_inr": _num(b),
                "wear_inr": _num(w),
                "net_inr": _num(n),
            }
            for h, c, b, w, n in homes
        ],
    }


def published(settlement: Mapping[str, Any]) -> dict[str, Any]:
    """The settlement as every reader gets it: site, API, report and CSV. One set of amounts, all from ``reconcile``.

    The engine's own unrounded amounts are left out, so no download can show a second figure for the same thing.
    """
    a = reconcile(settlement)
    by_home = {h["household_id"]: h for h in a["homes"]}
    rows = []
    for r in settlement["rows"]:
        h = by_home[r["household_id"]]
        rows.append(
            {
                **r,
                "credit_inr": h["credit_inr"],
                "extra_bill_inr": h["extra_bill_inr"],
                "wear_inr": h["wear_inr"],
                "household_net_inr": h["net_inr"],
            }
        )
    v = settlement["value"]
    return {
        **settlement,
        "value": {"price_book": v["price_book"], "status": a["status"]},
        "accounts": a,
        "rows": rows,
    }
