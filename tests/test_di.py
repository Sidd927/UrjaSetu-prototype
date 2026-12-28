"""Phase 5 di-5.0 tests (docs/phase5/05; mission §22). SYNTHETIC worlds on unregistered seeds unless stated."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from urjasetu.di import ACTION_STATUS, ENGINE_MODULES5
from urjasetu.di import cli as dicli
from urjasetu.di.config import (
    BASE_HAZARD_MEDIAN,
    EV_START,
    LR_PARAMS,
    MIN_PER_DAY,
    REGISTERED_BASE_HAZARD_MEDIAN,
    SYN_EVAL,
    SYN_INNER,
    SYN_TRAIN,
    SYN_UNUSED,
    V_NO_SUPPLY_0V,
)
from urjasetu.di.esmi import (
    REGISTERED_SIZES,
    identity,
    merge_files,
    parse_dates,
    read_data_file,
    read_locations,
    sniff,
)
from urjasetu.di.evaluate import SYN_SPLIT, evaluate_dataset, list_size, summarise
from urjasetu.di.experiment import _monday_on_or_before, code_fingerprint5, esmi_dataset, track_p_split
from urjasetu.di.features import Dataset, build_panel, dataset_from_world, in_group_b, week_frame, week_labels
from urjasetu.di.gate import gate_p, gate_s, non_inferior, seed_boot, three_way
from urjasetu.di.ledger import append, build, check, parse
from urjasetu.di.methods import fit_lr, order_by, reason_codes, rule_order
from urjasetu.di.minutes import (
    QC_CONFLICT,
    QC_DUPLICATE,
    QC_FLATLINE,
    QC_IMPLAUSIBLE,
    QC_RENAMED,
    daily_from_minutes,
)
from urjasetu.di.seeds import (
    CALIBRATION_SEEDS,
    DEMO_SEEDS,
    DEV_SEEDS,
    HOLDOUT_SEEDS,
    check_seeds5,
    forbidden_reason,
    world_type,
)
from urjasetu.di.synth import build_world, esmi_rows, esmi_text, fixture_minutes, locations_text, rng_for

DAY = MIN_PER_DAY


def supplied(n_days: int = 1, v: float = 230.0) -> np.ndarray:
    """A series with slowly varying readings (never a flatline)."""
    return v + (np.arange(n_days * DAY) % 7).astype(float)


# ---------------------------------------------------------------------------------------- A3 minutes and days

def test_minute_classes_runs_and_daily_fields() -> None:
    v = supplied()
    v[100] = 0.0                          # dropout (1 minute): quality only
    v[200:205] = 0.0                      # brief (5)
    v[300:320] = 0.0                      # sustained (20), not evening
    v[EV_START + 10: EV_START + 40] = 0.0   # sustained evening interruption, 30 minutes inside E
    v[EV_START + 60: EV_START + 70] = 180.0  # low voltage, 10 minutes in E
    v[EV_START + 100] = 450.0             # implausible -> unknown
    v[EV_START + 101: EV_START + 103] = np.nan   # blank -> unknown
    d = daily_from_minutes(v)
    assert d["known_min"][0] == DAY - 3
    assert d["ev_known_min"][0] == 240 - 3
    assert d["n_brief"][0] == 1 and d["n_sust"][0] == 2 and d["n_ev_sust"][0] == 1
    assert d["first_ev_start"][0] == EV_START + 10 and d["ev_sust_min"][0] == 30
    assert d["ev_low_min"][0] == 10 and d["ev_sup_min"][0] == 240 - 3 - 30
    assert d["qc"][0] & QC_IMPLAUSIBLE


def test_unknown_minute_ends_an_interruption() -> None:
    v = supplied()
    v[400:410] = 0.0
    v[410] = np.nan
    v[411:430] = 0.0
    d = daily_from_minutes(v)
    assert d["n_brief"][0] == 1 and d["n_sust"][0] == 1     # 10 (brief) and 19 (sustained), never one of 30


def test_evening_assignment_and_midnight() -> None:
    v = supplied(3)
    v[EV_START - 10: EV_START + 30] = 0.0                    # 17:50-18:30 on day 0: enters E at 18:00
    v[DAY - 10: DAY + 20] = 0.0                               # 23:50 day 0 to 00:20 day 1: sustained, not evening
    v[DAY + 22 * 60 + 30: 2 * DAY + EV_START + 5] = 0.0       # 22:30 day 1 to 18:05 day 2: evening of day 2
    d = daily_from_minutes(v)
    assert list(d["n_ev_sust"]) == [1, 0, 1]
    assert d["first_ev_start"][0] == EV_START and d["ev_sust_min"][0] == 30
    assert d["first_ev_start"][2] == EV_START and d["ev_sust_min"][2] == 5
    assert list(d["n_sust"]) == [2, 1, 0]                     # runs count on the day they start


def test_flatline_rule() -> None:
    v = supplied(2)
    v[100:700] = 231.0                                        # 600 identical readings
    v[DAY + 100: DAY + 699] = 231.0                           # 599: not a flatline
    d = daily_from_minutes(v)
    assert d["qc"][0] & QC_FLATLINE and not d["qc"][1] & QC_FLATLINE


def test_no_supply_threshold_and_zero_volt_sensitivity() -> None:
    v = supplied()
    v[500:530] = 130.0                                        # "130 and less" is no supply
    assert daily_from_minutes(v)["n_sust"][0] == 1
    v[500:530] = 131.0
    assert daily_from_minutes(v)["n_sust"][0] == 0
    v[500:530] = 130.0
    assert daily_from_minutes(v, V_NO_SUPPLY_0V)["n_sust"][0] == 0   # sensitivity: only 0 V is no supply


def test_ev_mean_needs_sixty_supplied_minutes() -> None:
    v = supplied()
    v[EV_START: EV_START + 190] = 0.0
    assert np.isnan(daily_from_minutes(v)["ev_mean_v"][0])
    v = supplied()
    assert np.isfinite(daily_from_minutes(v)["ev_mean_v"][0])


# ---------------------------------------------------------------------------------------- ESMI reader

def _truth_counts(events: list[tuple[int, int]], n_days: int) -> dict[str, list[int]]:
    """Independent of minutes.py: classify injected (start, length) events with no gaps."""
    out = {"n_sust": [0] * n_days, "n_brief": [0] * n_days, "n_ev_sust": [0] * n_days}
    for s, n in events:
        d = s // DAY
        if 2 <= n <= 15:
            out["n_brief"][d] += 1
        if n >= 16:
            out["n_sust"][d] += 1
            for m in range(s, s + n):
                if EV_START <= m % DAY < EV_START + 240:
                    out["n_ev_sust"][m // DAY] += 1
                    break
    return out


def _write(path: Path, text: str) -> Path:
    path.write_text(text)
    return path


def test_esmi_reader_recovers_injected_truth(tmp_path: Path) -> None:
    rng = rng_for("test", "esmi-truth")
    n_days, first = 10, int(np.datetime64("2016-03-07", "D").astype(np.int64))
    rows, truth = [], {}
    for li in range(3):
        events, t = [], 30
        while t < n_days * DAY - 400:
            n = int(rng.choice([1, 3, 9, 16, 40, 130]))
            events.append((t, n))
            t += n + int(rng.integers(200, 900))
        rows += esmi_rows(f"Loc {li}", first, fixture_minutes(rng, n_days, events))
        truth[f"Loc {li}"] = _truth_counts(events, n_days)
    out = read_data_file(_write(tmp_path / "data.csv", esmi_text(rows)))
    for key, t in truth.items():
        assert out.first_day[key] == first
        for f in ("n_sust", "n_brief", "n_ev_sust"):
            assert list(out.daily[key][f]) == t[f], (key, f)


def test_esmi_quality_flags(tmp_path: Path) -> None:
    rng = rng_for("test", "esmi-qc")
    first = int(np.datetime64("2016-01-04", "D").astype(np.int64))
    good = esmi_rows("Pune - A", first, fixture_minutes(rng, 2, []))
    dup = good[5]                                               # identical repeat: DUPLICATE
    conflict = good[30].rsplit(",", 1)[0] + ",0"                # same slot, different reading: CONFLICT
    bad_hour = good[0].replace(",0,", ",24,", 1)
    bad_date = "Pune - A,31-02-2016,3," + ",".join(["230"] * 60)
    renamed = esmi_rows("Pune -A [Offline]", first + 2, fixture_minutes(rng, 1, []))
    text = esmi_text(good + [dup, conflict, bad_hour, bad_date] + renamed)
    out = read_data_file(_write(tmp_path / "qc.csv", text))
    key = "Pune- A"
    qc = out.daily[key]["qc"]
    assert qc[0] & QC_DUPLICATE and qc[1] & QC_CONFLICT and qc[2] & QC_RENAMED and not qc[0] & QC_RENAMED
    assert out.daily[key]["known_min"][1] == DAY - 60            # the conflicting hour became unknown
    assert out.stats["bad_hour"] == 1 and out.stats["bad_date"] == 1
    assert out.stats["duplicate_rows"] == 1 and out.stats["conflict_hours"] == 1


def test_esmi_date_formats_tabs_and_window(tmp_path: Path) -> None:
    rng = rng_for("test", "esmi-fmt")
    d1 = int(np.datetime64("2019-06-30", "D").astype(np.int64))
    rows = esmi_rows("X", d1, fixture_minutes(rng, 2, []), date_style="slashed", sep="\t")   # 30 Jun and 1 Jul 2019
    out = read_data_file(_write(tmp_path / "x.tab", esmi_text(rows, "\t")))
    assert out.first_day["X"] == d1 and len(out.daily["X"]["known_min"]) == 1   # July 2019 is left out (A3)
    assert out.stats["outside_window"] == 24
    s = parse_dates(__import__("pandas").Series(["01-02-2015", "2/1/2015", "2015-02-01", "2015/02/01"]))
    assert s.iloc[0] == s.iloc[1] == s.iloc[2] and s.isna().iloc[3]


def test_esmi_refuses_unknown_layouts(tmp_path: Path) -> None:
    p = _write(tmp_path / "odd.csv", "Location,Date,Hour,Min_0\nA,01-01-2016,0,230\n")
    assert sniff(p)[0] == "unknown"
    with pytest.raises(ValueError, match="not an ESMI minute-wise file"):
        read_data_file(p)
    ident = identity(tmp_path)
    assert not ident["ok"] and ident["unknown_tabular_files"] == ["odd.csv"]
    assert sorted(ident["missing_registered_sizes"]) == sorted(REGISTERED_SIZES)


def test_merge_across_files(tmp_path: Path) -> None:
    rng = rng_for("test", "merge")
    first = int(np.datetime64("2016-05-02", "D").astype(np.int64))
    m = fixture_minutes(rng, 3, [(DAY + 2000, 30)])
    a = read_data_file(_write(tmp_path / "a.csv", esmi_text(esmi_rows("L", first, m[: 2 * DAY]))))
    b = read_data_file(_write(tmp_path / "b.csv", esmi_text(esmi_rows("L", first + 1, m[DAY:]))))
    m2 = m.copy()
    m2[2 * DAY + 100: 2 * DAY + 140] = 0.0
    c = read_data_file(_write(tmp_path / "c.csv", esmi_text(esmi_rows("L", first + 2, m2[2 * DAY:]))))
    first_day, merged, counts = merge_files([a, b, c])
    assert first_day["L"] == first and len(merged["L"]["known_min"]) == 3
    assert merged["L"]["qc"][1] & QC_DUPLICATE and merged["L"]["qc"][2] & QC_CONFLICT
    assert merged["L"]["known_min"][2] == 0                     # a conflicting day becomes unknown
    assert counts["cross_file_duplicate_days"] == 1 and counts["cross_file_conflict_days"] == 1


def test_esmi_dataset_assembly(tmp_path: Path) -> None:
    rng = rng_for("test", "assembly")
    first = int(np.datetime64("2015-11-04", "D").astype(np.int64))     # a Wednesday
    rows = esmi_rows("Pune - A", first, fixture_minutes(rng, 3, [])) + esmi_rows("Other", first, fixture_minutes(
        rng, 3, []))
    _write(tmp_path / "d.csv", esmi_text(rows))
    _write(tmp_path / "loc.csv", locations_text([
        {"Location name": "Pune - A", "District": "Pune", "State": "Maharashtra", "Category": "Mega city",
         "Connection type": "Domestic"},
        {"Location name": "Other", "District": "X", "State": "Uttar Pradesh", "Category": "Rural",
         "Connection type": "Domestic"}]))
    assert read_locations(tmp_path / "loc.csv").shape[0] == 2
    ds, rep = esmi_dataset(tmp_path)
    assert ds.track == "P" and "REAL PUBLIC DATA" in ds.label and ds.day0 == _monday_on_or_before(first)
    assert (ds.day0 + 3) % 7 == 0                                       # day 0 is a Monday
    assert ds.keys == ["Other", "Pune- A"] and list(ds.attrs["state"]) == ["other", "Maharashtra"]
    assert rep["locations"] == 2 and rep["located"] == 2
    assert ds.stress_share is None                                      # no IEX file: G methods not run


# ---------------------------------------------------------------------------------------- A2, A4-A6 point in time

@pytest.fixture(scope="module")
def small_world() -> Dataset:
    return dataset_from_world(build_world(11, "I", n_loc=60))


def _frame_equal(a: dict, b: dict) -> bool:
    same = all(np.array_equal(a["X"][k], b["X"][k], equal_nan=True) for k in a["X"])
    same &= all(np.array_equal(a["codes"][k], b["codes"][k]) for k in a["codes"])
    return bool(same and np.array_equal(a["E"], b["E"]) and np.array_equal(a["Q"], b["Q"]) and a["K"] == b["K"])


def test_future_perturbation_leaves_decision_inputs_unchanged(small_world: Dataset) -> None:
    """S-5's deterministic unit test: changing anything after D, or any day not yet available, changes nothing."""
    week = 70
    before = week_frame(small_world, week)
    D = before["D"]
    pert = {f: a.copy() for f, a in small_world.daily.items()}
    rng = rng_for("test", "perturb")
    for a in pert.values():
        noise = rng.integers(0, 50, a[:, D + 1:].shape)
        a[:, D + 1:] = noise if a.dtype.kind == "i" else noise.astype(float)
    late = small_world.latency.copy()
    late[:, D] = 9                                   # day D becomes unavailable for everyone at as_of
    hidden = {f: a.copy() for f, a in pert.items()}
    for a in hidden.values():
        a[:, D] = 7 if a.dtype.kind == "i" else 7.0
    ds2 = Dataset(**{**small_world.__dict__, "daily": pert})
    assert _frame_equal(before, week_frame(ds2, week))
    ds3 = Dataset(**{**small_world.__dict__, "daily": hidden, "latency": late})
    ds_late = Dataset(**{**small_world.__dict__, "latency": late})
    assert _frame_equal(week_frame(ds_late, week), week_frame(ds3, week))
    lab0, lab2 = week_labels(small_world, week), week_labels(ds2, week)
    assert not np.array_equal(lab0["y"], lab2["y"], equal_nan=True)      # the labels do see the future


def test_available_time_and_latency(small_world: Dataset) -> None:
    f = week_frame(small_world, 70)
    assert f["as_of"] == 490 and f["D"] == 488                           # D = as_of day - 1 - L, L = 1
    ds3 = Dataset(**{**small_world.__dict__, "base_latency": 3, "latency": np.full_like(small_world.latency, 3)})
    assert week_frame(ds3, 70)["D"] == 486


def test_labels_symmetric_known_rule(small_world: Dataset) -> None:
    daily = {f: a.copy() for f, a in small_world.daily.items()}
    w = 75
    days = slice(7 * w, 7 * w + 7)
    daily["ev_known_min"][0, days] = [240, 240, 240, 240, 100, 100, 100]   # only 4 evening-observed days
    daily["n_ev_sust"][0, days] = [1, 0, 0, 0, 0, 0, 0]
    daily["n_ev_sust"][1, days] = 0
    daily["ev_known_min"][1, days] = [240, 240, 240, 240, 240, 100, 100]   # 5 days: known
    ds = Dataset(**{**small_world.__dict__, "daily": daily})
    lab = week_labels(ds, w)
    assert np.isnan(lab["y"][0]) and lab["y"][1] == 0


def test_sets_budget_and_list_size(small_world: Dataset) -> None:
    p = build_panel(small_world, (70, 71))
    for i in range(2):
        any_code = np.zeros(small_world.n_loc, bool)
        for c in p.codes.values():
            any_code |= c[i]
        assert not (p.E[i] & any_code).any() and not (p.Q[i] & ~p.E[i]).any()
        assert p.K[i] == max(1, math.ceil(0.05 * p.E[i].sum()))
        assert list_size(p, i, "new") == min(p.K[i], p.Q[i].sum())
        assert (p.X["h_ev28"][i][p.Q[i]] == 0).all()                    # zero by definition in Q (A6)


def test_roster_pattern_code(small_world: Dataset) -> None:
    daily = {f: a.copy() for f, a in small_world.daily.items()}
    D = week_frame(small_world, 70)["D"]
    days = slice(D - 27, D + 1)
    daily["known_min"][0, days], daily["ev_known_min"][0, days] = 1440, 240
    daily["qc"][0, days] = 0
    pattern = np.zeros(28, np.int32)
    pattern[::2] = 1                                                      # 14 of 28 days at 19:00
    daily["n_ev_sust"][0, days] = pattern
    daily["first_ev_start"][0, days] = np.where(pattern == 1, 1140.0, np.nan)
    lat = small_world.latency.copy()
    lat[0, :] = 1
    ds = Dataset(**{**small_world.__dict__, "daily": daily, "latency": lat})
    assert week_frame(ds, 70)["codes"]["ROSTER_PATTERN"][0]
    pattern2 = pattern.copy()
    pattern2[0] = 0
    daily["n_ev_sust"][0, days] = pattern2
    ds2 = Dataset(**{**small_world.__dict__, "daily": daily, "latency": lat})
    assert not week_frame(ds2, 70)["codes"]["ROSTER_PATTERN"][0]


def test_group_b_rule() -> None:
    keys = [f"SYN-1-{i:03d}" for i in range(2000)]
    share = np.mean([in_group_b(k) for k in keys])
    assert 0.27 < share < 0.33


# ---------------------------------------------------------------------------------------- A7 methods

def test_rule_ties_blanks_and_event_history_reproduction() -> None:
    X = {"h_ev84": np.array([1.0, 2.0, 2.0, np.nan, 0.5]), "h_all28": np.array([0.0, 1.0, 3.0, 9.0, 0.0]),
         "h_rec": np.array([3.0, 3.0, 1.0, 0.0, 365.0])}
    pop = np.array([True, True, True, True, False])
    hashes = np.array([5, 4, 3, 2, 1], np.uint64)
    assert list(rule_order("H84", X, pop, hashes)) == [2, 1, 0, 3]       # ties by h_all28; blanks last
    assert list(rule_order("Hrec", X, pop, hashes)) == [3, 2, 1, 0]      # ascending recency, ties by h_ev84
    assert list(order_by(pop, hashes, np.array([0.1, 0.1, 0.1, 0.1, 0.9]))) == [3, 2, 1, 0]   # then by hash


def test_lr_fixed_settings_and_robustness() -> None:
    assert LR_PARAMS == {"penalty": "l2", "C": 1.0, "solver": "lbfgs", "max_iter": 2000}
    rng = rng_for("test", "lr")
    X = rng.normal(size=(400, 3))
    X[:, 2] = 1.0                                                          # no variation: dropped
    X[::7, 0] = np.nan                                                     # median-filled
    y = (rng.random(400) < 1 / (1 + np.exp(-2 * np.nan_to_num(X[:, 1])))).astype(float)
    names = ("v_low7", "h_ev84", "s_ly")
    m = fit_lr(X, y, names)
    assert m.used_features() == ["v_low7", "h_ev84"] and m.coef[1] > 0.5 and not m.constant
    assert fit_lr(X, np.zeros(400), names).constant                        # one class: training prevalence
    oor = m.out_of_range(np.array([[0.0, 99.0, 1.0], [0.0, 0.0, 1.0]]))
    assert list(oor) == [True, False]
    assert reason_codes(m, np.array([0.0, 3.0, 1.0]))[0] == "EVENING_HISTORY"      # the dominant term first
    assert reason_codes(fit_lr(X, np.zeros(400), names), X[0]) == ["NO_DOMINANT_FACTOR"]


# ---------------------------------------------------------------------------------------- A8-A10 evaluation

@pytest.fixture(scope="module")
def evaluated() -> dict:
    return evaluate_dataset(dataset_from_world(build_world(12, "I", n_loc=80)), SYN_SPLIT, ledger=True, band=True)


def test_evaluation_integrity_policy_and_choices(evaluated: dict) -> None:
    r = evaluated
    assert r["integrity"] == {"excluded_on_list": 0, "decisions_without_code": 0, "excluded_rows_without_code": 0,
                              "list_size_errors": 0}
    assert r["h_star"]["new"]["method"] in ("H84", "Hall28", "Hrec", "H-LR")
    assert r["h_star"]["full"]["method"] in ("H7", "H28", "H84", "Hrec", "H-LR")
    for row in r["weekly"]:
        assert row["defer"] == (row["tp_m_window"] <= row["tp_h_window"])
        assert 1 <= row["window_weeks"] <= 13
    assert r["weekly"][0]["window_weeks"] == len(SYN_INNER)                 # first filled from inner weeks
    oracle = r["methods"]["Oracle"]["new"]["p_at_k"]
    assert all(v["new"]["p_at_k"] is None or v["new"]["p_at_k"] <= oracle + 1e-9 for v in r["methods"].values())
    assert r["action_status"] == ACTION_STATUS


def test_evaluation_is_deterministic() -> None:
    ds = dataset_from_world(build_world(13, "N", n_loc=50))
    a = evaluate_dataset(ds, band=False)
    b = evaluate_dataset(ds, band=False)
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def test_no_skill_control_near_prevalence(evaluated: dict) -> None:
    r = evaluated
    prev = r["methods"]["R"]["new"]["prevalence"]
    assert abs(r["methods"]["R"]["new"]["p_at_k"] - prev) < 0.12
    assert r["control"]["delta_vs_R"] is not None and r["control"]["delta_vs_R_within_weeks_descriptive"] is not None


def test_s5_no_label_null_is_descriptive_and_deterministic(evaluated: dict) -> None:
    null = evaluated["control"]["no_label_null"]
    assert null["permutations"] == 20 and null["delta_vs_R_mean"] is not None
    assert null["gate_minus_null"] == pytest.approx(evaluated["control"]["delta_vs_R"] - null["delta_vs_R_mean"],
                                                    abs=1e-5)
    # the S-5 verdict reads only the registered statistic: a large null never changes it
    good = [_fake(t, 0.30, 0.20, 0.36 if t == "G" else 0.30, 0.3, 0.0) for t in ("I", "N", "G", "IW") for _ in range(3)]
    for r in good:
        r["methods"]["H*"]["new"]["p_at_k"] = 0.20 if r["world_type"] != "N" else 0.30
        r["methods"]["M"]["new"]["p_at_k"] = 0.30
    with_null = [dict(r, control={"delta_vs_R": 0.0, "no_label_null": {"delta_vs_R_mean": 0.5,
                                                                         "gate_minus_null": -0.5}}) for r in good]
    a, b = gate_s(good)["gates"]["S-5"], gate_s(with_null)["gates"]["S-5"]
    assert a["verdict"] == b["verdict"] and b["descriptive_no_label_null"]["mean"] == 0.5
    assert a["descriptive_no_label_null"]["n"] == 0                     # absent before erratum E2: reported as n = 0


def test_diagnostics_variants_and_dev_only_guard(small_world: Dataset) -> None:
    from urjasetu.di.diagnose import run_diagnostics, variant

    lat = variant(small_world, "latency3")
    assert lat.base_latency == small_world.base_latency + 2
    assert np.array_equal(lat.latency.astype(int), small_world.latency.astype(int) + 2)
    miss = variant(small_world, "missing25")
    lost = (miss.daily["known_min"] == 0) & (small_world.daily["known_min"] > 0)
    assert 0.2 < lost.mean() < 0.3 and np.isnan(miss.daily["ev_mean_v"][lost]).all()
    assert variant(small_world, "base") is small_world
    for seeds in ([979001], [970001], [975001], [123]):
        with pytest.raises(ValueError):
            run_diagnostics(seeds, workers=1)


def test_pooled_metric_definitions() -> None:
    n = 4
    t = {f: np.zeros(n, np.int64) for f in ("picks", "picks_known", "tp", "pos_known", "n_known", "sev_pos",
                                            "sev_tp")}
    t.update({"picks": np.array([2, 1, 0, 1]), "picks_known": np.array([2, 1, 0, 0]), "tp": np.array([1, 1, 0, 0]),
              "pos_known": np.array([2, 1, 1, 0]), "n_known": np.array([5, 5, 5, 5]), "sev_pos": np.array([1, 0, 0, 0]),
              "sev_tp": np.array([1, 0, 0, 0])})
    t.update({"leads": [10.0, 60.0], "earliness": [0, 2], "scores": [np.array([0.9, 0.1, 0.5])],
              "labels": [np.array([1.0, 0.0, 1.0])], "probs": [], "plabels": [], "refs": []})
    s = summarise(t)
    assert s["p_at_k"] == round(2 / 3, 6) and s["recall"] == 0.5 and s["prevalence"] == 0.2
    assert s["false_alerts_per_100"] == 5.0 and s["severe_recall"] == 1.0 and s["visits_per_finding"] == 1.5
    assert s["lead_h"]["share_ge48"] == 0.5 and s["earliness_weeks"]["share_ge1"] == 0.5


def test_ledger_is_chained_append_only_and_tamper_evident(evaluated: dict) -> None:
    rows = evaluated["_ledger"]
    kinds = [r["kind"] for r in rows]
    assert kinds.count("decision") == kinds.count("outcome") == 80 * len(SYN_EVAL)
    first_outcome = next(i for i, r in enumerate(rows) if r["kind"] == "outcome")
    assert rows[first_outcome]["week"] == SYN_EVAL[0] and rows[first_outcome - 1]["week"] == SYN_EVAL[0] + 1
    dec = next(r for r in rows if r["kind"] == "decision" and r["lists"]["new"])
    assert dec["status"] == "PROPOSED" and dec["reason_codes"] and dec["method"] and dec["config_hash"]
    text, head_hash, n = build(rows[:50])
    assert check(text, head_hash, n) == (True, None)
    longer, _, n2 = append(text, rows[50:60])
    assert longer.startswith(text) and n2 == 60
    tampered = parse(text)
    tampered[10]["score"] = 0.999
    assert not check("".join(json.dumps(r) + "\n" for r in tampered))[0]
    assert not check(text, head_hash, n + 1)[0]                           # truncation is exposed by the count


# ---------------------------------------------------------------------------------------- A10 statistics and gates

def test_three_way_and_non_inferiority_rules() -> None:
    assert three_way(0.06, 0.01, 0.1, 0.05) == "PASS"
    assert three_way(0.04, 0.01, 0.07, 0.05) == "INCONCLUSIVE"
    assert three_way(0.0, -0.02, 0.04, 0.05) == "FAIL"
    assert non_inferior(-0.01, 0.03, 0.02) == "PASS" and non_inferior(-0.05, -0.03, 0.02) == "FAIL"
    s = seed_boot([0.1, 0.12, 0.08, 0.11], "unit")
    assert s["lo"] <= s["mean"] <= s["hi"] and s == seed_boot([0.1, 0.12, 0.08, 0.11], "unit")


def _fake(wtype: str, m: float, h: float, mg: float, sysp: float, ctl: float, bss: float = 0.05,
          slope: float = 1.0) -> dict:
    meth = {"M": {"new": {"p_at_k": m, "bss": bss, "cal_slope": slope}}, "H*": {"new": {"p_at_k": h}},
            "MG": {"new": {"p_at_k": mg}}}
    return {"world_type": wtype, "methods": meth, "system": {"new": {"p_at_k": sysp}},
            "control": {"delta_vs_R": ctl},
            "integrity": {"excluded_on_list": 0, "decisions_without_code": 0, "excluded_rows_without_code": 0,
                          "list_size_errors": 0}}


def test_gate_s_logic() -> None:
    good = [_fake("I", 0.30 + 0.002 * i, 0.20, 0.30 + 0.002 * i, 0.3, 0.0) for i in range(5)]
    good += [_fake("N", 0.20, 0.20 + 0.001 * i, 0.20, 0.20, 0.0) for i in range(5)]
    good += [_fake("G", 0.30, 0.20, 0.36 + 0.002 * i, 0.3, 0.0) for i in range(5)]
    good += [_fake("IW", 0.22, 0.20, 0.22, 0.21, 0.0) for i in range(5)]
    g = gate_s(good)
    assert g["all_pass"], g["verdict"]
    bad = [dict(r, control={"delta_vs_R": 0.2}) for r in good]
    assert "S-5 FAIL" in gate_s(bad)["verdict"]


def test_gate_p_no_claim_below_thirty_positives() -> None:
    res = {"h_star": {"new": {"method": "Hrec"}, "full": {"method": "H84"}},
           "methods": {"M": {"new": {"pos_known": 12}}}}
    assert gate_p(res)["verdict"].startswith("No claim")


# ---------------------------------------------------------------------------------------- A11 splits and A13 seeds

def test_split_integrity() -> None:
    tr, inn, ev, un = set(SYN_TRAIN), set(SYN_INNER), set(SYN_EVAL), set(SYN_UNUSED)
    assert inn <= tr and not (tr & ev) and not (tr & un) and not (ev & un)
    assert min(ev) > max(un) > max(tr) and (min(SYN_TRAIN), max(SYN_EVAL)) == (13, 103)
    day0 = int(np.datetime64("2014-10-27", "D").astype(np.int64))      # a Monday before November 2014
    s = track_p_split(day0)
    assert len(s.train) == 153 and len(s.inner) == 26 and len(s.evaluate) == 78 and len(s.unused) == 1
    assert max(s.train) < min(s.evaluate)                              # every holdout label after every training one
    assert s.unused[0] == max(s.train) + 1 and min(s.evaluate) == s.unused[0] + 1


def test_seed_registry() -> None:
    assert (len(CALIBRATION_SEEDS), len(DEV_SEEDS), len(DEMO_SEEDS), len(HOLDOUT_SEEDS)) == (10, 40, 4, 60)
    assert [world_type(s) for s in DEV_SEEDS[:5]] == ["I", "N", "G", "IW", "I"]
    assert [world_type(s) for s in HOLDOUT_SEEDS].count("G") == 15 and world_type(970005) == "I"
    assert forbidden_reason(969001) and forbidden_reason(971001) is None
    with pytest.raises(ValueError):
        check_seeds5([979001], "dev")
    with pytest.raises(ValueError):
        check_seeds5([961001], "dev")


def test_calibrated_medians_follow_the_registered_search() -> None:
    for k in ("urban", "rural"):
        assert BASE_HAZARD_MEDIAN[k] == pytest.approx(0.7 * REGISTERED_BASE_HAZARD_MEDIAN[k])


def test_world_types_are_known_truth() -> None:
    i, n = build_world(21, "I", n_loc=40), build_world(21, "N", n_loc=40)
    assert i.truth["precursor"].any() and any(n.truth["decoys"])
    g = build_world(21, "G", n_loc=40)
    assert g.truth["exposed"].any() and not i.truth["exposed"].any()
    assert all(k.startswith("SYN-21-") for k in i.keys)


# ---------------------------------------------------------------------------------------- CLI guards and manifests

def test_holdout_refuses_without_confirmation(capsys: pytest.CaptureFixture[str]) -> None:
    assert dicli.main(["holdout"]) == 2
    assert "--confirm-holdout" in capsys.readouterr().err


def test_holdout_refuses_when_published_or_unregistered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                       capsys: pytest.CaptureFixture[str]) -> None:
    pub = tmp_path / "di_holdout_summary.json"
    pub.write_text("{}")
    monkeypatch.setattr(dicli, "PUBLISHED_HOLDOUT", pub)
    assert dicli.main(["holdout", "--confirm-holdout"]) == 2
    assert "already published" in capsys.readouterr().err
    monkeypatch.setattr(dicli, "PUBLISHED_HOLDOUT", tmp_path / "absent.json")
    monkeypatch.setattr("urjasetu.lab.provenance.git_record", lambda: {"git_dirty": False})
    monkeypatch.setattr(dicli, "registered_fingerprint", lambda: "0" * 16)
    assert dicli.main(["holdout", "--confirm-holdout"]) == 2
    assert "registered fingerprint" in capsys.readouterr().err


def test_track_p_confirm_refuses_without_flag_or_audit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                       capsys: pytest.CaptureFixture[str]) -> None:
    assert dicli.main(["esmi-confirm", "--src", str(tmp_path)]) == 2
    assert "--confirm-track-p" in capsys.readouterr().err
    assert dicli.main(["esmi-audit", "--src", str(tmp_path), "--dataset-version", "1.0"]) == 2
    assert "not the registered" in capsys.readouterr().err


def test_demo_report_writes_a_verified_manifest_with_section_14(tmp_path: Path,
                                                                capsys: pytest.CaptureFixture[str]) -> None:
    from urjasetu.lab.safe_io import verify_manifest

    assert dicli.main(["demo", "--seed", str(DEMO_SEEDS[2]), "--week", "80", "--root", str(tmp_path)]) == 0
    out = json.loads(capsys.readouterr().out)
    run_dir = Path(out["out"])
    assert verify_manifest(run_dir, required=("workbench.json",)) == (True, "ok")
    rep = json.loads((run_dir / "workbench.json").read_text())
    assert rep["evidence_class"] == "SYNTHETIC" and rep["status"] == ACTION_STATUS
    for key in ("provenance", "week", "excluded", "list", "h_star_list", "this_week_retrospective", "comparison",
                "subgroups", "abstention"):
        assert key in rep
    card = rep["list"][0]
    for key in ("p_event_next_week", "band_p10_p90", "reason_codes", "history_known_at_as_of", "trend",
                "data_quality", "h_star_rank", "suggested_inspection", "retrospective_outcome", "confidence"):
        assert key in card
    assert card["suggested_inspection"].startswith("PROPOSED") and card["status"] == "PROPOSED"
    assert dicli.main(["demo", "--seed", str(HOLDOUT_SEEDS[0]), "--root", str(tmp_path)]) == 2


def test_publish_refuses_a_tampered_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert dicli.main(["demo", "--seed", str(DEMO_SEEDS[0]), "--week", "62", "--root", str(tmp_path)]) == 0
    run_dir = Path(json.loads(capsys.readouterr().out)["out"])
    with pytest.raises(ValueError):
        dicli.publish(str(run_dir), "dev")
    (run_dir / "workbench.json").chmod(0o644)
    (run_dir / "workbench.json").write_text("{}")
    from urjasetu.lab.safe_io import verify_manifest

    assert not verify_manifest(run_dir)[0]


def test_fingerprint_covers_engine_and_shared_modules() -> None:
    assert len(code_fingerprint5()) == 16
    assert {"features.py", "methods.py", "evaluate.py", "gate.py", "esmi.py"} <= set(ENGINE_MODULES5)
    assert "cli.py" not in ENGINE_MODULES5 and "api.py" not in ENGINE_MODULES5


def test_engine_matches_the_registered_fingerprint() -> None:
    """05 Part B registers the frozen di-5.0 code; any later edit to an engine module fails here."""
    assert dicli.registered_fingerprint() == code_fingerprint5() == "76b5d949c83a8e03"
