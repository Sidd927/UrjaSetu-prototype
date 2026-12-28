"""What a home can give: the corrected circuit limit, battery limits and eligibility."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from urjasetu.vpp.battery import backup_hours, cycles_at, drain_per_ac_kwh, feasibility, floor_soc, wear_inr
from urjasetu.vpp.config import CHEMISTRY, Chemistry, Route, SafetyPolicy, Sensing
from urjasetu.vpp.eligibility import assess

from .vpp_records import GOOD

POLICY = SafetyPolicy()
A, N = 76, 8


def limits(**changes):
    return feasibility(replace(GOOD, **changes), A, N, POLICY)


@pytest.mark.parametrize(
    ("changes", "kw", "binding"),
    [
        ({}, 0.20, "backed-up load"),
        ({"backed_profile_kw": (0.9,) * 96, "circuit_rating_kw": 0.1}, 0.1, "circuit rating"),
        ({"backed_profile_kw": (0.9,) * 96, "inverter_kw": 0.3}, 0.3, "inverter rating"),
        ({"backed_profile_kw": (0.9,) * 96}, 0.25 * 1.8 * 0.80, "battery discharge limit"),
    ],
)
def test_power_is_the_smallest_of_the_four_limits(changes, kw, binding):
    f = limits(**changes)
    assert f.power_kw == pytest.approx(kw)
    assert f.power_binding == binding


def test_a_home_cannot_give_its_whole_load():
    """The earlier pipeline used the home's whole average load, about 0.9 kW. Only the backed-up circuit can move."""
    whole_home_kw = 0.9
    f = limits()
    assert f.power_kw == pytest.approx(0.20)
    assert f.power_kw < whole_home_kw / 4
    assert f.energy_ac_kwh >= f.power_kw * f.minutes / 60 - 1e-9


def test_a_circuit_above_any_rating_is_refused_not_clipped():
    """An inverter moves the whole backed-up circuit or nothing, so 'give half of it' is not possible."""
    a = assess(replace(GOOD, backed_profile_kw=(0.45,) * 96), A, N, POLICY)
    assert not a.eligible
    assert "circuit_too_large" in [r.code for r in a.reasons]


def test_the_load_margin_is_counted():
    """0.33 kW is under the 0.36 kW battery limit, but 0.33 kW plus its 15% error is not."""
    assert not limits(backed_profile_kw=(0.33,) * 96).whole_circuit_fits
    assert limits(backed_profile_kw=(0.31,) * 96).whole_circuit_fits


@settings(max_examples=300, deadline=None)
@given(
    chem=st.sampled_from(list(Chemistry)),
    nominal=st.floats(1.0, 3.0),
    soh=st.floats(0.6, 1.0),
    soc=st.floats(0.0, 1.0),
    sigma=st.floats(0.0, 0.1),
    load=st.floats(0.01, 0.6),
    essential=st.floats(0.02, 0.2),
    pref=st.floats(0.3, 0.8),
    used=st.floats(0.0, 0.4),
)
def test_the_offered_time_never_takes_the_battery_below_its_reserve(
    chem, nominal, soh, soc, sigma, load, essential, pref, used
):
    r = replace(
        GOOD, chemistry=chem, nominal_kwh=nominal, soh=soh, soc=soc, soc_sigma=sigma, backed_profile_kw=(load,) * 96,
        essential_kw=essential, reserve_pref=pref, efc_today=used,
    )  # fmt: skip
    f = feasibility(r, A, N, POLICY)
    spec = CHEMISTRY[chem]
    usable = nominal * soh
    dc = f.load_high_kw * f.minutes / 60 * drain_per_ac_kwh(f.load_high_kw, nominal, spec)
    if f.minutes:
        assert f.soc_low - dc / usable >= f.floor_soc - 1e-9
    assert dc <= spec.max_event_depth * usable + 1e-9
    assert used + dc / usable <= POLICY.max_daily_efc + 1e-9
    assert f.minutes % 15 == 0 and f.minutes <= POLICY.max_event_minutes
    assert f.floor_soc >= max(POLICY.min_floor_soc, pref)


def test_the_floor_is_the_largest_of_policy_choice_and_backup_need():
    spec = CHEMISTRY[Chemistry.TUBULAR]
    light = replace(GOOD, backed_profile_kw=(0.05,) * 96, essential_kw=0.05)
    assert floor_soc(light, spec, POLICY, 76, 80) == pytest.approx(0.50)
    assert floor_soc(replace(light, reserve_pref=0.7), spec, POLICY, 76, 80) == pytest.approx(0.70)
    assert floor_soc(GOOD, spec, POLICY, 76, 80) > 0.55


def test_the_reserve_runs_the_whole_circuit_for_two_hours_at_its_highest_likely_load():
    """Not only the essentials: if the power fails as the event ends, the fans and lights that are on should stay on."""
    spec = CHEMISTRY[Chemistry.TUBULAR]
    floor = floor_soc(GOOD, spec, POLICY, 76, 80)
    whole = replace(GOOD, essential_kw=0.20 * 1.15)
    assert backup_hours(floor, whole) == pytest.approx(POLICY.min_backup_hours)


def test_the_reserve_looks_past_the_end_of_the_event():
    spec = CHEMISTRY[Chemistry.TUBULAR]
    later = [0.10] * 96
    later[82] = 0.30  # half an hour after the slot
    r = replace(GOOD, backed_profile_kw=tuple(later))
    assert floor_soc(r, spec, POLICY, 76, 80) > floor_soc(
        replace(GOOD, backed_profile_kw=(0.10,) * 96), spec, POLICY, 76, 80
    )


def test_serving_a_kwh_always_costs_the_battery_more_than_a_kwh():
    for spec in CHEMISTRY.values():
        for kw in (0.05, 0.2, 0.4):
            assert drain_per_ac_kwh(kw, 1.8, spec) >= 1 / spec.eta_discharge > 1


def test_wear_is_never_zero_and_a_deeper_discharge_costs_more():
    """Per discharge, not per kWh: the published tubular figures give the lowest cost per kWh near 50% depth."""
    for spec in CHEMISTRY.values():
        cost = [wear_inr(x, 1.8, 0.9, spec) for x in (0.1, 0.2, 0.5, 1.0, 1.5)]
        assert cost[0] > 0
        assert cost == sorted(cost)
        assert cycles_at(0.05, spec) == spec.cycle_life[0][1]  # never extrapolated upwards
        assert cycles_at(0.99, spec) == spec.cycle_life[-1][1]


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"enrolled": False}, "not_enrolled"),
        ({"opted_out": True}, "opted_out"),
        ({"medical": True}, "medical"),
        ({"available": False}, "not_available"),
        ({"sensing": Sensing.NONE, "soc": None, "soc_sigma": None}, "no_battery_reading"),
        ({"soc": None}, "charge_unknown"),
        ({"backed_profile_kw": None}, "circuit_unknown"),
        ({"backed_error": None}, "circuit_unknown"),
        ({"circuit_rating_kw": None}, "circuit_unknown"),
        ({"inverter_kw": None}, "inverter_unknown"),
        ({"nominal_kwh": None}, "battery_unknown"),
        ({"chemistry": None}, "battery_unknown"),
        ({"soh": None}, "health_unknown"),
        ({"essential_kw": None}, "essential_load_unknown"),
        ({"route": None}, "route_unknown"),
        ({"temp_c": None}, "temperature_unknown"),
        ({"reading_age_min": None}, "never_reported"),
        ({"outage_risk": None}, "outage_risk_unknown"),
        ({"fault": True}, "battery_fault"),
        ({"on_outage": True}, "on_outage"),
        ({"minutes_since_outage": 30.0}, "recovering"),
        ({"outage_risk": 0.2}, "outage_risk"),
        ({"reading_age_min": 90.0}, "reading_old"),
        ({"quality": 0.3}, "quality_low"),
        ({"soc_sigma": 0.2}, "charge_uncertain"),
        ({"soh": 0.5}, "health_low"),
        ({"temp_c": 50.0}, "temperature"),
        ({"events_today": 1}, "daily_limit"),
        ({"events_7d": 3}, "weekly_limit"),
        ({"consecutive_days": 2}, "consecutive_limit"),
        ({"events_365d": 60}, "yearly_limit"),
        ({"soc": 0.55}, "too_little_spare"),
        ({"backed_profile_kw": (0.0,) * 96}, "no_load"),
    ],
)
def test_every_reason_to_leave_a_home_out(changes, code):
    a = assess(replace(GOOD, **changes), A, N, POLICY)
    assert not a.eligible
    assert code in [r.code for r in a.reasons]
    assert all(r.text and not r.text.endswith(".") for r in a.reasons)


def test_a_good_home_is_eligible_with_no_reasons():
    a = assess(GOOD, A, N, POLICY)
    assert a.eligible and not a.reasons and a.feasible is not None and a.feasible.minutes >= POLICY.min_event_minutes


def test_a_home_that_switches_back_by_hand_keeps_an_extra_hour():
    """People are sometimes late. The slot is shorter so that an hour's delay still leaves the reserve untouched."""
    small = {"backed_profile_kw": (0.20,) * 96, "soc": 0.98}
    timed, by_hand = limits(**small, route=Route.PLUG), limits(**small, route=Route.HOUSEHOLD)
    assert by_hand.minutes < timed.minutes
    spec = CHEMISTRY[Chemistry.TUBULAR]
    hours = (by_hand.minutes + POLICY.late_return_minutes) / 60
    dc = by_hand.load_high_kw * hours * drain_per_ac_kwh(by_hand.load_high_kw, 1.8, spec)
    assert by_hand.soc_low - dc / (1.8 * 0.9) >= by_hand.floor_soc - 1e-9


def test_every_battery_figure_says_where_it_comes_from():
    for spec in CHEMISTRY.values():
        for key in ("max_event_depth", "cutoff_soc", "eta_discharge", "eta_charge", "cycle_life"):
            text = spec.basis[key]
            assert text.startswith(("ASSUMED", "DERIVED", "SOURCED", "S-")), text
        assert math.isclose(spec.round_trip, spec.eta_discharge * spec.eta_charge)
