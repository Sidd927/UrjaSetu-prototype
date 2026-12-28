"""Advice text the programme would send (SIMULATED: rendered for display and tests, never transmitted).

Rules (docs/prototype/09, mission §8.1): voluntary, time-bounded, easy to ignore or stop; asks only for
*discretionary* use; never asks anyone to switch off medical equipment, refrigeration, safety devices or cooling
needed for health; never suggests wiring, bypassing, disconnecting or opening an inverter/battery, or ignoring the
manufacturer. Medical-exempt homes receive no curtailment request at all.
"""

from __future__ import annotations

from .config import BACKUP_ARMS, CURTAIL_ARMS

FORBIDDEN_PHRASES = (
    "medical", "oxygen", "nebuli", "dialysis", "ventilator", "fridge off", "refrigerator off", "switch off the fridge",
    "switch off your fridge", "turn off the fridge", "unplug the fridge", "wiring", "rewire", "bypass", "disconnect the "
    "inverter", "disconnect your inverter", "open the battery", "battery terminal", "jumper", "relay", "mcb",
    "ignore the manufacturer", "switch off all fans", "do not charge your inverter", "stop charging your inverter",
)
SAFE_CURTAIL_EXAMPLES = ("geyser / water heater", "iron", "washing machine", "water pump", "extra lights and TV",
                         "AC: raise the set-point to 26 C if you can do so comfortably")


def _hhmm(block: int) -> str:
    block = max(0, min(int(block), 96))
    return f"{block // 4:02d}:{(block % 4) * 15:02d}"


def render_message(arm: str, start_block: int, end_block: int, medical: bool = False) -> str:
    """Plain-language message for one household-day. Empty string when nothing would be sent."""
    parts: list[str] = []
    asks_curtail = arm in CURTAIL_ARMS and not medical
    asks_backup = arm in BACKUP_ARMS
    if not (asks_curtail or asks_backup) or start_block < 0:
        return ""
    window = f"{_hhmm(start_block)}-{_hhmm(end_block)}"
    parts.append(f"UrjaSetu (pilot advisory, voluntary): high power-system stress is expected today {window}.")
    if asks_curtail:
        parts.append("If convenient, please reduce non-essential use in that window, for example: "
                     + "; ".join(SAFE_CURTAIL_EXAMPLES) + ". Keep fans, lights, cooling you need for health, "
                     "refrigeration and any essential equipment on.")
    if asks_backup:
        parts.append("If you have an inverter/UPS and the power goes off today, keep only essential lights, a fan "
                     "and phone charging on it so it lasts longer. Follow your inverter manufacturer's instructions.")
    parts.append("Reply STOP to opt out. This message is advice only; your supply schedule is set by the utility.")
    return " ".join(parts)


def unsafe_phrases(text: str) -> list[str]:
    low = text.lower()
    return [p for p in FORBIDDEN_PHRASES if p in low]
