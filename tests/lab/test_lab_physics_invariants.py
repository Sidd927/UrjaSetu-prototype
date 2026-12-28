"""Physical and accounting invariants of the engine (NFR-NUM-01, FR-FLT-02, FR-IMP-01/03)."""

from __future__ import annotations

import numpy as np

from urjasetu.lab.config import DT_H


def test_soc_bounds_and_cutoff(world, runs) -> None:  # type: ignore[no-untyped-def]
    p = world.pop
    for r in runs:
        soc = r.soc[:, p.has_inverter]
        assert soc.min() >= p.cutoff_frac[p.has_inverter].min() - 1e-6, "battery below inverter cut-off"
        assert soc.max() <= 1.0 + 1e-6
        assert np.all(r.soc[:, ~p.has_inverter] == 0)


def test_battery_energy_balance(runs) -> None:  # type: ignore[no-untyped-def]
    for r in runs:
        a = r.home
        resid = (a["e_end_kwh"] - a["e_start_kwh"]) - (a["stored_kwh"] - a["discharge_dc_kwh"])
        assert np.abs(resid).max() < 1e-9


def test_demand_balance_served_plus_unserved(runs) -> None:  # type: ignore[no-untyped-def]
    for r in runs:
        a = r.home
        resid = a["demand_kwh"] - (a["served_grid_kwh"] + a["served_batt_kwh"] + a["unserved_kwh"])
        assert np.abs(resid).max() < 1e-9
        assert np.all(a["critical_unserved_kwh"] <= a["unserved_kwh"] + 1e-9)


def test_no_export_and_zero_load_when_deenergised(runs) -> None:  # type: ignore[no-untyped-def]
    for r in runs:
        assert r.home["import_kwh"].min() >= 0
        assert r.dt_load_kw.min() >= 0, "a home UPS never exports"
        assert np.all(r.dt_load_kw[r.dt_cause != 0] == 0)


def test_import_equals_served_plus_charging(runs) -> None:  # type: ignore[no-untyped-def]
    for r in runs:
        a = r.home
        assert np.allclose(a["import_kwh"], a["served_grid_kwh"] + a["charge_ac_kwh"] + a["float_kwh"], atol=1e-9)


def test_delivered_reconciles_three_ways(runs) -> None:  # type: ignore[no-untyped-def]
    _, u = runs
    per_outcome = sum(o["delivered_kwh"] for o in u.outcomes)
    assert abs(per_outcome - u.home["delivered_kwh"].sum()) < 1e-3
    assert abs(u.dt_delivered_kwh.sum() - u.home["delivered_kwh"].sum()) < 1e-9


def test_baseline_has_no_events_and_rebound_follows_events(runs) -> None:  # type: ignore[no-untyped-def]
    b, u = runs
    assert not b.outcomes and b.home["delivered_kwh"].sum() == 0
    # Per event, the battery gives up more DC energy than the AC energy it displaced (inverter losses), so
    # the recharge that follows always exceeds what was delivered (FR-IMP-03). Note: total feeder charging
    # can still FALL with UrjaSetu if fewer trips mean fewer outage-driven discharges.
    for o in u.outcomes:
        assert o["discharge_dc_kwh"] >= o["delivered_kwh"] - 1e-9


def test_failed_devices_never_counted_as_delivered(runs) -> None:  # type: ignore[no-untyped-def]
    _, u = runs
    for o in u.outcomes:
        if o["end_reason"] in ("COMMAND_NOT_DELIVERED", "NO_RESPONSE", "DEVICE_FAILED", "OUTAGE_AT_START",
                               "CANCELLED_PRESTART"):
            assert o["delivered_kwh"] == 0.0, o


def test_every_dispatched_home_was_selected_that_day(runs) -> None:  # type: ignore[no-untyped-def]
    _, u = runs
    selected = {(p.day, hp.h) for p in u.plans for hp in p.selected}
    for o in u.outcomes:
        assert (o["day"], o["h"]) in selected


def test_one_event_per_home_per_day(runs) -> None:  # type: ignore[no-untyped-def]
    _, u = runs
    seen = [(o["day"], o["h"]) for o in u.outcomes]
    assert len(seen) == len(set(seen))


def test_event_duration_within_policy(cfg, runs) -> None:  # type: ignore[no-untyped-def]
    _, u = runs
    for o in u.outcomes:
        assert (o["planned_end_t"] - o["start_t"]) * DT_H <= cfg.safety.max_event_hours + 1e-9


def test_no_reserve_breach_in_default_conditions(runs) -> None:  # type: ignore[no-untyped-def]
    _, u = runs
    assert u.home["reserve_breaches"].sum() == 0
