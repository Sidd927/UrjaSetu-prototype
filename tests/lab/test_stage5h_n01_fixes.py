"""Stage 5H: the four required N-01 fixes of the Stage 5G review (F-1 to F-4).

F-4  the baseline-versus-treatment household comparability check is genuine: B's descriptors and reserve are derived
     from the baseline World alone and carry the baseline run's own starting energy, so a perturbed baseline World or
     run makes exactly the affected home's checkpoints UNCLASSIFIABLE and leaves every other checkpoint unchanged.
F-2  the bundle schema was bumped; old, unknown and missing schemas are distinguishable and rejected by INV-14.
F-1  the per-checkpoint records reproduce every count through the independent summary script, which detects tampering
     and writes byte-identical output for identical inputs.

SIMULATED, SYNTHETIC data; nothing changes the engine, the orchestration or the seeds."""

from __future__ import annotations

import copy
import dataclasses
import gzip
import hashlib
import json
import runpy
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from conftest import small_cfg
from urjasetu.lab import metrics as mt
from urjasetu.lab import paired_checkpoints as pc
from urjasetu.lab import provenance as pv
from urjasetu.lab import safe_io as sio
from urjasetu.lab import safety_metrics as sm
from urjasetu.lab.orchestration import execute_pair, execute_replicates
from urjasetu.lab.report import write_bundle
from urjasetu.lab.runner import replicate
from urjasetu.lab.study_report import StudyReportError, study_report_problems, validate_study_report

REPO = Path(__file__).resolve().parents[2]
CFG = dict(fleet={"mechanism_mix": {"EP1": 0.4, "EP2": 0.2, "EP3": 0.2, "EP4": 0.2}, "soh_mean": 0.6},
           faults={"soc_estimate_bias": 0.2})
HOUSEHOLD_DIFF = "household characteristics differ"
RESERVE_DIFF = "reserve thresholds differ"


# =============================================================================== F-4 genuine comparability

@pytest.fixture(scope="module")
def run() -> dict[str, Any]:
    cfg = small_cfg(**CFG)
    p = execute_pair(cfg)
    _m, pd_ = mt.compute(cfg, p.world, p.base, p.urja)
    recs = pc.checkpoint_records(cfg, p.world, p.base, p.urja, pd_)
    assert recs and all(r["classification"] != pc.UNCLASSIFIABLE for r in recs)
    classes = {r["classification"] for r in recs}
    assert pc.PPA in classes and pc.NEITHER in classes   # the fixture exercises real classes
    return {"cfg": cfg, "pair": p, "pd": pd_, "recs": recs, "s": sm.compute(cfg, p.world, p.base, p.urja, pd_)}


def _with_pop(world: Any, **arrays: Any) -> Any:
    return dataclasses.replace(world, pop=dataclasses.replace(world.pop, **arrays))


def _perturbed(world: Any, field: str, h: int, fn: Any) -> Any:
    a = copy.deepcopy(getattr(world.pop, field))
    a[h] = fn(a[h])
    return _with_pop(world, **{field: a})


def _records(run: dict[str, Any], world_b: Any = None, base: Any = None) -> list[dict[str, Any]]:
    p = run["pair"]
    return pc.checkpoint_records(run["cfg"], p.world, p.base if base is None else base, p.urja, run["pd"], world_b)


def _assert_only_home_affected(run: dict[str, Any], got: list[dict[str, Any]], h0: int, reasons: tuple[str, ...]) -> None:
    ref = run["recs"]
    assert len(got) == len(ref)
    hit = 0
    for a, b in zip(got, ref, strict=True):
        assert (a["kind"], a["h"], a["start_t"], a["block"]) == (b["kind"], b["h"], b["start_t"], b["block"])
        if a["h"] == h0:
            hit += 1
            assert a["classification"] == pc.UNCLASSIFIABLE, a
            assert any(x in (a["reason"] or "") for x in reasons), a["reason"]
            assert a["below_u"] is None and a["delta_deficit"] is None and a["severity"] is None
            # the raw observations are still recorded, so the record stays auditable
            assert a["soc_urjasetu"] == b["soc_urjasetu"] and a["soc_baseline"] == b["soc_baseline"]
        else:
            assert a == b   # every other home's checkpoint is byte-for-byte unchanged
    assert hit >= 1


def test_production_path_is_unchanged_by_the_genuine_check(run: dict[str, Any]) -> None:
    p = run["pair"]
    assert _records(run, world_b=p.world) == run["recs"]
    assert _records(run, world_b=copy.deepcopy(p.world)) == run["recs"]   # an equal but separate World
    assert run["s"]["paired_checkpoints"]["records"] == run["recs"]      # safety_metrics passes world_b explicitly
    for r in run["recs"]:
        assert r["capacity_kwh"] == pytest.approx(float(run["pd"].ctx.emax[r["h"]]), abs=0)


@pytest.mark.parametrize("field, fn, reasons", [
    ("soh", lambda v: v * 0.9, (RESERVE_DIFF, HOUSEHOLD_DIFF)),            # capacity and reserve move
    ("lfp", lambda v: not v, (HOUSEHOLD_DIFF,)),                         # chemistry only
    ("hh_id", lambda v: v + "_other", (HOUSEHOLD_DIFF,)),                 # identity only
    ("critical_kw", lambda v: v * 1.5, (RESERVE_DIFF,)),                  # the reserve moves
    ("cutoff_frac", lambda v: v + 0.05, (RESERVE_DIFF,)),
    ("eta_inv", lambda v: v * 0.95, (RESERVE_DIFF,)),
    ("dt", lambda v: v + 1, (HOUSEHOLD_DIFF,)),                           # another transformer
    ("participant", lambda v: not v, (HOUSEHOLD_DIFF,)),
])
def test_a_perturbed_baseline_world_makes_only_that_home_unclassifiable(run: dict[str, Any], field: str, fn: Any,
                                                                        reasons: tuple[str, ...]) -> None:
    h0 = run["recs"][0]["h"]
    wb = _perturbed(run["pair"].world, field, h0, fn)
    _assert_only_home_affected(run, _records(run, world_b=wb), h0, reasons)


def test_a_compensated_capacity_change_is_still_caught(run: dict[str, Any]) -> None:
    """nominal x 2 and SOH / 2 leave emax and the reserve bit-identical, so only the descriptor comparison catches it
    (the pre-5H guard compared U's World with itself and could not)."""
    h0 = run["recs"][0]["h"]
    w = run["pair"].world
    nom, soh = w.pop.nominal_kwh.copy(), w.pop.soh.copy()
    nom[h0], soh[h0] = nom[h0] * 2, soh[h0] / 2
    wb = _with_pop(w, nominal_kwh=nom, soh=soh)
    cfg = run["cfg"]
    assert np.array_equal(mt.context(cfg, wb).reserve, run["pd"].ctx.reserve)   # the reserve alone would not catch it
    _assert_only_home_affected(run, _records(run, world_b=wb), h0, (HOUSEHOLD_DIFF,))


def test_a_baseline_run_with_a_different_starting_energy_is_caught(run: dict[str, Any]) -> None:
    h0 = run["recs"][0]["h"]
    base = run["pair"].base
    e0 = np.array(base.home["e_start_kwh"], dtype=float)
    e0[h0] *= 0.95
    b2 = dataclasses.replace(base, home={**base.home, "e_start_kwh": e0})
    _assert_only_home_affected(run, _records(run, base=b2), h0, (HOUSEHOLD_DIFF,))


def test_a_baseline_world_or_run_without_the_home_gives_descriptor_missing(run: dict[str, Any]) -> None:
    base = run["pair"].base
    hs = sorted({r["h"] for r in run["recs"]})
    cut = hs[len(hs) // 2]
    b2 = dataclasses.replace(base, home={**base.home, "e_start_kwh": np.asarray(base.home["e_start_kwh"])[:cut]})
    got = _records(run, base=b2)
    for a, b in zip(got, run["recs"], strict=True):
        if a["h"] >= cut:
            assert a["classification"] == pc.UNCLASSIFIABLE and a["reason"] == "household descriptor missing"
        else:
            assert a == b
    b3 = dataclasses.replace(base, home={k: v for k, v in base.home.items() if k != "e_start_kwh"})
    assert {r["reason"] for r in _records(run, base=b3)} == {"household descriptor missing"}


def test_household_descriptor_fields(run: dict[str, Any]) -> None:
    p, h = run["pair"], run["recs"][0]["h"]
    d = pc._household(p.world, h, run["pd"].ctx.emax, p.urja)
    assert d is not None and len(d) == len(pc.HOUSEHOLD_FIELDS)
    assert dict(zip(pc.HOUSEHOLD_FIELDS, d, strict=True))["run_e_start_kwh"] == float(p.urja.home["e_start_kwh"][h])
    assert pc._household(p.world, p.world.pop.n, run["pd"].ctx.emax, p.urja) is None
    assert pc._household(p.world, -1, run["pd"].ctx.emax, p.urja) is None


# =============================================================================== F-2 bundle schema

def test_schema_was_bumped_and_history_is_ordered() -> None:
    assert pv.BUNDLE_SCHEMA == "bundle-ws01-ws02-3"
    assert list(pv.BUNDLE_SCHEMA_HISTORY) == ["bundle-ws01-ws02-2", "bundle-ws01-ws02-3"]
    assert list(pv.BUNDLE_SCHEMA_HISTORY)[-1] == pv.BUNDLE_SCHEMA
    assert pv.versions_block()["bundle_schema"] == pv.BUNDLE_SCHEMA


def test_artifact_identity_differs_by_schema(bundle: dict[str, Any]) -> None:
    meta = bundle["meta"]
    assert meta["bundle_schema"] == pv.BUNDLE_SCHEMA
    assert meta["artifact_id"] == pv.artifact_id_for(meta["run_id"])
    assert pv.artifact_id_for(meta["run_id"], schema="bundle-ws01-ws02-2") != meta["artifact_id"]


def test_current_bundle_passes(bundle: dict[str, Any]) -> None:
    assert study_report_problems(bundle) == []
    assert "records" in bundle["safety_measurement"]["paired_checkpoints"]


@pytest.mark.parametrize("schema, drop_paired, expect", [
    ("bundle-ws01-ws02-2", False, ["older layout"]),
    ("bundle-ws01-ws02-2", True, ["older layout", "missing paired_checkpoints"]),
    (None, False, ["meta.bundle_schema missing"]),
    ("bundle-ws01-ws02-99", False, ["is unknown"]),
    ("bundle-ws01-ws02-3", True, ["missing paired_checkpoints"]),
])
def test_old_unknown_missing_or_incomplete_bundles_are_rejected(bundle: dict[str, Any], tmp_path: Path,
                                                                schema: str | None, drop_paired: bool,
                                                                expect: list[str]) -> None:
    b = copy.deepcopy(bundle)
    if schema is None:
        del b["meta"]["bundle_schema"]
    else:
        b["meta"]["bundle_schema"] = schema
    if drop_paired:
        del b["safety_measurement"]["paired_checkpoints"]
    problems = study_report_problems(b)
    for e in expect:
        assert any(e in x for x in problems), problems
    if schema is not None and schema != pv.BUNDLE_SCHEMA:
        assert not any("missing" in x and "bundle_schema" in x for x in problems)   # old vs missing distinguishable
    with pytest.raises(StudyReportError):
        write_bundle(b, tmp_path)                       # refused before anything is written
    assert not any(tmp_path.iterdir())


@pytest.fixture(scope="module")
def two_seeds() -> dict[str, Any]:
    cfg = small_cfg(**CFG)
    rep = replicate(cfg, 2)
    records = []
    for pair in execute_replicates(cfg, 2):
        _m, pd_ = mt.compute(pair.cfg, pair.world, pair.base, pair.urja)
        s = sm.compute(pair.cfg, pair.world, pair.base, pair.urja, pd_)
        records += [json.loads(json.dumps({"preset": "test_small", "seed": pair.cfg.seed, **r}, sort_keys=True,
                                          allow_nan=False)) for r in s["paired_checkpoints"]["records"]]
    bench = {"presets": {"test_small": {"rows": rep["rows"], "seeds": rep["seeds"],
                                        "safety_uncertainty": rep["safety_uncertainty"]}},
             "provenance": {"invocation": {"versions": pv.versions_block()}}}
    return {"cfg": cfg, "bench": bench, "records": records}


def test_benchmark_schema_is_required(two_seeds: dict[str, Any]) -> None:
    b = two_seeds["bench"]
    assert study_report_problems(b) == []
    validate_study_report(b)
    old = copy.deepcopy(b)
    old["provenance"]["invocation"]["versions"]["bundle_schema"] = "bundle-ws01-ws02-2"
    assert any("older layout" in x for x in study_report_problems(old))
    gone = copy.deepcopy(b)
    del gone["provenance"]
    assert any("bundle_schema missing" in x for x in study_report_problems(gone))
    no_pc = copy.deepcopy(b)
    for row in no_pc["presets"]["test_small"]["rows"]:
        for k in [k for k in row if k.startswith("pc_")]:
            del row[k]
    assert any("pc_s01_eligible" in x for x in study_report_problems(no_pc))


# =============================================================================== F-1 records + independent summary

@pytest.fixture(scope="module")
def summariser() -> dict[str, Any]:
    return runpy.run_path(str(REPO / "scripts" / "summarise_paired_attribution.py"), run_name="not_main")


@pytest.fixture(scope="module")
def derivation(two_seeds: dict[str, Any]) -> dict[str, Any]:
    """The derivation's paired totals, accumulated exactly as scripts/validate_measurement_derivation.py does."""
    v = runpy.run_path(str(REPO / "scripts" / "validate_measurement_derivation.py"), run_name="not_main")
    cfg = two_seeds["cfg"]
    tot, per, strata = v["_empty_paired"](), {}, {}
    for pair in execute_replicates(cfg, 2):
        _m, pd_ = mt.compute(pair.cfg, pair.world, pair.base, pair.urja)
        s = sm.compute(pair.cfg, pair.world, pair.base, pair.urja, pd_)
        v["_add_paired"](tot, s["paired_checkpoints"]["total"])
        v["_add_paired"](per.setdefault("test_small", v["_empty_paired"]()), s["paired_checkpoints"]["total"])
        for k, st in s["paired_checkpoints"]["strata"].items():
            v["_add_paired"](strata.setdefault(k, v["_empty_paired"]()), st)
    return {"status": "PASS", "invocation": {"versions": pv.versions_block()},
            "paired_checkpoints_all_pairs": {"totals": tot, "strata": strata, "per_preset": per,
                                             "invariant_failure_count": 0}}


def test_records_reproduce_every_count(two_seeds: dict[str, Any], derivation: dict[str, Any],
                                       summariser: dict[str, Any]) -> None:
    out = summariser["summarise"](two_seeds["records"], derivation, two_seeds["bench"])
    assert out["status"] == "PASS", {k: v for k, v in out["checks"].items() if not v["pass"]}
    assert len(out["checks"]) >= 6 and out["pairs"] == 2 and out["pairs_with_checkpoints"] + out["pairs_without_acted_events"] == 2
    assert out["records"] == len(two_seeds["records"])
    assert out["historical_observed"]["reference"] is None   # not the 21-preset burned benchmark: no claim made


@pytest.mark.parametrize("tamper, check", [
    (lambda r, b: r[0].update(classification=pc.NEITHER if r[0]["classification"] != pc.NEITHER else pc.PPA),
     "every record re-derives from its raw values"),
    (lambda r, b: r[0].update(soc_urjasetu=0.0 if r[0]["soc_urjasetu"] > 0.5 else 1.0),
     "every record re-derives from its raw values"),
    (lambda r, b: r[0].update(delta_deficit_kwh=(r[0]["delta_deficit_kwh"] or 0.0) + 1.0),
     "every record re-derives from its raw values"),
    (lambda r, b: r.pop(), "every pc_* key of every benchmark row equals the records"),
    (lambda r, b: b["presets"]["test_small"]["rows"].append({**b["presets"]["test_small"]["rows"][0], "seed": 1}),
     "records cover every benchmark pair that has an acted event (the others show zero)"),
    (lambda r, b: b["presets"]["test_small"]["rows"][0].update(pc_events_ppa=b["presets"]["test_small"]["rows"][0]
                                                               ["pc_events_ppa"] + 1),
     "every pc_* key of every benchmark row equals the records"),
    (lambda r, b: b["presets"]["test_small"]["rows"][1].update(s01_violations=b["presets"]["test_small"]["rows"][1]
                                                               ["s01_violations"] + 1),
     "observed S01/S02 counts of every benchmark row equal the records"),
    (lambda r, b: b["presets"]["test_small"]["safety_uncertainty"]["strata"]["EP1_LA"]
     ["paired_programme_associated_events"].update(numerator=-1.0),
     "seed-clustered paired rates, CIs and design effects reproduce"),
])
def test_summary_detects_tampering(two_seeds: dict[str, Any], derivation: dict[str, Any], summariser: dict[str, Any],
                                   tamper: Any, check: str) -> None:
    recs, bench = copy.deepcopy(two_seeds["records"]), copy.deepcopy(two_seeds["bench"])
    recs.sort(key=lambda r: (r["kind"] != "S02", r["h"]))   # an S02 record first, so pop() never orphans an event
    recs.reverse()
    tamper(recs, bench)
    out = summariser["summarise"](recs, derivation, bench)
    assert out["status"] == "FAIL" and not out["checks"][check]["pass"], out["checks"][check]


def test_summary_script_end_to_end_is_byte_reproducible(two_seeds: dict[str, Any], derivation: dict[str, Any],
                                                        summariser: dict[str, Any], tmp_path: Path,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    raw = "".join(json.dumps(r, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
                  for r in two_seeds["records"]).encode()
    derivation = copy.deepcopy(derivation)
    derivation["paired_checkpoints_all_pairs"]["records_file"] = {
        "records": len(two_seeds["records"]), "sha256_uncompressed": hashlib.sha256(raw).hexdigest()}
    (tmp_path / "r.jsonl.gz").write_bytes(gzip.compress(raw, mtime=0))
    (tmp_path / "d.json").write_text(json.dumps(derivation))
    (tmp_path / "b.json").write_text(json.dumps(two_seeds["bench"]))
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", tmp_path / "runs")
    args = ["--records", str(tmp_path / "r.jsonl.gz"), "--derivation", str(tmp_path / "d.json"),
            "--benchmark", str(tmp_path / "b.json")]
    assert summariser["main"](args) == 0
    assert summariser["main"](args) == 0
    outs = sorted((tmp_path / "runs" / "paired_attribution_summary").glob("*/paired_attribution_summary.json"))
    assert len(outs) == 2 and outs[0].read_bytes() == outs[1].read_bytes()
    summary = json.loads(outs[0].read_text())
    assert summary["status"] == "PASS" and summary["inputs"]["records_sha256_uncompressed"] == hashlib.sha256(raw).hexdigest()
    # a records file other than the one the derivation declared fails
    (tmp_path / "r2.jsonl.gz").write_bytes(gzip.compress(raw[: raw.rindex(b"\n", 0, len(raw) - 1) + 1], mtime=0))
    assert summariser["main"](["--records", str(tmp_path / "r2.jsonl.gz"), *args[2:]]) == 1
