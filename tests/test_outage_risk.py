"""Outage-risk model and its dispatch exclusion."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pandas as pd
import pytest

from urjasetu.dispatch_engine import FairnessTracker, run_dispatch_round
from urjasetu.forecast import synthetic_feeder_history
from urjasetu.outage_risk import (
    OutageRiskModel,
    build_features,
    esmi_minutewise_to_hourly,
    esmi_replay_history,
    evaluate,
    load_esmi_hourly_csv,
    normalise_location,
    synthetic_outage_history,
)
from urjasetu.schemas import BatteryChemistry, BatteryState, Household, SafetyConfig


@pytest.fixture(scope="module")
def history():
    return synthetic_outage_history(synthetic_feeder_history(90, seed=1), n_zones=6, seed=1)


def test_history_is_deterministic():
    w = synthetic_feeder_history(20, seed=1)
    pd.testing.assert_frame_equal(synthetic_outage_history(w, 3, 5), synthetic_outage_history(w, 3, 5))


def test_label_is_future_only_no_leakage(history):
    g = history[history.zone == "zone_0"].sort_index()
    f = build_features(history)
    f0 = f[f.zone == "zone_0"].sort_index()
    t = f0.index[100]
    nxt = g.loc[t + pd.Timedelta(hours=1) : t + pd.Timedelta(hours=3), "outage"]
    assert f0.loc[t, "y"] == float(nxt.max() > 0)


def test_model_beats_base_rate_on_time_ordered_split(history):
    m = evaluate(history)
    assert m["auc"] > 0.6
    assert m["brier_model"] < m["brier_base_rate"]


def test_risk_is_a_probability(history):
    f = build_features(history)
    r = OutageRiskModel.fit(f).predict_risk(f.tail(200))
    assert ((r >= 0) & (r <= 1)).all()


def test_high_outage_risk_household_never_dispatched():
    hh = [Household(household_id=f"h{i}", battery_capacity_kwh=2.0, battery_age_years=1,
                    chemistry=BatteryChemistry.LITHIUM) for i in range(2)]
    st = [BatteryState(household_id=h.household_id, timestep=0, soc_fraction=0.95,
                       telemetry_age_minutes=1, telemetry_confidence=0.95) for h in hh]
    res = run_dispatch_round(hh, st, 5.0, SafetyConfig(), FairnessTracker(24), outage_risk={"h0": 0.8, "h1": 0.05})
    d = {x.household_id: x for x in res.decisions}
    assert not d["h0"].selected and "high_outage_risk" in d["h0"].reason
    assert d["h1"].selected


def test_missing_risk_does_not_block_dispatch():
    h = Household(household_id="h0", battery_capacity_kwh=2.0, battery_age_years=1, chemistry=BatteryChemistry.LITHIUM)
    s = BatteryState(household_id="h0", timestep=0, soc_fraction=0.95, telemetry_age_minutes=1, telemetry_confidence=0.95)
    assert run_dispatch_round([h], [s], 1.0, SafetyConfig(), FairnessTracker(24)).decisions[0].selected


def test_esmi_adapter_validates_columns(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("timestamp,zone\n2026-01-01 00:00,a\n")
    with pytest.raises(ValueError):
        load_esmi_hourly_csv(str(bad))
    ok = tmp_path / "ok.csv"
    ok.write_text("timestamp,zone,outage,temp_c\n2026-01-01 00:00,a,3,30\n")
    assert load_esmi_hourly_csv(str(ok))["outage"].iloc[0] == 1


def test_require_label_false_keeps_tail_with_nan_label(history):
    f = build_features(history, require_label=False)
    assert f["y"].isna().sum() == 3 * history.zone.nunique()
    assert len(build_features(history)) == len(f) - f["y"].isna().sum()


def test_esmi_minutewise_conversion(tmp_path):
    cols = ["Location name", "Date", "Hour"] + [f"Min {i}" for i in range(60)]
    ok_row = ["Loc A", "01-03-2014", 18] + [230] * 60
    cut_row = ["Loc A", "01-03-2014", 19] + [230] * 20 + [0] * 5 + [230] * 35  # 5-minute outage
    gap_row = ["Loc A", "01-03-2014", 20] + [""] * 60  # logger offline: missing, not an outage
    p = tmp_path / "esmi.tab"
    p.write_text("\n".join("\t".join(map(str, r)) for r in [cols, ok_row, cut_row, gap_row]))
    df = esmi_minutewise_to_hourly(str(p))
    assert df["outage"].tolist() == [0, 1]  # gap hour dropped
    assert df["zone"].unique().tolist() == ["Loc A"]


def test_esmi_date_formats_not_confused(tmp_path):
    cols = ["Location name", "Date", "Hour"] + [f"Min {i}" for i in range(60)]
    rows = [["A", "07-01-2014", 5] + [230] * 60,  # dd-mm-yyyy -> 7 Jan
            ["B", "7/1/2019", 5] + [230] * 60,    # m/d/yyyy  -> 1 Jul
            ["B", "1/20/2019", 6] + [230] * 60]   # only valid as m/d/yyyy
    p = tmp_path / "mixed.csv"
    p.write_text("\n".join(",".join(map(str, r)) for r in [cols, *rows]))
    df = esmi_minutewise_to_hourly(str(p))
    got = {(z, ts.strftime("%Y-%m-%d %H")) for ts, z in zip(df.index, df["zone"], strict=True)}
    assert got == {("A", "2014-01-07 05"), ("B", "2019-07-01 05"), ("B", "2019-01-20 06")}


def test_esmi_corrupt_hour_column_recovered_only_for_complete_days(tmp_path):
    cols = ["Location name", "Date", "Hour"] + [f"Min {i}" for i in range(60)]
    full_day = [["A", "7/1/2019", 0] + ([0] * 60 if h == 3 else [230] * 60) for h in range(24)]  # hour 3 is a cut
    short_day = [["A", "7/2/2019", 0] + [230] * 60 for _ in range(10)]  # incomplete: must be dropped
    p = tmp_path / "bad_hours.csv"
    p.write_text("\n".join(",".join(map(str, r)) for r in [cols, *full_day, *short_day]))
    df = esmi_minutewise_to_hourly(str(p))
    assert len(df) == 24 and df["outage"].sum() == 1
    assert df[df["outage"] == 1].index[0] == pd.Timestamp("2019-07-01 03:00")


def test_esmi_replay_picks_well_covered_locations_and_relabels_timeline():
    idx = pd.date_range("2018-01-01", periods=24 * 20, freq="h")
    rows = []
    for z in ["A", "B", "C", "sparse"]:
        keep = idx if z != "sparse" else idx[::5]  # 'sparse' has 20% coverage
        for ts in keep:
            rows.append((ts, z, int(z == "A" and ts.hour == 3)))
    hourly = pd.DataFrame(rows, columns=["timestamp", "zone", "outage"]).set_index("timestamp")
    hourly["temp_c"] = float("nan")
    target = pd.date_range("2026-03-01", periods=24 * 10, freq="h")
    out = esmi_replay_history(hourly, target, n_zones=3, seed=0)
    assert set(out["esmi_location"]) == {"A", "B", "C"}
    assert out.index.min() == target[0] and out.index.max() == target[-1]
    assert out[out.esmi_location == "A"]["outage"].sum() == 10  # one 03:00 outage per replayed day
    with pytest.raises(ValueError):
        esmi_replay_history(hourly, target, n_zones=4, seed=0)


def test_normalise_location_merges_offline_and_spacing_variants():
    assert normalise_location("Adgaon-Nashik [Offline]") == normalise_location("Adgaon - Nashik") == "Adgaon- Nashik"


def test_evaluate_reports_supply_on_metrics_and_accepts_feature_subset(history):
    m = evaluate(history, features=["hour", "out_lag1", "zone_rate"])
    assert 0 <= m["auc_supply_on"] <= 1
    assert 0 <= m["recall_supply_on"] <= 1
    assert 0 <= m["share_flagged_supply_on"] <= 1


def test_replay_same_dates_keeps_true_outages_and_real_temperature():
    idx = pd.date_range("2019-01-01", periods=24 * 10, freq="h")
    rows = [(ts, z, int(z == "A" and ts == idx[5]), 31.5) for z in ["A", "B", "other"] for ts in idx]
    hourly = pd.DataFrame(rows, columns=["timestamp", "zone", "outage", "temp_c"]).set_index("timestamp")
    out = esmi_replay_history(hourly, idx, n_zones=2, seed=0, locations=["A", "B"], same_dates=True)
    assert set(out["esmi_location"]) == {"A", "B"}
    a = out[out["esmi_location"] == "A"]
    assert a.loc[idx[5], "outage"] == 1 and a["outage"].sum() == 1
    assert (out["temp_c"] == 31.5).all()
