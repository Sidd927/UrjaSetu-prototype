"""Stage 5B remediation tests (F-03..F-14): output protection across every writer, atomic publication and
incomplete-attempt rejection, artifact-identity cache correctness, the unique home-event primary safety rate, the
v1.3 measurement gaps, S11 uncertainty, the INV-14 study-report validator, CODE-mutation tests and a proof that the
protected-file session guard fails a session. Everything is SIMULATED on SYNTHETIC data; nothing changes the engine.
"""

from __future__ import annotations

import copy
import errno
import hashlib
import json
import multiprocessing as mp
import os
import re
import runpy
import subprocess
import sys
import textwrap
import types
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _concurrency_workers import concurrent_dir, concurrent_writer, crash_mid_write
from conftest import first_scenario, small_cfg
from urjasetu.lab import metrics as mt
from urjasetu.lab import provenance as pv
from urjasetu.lab import safe_io as sio
from urjasetu.lab import safety_metrics as sm
from urjasetu.lab.config import ScenarioConfig
from urjasetu.lab.measure import extended_row
from urjasetu.lab.orchestration import execute_pair
from urjasetu.lab.report import latest_bundle_path, write_bundle
from urjasetu.lab.study_report import StudyReportError, study_report_problems, validate_study_report

REPO = sio.REPO_ROOT
BENCH = REPO / "docs" / "results" / "benchmark.json"
LAB = REPO / "src" / "urjasetu" / "lab"


def run_all(cfg: ScenarioConfig) -> dict[str, Any]:
    p = execute_pair(cfg)
    m, pd_ = mt.compute(cfg, p.world, p.base, p.urja)
    return {"cfg": cfg, "pair": p, "m": m, "pd": pd_, "s": sm.compute(cfg, p.world, p.base, p.urja, pd_)}


@pytest.fixture(scope="module")
def default_run() -> dict[str, Any]:
    # The mutant and S04 tests below need acted events and a restoration ramp (checked, not assumed; Stage 5J).
    return first_scenario(lambda s: run_all(small_cfg(seed=s)),
                          lambda r: bool(r["pd"].urja.acted) and any(w["kind"] == "restore"
                                                                     for w in r["pd"].urja.ramp_windows),
                          "acted events and a restoration ramp")


# EP-1 only, every participant forgets, biased planner SOC and weak batteries: events that violate at BOTH checkpoints.
BOTH_CFG = dict(fleet={"mechanism_mix": {"EP1": 1.0, "EP2": 0.0, "EP3": 0.0, "EP4": 0.0}, "soh_mean": 0.65},
                devices={"ep1_compliance": 1.0, "ep1_forget_reconnect": 1.0}, faults={"soc_estimate_bias": 0.15})


@pytest.fixture(scope="module")
def both_run() -> dict[str, Any]:
    return first_scenario(lambda s: run_all(small_cfg(**BOTH_CFG, seed=s)),
                          lambda r: r["s"]["s01_s02_event_checkpoints"]["s01_and_s02"] > 0,
                          "events violating at both checkpoints")


# EP-3/EP-4 participants only, so restorations produce both EP-3 holds and EP-4 ramps.
HOLD_CFG = dict(fleet={"mechanism_mix": {"EP1": 0.0, "EP2": 0.0, "EP3": 0.5, "EP4": 0.5}})


@pytest.fixture(scope="module")
def hold_run() -> dict[str, Any]:
    return run_all(small_cfg(**HOLD_CFG))


@pytest.fixture()
def fake_repo(tmp_path: Path) -> Path:
    """A throw-away repository root with protected docs/ (built-in) and published files inside it."""
    repo = tmp_path / "repo"
    (repo / "docs" / "results").mkdir(parents=True)
    (repo / "docs" / "results" / "benchmark.json").write_text("{}")
    (repo / "runs").mkdir()
    return repo


def _case_insensitive(p: Path) -> bool:
    probe = p / "CaseProbe"
    probe.mkdir()
    try:
        return (p / "caseprobe").exists()
    finally:
        probe.rmdir()


def _open_fds() -> set[int]:
    d = "/dev/fd" if sys.platform == "darwin" else "/proc/self/fd"
    return {int(x) for x in os.listdir(d)}


# =============================================================================== F-04 protected-path identity

@pytest.mark.parametrize("rel", ["DOCS/results/x.json", "Docs/results/benchmark.json", "docs/RESULTS/new.json",
                                 "SUBMISSION/x.md", "readme.md", "Protected_Paths.txt"])
def test_case_variants_of_protected_paths_are_refused(rel: str) -> None:
    before = sorted(p.name for p in (REPO / "docs" / "results").iterdir())
    with pytest.raises(sio.ProtectedPathError):
        sio.check_not_protected(REPO / rel)
    with pytest.raises(sio.ProtectedPathError):
        sio.write_new_file(REPO / rel, "x")
    assert sorted(p.name for p in (REPO / "docs" / "results").iterdir()) == before


def test_identity_check_alone_refuses_aliases(fake_repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Layer 3 (st_dev, st_ino) is independent of path spelling: with the string check disabled, a symlink alias and
    (on a case-insensitive filesystem) a case alias of a protected root are still refused."""
    monkeypatch.setattr(sio, "_string_hit", lambda real, roots: None)
    link = tmp_path / "alias"
    link.symlink_to(fake_repo / "docs")
    with pytest.raises(sio.ProtectedPathError, match="same filesystem object"):
        sio.check_not_protected(link / "results" / "x.json", fake_repo)
    if _case_insensitive(fake_repo):
        with pytest.raises(sio.ProtectedPathError, match="same filesystem object"):
            sio.check_not_protected(fake_repo / "DOCS" / "results" / "x.json", fake_repo)
    fd = os.open(link / "results", os.O_RDONLY)
    try:
        with pytest.raises(sio.ProtectedPathError):
            sio.check_fd_not_protected(fd, fake_repo)  # descriptor identity chain, no path string at all
    finally:
        os.close(fd)


def test_refused_requests_create_nothing(fake_repo: Path) -> None:
    before = sorted(str(p) for p in (fake_repo / "docs").rglob("*"))
    for attempt in (lambda: sio.SafeDir(fake_repo / "docs" / "a" / "b" / "c", fake_repo),
                    lambda: sio.write_new_file(fake_repo / "docs" / "new" / "x.json", "{}", fake_repo),
                    lambda: sio.new_output_dir("k", root=fake_repo / "docs" / "deep", repo_root=fake_repo),
                    lambda: sio.append_log(fake_repo / "docs" / "log.jsonl", "x", fake_repo)):
        with pytest.raises(sio.ProtectedPathError):
            attempt()
    assert sorted(str(p) for p in (fake_repo / "docs").rglob("*")) == before


def test_swapped_component_after_path_check_is_caught_by_descriptor(fake_repo: Path, tmp_path: Path,
                                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulates the time-of-check/time-of-use race: the path check 'passed' (disabled here) and the component is
    then a symlink into a protected root. The descriptor identity check refuses it and nothing is created there."""
    monkeypatch.setattr(sio, "check_not_protected", lambda path, repo_root=sio.REPO_ROOT: Path(path))
    swapped = tmp_path / "swapped"
    swapped.symlink_to(fake_repo / "docs" / "results")
    before = sorted(p.name for p in (fake_repo / "docs" / "results").iterdir())
    with pytest.raises(sio.ProtectedPathError):
        sio.SafeDir(swapped / "attempt", fake_repo)
    with pytest.raises(sio.ProtectedPathError):
        sio.write_new_file(swapped / "x.json", "{}", fake_repo)
    assert sorted(p.name for p in (fake_repo / "docs" / "results").iterdir()) == before


def test_dotdot_and_planted_symlink_are_refused_for_every_writer(tmp_path: Path) -> None:
    target = tmp_path / "victim.txt"
    target.write_text("original")
    for w in (lambda p: sio.write_new_file(p, "x"), lambda p: sio.append_log(p, "x"),
              lambda p: sio.replace_state_file(p, "x"), lambda p: sio.SafeDir(p)):
        with pytest.raises(sio.ProtectedPathError):
            w(tmp_path / "a" / ".." / "b")
    link = tmp_path / "log.jsonl"
    link.symlink_to(target)
    with pytest.raises(OSError):
        sio.append_log(link, "attack")  # O_NOFOLLOW: a symlinked log is never followed
    with pytest.raises(sio.OutputExistsError):
        sio.write_new_file(link, "attack")
    assert target.read_text() == "original"
    sio.replace_state_file(link, "{}")  # a state file replaces the symlink itself, never its target
    assert target.read_text() == "original" and not link.is_symlink()


# =============================================================================== F-08 atomic publication

def test_failed_write_cleans_up_and_closes_descriptors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}
    real = sio._write_all

    def flaky(fd: int, data: bytes) -> None:
        calls["n"] += 1
        if calls["n"] == 2:
            os.write(fd, data[: len(data) // 2])  # a partial write, then the disk fills up
            raise OSError(errno.ENOSPC, "No space left on device")
        real(fd, data)

    monkeypatch.setattr(sio, "_write_all", flaky)
    fds = _open_fds()
    with pytest.raises(OSError, match="No space"), sio.SafeDir(tmp_path / "out" / "attempt") as d:
        d.write_text("a.txt", "first")
        d.write_text("b.txt", "second" * 1000)
    assert list((tmp_path / "out").iterdir()) == []  # no final directory, no staging directory, no partial file
    assert _open_fds() == fds
    calls["n"] = 1
    with pytest.raises(OSError, match="No space"):
        sio.write_new_file(tmp_path / "single" / "x.json", "y" * 1000)
    assert list((tmp_path / "single").iterdir()) == []
    assert _open_fds() == fds


def test_hard_crash_never_exposes_a_partial_attempt(bundle, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    rid = bundle["meta"]["run_id"]
    good = write_bundle(bundle, tmp_path)
    run_dir = tmp_path / rid
    proc = mp.get_context("spawn").Process(target=crash_mid_write, args=(str(run_dir / "29991231T235959Z-ffffffff"),))
    proc.start()
    proc.join(120)
    if proc.is_alive():
        proc.kill()
        pytest.fail("crash subprocess did not finish within 120 s")
    assert proc.exitcode == 1
    assert not (run_dir / "29991231T235959Z-ffffffff").exists()  # never published
    assert any(p.name.startswith(sio.STAGING_PREFIX) for p in run_dir.iterdir())  # the crash left only staging
    # newer-named but incomplete or tampered attempts are never selected
    (run_dir / "29991231T235958Z-eeeeeeee").mkdir()
    (run_dir / "29991231T235958Z-eeeeeeee" / "bundle.json").write_text("{}")  # no manifest
    tampered = run_dir / "29991231T235957Z-dddddddd"
    tampered.mkdir()
    for f in good.iterdir():
        (tampered / f.name).write_bytes(f.read_bytes())
    (tampered / "bundle.json").write_text("{}")  # manifest hash no longer matches
    assert latest_bundle_path(tmp_path, rid) == good / "bundle.json"
    ok, why = sio.verify_manifest(tampered)
    assert not ok and "hash mismatch" in why


def test_concurrent_writers_never_overwrite_or_interleave(tmp_path: Path) -> None:
    target = tmp_path / "race" / "result.json"
    ctx = mp.get_context("spawn")
    with ctx.Manager() as mgr, ctx.Pool(8) as pool:  # .get(timeout): a hang fails the test instead of the session
        barrier = mgr.Barrier(8)  # all 8 writers start their write at the same moment (chunksize 1 => 1 task/worker)
        res = pool.map_async(concurrent_writer, [(str(target), i, barrier) for i in range(8)], chunksize=1).get(timeout=180)
        dirs = pool.map_async(concurrent_dir, [str(tmp_path / "dirs")] * 8).get(timeout=180)
    winners = [r for r in res if r.startswith("won")]
    assert len(winners) == 1 and res.count("refused") == 7
    i = winners[0].split(":")[1]
    assert target.read_text() == i * 200_000  # one writer's complete content, never a mixture
    assert sorted(p.name for p in target.parent.iterdir()) == ["result.json", "result.json.MANIFEST.json"]
    assert len(set(dirs)) == 8
    assert all(sio.verify_manifest(Path(d))[0] for d in dirs)
    assert not [p for p in (tmp_path / "dirs" / "k").iterdir() if p.name.startswith(sio.STAGING_PREFIX)]


# =============================================================================== F-03 writer inventory

RAW_WRITE_PATTERNS = (".write_text(", ".write_bytes(", '.open("w', '.open("a', ".open('w", ".open('a", ".to_csv(",
                      ".to_json(", ".to_parquet(", "json.dump(", "np.save", "shutil.copy", "shutil.move", "os.replace(",
                      "os.rename(")
BUILTIN_OPEN_WRITE = re.compile(r"(?<![\w.])open\([^)]*['\"][wax]")


def _raw_writes(path: Path) -> list[str]:
    hits = []
    for n, line in enumerate(path.read_text().splitlines(), 1):
        code = line.split("#", 1)[0]
        if "d.write_text(" in code or "d.write_bytes(" in code or "write_new_file(" in code:
            continue
        found = [pat for pat in RAW_WRITE_PATTERNS if pat in code]
        found = [f for f in found if not (f == ".to_csv(" and ".to_csv())" in code)
                 and not (f == ".to_json(" and ".to_json(indent" in code)]
        if found or BUILTIN_OPEN_WRITE.search(code):
            hits.append(f"{path.relative_to(REPO)}:{n}: {code.strip()}")
    return hits


def test_repository_has_no_raw_writer_outside_safe_io() -> None:
    """A fresh inventory of every file-writing call in src/ and scripts/ (not only default paths): all go through
    safe_io (write_new_file, SafeDir/new_output_dir, append_log, replace_state_file). Reading calls are allowed."""
    files = [p for p in (REPO / "src").rglob("*.py") if p.name != "safe_io.py"] + sorted((REPO / "scripts").glob("*.py"))
    hits = [h for f in files for h in _raw_writes(f)]
    assert not hits, "\n".join(hits)
    assert _raw_writes(Path(__file__)), "the matcher must detect raw writes (this test file contains some)"


def test_reporting_exports_refuse_protected_and_existing(tmp_path: Path) -> None:
    from urjasetu.reporting import export_csv, export_json

    before = BENCH.read_bytes()
    for fn in (export_csv, export_json):
        for target in (BENCH, REPO / "docs" / "results" / "new.json", REPO / "submission" / "x.csv",
                       REPO / "DOCS" / "results" / "y.json"):
            with pytest.raises(sio.ProtectedPathError):
                fn([], target)
    out = export_json([], tmp_path / "e" / "d.json")
    assert json.loads(out.read_text())["label"].startswith("SIMULATED")
    side = json.loads((tmp_path / "e" / "d.json.MANIFEST.json").read_text())
    assert side["sha256"] == hashlib.sha256(out.read_bytes()).hexdigest()
    with pytest.raises(sio.OutputExistsError):
        export_json([], out)
    export_csv([], tmp_path / "e" / "d.csv")
    with pytest.raises(sio.OutputExistsError):
        export_csv([], tmp_path / "e" / "d.csv")
    assert BENCH.read_bytes() == before


@pytest.mark.parametrize("out", [str(BENCH), str(REPO / "docs" / "results" / "hourly.csv"), str(REPO / "DOCS" / "x.csv"),
                                 str(REPO / "scenarios" / "x.csv")])
def test_prepare_esmi_out_refuses_protected_paths_before_any_work(out: str, monkeypatch: pytest.MonkeyPatch,
                                                                   tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "argv", ["prepare_esmi.py", "--src", str(tmp_path / "nothing"), "--out", out])
    before = BENCH.read_bytes()
    with pytest.raises(sio.ProtectedPathError):
        runpy.run_path(str(REPO / "scripts" / "prepare_esmi.py"), run_name="__main__")
    assert BENCH.read_bytes() == before


def test_prepare_esmi_out_refuses_existing_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    existing = tmp_path / "hourly.csv"
    existing.write_text("keep")
    monkeypatch.setattr(sys, "argv", ["prepare_esmi.py", "--src", str(tmp_path / "nothing"), "--out", str(existing)])
    with pytest.raises(sio.OutputExistsError):
        runpy.run_path(str(REPO / "scripts" / "prepare_esmi.py"), run_name="__main__")
    assert existing.read_text() == "keep"


def test_runtime_logs_and_dry_run_records_refuse_protected_paths(tmp_path: Path) -> None:
    from urjasetu import notify

    for target in (REPO / "docs" / "log.jsonl", REPO / "submission" / "calls.json"):
        with pytest.raises(sio.ProtectedPathError):
            sio.append_log(target, "x")
        with pytest.raises(sio.ProtectedPathError):
            sio.replace_state_file(target, "{}")
        with pytest.raises(sio.ProtectedPathError):
            notify.DryRunSender(target).deliver([], notify.Gate(live=False, contacts={}, sms_route_confirmed=False))
    log = tmp_path / "dry.jsonl"
    notify.DryRunSender(log).deliver([], notify.Gate(live=False, contacts={}, sms_route_confirmed=False))
    with pytest.raises(sio.OutputExistsError):  # an earlier dry-run record is never overwritten
        notify.DryRunSender(log).deliver([], notify.Gate(live=False, contacts={}, sms_route_confirmed=False))


def test_weather_cache_refuses_protected_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    import pandas as pd

    from urjasetu import weather

    monkeypatch.setattr(weather, "fetch_archive", lambda *a, **k: pd.DataFrame({"temp_c": [1.0]}))
    monkeypatch.setattr(weather.time, "sleep", lambda s: None)
    with pytest.raises(sio.ProtectedPathError):
        weather.cached_archive("x", 0, 0, "2019-01-01", "2019-01-02", REPO / "docs" / "weather")
    assert not (REPO / "docs" / "weather").exists()


@pytest.mark.parametrize("script", ["run_demo.py", "export_dlt_templates.py", "notify_send.py"])
def test_demo_scripts_write_only_unique_new_locations(script: str) -> None:
    src = (REPO / "scripts" / script).read_text()
    assert "unique_name()" in src or "new_output_dir(" in src
    assert ".write_text(" not in src.replace("d.write_text(", "")


# =============================================================================== F-11 artifact identity and cache

def test_artifact_identity_tracks_harness_and_schema_but_run_id_does_not(cfg: ScenarioConfig) -> None:
    fps = dict(pv.FINGERPRINTS)
    rid = pv.run_id_for(cfg, fps)
    edited = {**fps, "harness_fp": "0" * 64}
    assert pv.run_id_for(cfg, edited) == rid  # presentation-only edits never change the simulation identity
    assert pv.artifact_id_for(rid, edited) != pv.artifact_id_for(rid, fps)
    assert pv.artifact_id_for(rid, fps, schema="other") != pv.artifact_id_for(rid, fps)
    assert pv.artifact_id_for(rid).startswith("art_") and len(pv.artifact_id_for(rid)) == 36


def test_bundle_selection_requires_matching_artifact_identity(bundle, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    rid, art = bundle["meta"]["run_id"], bundle["meta"]["artifact_id"]
    d = write_bundle(bundle, tmp_path)
    assert latest_bundle_path(tmp_path, rid, artifact_id=art) == d / "bundle.json"
    assert latest_bundle_path(tmp_path, rid, artifact_id="art_" + "0" * 32) is None
    assert sio.read_manifest(d)["artifact_id"] == art and sio.read_manifest(d)["bundle_schema"] == pv.BUNDLE_SCHEMA


def test_lab_api_never_serves_a_bundle_from_other_harness_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    import urjasetu.lab.api.app as app_mod

    monkeypatch.setattr(app_mod, "RUNS_DIR", tmp_path)
    app_mod._cache.clear()
    client = TestClient(app_mod.app)
    body = {"preset": "normal", "seed": 20261121, "overrides": {"season_days": 4, "history_days": 150,
                                                                 "fleet": {"n_transformers": 1, "homes_per_transformer": 20}}}
    r1 = client.post("/runs", json=body)
    rid = r1.json()["run_id"]
    assert r1.json()["meta"]["artifact_id"] == pv.artifact_id_for(rid)
    # Simulate a later harness/schema change: the code's artifact identity no longer matches the persisted bundle.
    app_mod._cache.clear()
    monkeypatch.setattr(app_mod, "artifact_id_for", lambda run_id: "art_" + "f" * 32)
    assert client.get(f"/runs/{rid}").status_code == 404  # never the stale bundle
    monkeypatch.setattr(app_mod, "artifact_id_for", pv.artifact_id_for)
    r2 = client.post("/runs", json=body)
    assert r2.json()["cached"] is True and client.get(f"/runs/{rid}").status_code == 200


def test_replicate_and_bundle_publish_unrounded_validation_errors(cfg: ScenarioConfig, bundle) -> None:  # type: ignore[no-untyped-def]
    from urjasetu.lab.runner import replicate

    r = replicate(cfg, 1)
    p = execute_pair(cfg)
    exact = extended_row(cfg, p.world, p.base, p.urja)["m_valid_discharge_max_abs_err_kwh"]
    assert r["rows"][0]["m_valid_discharge_max_abs_err_kwh"] == exact
    # Stage 5D: compare with the EXACT unrounded validation of the same configuration (the previous check, "v == 0.0 or
    # v != round(v, 3)", also passed if rounding had returned, so it was vacuous).
    from urjasetu.lab.metrics import compute as compute_metrics

    exact_v, _ = compute_metrics(cfg, p.world, p.base, p.urja)
    assert bundle["measurement"]["validation"] == exact_v["validation"]
    v = bundle["measurement"]["validation"]["urjasetu"]["discharge_max_abs_err_kwh"]
    assert 0 < v < 5e-4 and v != round(v, 3)  # a real sub-milli-kWh error, published unrounded
    assert "safety_uncertainty" in r


# =============================================================================== F-05 primary safety rate

def _oracle_events(r: dict[str, Any]) -> dict[str, dict[str, int]]:
    """Independent of metrics/safety_metrics: acted outcomes, the engine's breach flag (S01), forget windows rebuilt
    from raw cause arrays, and S02 from raw SOC; one record per (home, start block)."""
    p, cfg = r["pair"], r["cfg"]
    pop, T = p.world.pop, p.urja.soc.shape[0]
    emax = pop.capacity_kwh(cfg.fleet.battery_energy_scale)
    res = np.where(emax > 0, np.maximum(cfg.safety.min_soc_floor, pop.cutoff_frac + cfg.safety.backup_floor_hours
                                        * pop.critical_kw / (pop.eta_inv * np.maximum(emax, 1e-9))), 1.0)
    mains = (p.urja.dt_cause == 0)[:, pop.dt]
    F = cfg.devices.ep1_forget_blocks
    acted = ("COMPLETED", "OPT_OUT", "RESERVE_REACHED", "OUTAGE_SUPERSEDED", "ESTOP")
    out: dict[str, dict[str, int]] = {}
    for o in p.urja.outcomes:
        key = f"{['EP1', 'EP2', 'EP3', 'EP4'][o['mechanism']]}_{'LFP' if pop.lfp[o['h']] else 'LA'}"
        s = out.setdefault(key, {"called": 0, "acted": 0, "s01": 0, "s02": 0, "union": 0, "both": 0})
        s["called"] += 1
        if o["end_reason"] not in acted:
            continue
        s["acted"] += 1
        s01 = bool(o["reserve_breach"])
        s02 = False
        if o.get("forgot"):
            h, t = o["h"], o["actual_end_t"]
            stop = t
            while stop < min(t + F, T) and mains[stop, h]:
                stop += 1
            end = p.urja.soc[stop - 1, h] if stop > t else (p.urja.soc[t - 1, h] if t < T else p.urja.soc[T - 1, h])
            s02 = bool(end < res[h] - 1e-9)
        s["s01"] += s01
        s["s02"] += s02
        s["union"] += s01 or s02
        s["both"] += s01 and s02
    return out


def test_primary_rate_counts_each_acted_event_once(both_run: dict[str, Any]) -> None:
    strata = both_run["s"]["s09_rates"]["strata"]
    oracle = _oracle_events(both_run)
    ck = both_run["s"]["s01_s02_event_checkpoints"]
    assert ck["s01_and_s02"] > 0, "the scenario must contain events violating at both checkpoints"
    assert ck["viol_events"] < both_run["s"]["s01_event_end"]["violations"] + both_run["s"]["s02_overrun_end"][
        "overrun_end_violations"]  # naive S01 + S02 would double count
    for key, o in oracle.items():
        s = strata[key]
        assert (s["called"], s["acted"], s["s01_violations"], s["s02_violations"], s["viol_events"], s["s01_and_s02"]) == \
            (o["called"], o["acted"], o["s01"], o["s02"], o["union"], o["both"]), key
        assert s["viol_events"] == s["s01_only"] + s["s02_only"] + s["s01_and_s02"]
        assert s["viol_per_1000_acted"] == pytest.approx(1000 * o["union"] / o["acted"])
        assert s["viol_per_1000_called"] == pytest.approx(1000 * o["union"] / o["called"])
    for key in set(strata) - set(oracle):
        assert strata[key]["acted"] == strata[key]["called"] == 0 and strata[key]["viol_per_1000_acted"] is None


def test_strata_partition_and_denominators(default_run: dict[str, Any]) -> None:
    s, p = default_run["s"], default_run["pair"]
    strata = s["s09_rates"]["strata"]
    assert sum(x["acted"] for x in strata.values()) == s["s01_event_end"]["acted"] == len(default_run["pd"].urja.acted)
    assert sum(x["called"] for x in strata.values()) == len(p.urja.outcomes)
    assert sum(x["viol_events"] for x in strata.values()) == s["s01_s02_event_checkpoints"]["viol_events"]
    assert sum(x["forget_windows"] for x in strata.values()) == s["s02_overrun_end"]["forget_windows"]
    for x in strata.values():
        if x["acted"] and not x["viol_events"]:
            assert x["upper95_per_1000_acted_if_zero"] == pytest.approx(3000 / x["acted"])
    with pytest.raises(sm.CompositionGuardError):
        sm.compare_rates(s, s, "crude")


# =============================================================================== CODE mutation tests

def _mutant(module: types.ModuleType, old: str, new: str) -> types.ModuleType:
    """Load a copy of a production module with ONE source edit (a code mutant), in the lab package context."""
    src = Path(module.__file__ or "").read_text()
    assert src.count(old) == 1, f"mutation anchor not unique/found: {old}"
    mod = types.ModuleType(f"urjasetu.lab._mutant_{module.__name__.rsplit('.', 1)[-1]}")
    mod.__package__ = "urjasetu.lab"
    mod.__file__ = module.__file__
    sys.modules[mod.__name__] = mod
    try:
        exec(compile(src.replace(old, new), str(module.__file__), "exec"), mod.__dict__)
    finally:
        sys.modules.pop(mod.__name__, None)
    return mod


def _strata_union(s: dict[str, Any]) -> dict[str, int]:
    return {k: v["viol_events"] for k, v in s["s09_rates"]["strata"].items() if v["called"]}


def test_code_mutant_double_counting_is_detected(both_run: dict[str, Any]) -> None:
    mut = _mutant(sm, 's["viol_events"] += ev["s01"] or ev["s02"]', 's["viol_events"] += ev["s01"] + ev["s02"]')
    r = both_run
    s_mut = mut.compute(r["cfg"], r["pair"].world, r["pair"].base, r["pair"].urja, r["pd"])
    oracle = {k: v["union"] for k, v in _oracle_events(r).items()}
    assert _strata_union(r["s"]) == oracle
    assert _strata_union(s_mut) != oracle


def test_code_mutant_s02_comparison_flipped_is_detected(both_run: dict[str, Any]) -> None:
    mut = _mutant(sm, "viol = bool(end_soc < r[h] - 1e-9)", "viol = bool(end_soc > r[h] - 1e-9)")
    r = both_run
    s_mut = mut.compute(r["cfg"], r["pair"].world, r["pair"].base, r["pair"].urja, r["pd"])
    oracle_s02 = sum(v["s02"] for v in _oracle_events(r).values())
    assert r["s"]["s02_overrun_end"]["overrun_end_violations"] == oracle_s02
    assert s_mut["s02_overrun_end"]["overrun_end_violations"] != oracle_s02


def test_code_mutant_holds_excluded_from_s04_is_detected(hold_run: dict[str, Any]) -> None:
    """The engine's own RESTORATION_STAGGER audit counts every ramped home-restoration (EP-4 ramps + EP-3 holds)."""
    mut = _mutant(sm, 'apps += [("hold", w["h"], w["t"], min(w["t_stop"] + RAMP_FOLLOW_BLOCKS, T)) for w in du.hold_windows]',
                  "apps += []")
    r = hold_run
    audit = sum(e["ep3_held"] + e["ep4_ramped"] for e in r["pair"].urja.audit if e.get("type") == "RESTORATION_STAGGER")
    held = sum(e["ep3_held"] for e in r["pair"].urja.audit if e.get("type") == "RESTORATION_STAGGER")
    assert held > 0, "the scenario must contain EP-3 holds"
    assert r["s"]["s04_restoration_ramp"]["applications_total"] == audit
    s_mut = mut.compute(r["cfg"], r["pair"].world, r["pair"].base, r["pair"].urja, r["pd"])
    assert s_mut["s04_restoration_ramp"]["applications_total"] != audit


def _battery_short_while_energised(r: dict[str, Any]) -> bool:
    """Some home's battery runs short during an event, overrun or hold while its DT is energised (the only blocks in
    which the mutant below changes the reconstruction)."""
    d = r["pd"].urja
    open_phys = ((d.labels & (mt.L_EVENT | mt.L_OVERRUN | mt.L_HOLD)) > 0) & d.mains_home
    return bool(np.where(open_phys, d.unserved, 0.0).sum(axis=0).max() > 1e-3
                or np.where(open_phys, d.crit_uns, 0.0).sum(axis=0).max() > 1e-3)


@pytest.fixture(scope="module")
def drain_run(default_run: dict[str, Any]) -> dict[str, Any]:
    if _battery_short_while_energised(default_run):
        return default_run      # the reference Mac: the scenario this test always used
    return first_scenario(lambda s: run_all(small_cfg(**DRAIN_CFG, seed=s)), _battery_short_while_energised,
                          "a battery running short during an event while energised")


# Weak, over-dispatched batteries (biased planner SOC) so that events drain homes to their cut-off.
DRAIN_CFG = dict(fleet={"soh_mean": 0.55}, faults={"soc_estimate_bias": 0.25})


def test_code_mutant_in_unserved_reconstruction_is_caught_by_validation(drain_run: dict[str, Any]) -> None:
    """Drop the event/overrun/hold term from the reconstructed serving rule: validate() (the mutant's own) must report
    disagreement with the engine's per-home and per-DT records."""
    mut = _mutant(mt, "serve = pop.has_inverter & (~mains | open_phys)", "serve = pop.has_inverter & ~mains")
    r = drain_run
    assert _battery_short_while_energised(r)
    pd_mut = mut.derive_pair(r["cfg"], r["pair"].world, r["pair"].base, r["pair"].urja)
    v = mut.validate(r["pair"].world, r["pair"].urja, pd_mut.urja)
    assert v["unserved_max_abs_err_kwh"] > 1e-3 or v["critical_unserved_max_abs_err_kwh"] > 1e-3 \
        or v["critical_interrupt_count_mismatch_homes"] > 0
    good = mt.validate(r["pair"].world, r["pair"].urja, r["pd"].urja)
    assert good["critical_interrupt_count_mismatch_homes"] == 0 and good["unserved_max_abs_err_kwh"] < 1e-6


# =============================================================================== F-09 S04

def test_s04_deduplicates_applications_sharing_a_next_outage(default_run: dict[str, Any]) -> None:
    r = default_run
    base = r["s"]["s04_restoration_ramp"]
    pd2 = copy.copy(r["pd"])
    pd2.urja = copy.copy(r["pd"].urja)
    w = next(w for w in r["pd"].urja.ramp_windows if w["kind"] == "restore")
    pd2.urja.ramp_windows = [*r["pd"].urja.ramp_windows, {**w, "t": w["t"] + 1}]  # an overlapping second application
    s2 = sm.compute(r["cfg"], r["pair"].world, r["pair"].base, r["pair"].urja, pd2)["s04_restoration_ramp"]
    assert s2["applications_total"] == base["applications_total"] + 1
    assert s2["distinct_next_outages"] == base["distinct_next_outages"]
    assert s2["deficit_at_next_outage_kwh_sum"] == pytest.approx(base["deficit_at_next_outage_kwh_sum"])
    assert s2["paired_harm_events"] == base["paired_harm_events"]


def test_s04_includes_holds_and_reports_rates_with_denominators(hold_run: dict[str, Any]) -> None:
    s4 = hold_run["s"]["s04_restoration_ramp"]
    assert s4["applications_total"] == s4["ramp_applications"] + s4["ep3_holds"]
    assert s4["by_kind"]["hold"]["applications"] == len(hold_run["pd"].urja.hold_windows) > 0
    rt = s4["rates"]
    assert rt["denominator_ramped_home_restorations"] == s4["applications_total"]
    assert rt["numerators"]["s04c_harm_events"] == s4["paired_harm_events"]
    assert s4["distinct_next_outages"] <= s4["applications_followed_by_outage"]


# =============================================================================== F-06/F-10 measurement gaps

def test_unserved_reconstruction_matches_engine_records(default_run: dict[str, Any]) -> None:
    p, pd_ = default_run["pair"], default_run["pd"]
    for run, der in ((p.base, pd_.base), (p.urja, pd_.urja)):
        v = mt.validate(p.world, run, der)
        assert v["critical_interrupt_count_mismatch_homes"] == 0
        assert v["critical_unserved_max_abs_err_kwh"] < 1e-6 and v["dt_critical_unserved_max_abs_err_kwh"] < 1e-6
        assert v["unserved_max_abs_err_kwh"] < 1e-6 and v["dt_unserved_energised_max_abs_err_kwh"] < 1e-6
        assert v["dt_unserved_outage_min_nonresidential_kwh"] >= -1e-9


def test_cihh_theta_is_nested(default_run: dict[str, Any]) -> None:
    for arm in ("baseline", "urjasetu"):
        lv = default_run["m"]["levels"][arm]
        assert lv["cihh_theta_0.5"] <= lv["cihh_theta_0.1"] <= lv["cihh"] + 1e-9


def test_m_g02_home_change_distribution(default_run: dict[str, Any]) -> None:
    for name, g in default_run["m"]["groups"].items():
        for metric, dist in g["home_change_distribution"].items():
            assert dist["homes_better"] + dist["homes_same"] + dist["homes_worse"] == g["homes"], (name, metric)
            q = [v for v in dist["avoided_per_home_quantiles"].values() if v is not None]
            assert q == sorted(q)


def test_m_p03_p04_p06(default_run: dict[str, Any]) -> None:
    pt, p = default_run["m"]["participants"], default_run["pair"]
    pop = p.world.pop
    wc = pt["worst_case"]["critical_kwh"]
    assert wc["seed"] == default_run["cfg"].seed
    if wc["hh_id"] is not None:
        h = pop.hh_id.index(wc["hh_id"])
        assert pop.participant[h]
        assert wc["increment"] == pytest.approx(p.urja.home["critical_unserved_kwh"][h] - p.base.home["critical_unserved_kwh"][h])
        assert wc["increment"] == pytest.approx(pt["worst_added_critical_kwh"])
    strata = pt["strata_mech_chem_segment"]
    assert len(strata) == 4 * 2 * 3
    assert sum(s["participants"] for s in strata.values()) == pt["participants"]
    assert sum(s["harmed_kwh_criterion"] for s in strata.values()) == pt["harmed_kwh_criterion"]
    assert sum(s["added_critical_kwh"] for s in strata.values()) == pytest.approx(pt["added_critical_kwh"])
    hc = pt["harm_cause"]
    for counts in hc["blocks_by_heuristic_label"].values():
        assert sum(counts.values()) == hc["harm_blocks"]
    assert (hc["harm_blocks"] > 0) == (hc["harmed_homes_kwh_criterion"] > 0)
    assert "HEURISTIC" in hc["status"]


def test_m_b04_soc_summary(default_run: dict[str, Any]) -> None:
    ss = default_run["m"]["battery"]["soc_summary"]
    assert ss["P"]["urjasetu"]["homes"] == default_run["m"]["participants"]["participants"]
    for g in ss.values():
        for arm in ("baseline", "urjasetu"):
            a = g[arm]
            if a["homes"]:
                assert 0 <= a["min_soc"] <= a["mean_of_home_min_soc"] <= a["time_weighted_mean_soc"] <= 1
                assert a["mean_soc_at_outage_onset"] is None or 0 <= a["mean_soc_at_outage_onset"] <= 1


def test_f10_household_and_feeder_unserved_are_separate_and_reconcile(default_run: dict[str, Any]) -> None:
    m = default_run["m"]
    for arm in ("baseline", "urjasetu"):
        u = m["energy"]["unserved"][arm]
        assert abs(u["household_reconciliation_residual_kwh"]) < 1e-6
        assert u["household_unserved_outage_kwh"] + u["household_unserved_energised_kwh"] == pytest.approx(
            m["levels"][arm]["unserved_kwh"])
        assert u["nonres_unserved_outage_kwh"] >= -1e-9
        assert u["feeder_unserved_outage_incl_nonres_kwh"] >= u["household_unserved_outage_kwh"] - 1e-9
    assert "never compare" in m["energy"]["unserved_terminology"]


def test_s05_s06_s08_breakdowns(default_run: dict[str, Any]) -> None:
    s = default_run["s"]
    s5 = s["s05_paired_exposure"]
    strata = s5["by_mechanism_chemistry"]
    for f in ("paired_excess_blocks", "paired_relieved_blocks", "homes"):
        assert sum(v[f] for k, v in strata.items() if k.startswith("P_")) == s5["by_group"]["P"][f]
        assert sum(v[f] for k, v in strata.items() if k.startswith("INP_")) == s5["by_group"]["INP"][f]
    for e in s["s06_depth"]["worst_episodes"]:
        assert {"hh_id", "seed", "soh", "heuristic_label", "critical_load_lost", "duration_h"} <= set(e)
        assert e["heuristic_label"] in mt.HEURISTIC_LABELS
    s8 = s["s08_cutoff"]
    for name in ("urjasetu_only", "baseline_only", "both"):
        assert sum(s8[f"{name}_episodes_by_label"].values()) == s8[f"{name}_episodes"]
        assert sum(s8[f"{name}_blocks_by_label"].values()) == s8[f"{name}_blocks"]


# =============================================================================== S11 uncertainty

@settings(max_examples=80, deadline=None)
@given(st.lists(st.tuples(st.integers(0, 50), st.integers(1, 200)), min_size=1, max_size=20))
def test_design_effect_properties(pairs: list[tuple[int, int]]) -> None:
    y = [min(a, b) for a, b in pairs]
    n = [b for _, b in pairs]
    de = sm.design_effect(y, n)
    m_bar = sum(n) / len(n)
    assert de["m_bar"] == pytest.approx(m_bar)
    if de["icc_estimable"]:
        assert 0.0 <= de["icc"] <= 1.0
        assert 1.0 - 1e-12 <= de["deff"] <= max(m_bar, 1.0) + 1e-9
    else:
        assert de["deff"] == pytest.approx(max(m_bar, 1.0))
    if sum(y) == 0:
        assert not de["icc_estimable"]


def test_design_effect_known_cases() -> None:
    homogeneous = sm.design_effect([10, 10, 10, 10], [100, 100, 100, 100])
    assert homogeneous["icc"] == pytest.approx(0.0) and homogeneous["deff"] == pytest.approx(1.0)
    clustered = sm.design_effect([100, 0, 0, 0], [100, 100, 100, 100])
    assert clustered["icc"] == pytest.approx(1.0) and clustered["deff"] == pytest.approx(100.0)
    zero = sm.zero_count_upper_bounds([100, 100, 100, 100], [0, 0, 0, 0])
    assert zero["applies"] and zero["n_eff"] == pytest.approx(4.0)  # each seed one observation
    assert zero["naive_upper"] == pytest.approx(3 / 400) and zero["cluster_conservative_upper"] == pytest.approx(3 / 4)
    assert zero["clopper_pearson_upper_n_eff"] == pytest.approx(1 - 0.05 ** 0.25)


def test_across_seeds_keeps_numerators_denominators_and_zero_bounds(cfg: ScenarioConfig) -> None:
    from urjasetu.lab.runner import replicate

    r = replicate(cfg, 2)
    su = r["safety_uncertainty"]
    assert su["caveats"] and su["strata"]
    for key, e in su["strata"].items():
        assert len(e["viol_events_per_seed"]) == len(e["acted_per_seed"]) == 2
        assert e["numerator"] == sum(e["viol_events_per_seed"]) and e["denominator"] == sum(e["acted_per_seed"])
        assert ("zero_count_upper95_per_1000" in e) == (e["denominator"] > 0 and e["numerator"] == 0), key


# =============================================================================== INV-14 study-report validator

def test_study_report_validator_accepts_real_and_rejects_incomplete(bundle, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    assert study_report_problems(bundle) == []
    validate_study_report(bundle)
    for sec in ("s02_overrun_end", "s04_restoration_ramp", "s01_s02_event_checkpoints"):
        b = copy.deepcopy(bundle)
        del b["safety_measurement"][sec]
        with pytest.raises(StudyReportError, match=sec):
            validate_study_report(b)
        with pytest.raises(StudyReportError):
            write_bundle(b, tmp_path)  # refused BEFORE anything is written
    b = copy.deepcopy(bundle)
    del b["safety_measurement"]["s02_overrun_end"]["forget_windows"]  # a rate without its denominator
    assert any("forget_windows" in x for x in study_report_problems(b))
    assert not (tmp_path / bundle["meta"]["run_id"]).exists()
    assert study_report_problems({"presets": {}}) and study_report_problems({"rows": []})
    assert any("lacks" in x for x in study_report_problems({"rows": [{"seed": 1}], "safety_uncertainty": {}}))


# =============================================================================== F-13 the guard really fails

def test_session_guard_fails_a_session_that_modifies_a_guarded_file(tmp_path: Path) -> None:
    repo = tmp_path / "fake"
    (repo / "docs" / "results").mkdir(parents=True)
    (repo / "docs" / "a.txt").write_text("published")
    bench = repo / "docs" / "results" / "benchmark.json"
    bench.write_text("{}")
    sha = hashlib.sha256(b"{}").hexdigest()
    (repo / "conftest.py").write_text(textwrap.dedent(f"""
        from pathlib import Path
        import pytest
        from _protected_guard import problems, snapshot
        REPO = Path({str(repo)!r})
        _B = {{}}
        def pytest_sessionstart(session):
            _B.update(snapshot(REPO, ("docs",)))
        def pytest_sessionfinish(session, exitstatus):
            found = problems(_B, snapshot(REPO, ("docs",)), REPO / "docs/results/benchmark.json", {sha!r})
            if found:
                print("PROTECTED-PATH GUARD FAILED: " + "; ".join(found))
                session.exitstatus = pytest.ExitCode.TESTS_FAILED
    """))
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(REPO / "tests"), str(REPO / "src")])}
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(repo), str(repo)]
    (repo / "test_clean.py").write_text("def test_ok():\n    assert True\n")
    clean = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, env=env, timeout=120)
    assert clean.returncode == 0, clean.stdout + clean.stderr
    (repo / "test_dirty.py").write_text(f"def test_tamper():\n    open({str(repo / 'docs' / 'a.txt')!r}, 'w').write('x')\n")
    dirty = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, env=env, timeout=120)
    assert dirty.returncode == 1 and "PROTECTED-PATH GUARD FAILED" in dirty.stdout and "docs/a.txt" in dirty.stdout
    (repo / "test_dirty.py").unlink()
    (repo / "docs" / "a.txt").write_text("published")
    (repo / "test_bench.py").write_text(f"def test_bench():\n    open({str(bench)!r}, 'w').write('[]')\n")
    b = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, env=env, timeout=120)
    assert b.returncode == 1 and "benchmark.json hash" in b.stdout
