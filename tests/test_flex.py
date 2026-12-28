"""Flex lab: renewable-gap-aware charging coordination (SIMULATION). Physics invariants, safety gate, fail-safes,
pairing, KPI formulas, calibration, API and economics."""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from urjasetu.flex import SIMULATION_LABEL
from urjasetu.flex.api import app as flex_app
from urjasetu.flex.config import ARMS, BLOCKS_PER_DAY, FlexScenario, PolicyConfig, scenario_with
from urjasetu.flex.context import (
    CALIBRATION_TARGETS,
    LABEL_GAP_RISK,
    LABEL_SOLAR,
    SOLAR_HOURS,
    calibration_report,
    make_context,
)
from urjasetu.flex.economics import evaluate
from urjasetu.flex.engine import CAUSE_SHED, simulate
from urjasetu.flex.experiment import (
    BURNED_SEEDS,
    bootstrap_ci,
    check_seeds,
    run_experiment,
)
from urjasetu.flex.metrics import arm_metrics, invariants, paired_metrics
from urjasetu.flex.policy import RULES, GateInputs, SafetyGate, next_solar_wait, readiness_targets
from urjasetu.flex.scenarios import CANONICAL, all_names, named
from urjasetu.flex.world import make_world

SHORT = scenario_with(CANONICAL, {"season_days": 6, "history_days": 7, "name": "short"})


def _run(sc: FlexScenario, arm: str, seed: int = 910003):
    sc = sc.with_seed(seed)
    w = make_world(sc)
    return sc, w, simulate(sc, w, arm)  # type: ignore[arg-type]


def _same(a, b) -> bool:
    return bool(np.array_equal(a.crit_flag, b.crit_flag) and np.array_equal(a.soc, b.soc)
                and np.array_equal(a.dt_cause, b.dt_cause))


# ---------------------------------------------------------------- context (system level)

def test_context_deterministic_and_seed_dependent() -> None:
    cfg = CANONICAL.context
    a, b, c = make_context(cfg, 910001, 10), make_context(cfg, 910001, 10), make_context(cfg, 910002, 10)
    assert a.fingerprint() == b.fingerprint() != c.fingerprint()


def test_context_calibrated_to_msldc_targets_on_dev_seeds() -> None:
    rep = calibration_report(CANONICAL.context, list(range(910001, 910021)))["statistics"]  # all 20 dev seeds
    def close(k: str, rel: float) -> None:
        t, s = rep[k]["target"], rep[k]["simulated_mean"]
        assert abs(s - t) <= rel * t, (k, s, t)
    close("evening_blocks_short_share", 0.10)
    close("curtailment_days_share", 0.15)
    close("curtailed_energy_evening_share", 0.15)
    close("solar_mean_pu", 0.1)
    close("wind_mean_pu", 0.1)
    assert rep["curtailed_energy_nonsolar_share"]["simulated_mean"] >= 0.99
    assert set(CALIBRATION_TARGETS) == set(rep)


def test_curtailment_only_outside_solar_hours_and_inside_gap_window() -> None:
    ctx = make_context(CANONICAL.context, 910005, 30)
    assert not (ctx.curtail[:, SOLAR_HOURS] > 0).any()
    assert not ((ctx.curtail > 0) & ~ctx.gap_window).any()
    assert ((ctx.pool_shed >= 0) & (ctx.pool_shed <= 1)).all()


def test_solar_label_only_in_solar_hours_and_gap_risk_exists() -> None:
    ctx = make_context(CANONICAL.context, 910006, 30)
    assert not (ctx.label[:, ~SOLAR_HOURS] == LABEL_SOLAR).any()
    assert (ctx.label == LABEL_GAP_RISK).any() and (ctx.label == LABEL_SOLAR).any()


def test_next_solar_wait_respects_day_ahead_horizon() -> None:
    ctx = make_context(CANONICAL.context, 910001, 4)
    wait = next_solar_wait(ctx)
    flat = ctx.label.reshape(-1)
    for t in range(0, wait.size, 7):
        if wait[t] < 10**6:
            assert flat[t + wait[t]] == LABEL_SOLAR
            assert (t + wait[t]) // BLOCKS_PER_DAY <= t // BLOCKS_PER_DAY + 1


# ---------------------------------------------------------------- world

def test_world_deterministic_and_enrolment_nested() -> None:
    w1, w2 = make_world(SHORT.with_seed(910001)), make_world(SHORT.with_seed(910001))
    assert w1.fingerprint() == w2.fingerprint()
    lo = make_world(scenario_with(SHORT, {"fleet": {"enrolled_share": 0.2}}).with_seed(910001)).fleet.enrolled
    hi = make_world(scenario_with(SHORT, {"fleet": {"enrolled_share": 0.6}}).with_seed(910001)).fleet.enrolled
    assert (lo <= hi).all() and lo.sum() < hi.sum()
    assert not (w1.fleet.enrolled & ~w1.fleet.has_inverter).any()


def test_night_fault_sets_nest_as_multiplier_rises() -> None:
    a = make_world(SHORT.with_seed(910002)).fault
    b = make_world(scenario_with(SHORT, {"feeder": {"night_fault_multiplier": 3.0}}).with_seed(910002)).fault
    assert (a <= b).all() and b.sum() >= a.sum()


def test_burned_seeds_refused() -> None:
    with pytest.raises(ValueError):
        check_seeds([20261125])
    with pytest.raises(ValueError):
        check_seeds([20261215])
    assert 910001 not in BURNED_SEEDS


# ---------------------------------------------------------------- physics invariants

@pytest.mark.parametrize("arm", ARMS)
def test_energy_balance_and_soc_bounds_every_arm(arm: str) -> None:
    sc, w, r = _run(SHORT, arm)
    inv = invariants(w, r, sc)
    assert inv["ok"], inv
    assert inv["energy_balance_max_abs_kwh"] <= 1e-6
    assert r.counters["gate_vetoes"] == dict.fromkeys(RULES, 0)  # planner never proposes what the gate refuses


def test_world_not_mutated_by_simulation_and_arms_share_exogenous_inputs() -> None:
    sc = SHORT.with_seed(910004)
    w = make_world(sc)
    fp = w.fingerprint()
    for arm in ("baseline", "coordinated", "substitution"):
        simulate(sc, w, arm)  # type: ignore[arg-type]
    assert w.fingerprint() == fp


def test_programme_with_no_enrolled_homes_equals_baseline() -> None:
    sc0 = scenario_with(SHORT, {"fleet": {"enrolled_share": 0.0}})
    _, _, b = _run(sc0, "baseline")
    for arm in ("stagger", "solar_window", "coordinated", "substitution"):
        _, _, a = _run(sc0, arm)
        assert _same(a, b), arm


def test_baseline_is_identical_across_policy_settings() -> None:
    _, _, b1 = _run(SHORT, "baseline")
    _, _, b2 = _run(scenario_with(SHORT, {"policy": {"readiness_hours": 6.0, "stagger_max_blocks": 2}}), "baseline")
    assert _same(b1, b2)


# ---------------------------------------------------------------- fail-safes (normal charging)

@pytest.mark.parametrize("override", [
    {"policy": {"estop_day": 0, "estop_block": 0}},
    {"fleet": {"comm_availability": 0.0}},
    {"fleet": {"stale_block_prob": 1.0}},
    {"fleet": {"override_prob_per_day": 1.0}},
    {"fleet": {"medical_share": 1.0}},
    {"fleet": {"soc_sigma": 0.2}},  # above max_soc_sigma 0.15: telemetry too uncertain -> no control
])
def test_failsafe_reverts_to_normal_charging(override: dict) -> None:
    sc = scenario_with(SHORT, override)
    _, _, b = _run(sc, "baseline")
    _, _, a = _run(sc, "coordinated")
    assert _same(a, b)
    assert a.counters["deferred_home_blocks"] == 0


def test_estop_mid_season_stops_new_control_from_that_block() -> None:
    sc = scenario_with(SHORT, {"policy": {"estop_day": 3, "estop_block": 0}})
    _, _, a = _run(sc, "coordinated")
    _, _, full = _run(SHORT, "coordinated")
    assert a.counters["deferred_home_blocks"] < full.counters["deferred_home_blocks"]
    assert a.counters["estop_blocks"] == 3 * BLOCKS_PER_DAY


def test_comms_outage_window_reverts() -> None:
    sc = scenario_with(SHORT, {"policy": {"comms_outage_day": 1, "comms_outage_blocks": (0, 96)}})
    _, _, a = _run(sc, "coordinated")
    assert a.counters["gate_vetoes"]["G3_PROGRAMME_ACTIVE"] == 0  # planner does not even propose during the outage
    _, _, full = _run(SHORT, "coordinated")
    assert a.counters["deferred_home_blocks"] <= full.counters["deferred_home_blocks"]


# ---------------------------------------------------------------- safety gate (independent re-check)

def _gin(n: int = 6, **kw) -> GateInputs:
    base = dict(enrolled=np.ones(n, bool), medical=np.zeros(n, bool), comm_ok=np.ones(n, bool),
                stale=np.zeros(n, bool), override=np.zeros(n, bool), soc_lcb=np.full(n, 0.99),
                deferred_blocks=np.zeros(n, int), programme_active=True, nominal_kwh=np.full(n, 2.4),
                cutoff=np.full(n, 0.2), eta_inv=np.full(n, 0.8), has_inverter=np.ones(n, bool),
                backed_night_p90_kw=np.full(n, 0.1))
    base.update(kw)
    return GateInputs(**base)


@pytest.mark.parametrize(("field", "value", "rule"), [
    ("enrolled", np.array([False, True, True, True, True, True]), "G1_CONSENT"),
    ("medical", np.array([True, False, False, False, False, False]), "G2_MEDICAL_EXEMPT"),
    ("comm_ok", np.array([False, True, True, True, True, True]), "G4_TELEMETRY_FRESH"),
    ("stale", np.array([True, False, False, False, False, False]), "G4_TELEMETRY_FRESH"),
    ("override", np.array([True, False, False, False, False, False]), "G5_HOUSEHOLD_OVERRIDE"),
    ("soc_lcb", np.array([0.3, 0.99, 0.99, 0.99, 0.99, 0.99]), "G6_READINESS"),
    ("deferred_blocks", np.array([72, 0, 0, 0, 0, 0]), "G7_MAX_DEFERRAL"),
])
def test_gate_vetoes_each_rule(field: str, value: np.ndarray, rule: str) -> None:
    gate = SafetyGate(pol=PolicyConfig(), soc_sigma=0.06)
    ok = gate.check("defer", np.ones(6, bool), _gin(**{field: value}), max_blocks=72)
    assert not ok[0] and ok[1:].all()
    assert gate.vetoes[rule] == 1 and sum(gate.vetoes.values()) == 1


def test_gate_programme_inactive_and_uncertain_telemetry_veto_everything() -> None:
    g = SafetyGate(pol=PolicyConfig(), soc_sigma=0.06)
    assert not g.check("defer", np.ones(6, bool), _gin(programme_active=False)).any()
    g2 = SafetyGate(pol=PolicyConfig(), soc_sigma=0.5)
    assert not g2.check("defer", np.ones(6, bool), _gin()).any()
    assert g2.vetoes["G3_PROGRAMME_ACTIVE"] == 6


def test_gate_readiness_is_independent_but_agrees_with_planner() -> None:
    w = make_world(SHORT.with_seed(910001))
    fl, pol = w.fleet, SHORT.policy
    r = readiness_targets(fl.nominal_kwh, fl.cutoff, fl.eta_inv, fl.has_inverter, w.backed_night_p90_kw, pol)
    gate = SafetyGate(pol=pol, soc_sigma=0.06)
    g = _gin(n=fl.n, nominal_kwh=fl.nominal_kwh, cutoff=fl.cutoff, eta_inv=fl.eta_inv, has_inverter=fl.has_inverter,
             backed_night_p90_kw=w.backed_night_p90_kw, enrolled=fl.has_inverter.copy())
    assert np.allclose(gate._readiness(g), r)
    assert ((r >= pol.readiness_min_soc) & (r <= 1.0)).all()
    assert (r[~fl.has_inverter] == 1.0).all()


def test_gate_catches_a_faulty_planner_that_ignores_readiness() -> None:
    gate = SafetyGate(pol=PolicyConfig(), soc_sigma=0.06)
    low = np.array([0.1, 0.2, 0.3, 0.95, 0.99, 0.99])
    ok = gate.check("defer", np.ones(6, bool), _gin(soc_lcb=low))
    assert ok.tolist() == [False, False, False, True, True, True]
    assert gate.vetoes["G6_READINESS"] == 3


# ---------------------------------------------------------------- mechanism

def test_window_arm_moves_charging_out_of_gap_blocks() -> None:
    _sc, w, b = _run(SHORT, "baseline", 910001)
    _, _, a = _run(SHORT, "solar_window", 910001)
    W = w.ctx.gap_window.reshape(-1)
    assert a.charge_kw[W].sum() < b.charge_kw[W].sum()
    lab = w.ctx.label.reshape(-1)
    assert a.charge_kw[lab == LABEL_SOLAR].sum() >= b.charge_kw[lab == LABEL_SOLAR].sum() - 1e-9


def test_stagger_holds_only_after_restoration() -> None:
    _, _, a = _run(SHORT, "stagger", 910001)
    assert a.counters["deferred_home_blocks"] == 0
    assert a.counters["gate_approved"]["hold"] > 0
    assert a.counters["planner"]["hold_candidates"] >= a.counters["gate_approved"]["hold"]


def test_roster_allocation_gives_no_curtailment_credit() -> None:
    ro = scenario_with(SHORT, {"feeder": {"allocation": "roster"}})
    _, _, b = _run(ro, "baseline")
    _, _, a = _run(ro, "coordinated")
    if not b.trips and not a.trips:
        assert ((b.dt_cause == CAUSE_SHED).sum(axis=1) == (a.dt_cause == CAUSE_SHED).sum(axis=1)).all()


def test_shed_slots_last_at_least_an_hour_inside_an_event() -> None:
    _sc, w, b = _run(SHORT, "baseline", 910001)
    shed = b.dt_cause == CAUSE_SHED
    curt = (w.ctx.curtail > 0).reshape(-1)
    fault_free = (b.dt_cause == CAUSE_SHED) | (b.dt_cause == 0)
    checked = 0
    for k in range(shed.shape[1]):
        col = shed[:, k]
        for s0 in np.flatnonzero(col & ~np.r_[False, col[:-1]]):
            if s0 + 4 <= col.size and curt[s0:s0 + 4].all() and fault_free[s0:s0 + 4, k].all():
                assert col[s0:s0 + 4].all()
                checked += 1
    assert checked > 0


# ---------------------------------------------------------------- metrics

def test_kpi_formulas() -> None:
    sc, w, b = _run(SHORT, "baseline", 910002)
    _, _, a = _run(SHORT, "coordinated", 910002)
    W = w.ctx.gap_window.reshape(-1)
    mb, pm = arm_metrics(sc, w, b), paired_metrics(sc, w, b, a)
    assert mb["clhi_rg"] == pytest.approx(b.crit_flag[W].sum() * 0.25)
    assert mb["clhi_rg_k"] == pytest.approx(mb["clhi_rg"] * 1000 / w.fleet.n * 30 / sc.season_days)
    assert pm["benefit_k"] - pm["gross_harm_k"] == pytest.approx(pm["effect_k"])
    assert pm["readiness_harm_battery_hh"] <= pm["readiness_harm_hh"] + 1e-12
    m = max(0.25, 0.01 * pm["clhi_rg_base"])
    expect = ("NET BENEFIT" if pm["effect"] >= m else "NET HARM" if pm["effect"] <= -m else "NO MATERIAL CHANGE")
    assert pm["verdict"] == expect


def test_bootstrap_is_deterministic_and_brackets_the_mean() -> None:
    x = np.array([1.0, 2.0, 3.0, 4.0, 10.0])
    lo, hi = bootstrap_ci(x)
    assert (lo, hi) == bootstrap_ci(x)
    assert lo <= x.mean() <= hi


def test_run_experiment_small_paired_and_clean() -> None:
    res = run_experiment(SHORT, [910001, 910002], ("baseline", "coordinated", "advisory"), workers=1)
    assert res["invariant_failures"] == [] and res["world_mutated_seeds"] == []
    s = res["summary"]["coordinated"]
    assert s["n_seeds"] == 2 and len(s["effect_k_ci95"]) == 2
    assert res["label"] == SIMULATION_LABEL
    assert set(res["summary"]) == {"coordinated", "advisory"}


# ---------------------------------------------------------------- economics and scenarios

def test_economics_streams_are_separated_and_transfers_cancel() -> None:
    res = run_experiment(SHORT, [910001], ("baseline", "coordinated"), workers=1)
    e = evaluate(res["summary"]["coordinated"], "coordinated", gap_days_per_month=20, n_homes=400)
    assert e["household"]["tod_rebate_received"] == pytest.approx(-e["discom"]["tod_rebate_paid"])
    assert e["discom_net_without_dfpo"] <= e["discom_net_if_dfpo_counted"]
    assert "not a quotation" in e["label"]


def test_all_named_scenarios_resolve() -> None:
    for n in all_names():
        sc = named(n)
        assert sc.name == n or n == "S0_canonical"
    assert named("S2").feeder.allocation == "roster"
    with pytest.raises(KeyError):
        named("S9_nope")


# ---------------------------------------------------------------- API

def test_flex_api_meta_run_and_errors() -> None:
    c = TestClient(flex_app)
    m = c.get("/meta").json()
    assert m["label"] == SIMULATION_LABEL and "coordinated" in m["arms"]
    assert m["live_integrations"].startswith("none")
    r = c.post("/runs", json={"scenario": "S0_canonical", "seed": 910001, "arm": "coordinated", "day": 2})
    assert r.status_code == 201 and r.headers["X-UrjaSetu-Mode"] == "SIMULATION"
    body = r.json()
    assert body["label"] == SIMULATION_LABEL and body["day"] == 2
    assert len(body["context_day"]["deficit_pct"]) == BLOCKS_PER_DAY
    assert len(body["baseline"]["dt_cause"]) == body["fleet"]["transformers"]
    assert body["season"]["invariants"]["treatment"]["ok"]
    assert c.post("/runs", json={"arm": "baseline"}).status_code == 422
    assert c.post("/runs", json={"seed": 20261125}).status_code == 422
    assert c.post("/runs", json={"scenario": "nope"}).status_code == 422
    assert c.post("/runs", json={"unexpected": 1}).status_code == 422
    assert c.get("/results").status_code in (200, 404)


def test_server_counts_flex_runs_against_the_concurrency_cap() -> None:
    from urjasetu.server import RUN_PATHS

    assert "/api/flex/runs" in RUN_PATHS


def test_code_fingerprint_covers_every_engine_module() -> None:
    from pathlib import Path

    from urjasetu.flex.experiment import ENGINE_MODULES, code_fingerprint

    flex_dir = Path(__file__).resolve().parents[1] / "src" / "urjasetu" / "flex"
    on_disk = {p.name for p in flex_dir.glob("*.py")}
    assert set(ENGINE_MODULES) | {"api.py", "cli.py", "demo.py"} == on_disk
    assert len(code_fingerprint()) == 16


def test_write_experiment_publishes_with_manifest_and_never_overwrites(tmp_path) -> None:
    import json

    from urjasetu.flex.experiment import write_experiment

    res = run_experiment(SHORT, [910001], ("baseline", "coordinated"), workers=1)
    path = write_experiment([res], tag="test", root=tmp_path, extra={"summary_compact.json": "{}"})
    man = json.loads((path / "MANIFEST.json").read_text())
    assert man["complete"] and man["label"] == SIMULATION_LABEL
    assert {"short.json", "calibration.json", "summary_compact.json"} <= set(man["files"])
    assert man["versions"]["code_fingerprint"] == res["versions"]["code_fingerprint"]
    assert str(path).startswith(str(tmp_path / "flex"))
