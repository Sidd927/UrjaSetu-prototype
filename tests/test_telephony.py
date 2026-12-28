"""Live sending: only what the gate allows reaches Exotel, keypresses count only for calls placed here, and no log holds a phone number."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pandas as pd
import pytest
import requests

from urjasetu import notify, telephony

PHONE = "+919999999999"
DAYTIME = pd.Timestamp("2026-11-06 11:00", tz=telephony.TIMEZONE)


def message(kind="event_call", household_id="h1"):
    event_at = pd.Timestamp("2019-06-28 21:00")
    return notify._message(household_id, kind, event_at - notify.CALL_LEAD, event_at)


class FakeExotel:
    """Stands in for Exotel's REST API and keeps every request it was sent."""

    def __init__(self, status=200, body=None, text="", error=None):
        self.status, self.body, self.text, self.error, self.posts = status, body, text, error, []

    def post(self, url, auth, data, headers, timeout):
        self.posts.append({"url": url, "auth": auth, "data": data})
        if self.error:
            raise self.error
        body, text, status = self.body, self.text, self.status

        def as_json(_):
            if body is None:
                raise ValueError("not JSON")
            return body

        return type("Response", (), {"status_code": status, "text": text, "json": as_json})()


def sender(tmp_path, fake, **kwargs):
    return telephony.ExotelSender(
        tmp_path / "live.jsonl", tmp_path / "calls.json", "key", "token", "acme1", "08000000000", "777",
        session=fake, clock=lambda: DAYTIME, **kwargs,
    )


def live_gate(**contact):
    return notify.Gate(live=True, contacts={"h1": {"phone": PHONE, "consent": "2026-11-06, written, demo only", **contact}})


def test_nothing_reaches_exotel_when_the_gate_refuses(tmp_path):
    fake = FakeExotel(body={"Call": {"Sid": "c1"}})
    out = sender(tmp_path, fake).deliver([message()], notify.Gate())
    assert fake.posts == [] and out[0]["status"] == "not sent: dry_run"


def test_a_call_connects_the_person_to_the_flow_and_is_registered_without_their_number(tmp_path):
    fake = FakeExotel(body={"Call": {"Sid": "c1"}})
    out = sender(tmp_path, fake).deliver([message()], live_gate(language="hi"))
    assert out[0]["status"] == "sent" and out[0]["provider_id"] == "c1" and out[0]["language"] == "hi"
    post = fake.posts[0]
    assert post["url"] == "https://api.exotel.com/v1/Accounts/acme1/Calls/connect" and post["auth"] == ("key", "token")
    assert post["data"]["From"] == PHONE and post["data"]["CallerId"] == "08000000000"
    assert post["data"]["Url"] == "http://my.exotel.com/acme1/exoml/start_voice/777" and post["data"]["CustomField"] == "h1"
    registry = (tmp_path / "calls.json").read_text()
    assert json.loads(registry)["c1"] == {
        "household_id": "h1", "event_at": message().event_at, "language": "hi", "prompt": message().texts["hi"], "sent_at": DAYTIME.isoformat(timespec="seconds"),
    }
    assert PHONE not in registry


def test_an_xml_answer_still_yields_the_sid(tmp_path):
    out = sender(tmp_path, FakeExotel(text="<TwilioResponse><Call><Sid>c9</Sid></Call></TwilioResponse>")).deliver([message()], live_gate())
    assert out[0]["provider_id"] == "c9"


def test_the_mumbai_cluster_is_a_setting(tmp_path):
    fake = FakeExotel(body={"Call": {"Sid": "c1"}})
    sender(tmp_path, fake, subdomain="api.in.exotel.com").deliver([message()], live_gate())
    assert fake.posts[0]["url"].startswith("https://api.in.exotel.com/")


def test_a_text_to_india_needs_a_confirmed_route_and_a_dlt_entity(tmp_path):
    fake = FakeExotel(body={"SMSMessage": {"Sid": "s1"}})
    gate = live_gate(language="hi")
    assert sender(tmp_path, fake).deliver([message("event_sms")], gate)[0]["status"] == "not sent: sms_route_unconfirmed"
    gate.sms_route_confirmed = True
    assert sender(tmp_path, fake).deliver([message("event_sms")], gate)[0]["status"] == "not sent: no_dlt_entity_id"
    assert fake.posts == []
    out = sender(tmp_path, fake, dlt_entity_id="E1", dlt_templates={"event_sms:hi": "T1"}).deliver([message("event_sms")], gate)
    assert out[0]["provider_id"] == "s1"
    data = fake.posts[0]["data"]
    assert fake.posts[0]["url"].endswith("/Sms/send") and data["To"] == PHONE and data["Body"] == message("event_sms").texts["hi"]
    assert (data["DltEntityId"], data["DltTemplateId"], data["EncodingType"]) == ("E1", "T1", "unicode")
    assert not (tmp_path / "calls.json").exists()  # texts need no registry


def test_the_cap_counts_only_messages_exotel_accepted(tmp_path):
    gate = live_gate()
    gate.max_per_run = 1
    sender(tmp_path, FakeExotel(status=403, body={"RestException": {"Message": f"{PHONE} is not whitelisted"}})).deliver([message()], gate)
    assert gate.sent == 0
    out = sender(tmp_path, FakeExotel(body={"Call": {"Sid": "c1"}})).deliver([message(), message()], gate)
    assert [o["status"] for o in out] == ["sent", "not sent: run_cap_reached"]


def test_an_answer_without_a_sid_is_a_failure(tmp_path):
    out = sender(tmp_path, FakeExotel(body={"Call": {}})).deliver([message()], live_gate())
    assert out[0]["status"].startswith("failed") and not (tmp_path / "calls.json").exists()


def test_the_live_hours_are_the_hours_it_goes_out(tmp_path):
    late = sender(tmp_path, FakeExotel(body={"Call": {"Sid": "c1"}}))
    late.clock = lambda: pd.Timestamp("2026-11-06 22:30", tz=telephony.TIMEZONE)
    assert late.deliver([message()], live_gate())[0]["status"] == "not sent: outside_allowed_hours"


@pytest.mark.parametrize("fake", [FakeExotel(status=403, body={"RestException": {"Message": f"{PHONE} is not whitelisted"}}), FakeExotel(error=requests.ConnectionError(f"to {PHONE}"))])
def test_failures_are_logged_without_the_phone_number(tmp_path, fake):
    out = sender(tmp_path, fake).deliver([message()], live_gate())
    assert out[0]["status"].startswith("failed") and out[0]["provider_id"] is None
    assert PHONE not in (tmp_path / "live.jsonl").read_text()


def test_the_live_log_and_registry_append(tmp_path):
    for sid in ("c1", "c2"):
        sender(tmp_path, FakeExotel(body={"Call": {"Sid": sid}})).deliver([message()], live_gate())
    assert len((tmp_path / "live.jsonl").read_text().splitlines()) == 2 and PHONE not in (tmp_path / "live.jsonl").read_text()
    assert set(telephony.read_registry(tmp_path / "calls.json")) == {"c1", "c2"}


def test_credentials_come_only_from_the_environment(tmp_path, monkeypatch):
    names = (telephony.API_KEY_ENV, telephony.API_TOKEN_ENV, telephony.ACCOUNT_ENV, telephony.CALLER_ID_ENV, telephony.FLOW_ENV)
    for name in names:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="EXOTEL_API_KEY"):
        telephony.ExotelSender.from_environment(tmp_path / "x.jsonl", tmp_path / "c.json", tmp_path / "t.json")
    for name in names:
        monkeypatch.setenv(name, "v")
    (tmp_path / "t.json").write_text('{"event_sms:en": "T9"}')
    built = telephony.ExotelSender.from_environment(tmp_path / "x.jsonl", tmp_path / "c.json", tmp_path / "t.json")
    assert built.base == "https://api.exotel.com/v1/Accounts/v" and built.dlt_templates == {"event_sms:en": "T9"}


@pytest.mark.parametrize("digits,choice", [('"1"', "join"), ('"2"', "skip"), ("2", "skip"), ('"7"', None), ("", None), (None, None)])
def test_keys_are_read_through_exotels_quotes(digits, choice):
    assert telephony.pressed(digits) == choice


def test_the_gather_prompt_asks_for_one_key():
    body = telephony.gather_prompt("Namaste")
    assert body["gather_prompt"] == {"text": "Namaste"} and body["max_input_digits"] == 1


def test_the_secret_must_match_and_exist():
    assert telephony.secret_ok("s3cret", "s3cret")
    assert not telephony.secret_ok("s3cret", "guess") and not telephony.secret_ok("s3cret", None) and not telephony.secret_ok(None, None)
