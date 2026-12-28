"""SETTLE: what was delivered, how that is known, and what it might be worth.

Four energies are kept apart, all in kWh at the home's sockets (AC):

    requested   what the forecast asked for
    planned     what the chosen homes would give if all took part
    dispatched  what the homes that really started had planned
    delivered   what their backed-up circuits really took from the battery with mains available

Delivered energy is import avoided inside the home. It is never exported energy.

Two ways to measure it are compared. The circuit reading is what credits use. The import baseline (average of up to ten
earlier days without an event, adjusted to the same day) is what a DISCOM could do from a smart meter alone.

Money is ILLUSTRATIVE. A missing price stays missing and the result says "awaiting input". No payment is made.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from pydantic import Field

from .battery import backup_hours, wear_inr
from .config import BLOCK_HOURS, CHEMISTRY, Chemistry, Strict
from .contracts import HomeRecord
from .twin import DayResult
from .world import World

METER_ERROR = 0.03  # ASSUMED one-sigma error of the circuit reading
PAY_CAP = 1.2  # a home is credited for at most 120% of its planned energy

EVIDENCE_NOTE = "Simulated energy, illustrative prices. No payment has been made or promised."


class PriceBook(Strict):
    """Prices for one settlement. None means the operator has not supplied it."""

    name: str = "Illustrative, base"
    evening_inr_per_kwh: float | None = 8.0
    recharge_inr_per_kwh: float | None = 3.56  # after 23:00; a refill between 18:00 and 23:00 costs the evening price
    retail_inr_per_kwh: float | None = 8.0
    delivery_loss: float | None = 0.15
    credit_inr_per_event: float | None = 10.0
    credit_inr_per_kwh: float | None = 5.0
    basis: dict[str, str] = Field(
        default_factory=lambda: {
            "evening_inr_per_kwh": "ASSUMED within the ₹6.5 to ₹10 evening range reported for late 2026 (S-45)",
            "recharge_inr_per_kwh": "S-44: November 2026 night average on the exchange, used after 23:00. "
            "A refill before 23:00 is priced as evening power",
            "retail_inr_per_kwh": "ASSUMED household tariff",
            "delivery_loss": "ASSUMED network loss between the exchange and the home",
            "credit_inr_per_event": "PROPOSED scenario, not an offer",
            "credit_inr_per_kwh": "PROPOSED scenario, not an offer",
        }
    )


PRICE_BOOKS: dict[str, PriceBook] = {
    "low": PriceBook(name="Illustrative, low evening price", evening_inr_per_kwh=6.5),
    "base": PriceBook(),
    "high": PriceBook(name="Illustrative, evening price at the cap", evening_inr_per_kwh=10.0),
    "none": PriceBook(
        name="No prices supplied",
        evening_inr_per_kwh=None,
        recharge_inr_per_kwh=None,
        retail_inr_per_kwh=None,
        delivery_loss=None,
        credit_inr_per_event=None,
        credit_inr_per_kwh=None,
    ),
}


def mul(*xs: float | None) -> float | None:
    """Product that stays None when any input is missing. This is the rule 'missing is not zero' in one place."""
    out = 1.0
    for x in xs:
        if x is None:
            return None
        out *= x
    return out


def add(*xs: float | None) -> float | None:
    return None if any(x is None for x in xs) else float(sum(x for x in xs if x is not None))


MESSAGE_INR = 2.0  # a call and two texts for one home, ASSUMED from S-43
EVENING = slice(72, 92)  # 18:00 to 23:00, priced as evening power


def refill_in_evening(with_event: np.ndarray, without: np.ndarray, total: np.ndarray) -> np.ndarray:
    """(homes,) kWh of each home's extra refill that falls between 18:00 and 23:00. The rest is drawn later, at night."""
    extra = (with_event - without)[:, EVENING].sum(axis=1)
    return np.asarray(np.clip(extra, 0.0, total))


def system_value(
    served_kwh: float,
    recharge_kwh: float,
    recharge_evening_kwh: float,
    wear_inr_total: float | None,
    asked: int,
    book: PriceBook,
) -> dict[str, float | None]:
    """What the event is worth to everyone together. Credits are left out: they only move money between the parties."""
    upstream = None if book.delivery_loss is None else 1.0 / (1.0 - book.delivery_loss)
    avoided = mul(served_kwh, book.evening_inr_per_kwh, upstream)
    refill = add(
        mul(recharge_evening_kwh, book.evening_inr_per_kwh, upstream),
        mul(recharge_kwh - recharge_evening_kwh, book.recharge_inr_per_kwh, upstream),
    )
    messages = asked * MESSAGE_INR
    net = add(
        avoided,
        None if refill is None else -refill,
        -messages,
        None if wear_inr_total is None else -wear_inr_total,
    )
    return {"avoided_evening_inr": avoided, "refill_cost_inr": refill, "messages_inr": messages, "net_inr": net}


def import_baseline(
    imports: np.ndarray, today: np.ndarray, homes: np.ndarray, event_days: list[list[int]], start: int
) -> np.ndarray:
    """(homes, 96) kW: each home's average import on up to ten earlier days without an event, scaled to the same day.

    The scale is the home's import in the two hours ending one hour before the event, against the same hours in the
    baseline days, held between 0.8 and 1.2. ``imports`` is what the meters recorded, (days, homes, 96) kW, so power cuts
    and recharging are in it: a meter cannot tell them apart from the rest.
    """
    day = len(imports)
    out = np.zeros((len(homes), 96))
    pre = slice(max(0, start - 12), max(1, start - 4))
    for j, h in enumerate(homes.tolist()):
        days = [d for d in range(day - 1, -1, -1) if d not in event_days[h]][:10]
        if not days:
            out[j] = np.nan
            continue
        mean = imports[days, h].mean(axis=0)
        now = today[h, pre].mean()
        scale = float(np.clip(now / max(mean[pre].mean(), 1e-9), 0.8, 1.2))
        out[j] = mean * scale
    return out


def settle(
    world: World,
    base: DayResult,
    ev: DayResult,
    plan_summary: dict[str, Any],
    window: tuple[int, int],
    records: dict[str, HomeRecord],
    event_days: list[list[int]],
    book: PriceBook,
    imports: np.ndarray,
) -> dict[str, Any]:
    """``imports`` holds the metered import of the days before, (days, homes, 96) kW."""
    f = world.fleet
    day = ev.day
    rows: list[dict[str, Any]] = []
    started = [o for o in ev.outcomes if o.soc_start is not None]
    for o in ev.outcomes:
        h, r = o.home, records[o.household_id]
        spec = CHEMISTRY[Chemistry(r.chemistry)] if r.chemistry else None
        measured = max(0.0, o.delivered_kwh * (1 + METER_ERROR * float(np.clip(world.z["meter"][day, h], -2.5, 2.5))))
        payable = min(measured, PAY_CAP * o.slot.planned_kwh)
        recharge = o.discharge_dc_kwh / float(f.eta_chg[h])
        took_part = o.soc_start is not None and o.delivered_kwh > 0
        credit = add(book.credit_inr_per_event, mul(payable, book.credit_inr_per_kwh)) if took_part else 0.0
        extra_bill = mul(recharge - o.delivered_kwh - o.overrun_kwh, book.retail_inr_per_kwh)
        wear = wear_inr(o.discharge_dc_kwh, float(f.nominal_kwh[h]), float(f.soh[h]), spec) if spec else 0.0
        rows.append(
            {
                "household_id": o.household_id,
                "transformer": o.slot.transformer + 1,
                "status": o.status,
                "reply": o.reply,
                "detail": o.detail,
                "start_block": o.slot.start_block,
                "end_block": o.end_block,
                "planned_kwh": o.slot.planned_kwh,
                "delivered_kwh": o.delivered_kwh,
                "measured_kwh": measured,
                "payable_kwh": payable if took_part else 0.0,
                "overrun_kwh": o.overrun_kwh,
                "battery_kwh": o.discharge_dc_kwh,
                "recharge_kwh": recharge,
                "soc_start": o.soc_start,
                "soc_end": o.soc_end,
                "reserve_soc": o.floor_soc,
                "reserve_breach": o.reserve_breach,
                "backup_hours_after": backup_hours(o.soc_end, r) if o.soc_end is not None else None,
                "credit_inr": credit,
                "extra_bill_inr": extra_bill,
                "wear_inr": wear,
                "household_net_inr": add(credit, None if extra_bill is None else -extra_bill, -wear),
            }
        )

    def total(key: str) -> float | None:
        return add(*(row[key] for row in rows)) if rows else 0.0

    delivered = float(sum(o.delivered_kwh for o in ev.outcomes))
    measured = float(sum(r["measured_kwh"] for r in rows))
    recharge = float(sum(r["recharge_kwh"] for r in rows))
    battery = float(sum(o.discharge_dc_kwh for o in ev.outcomes))
    overrun = float(sum(o.overrun_kwh for o in ev.outcomes))
    # what a smart-meter-only method would have said
    a, _ = window
    homes = np.array([o.home for o in started], dtype=int)
    est = None
    if len(homes):
        ref = import_baseline(imports, ev.home_import, homes, event_days, a)
        ok = ~np.isnan(ref).any(axis=1)
        total_est = 0.0
        for j, o in enumerate(started):
            if ok[j]:
                s = slice(o.slot.start_block, o.end_block or o.slot.end_block)
                total_est += float((ref[j, s] - ev.home_import[o.home, s]).sum()) * BLOCK_HOURS
        est = total_est if ok.any() else None
    fc_kwh = plan_summary["requested_kwh"]
    # An upstream kWh avoided is worth more than a socket kWh, by the network loss.
    who = np.array([o.home for o in ev.outcomes], dtype=int)
    each = np.array([r["recharge_kwh"] for r in rows], dtype=float)
    in_evening = float(refill_in_evening(ev.recharge_ac[who], base.recharge_ac[who], each).sum()) if rows else 0.0
    unbacked = world.total[day] - world.backed[day] * f.has_inverter[:, None]
    lit = ~(ev.dt_out[f.dt] | world.home_cut[day])
    exported = float(np.maximum(unbacked - ev.home_import, 0.0)[lit].sum()) * BLOCK_HOURS
    whole = system_value(measured, recharge, in_evening, total("wear_inr"), len(ev.outcomes), book)
    avoided, refill, messages = whole["avoided_evening_inr"], whole["refill_cost_inr"], whole["messages_inr"]
    credits = total("credit_inr")
    neg = [None if x is None else -x for x in (refill, credits, messages)]
    return {
        "evidence": EVIDENCE_NOTE,
        "unit": "kWh at the household's sockets (AC)",
        "energy": {
            "requested_kwh": fc_kwh,
            "feasible_kwh": plan_summary["feasible_kwh"],
            "planned_kwh": plan_summary["planned_kwh"],
            "dispatched_kwh": float(sum(o.slot.planned_kwh for o in started)),
            "delivered_kwh": delivered,
            "measured_kwh": measured,
            "shortfall_kwh": max(0.0, fc_kwh - delivered),
            "delivered_over_requested": delivered / fc_kwh if fc_kwh > 0 else None,
            "overrun_kwh": overrun,
            "battery_kwh": battery,
            "recharge_kwh": recharge,
            "recharge_evening_kwh": in_evening,
            "loss_kwh": recharge - delivered - overrun,
            "exported_kwh": 0.0 if exported < 1e-9 else exported,
        },
        "participation": {
            "asked": len(ev.outcomes),
            "accepted": sum(o.reply == "accepted" for o in ev.outcomes),
            "declined": sum(o.reply == "declined" for o in ev.outcomes),
            "no_answer": sum(o.reply == "no_answer" for o in ev.outcomes),
            "started": len(started),
            "completed": sum(o.status == "completed" for o in ev.outcomes),
            "refused_at_start": sum(o.status == "refused_at_start" for o in ev.outcomes),
            "ended_early": sum(o.status == "ended_early" for o in ev.outcomes),
            "failed": sum(o.status == "device_failed" for o in ev.outcomes),
            "power_cut": sum(o.status == "power_cut" for o in ev.outcomes),
            "stopped": sum(o.status == "stopped" for o in ev.outcomes),
        },
        "measurement": {
            "credit_method": "Reading of the backed-up circuit during the slot, capped at 120% of plan",
            "reference": "The same simulated day without the event",
            "circuit_reading_kwh": measured,
            "smart_meter_baseline_kwh": est,
            "simulated_truth_kwh": delivered,
            "smart_meter_error_kwh": None if est is None else est - delivered,
            "note": "The smart-meter method compares a home's import with its own recent days. One home's reduction is smaller than its day-to-day variation, "
            "so that method is weak for one event and one home.",
        },
        "value": {
            "price_book": book.model_dump(),
            "status": "illustrative" if avoided is not None else "awaiting input",
            "avoided_evening_inr": avoided,
            "refill_cost_inr": refill,
            "credits_inr": credits,
            "messages_inr": messages,
            "operator_net_inr": add(avoided, *neg),
            "household_extra_bill_inr": total("extra_bill_inr"),
            "wear_inr": total("wear_inr"),
            "household_net_inr": total("household_net_inr"),
            "whole_system_net_inr": whole["net_inr"],
        },
        "rows": rows,
    }
