"""di-5.0.1 tests: the point-in-time Track P path (05 Part C, erratum E3; P5-16) and the Track S x Track P decision
table (05 Part C, A15b; P5-17). Every series and file here is SYNTHETIC, written in the ESMI layout. No ESMI file is
read."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from urjasetu.di import esmi as esmi_mod
from urjasetu.di import evaluate as evaluate_mod
from urjasetu.di import interpret as I
from urjasetu.di import minutes as minutes_mod
from urjasetu.di import pit
from urjasetu.di.config import EV_START, MIN_PER_DAY
from urjasetu.di.evaluate import SYN_SPLIT, evaluate_dataset
from urjasetu.di.experiment import code_fingerprint5, esmi_dataset
from urjasetu.di.features import Dataset, build_panel, dataset_from_world, week_frame
from urjasetu.di.minutes import DAILY_FIELDS, DAILY_FLOAT, QC_DUPLICATE, QC_FLATLINE, daily_from_minutes
from urjasetu.di.synth import build_world, esmi_rows, esmi_text, fixture_minutes, locations_text, rng_for

DAY = MIN_PER_DAY
REPO = Path(__file__).resolve().parents[1]
FIRST = int(np.datetime64("2016-01-04", "D").astype(np.int64))       # a Monday
N_DAYS, WEEK = 126, 16                                                 # as_of day 112 (Monday); D = 110 (Saturday)
D = 7 * WEEK - 2
LOC = [{"Location name": "Pune - A", "District": "Pune", "State": "Maharashtra", "Category": "Mega city",
        "Connection type": "Domestic"}]


def smooth(n_days: int = 3, v: float = 230.0) -> np.ndarray:
    """Readings that never repeat a value on consecutive minutes (no flatline, no crossing pair)."""
    return v + (np.arange(n_days * DAY) % 7).astype(float)


def row(t: dict[str, np.ndarray], d: int) -> dict[str, float]:
    return {f: float(t[f][d]) for f in DAILY_FIELDS}


def rows_equal(a: dict[str, np.ndarray], b: dict[str, np.ndarray], d: int) -> bool:
    return all(np.array_equal(np.asarray(a[f][d]), np.asarray(b[f][d]), equal_nan=True) for f in DAILY_FIELDS)


def write_files(tmp: Path, minutes: np.ndarray, extra_rows: list[str] | None = None) -> Path:
    tmp.mkdir(parents=True, exist_ok=True)
    rows = esmi_rows("Pune - A", FIRST, minutes) + (extra_rows or [])
    (tmp / "d.csv").write_text(esmi_text(rows))
    (tmp / "loc.csv").write_text(locations_text(LOC))
    return tmp


def scenario(case: str, future: str) -> np.ndarray:
    """The P5-16 reproduction: only minutes after the end of D differ between the two futures."""
    v = fixture_minutes(rng_for("p5-16", case), N_DAYS, [])
    if case == "sustained":            # no supply from D 23:50; it lasts 10 minutes or 30 minutes in all
        v[D * DAY + 1430: (D + 1) * DAY] = 0.0
        if future == "continues":
            v[(D + 1) * DAY: (D + 1) * DAY + 20] = 0.0
    elif case == "flatline":           # a stuck 233 V reading from D 16:00; 8 hours or 12 hours in all
        v[D * DAY + 960: (D + 1) * DAY] = 233.0
        if future == "continues":
            v[(D + 1) * DAY: (D + 1) * DAY + 240] = 233.0
    return v


def frames_equal(a: dict, b: dict) -> bool:
    same = all(np.array_equal(a["X"][k], b["X"][k], equal_nan=True) for k in a["X"])
    same &= all(np.array_equal(a["codes"][k], b["codes"][k]) for k in a["codes"])
    return bool(same and np.array_equal(a["E"], b["E"]) and np.array_equal(a["Q"], b["Q"]) and a["K"] == b["K"])


def panel_inputs_equal(a, b) -> bool:  # type: ignore[no-untyped-def]
    same = all(np.array_equal(a.X[k], b.X[k], equal_nan=True) for k in a.X)
    same &= all(np.array_equal(a.codes[k], b.codes[k]) for k in a.codes)
    return bool(same and np.array_equal(a.E, b.E) and np.array_equal(a.Q, b.Q) and np.array_equal(a.K, b.K)
                and np.array_equal(a.D, b.D) and np.array_equal(a.as_of, b.as_of))


def panel_labels_equal(a, b) -> bool:  # type: ignore[no-untyped-def]
    return all(np.array_equal(getattr(a, k), getattr(b, k), equal_nan=True)
               for k in ("y", "y_all", "severe", "lead_h"))


# ------------------------------------------------------------------------------------------ P5-16, the defect

@pytest.mark.parametrize("case", ["sustained", "flatline"])
def test_frozen_di50_path_still_leaks_and_is_preserved(tmp_path: Path, case: str) -> None:
    """The defect, reproduced on SYNTHETIC files: the frozen path's inputs at as_of depend on minutes after D. The
    frozen code is kept unchanged (it reproduces the published Track S holdout); Track P must not use it."""
    fr = []
    for fut in ("continues", "stops"):
        ds, _ = esmi_dataset(write_files(tmp_path / fut, scenario(case, fut)))
        fr.append(week_frame(ds, WEEK - (FIRST - ds.day0) // 7))
    assert not frames_equal(*fr)


@pytest.mark.parametrize("case", ["sustained", "flatline"])
def test_pit_path_inputs_ignore_minutes_after_d(tmp_path: Path, case: str) -> None:
    out = []
    for fut in ("continues", "stops"):
        ds, cut, _ = pit.esmi_dataset_pit(write_files(tmp_path / fut, scenario(case, fut)))
        w = WEEK - (FIRST - ds.day0) // 7
        out.append((ds, cut, w))
    (da, ca, w), (db, cb, _) = out
    assert panel_inputs_equal(pit.build_panel_pit(da, ca, [w]), pit.build_panel_pit(db, cb, [w]))
    assert not panel_inputs_equal(build_panel(da, [w]), build_panel(db, [w]))       # the frozen panel leaks
    # The full tables differ at day D, so the next week's inputs (when D + 1 is available) may differ: as they should.
    assert not all(rows_equal(da.daily, db.daily, d) for d in range(da.n_days))


def test_sustained_run_crossing_the_cut_is_one_event_not_two() -> None:
    """A run from D 23:50 to D+1 00:09 (20 minutes): at the cut it is a brief run of 10 observed minutes, credited
    to D; with D+1 available it is one sustained run, still credited to D. D+1 never gets a second event."""
    v = smooth(3)
    v[DAY + 1430: 2 * DAY + 10] = 0.0
    full, cut = pit.cut_daily_from_minutes(v)
    assert (full["n_sust"][1], full["n_brief"][1]) == (1, 0)
    assert (cut["n_sust"][1], cut["n_brief"][1]) == (0, 1)
    assert full["n_sust"][2] == full["n_brief"][2] == cut["n_sust"][2] == cut["n_brief"][2] == 0
    assert full["known_min"][1] == cut["known_min"][1] == DAY          # daily aggregation: unchanged by the cut


# ------------------------------------------------------------------------------------------ boundary cases

@pytest.mark.parametrize("start,length,full_kind,cut_kind", [
    (1420, 19, "sust", "sust"),   # before midnight: 23:40-23:58, then supply
    (1424, 16, "sust", "sust"),   # ends exactly at midnight (last minute 23:59): 16 minutes, sustained
    (1425, 15, "brief", "brief"),  # ends exactly at midnight, 15 minutes: brief
    (1425, 16, "sust", "brief"),  # crosses midnight by 1 minute: 15 observed minutes at the cut
    (1430, 30, "sust", "brief"),  # crosses midnight: 10 observed minutes at the cut
    (1424, 30, "sust", "sust"),   # crosses midnight but already 16 minutes before it: sustained either way
    (1439, 1, "dropout", "dropout"),  # a one-minute dropout at 23:59
    (1439, 5, "brief", "dropout"),    # starts at 23:59 and crosses: one observed minute at the cut
])
def test_boundary_runs(start: int, length: int, full_kind: str, cut_kind: str) -> None:
    v = smooth(3)
    v[DAY + start: DAY + start + length] = 0.0
    full, cut = pit.cut_daily_from_minutes(v)

    def kind(t: dict[str, np.ndarray]) -> str:
        return "sust" if t["n_sust"][1] else "brief" if t["n_brief"][1] else "dropout"
    assert (kind(full), kind(cut)) == (full_kind, cut_kind)
    assert rows_equal(cut, pit.daily_as_of_reference(v, 1), 1)


def test_run_starting_just_after_midnight_belongs_to_the_next_day() -> None:
    v = smooth(3)
    v[2 * DAY: 2 * DAY + 30] = 0.0                        # D+1 00:00-00:29
    full, cut = pit.cut_daily_from_minutes(v)
    assert full["n_sust"][1] == cut["n_sust"][1] == 0 and full["n_sust"][2] == 1
    assert all(rows_equal(full, cut, d) for d in range(3))


def test_half_open_day_boundary_minute_00_00_is_the_next_day() -> None:
    """Day d is [d 00:00, d+1 00:00): changing minute 00:00 of d+1 never changes day d's cut row, and changing minute
    23:59 of d can."""
    base = smooth(3)
    base[DAY + 1425: DAY + 1440] = 0.0                    # 15 minutes up to 23:59 of day 1
    a, b = base.copy(), base.copy()
    b[2 * DAY] = 0.0                                      # 00:00 of day 2 joins the run
    assert rows_equal(pit.cut_daily_from_minutes(a)[1], pit.cut_daily_from_minutes(b)[1], 1)
    assert not rows_equal(pit.cut_daily_from_minutes(a)[0], pit.cut_daily_from_minutes(b)[0], 1)   # frozen: leaks
    c = base.copy()
    c[DAY + 1424] = 0.0                                   # 23:44 joins: 16 minutes inside day 1
    assert pit.cut_daily_from_minutes(c)[1]["n_sust"][1] == 1


def test_missing_minute_at_midnight_ends_the_run() -> None:
    v = smooth(3)
    v[DAY + 1430: 2 * DAY + 20] = 0.0
    v[DAY + 1439] = np.nan                               # 23:59 unknown: the run ends at 23:58 (A3)
    full, cut = pit.cut_daily_from_minutes(v)
    assert 1 not in pit.crossing_days(v)
    assert rows_equal(full, cut, 1) and full["n_brief"][1] == 1


def test_flatline_crossing_the_cut() -> None:
    v = smooth(3)
    v[DAY + 960: 2 * DAY + 240] = 233.0                   # 8 hours in day 1, then 4 more hours
    full, cut = pit.cut_daily_from_minutes(v)
    assert full["qc"][1] & QC_FLATLINE and not cut["qc"][1] & QC_FLATLINE
    v2 = smooth(3)
    v2[DAY + 600: 2 * DAY + 60] = 233.0                   # 14 hours in day 1: FLATLINE either way
    full2, cut2 = pit.cut_daily_from_minutes(v2)
    assert full2["qc"][1] & QC_FLATLINE and cut2["qc"][1] & QC_FLATLINE


def test_evening_fields_unchanged_by_the_cut() -> None:
    """Daily aggregation is tested apart from event detection: evening fields and minute counts never move."""
    v = smooth(3)
    v[DAY + EV_START + 30: DAY + EV_START + 60] = 0.0     # an evening interruption on day 1
    v[DAY + 1430: 2 * DAY + 30] = 0.0                     # and a run crossing midnight
    full, cut = pit.cut_daily_from_minutes(v)
    for f in ("known_min", "ev_known_min", "n_ev_sust", "ev_sust_min", "first_ev_start", "ev_sup_min",
              "ev_low_min", "ev_mean_v"):
        assert np.array_equal(full[f], cut[f], equal_nan=True), f
    assert full["n_sust"][1] == 2 and cut["n_sust"][1] == 1 and cut["n_brief"][1] == 1


def test_cut_table_equals_the_truncated_series_reference() -> None:
    """Brute force: for random series with many midnight-crossing runs, flatlines and gaps, every cut row d equals
    the frozen A3 row of the series truncated at the end of d."""
    rng = rng_for("test", "pit-reference")
    for trial in range(6):
        nd = 8
        v = np.rint(rng.normal(230, 4, nd * DAY))
        for d in range(1, nd):
            e = d * DAY
            kind = rng.integers(0, 5)
            if kind == 0:
                v[e - int(rng.integers(1, 40)): e + int(rng.integers(1, 40))] = 0.0
            elif kind == 1:
                v[e - int(rng.integers(100, 900)): e + int(rng.integers(1, 700))] = 231.0
            elif kind == 2:
                v[e - int(rng.integers(1, 5)): e + int(rng.integers(1, 5))] = np.nan
            elif kind == 3:
                v[e - int(rng.integers(1, 30)): e] = 0.0
        if trial % 2:
            v[DAY: 3 * DAY + 100] = 0.0                    # a run longer than two days
        else:
            v[4 * DAY + 50: 6 * DAY + 900] = 229.0         # a flatline longer than two days
        full, cut = pit.cut_daily_from_minutes(v)
        assert all(rows_equal(full, daily_from_minutes(v), d) for d in range(nd))
        for d in range(nd):
            assert rows_equal(cut, pit.daily_as_of_reference(v, d), d), (trial, d)


# ------------------------------------------------------------------------------------------ ESMI files

def test_reader_flags_and_out_of_order_rows_are_kept_in_the_cut_table(tmp_path: Path) -> None:
    """DUPLICATE and CONFLICT are hour-slot flags and stay in the cut table. A row written late in the file (a
    'delayed' record) is placed by its event time: ESMI carries no arrival time, so availability is modelled (A2)."""
    v = fixture_minutes(rng_for("test", "reader"), 3, [])
    rows = esmi_rows("Pune - A", FIRST, v)
    dup = rows[30]
    late = rows.pop(40)
    (tmp_path / "d.csv").write_text(esmi_text([*rows, dup, late]))
    full, cut = pit.read_data_file_pit(tmp_path / "d.csv")
    ref = esmi_mod.read_data_file(tmp_path / "d.csv")
    k = "pune - a" if "pune - a" in full.daily else next(iter(full.daily))
    assert all(np.array_equal(full.daily[k][f], ref.daily[k][f], equal_nan=True) for f in DAILY_FIELDS)
    assert full.daily[k]["qc"][1] & QC_DUPLICATE and cut.daily[k]["qc"][1] & QC_DUPLICATE
    assert full.first_day == cut.first_day


def test_pit_dataset_equals_frozen_dataset(tmp_path: Path) -> None:
    """The dataset and report of the PIT builder are exactly the frozen builder's; with no run crossing midnight the
    cut table is the frozen table."""
    v = smooth(N_DAYS)
    v[5 * DAY + 100: 5 * DAY + 140] = 0.0
    src = write_files(tmp_path, v)
    ds0, rep0 = esmi_dataset(src)
    ds1, cut, rep1 = pit.esmi_dataset_pit(src)
    assert json.dumps(rep0, sort_keys=True, default=str) == json.dumps(rep1, sort_keys=True, default=str)
    assert ds0.keys == ds1.keys and ds0.day0 == ds1.day0
    for f in DAILY_FIELDS:
        assert np.array_equal(ds0.daily[f], ds1.daily[f], equal_nan=True)
        assert np.array_equal(ds0.daily[f], cut[f], equal_nan=True)
    assert pit.cut_differences(ds1, cut)["location_days"] == 0
    assert esmi_mod.daily_from_minutes is minutes_mod.daily_from_minutes          # restored


def test_substitution_is_restored_after_an_error(tmp_path: Path) -> None:
    (tmp_path / "d.csv").write_text("not,an,esmi,file\n")
    (tmp_path / "loc.csv").write_text(locations_text(LOC))
    with pytest.raises(ValueError):
        pit.esmi_dataset_pit(tmp_path)
    assert esmi_mod.read_data_file is pit._FROZEN_READ and esmi_mod.merge_files is pit._FROZEN_MERGE
    assert evaluate_mod.build_panel is pit._FROZEN_BUILD_PANEL


# ------------------------------------------------------------------------------------------ the as_of view

@pytest.fixture(scope="module")
def world() -> Dataset:
    return dataset_from_world(build_world(12, "I", n_loc=40))


def test_as_of_view_l1_and_l3_boundaries(world: Dataset) -> None:
    for lat in (1, 3):
        ds = Dataset(**{**world.__dict__, "base_latency": lat, "latency": np.full_like(world.latency, lat)})
        view = pit.as_of_view(ds, ds.daily, 70)
        assert view.n_days == 7 * 70 - 1 - lat + 1                    # days 0 .. D, D = as_of day - 1 - L
        assert frames_equal(week_frame(view, 70), week_frame(ds, 70))


def test_as_of_view_refuses_variable_latency(world: Dataset) -> None:
    with pytest.raises(ValueError, match="constant latency"):
        pit.as_of_view(world, world.daily, 70)


def test_future_perturbation_daily_level_pit(world: Dataset) -> None:
    """Changing every daily row after D, and day D's full row, changes no decision input of the PIT panel. (The
    minute-level perturbation is test_pit_path_inputs_ignore_minutes_after_d, on ESMI-layout files.)"""
    ds = Dataset(**{**world.__dict__, "latency": np.full_like(world.latency, world.base_latency)})
    w = 70
    p0 = pit.build_panel_pit(ds, ds.daily, [w])
    D = int(p0.D[0])
    rng = rng_for("test", "pit-perturb")
    pert = {f: a.copy() for f, a in ds.daily.items()}
    for a in pert.values():
        noise = rng.integers(0, 50, a[:, D:].shape)
        a[:, D:] = noise if a.dtype.kind == "i" else noise.astype(float)
    ds2 = Dataset(**{**ds.__dict__, "daily": pert})
    p1 = pit.build_panel_pit(ds2, ds.daily, [w])                       # the cut row for D is the original row
    assert panel_inputs_equal(p0, p1)


def test_pit_panel_equals_frozen_panel_when_nothing_crosses(world: Dataset) -> None:
    """Track S builds its daily table directly; with cut = full the PIT panel is the frozen panel, inputs and labels."""
    ds = Dataset(**{**world.__dict__, "latency": np.full_like(world.latency, world.base_latency)})
    weeks = [40, 41, 70, 103]
    a, b = build_panel(ds, weeks), pit.build_panel_pit(ds, ds.daily, weeks)
    assert panel_inputs_equal(a, b) and panel_labels_equal(a, b)


def test_pit_evaluation_equals_frozen_evaluation_when_nothing_crosses(world: Dataset) -> None:
    ds = Dataset(**{**world.__dict__, "latency": np.full_like(world.latency, world.base_latency)})
    a = evaluate_dataset(ds, SYN_SPLIT)
    b = pit.evaluate_dataset_pit(ds, ds.daily, SYN_SPLIT)
    b.pop("pit")
    assert json.dumps(a, sort_keys=True, default=float) == json.dumps(b, sort_keys=True, default=float)
    assert evaluate_mod.build_panel is pit._FROZEN_BUILD_PANEL


# ------------------------------------------------------------------------------------------ fingerprints

def test_frozen_di50_fingerprint_and_track_s_results_unchanged() -> None:
    assert code_fingerprint5() == "76b5d949c83a8e03"
    from urjasetu.di.cli import registered_fingerprint
    assert registered_fingerprint() == "76b5d949c83a8e03"
    summary = REPO / "docs" / "phase5" / "results" / "di_holdout_summary.json"
    assert hashlib.sha256(summary.read_bytes()).hexdigest() == HOLDOUT_SUMMARY_SHA256


HOLDOUT_SUMMARY_SHA256 = "bbe511aa3cb02aa6f9df9e2bcf67519c5389f89a334911352dd08e47f420a182"


def test_di501_fingerprint_registered() -> None:
    from urjasetu.di.cli import registered_fingerprint_501
    assert registered_fingerprint_501() == pit.code_fingerprint501()


# ------------------------------------------------------------------------------------------ P5-17 decision table

def test_decision_table_is_total_and_codes_are_unique() -> None:
    combos = I.all_combinations()
    assert len(combos) == len(I.TrackS) * (len(I.TrackP) - 1 + 27)
    codes = set()
    for s, p, a, b, c in combos:
        o = I.decide(s, p, a, b, c)
        assert o.code and o.meaning and o.next_step and o.product in (I.EVENT_HISTORY_WORKBENCH,
                                                                    I.VOLTAGE_SHADOW_TRIAL, I.VOLTAGE_REPLICATION, I.HOLD)
        codes.add(o.code)
        if p is I.TrackP.RUN_COMPLETE and s not in I.BLOCKING_S:
            assert o.track_p_verdict == I.a14_verdict(a, b, c)
        else:
            assert o.track_p_verdict == "No claim" and o.allowed_claim is None
        if o.allowed_claim is not None:
            assert o.track_p_verdict.startswith("Supported") and o.allowed_claim.startswith(I.PASS_CLAIM)
        if s in I.BLOCKING_S:
            assert o.product == I.HOLD
        if o.product == I.VOLTAGE_SHADOW_TRIAL:
            assert s is I.TrackS.HOLDS and o.track_p_verdict.startswith("Supported")
        if o.product == I.VOLTAGE_REPLICATION:
            assert s is I.TrackS.NOT_SHOWN_S2_PASS and o.track_p_verdict.startswith("Supported")
        if s is I.TrackS.NOT_SHOWN_S2_INCONCLUSIVE:
            assert o.allowed_claim is None
    assert len(codes) == len(combos)


def test_invalid_combinations_raise() -> None:
    with pytest.raises(ValueError):
        I.decide(I.TrackS.HOLDS, I.TrackP.RUN_COMPLETE, "PASS", None, "PASS")
    with pytest.raises(ValueError):
        I.decide(I.TrackS.HOLDS, I.TrackP.NOT_OBTAINED, "PASS", "PASS", "PASS")
    with pytest.raises(ValueError):
        I.decide("NOPE", I.TrackP.NOT_OBTAINED)  # type: ignore[arg-type]


def test_the_case_a15_missed_not_shown_with_s2_pass() -> None:
    s = I.TrackS.NOT_SHOWN_S2_PASS
    sup = I.decide(s, I.TrackP.RUN_COMPLETE, "PASS", "PASS", "INCONCLUSIVE")
    assert sup.track_p_verdict == "Supported at the monitored locations" and sup.product == I.VOLTAGE_REPLICATION
    assert "rests on the real data" in sup.meaning and "Replicate" in sup.next_step
    no = I.decide(s, I.TrackP.RUN_COMPLETE, "FAIL", "PASS", "PASS")
    assert no.track_p_verdict == "Not supported" and no.product == I.EVENT_HISTORY_WORKBENCH
    assert "does not prove that no voltage signal exists" in no.meaning
    inc = I.decide(s, I.TrackP.RUN_COMPLETE, "INCONCLUSIVE", "PASS", "PASS")
    assert inc.track_p_verdict == "Not shown" and inc.allowed_claim is None
    rank = I.decide(s, I.TrackP.RUN_COMPLETE, "PASS", "FAIL", "PASS")
    assert rank.track_p_verdict == "Not shown" and "calibrated" in rank.meaning
    sev = I.decide(s, I.TrackP.RUN_COMPLETE, "PASS", "PASS", "FAIL")
    assert sev.track_p_verdict == "Not shown" and "severe" in sev.meaning
    for p in I.PRE_RUN:
        o = I.decide(s, p)
        assert o.track_p_verdict == "No claim" and o.allowed_claim is None


def test_published_track_s_holdout_is_not_shown_with_s2_pass() -> None:
    gate = json.loads((REPO / "docs/phase5/results/di_holdout_summary.json").read_text())["gate"]
    assert I.track_s_state(gate) is I.TrackS.NOT_SHOWN_S2_PASS
    cav = I.track_s_caveats(gate)
    assert len(cav) == 3 and cav[0].startswith("S-1") and cav[1].startswith("S-3") and cav[2].startswith("S-5")


def test_track_s_state_rules() -> None:
    def gate(**v: str) -> dict:
        g = {k: {"verdict": "PASS"} for k in ("S-1", "S-2a", "S-2b", "S-3a", "S-3b", "S-4", "S-5", "S-6")}
        for k, x in v.items():
            g[k.replace("_", "-")] = {"verdict": x}
        return {"gates": g}
    assert I.track_s_state(None) is I.TrackS.NOT_RUN
    partial = gate()
    del partial["gates"]["S-2b"]
    assert I.track_s_state(partial) is I.TrackS.NOT_RUN               # a missing gate is no holdout (finding 5)
    assert I.track_s_state(gate()) is I.TrackS.HOLDS
    assert I.track_s_state(gate(S_2a="FAIL")) is I.TrackS.S2_FAIL
    assert I.track_s_state(gate(S_2b="FAIL", S_6="FAIL")) is I.TrackS.S2_FAIL
    assert I.track_s_state(gate(S_6="FAIL")) is I.TrackS.INTEGRITY_FAIL
    assert I.track_s_state(gate(S_1="INCONCLUSIVE")) is I.TrackS.NOT_SHOWN_S2_PASS
    assert I.track_s_state(gate(S_2a="INCONCLUSIVE")) is I.TrackS.NOT_SHOWN_S2_INCONCLUSIVE
    g = gate(S_5="FAIL")
    assert I.track_s_state(g) is I.TrackS.LEAKAGE_FLAG                 # no null comparison: treated as a flag
    g["gates"]["S-5"]["descriptive_gate_minus_null"] = {"lo": 0.001}
    assert I.track_s_state(g) is I.TrackS.LEAKAGE_FLAG
    g["gates"]["S-5"]["descriptive_gate_minus_null"] = {"lo": -0.01}
    assert I.track_s_state(g) is I.TrackS.NOT_SHOWN_S2_PASS


def _q(**over: int) -> dict:
    q = {"named_rows": 100_000, "bad_time_rows": 0, "conflict_hours": 0, "location_days_with_data": 10_000,
         "flagged_location_days": 0, "locations": 100, "located": 100, "locations_with_dev_sustained": 80,
         "locations_with_dev_days": 90,
         "locations_covering_holdout": 60}
    q.update(over)
    return q


@pytest.mark.parametrize("over,state", [
    ({}, None),
    ({"bad_time_rows": 1001}, I.TrackP.INVALID_TIME),
    ({"conflict_hours": 1001}, I.TrackP.INVALID_TIME),
    ({"locations_with_dev_sustained": 22}, I.TrackP.EVENTS_UNIDENTIFIABLE),
    ({"locations_with_dev_sustained": 23}, None),                         # 25% of the 90 with development days
    ({"flagged_location_days": 1001}, I.TrackP.QUALITY_FAILED),
    ({"locations_covering_holdout": 49}, I.TrackP.INSUFFICIENT_COVERAGE),
    ({"located": 89}, I.TrackP.GEOGRAPHY_UNRESOLVED),
    ({"bad_time_rows": 5000, "located": 10}, I.TrackP.INVALID_TIME),      # first failing check wins
])
def test_quality_gate(over: dict, state: I.TrackP | None) -> None:
    g = I.quality_gate(_q(**over))
    assert g["state"] == state and g["ok"] == (state is None)


def test_track_p_state_rules() -> None:
    ok_audit = {"identity": {"ok": True}, "dataset_version": "2.0", "quality_gate": I.quality_gate(_q())}
    assert I.track_p_state() is I.TrackP.NOT_OBTAINED
    assert I.track_p_state(access_failed=True) is I.TrackP.ACCESS_FAILED
    assert I.track_p_state({"identity": {"ok": False}, "dataset_version": "2.0"}) is I.TrackP.IDENTITY_MISMATCH
    assert I.track_p_state({**ok_audit, "dataset_version": "1.0"}) is I.TrackP.IDENTITY_MISMATCH
    assert I.track_p_state({**ok_audit, "schema_error": "x"}) is I.TrackP.SCHEMA_MISMATCH
    assert I.track_p_state({**ok_audit, "iex": {"ok": False}}) is I.TrackP.IDENTITY_MISMATCH
    assert I.track_p_state(ok_audit) is I.TrackP.AUDITED
    bad = {**ok_audit, "quality_gate": I.quality_gate(_q(located=0))}
    assert I.track_p_state(bad) is I.TrackP.GEOGRAPHY_UNRESOLVED
    assert I.track_p_state(ok_audit, {"usable": False}) is I.TrackP.RUN_UNUSABLE
    assert I.track_p_state(ok_audit, {"usable": True}, {"integrity": {"a": 0}}) is I.TrackP.RUN_COMPLETE
    assert I.track_p_state(ok_audit, {"usable": True}, {"integrity": {"a": 1}}) is I.TrackP.RUN_INTEGRITY_FAILED


def test_audit_counts_ignore_the_out_of_window_file(tmp_path: Path) -> None:
    """The July-December 2019 file is left out by date (A3) and has a corrupted Hour column: its bad hours must not
    count towards Q-T. SYNTHETIC files."""
    v = smooth(N_DAYS)
    src = write_files(tmp_path, v)
    late = int(np.datetime64("2019-07-01", "D").astype(np.int64))
    rows = esmi_rows("Pune - A", late, smooth(2))
    rows = [r.replace(",5,", ",99,", 1) if i % 2 else r for i, r in enumerate(rows)]   # corrupt half the hours
    (src / "late.csv").write_text(esmi_text(rows))
    ds, _cut, rep = pit.esmi_dataset_pit(src)
    q = pit.audit_counts(ds, rep)
    assert q["files_in_window"] == 1 and q["files_out_of_window"] == ["late.csv"]
    assert q["bad_time_rows"] == 0 and sum(f["bad_hour"] for f in rep["files"]) > 0


def test_claim_scope() -> None:
    assert I.claim_scope("ESMI monitored locations, 2018-2019") == "ALLOWED"
    for t in ("MSEDCL", "Maharashtra", "a distribution transformer", "a feeder", "ESMI 2020", "today's grid"):
        assert I.claim_scope(t) == "NOT_COMPARABLE"


def test_registered_decision_table_file_matches_code() -> None:
    path = REPO / "docs" / "phase5" / "results" / "p5_17_decision_table.json"
    assert json.loads(path.read_text()) == json.loads(I.table_json())


def test_daily_float_fields_listed() -> None:
    assert set(DAILY_FLOAT) <= set(DAILY_FIELDS)


@pytest.mark.slow
def test_track_p_cli_end_to_end_in_a_sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                             capsys: pytest.CaptureFixture[str]) -> None:
    """esmi-audit, then esmi-confirm once, on SYNTHETIC files in the ESMI layout, in a sandbox: the runs root, the
    file identity, the git state and Q-C are patched; nothing is written to runs/. Proves the run-once path works
    before any real file exists. The sandbox outputs carry the REAL PUBLIC DATA label only because the command sets
    it; they are synthetic and live in tmp_path only."""
    from urjasetu.di import cli as dicli
    from urjasetu.lab import provenance, safe_io

    src = tmp_path / "src"
    src.mkdir()
    first = int(np.datetime64("2015-01-05", "D").astype(np.int64))
    nd = int(np.datetime64("2019-06-30", "D").astype(np.int64)) - first + 1
    rng = rng_for("test", "cli-e2e")
    rows, locs = [], []
    for i in range(4):
        ev = [(d * DAY + 1080 + int(rng.integers(0, 200)), int(rng.integers(16, 90))) for d in range(nd)
              if rng.random() < 0.08]
        ev += [(d * DAY + 1425 + int(rng.integers(0, 14)), int(rng.integers(5, 40))) for d in range(nd)
               if rng.random() < 0.03]
        rows += esmi_rows(f"Town {i}", first, fixture_minutes(rng, nd, ev))
        locs.append({**LOC[0], "Location name": f"Town {i}"})
    (src / "data.csv").write_text(esmi_text(rows))
    (src / "loc.csv").write_text(locations_text(locs))
    runs = tmp_path / "runs"
    real_identity = esmi_mod.identity
    monkeypatch.setattr(safe_io, "DEFAULT_RUNS_ROOT", runs)
    monkeypatch.setattr(dicli, "RUNS_ROOT", runs)
    monkeypatch.setattr(dicli, "PUBLISHED_TRACK_P", tmp_path / "none.json")
    monkeypatch.setattr(esmi_mod, "identity", lambda p: {**real_identity(p), "ok": True})
    monkeypatch.setattr(I, "Q_C_MIN_LOCATIONS", 3)
    monkeypatch.setattr(dicli, "registered_fingerprint_501", pit.code_fingerprint501)
    monkeypatch.setattr(provenance, "git_record", lambda: {"git_dirty": False, "commit": "sandbox"})
    assert dicli.main(["esmi-confirm", "--src", str(src), "--confirm-track-p"]) == 2       # no audit yet
    assert "esmi-audit first" in capsys.readouterr().err
    assert dicli.main(["esmi-audit", "--src", str(src), "--dataset-version", "2.0"]) == 0
    audit = json.loads(next(runs.glob("di-esmi-audit/*/audit.json")).read_text())
    assert audit["track_p_state"] == "AUDITED" and audit["quality"]["cut_table_differences"]["n_brief"] > 0
    capsys.readouterr()
    assert dicli.main(["esmi-confirm", "--src", str(src), "--confirm-track-p"]) == 0
    run_dir = next(runs.glob("di-track-p/*"))
    interp = json.loads((run_dir / "interpretation.json").read_text())
    assert interp["track_s_state"] == "NOT_SHOWN_S2_PASS" and interp["code"].startswith("NOT_SHOWN_S2_PASS__")
    assert json.loads(dicli.publish(str(run_dir), "track-p"))["interpretation"]["code"] == interp["code"]
    assert dicli.main(["esmi-confirm", "--src", str(src), "--confirm-track-p"]) == 2       # it runs once
    assert "runs once" in capsys.readouterr().err


def test_confirm_uses_the_latest_audit_and_checks_its_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Red-team findings 1 and 2: the newest audit decides, and an audit made by other di-5.0.1 code is refused."""
    from urjasetu.di import cli as dicli

    runs = tmp_path / "runs"
    for name, state, fp in (("20261201T000000Z-aaaaaaaa", "INSUFFICIENT_COVERAGE", pit.code_fingerprint501()),
                            ("20261202T000000Z-bbbbbbbb", "AUDITED", pit.code_fingerprint501())):
        d = runs / "di-esmi-audit" / name
        d.mkdir(parents=True)
        (d / "MANIFEST.json").write_text(json.dumps({"tag": dicli.AUDIT_TAG}))
        (d / "audit.json").write_text(json.dumps({"track_p_state": state, "fingerprint_501": fp}))
    monkeypatch.setattr(dicli, "RUNS_ROOT", runs)
    latest = dicli.latest_run(dicli.AUDIT_TAG)
    assert latest is not None and latest.name.startswith("20261202")
    first = dicli.previous_run(dicli.AUDIT_TAG)
    assert first is not None and first.name.startswith("20261201")
    assert dicli.latest_run("no-such-tag") is None
