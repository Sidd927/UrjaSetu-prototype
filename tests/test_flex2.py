"""flex v2 (advisory-first, protocol-v2): causal funnel, regimes, negative controls, accounting, economics v1.1, API.

All tests use SYNTHETIC worlds over short seasons; nothing here contacts a household, gateway, OEM or utility.
"""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from urjasetu.flex.world import make_world
from urjasetu.flex2.advice import render_message, unsafe_phrases
from urjasetu.flex2.config import ARMS2, AdvisoryConfig, Flex2Scenario, scenario2_with
from urjasetu.flex2.engine import CAUSE_SHED, simulate2
from urjasetu.flex2.events import plan_events
from urjasetu.flex2.experiment import (
    CALIBRATION_SEEDS,
    CALIBRATION_VALIDATION_SEEDS,
    DEV_SEEDS,
    HOLDOUT_S0,
    check_seeds,
    run_seed2,
)
from urjasetu.flex2.household import CH_NONE, FRIDGE_KW_BY_SEGMENT, make_behaviour, run_funnel
from urjasetu.flex2.metrics import paired_metrics2
from urjasetu.flex2.regimes import DCL_SLOTS, scheduled_shedding
from urjasetu.flex2.scenarios import CANONICAL2, all_names2, named2

SEED = DEV_SEEDS[0]
FLEX2 = Path(__file__).resolve().parents[1] / "src" / "urjasetu" / "flex2"


def short(base: Flex2Scenario | None = None, **over: Any) -> Flex2Scenario:
    """8-day season with a low system trigger so that advice is actually issued."""
    sc = scenario2_with(base or CANONICAL2, {"season_days": 8, "history_days": 7,
                                             "advisory": {"system_trigger_ratio": 1.0}})
    return scenario2_with(sc, over) if over else sc


def setup(sc: Flex2Scenario, seed: int = SEED) -> tuple[Any, ...]:
    sc = sc.with_seed(seed)
    world = make_world(sc.v1_view())
    beh = make_behaviour(sc, world.fleet, world.season_days)
    plan = plan_events(sc, world)
    sched = scheduled_shedding(sc.regime.mode, world.ctx, world.fault, sc.feeder.n_transformers, sc.regime.dcl_group)
    return sc, world, beh, plan, sched


def run_arm(sc: Flex2Scenario, world: Any, beh: Any, plan: Any, sched: Any, arm: str) -> tuple[Any, Any]:
    f = run_funnel(sc, world.fleet, beh, plan, arm)
    return f, simulate2(sc, world, beh, plan, f, sched, arm)


@pytest.fixture(scope="module")
def canon_seed() -> dict[str, Any]:
    return run_seed2(short().model_dump(mode="json"), SEED, ARMS2)


# ----------------------------------------------------------------------------------------------- frozen v1 / identity

def test_v1_engine_untouched() -> None:
    from urjasetu.flex.experiment import code_fingerprint
    assert code_fingerprint() == "1a7692718da31eec"


def test_fridge_constant_matches_v1_world() -> None:
    from urjasetu.flex.world import _FRIDGE_KW
    assert np.array_equal(FRIDGE_KW_BY_SEGMENT, _FRIDGE_KW)


def test_determinism(canon_seed: dict[str, Any]) -> None:
    again = run_seed2(short().model_dump(mode="json"), SEED, ARMS2)
    assert json.dumps(again, sort_keys=True, default=float) == json.dumps(canon_seed, sort_keys=True, default=float)


# ----------------------------------------------------------------------------------------------- negative controls

def test_forecast_only_is_identical_to_baseline(canon_seed: dict[str, Any]) -> None:
    assert canon_seed["paired"]["forecast_only"]["identical_to_baseline"]
    assert canon_seed["arms"]["forecast_only"]["funnel"]["sent"] == 0


def test_advice_was_issued_in_test_world(canon_seed: dict[str, Any]) -> None:
    assert canon_seed["arms"]["curtail"]["advice_days"] > 0
    assert canon_seed["arms"]["curtail"]["funnel"]["curtail_act"] > 0


@pytest.mark.parametrize("mode", ["fixed_roster", "dcl_slots"])
def test_fixed_schedules_identical_in_every_arm(mode: str) -> None:
    sc, world, beh, plan, sched = setup(short(regime={"mode": mode}))
    _, base = run_arm(sc, world, beh, plan, sched, "baseline")
    for arm in ("curtail", "backup", "combined", "coordinated"):
        _, r = run_arm(sc, world, beh, plan, sched, arm)
        assert np.array_equal(r.dt_sched_off, base.dt_sched_off)
        # every scheduled, fault-free block is off mains in every arm
        assert not (r.dt_mains & r.dt_sched_off).any()


def test_advisory_cannot_change_fixed_interruptions_without_constraint() -> None:
    sc, world, beh, plan, sched = setup(short(feeder={"transformer_rating_kva": 160.0}))
    _, base = run_arm(sc, world, beh, plan, sched, "baseline")
    assert len(base.trips) == 0
    for arm in ("curtail", "combined"):
        f, r = run_arm(sc, world, beh, plan, sched, arm)
        assert f.curtail_act.any()
        assert np.array_equal(r.dt_mains, base.dt_mains)
        assert np.array_equal(r.dt_cause, base.dt_cause)
        pm = paired_metrics2(sc, world, plan, f, base, r)
        assert pm["attribution"]["benefit_grid_allocation_h"] == 0.0
        assert pm["attribution"]["benefit_grid_physical_h"] == 0.0


def test_no_event_control_has_no_effect() -> None:
    sc = named2("V3_no_event_control")
    res = run_seed2(scenario2_with(sc, {"season_days": 8, "history_days": 7}).model_dump(mode="json"), SEED, ARMS2)
    assert res["arms"]["baseline"]["advice_days"] == 0
    for arm in ("curtail", "backup", "combined"):
        p = res["paired"][arm]
        assert p["effect_k"] == 0 and p["effect_all_k"] == 0 and p["benefit_k"] == 0
        assert res["arms"][arm]["funnel"]["sent"] == 0
    assert res["arms"]["baseline"]["clhi_all_k"] == 0


def test_no_outage_means_battery_state_unchanged_by_curtailment() -> None:
    sc, world, beh, plan, sched = setup(short(regime={"mode": "none"}, feeder={"fault_rate_per_dt_day": 0.0,
                                                                                "transformer_rating_kva": 160.0}))
    _, base = run_arm(sc, world, beh, plan, sched, "baseline")
    f, r = run_arm(sc, world, beh, plan, sched, "curtail")
    assert f.curtail_act.any() and base.dt_mains.all()
    assert np.array_equal(r.soc, base.soc)
    assert np.array_equal(r.discharged_kwh, base.discharged_kwh)


# ----------------------------------------------------------------------------------------------- causal funnel

def test_funnel_is_a_causal_chain() -> None:
    sc, world, beh, plan, _ = setup(short())
    fl = world.fleet
    f = run_funnel(sc, fl, beh, plan, "combined")
    has_channel = (beh.channel != CH_NONE)[None, :]
    assert not (f.sent & ~f.requested).any() and not (f.sent & ~has_channel).any()
    assert not (f.delivered & ~f.sent).any()
    assert not (f.understood & ~f.delivered).any()
    assert not (f.engaged & ~f.understood).any()
    assert not (f.curtail_act & ~f.engaged).any()
    assert not (f.backup_act & ~f.engaged).any()
    assert not (f.backup_act & ~fl.has_inverter[None, :]).any()
    assert not (f.backup_act & beh.habit_cf[None, :]).any()


def test_no_delivery_means_no_action_and_baseline_outcomes() -> None:
    sc, world, beh, plan, sched = setup(short(advisory={"p_sms_delivered": 0.0, "p_ivr_answered": 0.0,
                                                        "system_trigger_ratio": 1.0}))
    _, base = run_arm(sc, world, beh, plan, sched, "baseline")
    for arm in ("curtail", "backup", "combined"):
        f, r = run_arm(sc, world, beh, plan, sched, arm)
        assert f.sent.any() and not f.delivered.any() and not f.engaged.any()
        assert r.curtailed_kwh.sum() == 0.0
        assert np.array_equal(r.crit_flag, base.crit_flag) and np.array_equal(r.soc, base.soc)


def test_zero_compliance_cuts_nothing_and_compliance_nests() -> None:
    acts = {}
    for c in (0.0, 0.3, 0.5, 1.0):
        sc, world, beh, plan, sched = setup(short(advisory={"compliance": c, "system_trigger_ratio": 1.0}))
        f, r = run_arm(sc, world, beh, plan, sched, "curtail")
        acts[c] = f.curtail_act
        if c == 0.0:
            assert not f.curtail_act.any() and r.curtailed_kwh.sum() == 0.0
    # with identical message history (no opt-out difference at day 0) the acting homes nest on the first day
    d0 = int(np.flatnonzero(acts[1.0].any(axis=1))[0])
    assert not (acts[0.3][d0] & ~acts[0.5][d0]).any() and not (acts[0.5][d0] & ~acts[1.0][d0]).any()


def test_medical_homes_are_never_asked_to_curtail() -> None:
    sc, world, beh, plan, _ = setup(short(fleet={"medical_share": 0.3}))
    fl = world.fleet
    for arm in ("curtail", "combined"):
        f = run_funnel(sc, fl, beh, plan, arm)
        assert f.medical_curtail_requests == 0
        assert not (f.curtail_act & fl.medical[None, :]).any()
    fa = run_funnel(sc, fl, beh, plan, "curtail")
    assert not (fa.sent & fl.medical[None, :]).any()
    fc = run_funnel(sc, fl, beh, plan, "combined")
    assert (fc.sent & fl.medical[None, :]).any()  # they still get backup guidance
    assert "reduce" not in render_message("combined", 72, 88, medical=True)


def test_frequency_caps_and_opt_out() -> None:
    sc, world, beh, plan, _ = setup(short(advisory={"cap_per_week": 1, "optout_base": 0.3,
                                                    "system_trigger_ratio": 0.5}, season_days=12))
    f = run_funnel(sc, world.fleet, beh, plan, "curtail")
    S = f.sent.shape[0]
    for d in range(S):
        assert (f.sent[max(0, d - 6):d + 1].sum(axis=0) <= 1).all()
    opted_day = np.where(f.optout_new.any(axis=0), np.argmax(f.optout_new, axis=0), S)
    for h in np.flatnonzero(f.optout_new.any(axis=0)):
        assert not f.sent[opted_day[h] + 1:, h].any()


def test_gateway_outage_sends_nothing() -> None:
    sc, world, beh, plan, _ = setup(short(advisory={"gateway_outage_days": tuple(range(8)),
                                                    "system_trigger_ratio": 1.0}))
    f = run_funnel(sc, world.fleet, beh, plan, "combined")
    assert f.requested.any() and not f.sent.any() and f.gateway_down.any()


def test_backup_guidance_needs_the_message() -> None:
    sc, world, beh, plan, sched = setup(short(regime={"mode": "dcl_slots"}))
    _, base = run_arm(sc, world, beh, plan, sched, "baseline")
    f, r = run_arm(sc, world, beh, plan, sched, "backup")
    assert r.curtailed_kwh.sum() == 0.0
    assert (base.cf_blocks_outage[~beh.habit_cf] == 0).all()  # baseline: only the labelled habit
    acted = f.backup_act.any(axis=0)
    assert (r.cf_blocks_outage[~acted & ~beh.habit_cf] == 0).all()
    assert r.discharged_kwh.sum() <= base.discharged_kwh.sum() + 1e-9


# ----------------------------------------------------------------------------------------------- accounting

def test_invariants_hold_for_every_arm(canon_seed: dict[str, Any]) -> None:
    for arm, inv in canon_seed["invariants"].items():
        assert inv["ok"], (arm, inv)


def test_curtailment_never_touches_critical_or_refrigeration_load() -> None:
    sc, world, beh, plan, sched = setup(short(advisory={"compliance": 1.0, "action_fraction_min": 1.0,
                                                        "action_fraction_max": 1.0, "system_trigger_ratio": 1.0}))
    fl = world.fleet
    _, r = run_arm(sc, world, beh, plan, sched, "curtail")
    P = world.total_kw.transpose(0, 2, 1).reshape(-1, fl.n)
    curtailable = np.maximum(P - np.minimum(fl.critical_kw, P) - FRIDGE_KW_BY_SEGMENT[fl.segment], 0.0).sum(axis=1)
    assert (r.curtailed_kw <= curtailable + 1e-9).all() and r.curtailed_kw.sum() > 0


def test_curtailment_is_not_reported_as_shifting(canon_seed: dict[str, Any]) -> None:
    for arm in ("curtail", "combined"):
        am, inv = canon_seed["arms"][arm], canon_seed["invariants"][arm]
        assert am["shifted_kwh"] == 0.0 and am["curtailed_kwh"] > 0
        assert inv["rebound_before_first_curtailment_kwh"] == 0.0
        assert am["rebound_kwh"] <= 0.30 * am["curtailed_kwh"] + 1e-9


def test_rebound_queue_can_be_switched_off() -> None:
    sc, world, beh, plan, sched = setup(short(advisory={"rebound_share": 0.0, "system_trigger_ratio": 1.0}))
    _, r = run_arm(sc, world, beh, plan, sched, "curtail")
    assert r.rebound_kwh.sum() == 0.0 and r.curtailed_kwh.sum() > 0


def test_kpi_sign_and_attribution_close() -> None:
    sc, world, beh, plan, sched = setup(short(regime={"mode": "dcl_slots"}))
    f, base = run_arm(sc, world, beh, plan, sched, "baseline")
    W = world.ctx.gap_window.reshape(-1)
    cf = base.crit_flag.copy()
    t, h = np.argwhere(cf & W[:, None])[0]
    cf[t, h] = False  # one fewer interrupted block: improvement must be +0.25 h
    better = dataclasses.replace(base, arm="curtail", crit_flag=cf)
    pm = paired_metrics2(sc, world, plan, f, base, better)
    assert pm["effect"] == pytest.approx(0.25) and pm["benefit_k"] > 0 and pm["gross_harm_k"] == 0
    assert pm["households_helped"] == 1 and pm["households_harmed"] == 0
    assert pm["households_helped"] + pm["households_harmed"] + pm["households_unchanged"] == world.fleet.n


def test_quota_mode_only_changes_allocation() -> None:
    over: dict[str, Any] = {"advisory": {"compliance": 1.0, "action_fraction_min": 0.5, "action_fraction_max": 0.5,
                                         "system_trigger_ratio": 1.0}, "feeder": {"transformer_rating_kva": 160.0}}
    sc, world, beh, plan, sched = setup(short(regime={"mode": "quota_credit"}, **over))
    _, base = run_arm(sc, world, beh, plan, sched, "baseline")
    f, r = run_arm(sc, world, beh, plan, sched, "curtail")
    pm = paired_metrics2(sc, world, plan, f, base, r)
    assert len(base.trips) == 0 and len(r.trips) == 0
    assert pm["attribution"]["benefit_grid_physical_h"] == 0.0 and pm["attribution"]["benefit_battery_h"] == 0.0
    assert pm["attribution_closes"]
    assert int((r.dt_cause == CAUSE_SHED).sum()) <= int((base.dt_cause == CAUSE_SHED).sum())


def test_charge_control_only_in_gated_comparator(canon_seed: dict[str, Any]) -> None:
    for arm in ("baseline", "forecast_only", "curtail", "backup", "combined"):
        assert canon_seed["arms"][arm]["charge_control_commands"] == 0


# ----------------------------------------------------------------------------------------------- safety / data

def test_advice_text_is_safe_and_voluntary() -> None:
    for arm in ("curtail", "backup", "combined"):
        for med in (False, True):
            msg = render_message(arm, 72, 88, medical=med)
            if arm == "curtail" and med:
                assert msg == ""  # medical-exempt homes get no curtailment request at all
                continue
            assert unsafe_phrases(msg) == [] and "STOP" in msg and "advice only" in msg and "voluntary" in msg
            assert ("reduce non-essential" in msg) == (arm != "backup" and not med)
    assert render_message("baseline", 72, 88) == "" and render_message("coordinated", 72, 88) == ""
    assert render_message("forecast_only", 72, 88) == ""
    assert unsafe_phrases("Please switch off the fridge and bypass the inverter") != []


def test_missing_forecast_fails_safe() -> None:
    sc, world, *_ = setup(short())
    fcm = world.ctx.fc_margin.copy()
    fcm[:, :] = np.nan
    plan = plan_events(sc, world, fc_margin=fcm)
    assert plan.data_invalid.all() and not plan.sys_event.any()


def test_no_network_or_live_messaging_code() -> None:
    banned = re.compile(r"^\s*(import|from)\s+(requests|httpx|urllib\.request|socket|smtplib|aiohttp|twilio|exotel)\b",
                        re.M)
    for p in FLEX2.glob("*.py"):
        assert not banned.search(p.read_text()), p.name


def test_dcl_slots_follow_circular_56() -> None:
    hours = {g: sum(e - s for s, e in DCL_SLOTS[g]["A"]) / 4 for g in DCL_SLOTS}
    assert hours == {"G1": 4.25, "G2": 4.5, "G3": 5.0}
    for g in DCL_SLOTS:
        assert sum(e - s for s, e in DCL_SLOTS[g]["B"]) == sum(e - s for s, e in DCL_SLOTS[g]["A"])


# ----------------------------------------------------------------------------------------------- seeds / calibration

def test_seed_registry() -> None:
    ranges = [set(CALIBRATION_SEEDS), set(CALIBRATION_VALIDATION_SEEDS), set(DEV_SEEDS), set(HOLDOUT_S0)]
    for i, a in enumerate(ranges):
        for b in ranges[i + 1:]:
            assert not a & b
    for bad in (910001, 910025, 920001, 20261125):
        with pytest.raises(ValueError):
            check_seeds([bad], "interactive")
    with pytest.raises(ValueError):
        check_seeds([HOLDOUT_S0[0]], "dev")
    with pytest.raises(ValueError):
        check_seeds([HOLDOUT_S0[0]], "interactive")
    assert check_seeds([DEV_SEEDS[0]], "interactive") == [DEV_SEEDS[0]]


def test_calibration_is_deterministic_and_committed() -> None:
    from urjasetu.flex2.calibration import calibrate, trigger_for_budget
    from urjasetu.flex2.config import V2_CONTEXT
    from urjasetu.flex2.context_v2 import CONTEXT_V2_PARAMS
    rep = calibrate(CALIBRATION_SEEDS, CALIBRATION_VALIDATION_SEEDS)
    assert rep["selected_params"] == CONTEXT_V2_PARAMS
    assert rep["selected_objective"] <= rep["start_objective"]
    assert trigger_for_budget(V2_CONTEXT, CALIBRATION_SEEDS, 8.0)["selected_ratio"] == \
        AdvisoryConfig().system_trigger_ratio


def test_scenario_suite_is_complete() -> None:
    names = all_names2()
    assert len([n for n in names if n.startswith("V")]) >= 24
    for c in ("0.00", "0.10", "0.20", "0.30", "0.50", "0.70", "1.00"):
        assert f"comp_{c}" in names
    for n in names:
        named2(n)


# ----------------------------------------------------------------------------------------------- economics v1.1

def test_oem_fee_only_for_device_enrolled_homes() -> None:
    from urjasetu.flex2.economics import evaluate11, population_counts
    sms_only = population_counts("combined", homes_messaged=300, homes_device_enrolled=36, device_control_users=0,
                                 sms_sent=1000, ivr_sent=200, delivered=1100)
    e = evaluate11("combined", sms_only, 100.0, 30.0, 2.0, 0.0, 8)
    assert e["programme_costs"]["oem_fee"] == 0.0 and sms_only["device_enrolled_homes"] == 0
    dev = population_counts("coordinated", homes_messaged=0, homes_device_enrolled=36, device_control_users=30,
                            sms_sent=0, ivr_sent=0, delivered=0)
    e2 = evaluate11("coordinated", dev, 0.0, 0.0, 0.0, 0.0, 8)
    assert e2["programme_costs"]["oem_fee"] == pytest.approx(36 * 60.0)
    assert e2["programme_costs"]["messaging"] == 0.0


def test_legacy_v1_economics_bug_is_preserved_and_documented() -> None:
    import inspect

    from urjasetu.flex import economics as v1
    assert 'device_arm = arm != "advisory"' in inspect.getsource(v1.evaluate)


def test_no_double_counting_in_economics() -> None:
    from urjasetu.flex2.economics import evaluate11, population_counts
    c = population_counts("curtail", 300, 36, 0, 1000, 200, 1100)
    e = evaluate11("curtail", c, 100.0, 30.0, 2.0, 1.5, 8)
    assert e["household"]["bill_saving"] == pytest.approx(-e["discom"]["lost_retail_revenue"])
    assert e["societal_net"] == pytest.approx(e["societal"]["resource_cost_saving"] + e["societal"]["reliability_voll"]
                                              - e["programme_cost_total"])


# ----------------------------------------------------------------------------------------------- API

def test_api_defaults_to_advisory_and_refuses_reserved_seeds() -> None:
    from fastapi.testclient import TestClient

    from urjasetu.flex2.api import app
    c = TestClient(app)
    m = c.get("/meta").json()
    assert m["default_arm"] == "curtail" and m["default_regime"] == "fixed_roster"
    assert "Research only" in m["arm_labels"]["coordinated"] and "H2 failed" in m["arm_labels"]["coordinated"]
    assert "HYPOTHETICAL" in m["regime_labels"]["quota_credit"]
    r = c.post("/runs", json={"seed": HOLDOUT_S0[0]})
    assert r.status_code == 422 and r.headers["content-type"].startswith("application/problem+json")
    assert c.post("/runs", json={"seed": 910001}).status_code == 422
    assert c.post("/runs", json={"regime": "nonsense"}).status_code == 422


def test_api_run_bundle_is_labelled_and_safe() -> None:
    from fastapi.testclient import TestClient

    from urjasetu.flex2.api import app
    c = TestClient(app)
    r = c.post("/runs", json={"scenario": "V2_dcl_slots_G1", "seed": DEV_SEEDS[1]})
    assert r.status_code == 201 and r.headers["X-UrjaSetu-Mode"] == "SIMULATION"
    b = r.json()
    assert "SIMULATED" in b["label"] and b["safety"]["live_messages_sent"] == 0
    assert b["safety"]["medical_curtailment_requests"] == 0 and b["advice"]["unsafe_phrases_found"] == []
    assert b["provenance"]["versions"]["engine"] == "flex-2.0" and len(b["provenance"]["run_id"]) == 12
    assert set(b["paired"]) == {"forecast_only", "curtail", "backup", "combined", "coordinated"}
    assert b["explanations"]


# ----------------------------------------------------------------------------------------------- protocol-v2 rules

def test_mpe_verdicts_judge_against_the_practical_minimum() -> None:
    from urjasetu.flex2.hypotheses import mpe_verdict
    assert mpe_verdict(1.32, 1.24, 1.42, 2.0)[0] == "FAIL"  # real but confidently below the MPE
    assert mpe_verdict(2.5, 2.1, 2.9, 2.0)[0] == "PASS"
    assert mpe_verdict(2.1, 0.4, 3.0, 2.0)[0] == "PASS"
    assert mpe_verdict(1.9, 1.5, 2.3, 2.0)[0] == "INCONCLUSIVE"
    assert mpe_verdict(0.0, 0.0, 0.0, 2.0)[0] == "FAIL"
    assert mpe_verdict(-0.5, -1.0, 0.2, 0.0)[0] == "FAIL"


def test_new_overload_metric_does_not_count_an_avoided_trip() -> None:
    sc, world, beh, plan, sched = setup(short())
    f, base = run_arm(sc, world, beh, plan, sched, "baseline")
    rating = sc.feeder.transformer_rating_kva * sc.feeder.power_factor
    on, load = base.dt_mains.copy(), base.dt_load_kw.copy()
    on[300:304, 0], load[300:304, 0] = False, 0.0  # the baseline DT tripped here ...
    tripped = dataclasses.replace(base, dt_mains=on, dt_load_kw=load)
    load_a = base.dt_load_kw.copy()
    load_a[300:304, 0] = 1.1 * rating  # ... the arm stayed on, loaded above rating
    stayed = dataclasses.replace(base, arm="curtail", dt_load_kw=load_a)
    pm = paired_metrics2(sc, world, plan, f, tripped, stayed)
    assert pm["dt_blocks_over_rating_change"] >= 4 and pm["over_rating_common_change"] == 0
    load_b = base.dt_load_kw.copy()
    load_b[300:304, 0] = 1.1 * rating  # a genuinely new overload on a block energised in both arms
    pm2 = paired_metrics2(sc, world, plan, f, base, dataclasses.replace(base, arm="curtail", dt_load_kw=load_b))
    assert pm2["new_over_rating_blocks"] == int((base.dt_load_kw[300:304, 0] <= rating).sum())


def test_cost_tiers_are_separate_and_labelled() -> None:
    from urjasetu.flex2.economics import cost_tiers
    t = cost_tiers(300.0, 1500.0, 300.0)
    assert t["prototype_actual_spend"]["status"] == "not itemised"
    p = t["pilot_estimate"]
    assert p["low"]["total"] <= p["central"]["total"] <= p["high"]["total"]
    assert p["central"]["device_hardware"] == 0.0
    s = t["scale_estimate"]["central"]
    assert s["per_100k_homes_yr"] == pytest.approx(s["total_per_home_yr"] * 100_000)
    assert "not quotations" in t["label"] and "statewide" in t["scale_estimate"]["scope"]


def test_cli_demo_applies_overrides_and_refuses_reserved_seeds(capsys: pytest.CaptureFixture[str]) -> None:
    from urjasetu.flex2.cli import main
    assert main(["demo", "--seed", str(DEV_SEEDS[2]), "--regime", "quota_credit", "--compliance", "0.5"]) == 0
    b = json.loads(capsys.readouterr().out)
    assert b["scenario"]["regime"] == "quota_credit" and b["scenario"]["compliance"] == 0.5
    assert "HYPOTHETICAL" in b["scenario"]["regime_label"]
    with pytest.raises(ValueError):
        main(["demo", "--seed", str(HOLDOUT_S0[0])])
    assert main(["suite", "--seeds", "holdout"]) == 2  # refuses without --confirm-holdout


def test_publish_verifies_the_run_and_refuses_a_dirty_holdout(tmp_path: Path) -> None:
    from urjasetu.flex2.cli import publish
    from urjasetu.lab.safe_io import new_output_dir
    row = {"scenario_name": "V3_no_event_control", "scenario": {"name": "V3_no_event_control", "description": "ctl"},
           "economics": {"curtail": {}}}

    def make(seeds: str, dirty: bool) -> Path:
        with new_output_dir("flex2", root=tmp_path) as d:
            d.write_text("summary_compact.json", json.dumps({"seeds": seeds, "results": [dict(row)]}))
            d.write_manifest({"git": {"git_commit": "0" * 40, "git_dirty": dirty}})
        return d.path

    dev = make("dev", True)
    out = json.loads(publish(str(dev), "dev"))
    r = out["results"][0]
    assert r["description"] == "ctl" and "scenario" not in r and "economics" not in r  # slimmed
    assert out["source"]["purpose"] == "dev" and len(out["source"]["manifest_sha256"]) == 64
    with pytest.raises(ValueError, match="not 'holdout'"):
        publish(str(dev), "holdout")
    with pytest.raises(ValueError, match="clean, committed"):
        publish(str(make("holdout", True)), "holdout")
    assert json.loads(publish(str(make("holdout", False)), "holdout"))["source"]["git"]["git_dirty"] is False
    (dev / "summary_compact.json").write_text(json.dumps({"seeds": "dev", "results": []}))  # tamper after the fact
    with pytest.raises(ValueError, match="hash mismatch"):
        publish(str(dev), "dev")
