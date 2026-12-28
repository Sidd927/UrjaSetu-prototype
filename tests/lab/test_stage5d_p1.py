"""Stage 5D P1 remediation tests: every user-supplied output path, hard-link aliases, sidecar rollback, structural
regression faults in every platform mode, outage-shortened safety classification, zero-count CIs, the clarified M-E09
post-event window (known answers), heuristic-label known answers, finiteness, and archive-name containment.
Everything is SIMULATED on SYNTHETIC data; nothing changes the engine."""

from __future__ import annotations

import copy
import json
import math
import os
import runpy
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from conftest import small_cfg
from urjasetu.lab import cli
from urjasetu.lab import metrics as mt
from urjasetu.lab import provenance as pv
from urjasetu.lab import safe_io as sio
from urjasetu.lab import safety_metrics as sm
from urjasetu.lab.config import BLOCKS_PER_DAY
from urjasetu.lab.orchestration import execute_pair

REPO = sio.REPO_ROOT
BENCH = REPO / "docs" / "results" / "benchmark.json"


def run_all(cfg: Any) -> dict[str, Any]:
    p = execute_pair(cfg)
    m, pd_ = mt.compute(cfg, p.world, p.base, p.urja)
    return {"cfg": cfg, "pair": p, "m": m, "pd": pd_, "s": sm.compute(cfg, p.world, p.base, p.urja, pd_)}


@pytest.fixture()
def fake_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "docs" / "results").mkdir(parents=True)
    (repo / "docs" / "results" / "benchmark.json").write_text("{}")
    return repo


# =============================================================================== FIX 1 (F-03): every --out path

def _variants(tmp_path: Path) -> list[Path]:
    link = tmp_path / "into_results"
    if not link.exists():
        link.symlink_to(REPO / "docs" / "results")
    return [BENCH, REPO / "docs" / "results" / "new.json", REPO / "DOCS" / "results" / "new.json",
            REPO / "Submission" / "x.json", link / "via_symlink.json", tmp_path / "a" / ".." / "b.json",
            REPO / "scenarios" / "x.json", REPO / "src" / "x.json", REPO / "evidence" / "stage4-ws01-ws02" / "g1-baseline"
            / "20261202T053135Z-1253d16b" / "x.json"]


@pytest.mark.parametrize("cmd", ["benchmark", "suite", "run"])
def test_every_cli_out_refuses_protected_case_symlink_and_traversal(cmd: str, tmp_path: Path,
                                                                    capsys: pytest.CaptureFixture[str]) -> None:
    before = BENCH.read_bytes()
    for target in _variants(tmp_path):
        out = str(target.parent if cmd == "run" else target)
        assert cli.main([cmd, "--out", out]) == 2, target
        assert "refused" in capsys.readouterr().err
    assert BENCH.read_bytes() == before
    assert not (REPO / "docs" / "results" / "new.json").exists()


@pytest.mark.parametrize("cmd", ["benchmark", "suite"])
def test_cli_out_refuses_an_existing_sidecar_manifest(cmd: str, tmp_path: Path) -> None:
    out = tmp_path / "r.json"
    (tmp_path / "r.json.MANIFEST.json").write_text("{}")
    assert cli.main([cmd, "--out", str(out)]) == 2
    assert not out.exists()


def test_prepare_esmi_refuses_existing_sidecar_before_any_work(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    out = tmp_path / "hourly.csv"
    (tmp_path / "hourly.csv.MANIFEST.json").write_text("{}")
    monkeypatch.setattr(sys, "argv", ["prepare_esmi.py", "--src", str(tmp_path / "nothing"), "--out", str(out)])
    with pytest.raises(sio.OutputExistsError):
        runpy.run_path(str(REPO / "scripts" / "prepare_esmi.py"), run_name="__main__")
    assert not out.exists()


@pytest.mark.parametrize("bad", ["/etc", "../docs", "a/b", "..", "", "Docs", "x" * 70])
def test_archive_evidence_names_cannot_escape_evidence(bad: str, tmp_path: Path) -> None:
    notes = tmp_path / "n.md"
    notes.write_text("n")
    src = tmp_path / "f.txt"
    src.write_text("x")
    main = runpy.run_path(str(REPO / "scripts" / "archive_evidence.py"), run_name="not_main")["main"]
    before = sorted(str(p) for p in (REPO / "evidence").rglob("*"))
    for argv in (["--series", bad, "--label", "ok"], ["--series", "ok", "--label", bad]):
        with pytest.raises(SystemExit, match="refused"):
            main([*argv, "--notes", str(notes), str(src)])
    assert sorted(str(p) for p in (REPO / "evidence").rglob("*")) == before
    assert not Path("/etc/ok").exists()


def test_reporting_and_dry_run_writers_refuse_every_variant(tmp_path: Path) -> None:
    from urjasetu import notify
    from urjasetu.reporting import export_csv, export_json

    gate = notify.Gate(live=False, contacts={}, sms_route_confirmed=False)
    for target in _variants(tmp_path):
        for write in (lambda p: export_csv([], p), lambda p: export_json([], p),
                      lambda p: notify.DryRunSender(p).deliver([], gate)):
            with pytest.raises((sio.ProtectedPathError, sio.OutputExistsError)):
                write(target)


# =============================================================================== FIX 2 (F-04): safe_io

def test_append_log_refuses_a_hard_link_alias_of_a_protected_file(fake_repo: Path, tmp_path: Path) -> None:
    published = fake_repo / "docs" / "results" / "benchmark.json"
    alias = tmp_path / "harmless.jsonl"
    os.link(published, alias)  # same inode; the path and its ancestors are NOT protected
    sio.check_not_protected(alias, fake_repo)  # the path check alone cannot see the alias ...
    with pytest.raises(sio.ProtectedPathError, match="hard links"):
        sio.append_log(alias, "attack\n", fake_repo)  # ... the link-count check refuses it
    assert published.read_text() == "{}"
    plain = tmp_path / "ok.jsonl"
    sio.append_log(plain, "a\n", fake_repo)
    sio.append_log(plain, "b\n", fake_repo)
    assert plain.read_text() == "a\nb\n"  # a normal log still appends


def test_replace_state_file_never_modifies_a_hard_linked_original(fake_repo: Path, tmp_path: Path) -> None:
    published = fake_repo / "docs" / "results" / "benchmark.json"
    alias = tmp_path / "state.json"
    os.link(published, alias)
    sio.replace_state_file(alias, '{"new": 1}', fake_repo)
    assert published.read_text() == "{}" and json.loads(alias.read_text()) == {"new": 1}


def test_write_new_file_rolls_back_when_the_sidecar_cannot_be_published(tmp_path: Path,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    real = sio._publish_file
    calls = {"n": 0}

    def flaky(dfd: int, name: str, data: bytes) -> tuple[int, int]:
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError(28, "No space left on device")
        return real(dfd, name, data)

    monkeypatch.setattr(sio, "_publish_file", flaky)
    with pytest.raises(OSError, match="No space"):
        sio.write_new_file(tmp_path / "r" / "x.json", "{}")
    assert list((tmp_path / "r").iterdir()) == []  # no result without its manifest, no temporary file


# =============================================================================== regression script modes

def _regression(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cand: dict[str, Any], is_reference: bool) -> int:
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", tmp_path / "runs")
    monkeypatch.setattr(pv, "reference_platform_status", lambda: {"is_reference": is_reference, "mismatches": {}})
    path = tmp_path / f"cand-{len(list(tmp_path.glob('cand-*')))}.json"
    path.write_text(json.dumps(cand))
    main = runpy.run_path(str(REPO / "scripts" / "check_legacy_regression.py"), run_name="not_main")["main"]
    return int(main([str(path)]))


@pytest.fixture(scope="module")
def reference() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(BENCH.read_text())
    data.pop("provenance", None)
    return data


@pytest.mark.parametrize("is_reference", [True, False])
def test_regression_script_structural_faults_fail_in_every_mode(reference: dict[str, Any], is_reference: bool,
                                                                tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _regression(tmp_path, monkeypatch, reference, is_reference) == 0  # exact copy
    numeric = copy.deepcopy(reference)
    numeric["presets"]["normal"]["rows"][0]["delivered_kwh"] += 1.0
    assert _regression(tmp_path, monkeypatch, numeric, is_reference) == (1 if is_reference else 0)
    for mutate in (lambda c: c["presets"].pop("normal"),
                   lambda c: c["presets"]["normal"]["rows"].pop(),
                   lambda c: c["presets"]["normal"]["rows"][0].pop("delivered_kwh"),
                   lambda c: c["presets"]["normal"]["stats"].pop("delivered_kwh"),
                   lambda c: c["presets"]["normal"].pop("rows"),
                   lambda c: c.__setitem__("presets", {})):
        bad = copy.deepcopy(reference)
        mutate(bad)
        assert _regression(tmp_path, monkeypatch, bad, is_reference) == 1


# =============================================================================== FIX 3 (F-05): outage-shortened

OUTAGE_CFG = dict(fleet={"mechanism_mix": {"EP1": 1.0, "EP2": 0.0, "EP3": 0.0, "EP4": 0.0}, "soh_mean": 0.55},
                  devices={"ep1_compliance": 1.0}, faults={"soc_estimate_bias": 0.25})


@pytest.fixture(scope="module")
def superseded_run() -> dict[str, Any]:
    """An outage forced at the first block in which a breaching event is already below reserve: the event ends
    OUTAGE_SUPERSEDED with an observed event-end violation (the burned-seed benchmark contains none)."""
    cfg = small_cfg(**OUTAGE_CFG)
    p = execute_pair(cfg)
    r = mt.true_reserve_soc(cfg, p.world)
    for o in p.urja.outcomes:
        if o.get("reserve_breach"):
            h = o["h"]
            early = [t for t in range(o["start_t"] + 1, o["actual_end_t"]) if p.urja.soc[t - 1, h] < r[h] - 1e-6]
            if early:
                t, k = early[0], int(p.world.pop.dt[h])
                forced = small_cfg(**{**OUTAGE_CFG, "faults": {**OUTAGE_CFG["faults"],
                                                               "forced_outages": [(k, t // 96, t % 96, 3)]}})
                return {**run_all(forced), "h": h, "t": t}
    pytest.fail("scenario must contain a breaching event below reserve before its last block")


def test_outage_shortened_violations_are_included_but_classified_separately(superseded_run: dict[str, Any]) -> None:
    s, p = superseded_run["s"], superseded_run["pair"]
    hit = [o for o in p.urja.outcomes if o["h"] == superseded_run["h"] and o["end_reason"] == "OUTAGE_SUPERSEDED"
           and o["reserve_breach"]]
    assert hit, "the forced outage must supersede the event below reserve"
    ck = s["s01_s02_event_checkpoints"]
    assert s["s01_event_end"]["outage_superseded_violations"] >= 1
    assert ck["viol_events_outage_shortened"] >= 1  # classified separately ...
    assert ck["viol_events"] == ck["viol_events_outage_shortened"] + ck["viol_events_not_outage_shortened"]  # ... and included
    acted_superseded = sum(1 for o in p.urja.outcomes if o["end_reason"] == "OUTAGE_SUPERSEDED")
    assert ck["outage_superseded_events"] == acted_superseded
    for st in s["s09_rates"]["strata"].values():
        assert st["viol_events_outage_shortened"] <= st["outage_shortened_events"] <= st["acted"]
        assert st["viol_events"] == st["viol_events_outage_shortened"] + st["viol_events_not_outage_shortened"]
    # Stage 5F (N-01): no blanket non-attribution; the relation to the programme is MEASURED by the paired comparison.
    assert not any("not attributed to UrjaSetu" in c for c in s["caveats"])
    assert any("Paired programme-associated exposure" in c for c in s["caveats"])
    f = sm.flat(s)
    assert f["outage_shortened_viol_events"] == ck["viol_events_outage_shortened"]
    assert f["s01_outage_superseded_violations"] == s["s01_event_end"]["outage_superseded_violations"]


def test_overrun_cut_short_by_an_outage_is_classified_as_outage_shortened() -> None:
    forget = dict(fleet={"mechanism_mix": {"EP1": 1.0, "EP2": 0.0, "EP3": 0.0, "EP4": 0.0}},
                  devices={"ep1_compliance": 1.0, "ep1_forget_reconnect": 1.0},
                  grid={"exogenous_outage_rate_per_dt_day": 0.0})
    r = run_all(small_cfg(**forget))
    w = next(w for w in r["pd"].urja.forget_windows if w["t_start"] % 96 <= 88)
    k = int(r["pair"].world.pop.dt[w["h"]])
    r2 = run_all(small_cfg(**forget, faults={"forced_outages": [(k, w["t_start"] // 96, w["t_start"] % 96 + 2, 4)]}))
    ended = [x for x in r2["pd"].urja.forget_windows if x["ended_by"] == "outage"]
    assert ended
    ck = r2["s"]["s01_s02_event_checkpoints"]
    assert ck["overrun_ended_by_outage_events"] == len(ended)
    assert sm.flat(r2["s"])["s02_windows_ended_by_outage"] == len(ended)


# =============================================================================== zero counts and finiteness

def test_zero_numerator_suppresses_the_degenerate_bootstrap_ci() -> None:
    rows = [{f"s09_{m}_{c}_viol_events": 0.0, f"s09_{m}_{c}_acted": 0.0} for m in ("EP1", "EP2", "EP3", "EP4")
            for c in ("LA", "LFP")]
    row = {k: v for d in rows for k, v in d.items()}
    seeds = [{**row, "s09_EP1_LA_acted": 50.0, "s09_EP2_LA_acted": 40.0, "s09_EP2_LA_viol_events": float(i % 2)}
             for i in range(6)]
    out = sm.across_seeds(seeds)["strata"]
    z = out["EP1_LA"]
    assert z["per_1000_ci95_seed_bootstrap"] is None and "zero" in z["ci95_note"]
    assert z["zero_count_upper95_per_1000"]["cluster_conservative"] == pytest.approx(1000 * 3 / 6)
    nz = out["EP2_LA"]
    assert nz["per_1000_ci95_seed_bootstrap"] is not None and nz["ci95_note"] is None
    empty = out["EP3_LA"]
    assert empty["per_1000_point"] is None and "zero_count_upper95_per_1000" not in empty


def test_standardised_rate_with_an_empty_weighted_stratum_is_none(superseded_run: dict[str, Any]) -> None:
    s = superseded_run["s"]
    out = sm.compare_rates(s, s, "standardised", {"EP1_LA": 0.5, "EP4_LFP": 0.5})
    assert out["a"] is None and out["b"] is None  # EP4 has no acted events in this EP-1-only scenario


def test_published_metrics_are_finite_and_strict_json(superseded_run: dict[str, Any]) -> None:
    flat = {**mt.flat(superseded_run["m"]), **sm.flat(superseded_run["s"])}
    assert all(math.isfinite(v) for v in flat.values())
    json.dumps(superseded_run["s"], allow_nan=False, default=str)
    json.dumps(superseded_run["m"], allow_nan=False, default=str)


# =============================================================================== M-E09 clarified window (known answers)

def test_post_event_window_starts_at_the_block_after_the_last_event_block() -> None:
    T = 3 * BLOCKS_PER_DAY
    ev = np.zeros((T, 2), dtype=bool)
    ev[70:76, 0] = True                         # day 0, DT0: last event block 75 -> window [76, 92)
    ev[30:33, 0] = True                         # an EARLIER run the same day gets no window of its own
    ev[96 + 94:96 + 96, 1] = True               # day 1, DT1: last block 191 -> window [192, 208) crosses midnight
    ev[2 * 96 + 90, 0] = True                   # day 2, DT0: last block 282 -> window [283, 288) truncated at T
    assert mt.post_event_windows(ev, K=16) == [(0, 76, 92), (1, 192, 208), (0, 283, 288)]
    for k, e, stop in mt.post_event_windows(ev, K=16):
        assert not ev[e:stop, k].any()            # the window never contains an event block of that DT
        assert ev[e - 1, k]                       # and starts IMMEDIATELY after the last one


# =============================================================================== heuristic labels (known answers)

def test_heuristic_labels_known_answers() -> None:
    T, H = 300, 1
    labels = np.zeros((T, H), dtype=np.uint8)
    labels[10, 0] = mt.L_EVENT | mt.L_OVERRUN                 # both set -> EVENT_ACTIVE (priority)
    labels[20, 0] = mt.L_OVERRUN | mt.L_RESTORE_RAMP           # -> OVERRUN
    labels[30, 0] = mt.L_HOLD | mt.L_DEFERRED                  # -> HOLD
    labels[40, 0] = mt.L_POST_RAMP                             # -> POST_EVENT_RAMP
    labels[50, 0] = mt.L_MAINS_ABSENT                          # action at 40 is 10 blocks ago -> AFTER_PROGRAMME_ACTION
    labels[250, 0] = mt.L_MAINS_ABSENT                         # last action 210 blocks ago -> UNCLASSIFIED (lookback 96)
    mask = np.zeros((T, H), dtype=bool)
    for t in (10, 20, 30, 40, 50, 250, 260):
        mask[t, 0] = True
    masks = mt.heuristic_label_masks(labels, mask, 96)
    expect = {10: "EVENT_ACTIVE", 20: "OVERRUN", 30: "HOLD", 40: "POST_EVENT_RAMP",
              50: "MAINS_ABSENT_AFTER_PROGRAMME_ACTION", 250: "UNCLASSIFIED_OR_DIVERGENCE",
              260: "UNCLASSIFIED_OR_DIVERGENCE"}
    for t, name in expect.items():
        assert masks[name][t, 0], (t, name)
        assert sum(int(m[t, 0]) for m in masks.values()) == 1
    assert mt.heuristic_label_masks(labels, mask, 300)["MAINS_ABSENT_AFTER_PROGRAMME_ACTION"][250, 0]  # lookback matters
