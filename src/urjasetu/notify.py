"""Participant notifications: what each home would hear and read, and the gate that decides whether anything may be sent.

HONESTY NOTES
- The demo and the console send nothing. DryRunSender only writes a log, with no phone numbers in it. A live send goes
  through urjasetu.telephony from scripts/notify_send.py, and needs a provider account, each person's recorded consent and,
  for SMS to Indian numbers, a route the team has confirmed: DLT-registered templates, or the provider's word.
- The Hindi and Marathi text was drafted without a native speaker. It must be reviewed before anyone hears or reads it.
- Simulated homes have no language, so one is assigned for the preview. The call lead time and the hours in which
  messages may go out are planning values; check the hours against current TRAI rules.
- Advice to shed load is a request. No home has a switch, and nobody has measured how many people would act on it.
- Credits are indicative. Messages say so, because no money moves.
- A keypress is what someone says they will do, not a measured response. Replies pressed in the console are simulated.
- A home counts as taking part only once it presses 1. Silence is not consent, so a home that does not answer gets
  no credit message. Without a reply the demo assumes an answer, at a rate nobody has measured (see pipeline.py).
- Calls go out CALL_LEAD before an event and only inside ALLOWED_HOURS, so dispatch plans events only at the hours
  callable_event_hours() allows. Safety advice during a cut is a separate class with its own hours, ADVICE_HOURS.
- Nothing can hold an inverter at half charge under EP-1: the household switches it. So the call asks people to
  switch back early if the battery shows less than half, instead of promising that it stays half full.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pandas as pd

from urjasetu.dispatch_engine import DECLINED_BY_PHONE, NO_ANSWER

LANGUAGES = ("en", "hi", "mr")
CALL_LEAD = pd.Timedelta(minutes=30)
ALLOWED_HOURS = (8, 21)  # event calls, event texts and credit texts may go out from 08:00 until 21:00; a planning value
ADVICE_HOURS = (6, 23)  # safety advice in a cut is a service message, sent while people are likely awake; a planning value
CREDIT_DELAY = pd.Timedelta(hours=1)  # the credit text follows the event hour, inside ALLOWED_HOURS
MAX_LIVE_PER_RUN = 10
SHED_ADVICE_BELOW_USABLE = 0.5  # the same point at which backup-first sheds
LIVE_ENV = "URJASETU_NOTIFY_LIVE"
SMS_ROUTE_ENV = "URJASETU_SMS_ROUTE_CONFIRMED"  # set to 1 once DLT templates are approved or the provider confirms its route

KEYS = {"1": "join", "2": "skip"}

TEMPLATES = {
    "event_call": {
        "en": "Namaste. This is UrjaSetu. Your neighbourhood needs help {time}. Please run your home on your inverter battery for one hour. Switch back to mains after one hour, or sooner if the battery shows less than half, so you keep backup for power cuts. Press 1 to join. Press 2 to skip. Skipping is fine and costs you nothing.",
        "hi": "नमस्ते। यह ऊर्जासेतु है। {time} आपके मोहल्ले को मदद चाहिए। कृपया एक घंटे के लिए अपना घर इन्वर्टर की बैटरी पर चलाएँ। एक घंटे बाद, या बैटरी आधी से कम दिखे तो पहले ही, मेन बिजली पर लौट आएँ, ताकि बिजली कटने के लिए बैकअप बचा रहे। जुड़ने के लिए 1 दबाएँ। छोड़ने के लिए 2 दबाएँ। छोड़ना ठीक है, इसका कोई शुल्क नहीं है।",
        "mr": "नमस्कार. हे ऊर्जासेतू आहे. {time} तुमच्या परिसराला मदतीची गरज आहे. कृपया एक तास तुमचे घर इन्व्हर्टरच्या बॅटरीवर चालवा. एक तासानंतर, किंवा बॅटरी अर्ध्यापेक्षा कमी दिसल्यास आधीच, मुख्य वीजपुरवठ्यावर परत या, म्हणजे वीज गेल्यास बॅकअप राहील. सहभागी होण्यासाठी 1 दाबा. वगळण्यासाठी 2 दाबा. वगळणे ठीक आहे, त्यासाठी काहीही शुल्क नाही.",
    },
    "event_sms": {
        "en": "UrjaSetu: can you run your home on battery {time} for 1 hour? To join, press 1 on our call. To skip, do nothing.",
        "hi": "ऊर्जासेतु: क्या आप {time} 1 घंटे घर बैटरी पर चला सकते हैं? जुड़ने के लिए कॉल पर 1 दबाएँ। छोड़ने के लिए कुछ न करें।",
        "mr": "ऊर्जासेतू: {time} 1 तास घर बॅटरीवर चालवू शकाल का? सहभागी होण्यासाठी कॉलवर 1 दाबा. वगळण्यासाठी काही करू नका.",
    },
    "credit_sms": {
        "en": "UrjaSetu: thank you for {time}. Indicative credit Rs {credit}. No payment is made yet.",
        "hi": "ऊर्जासेतु: {time} के लिए धन्यवाद। अनुमानित क्रेडिट रु {credit}। अभी कोई भुगतान नहीं हुआ है।",
        "mr": "ऊर्जासेतू: {time} साठी धन्यवाद. अंदाजे क्रेडिट रु {credit}. अद्याप कोणतेही पेमेंट झालेले नाही.",
    },
    "shed_advice_sms": {
        "en": "UrjaSetu: power is off and your battery is getting low. To keep lights, fan and phone going longer, switch off other appliances.",
        "hi": "ऊर्जासेतु: बिजली नहीं है और बैटरी कम हो रही है। बत्ती, पंखा और फ़ोन देर तक चलाने के लिए बाकी उपकरण बंद करें।",
        "mr": "ऊर्जासेतू: वीज नाही आणि बॅटरी कमी होत आहे. दिवे, पंखा आणि फोन जास्त वेळ चालवण्यासाठी इतर उपकरणे बंद करा.",
    },
}

CHANNEL = {"event_call": "ivr", "event_sms": "sms", "credit_sms": "sms", "shed_advice_sms": "sms"}

# GSM 03.38 basic set: text made only of these fits 160 characters per SMS, anything else 70.
GSM_BASIC = set("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")


def local_time(ts: pd.Timestamp, language: str) -> str:
    """'at 9 pm', 'रात 9 बजे', 'रात्री 9 वाजता'. On the hour only, as events are."""
    hour = ts.hour
    twelve = hour % 12 or 12
    if language == "en":
        return f"at {twelve} {'am' if hour < 12 else 'pm'}"
    # Night runs from 20:00 to 04:59, so midnight is "रात 12 बजे", never "दोपहर" (afternoon).
    if language == "hi":
        period = "रात" if hour < 5 or hour >= 20 else "सुबह" if hour < 12 else "दोपहर" if hour < 16 else "शाम"
        return f"{period} {twelve} बजे"
    period = "रात्री" if hour < 5 or hour >= 20 else "सकाळी" if hour < 12 else "दुपारी" if hour < 16 else "संध्याकाळी"
    return f"{period} {twelve} वाजता"


def send_hours(kind: str) -> tuple[int, int]:
    """The hours in which a message of this kind may go out: safety advice has its own, wider window."""
    return ADVICE_HOURS if kind == "shed_advice_sms" else ALLOWED_HOURS


def in_hours(ts: pd.Timestamp, hours: tuple[int, int]) -> bool:
    return hours[0] <= ts.hour < hours[1]


def next_allowed(ts: pd.Timestamp, hours: tuple[int, int] = ALLOWED_HOURS) -> pd.Timestamp:
    """ts if it falls inside the window, otherwise the window's next opening."""
    if in_hours(ts, hours):
        return ts
    opening = ts.normalize() + pd.Timedelta(hours=hours[0])
    return opening if ts < opening else opening + pd.Timedelta(days=1)


def callable_event_hours(lead: pd.Timedelta = CALL_LEAD, hours: tuple[int, int] = ALLOWED_HOURS) -> tuple[int, ...]:
    """Hours of the day at which an event may start, so that its call, lead ahead of it, falls inside the window.
    With the defaults that is 09:00 to 21:00: a 22:00 event would need a call at 21:30, which may not go out."""
    day = pd.Timestamp("2000-01-03")
    return tuple(h for h in range(24) if in_hours(day + pd.Timedelta(hours=h) - lead, hours))


def render(kind: str, language: str, event_time: pd.Timestamp | None = None, credit_rs: float | None = None) -> str:
    variables = {}
    if event_time is not None:
        variables["time"] = local_time(event_time, language)
    if credit_rs is not None:
        variables["credit"] = f"{credit_rs:.2f}"
    return TEMPLATES[kind][language].format(**variables)


def dlt_template(kind: str, language: str) -> str:
    """The template as a DLT portal expects it, with each variable written as {#var#}."""
    text = TEMPLATES[kind][language]
    for name in ("time", "credit"):
        text = text.replace("{" + name + "}", "{#var#}")
    return text


def dlt_rows() -> list[dict]:
    """Every SMS template in every language, as the DLT portal needs it, with the parts each costs when filled in."""
    example = pd.Timestamp("2026-11-20 21:00")
    rows = []
    for kind, channel in CHANNEL.items():
        if channel != "sms":
            continue
        for language in LANGUAGES:
            filled = render(kind, language, example, 999.99 if "{credit}" in TEMPLATES[kind][language] else None)
            rows.append({
                "kind": kind,
                "language": language,
                "template": dlt_template(kind, language),
                "variables": dlt_template(kind, language).count("{#var#}"),
                "encoding": "GSM" if set(filled) <= GSM_BASIC else "Unicode",
                "sms_parts": sms_segments(filled),
            })
    return rows


def sms_segments(text: str) -> int:
    if set(text) <= GSM_BASIC:
        return 1 if len(text) <= 160 else -(-len(text) // 153)
    return 1 if len(text) <= 70 else -(-len(text) // 67)


def preview_language(household_id: str) -> str:
    """Simulated homes have no language. Pune is assumed mostly Marathi-speaking, with Hindi and English also used."""
    pick = int(hashlib.sha256(household_id.encode()).hexdigest(), 16) % 10
    return "mr" if pick < 5 else "hi" if pick < 8 else "en"


@dataclass(frozen=True)
class Message:
    household_id: str
    kind: str
    channel: str
    send_at: str
    language: str
    texts: dict[str, str]  # every language, for the preview; the home gets texts[language]
    event_at: str | None = None
    keys: dict[str, str] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return self.texts[self.language]


def _message(household_id: str, kind: str, send_at: pd.Timestamp, event_at: pd.Timestamp | None = None, credit_rs: float | None = None) -> Message:
    return Message(
        household_id=household_id,
        kind=kind,
        channel=CHANNEL[kind],
        send_at=send_at.isoformat(),
        language=preview_language(household_id),
        texts={language: render(kind, language, event_at, credit_rs) for language in LANGUAGES},
        event_at=event_at.isoformat() if event_at is not None else None,
        keys=dict(KEYS) if kind == "event_call" else {},
    )


def plan_messages(
    rounds: list,
    stamps: pd.DatetimeIndex,
    states: dict[int, list],
    cutoffs: dict[str, float],
    credits: dict[tuple[str, str], float] | None = None,
) -> list[Message]:
    """Every message the run would send. rounds: dispatch rounds, each with a timestep into stamps. states: telemetry per
    timestep. cutoffs: each home's battery cut-off SOC. credits: indicative credit per (event timestamp, household).

    Every home that was called keeps its call and text, including one that pressed 2 or did not answer. Only a home
    that took part (selected in the round, which means it pressed 1) is thanked with a credit text, sent at the next
    allowed hour. Safety advice goes once per cut, inside ADVICE_HOURS: advice due outside them waits for the window
    while the cut lasts and the battery stays low."""
    messages = []
    for round_ in rounds:
        event_at = stamps[round_.timestep]
        unconfirmed = [d.household_id for d in getattr(round_, "decisions", []) if d.reason in (DECLINED_BY_PHONE, NO_ANSWER)]
        for household_id in [*round_.selected_household_ids, *unconfirmed]:
            messages.append(_message(household_id, "event_call", event_at - CALL_LEAD, event_at))
            messages.append(_message(household_id, "event_sms", event_at - CALL_LEAD, event_at))
            credit = (credits or {}).get((event_at.isoformat(), household_id))
            if credit is not None and household_id in round_.selected_household_ids:
                messages.append(_message(household_id, "credit_sms", next_allowed(event_at + CREDIT_DELAY), event_at, credit))
    advised: set[str] = set()  # one piece of advice per home per outage
    for step in sorted(states):
        for s in states[step]:
            if not s.grid_outage_active:
                advised.discard(s.household_id)
                continue
            cutoff = cutoffs[s.household_id]
            low = s.soc_fraction < cutoff + SHED_ADVICE_BELOW_USABLE * (1 - cutoff)
            if low and s.household_id not in advised and in_hours(stamps[step], ADVICE_HOURS):
                messages.append(_message(s.household_id, "shed_advice_sms", stamps[step]))
                advised.add(s.household_id)
    return sorted(messages, key=lambda m: (m.send_at, m.household_id, m.kind))


@dataclass
class Gate:
    """Decides, message by message, whether anything may go out. Every refusal has a reason."""

    live: bool = False
    contacts: dict[str, dict] = field(default_factory=dict)  # household_id -> {"phone": ..., "consent": ...}
    allowed_hours: tuple[int, int] = ALLOWED_HOURS
    advice_hours: tuple[int, int] = ADVICE_HOURS
    max_per_run: int = MAX_LIVE_PER_RUN
    sms_route_confirmed: bool = False
    sent: int = 0

    @classmethod
    def from_environment(cls, contacts_path: Path) -> Gate:
        contacts = json.loads(contacts_path.read_text()) if contacts_path.exists() else {}
        return cls(live=os.environ.get(LIVE_ENV) == "1", contacts=contacts, sms_route_confirmed=os.environ.get(SMS_ROUTE_ENV) == "1")

    def check(self, message: Message, now: pd.Timestamp | None = None) -> str | None:
        """None if the message may be sent, otherwise why not. A live send passes now, the local time it goes out;
        without it the hours are checked against the run's planned send time."""
        if not self.live:
            return "dry_run"
        contact = self.contacts.get(message.household_id)
        if not contact or not contact.get("phone"):
            return "no_number"
        if not contact.get("consent"):
            return "no_recorded_consent"
        if message.channel == "sms" and contact["phone"].startswith("+91") and not self.sms_route_confirmed:
            return "sms_route_unconfirmed"
        hours = self.advice_hours if message.kind == "shed_advice_sms" else self.allowed_hours
        if not in_hours(now if now is not None else pd.Timestamp(message.send_at), hours):
            return "outside_allowed_hours"
        if self.sent >= self.max_per_run:
            return "run_cap_reached"
        return None

    def record_sent(self) -> None:
        """A sender calls this after each message the provider accepts, so the cap counts real sends."""
        self.sent += 1

    def language(self, message: Message) -> str:
        """The language the person asked for when their consent was recorded, else the preview's assumption."""
        chosen = self.contacts.get(message.household_id, {}).get("language")
        return chosen if chosen in LANGUAGES else message.language


class DryRunSender:
    """Records what would have gone out, with no phone numbers. Sends nothing."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def deliver(self, messages: list[Message], gate: Gate) -> list[dict]:
        outcomes = []
        for message in messages:
            refusal = gate.check(message)
            outcomes.append({
                **{k: v for k, v in asdict(message).items() if k != "texts"},
                "text": message.text,
                "sms_segments": sms_segments(message.text) if message.channel == "sms" else None,
                "status": "not sent: " + (refusal or "dry-run sender; scripts/notify_send.py sends"),
            })
        from urjasetu.lab.safe_io import write_new_file

        # One NEW record per delivery run: never overwrites an earlier dry run; protected paths are refused.
        write_new_file(self.path, "".join(json.dumps(o, ensure_ascii=False) + "\n" for o in outcomes), manifest=False)
        return outcomes
