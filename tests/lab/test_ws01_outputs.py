"""WS-01 output protection (Stage 4 v1.3, 02 C.3, REQ-PROV-02/04): no writer, legacy or new, can overwrite an
existing output or write into a protected or published path, under any option. Covers safe_io, ``urjasetu run``,
``urjasetu benchmark``, ``urjasetu suite``, ``write_bundle``, the lab API persistence and the two result scripts."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

from urjasetu.lab import cli
from urjasetu.lab import safe_io as sio
from urjasetu.lab.report import latest_bundle_path, write_bundle
from urjasetu.lab.time_features import DEFAULT_VERSION

REPO = sio.REPO_ROOT
BENCH = REPO / "docs" / "results" / "benchmark.json"


# ---------- safe_io primitives ----------

def test_protected_roots_include_builtin_and_manifest() -> None:
    roots = {r.relative_to(REPO.resolve()).as_posix() for r in sio.protected_roots() if REPO.resolve() in r.parents}
    assert {"docs", "submission", "scenarios", "src", "tests", "docs/results"} <= roots


@pytest.mark.parametrize("rel", ["docs/results/benchmark.json", "docs/results/new.json", "submission/x.md",
                                 "docs/FINAL_BENCHMARK_REPORT.md", "scenarios/normal.yaml", "src/urjasetu/x.py",
                                 "README.md", "RUNNING.md", "protected_paths.txt"])
def test_protected_targets_refused(rel: str) -> None:
    with pytest.raises(sio.ProtectedPathError):
        sio.check_not_protected(REPO / rel)


def test_dotdot_and_symlink_traversal_refused(tmp_path: Path) -> None:
    with pytest.raises(sio.ProtectedPathError):
        sio.check_not_protected(tmp_path / ".." / "x")
    link = tmp_path / "sneaky"
    link.symlink_to(REPO / "docs" / "results")
    with pytest.raises(sio.ProtectedPathError):
        sio.check_not_protected(link / "benchmark.json")
    with pytest.raises(sio.ProtectedPathError):
        sio.write_new_file(link / "new.json", "{}")
    with pytest.raises(sio.ProtectedPathError):
        sio.SafeDir(link / "newdir")


def test_safedir_is_new_and_exclusive(tmp_path: Path) -> None:
    with sio.SafeDir(tmp_path / "a") as d:
        d.write_text("f.txt", "one")
        with pytest.raises(sio.OutputExistsError):
            d.write_text("f.txt", "two")
        with pytest.raises(ValueError):
            d.write_text("../escape.txt", "x")
        m = d.write_manifest()
    assert (tmp_path / "a" / "f.txt").read_text() == "one"
    assert json.loads(m.read_text())["files"]["f.txt"]["bytes"] == 3
    with pytest.raises(sio.OutputExistsError):
        sio.SafeDir(tmp_path / "a")


def test_safedir_does_not_follow_a_planted_symlink(tmp_path: Path) -> None:
    target = tmp_path / "victim.txt"
    target.write_text("original")
    with sio.SafeDir(tmp_path / "d") as d:
        os.symlink(target, d.staging_path / "out.txt")
        with pytest.raises(OSError):
            d.write_text("out.txt", "attack")
    assert target.read_text() == "original"


def test_write_new_file_refuses_existing(tmp_path: Path) -> None:
    p = tmp_path / "x.json"
    sio.write_new_file(p, "1")
    with pytest.raises(sio.OutputExistsError):
        sio.write_new_file(p, "2")
    assert p.read_text() == "1"


def test_new_output_dirs_are_unique(tmp_path: Path) -> None:
    a, b = sio.new_output_dir("benchmarks", root=tmp_path), sio.new_output_dir("benchmarks", root=tmp_path)
    a.close()
    b.close()
    assert a.path != b.path and a.path.parent == b.path.parent == tmp_path / "benchmarks"


def test_no_bypass_switches_exist() -> None:
    src = Path(sio.__file__).read_text() + Path(cli.__file__).read_text()
    for token in ("--force", "--overwrite", "os.environ"):
        assert token not in src, token


# ---------- CLI writers ----------

def _fake_replicate(cfg, n):  # type: ignore[no-untyped-def]
    """A minimal replicate result that satisfies the INV-14 study-report validator (S02/S04 keys present)."""
    from urjasetu.lab.study_report import REQUIRED_ROW_KEYS

    return {"stats": {"avoided_critical_interruption_household_hours": {"mean": 0, "p10": 0, "p90": 0},
                      "delivered_kwh": {"mean": 0}, "resource_inr_per_year": {"mean": 0}},
            "verdicts": {}, "seeds": [cfg.seed], "rows": [{"seed": cfg.seed, **dict.fromkeys(REQUIRED_ROW_KEYS, 0.0)}],
            "safety_uncertainty": {"strata": {}}}


@pytest.mark.parametrize("cmd", ["benchmark", "suite"])
@pytest.mark.parametrize("flag", ["--force", "--overwrite"])
def test_cli_has_no_overwrite_or_force_option(cmd: str, flag: str) -> None:
    with pytest.raises(SystemExit):
        cli.main([cmd, flag])


@pytest.mark.parametrize("cmd", ["benchmark", "suite"])
def test_cli_refuses_protected_and_existing_out(cmd: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = BENCH.read_bytes()
    assert cli.main([cmd, "--out", str(BENCH)]) == 2
    assert cli.main([cmd, "--out", str(REPO / "docs" / "results" / "brand_new.json")]) == 2
    existing = tmp_path / "exists.json"
    existing.write_text("keep")
    assert cli.main([cmd, "--out", str(existing)]) == 2
    assert existing.read_text() == "keep" and BENCH.read_bytes() == before
    assert not (REPO / "docs" / "results" / "brand_new.json").exists()
    assert "refused" in capsys.readouterr().err


def test_cli_benchmark_default_is_unique_and_outside_protected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", tmp_path / "runs")
    monkeypatch.setattr(cli, "replicate", _fake_replicate)
    assert cli.main(["benchmark", "--seeds", "1", "--presets", "normal"]) == 0
    assert cli.main(["benchmark", "--seeds", "1", "--presets", "normal"]) == 0
    outs = sorted((tmp_path / "runs" / "benchmarks").glob("*/benchmark.json"))
    assert len(outs) == 2 and outs[0].parent != outs[1].parent
    data = json.loads(outs[0].read_text())
    assert "invocation" in data["provenance"] and (outs[0].parent / "MANIFEST.json").exists()


def test_cli_benchmark_explicit_new_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "replicate", _fake_replicate)
    out = tmp_path / "sub" / "b.json"
    assert cli.main(["benchmark", "--seeds", "1", "--presets", "normal", "--out", str(out)]) == 0
    assert out.exists()
    side = json.loads((tmp_path / "sub" / "b.json.MANIFEST.json").read_text())  # F-14: explicit --out gets a manifest
    import hashlib

    assert side["sha256"] == hashlib.sha256(out.read_bytes()).hexdigest() and side["complete"] is True
    data = json.loads(out.read_text())
    inv = data["provenance"]["invocation"]
    assert inv["started_utc"] <= inv["recorded_utc"]  # F-14: the real start, captured before the work
    assert cli.main(["benchmark", "--seeds", "1", "--presets", "normal", "--out", str(out)]) == 2


def test_cli_suite_default_is_unique(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import urjasetu.lab.suite as suite_mod

    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", tmp_path / "runs")
    monkeypatch.setattr(suite_mod, "run_suite", lambda seed=None: {"rows": [], "passed": 0, "total": 0, "seed": seed,
                                                                   "forecast_harmonic_features": DEFAULT_VERSION})
    monkeypatch.setattr(suite_mod, "markdown", lambda res: "table")
    assert cli.main(["suite"]) == 0 and cli.main(["suite"]) == 0
    outs = sorted((tmp_path / "runs" / "suites").glob("*/scenario_suite.json"))
    assert len(outs) == 2 and all((o.parent / "scenario_suite.md").exists() for o in outs)


def test_cli_run_and_write_bundle_never_overwrite(bundle, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    d1 = write_bundle(bundle, tmp_path)
    first = (d1 / "bundle.json").read_bytes()
    d2 = write_bundle(bundle, tmp_path)
    assert d1 != d2 and d1.parent == d2.parent == tmp_path / bundle["meta"]["run_id"]
    assert (d1 / "bundle.json").read_bytes() == first
    assert latest_bundle_path(tmp_path, bundle["meta"]["run_id"]) in (d1 / "bundle.json", d2 / "bundle.json")
    assert json.loads((d2 / "MANIFEST.json").read_text())["files"]["bundle.json"]["sha256"]
    with pytest.raises(sio.ProtectedPathError):
        write_bundle(bundle, REPO / "docs" / "results")
    with pytest.raises(sio.ProtectedPathError):
        write_bundle(bundle, REPO / "submission")


def test_cli_run_refuses_protected_root() -> None:
    assert cli.main(["run", "--preset", "normal", "--out", str(REPO / "docs" / "results")]) == 2


# ---------- lab API persistence ----------

def test_lab_api_persists_new_directories_without_overwrite(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    import urjasetu.lab.api.app as app_mod

    app_mod.RUNS_DIR = tmp_path
    app_mod._cache.clear()
    client = TestClient(app_mod.app)
    body = {"preset": "normal", "seed": 4242, "overrides": {"season_days": 5, "history_days": 150,
                                                             "fleet": {"n_transformers": 1, "homes_per_transformer": 20}}}
    r1 = client.post("/runs", json=body)
    assert r1.status_code == 201
    rid = r1.json()["run_id"]
    app_mod._cache.clear()  # force the second request past the in-memory cache to the disk copy
    r2 = client.post("/runs", json=body)
    assert r2.status_code == 201 and r2.json()["cached"] is True
    assert len(list((tmp_path / rid).glob("*/bundle.json"))) == 1  # read back, not rewritten
    assert client.get(f"/runs/{rid}").status_code == 200
    assert client.get("/health").json()["fingerprints"]["physics_fp"]


# ---------- result scripts ----------

@pytest.mark.parametrize("script", ["measure_performance.py", "make_benchmark_tables.py"])
def test_scripts_have_no_protected_default_and_use_safe_writer(script: str) -> None:
    src = (REPO / "scripts" / script).read_text()
    assert "new_output_dir(" in src
    assert ".write_text(" not in src.replace("d.write_text(", "")
    code = compile(src, script, "exec")
    names = set(code.co_names)
    assert "OUT" not in names


def test_make_benchmark_tables_writes_only_new_run_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the table generator for real but with the slow inputs stubbed; it must not touch docs/."""
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", tmp_path / "runs")
    import urjasetu.lab.runner as runner_mod
    import urjasetu.pipeline as pipe

    real = runner_mod.run_scenario
    monkeypatch.setattr(runner_mod, "run_scenario", lambda cfg: real(cfg.model_copy(update={
        "season_days": 5, "history_days": 150, "fleet": cfg.fleet.model_copy(update={"n_transformers": 1,
                                                                                    "homes_per_transformer": 20})})))
    before = {p: p.read_bytes() for p in (REPO / "docs").rglob("*.md")}
    try:
        monkeypatch.setattr(pipe, "run_pipeline", _fake_pipeline)
        runpy.run_path(str(REPO / "scripts" / "make_benchmark_tables.py"), run_name="not_main")["main"]()
    finally:
        after = {p: p.read_bytes() for p in (REPO / "docs").rglob("*.md")}
    assert before == after
    outs = list((tmp_path / "runs" / "benchmark_tables").glob("*/benchmark_tables.md"))
    assert len(outs) == 1


def _fake_pipeline(**_: object) -> object:
    from types import SimpleNamespace

    m = {k: 0.0 for k in ("mae_model_kw", "mae_baseline_kw", "mae_evening_model_kw", "mae_evening_baseline_kw",
                          "coverage_p10_p90")}
    o = {k: 0.0 for k in ("auc", "auc_supply_on", "brier_model", "brier_base_rate", "precision_supply_on",
                          "recall_supply_on")}
    return SimpleNamespace(forecast_metrics=m, outage_metrics=o, safety={}, rounds=[], targets=[], sources={"x": "y"})


def test_measure_performance_imports_cleanly_without_writing() -> None:
    r = subprocess.run([sys.executable, "-c", "import runpy; runpy.run_path('scripts/measure_performance.py', "
                        "run_name='not_main')"], cwd=REPO, capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": str(REPO / "src")})
    assert r.returncode == 0, r.stderr
