"""Scenario-level integration tests: faults, e-stop, zero eligibility, determinism, ledger reconciliation."""

from __future__ import annotations

import numpy as np

from conftest import small_cfg
from urjasetu.lab.engine import simulate
from urjasetu.lab.forecast import run_forecast
from urjasetu.lab.ledger import build_ledger
from urjasetu.lab.runner import run_scenario
from urjasetu.lab.synth import make_world


def _pair(cfg):  # type: ignore[no-untyped-def]
    w = make_world(cfg)
    f = run_forecast(cfg, w)
    return w, simulate(cfg, w, f, "baseline"), simulate(cfg, w, f, "urjasetu")


def _first_event_day(urja) -> int:  # type: ignore[no-untyped-def]
    return next(p.day for p in urja.plans if p.selected)


def test_no_eligible_households_is_valid_zero_result() -> None:
    cfg = small_cfg(fleet={"participation_rate": 0.0})
    w, b, u = _pair(cfg)
    led = build_ledger(cfg, w, b, u)
    assert u.outcomes == []
    assert led["flexibility"]["delivered_kwh"] == 0.0
    assert led["avoided"]["unserved_kwh"] == 0.0
    assert np.array_equal(b.dt_load_kw, u.dt_load_kw), "no participants => identical to baseline"


def test_dispatch_disabled_equals_baseline() -> None:
    cfg = small_cfg(dispatch={"enabled": False})
    _, b, u = _pair(cfg)
    assert np.array_equal(b.dt_load_kw, u.dt_load_kw) and not u.outcomes


def test_emergency_stop_blocks_subsequent_dispatch(world, runs) -> None:  # type: ignore[no-untyped-def]
    _, urja = runs
    day = _first_event_day(urja)
    first = min(o["start_t"] for o in urja.outcomes if o["day"] == day)
    cfg = small_cfg(faults={"estop_day": day, "estop_block": (first % 96) + 1})
    _, _, u = _pair(cfg)
    assert u.estop_time is not None
    assert all(o["start_t"] <= u.estop_time for o in u.outcomes), "an event started after the e-stop"
    assert all(p.status == "BLOCKED_ESTOP" for p in u.plans if p.day > day)
    ended = [o for o in u.outcomes if o["end_reason"] == "ESTOP"]
    assert ended and all(o["actual_end_t"] <= u.estop_time for o in ended)
    assert any(a["type"] == "ESTOP" for a in u.audit)


def test_emergency_stop_recovery_is_defined(world, runs) -> None:  # type: ignore[no-untyped-def]
    """Recovery after an e-stop: every input reconnects at once (no battery keeps substituting for mains, no
    post-restoration hold), batteries recharge, and the stop latches for the rest of the run; re-arming is a
    deliberate new run, never automatic."""
    _, urja = runs
    day = _first_event_day(urja)
    first = min(o["start_t"] for o in urja.outcomes if o["day"] == day)
    cfg = small_cfg(faults={"estop_day": day, "estop_block": (first % 96) + 1})
    _, _, u = _pair(cfg)
    t0 = u.estop_time
    assert t0 is not None
    assert float(u.dt_delivered_kwh[t0 + 1:].sum()) == 0.0, "a battery kept serving load after the e-stop"
    assert float(u.dt_hold_delivered_kwh[t0 + 1:].sum()) == 0.0, "a restoration hold continued after the e-stop"
    # Every stopped home recharges in each block its transformer stays energised (it may still carry its own backup
    # through a later cut, which is the battery's normal job, not a dispatch).
    ended = [o for o in u.outcomes if o["end_reason"] == "ESTOP"]
    checked = 0
    for o in ended:
        for t in range(t0 + 1, min(t0 + 16, u.soc.shape[0])):
            if u.dt_cause[t, o["dt"]] == 0 and u.dt_cause[t - 1, o["dt"]] == 0:
                assert u.soc[t, o["h"]] >= u.soc[t - 1, o["h"]] - 1e-6, (o["h"], t, "battery discharged on mains after the e-stop")
                checked += 1
    assert checked, "fixture: no energised block after the e-stop to check"
    assert not any(p.status == "EVENT" for p in u.plans if p.day > day), "dispatch re-armed by itself"


def test_comms_outage_commands_not_delivered_and_not_counted(runs) -> None:  # type: ignore[no-untyped-def]
    _, urja = runs
    day = _first_event_day(urja)
    cfg = small_cfg(faults={"comms_outage_day": day, "comms_outage_start_block": 66, "comms_outage_blocks": 30})
    _, _, u = _pair(cfg)
    same_day = [o for o in u.outcomes if o["day"] == day]
    assert same_day and all(o["end_reason"] == "COMMAND_NOT_DELIVERED" and o["delivered_kwh"] == 0 for o in same_day)


def test_outage_during_decision_cancels_prestart() -> None:
    """Regression: an outage that starts at the decision block must not lead to dispatch of drained batteries."""
    cfg0 = small_cfg()
    _, _, u0 = _pair(cfg0)
    day = _first_event_day(u0)
    cfg = small_cfg(faults={"forced_outages": [[0, day, 64, 10], [1, day, 64, 10]]})
    _, _, u = _pair(cfg)
    for o in u.outcomes:
        if o["day"] == day:
            assert o["end_reason"] in ("CANCELLED_PRESTART", "OUTAGE_AT_START", "COMMAND_NOT_DELIVERED", "NO_RESPONSE",
                                       "DEVICE_FAILED"), o
    assert u.home["reserve_breaches"].sum() == 0


def test_low_soc_bias_is_caught_by_telemetry_and_reserve(runs) -> None:  # type: ignore[no-untyped-def]
    cfg = small_cfg(faults={"soc_estimate_bias": 0.15}, fleet={"soh_mean": 0.65})
    _, _, u = _pair(cfg)
    # Planner is over-optimistic; device-local reserve termination (EP-3/EP-4) still acts.
    assert u.home["event_caused_unserved_kwh"].sum() < 1.0


def test_run_is_deterministic_and_seed_sensitive(cfg) -> None:  # type: ignore[no-untyped-def]
    a, b = run_scenario(cfg), run_scenario(cfg)
    assert a["meta"]["result_hash"] == b["meta"]["result_hash"]
    assert a["meta"]["run_id"] == b["meta"]["run_id"]
    c = run_scenario(cfg.model_copy(update={"seed": cfg.seed + 1}))
    assert c["meta"]["result_hash"] != a["meta"]["result_hash"]


def test_ledger_reconciliation(bundle) -> None:  # type: ignore[no-untyped-def]
    led = bundle["ledger"]
    f = led["flexibility"]
    assert abs(f["delivered_kwh"] - sum(o["delivered_kwh"] for o in bundle["outcomes"])) < 1e-2
    assert f["delivered_kwh"] <= f["requested_kwh"] + 1e-6 or f["requested_kwh"] == 0
    # The bundle publishes every ledger figure rounded to 3 decimals on its own (runner._r): "avoided" is the rounded
    # exact difference, so it can differ from the difference of the two rounded figures by one unit in the last place
    # (Stage 5M: the canonical-v2 small fixture is the first to hit it; the identity itself is exact before rounding).
    for k in led["avoided"]:
        assert abs(led["avoided"][k] - (led["baseline"][k] - led["urjasetu"][k])) <= 1e-3 + 1e-9
    total_avoided = sum(g["unserved_avoided_kwh"] for g in led["by_group"].values())
    assert abs(total_avoided - led["avoided"]["unserved_kwh"]) < 0.05  # non-residential load accounts for the rest
    assert f["recharge_energy_required_kwh"] >= f["delivered_kwh"]


def test_bundle_is_honest(bundle) -> None:  # type: ignore[no-untyped-def]
    assert bundle["summary"]["mode"] == "SIMULATION"
    assert bundle["meta"]["provenance"]["data"] == "SYNTHETIC"
    assert bundle["audit"]["verified"] is True
    assert bundle["limitations"]
    for m in (bundle["messages_sample"] or {}).get("messages", []):
        assert m["mock"] is True
