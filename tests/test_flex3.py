"""Phase 3 (flex-3.0) tests: the seed registry, the frozen v1/v2 engines, and the Phase B diagnosis."""

from __future__ import annotations

import pytest

from urjasetu.flex.experiment import code_fingerprint as v1_fingerprint
from urjasetu.flex2.experiment import code_fingerprint as v2_fingerprint
from urjasetu.flex2.scenarios import named2
from urjasetu.flex3.diagnose import TRIP_VARIANTS, diagnose_seed
from urjasetu.flex3.seeds import DEV_SEEDS, DIAGNOSTIC_SEEDS, HOLDOUT_SEEDS, check_seeds3, forbidden_reason


def test_the_frozen_engines_are_unchanged() -> None:
    assert v1_fingerprint() == "1a7692718da31eec"
    assert v2_fingerprint() == "b7b2498206a6416b"


@pytest.mark.parametrize("seed", [20261125, 20261230, 910001, 910030, 920040, 930001, 941001, 942020, 943040,
                                  949001, 949060])
def test_every_earlier_seed_is_refused_for_every_purpose(seed: int) -> None:
    assert forbidden_reason(seed)
    for purpose in ("diagnostic", "dev", "holdout"):
        with pytest.raises(ValueError, match="forbidden"):
            check_seeds3([seed], purpose)


def test_phase3_purposes_are_disjoint_and_enforced() -> None:
    sets = [set(DIAGNOSTIC_SEEDS), set(DEV_SEEDS), set(HOLDOUT_SEEDS)]
    assert all(not (a & b) for i, a in enumerate(sets) for b in sets[i + 1:])
    assert all(forbidden_reason(s) is None for s in DIAGNOSTIC_SEEDS + DEV_SEEDS + HOLDOUT_SEEDS)
    assert check_seeds3([959001, 959060], "holdout") == [959001, 959060]
    for seed, purpose in ((952001, "holdout"), (959001, "dev"), (951001, "dev"), (952001, "diagnostic")):
        with pytest.raises(ValueError, match="not registered"):
            check_seeds3([seed], purpose)
    with pytest.raises(ValueError):
        check_seeds3([951001], "interactive")


def test_the_diagnosis_classifies_every_trip_and_never_over_attributes_harm() -> None:
    s = diagnose_seed(named2("V8_weak_dt_fixed_roster").model_dump(mode="json"), 951001)
    t = s["trips"]
    assert t["avoided"] - t["added"] == t["baseline"] - t["arm"]
    assert len(s["baseline_trips"]) == t["baseline"] and len(s["added_trips"]) == t["added"]
    assert all(r["class"].split("|")[0] in ("new_trip", "moved_later", "moved_earlier") for r in s["added_trips"])
    assert sum(s["harm_k_by_added_trip_class"].values()) <= s["paired"]["gross_harm_k"] + 1e-9
    assert s["benefit_k_from_avoided_trips"] <= s["paired"]["benefit_k"] + 1e-9
    f = s["funnel"]
    assert f["curtail_act"] <= f["engaged"] <= f["understood"] <= f["delivered"] <= f["sent"] <= f["requested"]
    assert all(r["need_pct"] > -1e-9 for r in s["baseline_trips"])  # every recorded trip was above its threshold


def test_adequate_dts_never_trip_in_the_diagnosis() -> None:
    s = diagnose_seed(named2("V0_canonical_fixed_roster").model_dump(mode="json"), 951002)
    assert s["trips"] == {"baseline": 0, "arm": 0, "avoided": 0, "added": 0}
    assert s["paired"]["effect_k"] == 0.0 and s["paired"]["gross_harm_k"] == 0.0


def test_trip_variants_only_override_named_physics() -> None:
    allowed = {"feeder": {"sustained_overload_ratio", "overload_trip_ratio", "sustained_overload_blocks",
                          "trip_restore_blocks", "cold_load_factor"}, "advisory": {"compliance"}}
    for ov in TRIP_VARIANTS.values():
        for section, fields in ov.items():
            assert set(fields) <= allowed[section]


# ---------------------------------------------------------------- flex-3.0 engine, planning, experiment and gate

import json  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

from urjasetu.flex.world import make_world  # noqa: E402
from urjasetu.flex2.engine import simulate2  # noqa: E402
from urjasetu.flex2.events import plan_events  # noqa: E402
from urjasetu.flex2.household import empty_funnel, make_behaviour, run_funnel  # noqa: E402
from urjasetu.flex2.regimes import scheduled_shedding  # noqa: E402
from urjasetu.flex3.cli import main as cli_main  # noqa: E402
from urjasetu.flex3.cli import registered_fingerprint  # noqa: E402
from urjasetu.flex3.config import (  # noqa: E402
    ARMS3,
    GATE_SCENARIOS,
    Flex3Scenario,
    gate_scenario,
    scenario3_with,
)
from urjasetu.flex3.engine import simulate3  # noqa: E402
from urjasetu.flex3.experiment import cap_violations, code_fingerprint3, run_seed3  # noqa: E402
from urjasetu.flex3.gate import THRESHOLDS3, evaluate_suite  # noqa: E402
from urjasetu.flex3.planning import plan3, restart_guidance  # noqa: E402
from urjasetu.flex3.suite import suite_jobs  # noqa: E402

ARRAYS = ("crit_flag", "crit_kwh", "crit_kwh_rg", "dt_mains", "dt_cause", "dt_sched_off", "dt_load_kw", "dt_prosp_kw",
          "charge_kw", "group_kw", "demand_exo_kw", "demand_kw", "curtailed_kw", "rebound_kw", "soc", "e_end",
          "stored_kwh", "discharged_kwh", "battery_served_kwh", "unserved_kwh", "curtailed_kwh", "rebound_kwh",
          "cf_blocks_outage")
PLAN_FIELDS = ("sys_event", "sys_window", "loc_event", "loc_window", "win", "data_invalid", "dt_data_invalid",
               "fc_dt_loading")


def _setup(name: str, seed: int = 952001, overrides: dict | None = None):  # type: ignore[no-untyped-def]
    sc3 = gate_scenario(name)
    if overrides:
        sc3 = scenario3_with(sc3, overrides)
    sc3 = sc3.with_seed(seed)
    sc = sc3.base
    w = make_world(sc.v1_view())
    beh = make_behaviour(sc, w.fleet, w.season_days)
    sched = scheduled_shedding(sc.regime.mode, w.ctx, w.fault, sc.feeder.n_transformers, sc.regime.dcl_group)
    return sc3, sc, w, beh, sched


def _equal_runs(a, b) -> list[str]:  # type: ignore[no-untyped-def]
    bad = [k for k in ARRAYS if not np.array_equal(getattr(a, k), getattr(b, k))]
    bad += [k for k in ("win_exo_kwh", "win_kwh", "trips", "restorations") if getattr(a, k) != getattr(b, k)]
    return bad


@pytest.mark.parametrize("name", ["P63", "N100-DCL"])
def test_flex3_reproduces_frozen_v2_baseline_and_arm_a_exactly(name: str) -> None:
    sc3, sc, w, beh, sched = _setup(name)
    p2, p3 = plan_events(sc, w), plan3(sc3, w, "broad")
    assert all(np.array_equal(getattr(p2, f), getattr(p3, f)) for f in PLAN_FIELDS)
    g = restart_guidance(sc3, w, p3)
    S, H = w.season_days, w.fleet.n
    b2 = simulate2(sc, w, beh, p2, run_funnel(sc, w.fleet, beh, p2, "baseline"), sched, "baseline")
    b3 = simulate3(sc3, w, beh, p3, empty_funnel(S, H), sched, "baseline", g)
    fa = run_funnel(sc, w.fleet, beh, p2, "curtail")
    a2 = simulate2(sc, w, beh, p2, fa, sched, "curtail")
    a3 = simulate3(sc3, w, beh, p3, fa, sched, "broad", g)
    assert _equal_runs(b2, b3) == [] and _equal_runs(a2, a3) == []


def test_targeted_plan_never_uses_the_statewide_signal_and_messages_only_alerted_dts() -> None:
    sc3, sc, w, beh, _ = _setup("M70")
    p = plan3(sc3, w, "local")
    assert not p.sys_event.any() and (p.sys_window == -1).all()
    f = run_funnel(sc, w.fleet, beh, p, "curtail")
    d_idx, h_idx = np.nonzero(f.sent)
    assert (p.win[d_idx, w.fleet.dt[h_idx], 0] >= 0).all()
    assert not f.requested[:, w.fleet.medical].any() or f.medical_curtail_requests == 0
    r = run_seed3(sc3.model_dump(mode="json"), 952001, ARMS3)
    assert r["baselines_identical"] and r["world_unchanged"]
    assert r["paired"]["forecast_only"]["identical_to_baseline"]
    t = r["arms"]["targeted"]
    if t["messages_total"]:
        assert t["messages_to_lowest_rated_dt"] == t["messages_total"]  # only the 70 kVA DT is ever alerted here
    assert all(v["ok"] for v in r["invariants"].values())
    assert all(abs(p_["bridge"]["closure_kwh"]) <= 1e-6 for p_ in r["paired"].values())


def test_load_specific_advice_changes_only_when_and_how_much_energy_returns() -> None:
    sc3, sc, w, beh, sched = _setup("P63")
    p = plan3(sc3, w, "broad")
    g = restart_guidance(sc3, w, p)
    f = run_funnel(sc, w.fleet, beh, p, "curtail")
    gen = simulate3(sc3, w, beh, p, f, sched, "broad", g)
    spe = simulate3(sc3, w, beh, p, f, sched, "broad_specific", g)
    assert f.curtail_act.any()
    # the same homes cut the same energy in the same blocks: specific content never raises a response or a cut
    assert np.array_equal(gen.curtailed_kw, spe.curtailed_kw) and np.array_equal(gen.curtailed_kwh, spe.curtailed_kwh)
    assert spe.rebound_kwh.sum() > gen.rebound_kwh.sum()  # more of it comes back (deferred tasks still get done)
    share = sc3.assumptions.specific_return_share
    assert spe.rebound_kwh.sum() <= share * spe.curtailed_kwh.sum() + 1e-6
    c = spe.counters
    assert abs(spe.curtailed_kwh.sum() - spe.rebound_kwh.sum() - c["forgone_kwh"] - c["pending_kwh"]) <= 1e-6
    assert c["returned_at_advised_time_kwh"] > 0
    # advised restarts never come before the window ends
    for d in range(w.season_days):
        for k in range(p.win.shape[1]):
            if p.win[d, k, 0] >= 0:
                assert g.restart_block[d, k] >= p.win[d, k, 1]
            else:
                assert g.restart_block[d, k] == -1


def test_operator_support_changes_only_restoration_on_alerted_dt_days() -> None:
    sc3, _sc, w, beh, sched = _setup("P63")
    p = plan3(sc3, w, "local")
    g = restart_guidance(sc3, w, p)
    S, H = w.season_days, w.fleet.n
    base = simulate3(sc3, w, beh, p, empty_funnel(S, H), sched, "baseline", g)
    same = scenario3_with(gate_scenario("P63"), {"assumptions": {"operator_restore_blocks": 4}}).with_seed(952001)
    op_same = simulate3(same, w, beh, p, empty_funnel(S, H), sched, "operator_support", g)
    assert _equal_runs(base, op_same) == []  # restoring in the v2 time is the baseline
    op = simulate3(sc3, w, beh, p, empty_funnel(S, H), sched, "operator_support", g)
    assert op.curtailed_kwh.sum() == 0.0 and np.array_equal(op.dt_sched_off, base.dt_sched_off)
    first_diff = int(np.argmax((op.dt_cause != base.dt_cause).any(axis=1)))
    d, b = divmod(first_diff, 96)
    k = int(np.argmax(op.dt_cause[first_diff] != base.dt_cause[first_diff]))
    assert p.loc_event[d, k] and b >= p.send_block


def test_flex3_refuses_quota_rules_and_bad_ratings() -> None:
    q = named2("V1_quota_credit_hypothetical")
    with pytest.raises(ValueError, match="quota"):
        Flex3Scenario(name="x", base=q)
    with pytest.raises(ValueError, match="one rating per DT"):
        Flex3Scenario(name="x", base=named2("V0"), dt_ratings_kva=(70.0, 100.0))
    m = GATE_SCENARIOS["M70"]
    assert m.ratings_kw().tolist() == [63.0, 90.0, 90.0, 90.0] and not m.uniform_rating()
    assert GATE_SCENARIOS["P63"].ratings_kw().tolist() == [56.7] * 4


def test_cap_violations_counts_rolling_windows() -> None:
    sent = np.zeros((30, 2), dtype=bool)
    sent[[0, 3, 6], 0] = True               # 3 in 7 days: allowed
    sent[[0, 2, 4, 6], 1] = True            # 4 in 7 days: one violating window
    assert cap_violations(sent[:, :1], 3, 8) == 0
    assert cap_violations(sent[:, 1:], 3, 8) == 1
    many = np.zeros((30, 1), dtype=bool)
    many[::3] = True                        # 10 in 30 days
    assert cap_violations(many, 7, 8) == 1


def test_suite_uses_only_registered_seeds() -> None:
    for purpose, lo, hi in (("dev", 952001, 952040), ("holdout", 959001, 959060)):
        for j in suite_jobs(purpose):
            assert all(lo <= s <= hi and forbidden_reason(s) is None for s in j["seeds"])
            if purpose == "holdout":
                long = j["group"] == "gate" and j["key"] in ("P63", "P70")
                assert len(j["seeds"]) == (60 if long else 30)


def test_holdout_cli_refuses_without_confirmation() -> None:
    assert cli_main(["holdout"]) == 2


def test_gate_thresholds_are_the_registered_ones() -> None:
    doc = (Path(__file__).resolve().parents[1] / "docs" / "phase3" / "02_PROTOCOL_V3_AND_DECISION_GATE.md").read_text()
    assert "₹50" in doc and "≥ 90%" in doc and "2.0%" in doc and "≤ 1.0 h" in doc
    assert THRESHOLDS3["G7_max_inr_per_avoided_h"] == 50.0 and THRESHOLDS3["G8_min_weak_dt_share"] == 0.90
    assert THRESHOLDS3["G1_min_rel_effect"] == 0.01 and THRESHOLDS3["G3_min_rel_effect"] == 0.005
    assert THRESHOLDS3["G2_max_harm_to_benefit"] == 0.10 and THRESHOLDS3["G5_min_window_reduction_pct"] == 2.0
    fp = registered_fingerprint()  # once 02 Part B registers it, any later engine change must fail here
    assert fp is None or fp == code_fingerprint3()


def _fake_summary(effect: float, base: float, harm: float = 0.0, win: float = 3.0, cost: float = 10.0,
                  msgs_share: float | None = 1.0, msgs_pm: float = 0.0) -> dict:
    stat = {"mean": effect, "ci95": [effect * 0.8, effect * 1.2], "min": effect, "max": effect}
    return {"improvement_k": stat, "clhi_rg_k_baseline_mean": base, "relative_improvement": effect / base,
            "benefit_k_mean": effect + harm, "gross_harm_k_mean": harm,
            "harm_to_benefit": harm / (effect + harm) if effect + harm > 0 else None,
            "trip_change": {"mean": -1.0}, "over_rating_common_change": {"mean": 0.0}, "harmed_share_mean": 0.0,
            "battery_side_harm_seeds_share": 0.0, "effect_by_segment_k": {"LOW": effect, "MIDDLE": effect,
                                                                           "HIGHER": effect},
            "max_household_net_loss_h": 0.0, "medical_curtailment_requests_total": 0, "cap_violations_total": 0,
            "window_demand_reduction_pct": {"mean": win, "ci95": [win * 0.8, win * 1.2]},
            "cost_per_avoided_h": cost, "cost_per_avoided_h_ci95": [cost, cost], "annual_cost_inr_mean": 1.0,
            "annual_avoided_h_mean": 1.0, "scheduled_shedding_identical_all": True, "identical_to_baseline_all": True,
            "bridge_closure_max_abs_kwh": 0.0, "invariants_ok_all": True,
            "messages_to_lowest_rated_dt_share": msgs_share, "messages_per_home_month_mean": msgs_pm}


def _fake_suite(arm_p63: dict) -> dict:
    zero = _fake_summary(0.0, 1000.0, win=0.0, cost=None)  # type: ignore[arg-type]
    arms = ("forecast_only", "broad", "broad_specific", "targeted", "targeted_specific", "operator_support")

    def res(name: str, special: dict | None = None) -> dict:
        return {"summary": {a: (special if (special is not None and a == "targeted") else zero) for a in arms}}

    gate = {n: res(n) for n in ("P70", "M70", "N100", "N100-DCL")}
    gate["P63"] = res("P63", arm_p63)
    comp = {"P63": {"0.10": res("P63", _fake_summary(80.0, 10000.0))}}
    tv = {"P63": {"slower": res("P63", _fake_summary(100.0, 10000.0)),
                  "fuse_like": res("P63", _fake_summary(100.0, 10000.0))}}
    return {"gate": gate, "compliance": comp, "trip_variants": tv, "operator_pessimistic": {}, "sensitivities": {}}


def test_gate_evaluator_passes_only_when_every_criterion_holds() -> None:
    good = _fake_summary(200.0, 10000.0)
    ev = evaluate_suite(_fake_suite(good))
    assert ev["household_arms"]["targeted"]["status"] == "PASS"
    assert ev["selected_household_arm"] == "targeted"
    for bad, why in ((_fake_summary(200.0, 10000.0, harm=30.0), "G-2"),
                     (_fake_summary(200.0, 10000.0, win=1.0), "G5b"),
                     (_fake_summary(200.0, 10000.0, cost=60.0), "G7"),
                     (_fake_summary(50.0, 10000.0), "G1")):
        r = evaluate_suite(_fake_suite(bad))["household_arms"]["targeted"]
        assert r["status"] == "FAIL" and any(why in f for f in r["failed_criteria"])
    assert json.dumps(ev, default=float)


def test_limiter_decomposition_is_dev_only_and_policy_rows_touch_only_policy() -> None:
    from urjasetu.flex3.config import Phase3Policy
    from urjasetu.flex3.limiters import LIMITER_VARIANTS, limiter_decomposition

    with pytest.raises(ValueError):
        limiter_decomposition(seeds=[HOLDOUT_SEEDS[0]], variants=["registered"], workers=1)
    for name, (kind, ov) in LIMITER_VARIANTS.items():
        if kind == "policy":
            assert set(ov) == {"policy"} and set(ov["policy"]) <= set(Phase3Policy.model_fields), name
        else:
            assert "policy" not in ov and "assumptions" not in ov, name
    res = limiter_decomposition(seeds=[DEV_SEEDS[0]], variants=["registered", "cut_always_0.35"], scenarios=["P63"],
                                arms=["targeted"], workers=1)
    direct = run_seed3(gate_scenario("P63").model_dump(mode="json"), DEV_SEEDS[0], ("targeted",))
    reg = res["rows"]["P63"]["registered"]["arms"]["targeted"]
    assert reg["effect_k"] == pytest.approx(direct["paired"]["targeted"]["effect_k"])
    assert reg["window_demand_reduction_pct"] == pytest.approx(direct["paired"]["targeted"]["window_demand_reduction_pct"])
    big = res["rows"]["P63"]["cut_always_0.35"]["arms"]["targeted"]
    assert big["window_demand_reduction_pct"] > reg["window_demand_reduction_pct"]


def test_run_manifests_record_hashes_and_publish_checks_pre_fix_runs(tmp_path: Path) -> None:
    """02 B8: write_outputs once replaced SafeDir's per-file hashes with a list of names. A new run must hash-verify;
    a names-only run publishes only on request, only if its derived files agree, and with hashes labelled post hoc."""
    import hashlib

    from urjasetu.flex3.cli import headline, publish, write_outputs
    from urjasetu.lab.safe_io import new_output_dir, verify_manifest

    suite = {"purpose": "dev", "versions": {"engine": "flex-3.0"}, "policy_overrides": {}, "gate_evaluation": None,
             "results": {"gate": {}}}
    files = {"suite.json": suite, "gate_evaluation.json": None, "headline.json": headline(suite)}
    new = write_outputs(files, "protocol-v3-dev", suite["versions"], root=tmp_path)
    assert verify_manifest(new, required=tuple(files)) == (True, "ok")
    assert json.loads(publish(str(new), "dev"))["source"]["file_check"] == {"method": "manifest SHA-256 verified"}

    def legacy(purpose: str, dirty: bool, tag: str = "protocol-v3-dev") -> Path:
        body = dict(suite, purpose=purpose)
        with new_output_dir("flex3", root=tmp_path) as d:  # the pre-fix layout: "files" is a list of names
            for name, obj in {"suite.json": body, "gate_evaluation.json": None, "headline.json": headline(body)}.items():
                d.write_text(name, json.dumps(obj, indent=1, sort_keys=True))
            d.write_manifest({"files": sorted(files), "git": {"git_commit": "0" * 40, "git_dirty": dirty}, "tag": tag})
        return d.path

    old = legacy("dev", False)
    with pytest.raises(ValueError, match="without hashes"):
        publish(str(old), "dev")
    check = json.loads(publish(str(old), "dev", pre_fix_manifest=True))["source"]["file_check"]
    assert "computed at publication" in check["method"] and check["computed_utc"]
    assert check["sha256"] == {n: hashlib.sha256((old / n).read_bytes()).hexdigest() for n in files}
    with pytest.raises(ValueError, match="clean, committed"):
        publish(str(legacy("holdout", True, "protocol-v3-holdout")), "holdout", pre_fix_manifest=True)
    with pytest.raises(ValueError, match="not a limiter"):
        publish(str(old), "limiters", pre_fix_manifest=True)
    (old / "gate_evaluation.json").write_text(json.dumps({"status": "PASS"}))  # tamper after the fact
    with pytest.raises(ValueError, match=r"differs from suite\.json"):
        publish(str(old), "dev", pre_fix_manifest=True)
