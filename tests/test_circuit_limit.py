"""Correction C-01: one call can move only the backed-up circuit. Reproduces the old overstatement, then shows it gone."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from urjasetu import pipeline as p

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from vpp_compare_circuit_limit import compare


@pytest.fixture(scope="module")
def rows():
    return compare()


def test_the_old_limit_reproduces_the_overstatement(rows):
    old = rows["rows"]["old"]
    assert old["events"] == 29 and old["events_above_the_backed_up_load"] == 28
    assert old["delivered_kwh"] == pytest.approx(15.16, abs=0.01)
    assert rows["old_events_clipped_kwh"] == pytest.approx(5.66, abs=0.01)
    assert rows["old_overstatement_factor"] > 2.5


def test_the_corrected_limit_never_moves_more_than_the_circuit_uses(rows):
    for key in ("corrected_same_target", "current"):
        r = rows["rows"][key]
        assert r["events"] > 0 and r["events_above_the_backed_up_load"] == 0
        assert r["delivered_kwh"] == r["clipped_to_the_backed_up_load_kwh"]
        assert r["reserve_breaches"] == 0
    assert rows["rows"]["corrected_same_target"]["delivered_kwh"] < 0.5 * rows["rows"]["old"]["delivered_kwh"]


def test_the_corrected_limit_is_the_default():
    r = p.run_pipeline(load="synthetic", outages="synthetic", prices="none")
    backed = {h.household_id: p.battery_params(h, p.SEED)[0] for h in r.households}
    offered = [(d.household_id, d.offered_kwh) for x in r.rounds for d in x.decisions if d.selected]
    assert offered and all(kwh <= backed[hid] + 1e-9 for hid, kwh in offered)
