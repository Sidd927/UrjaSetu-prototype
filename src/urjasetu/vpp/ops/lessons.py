"""The end of an evening in three lists: what worked, what did not, and what nobody has tested. From its own figures."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

UNTESTED = (
    "Whether a real family says yes as often as we assume",
    "Whether a real battery reads, gives and refills as our model does. No device has been fitted",
    "Which phase a real home is on. Here homes rotate through the three phases",
    "Whether an inverter maker would let its inverters wait with the refill. None has agreed",
    "What a DISCOM would pay. The prices are illustrative and nobody has offered a contract",
)


def _kwh(x: float) -> str:
    return f"{x:.2f} kWh"


def _homes(n: int) -> str:
    return f"{n} home{'' if n == 1 else 's'}"


def _inr(x: float) -> str:
    return f"₹{abs(x):,.2f}"


def lessons(
    metrics: Mapping[str, Any],
    states: Sequence[str],
    started: int,
    requested_kwh: float,
    by_transformer: bool,  # part of the request is relief for one of several transformers
    network: Mapping[str, Any] | None,
    held_back: int,
    accounts: Mapping[str, Any] | None,
) -> dict[str, list[str]]:
    good: list[str] = []
    bad: list[str] = []
    short, left = metrics["gap_kwh_without"], metrics["gap_kwh_with"]
    given, cut = metrics["delivered_kwh"], short - left
    count = Counter(states)
    stops = count["PROTECTIVE_STOP"] + count["INSUFFICIENT_TELEMETRY"]
    if given > 0:
        good.append(
            f"{_homes(started)} ran {'its' if started == 1 else 'their'} backed-up circuit from the battery and gave {_kwh(given)}."
        )
    if cut >= 0.005:
        good.append(f"The evening's shortage fell from {_kwh(short)} to {_kwh(left)}, with the refill counted.")
    if started and not metrics["reserve_breaches"]:
        good.append("No battery went below the charge it had to keep.")
    if stops:
        good.append(f"The safety check on a new reading stopped {_homes(stops)} that had passed at planning.")
    if held_back:
        good.append(f"The grid check held back {_homes(held_back)} whose refill could have added to an overload.")
    for p in network["phases"] if network and network.get("phases") else []:
        if (less := p["over_without"] - p["over_with"]) > 0:
            good.append(f"Phase {p['phase']} was over its rating for {less} minutes less than without the event.")
    if metrics["export_kwh"] == 0:
        good.append("Nothing flowed back into the grid.")

    if not states:
        bad.append("Nobody was asked, so the event changed nothing.")
    elif not started:
        bad.append("No home took part, so the event changed nothing.")
    if cut <= -0.005:
        bad.append(
            f"The event made the shortage larger, from {_kwh(short)} to {_kwh(left)}: the refill came while power was short."
        )
    if by_transformer and requested_kwh > 0 and given > 0:
        bad.append(
            f"The homes gave {_kwh(given)} and {_kwh(requested_kwh)} was requested. That does not show how much was covered: "
            "part of the request was relief for particular transformers, and homes on others cannot give that."
        )
    elif requested_kwh > 0 and given < requested_kwh:
        bad.append(
            f"The homes gave {given / requested_kwh:.0%} of the {_kwh(requested_kwh)} requested. The rest was not covered."
        )
    missing = len(states) - started
    if missing:
        bad.append(f"{missing} of the {_homes(len(states))} asked did not take part.")
    if metrics["reserve_breaches"]:
        bad.append(
            f"{_homes(metrics['reserve_breaches'])} went below the charge it had to keep. The reading or the survey was wrong."
        )
    if metrics["backup_harm_h"] > 0:
        bad.append(f"Families lost {metrics['backup_harm_h']:.1f} hours of backup because of the event.")
    phase = network.get("busiest_phase") if network else None
    if network and phase:
        a, b = phase["minutes_over_without"], phase["minutes_over_with"]
        if b:
            change = "the same as without the event" if a == b else f"against {a} without the event"
            bad.append(
                f"At least one phase was over its rating for {b} minutes, {change}. The event does not fix the transformer."
            )
        worse = [p["phase"] for p in network["phases"] if p["new_over"] or p["worse_while_over"]]
        if worse:
            bad.append(f"The refill added load to phase {' and '.join(worse)} while it was at or over its rating.")
    elif network and not network.get("phases_checked", True):
        bad.append("The phases are not modelled at this size, so an overloaded phase could be hidden.")
    if started:
        lost = metrics["loss_kwh"]
        bad.append(f"The batteries took back {_kwh(lost)} more than they gave.")
    net = accounts["net"]["combined"] if accounts else None
    if accounts and net is None:
        bad.append("Prices are missing, so nobody can say what the event was worth.")
    elif not states:
        bad.append("Nobody was asked, so no money moved.")
    elif net is not None and net < 0:
        bad.append(f"At these prices the event lost {_inr(net)} for operator and households together.")
    elif net is not None:
        good.append(f"At these prices the event made {_inr(net)} for operator and households together.")
    return {"worked": good, "did_not": bad, "untested": list(UNTESTED)}
