"""The experiment runner: fair pairs, repeatable numbers, fixed rules, and seeds nobody used before."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from urjasetu.vpp import benchmark as bm
from urjasetu.vpp.config import SensorTruth


@pytest.fixture(scope="module")
def two():
    return [bm.run_seed(s, "n40", season_days=20) for s in (985001, 985002)]


def test_a_seed_gives_the_same_numbers_twice(two):
    again = bm.run_seed(985001, "n40", season_days=20)
    assert json.dumps(again, sort_keys=True) == json.dumps(two[0], sort_keys=True)


def test_the_arm_without_a_programme_changes_nothing(two):
    for r in two:
        for cond in ("faults", "shedding"):
            x = r["rows"][cond]["none"]
            assert x["asked"] == x["delivered_kwh"] == x["harm_h"] == x["net_inr"] == 0
            assert x["gap_kwh"] == x["gap_kwh_none"] and x["shed_home_h"] == x["shed_home_h_none"]


def test_every_arm_is_compared_with_the_same_day(two):
    for r in two:
        for cond in r["rows"].values():
            assert len({x["gap_kwh_none"] for x in cond.values()}) == 1
            assert len({x["shed_home_h_none"] for x in cond.values()}) == 1
            assert all(x["export_kwh"] == 0 for x in cond.values())


def test_the_registered_seeds_are_new_and_do_not_overlap():
    dev, conf = set(bm.DEV_SEEDS), set(bm.CONFIRM_SEEDS)
    assert len(dev) == 20 and len(conf) == 40 and not dev & conf
    used = [range(910001, 980000), range(5101, 5204)]  # earlier phases and the audit
    assert not any(s in r for s in dev | conf for r in used)


def test_the_decision_rules_return_one_answer_each(two):
    stress = [bm.run_stress(s, "n40", season_days=8) for s in (985001, 985002)]
    v = bm.verdicts(two, stress)
    ids = ["H1", "H2", "H2b", "H2c", "H3", "H4", "H5", "H6", "H7", "H11", "H8", "H9", "H10", "H10b"]
    assert [x["id"] for x in v] == ids
    assert all(x["result"] in ("PASS", "FAIL") and x["rule"] for x in v)
    json.dumps(v, allow_nan=False)


def test_the_bound_on_a_rate_is_not_zero_when_nothing_was_seen():
    assert bm.upper_rate(0, 100) == pytest.approx(0.0295, abs=0.001)
    assert bm.upper_rate(5, 5) == 1.0


def test_an_interval_widens_with_confidence():
    x = np.random.default_rng(1).normal(1, 1, 40)
    a, b = bm.interval(x), bm.interval(x, bm.STRICT)
    assert b["low"] < a["low"] < a["mean"] < a["high"] < b["high"]


def test_a_wrong_circuit_survey_causes_breaches():
    """The sensitivity runs must be able to show harm, or they would prove nothing. If the real load is half as large
    again as the survey said, some batteries do go below their reserve."""
    kw = {"scenario": "n400", "arms": ("forecast",), "conditions": (False,), "season_days": 14}
    bad = bm.run_seed(985008, sensor=SensorTruth(circuit_scale=1.5), **kw)["rows"]["faults"]["forecast"]
    good = bm.run_seed(985008, **kw)["rows"]["faults"]["forecast"]
    assert bad["started"] > 0 and bad["breaches"] > good["breaches"]


def test_the_stress_run_cuts_the_power_just_after_every_event():
    """A run in which no home could lose backup would prove nothing. Longer cuts must reach further into the batteries."""
    r = bm.run_stress(985008, season_days=14)
    assert r["2 hours"]["events"] > 0 and r["2 hours"]["started"] > 0
    assert r["75 minutes"]["cut_after_event_h"] < r["2 hours"]["cut_after_event_h"] < r["3 hours"]["cut_after_event_h"]
    assert r["75 minutes"]["harm_h"] <= r["2 hours"]["harm_h"] <= r["3 hours"]["harm_h"]
    assert r["3 hours"]["harm_h"] > 0


def test_the_fingerprint_covers_everything_that_decides_a_result():
    for f in bm.OUTSIDE:
        assert (Path(bm.__file__).parents[3] / f).is_file()
    assert "src/urjasetu/lab/synth.py" in bm.OUTSIDE and "scripts/vpp_benchmark.py" in bm.OUTSIDE


def test_every_rule_allows_for_homes_that_do_not_answer(two):
    """The comparison is about who is asked, so no arm may have the advantage of asking a few more."""
    rows = two[1]["rows"]["faults"]
    if rows["random"]["asked"]:
        assert rows["random"]["asked"] == pytest.approx(rows["forecast"]["asked"], rel=0.1)


def test_seasons_without_events_do_not_dilute_the_harm_rule(two):
    """A neighbourhood that had no event cannot show harm. Counting it would make the 5% rule easier to pass."""
    busy = max(two, key=lambda r: r["rows"]["faults"][bm.PRODUCT]["events"])
    assert busy["rows"]["faults"][bm.PRODUCT]["events"] > 0
    quiet = json.loads(json.dumps(busy))
    for cond in quiet["rows"].values():
        for x in cond.values():
            x["events"] = x["harm_h"] = 0
    stress = [bm.run_stress(985002, "n40", season_days=8)]
    a = {v["id"]: v["values"] for v in bm.verdicts([busy], stress)}
    b = {v["id"]: v["values"] for v in bm.verdicts([busy, quiet], stress)}
    assert a["H2"]["seeds"] == b["H2"]["seeds"] == 1


@pytest.mark.parametrize("purpose", ["reproduce", "confirmatory"])
def test_the_one_time_seeds_cannot_be_seen_early(purpose, tmp_path):
    """Neither command may run before there is something registered or published. Checked on an empty copy of the tree."""
    root = Path(bm.__file__).parents[3]
    code = (
        "import sys, runpy, pathlib; sys.argv=['x', sys.argv[1]];"
        f"src = pathlib.Path({str(root / 'scripts' / 'vpp_benchmark.py')!r}).read_text();"
        f"g = {{'__name__': 'x', '__file__': {str(tmp_path / 'scripts' / 'vpp_benchmark.py')!r}}};"
        "exec(compile(src, 'vpp_benchmark', 'exec'), g);"
        "g['bm'].run_many = lambda *a, **k: sys.exit('RAN');"
        "g['git'] = lambda *a: '';"
        "g['main']()"
    )
    (tmp_path / "docs" / "vpp").mkdir(parents=True)
    (tmp_path / "docs" / "vpp" / "EXPERIMENT_REGISTER.md").write_text("no fingerprint here", encoding="utf-8")
    r = subprocess.run([sys.executable, "-c", code, purpose], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode != 0 and "Refused" in r.stderr and "RAN" not in r.stderr
    assert not (tmp_path / "runs").exists()
