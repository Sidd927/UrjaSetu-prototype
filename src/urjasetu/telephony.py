"""Live calls and texts through Exotel, behind notify.Gate, and what the call flow's keypress endpoints need.

How a call works: scripts/notify_send.py asks Exotel to call a person into a call flow built once in Exotel's dashboard (Gather,
then Passthru). The Gather step fetches the spoken prompt from this API; the Passthru step sends back the key pressed. Each
call placed is written to a registry, without the phone number, so a keypress is accepted only for a call this project made.

HONESTY NOTES
- No real Exotel account has run this yet: the tests fake every HTTP request. Request fields follow Exotel's v1 docs as read
  on 6 November 2026. The first live test must call one consenting team member, from scripts/notify_send.py.
- Exotel does not sign the requests its flow makes, so the flow's URLs carry a shared secret, and a keypress counts only for a
  call SID in the registry.
- Whether Exotel's text-to-speech reads Hindi and Marathi well is unchecked until the first call. If it does not, the prompt
  would have to be recorded audio, which is not built.
- Exotel needs a DLT entity ID for SMS to Indian numbers, and operators block unregistered templates.
- The log never holds a phone number. Exotel's error bodies can contain one, so only the HTTP status is kept.
"""

from __future__ import annotations

import hmac
import json
import os
import re
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import requests

from urjasetu.notify import GSM_BASIC, KEYS, Gate, Message, sms_segments

API_KEY_ENV = "EXOTEL_API_KEY"
API_TOKEN_ENV = "EXOTEL_API_TOKEN"
ACCOUNT_ENV = "EXOTEL_ACCOUNT_SID"
SUBDOMAIN_ENV = "EXOTEL_SUBDOMAIN"  # api.exotel.com (Singapore, the default) or api.in.exotel.com (Mumbai)
CALLER_ID_ENV = "EXOTEL_CALLER_ID"  # the ExoPhone calls come from
FLOW_ENV = "EXOTEL_FLOW_ID"  # the call flow's app id, from App Bazaar
SMS_SENDER_ENV = "EXOTEL_SMS_SENDER"  # DLT sender ID; defaults to the ExoPhone
DLT_ENTITY_ENV = "EXOTEL_DLT_ENTITY_ID"
SECRET_ENV = "URJASETU_WEBHOOK_SECRET"  # the flow's URLs carry it as ?key=
DEFAULT_SUBDOMAIN = "api.exotel.com"
PROMPT_PATH = "/api/notify/exotel/prompt"  # the flow's Gather step fetches the prompt here
KEYPRESS_PATH = "/api/notify/exotel/keypress"  # the flow's Passthru step sends the key pressed here
CALLS_REGISTRY = Path(__file__).resolve().parents[2] / "data" / "notify" / "exotel_calls.json"  # git-ignored
TIMEZONE = "Asia/Kolkata"  # the allowed hours are Indian local time
CALL_TIME_LIMIT_S = 120
RING_TIMEOUT_S = 30
GATHER_SECONDS = 8
REQUEST_TIMEOUT_S = 15


def flow_url(account_sid: str, flow_id: str) -> str:
    return f"http://my.exotel.com/{account_sid}/exoml/start_voice/{flow_id}"


def gather_prompt(prompt: str) -> dict:
    """The JSON Exotel's Gather step expects from a dynamic URL: one key, heard once more if nothing is pressed."""
    return {"gather_prompt": {"text": prompt}, "max_input_digits": 1, "finish_on_key": "#", "input_timeout": GATHER_SECONDS, "repeat_menu": 1}


def pressed(digits: str | None) -> str | None:
    """'join', 'skip' or None. Exotel sends digits wrapped in double quotes, e.g. "2"."""
    return KEYS.get((digits or "").strip().strip('"'))


def secret_ok(expected: str | None, given: str | None) -> bool:
    if not expected or not given:
        return False
    return hmac.compare_digest(expected.encode(), given.encode())


def read_registry(path: Path) -> dict[str, dict]:
    return json.loads(path.read_text()) if path.exists() else {}


def _sid(res, key: str) -> str | None:
    """The new call's or message's SID. Exotel answers JSON when asked, but older accounts may still answer XML."""
    try:
        return res.json()[key]["Sid"]
    except (ValueError, KeyError, TypeError):
        found = re.search(r"<Sid>([^<]+)</Sid>", getattr(res, "text", "") or "")
        return found.group(1) if found else None


class ExotelSender:
    """Sends each message the gate allows, one request each, and appends what happened to a log with no phone numbers."""

    def __init__(
        self,
        path: Path,
        registry: Path,
        api_key: str,
        api_token: str,
        account_sid: str,
        caller_id: str,
        flow_id: str,
        subdomain: str = DEFAULT_SUBDOMAIN,
        sms_sender: str | None = None,
        dlt_entity_id: str | None = None,
        dlt_templates: dict[str, str] | None = None,
        session=requests,
        clock: Callable[[], pd.Timestamp] = lambda: pd.Timestamp.now(tz=TIMEZONE),
    ) -> None:
        self.path = path
        self.registry = registry
        self.auth = (api_key, api_token)
        self.account_sid = account_sid
        self.caller_id = caller_id
        self.flow_id = flow_id
        self.base = f"https://{subdomain}/v1/Accounts/{account_sid}"
        self.sms_sender = sms_sender or caller_id
        self.dlt_entity_id = dlt_entity_id
        self.dlt_templates = dlt_templates or {}  # "kind:language" -> DLT template ID, once approved
        self.session = session
        self.clock = clock

    @classmethod
    def from_environment(cls, path: Path, registry: Path, dlt_templates_path: Path) -> ExotelSender:
        required = (API_KEY_ENV, API_TOKEN_ENV, ACCOUNT_ENV, CALLER_ID_ENV, FLOW_ENV)
        missing = [name for name in required if not os.environ.get(name)]
        if missing:
            raise RuntimeError(f"set {', '.join(missing)} to send live; see RUNNING.md")
        env = os.environ
        return cls(
            path,
            registry,
            env[API_KEY_ENV],
            env[API_TOKEN_ENV],
            env[ACCOUNT_ENV],
            env[CALLER_ID_ENV],
            env[FLOW_ENV],
            subdomain=env.get(SUBDOMAIN_ENV) or DEFAULT_SUBDOMAIN,
            sms_sender=env.get(SMS_SENDER_ENV),
            dlt_entity_id=env.get(DLT_ENTITY_ENV),
            dlt_templates=json.loads(dlt_templates_path.read_text()) if dlt_templates_path.exists() else {},
        )

    def deliver(self, messages: list[Message], gate: Gate) -> list[dict]:
        outcomes = []
        for message in messages:
            language = gate.language(message)
            now = self.clock()
            refusal = gate.check(message, now=now)
            phone = gate.contacts.get(message.household_id, {}).get("phone", "")
            if refusal is None and message.channel == "sms" and phone.startswith("+91") and not self.dlt_entity_id:
                refusal = "no_dlt_entity_id"
            outcome = {
                "household_id": message.household_id,
                "kind": message.kind,
                "channel": message.channel,
                "event_at": message.event_at,
                "planned_send_at": message.send_at,
                "sent_at": now.isoformat(timespec="seconds"),
                "language": language,
                "text": message.texts[language],
                "sms_segments": sms_segments(message.texts[language]) if message.channel == "sms" else None,
                "provider": "exotel",
                "provider_id": None,
            }
            if refusal:
                outcome["status"] = "not sent: " + refusal
            else:
                outcome["status"], outcome["provider_id"] = self._send(message, language, phone)
                if outcome["provider_id"]:
                    gate.record_sent()
                    if message.channel == "ivr":
                        self._register(outcome)
            outcomes.append(outcome)
        from urjasetu.lab.safe_io import append_log

        append_log(self.path, "".join(json.dumps(o, ensure_ascii=False) + "\n" for o in outcomes))  # append-only log
        return outcomes

    def _send(self, message: Message, language: str, phone: str) -> tuple[str, str | None]:
        text = message.texts[language]
        if message.channel == "ivr":
            url, key = f"{self.base}/Calls/connect", "Call"
            data = {
                "From": phone,
                "CallerId": self.caller_id,
                "Url": flow_url(self.account_sid, self.flow_id),
                "CallType": "trans",
                "TimeLimit": CALL_TIME_LIMIT_S,
                "TimeOut": RING_TIMEOUT_S,
                "CustomField": message.household_id,
            }
        else:
            url, key = f"{self.base}/Sms/send", "SMSMessage"
            data = {"From": self.sms_sender, "To": phone, "Body": text, "EncodingType": "plain" if set(text) <= GSM_BASIC else "unicode"}
            if self.dlt_entity_id:
                data["DltEntityId"] = self.dlt_entity_id
            template = self.dlt_templates.get(f"{message.kind}:{language}")
            if template:
                data["DltTemplateId"] = template
        try:
            res = self.session.post(url, auth=self.auth, data=data, headers={"Accept": "application/json"}, timeout=REQUEST_TIMEOUT_S)
        except requests.RequestException as err:
            return f"failed: {type(err).__name__}", None
        if res.status_code >= 300:
            return f"failed: HTTP {res.status_code}", None
        sid = _sid(res, key)
        return ("sent", sid) if sid else ("failed: no SID in Exotel's answer", None)

    def _register(self, outcome: dict) -> None:
        """What the flow's endpoints need to answer this call: the home, the hour and the prompt. No phone number."""
        calls = read_registry(self.registry)
        calls[outcome["provider_id"]] = {
            "household_id": outcome["household_id"],
            "event_at": outcome["event_at"],
            "language": outcome["language"],
            "prompt": outcome["text"],
            "sent_at": outcome["sent_at"],
        }
        from urjasetu.lab.safe_io import replace_state_file

        # Runtime STATE read by the call flow (not a result): replaced atomically; protected paths refused.
        replace_state_file(self.registry, json.dumps(calls, ensure_ascii=False, indent=1))
