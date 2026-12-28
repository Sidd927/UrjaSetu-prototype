"""Stage 5F (N-01): measured paired attribution at the S01/S02 checkpoints.

Known-answer tests of the pure classification, severity, block indexing, grid relation and event aggregation, plus
integration tests on real paired runs against an INDEPENDENT oracle that reads the engine's raw float32 SOC arrays and
recomputes the reserve, the checkpoint block and the class without using ``paired_checkpoints`` or the derivation
layer. SIMULATED, SYNTHETIC data; nothing changes the engine."""

from __future__ import annotations

import copy
import json
import math
import warnings
from typing import Any

import numpy as np
import pytest

from conftest import first_scenario, small_cfg
from urjasetu.lab import metrics as mt
from urjasetu.lab import paired_checkpoints as pc
from urjasetu.lab import safety_metrics as sm
from urjasetu.lab.measure import measure_pair
from urjasetu.lab.orchestration import execute_pair

HH = ("hh_1", 0, False, 2.0, 0.9, 0.12, 0.92, 0.2)


def obs(su: Any, sb: Any, r: float = 0.30, rb: float | None = None, hu: Any = HH, hb: Any = HH,
        cap: float | None = 2.0) -> pc.CheckpointObservation:
    return pc.CheckpointObservation(su, sb, r, r if rb is None else rb, hu, hb, cap)


# =============================================================================== classification (known answers)

@pytest.mark.parametrize("su, sb, expected", [
    (0.20, 0.50, pc.PPA), (0.20, 0.25, pc.SHARED), (0.50, 0.20, pc.IMPROVED), (0.50, 0.60, pc.NEITHER),
    (0.30, 0.30, pc.NEITHER),                        # exactly AT the reserve is not below it
    (0.30 - 2e-9, 0.30, pc.PPA),                     # beyond the engine's 1e-9 breach tolerance
    (0.30 - 0.5e-9, 0.30 - 0.5e-9, pc.NEITHER),     # within the tolerance: not a breach (engine.py:123)
    (0.0, 1.0, pc.PPA), (1.0, 0.0, pc.IMPROVED)])
def test_four_classes_and_the_exact_boundary(su: float, sb: float, expected: str) -> None:
    c = pc.classify_checkpoint(obs(su, sb))
    assert c.classification == expected and c.reason is None


@pytest.mark.parametrize("o, reason", [
    (obs(None, 0.5), "urjasetu SOC missing"), (obs(0.5, None), "baseline SOC missing"),
    (obs(float("nan"), 0.5), "urjasetu SOC missing"), (obs(0.5, float("inf")), "baseline SOC missing"),
    (obs(1.2, 0.5), "outside [0, 1]"), (obs(0.5, -0.1), "outside [0, 1]"),
    (obs(0.5, 0.5, r=0.0), "reserve missing"), (obs(0.5, 0.5, r=1.5), "reserve missing"),
    (obs(0.5, 0.5, r=float("nan")), "reserve missing"),
    (obs(0.5, 0.5, rb=0.31), "thresholds differ"),
    (obs(0.5, 0.5, hb=(*HH[:3], 1.5, *HH[4:])), "household characteristics differ"),
    (obs(0.5, 0.5, hb=None), "household descriptor missing")])
def test_invalid_or_non_comparable_observations_are_unclassifiable(o: pc.CheckpointObservation, reason: str) -> None:
    c = pc.classify_checkpoint(o)
    assert c.classification == pc.UNCLASSIFIABLE and reason in (c.reason or "")
    assert c.below_u is None and c.delta_deficit is None  # nothing invented for an unclassifiable pair


# =============================================================================== severity

def test_shared_exposure_does_not_hide_a_worse_urjasetu_outcome() -> None:
    c = pc.classify_checkpoint(obs(0.08, 0.25))     # the example from the N-01 brief
    assert c.classification == pc.SHARED and c.severity == "urjasetu_worse"
    assert c.deficit_u == pytest.approx(0.22) and c.deficit_b == pytest.approx(0.05)
    assert c.delta_deficit == pytest.approx(0.17) and c.delta_deficit_kwh == pytest.approx(0.34)  # x emax 2.0 kWh
    assert c.margin_u == pytest.approx(-0.22) and c.margin_b == pytest.approx(-0.05)
    assert c.delta_margin == pytest.approx(-0.17)


@pytest.mark.parametrize("su, sb, cls, sev, dd", [
    (0.10, 0.10, pc.SHARED, "equal", 0.0), (0.25, 0.08, pc.SHARED, "urjasetu_better", -0.17),
    (0.60, 0.40, pc.NEITHER, "equal", 0.0),          # both above: no deficit either way, margins still differ
    (0.20, 0.50, pc.PPA, "urjasetu_worse", 0.10), (0.50, 0.20, pc.IMPROVED, "urjasetu_better", -0.10)])
def test_severity_known_answers(su: float, sb: float, cls: str, sev: str, dd: float) -> None:
    c = pc.classify_checkpoint(obs(su, sb))
    assert (c.classification, c.severity) == (cls, sev)
    assert c.delta_deficit == pytest.approx(dd, abs=1e-12)
    assert c.delta_margin == pytest.approx(su - sb)


def test_kwh_only_with_a_valid_capacity() -> None:
    assert pc.classify_checkpoint(obs(0.1, 0.2, cap=None)).delta_deficit_kwh is None
    assert pc.classify_checkpoint(obs(0.1, 0.2, cap=0.0)).deficit_u_kwh is None
    assert pc.classify_checkpoint(obs(0.1, 0.2, cap=float("nan"))).deficit_b_kwh is None
    assert pc.classify_checkpoint(obs(0.1, 0.2, cap=3.0)).delta_deficit_kwh == pytest.approx(0.3)


# =============================================================================== block indexing and grid relation

def test_checkpoint_reads_the_start_of_the_block_and_never_after() -> None:
    T = 6
    soc = np.array([[0.9], [0.8], [0.7], [0.29], [0.10], [0.05]])
    soc_start = np.vstack([[[1.0]], soc[:-1]])
    assert pc.soc_at_block_start(soc, soc_start, 3, 0) == pytest.approx(0.7)   # start of block 3 = end of block 2
    drained = soc.copy()
    drained[3:] = 0.0                                                       # drain AFTER the checkpoint
    assert pc.soc_at_block_start(drained, np.vstack([[[1.0]], drained[:-1]]), 3, 0) == pytest.approx(0.7)
    assert pc.soc_at_block_start(soc, soc_start, T, 0) == pytest.approx(0.05)  # season end: end of the last block
    assert pc.soc_at_block_start(soc, soc_start, T + 1, 0) is None
    assert pc.soc_at_block_start(soc, soc_start, -1, 0) is None
    assert pc.soc_at_block_start(soc, soc_start, 0, 0) == pytest.approx(1.0)


@pytest.mark.parametrize("cu, cb, rel", [(0, 0, "both_energised"), (1, 1, "both_deenergised"),
                                         (3, 0, "only_urjasetu_deenergised"), (0, 2, "only_baseline_deenergised"),
                                         (None, 0, "unknown")])
def test_grid_relation(cu: int | None, cb: int | None, rel: str) -> None:
    assert pc.grid_relation(cu, cb) == rel


# =============================================================================== event-level aggregation

def _rec(h: int, kind: str, cls: str, below_u: bool | None, below_b: bool | None, shortened: bool = False,
         sev: str | None = "equal", dd: float | None = 0.0) -> dict[str, Any]:
    return {"h": h, "start_t": 10 * h, "kind": kind, "classification": cls, "below_u": below_u, "below_b": below_b,
            "outage_shortened": shortened, "severity": sev, "delta_deficit": dd, "delta_deficit_kwh": dd,
            "grid_relation": "both_energised", "reason": None if cls != pc.UNCLASSIFIABLE else "x"}


def test_event_aggregation_keeps_every_checkpoint_outcome() -> None:
    recs = [_rec(1, "S01", pc.PPA, True, False, dd=0.1),                       # S01 only, programme-associated
            _rec(2, "S01", pc.NEITHER, False, False), _rec(2, "S02", pc.PPA, True, False, dd=0.2),   # mixed
            _rec(3, "S01", pc.SHARED, True, True, sev="urjasetu_worse", dd=0.05),
            _rec(3, "S02", pc.SHARED, True, True, shortened=True, sev="equal", dd=0.0),             # both shared
            _rec(4, "S01", pc.IMPROVED, False, True, dd=-0.1),                   # paired improvement
            _rec(5, "S01", pc.UNCLASSIFIABLE, None, None, sev=None, dd=None)]     # stays visible
    s = pc.summarise(recs)
    e, c1, c2 = s["events"], s["checkpoints"]["S01"], s["checkpoints"]["S02"]
    assert e["acted_events"] == 5 and e["events_with_s02_checkpoint"] == 2
    assert e["events_urjasetu_below_reserve"] == 3            # events 1, 2, 3: counted ONCE each
    assert e["events_urjasetu_below_by_checkpoints"] == {"S01_only": 1, "S02_only": 1, "both": 1}
    assert e["events_with_class"] == {pc.PPA: 2, pc.SHARED: 1, pc.IMPROVED: 1, pc.NEITHER: 1, pc.UNCLASSIFIABLE: 1}
    assert e["events_mixed"] == 1 and e["events_with_unclassifiable"] == 1
    assert e["events_with_outage_shortened_checkpoint"] == 1
    assert sum(e["signatures"].values()) == 5
    assert e["signatures"]["S01=NEITHER_RUN_BELOW_RESERVE|S02=PAIRED_PROGRAMME_ASSOCIATED_EXPOSURE"] == 1
    assert (c1["eligible"], c1["valid"], c1["unclassifiable"]) == (5, 4, 1)
    assert c1["shared_severity"] == {"urjasetu_worse": 1, "equal": 0, "urjasetu_better": 0}
    assert c2["outage_shortened"]["by_class"][pc.SHARED] == 1 and c2["urjasetu_below_reserve"] == 2
    assert c1["delta_deficit_soc_sum_valid"] == pytest.approx(0.05)
    with pytest.raises(ValueError, match="same kind"):
        pc.summarise([*recs, _rec(1, "S01", pc.NEITHER, False, False)])


# =============================================================================== independent oracle on real runs

def run_all(cfg: Any) -> dict[str, Any]:
    p = execute_pair(cfg)
    m, pd_ = mt.compute(cfg, p.world, p.base, p.urja)
    return {"cfg": cfg, "pair": p, "m": m, "pd": pd_, "s": sm.compute(cfg, p.world, p.base, p.urja, pd_)}


def oracle(r: dict[str, Any]) -> list[tuple[str, int, int, int, str, float]]:
    """Independent re-implementation: raw float32 SOC arrays from the engine, the reserve recomputed here, the
    checkpoint block from the outcome and a forget window rebuilt from the cause array; explicit if/else classes."""
    p, cfg = r["pair"], r["cfg"]
    pop, T = p.world.pop, p.urja.soc.shape[0]
    emax = pop.capacity_kwh(cfg.fleet.battery_energy_scale)
    res = np.where(emax > 0, np.maximum(cfg.safety.min_soc_floor, pop.cutoff_frac + cfg.safety.backup_floor_hours
                                        * pop.critical_kw / (pop.eta_inv * np.maximum(emax, 1e-9))), 1.0)
    mains = (p.urja.dt_cause == 0)[:, pop.dt]
    F = cfg.devices.ep1_forget_blocks

    def at(run: Any, c: int, h: int) -> float:
        if c == 0:
            return 1.0 if emax[h] > 0 else 0.0
        return float(run.soc[min(c, T) - 1, h])

    out = []
    for o in p.urja.outcomes:
        if o["end_reason"] not in ("COMPLETED", "OPT_OUT", "RESERVE_REACHED", "OUTAGE_SUPERSEDED", "ESTOP"):
            continue
        h, cps = o["h"], [("S01", o["actual_end_t"])]
        if o.get("forgot"):
            stop = o["actual_end_t"]
            while stop < min(o["actual_end_t"] + F, T) and mains[stop, h]:
                stop += 1
            cps.append(("S02", stop))
        for kind, c in cps:
            u, b = at(p.urja, c, h), at(p.base, c, h)
            bu, bb = u < res[h] - 1e-9, b < res[h] - 1e-9
            if bu and not bb:
                cls = pc.PPA
            elif bu and bb:
                cls = pc.SHARED
            elif bb:
                cls = pc.IMPROVED
            else:
                cls = pc.NEITHER
            out.append((kind, h, o["start_t"], c, cls, max(0.0, res[h] - u) - max(0.0, res[h] - b)))
    return sorted(out)


BOTH_CFG = dict(fleet={"mechanism_mix": {"EP1": 1.0, "EP2": 0.0, "EP3": 0.0, "EP4": 0.0}, "soh_mean": 0.65},
                devices={"ep1_compliance": 1.0, "ep1_forget_reconnect": 1.0}, faults={"soc_estimate_bias": 0.15})
OUTAGE_CFG = dict(fleet={"mechanism_mix": {"EP1": 1.0, "EP2": 0.0, "EP3": 0.0, "EP4": 0.0}, "soh_mean": 0.55},
                  devices={"ep1_compliance": 1.0}, faults={"soc_estimate_bias": 0.25})


def _classes_and_relations(r: dict[str, Any]) -> tuple[set[str], set[str]]:
    recs = r["s"]["paired_checkpoints"]["records"]
    return {x["classification"] for x in recs}, {x["grid_relation"] for x in recs}


def _forced_record(run: dict[str, Any]) -> dict[str, Any] | None:
    """The S01 record of the event the outage was forced onto (the household can have other superseded events)."""
    return next((x for x in run["s"]["paired_checkpoints"]["records"]
                 if x["h"] == run["h"] and x["start_t"] == run["start_t"] and x["kind"] == "S01"
                 and x["end_reason"] == "OUTAGE_SUPERSEDED"), None)


def _outage_run(seed: int) -> dict[str, Any] | None:
    """Force an outage onto a breaching event that is already below reserve (None if the seed has no such event)."""
    base = run_all(small_cfg(**OUTAGE_CFG, seed=seed))
    p, r = base["pair"], mt.true_reserve_soc(base["cfg"], base["pair"].world)
    for o in p.urja.outcomes:
        if o.get("reserve_breach"):
            early = [t for t in range(o["start_t"] + 1, o["actual_end_t"]) if p.urja.soc[t - 1, o["h"]] < r[o["h"]] - 1e-6]
            if early:
                k = int(p.world.pop.dt[o["h"]])
                cfg2 = small_cfg(**{**OUTAGE_CFG, "seed": seed, "faults": {
                    **OUTAGE_CFG["faults"], "forced_outages": [(k, early[0] // 96, early[0] % 96, 3)]}})
                run = {**run_all(cfg2), "h": o["h"], "start_t": o["start_t"]}
                rec = _forced_record(run)
                if rec is not None and rec["below_u"]:
                    return run
    return None


REQUIRED_CLASSES = {pc.PPA, pc.SHARED, pc.IMPROVED, pc.NEITHER}
REQUIRED_RELATIONS = {"both_energised", "both_deenergised", "only_baseline_deenergised"}


@pytest.fixture(scope="module")
def runs(cfg: Any) -> dict[str, dict[str, Any]]:
    # Each scenario must actually contain what its tests rely on; checked, not assumed (Stage 5J, Linux portability).
    mixed = {"fleet": {"mechanism_mix": {"EP1": 0.4, "EP2": 0.2, "EP3": 0.2, "EP4": 0.2}, "soh_mean": 0.6},
             "faults": {"soc_estimate_bias": 0.2}}
    outage = first_scenario(_outage_run, lambda r: r is not None, "an outage-superseded breaching checkpoint")
    assert outage is not None
    out: dict[str, dict[str, Any]] = {
        "default": run_all(cfg),
        "both": first_scenario(lambda s: run_all(small_cfg(**BOTH_CFG, seed=s)),
                               lambda r: r["s"]["paired_checkpoints"]["total"]["events"][
                                   "events_urjasetu_below_by_checkpoints"]["both"] > 0,
                               "events violating at both checkpoints"),
        "outage": outage,
    }

    def covered(extra: dict[str, Any]) -> tuple[set[str], set[str]]:
        cls, rel = set(), set()
        for x in (*out.values(), extra):
            c, g = _classes_and_relations(x)
            cls |= c
            rel |= g
        return cls, rel

    # The coverage scenario: the mixed-mechanism feeder at small_cfg's seed (which covers every class and relation on the
    # reference Mac). PAIRED_IMPROVEMENT is rare (about 1 run in 20 on the Mac for each stressed feeder), so if this
    # platform's forecasts move it, the search walks the three stressed feeders in turn, seed by seed. The assertion
    # below is the same set of classes and relations whichever run supplies them; nothing is skipped or relaxed.
    feeders = (("mixed", mixed), ("both", BOTH_CFG), ("outage", OUTAGE_CFG))
    seen_cls: set[str] = set()
    seen_rel: set[str] = set()
    for seed in range(4242, 4242 + 64):
        for fname, fcfg in feeders:
            r = run_all(small_cfg(**fcfg, seed=seed))
            cls, rel = covered(r)
            seen_cls |= cls
            seen_rel |= rel
            if cls >= REQUIRED_CLASSES and rel >= REQUIRED_RELATIONS:
                if (fname, seed) != ("mixed", 4242):
                    warnings.warn(f"fixture scenario 'paired coverage': the mixed feeder at seed 4242 does not cover "
                                  f"every class and grid relation on this platform; using the {fname} feeder at seed "
                                  f"{seed}", stacklevel=2)
                out["mixed_mech"] = r
                return out
    raise AssertionError(
        "no fixture run (mixed, both and outage feeders, seeds 4242..4305) completes the paired coverage on this "
        f"platform; missing classes {sorted(REQUIRED_CLASSES - seen_cls)}, missing grid relations "
        f"{sorted(REQUIRED_RELATIONS - seen_rel)} (each was looked for across every run tried)")


@pytest.mark.parametrize("name", ["default", "both", "mixed_mech", "outage"])
def test_records_match_the_independent_oracle(runs: dict[str, Any], name: str) -> None:
    r = runs[name]
    recs = r["s"]["paired_checkpoints"]["records"]
    got = sorted((x["kind"], x["h"], x["start_t"], x["block"], x["classification"], x["delta_deficit"]) for x in recs)
    want = oracle(r)
    assert [g[:5] for g in got] == [w[:5] for w in want]
    assert all(g[5] == pytest.approx(w[5], abs=1e-12) for g, w in zip(got, want, strict=True))


@pytest.mark.parametrize("name", ["default", "both", "mixed_mech", "outage"])
def test_observed_counts_are_unchanged_and_reconcile(runs: dict[str, Any], name: str) -> None:
    s = runs[name]["s"]
    t = s["paired_checkpoints"]["total"]
    c1, c2, ev = t["checkpoints"]["S01"], t["checkpoints"]["S02"], t["events"]
    assert c1["urjasetu_below_reserve"] == s["s01_event_end"]["violations"]          # S01 unchanged
    assert c2["urjasetu_below_reserve"] == s["s02_overrun_end"]["overrun_end_violations"]   # S02 unchanged
    assert ev["events_urjasetu_below_reserve"] == s["s01_s02_event_checkpoints"]["viol_events"]   # unique events
    assert ev["events_urjasetu_below_by_checkpoints"]["both"] == s["s01_s02_event_checkpoints"]["s01_and_s02"]
    assert c1["eligible"] == ev["acted_events"] == s["s01_event_end"]["acted"]
    assert c2["eligible"] == s["s02_overrun_end"]["forget_windows"]
    for c in (c1, c2):
        assert sum(c["by_class"].values()) == c["eligible"] == c["valid"] + c["unclassifiable"]
        assert c["urjasetu_below_reserve"] == c["by_class"][pc.PPA] + c["by_class"][pc.SHARED]
        assert c["baseline_below_reserve"] == c["by_class"][pc.SHARED] + c["by_class"][pc.IMPROVED]
        assert sum(sum(g.values()) for g in c["grid_relation_by_class"].values()) == c["eligible"]
    assert sum(ev["signatures"].values()) == ev["acted_events"]
    strata = s["paired_checkpoints"]["strata"]
    for kind in ("S01", "S02"):
        for f in ("eligible", "valid", "unclassifiable", "urjasetu_below_reserve", "baseline_below_reserve"):
            assert sum(st["checkpoints"][kind][f] for st in strata.values()) == t["checkpoints"][kind][f]
    assert sum(st["events"]["acted_events"] for st in strata.values()) == ev["acted_events"]
    for k, st in strata.items():
        assert st["events"]["acted_events"] == s["s09_rates"]["strata"][k]["acted"]
        assert st["events"]["events_urjasetu_below_reserve"] == s["s09_rates"]["strata"][k]["viol_events"]


def test_events_violating_at_both_checkpoints_are_counted_once(runs: dict[str, Any]) -> None:
    ev = runs["both"]["s"]["paired_checkpoints"]["total"]["events"]
    assert ev["events_urjasetu_below_by_checkpoints"]["both"] > 0
    t = runs["both"]["s"]["paired_checkpoints"]["total"]["checkpoints"]
    assert ev["events_urjasetu_below_reserve"] < t["S01"]["urjasetu_below_reserve"] + t["S02"]["urjasetu_below_reserve"]


def test_outage_superseded_checkpoint_excludes_post_checkpoint_drain(runs: dict[str, Any]) -> None:
    r = runs["outage"]
    rec = _forced_record(r)
    assert rec is not None
    assert rec["outage_shortened"] and rec["below_u"] and rec["classification"] in (pc.PPA, pc.SHARED)
    assert rec["cause_urjasetu"] != "energised"       # the checkpoint block is the outage onset
    c, h, soc_u = rec["block"], rec["h"], r["pair"].urja.soc
    assert rec["soc_urjasetu"] == pytest.approx(float(soc_u[c - 1, h]))  # SOC at the outage onset ...
    later = soc_u[c:c + 3, h].astype(float)
    assert later.min() < rec["soc_urjasetu"]                              # ... the battery drains further afterwards,
    assert rec["deficit_u"] == pytest.approx(max(0.0, rec["reserve"] - float(soc_u[c - 1, h])))  # which is not counted


def test_duplicate_home_event_identity_is_refused(runs: dict[str, Any]) -> None:
    r = runs["default"]
    pd2 = copy.copy(r["pd"])
    pd2.urja = copy.copy(r["pd"].urja)
    pd2.urja.acted = [*r["pd"].urja.acted, r["pd"].urja.acted[0]]
    with pytest.raises(ValueError, match="not unique"):
        pc.checkpoint_records(r["cfg"], r["pair"].world, r["pair"].base, r["pair"].urja, pd2)


def test_grid_divergence_is_recorded_not_discarded(runs: dict[str, Any]) -> None:
    for r in runs.values():
        for x in r["s"]["paired_checkpoints"]["records"]:
            assert x["grid_relation"] == pc.grid_relation(*(next(k for k, v in pc.CAUSE_LABELS.items() if v == y)
                                                            for y in (x["cause_urjasetu"], x["cause_baseline"])))
    rec = [x for x in runs["outage"]["s"]["paired_checkpoints"]["records"] if x["end_reason"] == "OUTAGE_SUPERSEDED"]
    assert rec and all(x["grid_relation"] != "both_energised" for x in rec)
    # For an event ended by mains loss the checkpoint block is the outage onset, while the preceding block (whose service
    # produced the compared SOC) was energised in U: both are recorded.
    assert all(x["cause_urjasetu_preceding"] == "energised" for x in rec)
    for r in runs.values():
        t = r["s"]["paired_checkpoints"]["total"]["checkpoints"]
        for kind in ("S01", "S02"):
            assert sum(sum(g.values()) for g in t[kind]["grid_relation_preceding_by_class"].values()) == t[kind]["eligible"]


def test_r0_null_control_has_all_paired_counts_zero() -> None:
    r = run_all(small_cfg(dispatch={"trigger_loading": 2.0, "restoration_stagger": False},
                          grid={"shortfall_announced_prob": 0.0}))
    p = r["pair"]
    led = measure_pair(r["cfg"], p.world, p.base, p.urja)
    assert mt.null_control_violations(p.base, p.urja, led["ledger"], mt.flat(r["m"]), sm.flat(r["s"]), led["econ"]) == []
    assert all(v == 0 for k, v in sm.flat(r["s"]).items() if k.startswith("pc_"))
    # The null-control check really inspects the pc_ keys: a single planted count is caught.
    planted = {**sm.flat(r["s"]), "pc_events_ppa": 1.0}
    assert any("pc_events_ppa" in v for v in mt.null_control_violations(
        p.base, p.urja, led["ledger"], mt.flat(r["m"]), planted, led["econ"]))


def test_flat_keys_are_finite_and_the_section_is_strict_json(runs: dict[str, Any]) -> None:
    for r in runs.values():
        f = sm.flat(r["s"])
        assert all(math.isfinite(v) for k, v in f.items() if k.startswith("pc_"))
        json.dumps(r["s"]["paired_checkpoints"], allow_nan=False)


def test_interpretation_has_no_blanket_non_attribution(runs: dict[str, Any]) -> None:
    s = runs["default"]["s"]
    text = " ".join(s["caveats"]) + s["paired_checkpoints"]["interpretation"]
    assert "not attributed to UrjaSetu" not in text
    assert "Paired programme-associated exposure identifies checkpoints" in text
    assert "not real-world causal estimates" in text


def test_paired_seed_cluster_uncertainty_uses_seeds_as_clusters(cfg: Any) -> None:
    from urjasetu.lab.runner import replicate

    r = replicate(cfg, 2)
    for e in r["safety_uncertainty"]["strata"].values():
        p = e["paired_programme_associated_events"]
        assert len(p["per_seed"]) == 2 and p["denominator"] == e["denominator"]
        assert p["numerator"] <= e["numerator"]          # programme-associated events are a subset of violating events
        if p["numerator"] == 0:
            assert p["per_1000_ci95_seed_bootstrap"] is None


def test_real_runs_exercise_every_class_and_grid_divergence(runs: dict[str, Any]) -> None:
    """Coverage on REAL paired runs, not only constructed inputs: all four valid classes and both kinds of grid
    divergence occur somewhere in the fixture scenarios (and every record matches the oracle above)."""
    recs = [x for r in runs.values() for x in r["s"]["paired_checkpoints"]["records"]]
    assert {x["classification"] for x in recs} >= REQUIRED_CLASSES
    assert {x["grid_relation"] for x in recs} >= REQUIRED_RELATIONS
