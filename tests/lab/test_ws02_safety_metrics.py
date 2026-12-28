"""WS-02 safety measurement and WS-01 post-hoc metrics: invariants, derivation validation, R0 null control, scenario
tests T-SC-01/02/04/05/06, property tests and targeted mutation tests (Stage 4 v1.3, 02 sections A-B, 05 section 7).
Everything is SIMULATED on SYNTHETIC data; nothing here changes the engine."""

from __future__ import annotations

import copy
from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import first_scenario, small_cfg
from urjasetu.lab import safety_metrics as sm
from urjasetu.lab.config import ScenarioConfig
from urjasetu.lab.measure import measure_pair
from urjasetu.lab.metrics import (
    L_MAINS_ABSENT,
    L_OVERRUN,
    PROGRAMME_ACTION,
    compute,
    flat,
    null_control_violations,
    true_reserve_soc,
    validate,
)
from urjasetu.lab.orchestration import execute_pair


def run_all(cfg: ScenarioConfig) -> dict[str, Any]:
    p = execute_pair(cfg)
    m, pd_ = compute(cfg, p.world, p.base, p.urja)
    s = sm.compute(cfg, p.world, p.base, p.urja, pd_)
    return {"pair": p, "m": m, "pd": pd_, "s": s, "legacy": measure_pair(cfg, p.world, p.base, p.urja)}


@pytest.fixture(scope="module")
def default_run(cfg: ScenarioConfig) -> dict[str, Any]:
    return run_all(cfg)


FORGET_CFG = dict(fleet={"mechanism_mix": {"EP1": 1.0, "EP2": 0.0, "EP3": 0.0, "EP4": 0.0}},
                  devices={"ep1_compliance": 1.0, "ep1_forget_reconnect": 1.0},
                  grid={"exogenous_outage_rate_per_dt_day": 0.0})


@pytest.fixture(scope="module")
def forget_run() -> dict[str, Any]:
    return run_all(small_cfg(**FORGET_CFG))


# ------------------------------------------------------------------ derivation validation (02 A.8, checks 1-4)

def test_derivation_reproduces_engine_counters_unrounded(default_run: dict[str, Any]) -> None:
    p, pd_ = default_run["pair"], default_run["pd"]
    for run, der in ((p.base, pd_.base), (p.urja, pd_.urja)):
        v = validate(p.world, run, der)
        assert v["breach_mismatches"] == 0
        assert v["restoration_ep4_count_mismatches"] == 0 and v["restoration_ep3_count_mismatches"] == 0
        assert v["discharge_max_rel_err"] < 1e-5, v
        assert v["charge_ac_max_abs_err_kwh"] < 1e-4, v
        assert v["event_discharge_max_abs_err_kwh"] < 1e-4, v


def test_reserve_formula_matches_engine(default_run: dict[str, Any], cfg: ScenarioConfig) -> None:
    """Every legacy breach flag agrees with SOC_end < r_h - 1e-9 using the reconstructed r_h."""
    recs = default_run["pd"].urja.breach_recon
    r = true_reserve_soc(cfg, default_run["pair"].world)
    assert recs and all(abs(x["reserve"] - r[x["h"]]) == 0 for x in recs)


# ------------------------------------------------------------------ metric invariants

def test_group_sums_reconcile_with_ledger(default_run: dict[str, Any]) -> None:
    g, led = default_run["m"]["groups"], default_run["legacy"]["ledger"]
    total = sum(g[k]["cihh_avoided"] for k in ("NI", "INP", "P"))
    assert total == pytest.approx(led["avoided"]["critical_interruption_household_hours"])
    for k, name in (("P", "participants"), ("INP", "inverter_non_participants"), ("NI", "no_inverter_homes")):
        assert g[k]["critical_kwh_avoided"] == pytest.approx(led["by_group"][name]["critical_unserved_avoided_kwh"])
        assert g[k]["unserved_kwh_avoided"] == pytest.approx(led["by_group"][name]["unserved_avoided_kwh"])


def test_participant_harm_matches_ledger_criterion(default_run: dict[str, Any]) -> None:
    p, led = default_run["m"]["participants"], default_run["legacy"]["ledger"]
    assert p["harmed_kwh_criterion"] == led["risk"]["participants_with_more_critical_unserved"]
    assert p["added_critical_kwh"] == pytest.approx(led["risk"]["participant_added_critical_unserved_kwh"])


def test_energy_decomposition_identity_and_legacy_agreement(default_run: dict[str, Any]) -> None:
    e, led = default_run["m"]["energy"], default_run["legacy"]["ledger"]
    assert e["decomposition_residual_kwh"] == pytest.approx(0.0, abs=1e-6)
    assert e["net_import_change_both_energised_kwh"] == pytest.approx(led["flexibility"]["net_import_change_kwh"])
    assert e["gid_pos_nonevent_both_kwh"] == pytest.approx(led["flexibility"]["rebound_extra_import_kwh"])


def test_s01_equals_legacy_and_strata_partition(default_run: dict[str, Any]) -> None:
    s, led = default_run["s"], default_run["legacy"]["ledger"]
    assert s["s01_event_end"]["violations"] == led["risk"]["reserve_breaches"]
    strata = s["s09_rates"]["strata"].values()
    assert sum(x["acted"] for x in strata) == s["s01_event_end"]["acted"]
    assert sum(x["called"] for x in strata) == s["s01_event_end"]["called"] == len(default_run["pair"].urja.outcomes)
    for x in strata:  # raw numerator and denominator always next to the rate
        assert {"acted", "called", "s01_violations"} <= set(x)


def test_heuristic_labels_partition_paired_excess(default_run: dict[str, Any]) -> None:
    s5 = default_run["s"]["s05_paired_exposure"]
    for counts in s5["heuristic_labels"].values():
        assert sum(counts.values()) == s5["paired_excess_blocks"]
    assert "HEURISTIC" in s5["heuristic_labels_status"]
    assert any("not a causal" in c or "not causal" in c for c in default_run["s"]["caveats"])


def test_identical_runs_give_zero_paired_metrics(cfg: ScenarioConfig, runs) -> None:  # type: ignore[no-untyped-def]
    base, _ = runs
    from urjasetu.lab.synth import make_world

    world = make_world(cfg)
    m, pd_ = compute(cfg, world, base, base)
    s = sm.compute(cfg, world, base, base, pd_)
    f, fs = flat(m), sm.flat(s)
    for k in ("m_energy_total_import_change_kwh", "m_backup_deficit_integral_kwh_h", "m_grp_P_cihh_avoided"):
        assert f[k] == 0
    for k in ("s05_paired_excess_blocks", "s05_paired_relieved_blocks", "s08_cutoff_episodes_urja_only"):
        assert fs[k] == 0


# ------------------------------------------------------------------ R0 null control (04 section 2.3, REQ-EXP-03)

R0_CFG = dict(dispatch={"trigger_loading": 2.0, "restoration_stagger": False}, grid={"shortfall_announced_prob": 0.0})


def _null(r: dict[str, Any]) -> list[str]:
    p, led = r["pair"], r["legacy"]
    return null_control_violations(p.base, p.urja, led["ledger"], flat(r["m"]), sm.flat(r["s"]), led["econ"])


def test_r0_null_control_is_exactly_baseline() -> None:
    """Executed confirmation of AF-22: no events and no restoration ramp => U is bitwise identical to B."""
    r = run_all(small_cfg(**R0_CFG))
    assert not r["pair"].urja.outcomes
    assert _null(r) == []
    assert r["pair"].urja.plans  # diagnostic NO_EVENT plan records still exist and are deliberately not compared


def test_null_control_detects_restoration_ramp_and_corruption() -> None:
    r1 = run_all(small_cfg(dispatch={"trigger_loading": 2.0}, grid={"shortfall_announced_prob": 0.0}))
    assert r1["s"]["s04_restoration_ramp"]["ramp_applications"] > 0 and _null(r1)
    r0 = run_all(small_cfg(**R0_CFG))
    r0["pair"].urja.soc[100, 5] += np.float32(1e-3)  # a single corrupted value must be caught
    assert any("soc" in v for v in _null(r0))


# ------------------------------------------------------------------ scenario tests (05 section 7.1)

def _oracle_forget_windows(cfg: ScenarioConfig, p: Any) -> list[tuple[int, int, int]]:
    """Independent re-implementation (no metrics.derive) of engine.py:200-205/310 forget-window semantics."""
    F, T = cfg.devices.ep1_forget_blocks, p.urja.soc.shape[0]
    mains = (p.urja.dt_cause == 0)[:, p.world.pop.dt]
    out = []
    for o in p.urja.outcomes:
        if o.get("forgot"):
            h, t = o["h"], o["actual_end_t"]
            stop = t
            while stop < min(t + F, T) and mains[stop, h]:
                stop += 1
            out.append((h, t, stop))
    return sorted(out)


def _oracle_s02(cfg: ScenarioConfig, p: Any) -> int:
    r = true_reserve_soc(cfg, p.world)
    return sum(1 for h, t, stop in _oracle_forget_windows(cfg, p) if stop > t and p.urja.soc[stop - 1, h] < r[h] - 1e-9)


def test_tsc01_forget_without_outage(forget_run: dict[str, Any]) -> None:
    """T-SC-01: S02 records overrun-end violations that the legacy event-end metric cannot see."""
    p, s = forget_run["pair"], forget_run["s"]
    cfg = small_cfg(**FORGET_CFG)
    assert s["s02_overrun_end"]["forget_windows"] > 0
    assert s["s02_overrun_end"]["windows_ended_by"]["timer"] == s["s02_overrun_end"]["forget_windows"]
    assert s["s02_overrun_end"]["overrun_end_violations"] == _oracle_s02(cfg, p)
    assert s["s02_overrun_end"]["overrun_end_violations"] > forget_run["legacy"]["ledger"]["risk"]["reserve_breaches"]
    assert all((forget_run["pd"].urja.labels[w["t_start"]:w["t_stop"], w["h"]] & L_OVERRUN).all()
               for w in forget_run["pd"].urja.forget_windows)


def test_tsc02_forget_then_outage(forget_run: dict[str, Any]) -> None:
    """T-SC-02: an outage inside the forget window ends the overrun (engine.py:310); S02 is evaluated at that end."""
    w = next(w for w in forget_run["pd"].urja.forget_windows if w["t_start"] % 96 <= 88)
    pop = forget_run["pair"].world.pop
    k, d, b = int(pop.dt[w["h"]]), w["t_start"] // 96, w["t_start"] % 96 + 2
    cfg = small_cfg(**FORGET_CFG, faults={"forced_outages": [(k, d, b, 4)]})
    r = run_all(cfg)
    hit = [x for x in r["pd"].urja.forget_windows if x["h"] == w["h"] and x["t_start"] == w["t_start"]]
    assert hit and hit[0]["ended_by"] == "outage" and hit[0]["blocks"] == 2
    assert r["s"]["s02_overrun_end"]["overrun_end_violations"] == _oracle_s02(cfg, r["pair"])
    assert sorted((x["h"], x["t_start"], x["t_stop"]) for x in r["pd"].urja.forget_windows) == _oracle_forget_windows(cfg, r["pair"])


def _oracle_s04a(p: Any, pd_: Any, L: int) -> tuple[int, float]:
    """Independent S04a. The application list is the derived one (itself validated against the engine's
    RESTORATION_STAGGER audit counts); onsets, energies and the per-(home, onset) de-duplication are recomputed here
    from the engine's raw SOC and cause arrays only, without the metrics module."""
    cfg, pop = p.cfg, p.world.pop
    T = p.urja.soc.shape[0]
    emax = pop.capacity_kwh(cfg.fleet.battery_energy_scale)
    mains = (p.urja.dt_cause == 0)[:, pop.dt]
    soc0 = np.where(emax > 0, 1.0, 0.0)
    e_start_u = np.vstack([soc0[None, :], p.urja.soc[:-1].astype(np.float64)]) * emax
    e_start_b = np.vstack([soc0[None, :], p.base.soc[:-1].astype(np.float64)]) * emax
    seen: dict[tuple[int, int], float] = {}
    homes = {(w["h"], w["t"]): w for w in pd_.urja.ramp_windows if w["kind"] == "restore"}
    homes.update({(w["h"], w["t"]): {**w, "until": w["t_stop"]} for w in pd_.urja.hold_windows})
    for (h, t), w in homes.items():
        stop = min(w["until"] + L, T)
        onset = next((x for x in range(max(t, 1), stop) if not mains[x, h] and mains[x - 1, h]), None)
        if onset is not None:
            seen[(h, onset)] = max(0.0, float(e_start_b[onset, h] - e_start_u[onset, h]))
    return len(seen), sum(seen.values())


def test_tsc04_restoration_ramp_then_second_outage(default_run: dict[str, Any]) -> None:
    """T-SC-04: a restoration ramp followed by a second outage within 3 h gives S04a > 0 (the ramp left the battery
    lower in U than in B at the next onset), matching an independent oracle. The 'reduced with reserve-first' half of
    T-SC-04 needs the WS-03 reserve-first flag and is not testable in WS-02."""
    w = next(w for w in default_run["pd"].urja.ramp_windows if w["kind"] == "restore" and w["t"] % 96 <= 88)
    pop = default_run["pair"].world.pop
    k, d, b = int(pop.dt[w["h"]]), w["t"] // 96, w["t"] % 96 + 3
    r = run_all(small_cfg(faults={"forced_outages": [(k, d, b, 3)]}))
    s4 = r["s"]["s04_restoration_ramp"]
    assert s4["applications_followed_by_outage"] >= 1
    assert s4["deficit_at_next_outage_kwh_sum"] > 0 and s4["deficit_at_next_outage_kwh_max"] > 0
    n, total = _oracle_s04a(r["pair"], r["pd"], sm.RAMP_FOLLOW_BLOCKS)
    assert s4["distinct_next_outages"] == n
    assert s4["deficit_at_next_outage_kwh_sum"] == pytest.approx(total, abs=1e-9)
    v = validate(r["pair"].world, r["pair"].urja, r["pd"].urja)
    assert v["restoration_ep4_count_mismatches"] == 0 and v["breach_mismatches"] == 0


def test_tsc05_estop_mid_event() -> None:
    """T-SC-05: after an e-stop no restoration ramps are applied and the reconstruction still matches the engine."""
    r = run_all(small_cfg(faults={"estop_day": 6, "estop_block": 78}))
    et = r["pair"].urja.estop_time
    assert et is not None
    assert all(w["t"] < et for w in r["pd"].urja.ramp_windows if w["kind"] == "restore")
    v = validate(r["pair"].world, r["pair"].urja, r["pd"].urja)
    assert v["breach_mismatches"] == 0 and v["restoration_ep4_count_mismatches"] == 0
    assert all(o["end_reason"] != "COMMAND_NOT_DELIVERED" for o in r["pd"].urja.acted)


def test_tsc06_comms_outage_commands_not_counted_as_acted() -> None:
    r = run_all(small_cfg(faults={"comms_outage_day": 6, "comms_outage_start_block": 60, "comms_outage_blocks": 30}))
    undelivered = [o for o in r["pair"].urja.outcomes if o["end_reason"] == "COMMAND_NOT_DELIVERED"]
    assert all(o not in r["pd"].urja.acted for o in undelivered)
    assert r["s"]["s01_event_end"]["called"] - r["s"]["s01_event_end"]["acted"] >= len(undelivered)
    v = validate(r["pair"].world, r["pair"].urja, r["pd"].urja)
    assert v["restoration_ep4_count_mismatches"] == 0


# ------------------------------------------------------------------ mutation tests (05 section 7.3)

def test_mutant_m2_deleting_overrun_end_check_is_detected(forget_run: dict[str, Any]) -> None:
    """M2: a measurement that drops the overrun windows reports zero S02, which the independent oracle rejects."""
    cfg = small_cfg(**FORGET_CFG)
    p = forget_run["pair"]
    pd_mut = copy.deepcopy(forget_run["pd"])
    pd_mut.urja.forget_windows = []
    mutated = sm.compute(cfg, p.world, p.base, p.urja, pd_mut)
    assert mutated["s02_overrun_end"]["overrun_end_violations"] != _oracle_s02(cfg, p)


def test_mutant_m9_breach_from_planner_estimate_is_detected() -> None:
    """M9: reading the (biased) planner estimate instead of true SOC disagrees with the engine's breach flags."""
    bias = 0.15

    def shallow_breach(x: dict[str, Any]) -> bool:
        """A TRUE breach within ``bias`` of the reserve: the only kind the biased reading misses (a deeper breach is a
        breach either way, so it cannot tell the mutant apart)."""
        return any(b["soc_end"] < b["reserve"] - 1e-9 <= b["soc_end"] + bias for b in x["pd"].urja.breach_recon)

    r = first_scenario(lambda s: run_all(small_cfg(fleet={"soh_mean": 0.65}, faults={"soc_estimate_bias": bias}, seed=s)),
                       shallow_breach, "a true reserve breach within the planner's SOC bias of the reserve",
                       seeds=tuple(range(4242, 4242 + 32)))
    cfg = r["pair"].cfg
    assert r["pair"].urja.home["reserve_breaches"].sum() > 0, "scenario must contain at least one true breach"
    der = copy.deepcopy(r["pd"].urja)
    bias = cfg.faults.soc_estimate_bias
    for x in der.breach_recon:
        x["breach"] = bool(x["soc_end"] + bias < x["reserve"] - 1e-9)
    assert validate(r["pair"].world, r["pair"].urja, der)["breach_mismatches"] > 0


def test_composition_guard_rejects_crude_pooled_comparison(default_run: dict[str, Any], forget_run: dict[str, Any]) -> None:
    with pytest.raises(sm.CompositionGuardError):
        sm.compare_rates(default_run["s"], forget_run["s"], "crude")
    by = sm.compare_rates(default_run["s"], forget_run["s"], "stratum")
    st = forget_run["s"]["s09_rates"]["strata"]["EP1_LA"]
    assert by["EP1_LA"]["b_num_den"] == (st["viol_events"], st["acted"])  # the PRIMARY (S01 or S02) rate
    assert by["EP1_LA"]["b"] == pytest.approx(1000 * st["viol_events"] / st["acted"])
    with pytest.raises(ValueError):
        sm.compare_rates(default_run["s"], forget_run["s"], "standardised", {"EP1_LA": 0.5})
    with pytest.raises(ValueError):
        sm.compare_rates(default_run["s"], forget_run["s"], "standardised", {"NOPE": 1.0})
    out = sm.compare_rates(default_run["s"], forget_run["s"], "standardised", {"EP1_LA": 1.0})
    assert set(out) == {"weights", "a", "b", "rate"} and out["b"] == pytest.approx(by["EP1_LA"]["b"])


# ------------------------------------------------------------------ property tests

@settings(max_examples=60, deadline=None)
@given(st.integers(1, 60), st.integers(1, 6), st.integers(0, 2**31 - 1), st.sampled_from([0, 3, 48, 96]))
def test_heuristic_labels_always_partition_the_mask(T: int, H: int, seed: int, lookback: int) -> None:
    rng = np.random.default_rng(seed)  # test-data RNG only
    labels = rng.integers(0, 128, size=(T, H)).astype(np.uint8)
    mask = rng.random((T, H)) < 0.5
    counts = sm.heuristic_labels(labels, mask, lookback)
    assert sum(counts.values()) == int(mask.sum())
    assert all(v >= 0 for v in counts.values())


@settings(max_examples=80, deadline=None)
@given(st.lists(st.booleans(), min_size=0, max_size=80))
def test_runs_reconstruct_the_mask(bits: list[bool]) -> None:
    arr = np.array(bits, dtype=bool)
    rebuilt = np.zeros(len(bits), dtype=bool)
    for s, e in sm._runs(arr):
        assert e > s
        rebuilt[s:e] = True
    assert (rebuilt == arr).all()


@settings(max_examples=60, deadline=None)
@given(st.lists(st.tuples(st.integers(0, 20), st.integers(0, 200)), min_size=1, max_size=30))
def test_seed_cluster_ratio_point_is_ratio_of_sums(pairs: list[tuple[int, int]]) -> None:
    nums = [min(a, b) for a, b in pairs]
    dens = [b for _, b in pairs]
    res = sm.seed_cluster_ratio(nums, dens, n_boot=200)
    if sum(dens) > 0:
        assert res["point"] == pytest.approx(sum(nums) / sum(dens))
        if res["ci95"] is not None:
            assert res["ci95"][0] <= res["ci95"][1] + 1e-12
    b = sm.zero_count_upper_bounds([float(d) for d in dens])
    if b["naive_upper"] is not None:  # n > 0: the cluster-conservative bound is never tighter than the naive one
        assert b["n_eff"] <= b["n"] + 1e-9
        assert b["cluster_conservative_upper"] >= b["naive_upper"] - 1e-12
        assert 0 < b["clopper_pearson_upper_n_eff"] <= 1
    else:
        assert b["cluster_conservative_upper"] is None and sum(dens) == 0


@settings(max_examples=60, deadline=None)
@given(st.integers(0, 2**31 - 1), st.integers(1, 30), st.integers(1, 8))
def test_paired_exposure_library_properties(seed: int, T: int, H: int) -> None:
    """Exercises the LIBRARY function sm.paired_exposure (not numpy alone): excess and relieved are disjoint, swapping
    the arms swaps them exactly, identical arms give zero, non-inverter homes never count, and the depth difference is
    positive exactly where U is deeper."""
    rng = np.random.default_rng(seed)  # test-data RNG only
    r = rng.random(H)
    inv = rng.random(H) < 0.8
    su, sb = rng.random((T, H)), rng.random((T, H))
    a = sm.paired_exposure(su, sb, r, inv)
    b = sm.paired_exposure(sb, su, r, inv)
    assert not (a["excess"] & a["relieved"]).any()
    assert (a["excess"] == b["relieved"]).all() and (a["relieved"] == b["excess"]).all()
    assert not a["excess"][:, ~inv].any() and not a["relieved"][:, ~inv].any()
    same = sm.paired_exposure(su, su, r, inv)
    assert not same["excess"].any() and not same["relieved"].any() and not same["excess_depth"].any()
    assert (a["excess"] <= a["below_u"]).all() and (a["relieved"] <= a["below_b"]).all()
    assert ((a["excess_depth"] > 0) == (inv[None, :] & (su < sb) & (su < r[None, :]))).all()


def test_label_bits_are_distinct() -> None:
    bits = [1, 2, 4, 8, 16, 32, L_MAINS_ABSENT]
    assert len(set(bits)) == len(bits) and L_MAINS_ABSENT & PROGRAMME_ACTION == 0


def test_derive_pair_is_pure(default_run: dict[str, Any], cfg: ScenarioConfig) -> None:
    """Measurement never mutates the runs it reads (REQ-MEAS-00), for BOTH arms and the world."""
    p = default_run["pair"]
    snap = {tag: (run.soc.copy(), run.dt_cause.copy(), run.dt_unserved_kwh.copy(),
                  {k: v.copy() for k, v in run.home.items()}, copy.deepcopy(run.outcomes), copy.deepcopy(run.audit))
            for tag, run in (("base", p.base), ("urja", p.urja))}
    world_before = (p.world.season_total_kw.copy(), p.world.season_backed_kw.copy(), p.world.pop.soh.copy())
    _m, pd_ = compute(cfg, p.world, p.base, p.urja)
    sm.compute(cfg, p.world, p.base, p.urja, pd_)
    for tag, run in (("base", p.base), ("urja", p.urja)):
        soc, cause, uns, home, outcomes, audit = snap[tag]
        assert (run.soc == soc).all() and (run.dt_cause == cause).all() and (run.dt_unserved_kwh == uns).all()
        assert all((run.home[k] == v).all() for k, v in home.items())
        assert run.outcomes == outcomes and run.audit == audit
    assert (p.world.season_total_kw == world_before[0]).all() and (p.world.season_backed_kw == world_before[1]).all()
    assert (p.world.pop.soh == world_before[2]).all()
