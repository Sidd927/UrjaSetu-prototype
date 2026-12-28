"""The independent check: it shares no code with the selection, and nothing gets past it."""

from __future__ import annotations

import ast
import math
import re
from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import urjasetu.vpp.safety as safety
from urjasetu.vpp.config import Chemistry, Route, SafetyPolicy
from urjasetu.vpp.contracts import Slot
from urjasetu.vpp.eligibility import assess
from urjasetu.vpp.safety import N_RULES, check_all, check_slot

from .vpp_records import GOOD

POLICY = SafetyPolicy()


def codes(slot: Slot, record, **kw):
    v = check_slot(slot, record, POLICY, now_block=kw.pop("now_block", 64), estop=kw.pop("estop", False), **kw)
    assert v.approved == (not v.violations)
    return {x.code for x in v.violations}


def test_the_check_imports_nothing_that_chooses_homes():
    tree = ast.parse(Path(safety.__file__).read_text())
    local = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level}
    assert local == {"config", "contracts"}
    absolute = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and not n.level}
    absolute |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any(m.startswith("urjasetu") for m in absolute)


def test_the_number_of_rules_shown_to_the_operator_is_true():
    found = set(re.findall(r'bad\(\s*"([a-z_]+)"', Path(safety.__file__).read_text()))
    assert len(found) == N_RULES


def test_a_good_slot_is_approved(slot):
    assert codes(slot(), GOOD) == set()


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"household_id": "someone else"}, "wrong_record"),
        ({"enrolled": False}, "not_enrolled"),
        ({"opted_out": True}, "opted_out"),
        ({"medical": True}, "medical"),
        ({"available": False}, "not_available"),
        ({"route": None}, "no_route"),
        ({"reading_age_min": None}, "reading_old"),
        ({"reading_age_min": 31.0}, "reading_old"),
        ({"quality": None}, "quality_low"),
        ({"quality": 0.59}, "quality_low"),
        ({"soc_sigma": None}, "charge_uncertain"),
        ({"soc_sigma": 0.11}, "charge_uncertain"),
        ({"fault": True}, "fault"),
        ({"temp_c": None}, "temperature"),
        ({"temp_c": 46.0}, "temperature"),
        ({"on_outage": True}, "on_outage"),
        ({"minutes_since_outage": 239.0}, "recovering"),
        ({"outage_risk": None}, "outage_risk"),
        ({"outage_risk": 0.06}, "outage_risk"),
        ({"events_today": 1}, "daily_limit"),
        ({"events_7d": 3}, "weekly_limit"),
        ({"events_365d": 60}, "yearly_limit"),
        ({"consecutive_days": 2}, "consecutive_limit"),
        ({"soc": None}, "unknown_equipment"),
        ({"backed_profile_kw": None}, "unknown_equipment"),
        ({"inverter_kw": None}, "unknown_equipment"),
        ({"soc": 1.4}, "implausible"),
        ({"nominal_kwh": -1.0}, "implausible"),
        ({"soh": 0.55}, "health_low"),
        ({"circuit_rating_kw": 0.21}, "circuit_rating"),
        ({"inverter_kw": 0.21}, "inverter_rating"),
        ({"nominal_kwh": 0.8}, "discharge_rate"),
        ({"soc": 0.70}, "reserve"),
        ({"reserve_pref": 0.80}, "reserve"),
        ({"essential_kw": 0.45}, "reserve"),
        ({"efc_today": 0.30}, "daily_cycle"),
        # impossible values, most of them a wrong unit or sign (engineering review, finding 7)
        ({"reserve_pref": None}, "reserve_unknown"),
        ({"reserve_pref": math.nan}, "reserve_unknown"),
        ({"soc_sigma": -0.10}, "charge_uncertain"),
        ({"reading_age_min": -5.0}, "reading_old"),
        ({"quality": 90.0}, "quality_low"),
        ({"outage_risk": -0.1}, "outage_risk"),
        ({"nominal_kwh": 150.0}, "implausible"),
        ({"nominal_kwh": 1800.0}, "implausible"),
        ({"inverter_kw": 900.0}, "implausible"),
        ({"essential_kw": -0.1}, "implausible"),
        ({"backed_error": -0.2}, "implausible"),
        ({"efc_today": -0.4}, "implausible"),
        ({"events_7d": -1}, "implausible"),
        ({"backed_profile_kw": (0.2,) * 24}, "profile_shape"),
        ({"backed_profile_kw": (200.0,) * 96}, "profile_shape"),
        ({"chemistry": "unknown type"}, "check_failed"),
    ],
)
def test_each_rule_refuses(slot, changes, code):
    assert code in codes(slot(), replace(GOOD, **changes))


def test_a_home_that_switches_back_by_hand_needs_room_for_a_late_return(slot):
    tight = replace(GOOD, soc=0.90)
    assert codes(slot(), tight) == set()
    assert "reserve" in codes(slot(), replace(tight, route=Route.HOUSEHOLD))


def test_rules_about_the_request_itself(slot):
    assert codes(slot(kw=0.25), GOOD) == {"would_export"}
    assert "units" in codes(slot(planned_kwh=0.2 * 60), GOOD)
    assert "duration" in codes(slot(blocks=1), GOOD)
    assert "duration" in codes(slot(blocks=9), GOOD)
    assert "depth" in codes(slot(blocks=12), replace(GOOD, reserve_pref=0.3))
    assert "malformed" in codes(slot(start=94, blocks=4), GOOD)
    assert "malformed" in codes(slot(planned_kw=(math.nan,) * 4), GOOD)
    assert "malformed" in codes(slot(planned_kw=(-0.1,) * 4), GOOD)
    assert "approval_expired" in codes(slot(), GOOD, now_block=69)
    assert "starts_in_past" in codes(slot(), GOOD, now_block=90)
    assert "approval_too_long" in codes(slot(valid_until_block=80), GOOD)
    assert "emergency_stop" in codes(slot(), GOOD, estop=True)
    assert "already_running" in codes(slot(), GOOD, already_running=True)
    assert codes(slot(), None) == {"unknown_home"}


@pytest.mark.parametrize(
    "field",
    ["reading_age_min", "quality", "soc_sigma", "temp_c", "outage_risk", "soc", "soh", "nominal_kwh", "inverter_kw",
     "circuit_rating_kw", "essential_kw", "backed_error"],
)  # fmt: skip
def test_nan_is_a_refusal(slot, field):
    assert codes(slot(), replace(GOOD, **{field: math.nan}))


def test_the_same_home_cannot_be_approved_twice(slot):
    r = check_all([slot(), slot()], {GOOD.household_id: GOOD}, POLICY, now_block=64, estop=False)
    assert len(r.approved) == 1
    assert [v.code for v in r.refused[0][1].violations] == ["already_running"]


@settings(max_examples=400, deadline=None)
@given(
    chem=st.sampled_from(list(Chemistry)),
    nominal=st.floats(1.0, 3.0),
    soh=st.floats(0.55, 1.0),
    soc=st.floats(0.4, 1.0),
    sigma=st.floats(0.0, 0.12),
    load=st.floats(0.02, 0.6),
    essential=st.floats(0.02, 0.3),
    pref=st.floats(0.3, 0.8),
    inverter=st.floats(0.2, 1.2),
    circuit=st.floats(0.2, 2.0),
    route=st.sampled_from(list(Route)),
)
def test_selection_and_check_agree_although_they_share_no_code(
    chem, nominal, soh, soc, sigma, load, essential, pref, inverter, circuit, route
):
    """Whatever eligibility offers, the check accepts. One more quarter hour, or more power than the circuit, it need not."""
    r = replace(
        GOOD, chemistry=chem, nominal_kwh=nominal, soh=soh, soc=soc, soc_sigma=sigma, backed_profile_kw=(load,) * 96,
        essential_kw=essential, reserve_pref=pref, inverter_kw=inverter, circuit_rating_kw=circuit,
        route=route,
    )  # fmt: skip
    a = assess(r, 76, 8, POLICY)
    if not a.eligible or a.feasible is None:
        return
    n = a.feasible.minutes // 15
    good = Slot(r.household_id, 0, 76, n, (load,) * n, load * n / 4, 64, 68)
    assert codes(good, r) == set()
    assert "would_export" in codes(replace(good, planned_kw=(load * 1.5,) * n, planned_kwh=load * 1.5 * n / 4), r)


def test_a_broken_selection_cannot_get_past_the_check(home, slot):
    """If the planner ignored every limit and called everyone for the longest slot, the unsafe homes still drop out."""
    homes = {
        "ok": home(household_id="ok"),
        "low": home(household_id="low", soc=0.55),
        "big": home(household_id="big", backed_profile_kw=(0.5,) * 96),
        "out": home(household_id="out", opted_out=True),
        "old": home(household_id="old", reading_age_min=500.0),
    }
    greedy = [slot(kw=h.backed_profile_kw[0], household_id=k) for k, h in homes.items()]
    r = check_all(greedy, homes, POLICY, now_block=64, estop=False)
    assert [s.household_id for s in r.approved] == ["ok"]


def test_one_unreadable_record_leaves_out_one_home_and_not_the_plan():
    for change in ({"chemistry": "unknown type"}, {"backed_profile_kw": (0.2,) * 24}):
        x = assess(replace(GOOD, **change), 76, 6, POLICY)
        assert not x.eligible and [c.code for c in x.reasons] == ["record_invalid"]
