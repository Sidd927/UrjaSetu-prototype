"""ACT: simulated calls, texts and replies. SIMULATED: this module has no way to send anything.

It has no network code and holds no phone numbers. The wording is a draft; the Hindi and Marathi texts have not been
checked by a native speaker. Allowed hours come from the earlier call flow (src/urjasetu/notify.py).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .contracts import Slot
from .world import World

ALLOWED_HOURS = (8, 21)  # same planning value as urjasetu.notify.ALLOWED_HOURS; tests compare the two

TEXT = {
    "invite": {
        "en": "UrjaSetu: can your home run on its inverter battery from {start} to {end} today? We plan to leave at least {reserve}% charge. A long power cut can still use it up. Press 1 for yes, 2 for no.",
        "hi": "ऊर्जासेतु: क्या आज {start} से {end} तक आपका घर इन्वर्टर बैटरी पर चल सकता है? बैटरी में कम से कम {reserve}% चार्ज छोड़ने की योजना है। लंबी बिजली कटौती में वह भी खत्म हो सकता है। हाँ के लिए 1, नहीं के लिए 2 दबाएँ।",
        "mr": "ऊर्जासेतू: आज {start} ते {end} तुमचे घर इन्व्हर्टर बॅटरीवर चालू शकेल का? बॅटरीत किमान {reserve}% चार्ज ठेवण्याची योजना आहे. वीज जास्त वेळ गेल्यास तोही संपू शकतो. होय साठी 1, नाही साठी 2 दाबा.",
    },
    "thanks": {
        "en": "UrjaSetu: thank you. Your home is back on normal supply. Indicative credit ₹{credit}. This is a simulation; no payment is due.",
        "hi": "ऊर्जासेतु: धन्यवाद। आपका घर सामान्य बिजली पर लौट आया है। अनुमानित क्रेडिट ₹{credit}। यह सिमुलेशन है; कोई भुगतान देय नहीं है।",
        "mr": "ऊर्जासेतू: धन्यवाद. तुमचे घर पुन्हा नेहमीच्या वीजपुरवठ्यावर आहे. अंदाजे क्रेडिट ₹{credit}. हे सिम्युलेशन आहे; कोणतेही पेमेंट देय नाही.",
    },
}


@dataclass(frozen=True)
class SimMessage:
    household_id: str
    channel: str  # call, text, missed_call
    direction: str  # out, in
    block: int
    language: str
    text: str
    status: str  # simulated
    reply: str | None = None
    english: str | None = None  # what the text says, for an operator who does not read the language


def clock(block: int) -> str:
    return f"{(block // 4) % 24:02d}:{(block % 4) * 15:02d}"


def in_hours(block: int) -> bool:
    return ALLOWED_HOURS[0] * 4 <= block < ALLOWED_HOURS[1] * 4


def invite(
    world: World, day: int, slots: list[Slot], replies: dict[str, str], reserves: dict[str, float], sent_block: int
) -> list[SimMessage]:
    """One text and one call per home, and the simulated answer. Refuses to plan messages outside allowed hours."""
    if slots and not in_hours(sent_block):
        raise ValueError(f"Messages may only go out between {ALLOWED_HOURS[0]:02d}:00 and {ALLOWED_HOURS[1]:02d}:00")
    index = {h: i for i, h in enumerate(world.fleet.household_id)}
    out: list[SimMessage] = []
    for s in slots:
        i = index[s.household_id]
        lang = world.fleet.language[i]
        blanks = {
            "start": clock(s.start_block),
            "end": clock(s.end_block),
            "reserve": round(reserves[s.household_id] * 100),
        }
        text, english = (TEXT["invite"][x].format(**blanks) for x in (lang, "en"))
        reply = replies[s.household_id]
        late = 1 + int(world.u["reply_delay"][day, i] * 3)
        out.append(SimMessage(s.household_id, "text", "out", sent_block, lang, text, "simulated", english=english))
        out.append(SimMessage(s.household_id, "call", "out", sent_block, lang, text, "simulated", reply))
        if reply == "accepted" and world.u["reply_delay"][day, i] > 0.75:
            out.append(
                SimMessage(
                    s.household_id,
                    "missed_call",
                    "in",
                    min(95, sent_block + late),
                    lang,
                    "Missed call back, taken as yes",
                    "simulated",
                    reply,
                )
            )
        elif reply != "no_answer":
            out.append(
                SimMessage(
                    s.household_id,
                    "call",
                    "in",
                    min(95, sent_block + late),
                    lang,
                    "Pressed 1" if reply == "accepted" else "Pressed 2",
                    "simulated",
                    reply,
                )
            )
    return out


def thanks(world: World, rows: list[dict[str, Any]], block: int) -> list[SimMessage]:
    """The closing text. Waits until 08:00 the next day when the event ends outside allowed hours."""
    index = {h: i for i, h in enumerate(world.fleet.household_id)}
    when = block if in_hours(block) else ALLOWED_HOURS[0] * 4
    out = []
    for r in rows:
        if r["delivered_kwh"] <= 0:
            continue
        lang = world.fleet.language[index[r["household_id"]]]
        credit = "--" if r["credit_inr"] is None else f"{r['credit_inr']:.2f}"
        out.append(
            SimMessage(
                r["household_id"], "text", "out", when, lang, TEXT["thanks"][lang].format(credit=credit), "simulated"
            )
        )
    return out


def as_dicts(messages: list[SimMessage]) -> list[dict[str, Any]]:
    return [{**asdict(m), "time": clock(m.block)} for m in messages]
