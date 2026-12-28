"""Phase 4 (flex-4.0) engine tests: seeds, protection curves, the simulator, the world, decision-time data, the field
rule, no false benefits, metrics, the gate rules and the run manifests. Every result is SIMULATED."""

from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from urjasetu.flex.experiment import code_fingerprint as v1_fingerprint
from urjasetu.flex2.experiment import code_fingerprint as v2_fingerprint
from urjasetu.flex3.experiment import code_fingerprint3
from urjasetu.flex4 import SIMULATION_LABEL
from urjasetu.flex4 import gate as gate_mod
from urjasetu.flex4.actions import (
    Decision,
    apply_records,
    decide,
    decision_cost,
    isolated_benefits,
    plan_records,
    receiver_estimate,
)
from urjasetu.flex4.config import (
    COSTS_DPR,
    LTDB_SPEC,
    MCCB_CONSERVATIVE_MIN,
    MCCB_KNOTS,
    MCCB_LENIENT_MIN,
    ActionConfig,
    Costs,
    DataConfig,
    EconConfig,
    TruthConfig,
    UrjaConfig,
    WorldConfig,
)
from urjasetu.flex4.data import observe
from urjasetu.flex4.experiment import (
    BASELINES,
    METHODS,
    action_variants,
    code_fingerprint4,
    contexts,
    evaluate,
    versions4,
)
from urjasetu.flex4.metrics import (
    boot_index,
    brier,
    brier_skill,
    ci_mean,
    combine,
    d28,
    kendall_tau,
    level,
    limit,
    noninferior,
    ranking_metrics,
    top_k_jaccard,
)
from urjasetu.flex4.protection import (
    Devices,
    SimOut,
    TruthRun,
    mccb_trip_minutes,
    model_devices,
    run_truth,
    simulate,
    truth_devices,
)
from urjasetu.flex4.ranking import (
    TRANSPARENT,
    baseline_ranking,
    greedy_plan,
    score_q,
    score_s,
    uncensor,
    urja_ranking,
)
from urjasetu.flex4.seeds import (
    CALIBRATION_SEEDS,
    CONTROL_SEEDS,
    DEMO_SEEDS,
    DEV_SEEDS,
    HOLDOUT_SEEDS,
    check_seeds4,
    forbidden_reason,
)
from urjasetu.flex4.world import World, build_world

SMALL = WorldConfig(n_feeders=2, dts_per_feeder=10, rho_med=0.75)
TEST_SEED = 965002            # demonstration range: never a gate


@pytest.fixture(scope="module")
def small() -> tuple[World, TruthRun]:
    w = build_world(TEST_SEED, SMALL)
    return w, run_truth(w, TruthConfig())


# ------------------------------------------------------------------------------------------------ seeds, versions
def test_the_frozen_engines_are_unchanged() -> None:
    assert v1_fingerprint() == "1a7692718da31eec"
    assert v2_fingerprint() == "b7b2498206a6416b"
    assert code_fingerprint3() == "aadfbfd85092ec8a"


@pytest.mark.parametrize("seed", [20261121, 20261230, 910001, 920040, 930001, 941030, 942001, 943040, 949060, 951001,
                                  952040, 959001, 959060])
def test_every_earlier_seed_is_refused_for_every_phase4_purpose(seed: int) -> None:
    assert forbidden_reason(seed)
    for purpose in ("calibration", "dev", "demo", "holdout"):
        with pytest.raises(ValueError, match="forbidden"):
            check_seeds4([seed], purpose)


def test_phase4_purposes_are_disjoint_and_enforced() -> None:
    sets = [set(CALIBRATION_SEEDS), set(DEV_SEEDS), set(DEMO_SEEDS), set(HOLDOUT_SEEDS)]
    assert all(not (a & b) for i, a in enumerate(sets) for b in sets[i + 1:])
    assert (len(CALIBRATION_SEEDS), len(DEV_SEEDS), len(DEMO_SEEDS), len(HOLDOUT_SEEDS)) == (10, 40, 10, 60)
    assert set(CONTROL_SEEDS) <= set(HOLDOUT_SEEDS) and len(CONTROL_SEEDS) == 10
    for seed, purpose in ((961001, "holdout"), (969001, "dev"), (965001, "calibration"), (960001, "demo")):
        with pytest.raises(ValueError, match="not registered"):
            check_seeds4([seed], purpose)
    with pytest.raises(ValueError):
        check_seeds4([961001], "interactive")


def test_versions_and_label() -> None:
    v = versions4()
    assert v["engine"] == "flex-4.0" and v["protocol"] == "protocol-v4" and v["gate"] == "gate-v4"
    assert len(code_fingerprint4()) == 16 and v["code_fingerprint"] == code_fingerprint4()
    assert "SIMULATED" in SIMULATION_LABEL and "not MSEDCL data" in SIMULATION_LABEL


# ------------------------------------------------------------------------------------------------ protection (A3)
def test_mccb_curves_respect_clause_7_2_bounds() -> None:
    cons = dict(zip(MCCB_KNOTS, MCCB_CONSERVATIVE_MIN, strict=True))
    lent = dict(zip(MCCB_KNOTS, MCCB_LENIENT_MIN, strict=True))
    for curve in (cons, lent):
        assert curve[1.05] >= 150.0 - 1e-9                        # > 2.5 h (the conservative curve sits on it)
        assert 10.0 - 1e-9 <= curve[1.2] <= 120.0 + 1e-9          # > 10 min and < 2 h
        assert curve[1.3] <= 30.0 + 1e-9 and curve[1.4] <= 10.0 + 1e-9 and curve[2.5] <= 1.0 + 1e-9
        assert curve[4.0] >= 2.0 / 60.0 - 1e-9                    # >= 2 s
    assert cons[1.3] == pytest.approx(6.844, abs=0.01) and cons[2.5] == pytest.approx(0.309, abs=0.01)
    assert lent[4.0] == pytest.approx(0.155, abs=0.01)
    m = np.linspace(1.05, 4.0, 60)
    for u in (0.0, 0.3, 0.5, 1.0):
        t = mccb_trip_minutes(m, u)
        assert np.all(np.diff(t) < 0)                             # faster at higher current
        assert np.all(t >= mccb_trip_minutes(m, 0.0) - 1e-9) and np.all(t <= mccb_trip_minutes(m, 1.0) + 1e-9)
    assert math.isinf(float(mccb_trip_minutes(1.049, 0.5))) and math.isinf(float(mccb_trip_minutes(0.8, 0.0)))
    assert float(mccb_trip_minutes(1.2, 0.5)) == pytest.approx(math.sqrt(10 * 120))


def _one(dev_kva: int = 100, u: float = 0.5, k: float = 1.0) -> Devices:
    sp = LTDB_SPEC[dev_kva]
    d = model_devices(np.array([sp.mccb_set]), np.array([sp.fuse_in]), np.array([sp.fuse_tc_h]), np.array([sp.i_fl]),
                      "nominal", k, 45.0, 2.0, 19.0 / 6.0)
    if u != 0.5:
        from urjasetu.flex4.protection import LN_CONS, LN_LEN
        d.lnT[:] = (1 - u) * LN_CONS + u * LN_LEN
    return d


def _sim(cur: np.ndarray, dev: Devices, shed: np.ndarray | None = None, wext: np.ndarray | None = None,
         n_cp: float = 10.0, record: bool = False) -> SimOut:
    """cur: (T, 3, 3) currents for one DT of 2 circuits."""
    T = cur.shape[0]
    valid = np.zeros((1, 3, 3), dtype=bool)
    valid[:, :, :2] = True
    return simulate(lambda t: cur[t][None], T, 0, dev, np.full((1, 3, 3), n_cp) * valid, valid,
                    np.zeros((1, T), dtype=bool) if shed is None else shed[None],
                    np.ones((1, T), dtype=bool) if wext is None else wext[None], record=record)


def test_mccb_trips_at_the_curve_time_and_resets_below_its_setting() -> None:
    dev = _one()
    set_a = 90.0
    cur = np.zeros((40, 3, 3))
    cur[:, 0, 0] = 1.2 * set_a                                  # t(1.2, nominal) = 34.6 min: 15/34.6 per block
    out = _sim(cur, dev)
    trip_block = out.events[0][3]
    assert out.events[0][:3] == (0, 0, 0) and trip_block == 2  # D after 3 blocks = 1.30 >= 1
    # between 1.0 and 1.05 the accumulator holds; below 1.0 it resets
    cur2 = np.zeros((12, 3, 3))
    cur2[:, 0, 0] = [1.2, 1.2, 1.02, 1.02, 1.2, 0, 0, 0, 0, 0, 0, 0]
    cur2[:, 0, 0] *= set_a
    assert _sim(cur2, dev).n_events[0] == 1                     # 0.43 + 0.43 + held + held + 0.43 >= 1
    cur3 = cur2.copy()
    cur3[2:4, 0, 0] = 0.95 * set_a
    assert _sim(cur3, dev).n_events[0] == 0                     # reset at 0.95 x setting


def test_mccb_fuse_and_nameplate_are_separate() -> None:
    dev = _one()
    cur = np.zeros((16, 3, 3))
    cur[:, 0, :2] = 0.98 * 90.0                                 # phase 176 A = 132% of 133 A full load, MCCBs 98%
    out = _sim(cur, dev)
    assert out.n_events[0] == 0 and out.cih_all[0] == 0.0
    assert out.over100_h[0] == pytest.approx(16 * 0.25) and out.over120_h[0] == pytest.approx(16 * 0.25)
    # the fuse sees the phase: 2 x 1.4 x 90 = 252 A >= 1.425 x 160 = 228 A; the MCCBs also see 1.4 x setting
    dev2 = _one()
    dev2.lnT[:] = np.log(1e9)                                   # MCCBs that never trip, to isolate the fuse
    cur2 = np.zeros((16, 3, 3))
    cur2[:, 1, :2] = 1.4 * 90.0
    out2 = _sim(cur2, dev2, record=True)
    assert out2.n_events[0] == 1 and out2.events[0][1:3] == (1, -1)   # phase 1, whole phase (circuit -1)
    assert out2.supply_off is not None and out2.supply_off[0, 1, out2.events[0][3] + 1]
    assert out2.cih_all[0] > 0


def test_roster_blocks_are_excluded_and_gap_cih_needs_w_ext() -> None:
    dev = _one()
    cur = np.zeros((40, 3, 3))
    cur[:, 0, 0] = 1.4 * 90.0
    shed = np.zeros(40, dtype=bool)
    out_all = _sim(cur, dev, wext=np.zeros(40, dtype=bool))
    assert out_all.cih_all[0] > 0 and out_all.cih_gap[0] == 0.0 and not out_all.y_gap[0] and out_all.y_any[0]
    shed[:] = True
    out_shed = _sim(cur, dev, shed=shed)
    assert out_shed.n_events[0] == 0 and out_shed.cih_all[0] == 0.0  # supply off: nothing local


def test_restoration_surge_follows_the_registered_formula() -> None:
    dev = _one(k=1.3)
    cur = np.full((20, 3, 3), 10.0)
    shed = np.zeros(20, dtype=bool)
    shed[2:8] = True                                            # 90 min off -> full amplitude
    out = _sim(cur, dev, shed=shed, record=True)
    assert out.flows is not None
    first = float(out.flows[0, 0, 8]) / 20.0                    # 2 circuits x 10 A
    assert first == pytest.approx(1 + 0.3 * math.exp(-0.5 / 3.0), rel=1e-5)
    later = float(out.flows[0, 0, 11]) / 20.0
    assert later == pytest.approx(1 + 0.3 * math.exp(-3.5 / 3.0), rel=1e-5)
    shed2 = np.zeros(20, dtype=bool)
    shed2[2:4] = True                                           # 30 min off -> half amplitude
    out2 = _sim(cur, dev, shed=shed2, record=True)
    assert out2.flows is not None
    assert float(out2.flows[0, 0, 4]) / 20.0 == pytest.approx(1 + 0.3 * 0.5 * math.exp(-0.5 / 3.0), rel=1e-5)


def test_truth_devices_share_random_draws_across_variants(small: tuple[World, TruthRun]) -> None:
    w, _ = small
    banded = truth_devices(w, TruthConfig())
    high = truth_devices(w, TruthConfig(surge="high"))
    np.testing.assert_array_equal(banded.lnT, high.lnT)
    np.testing.assert_array_equal(banded.rest_mccb, high.rest_mccb)
    assert np.all(high.surge_k >= 1.2) and np.all((banded.surge_k >= 1.05) & (banded.surge_k <= 1.35))
    assert np.all(truth_devices(w, TruthConfig(surge="none")).surge_k == 1.0)
    off = truth_devices(w, TruthConfig(protection="off"))
    assert not off.protection_on
    with pytest.raises(ValueError):
        truth_devices(w, TruthConfig(protection="unknown"))


# ------------------------------------------------------------------------------------------------ world (A2)
def test_world_structure_and_synthetic_ids(small: tuple[World, TruthRun]) -> None:
    w, _ = small
    assert w.n == 20 and w.demand.shape == (20, 3, 3, 120 * 96) and w.t0 == 90 * 96
    assert all(i.startswith("SYN-F") for i in w.ids) and len(set(w.ids)) == w.n
    for i in range(w.n):
        sp = LTDB_SPEC[int(w.kva[i])]
        assert int(w.n_circ[i]) == sp.n_circ and float(w.mccb_set[i]) == sp.mccb_set
        assert w.valid[i, :, : sp.n_circ].all() and not w.valid[i, :, sp.n_circ:].any()
        assert int(w.n_cp[i].sum()) == int(w.customers[i])
        assert np.all(w.demand[i][~w.valid[i]] == 0)
    assert w.shed[w.exempt_feeder].sum() == 0
    assert np.all(w.wext_f >= w.gap[None, :])                  # W is inside W_ext for every feeder
    for i in range(w.n):
        for j, kind, length in w.neighbours[i]:
            assert w.feeder[j] == w.feeder[i] and abs(int(w.pos[j]) - int(w.pos[i])) == 1
            assert (kind == "tie" and length == 0.0) or (kind == "link" and 0.10 <= length <= 0.40)


def test_switches_change_only_what_they_name() -> None:
    base = build_world(TEST_SEED, SMALL)
    cov = build_world(TEST_SEED, replace(SMALL, metered_share=0.35))
    assert set(np.flatnonzero(cov.metered)) <= set(np.flatnonzero(base.metered))
    assert cov.metered.sum() == round(0.35 * base.n)
    bal = build_world(TEST_SEED, replace(SMALL, force_balanced=True))
    for name in ("kva", "area", "customers", "feeder", "pv_kwp", "metered"):
        np.testing.assert_array_equal(getattr(bal, name), getattr(base, name))
    assert bal.neighbours == base.neighbours and bal.roster_order == base.roster_order
    assert not bal.badly_unbalanced.any() and np.abs(bal.w - 1 / 3).max() < 0.1
    none = build_world(TEST_SEED, replace(SMALL, no_ties_or_links=True))
    assert all(not nb for nb in none.neighbours)
    zero = build_world(TEST_SEED, replace(SMALL, zero_context=True))
    assert not zero.gap.any() and not zero.shed.any() and not zero.wext_f.any()
    low = build_world(TEST_SEED, replace(SMALL, rho_scale=0.9))
    np.testing.assert_allclose(low.rho, np.clip(base.rho * 0.9, None, 1.45), rtol=1e-9)
    floor = build_world(TEST_SEED, replace(SMALL, rho_floor=0.9))
    assert floor.rho.min() >= 0.9


# ------------------------------------------------------------------------------------------------ data (A4)
def test_observations_never_contain_the_horizon_and_mark_missing_as_nan(small: tuple[World, TruthRun]) -> None:
    w, truth = small
    for v in ("D0", "D2", "D5", "D6"):
        obs = observe(w, truth, DataConfig(v))
        assert obs.meter.shape[-1] == w.t0 and obs.roster_hist.shape[-1] == w.t0
        assert np.isnan(obs.meter[~obs.metered]).all()
        assert np.isnan(obs.meter[:, :, obs.cutoff_block:]).all()
        miss = np.repeat(obs.meter_missing[:, None, :], 3, axis=1) | obs.supply_off
        assert np.isnan(obs.meter[miss]).all() and not np.isnan(obs.meter[~miss]).any()
        assert all(t < w.t0 for _, _, t in obs.complaints)
        assert np.all(obs.read_age_days >= 0) and np.all(obs.read_age_days <= 180)
    lag = observe(w, truth, DataConfig("D3"))
    assert lag.cutoff_block == w.t0 - 96
    d6 = observe(w, truth, DataConfig("D6"))
    share = d6.meter_missing[d6.metered, : d6.cutoff_block].mean()
    assert 0.40 < share < 0.50


def test_rankings_ignore_the_horizon(small: tuple[World, TruthRun]) -> None:
    """No leakage: changing every horizon load leaves every decision-time ranking and score unchanged."""
    w, truth = small
    obs = observe(w, truth, DataConfig("D0"))
    w2 = replace(w, demand=w.demand.copy())
    rng = np.random.default_rng(1)
    w2.demand[..., w.t0:] *= rng.uniform(0.3, 2.0, size=w2.demand[..., w.t0:].shape).astype(np.float32)
    truth2 = run_truth(w2, TruthConfig())
    obs2 = observe(w2, truth2, DataConfig("D0"))
    np.testing.assert_array_equal(np.nan_to_num(obs.meter, nan=-1), np.nan_to_num(obs2.meter, nan=-1))
    assert obs.complaints == obs2.complaints
    for m in TRANSPARENT:
        np.testing.assert_array_equal(baseline_ranking(m, w, obs).risk_order, baseline_ranking(m, w2, obs2).risk_order)
    r1, m1 = urja_ranking(w, obs, UrjaConfig(replays=8), ActionConfig())
    r2, m2 = urja_ranking(w2, obs2, UrjaConfig(replays=8), ActionConfig())
    np.testing.assert_array_equal(r1.risk_order, r2.risk_order)
    np.testing.assert_array_equal(r1.visit_order, r2.visit_order)
    np.testing.assert_array_equal(m1.p_event, m2.p_event)
    assert not np.array_equal(truth.horizon.cih_all, truth2.horizon.cih_all)   # the horizon really changed


def test_censoring_reconstruction_recovers_a_tripped_circuit_and_ignores_ordinary_load() -> None:
    """D-2: a step down that matches losing one hot circuit is read as x / (1 - s) until the matching step up. Ordinary
    load changes, a cool circuit and data gaps start nothing."""
    ucfg = UrjaConfig()
    T = 40
    # 3 DTs x 3 phases: on every phase circuit 0 carries 100 A and circuit 1 carries 50 A (shares 2/3 and 1/3)
    meter = np.full((3, 3, T), 150.0)
    s_hat = np.zeros((3, 3, 3))
    s_hat[:, :, 0], s_hat[:, :, 1] = 2 / 3, 1 / 3
    # DT 0, phase 1: circuit 0 trips after block 9 and is restored at block 16, into a surge
    meter[0, 1, 10:16] = 50.0
    meter[0, 1, 16] = 165.0
    # DT 1: an ordinary 6% ramp on every phase, then a data gap
    meter[1, :, 20:] *= 1.06
    meter[1, :, 30] = np.nan
    # DT 2: the same step pattern, but its circuit is far below its MCCB setting, so it cannot have tripped
    meter[2, 0, 10:16] = 50.0
    mccb = np.array([90.0, 90.0, 400.0])
    out, mask = uncensor(meter, s_hat, mccb, ucfg)
    assert mask[0, 1, 10:16].all() and not mask[0, 1, :10].any() and not mask[0, 1, 16:].any()
    assert np.allclose(out[0, 1, 10:16], 150.0)
    assert out[0, 1, 16] == 165.0
    assert not mask[0, 0].any() and not mask[0, 2].any()
    assert not mask[1].any()
    assert not mask[2].any()
    np.testing.assert_array_equal(np.isnan(out), np.isnan(meter))


def test_simple_rules_fall_back_to_the_quarterly_reading_without_enough_meter_data(
        small: tuple[World, TruthRun]) -> None:
    w, truth = small
    obs = observe(w, truth, DataConfig("D0"))
    q, _ = score_q(w, obs)
    s = score_s(w, obs)
    np.testing.assert_allclose(s[~obs.metered], q[~obs.metered])
    vs = obs.valid_share(28)
    poor = obs.metered & (vs < 0.5)
    np.testing.assert_allclose(s[poor], q[poor])


# ------------------------------------------------------------------------------------------------ field rule (A6)
def _snap(w: World, i: int, per_cp: np.ndarray) -> np.ndarray:
    return np.where(w.valid[i], per_cp, 0.0)


def test_field_rule_rebalance_transfer_augment_watch(small: tuple[World, TruthRun]) -> None:
    w, truth = small
    obs = observe(w, truth, DataConfig("D0"))
    acfg = ActionConfig()
    i = int(np.flatnonzero(w.n_circ == 2)[0])
    setv, ifl = float(w.mccb_set[i]), float(w.i_fl[i])
    uneven = np.zeros((3, 3))
    uneven[:, 0], uneven[:, 1] = 0.95 * setv, 0.40 * setv      # 95% on one circuit; even split 67.5%
    assert decide(i, _snap(w, i, uneven), w, obs, acfg).kind == "rebalance"
    light = np.full((3, 3), 0.3 * setv)
    assert decide(i, _snap(w, i, light), w, obs, acfg).kind == "watch"
    heavy = np.full((3, 3), 0.55 * ifl)                         # phase 110% of full load, circuits even
    d = decide(i, _snap(w, i, heavy), w, obs, acfg)
    assert d.kind in ("tie", "link", "augment")
    if d.kind == "augment":
        assert d.capex == acfg.costs.aug_cost(int(w.kva[i])) and d.cost == 0.0
    no_nb = replace(w, neighbours=[[] for _ in range(w.n)])
    d2 = decide(i, _snap(w, i, heavy), no_nb, obs, acfg)
    assert d2.kind == "augment"


def test_transfers_never_overload_the_receiver(small: tuple[World, TruthRun]) -> None:
    w, truth = small
    obs = observe(w, truth, DataConfig("D0"))
    acfg = ActionConfig()
    rng = np.random.default_rng(7)
    seen = 0
    for _ in range(300):
        i = int(rng.integers(w.n))
        snap = _snap(w, i, rng.uniform(0.2, 1.3, (3, 3)) * float(w.mccb_set[i]))
        d = decide(i, snap, w, obs, acfg)
        if d.kind not in ("tie", "link"):
            continue
        seen += 1
        ph_j, cp_j = receiver_estimate(w, obs, d.receiver)
        moved = d.share * snap[:, d.circuit]
        assert np.all(ph_j + moved <= acfg.recv_max * float(w.i_fl[d.receiver]) + 1e-6)
        assert np.all(cp_j[:, d.recv_circuit] + moved <= acfg.recv_max * float(w.mccb_set[d.receiver]) + 1e-6)
        assert 0.10 - 1e-9 <= d.share <= acfg.share_max + 1e-9
        assert d.cost == decision_cost(d.kind, d.length_km, acfg.costs)
    assert seen > 0


def test_costs_are_the_registered_ones() -> None:
    c = Costs()
    assert (c.visit, c.rebalance, c.tie_transfer, c.link_fixed, c.link_per_km) == (2500, 8000, 5000, 10000, 333200)
    assert decision_cost("link", 0.25, c) == pytest.approx(10000 + 333200 * 0.25)
    assert decision_cost("augment", 0.0, c) == 0.0 and decision_cost("watch", 0.0, c) == 0.0
    assert (c.aug_cost(63), c.aug_cost(100), c.aug_cost(200)) == (234500, 419600, 344500)
    assert COSTS_DPR.link_per_km == 469100 and COSTS_DPR.aug_cost(100) == 590600
    assert EconConfig().delta_k(2500) == 2 and EconConfig(15000).delta_k(2500) == 6
    assert EconConfig(5000).delta_k(1500) == 4 and EconConfig(5000).delta_k(4000) == 2


# ------------------------------------------------------------------------------------------------ no false benefits
def test_visits_alone_and_deferred_work_change_nothing(small: tuple[World, TruthRun]) -> None:
    w, truth = small
    obs = observe(w, truth, DataConfig("D0"))
    plan = baseline_ranking("S", w, obs).visit_order
    for acfg in (ActionConfig(budget=0.0), ActionConfig(corrective_enabled=False)):
        recs = plan_records(w, obs, plan, acfg)
        assert len(recs) == acfg.k and not any(r.executed for r in recs)
        out = apply_records(w, truth, recs, acfg)
        np.testing.assert_array_equal(out.cih_gap, truth.horizon.cih_gap)
        np.testing.assert_array_equal(out.cih_all, truth.horizon.cih_all)
        assert out.summary(truth.horizon)["avoided_gap_cih"] == 0.0
    deferred = plan_records(w, obs, plan, ActionConfig(budget=0.0))
    assert all(r.deferred for r in deferred if r.decision.kind in ("rebalance", "tie", "link"))


def test_augmentation_never_completes_inside_the_horizon(small: tuple[World, TruthRun]) -> None:
    w, truth = small
    obs = observe(w, truth, DataConfig("D0"))
    i = int(np.argmax(w.rho))
    snap = np.where(w.valid[i], 0.6 * float(w.i_fl[i]), 0.0)
    acfg = ActionConfig()
    no_nb = replace(w, neighbours=[[] for _ in range(w.n)])
    assert decide(i, snap, no_nb, obs, acfg).kind == "augment"
    import urjasetu.flex4.actions as act

    orig = act.visit_snapshot
    try:
        act.visit_snapshot = lambda world, dt, day, clamp_noise=0.02: snap  # type: ignore[assignment]
        recs = plan_records(no_nb, obs, [i], acfg)
        assert recs[0].decision.kind == "augment" and not recs[0].executed and not recs[0].effective
        assert recs[0].lead >= 60
        out = apply_records(no_nb, truth, recs, acfg)
        np.testing.assert_array_equal(out.cih_all, truth.horizon.cih_all)
        with pytest.raises(AssertionError, match="augmentation"):
            plan_records(no_nb, obs, [i], replace(acfg, lead_aug=(5, 5)))
    finally:
        act.visit_snapshot = orig


def test_rebalancing_changes_only_the_represented_shares(small: tuple[World, TruthRun]) -> None:
    w, truth = small
    obs = observe(w, truth, DataConfig("D0"))
    acfg = ActionConfig()
    i = int(np.argmax([np.abs(w.c[j] - w.c[j].mean()).max() for j in range(w.n)]))
    import urjasetu.flex4.actions as act

    recs = plan_records(w, obs, [i], acfg)
    recs[0].decision = Decision("rebalance", cost=acfg.costs.rebalance)
    recs[0].executed, recs[0].lead = True, 3
    s = (recs[0].visit_day + 3) * 96 + 44
    recs[0].planned, recs[0].done_block, recs[0].effective = (s, s + 4), s + 4, True
    captured: dict[str, np.ndarray] = {}
    orig = act.simulate

    def spy(fn, T, t_offset, dev, n_cp, valid, shed, wext, **kw):
        captured["dem"] = np.stack([fn(t) for t in range(T)], axis=-1)
        return orig(fn, T, t_offset, dev, n_cp, valid, shed, wext, **kw)

    act.simulate = spy  # type: ignore[assignment]
    try:
        out = apply_records(w, truth, recs, acfg)
    finally:
        act.simulate = orig
    dem = captured["dem"][0]                                   # (3, 3, H) after the change
    true = np.asarray(w.demand[i][..., w.t0:], dtype=float)
    tb = recs[0].done_block - w.t0
    np.testing.assert_allclose(dem[..., :tb], true[..., :tb], rtol=1e-6)
    # the DT's total load over the horizon is unchanged; only its split over circuit-phases moves toward equal
    assert float(dem[..., tb:].sum()) == pytest.approx(float(true[..., tb:].sum()), rel=1e-4)
    spread_before = np.ptp(true[..., tb:].mean(axis=-1)[w.valid[i]])
    spread_after = np.ptp(dem[..., tb:].mean(axis=-1)[w.valid[i]])
    assert spread_after == pytest.approx(0.3 * spread_before, rel=0.05)
    assert set(out.affected.tolist()) == {i}
    assert out.cih_planned[i] > 0.0                             # the planned outage is counted


def test_every_method_gets_the_same_visits_budget_and_rule(small: tuple[World, TruthRun]) -> None:
    w, truth = small
    acfgs = {"base": ActionConfig(k=6, budget=50_000.0)}
    res = evaluate(w, truth, DataConfig("D0"), UrjaConfig(replays=8), acfgs, detail=True)
    for m in METHODS:
        o = res["outcome"]["base"][m]
        assert o["spend_visits"] == 6 * 2500.0
        assert o["spend_corrective"] <= 50_000.0 + 1e-6
        assert sum(o["mix"].values()) + o["deferred"] == 6
        assert o["capex_proposed"] >= 0.0
    assert set(res["rank"]) == set(METHODS)
    assert res["urja"]["reasons_ok"]


def test_isolated_benefits_are_realised_single_dt_changes(small: tuple[World, TruthRun]) -> None:
    w, truth = small
    obs = observe(w, truth, DataConfig("D0"))
    benefit, decs = isolated_benefits(w, truth, obs, ActionConfig())
    assert benefit.shape == (w.n,) and len(decs) == w.n
    for i in range(w.n):
        if decs[i].kind not in ("rebalance", "tie", "link"):
            assert benefit[i] == 0.0


# ------------------------------------------------------------------------------------------------ metrics (A7, A10)
def test_ranking_metrics_on_a_hand_example() -> None:
    order = np.array([3, 0, 4, 1, 2, 5])
    y = np.array([True, False, False, True, True, False])
    gain = np.array([10.0, 0.0, 0.0, 100.0, 5.0, 0.0])
    crit = gain >= 88
    r = ranking_metrics(order, y, gain, crit, 2)
    assert r["p_at_k"] == 1.0 and r["r_at_k"] == pytest.approx(2 / 3) and r["missed_critical"] == 0.0
    assert r["fpr_at_k"] == 0.0
    ideal = 100 + 10 / math.log2(3)
    assert r["ndcg_at_k"] == pytest.approx((100 + 10 / math.log2(3)) / ideal)
    assert r["ap"] == pytest.approx((1 + 1 + 3 / 3) / 3)
    r1 = ranking_metrics(np.array([0, 1, 2, 3, 4, 5]), y, gain, crit, 2)
    assert r1["missed_critical"] == 1.0 and r1["p_at_k"] == 0.5
    assert brier(np.array([1.0, 0.0]), np.array([1, 0])) == 0.0
    assert brier_skill(np.array([0.5, 0.5]), np.array([1, 0]), 0.5) == pytest.approx(0.0)
    assert top_k_jaccard(np.array([1, 2, 3]), np.array([3, 2, 1]), 3) == 1.0
    assert kendall_tau(np.arange(5), np.arange(5)) == 1.0 and kendall_tau(np.arange(5), np.arange(5)[::-1]) == -1.0


def test_verdict_rules() -> None:
    idx = boot_index(40)
    assert idx.shape == (10_000, 40) and np.array_equal(idx, boot_index(40))
    assert d28(np.full(40, 0.2), 1 / 12, idx)["verdict"] == "PASS"
    assert d28(np.full(40, -0.1), 1 / 12, idx)["verdict"] == "FAIL"
    assert d28(np.full(40, 0.05), 1 / 12, idx)["verdict"] == "FAIL"          # CI upper bound below the threshold
    mixed = np.r_[np.full(20, 0.25), np.full(20, -0.15)]
    assert d28(mixed, 1 / 12, idx)["verdict"] == "INCONCLUSIVE"
    assert level(np.full(40, 0.6), 0.5, idx)["verdict"] == "PASS"
    assert level(np.full(40, 0.4), 0.5, idx)["verdict"] == "FAIL"
    assert noninferior(np.zeros(40), 0.5, idx)["verdict"] == "PASS"
    assert noninferior(np.full(40, 1.0), 0.5, idx)["verdict"] == "FAIL"
    assert limit(1.2, 1.2)["verdict"] == "PASS" and limit(1.3, 1.2)["verdict"] == "FAIL"
    assert combine(["PASS", "PASS"]) == "PASS" and combine(["PASS", "INCONCLUSIVE"]) == "INCONCLUSIVE"
    assert combine(["INCONCLUSIVE", "FAIL"]) == "FAIL"
    mean, lo, hi = ci_mean(np.arange(40.0), idx)
    assert lo < mean < hi


def test_greedy_plan_respects_k_and_budget() -> None:
    benefit = np.array([5.0, 9.0, 0.0, 7.0, 3.0])
    cost = np.array([1.0, 10.0, 0.0, 2.0, 1.0])
    plan = greedy_plan(benefit, cost, np.array([2, 4, 3, 1, 0]), ActionConfig(k=2, budget=4.0))
    assert plan[:2].tolist() == [3, 0] and sorted(plan.tolist()) == [0, 1, 2, 3, 4]


# ------------------------------------------------------------------------------------------------ gate (A8-A10)
def test_gate_thresholds_are_the_registered_ones() -> None:
    assert pytest.approx(1 / 12) == gate_mod.DELTA_R and gate_mod.DELTA_O == 44.0
    assert (gate_mod.NI_MARGIN, gate_mod.THETA_FALSE_ALERTS, gate_mod.HARM_MAX) == (0.5, 0.5, 1.2)
    assert (gate_mod.RECEIVER_HARM_MAX, gate_mod.THETA_FAIR, gate_mod.DELTA_K, gate_mod.DELTA_B) == (0.10, 0.8, 2, 5000)
    assert gate_mod.N1_P_MAX == 0.05
    av = action_variants(ActionConfig())
    assert av["K+2"].k == 14 and av["B+5000"].budget == 305_000.0 and av["DPR"].costs == COSTS_DPR
    names = [c.name for c in contexts(0.7, ("primary", "truth", "data", "control"))]
    assert names[:7] == [f"primary/D{i}" for i in range(7)]
    for n in ("truth/surge_none", "data/cov35-D5", "data/lowstress-D0", "control/N1", "control/N8b"):
        assert n in names


def _fake_context(p: dict[str, float], avoided: dict[str, float], seed_noise: float) -> dict[str, object]:
    rank = {m: {"k12": {"p_at_k": p.get(m, 0.2) + seed_noise, "missed_critical": 1.0, "tp": 12 * p.get(m, 0.2),
                        "positives": 18.0}} for m in METHODS}
    out = {m: {"avoided_gap_cih": avoided.get(m, 0.0) + 10 * seed_noise, "avoided_all_cih": 100.0,
               "harmed_dts": 0, "transfers_executed": 1, "transfers_effective": 1, "receiver_harm": 0,
               "capex_proposed": 0.0, "spend_corrective": 1000.0} for m in METHODS}
    groups = {"U": {"area:dense_li": {"tp": 4, "positives": 6}}}
    return {"rank": rank, "outcome": {"base": out, "K+2": out, "B+5000": out}, "no_action": {"prevalence": 0.15},
            "urja": {"brier": 0.05, "reasons_ok": True}, "groups": groups}


def test_gate_passes_only_when_every_criterion_holds() -> None:
    p = {m: 0.5 for m in BASELINES} | {"U": 0.8}
    a = {m: 100.0 for m in BASELINES} | {"U": 300.0}
    rs = [{"seed": s, "contexts": {d: _fake_context(p, a, 0.01 * (s % 3)) for d in ("primary/D0", "primary/D4",
                                                                                    "primary/D5")}}
          for s in range(30)]
    g = gate_mod.gate(rs, pi=0.15)
    v = g["verdicts"]
    assert v["G-R1"] == "PASS" and v["G-R2"] == "PASS" and v["G-O1"] == "PASS" and v["G-R4"] == "PASS"
    assert v["G-O3"] == "INCONCLUSIVE"                         # controls missing: never a silent PASS
    assert g["claim"] == "INCONCLUSIVE"
    p_bad = p | {"H": 0.85}
    rs_bad = [{"seed": s, "contexts": {d: _fake_context(p_bad, a, 0.01 * (s % 3)) for d in ("primary/D0",
                                                                                            "primary/D4",
                                                                                            "primary/D5")}}
              for s in range(30)]
    g2 = gate_mod.gate(rs_bad, pi=0.15)
    assert g2["verdicts"]["G-R1"] == "FAIL" and g2["claim"] == "FAIL"
    assert g2["classification"]["label"].startswith("not supported")
    assert g2["classification"]["best_transparent_ranking"] == "H"


# ------------------------------------------------------------------------------------------------ CLI, manifests
def test_holdout_cli_refuses_without_confirmation_and_before_registration(capsys: pytest.CaptureFixture[str]) -> None:
    from urjasetu.flex4 import cli

    assert cli.main(["holdout"]) == 2
    err = capsys.readouterr().err
    assert "refusing" in err
    reg = cli.registered_fingerprint()
    assert reg is None or reg == code_fingerprint4()           # after Part B the engine must match it


def test_holdout_cli_refuses_once_a_result_is_published(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                        capsys: pytest.CaptureFixture[str]) -> None:
    """The run-once guard also holds in a fresh clone, where runs/ is empty: a published summary blocks a re-run.
    Both guards point at temporary stand-ins, and the refusal comes before any other check or computation."""
    from urjasetu.flex4 import cli

    published = tmp_path / "flex4_holdout_summary.json"
    published.write_text("{}")
    monkeypatch.setattr(cli, "PUBLISHED_HOLDOUT", published)
    monkeypatch.setattr(cli, "previous_holdout", lambda root=None: None)      # as in a fresh clone
    assert cli.main(["holdout", "--confirm-holdout"]) == 2
    assert "already published" in capsys.readouterr().err


def test_run_manifests_record_hashes_and_publish_verifies_them(tmp_path: Path) -> None:
    from urjasetu.flex4 import cli

    cal = {"ok": True, "rho_med": 0.7, "history": []}
    path = cli.write_outputs({"calibration.json": cal}, cli.CALIBRATION_TAG, versions4(), {"purpose": "calibration"},
                             root=tmp_path)
    mf = json.loads((path / "MANIFEST.json").read_text())
    assert mf["label"] == SIMULATION_LABEL and mf["tag"] == cli.CALIBRATION_TAG
    assert set(mf["files"]) == {"calibration.json"} and len(mf["files"]["calibration.json"]["sha256"]) == 64
    body = json.loads(cli.publish(str(path), "calibration"))
    assert body["calibration"]["rho_med"] == 0.7 and body["source"]["file_check"] == "manifest SHA-256 verified"
    (path / "calibration.json").chmod(0o644)
    (path / "calibration.json").write_text(json.dumps({"ok": True, "rho_med": 0.9}))
    with pytest.raises(ValueError):
        cli.publish(str(path), "calibration")
    with pytest.raises(ValueError):
        cli.publish(str(path), "dev")
