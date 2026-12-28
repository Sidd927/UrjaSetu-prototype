"""Notifications: the right homes get the right messages, and nothing can be sent without consent and a live switch."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pandas as pd
import pytest

from urjasetu import notify

STAMPS = pd.date_range("2019-06-28 18:00", periods=6, freq="h")


def state(household_id, soc, outage=False):
    return SimpleNamespace(household_id=household_id, soc_fraction=soc, grid_outage_active=outage)


def a_round(timestep, selected):
    return SimpleNamespace(timestep=timestep, selected_household_ids=selected)


def calm_states():
    return {t: [state("h1", 0.9), state("h2", 0.9)] for t in range(len(STAMPS))}


def test_only_called_homes_get_event_messages_half_an_hour_ahead():
    messages = notify.plan_messages([a_round(3, ["h1"])], STAMPS, calm_states(), {"h1": 0.2, "h2": 0.2})
    assert {m.household_id for m in messages} == {"h1"}
    call = next(m for m in messages if m.kind == "event_call")
    assert call.channel == "ivr" and call.keys == {"1": "join", "2": "skip"}
    assert pd.Timestamp(call.send_at) == STAMPS[3] - pd.Timedelta(minutes=30)
    assert {m.kind for m in messages} == {"event_call", "event_sms"}


def test_a_credit_message_follows_only_when_there_is_a_credit_and_says_no_money_moved():
    credits = {(STAMPS[0].isoformat(), "h1"): 0.42}
    messages = notify.plan_messages([a_round(0, ["h1"])], STAMPS, calm_states(), {"h1": 0.2, "h2": 0.2}, credits)
    credit = next(m for m in messages if m.kind == "credit_sms")
    assert "0.42" in credit.texts["en"] and "No payment" in credit.texts["en"]
    assert pd.Timestamp(credit.send_at) == STAMPS[1]  # the hour after an 18:00 event


def test_a_late_credit_message_waits_for_the_morning():
    credits = {(STAMPS[3].isoformat(), "h1"): 0.42}
    messages = notify.plan_messages([a_round(3, ["h1"])], STAMPS, calm_states(), {"h1": 0.2, "h2": 0.2}, credits)
    credit = next(m for m in messages if m.kind == "credit_sms")
    assert pd.Timestamp(credit.send_at) == pd.Timestamp("2019-06-29 08:00")  # 22:00 is outside the window


def test_events_are_planned_only_at_hours_whose_call_fits_the_window():
    assert notify.callable_event_hours() == tuple(range(9, 22))
    for hour in notify.callable_event_hours():
        call = pd.Timestamp("2019-06-28") + pd.Timedelta(hours=hour) - notify.CALL_LEAD
        assert notify.in_hours(call, notify.ALLOWED_HOURS)


@pytest.mark.parametrize("ts", ["2019-06-28 06:59", "2019-06-28 21:00", "2019-06-28 23:30"])
def test_next_allowed_moves_to_the_next_opening(ts):
    moved = notify.next_allowed(pd.Timestamp(ts))
    assert notify.in_hours(moved, notify.ALLOWED_HOURS) and moved >= pd.Timestamp(ts) and moved.hour == 8


def test_a_home_that_did_not_answer_keeps_its_call_and_text_but_gets_no_credit():
    from urjasetu.dispatch_engine import NO_ANSWER

    silent = SimpleNamespace(household_id="h2", reason=NO_ANSWER)
    round_ = SimpleNamespace(timestep=0, selected_household_ids=["h1"], decisions=[silent])
    credits = {(STAMPS[0].isoformat(), "h1"): 5.0, (STAMPS[0].isoformat(), "h2"): 5.0}
    messages = notify.plan_messages([round_], STAMPS, calm_states(), {"h1": 0.2, "h2": 0.2}, credits)
    assert {m.kind for m in messages if m.household_id == "h2"} == {"event_call", "event_sms"}
    assert any(m.kind == "credit_sms" for m in messages if m.household_id == "h1")


def test_safety_advice_due_at_night_waits_for_its_own_window():
    night = pd.date_range("2019-06-28 01:00", periods=6, freq="h")  # 01:00 to 06:00, one long cut
    states = {t: [state("h1", 0.3, True)] for t in range(len(night))}
    advice = [m for m in notify.plan_messages([], night, states, {"h1": 0.2}) if m.kind == "shed_advice_sms"]
    assert [pd.Timestamp(m.send_at) for m in advice] == [pd.Timestamp("2019-06-28 06:00")]


def test_the_gate_judges_safety_advice_by_its_own_hours():
    gate = notify.Gate(live=True, contacts={"h1": {"phone": "+910000000000", "consent": "yes"}}, sms_route_confirmed=True)
    advice = notify.Message(household_id="h1", kind="shed_advice_sms", channel="sms", send_at="2019-06-28T22:00:00", language="en", texts={"en": "x"})
    assert gate.check(advice) is None
    assert gate.check(message(hour=22)) == "outside_allowed_hours"


def test_no_message_promises_the_battery_stays_half_full():
    for kind in notify.TEMPLATES:
        assert "half full" not in notify.TEMPLATES[kind]["en"]
        assert "आधी भरी रहेगी" not in notify.TEMPLATES[kind]["hi"] and "अर्धी भरलेली राहील" not in notify.TEMPLATES[kind]["mr"]
    assert "less than half" in notify.TEMPLATES["event_call"]["en"]
    assert "press 1" in notify.TEMPLATES["event_sms"]["en"] and "do nothing" in notify.TEMPLATES["event_sms"]["en"]


def test_shed_advice_goes_once_per_outage_when_the_battery_is_low():
    states = {0: [state("h1", 0.9, True)], 1: [state("h1", 0.5, True)], 2: [state("h1", 0.4, True)], 3: [state("h1", 0.9)], 4: [state("h1", 0.5, True)]}
    messages = notify.plan_messages([], STAMPS, states, {"h1": 0.2})
    advice = [m for m in messages if m.kind == "shed_advice_sms"]
    assert [pd.Timestamp(m.send_at) for m in advice] == [STAMPS[1], STAMPS[4]]  # 0.5 < 0.2 + 0.5 * 0.8; the second outage is new


def test_no_shed_advice_while_supply_is_on():
    states = {0: [state("h1", 0.1)]}
    assert notify.plan_messages([], STAMPS, states, {"h1": 0.2}) == []


@pytest.mark.parametrize("language,expected", [("en", "at 9 pm"), ("hi", "रात 9 बजे"), ("mr", "रात्री 9 वाजता")])
def test_times_read_naturally_in_each_language(language, expected):
    assert notify.local_time(pd.Timestamp("2019-06-28 21:00"), language) == expected


@pytest.mark.parametrize(
    "hour,hi,mr",
    [(0, "रात 12 बजे", "रात्री 12 वाजता"), (3, "रात 3 बजे", "रात्री 3 वाजता"), (5, "सुबह 5 बजे", "सकाळी 5 वाजता"),
     (12, "दोपहर 12 बजे", "दुपारी 12 वाजता"), (17, "शाम 5 बजे", "संध्याकाळी 5 वाजता")],
)
def test_midnight_and_the_small_hours_are_night_not_afternoon(hour, hi, mr):
    ts = pd.Timestamp("2019-06-28") + pd.Timedelta(hours=hour)
    assert notify.local_time(ts, "hi") == hi and notify.local_time(ts, "mr") == mr


def test_every_template_exists_in_every_language_and_renders():
    for kind in notify.TEMPLATES:
        for language in notify.LANGUAGES:
            text = notify.render(kind, language, STAMPS[0], 1.0)
            assert "{" not in text


def test_dlt_templates_mark_every_variable():
    assert notify.dlt_template("credit_sms", "en") == "UrjaSetu: thank you for {#var#}. Indicative credit Rs {#var#}. No payment is made yet."


def test_sms_segments_follow_the_character_set():
    assert notify.sms_segments("a" * 160) == 1 and notify.sms_segments("a" * 161) == 2
    assert notify.sms_segments("ब" * 70) == 1 and notify.sms_segments("ब" * 71) == 2


def test_english_sms_fits_one_message_and_indian_scripts_fit_two():
    for kind in ("event_sms", "credit_sms", "shed_advice_sms"):
        assert notify.sms_segments(notify.render(kind, "en", STAMPS[3], 12.5)) == 1
        for language in ("hi", "mr"):
            assert notify.sms_segments(notify.render(kind, language, STAMPS[3], 12.5)) <= 2


def test_each_home_keeps_one_preview_language():
    assert notify.preview_language("hh_001") == notify.preview_language("hh_001") in notify.LANGUAGES


def message(household_id="h1", hour=18):
    return notify.Message(household_id=household_id, kind="event_sms", channel="sms", send_at=f"2019-06-28T{hour:02d}:30:00", language="en", texts={"en": "x"})


def test_the_gate_refuses_everything_unless_live():
    assert notify.Gate().check(message()) == "dry_run"


@pytest.mark.parametrize(
    "contacts,reason",
    [({}, "no_number"), ({"h1": {"phone": "+910000000000"}}, "no_recorded_consent"), ({"h1": {"phone": "", "consent": "yes"}}, "no_number")],
)
def test_a_live_gate_needs_a_number_and_recorded_consent(contacts, reason):
    assert notify.Gate(live=True, contacts=contacts).check(message()) == reason


def test_a_live_gate_keeps_to_allowed_hours_and_a_cap():
    contacts = {"h1": {"phone": "+910000000000", "consent": "2026-11-02, demo"}}
    gate = notify.Gate(live=True, contacts=contacts, sms_route_confirmed=True)
    assert gate.check(message(hour=22)) == "outside_allowed_hours"
    assert gate.check(message()) is None
    for _ in range(notify.MAX_LIVE_PER_RUN):
        gate.record_sent()
    assert gate.check(message()) == "run_cap_reached"


def test_a_live_send_checks_the_hours_it_goes_out_not_the_planned_hour():
    gate = notify.Gate(live=True, contacts={"h1": {"phone": "+910000000000", "consent": "yes"}}, sms_route_confirmed=True)
    assert gate.check(message(hour=18), now=pd.Timestamp("2026-11-05 23:10")) == "outside_allowed_hours"
    assert gate.check(message(hour=22), now=pd.Timestamp("2026-11-05 11:00")) is None


def test_sms_to_indian_numbers_waits_for_a_confirmed_route_but_calls_do_not():
    contacts = {"h1": {"phone": "+910000000000", "consent": "yes"}, "h2": {"phone": "+440000000000", "consent": "yes"}}
    gate = notify.Gate(live=True, contacts=contacts)
    assert gate.check(message()) == "sms_route_unconfirmed"
    assert gate.check(message("h2")) is None
    call = notify.Message(household_id="h1", kind="event_call", channel="ivr", send_at="2019-06-28T18:30:00", language="en", texts={"en": "x"})
    assert gate.check(call) is None


def test_a_contact_can_choose_the_language_they_hear():
    gate = notify.Gate(contacts={"h1": {"phone": "+910000000000", "consent": "yes", "language": "hi"}, "h2": {"language": "fr"}})
    assert gate.language(message("h1")) == "hi"
    assert gate.language(message("h2")) == "en"  # not one of ours: the preview's language stands


def test_a_home_that_declined_keeps_its_call_and_text_but_gets_no_credit():
    from urjasetu.dispatch_engine import DECLINED_BY_PHONE

    declined = SimpleNamespace(household_id="h2", reason=DECLINED_BY_PHONE)
    round_ = SimpleNamespace(timestep=3, selected_household_ids=["h1"], decisions=[declined])
    credits = {(STAMPS[3].isoformat(), "h1"): 5.0, (STAMPS[3].isoformat(), "h2"): 5.0}
    messages = notify.plan_messages([round_], STAMPS, calm_states(), {"h1": 0.2, "h2": 0.2}, credits)
    assert {m.kind for m in messages if m.household_id == "h2"} == {"event_call", "event_sms"}
    assert any(m.kind == "credit_sms" for m in messages if m.household_id == "h1")


def test_dlt_rows_cover_every_sms_template_and_language():
    rows = notify.dlt_rows()
    sms_kinds = [k for k, c in notify.CHANNEL.items() if c == "sms"]
    assert {(r["kind"], r["language"]) for r in rows} == {(k, lang) for k in sms_kinds for lang in notify.LANGUAGES}
    assert all("{" not in r["template"].replace("{#var#}", "") for r in rows)
    assert {r["encoding"] for r in rows if r["language"] != "en"} == {"Unicode"}


def test_the_gate_reads_live_only_from_the_environment(tmp_path, monkeypatch):
    path = tmp_path / "contacts.json"
    path.write_text(json.dumps({"h1": {"phone": "+910000000000", "consent": "yes"}}))
    monkeypatch.delenv(notify.LIVE_ENV, raising=False)
    assert not notify.Gate.from_environment(path).live
    monkeypatch.setenv(notify.LIVE_ENV, "1")
    assert notify.Gate.from_environment(path).live


def test_a_dry_run_sends_nothing_and_logs_no_phone_numbers(tmp_path):
    gate = notify.Gate(live=True, contacts={"h1": {"phone": "+919999999999", "consent": "yes"}})
    out = notify.DryRunSender(tmp_path / "log.jsonl").deliver([message()], gate)
    assert out[0]["status"].startswith("not sent")
    assert "+919999999999" not in (tmp_path / "log.jsonl").read_text()
