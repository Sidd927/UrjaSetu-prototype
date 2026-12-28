"""The evenings on show are chosen by the written rules, and the published file is what the rules give."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from urjasetu.vpp.ops import ADVERSE_SEED, DEFAULT_SEED, evenings, lessons
from urjasetu.vpp.ops.evenings import PRIMARY
from urjasetu.vpp.service import Demo, showcase

DOCS = Path(__file__).resolve().parents[2] / "docs" / "vpp"


def row(seed: int, cut: float, *, asked: int = 3, started: int = 3, net: float = -10.0) -> dict[str, Any]:
    return {"seed": seed, "event": True, PRIMARY: cut, "asked": asked, "started": started, "combined_net_inr": net}


QUIET = {"seed": 99, "event": False}


def test_the_typical_evening_is_the_one_closest_to_the_median():
    rows = [row(1, 0.0), row(2, 0.4), row(3, 0.5), row(4, 0.9), row(5, 3.0), QUIET]
    got = evenings.choose(rows, row(2026, 2.0))
    assert got["median"] == 0.5 and got["typical"]["seed"] == 3
    assert got["adverse"]["seed"] == 1 and got["favourable"]["seed"] == 2026 and got["favourable_kept"]


def test_ties_go_to_the_lowest_seed_and_the_adverse_tie_to_the_larger_loss():
    rows = [row(8, 0.6), row(7, 0.4), row(5, 0.0, net=-5.0), row(6, 0.0, net=-9.0), row(9, 1.0), row(4, 1.0)]
    got = evenings.choose(rows, row(2026, 5.0))
    assert got["median"] == 0.5 and got["typical"]["seed"] == 7
    assert got["adverse"]["seed"] == 6


def test_evenings_refused_by_the_grid_check_count_but_are_not_shown():
    refused = [row(i, 0.0, asked=0, started=0) for i in range(1, 6)]
    got = evenings.choose([*refused, row(10, 0.2), row(11, 0.6), row(12, -0.1)], row(2026, 0.7))
    assert got["median"] == 0.0  # the refused evenings pull it down
    assert got["typical"]["seed"] == 12 and got["adverse"]["seed"] == 12


def test_the_favourable_evening_loses_its_place_when_it_is_not_favourable():
    rows = [row(i, i / 10) for i in range(1, 11)]
    got = evenings.choose(rows, row(2026, 0.3))
    assert not got["favourable_kept"] and got["favourable"]["seed"] == 9


def test_standing_counts_half_of_the_ties():
    assert evenings.standing(2.0, [1.0, 2.0, 2.0, 3.0]) == pytest.approx(0.5)
    assert evenings.standing(9.0, [1.0, 2.0]) == 1.0
    assert evenings.standing(0.0, [1.0, 2.0]) == 0.0


# --- the published file ----------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def published() -> dict[str, Any]:
    return json.loads((DOCS / "results" / "demo_evenings.json").read_text(encoding="utf-8"))


def test_the_protocol_was_not_changed_after_the_run(published):
    assert hashlib.sha256((DOCS / "SCENARIO_PROTOCOL.md").read_bytes()).hexdigest() == published["protocol_sha256"]
    assert published["seeds"] == [987001, 987200] and published["evenings"] == len(published["rows"]) == 200
    assert published["label"].startswith("EXPLORATORY SYNTHETIC")


def test_the_published_choice_follows_from_the_published_rows(published):
    chosen = {k: v["row"] for k, v in published["chosen"].items()}
    got = evenings.choose(published["rows"], chosen["favourable"])
    assert {k: got[k]["seed"] for k in chosen} == {k: v["seed"] for k, v in chosen.items()}
    assert got["median"] == published["median"] and got["favourable_kept"] is published["favourable_kept"] is True
    for k, v in published["chosen"].items():
        assert v["places"] == evenings.places(chosen[k], published["rows"])
    assert published["population"] == sum(r["event"] for r in published["rows"])
    assert published["spread"] == evenings.spread(published["rows"])


def test_the_demo_opens_with_the_typical_evening(published):
    chosen = {k: v["row"]["seed"] for k, v in published["chosen"].items()}
    assert chosen == {"typical": DEFAULT_SEED, "favourable": 2026, "adverse": ADVERSE_SEED}
    assert Demo().seed == Demo().meta()["demo_seed"] == DEFAULT_SEED and showcase()["seed"] == DEFAULT_SEED
    assert {x["key"]: x["seed"] for x in Demo().meta()["evenings"]} == chosen


def test_the_three_evenings_can_be_run_again():
    script = DOCS.parents[1] / "scripts" / "vpp_evenings.py"
    r = subprocess.run([sys.executable, str(script), "--check"], capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_site_gets_the_totals_that_show_what_the_grid_check_costs(published):
    s = evenings.for_site(published)
    assert "rows" not in s and "rows_without_grid_check" not in s
    a, b = s["totals"]["with_grid_check"], s["totals"]["without_grid_check"]
    # It prevents most of the harm to a phase, and it costs energy. The site shows both.
    assert a["phase_worse_minutes"] < 0.1 * b["phase_worse_minutes"]
    assert a["delivered_kwh"] < b["delivered_kwh"] and a[PRIMARY] < b[PRIMARY]
    # An evening nobody was asked for is not always one the grid check refused.
    assert (s["nobody_asked"], s["refused_by_grid_check"], s["nobody_started"]) == (5, 4, 11)


def test_the_evenings_left_out_are_published_too(published):
    """The comparison holds the evenings on which the *forecast* asked for an event. Most of the others ran short as well."""
    m = json.loads((DOCS / "results" / "demo_evenings_missed.json").read_text(encoding="utf-8"))
    assert [r["seed"] for r in m["rows"]] == [r["seed"] for r in published["rows"]]
    old = {r["seed"]: r for r in published["rows"]}
    for r in m["rows"]:
        assert r["event"] == old[r["seed"]]["event"]
        if old[r["seed"]].get("shortage_kwh") is not None:
            assert r["shortage_kwh"] == pytest.approx(old[r["seed"]]["shortage_kwh"], abs=1e-6)
    s = m["summary"]
    assert (s["with_event"]["evenings"], s["with_event"]["short"]) == (93, 88)
    assert (s["without_event"]["evenings"], s["without_event"]["short"]) == (107, 72)
    short = [r["seed"] for r in m["rows"] if r["shortage_kwh"] > m["short_means_more_than_kwh"]]
    cuts = [old[x].get(PRIMARY) or 0.0 for x in short]
    assert s["median_cut_on_short_evenings_kwh"] == pytest.approx(float(np.median(cuts))) == 0.0
    total = sum(r["shortage_kwh"] for r in m["rows"])
    assert s["share_of_all_shortage_cut"] == pytest.approx(
        sum(r.get(PRIMARY) or 0.0 for r in published["rows"]) / total
    )
    site = evenings.for_site(published, None, m)
    assert site["all"] == s
    # Two kinds of quiet evening, so the page never quotes the rate of one for the other.
    quiet = {"high_end_short": {"evenings": 84, "short": 65}, "high_end_clear": {"evenings": 23, "short": 7}}
    assert site["quiet"] == quiet


def test_planning_for_high_demand_is_published_with_its_harm():
    m, h = (
        json.loads((DOCS / "results" / f"demo_evenings_{x}.json").read_text(encoding="utf-8"))
        for x in ("missed", "high_demand")
    )
    offered = [r for r in m["rows"] if not r["event"] and r["event_if_planned_for_high_demand"]]
    assert [r["seed"] for r in h["rows"]] == [r["seed"] for r in offered]
    s, short = h["summary"], {r["seed"]: r["shortage_kwh"] for r in offered}
    assert (s["evenings"], s["short"], s["not_short"]["evenings"]) == (84, 65, 19)
    assert s["shortage_kwh"] == pytest.approx(sum(short.values()))
    assert s["shortage_cut_kwh"] == pytest.approx(sum(r[PRIMARY] for r in h["rows"]))
    assert s["shortage_grew"] == [r["seed"] for r in h["rows"] if r[PRIMARY] < -1e-9] == [987069, 987173, 987195]
    assert s["shortage_grew_and_warned"] == 0 and s["reserve_breaches"] == 1
    about = (DOCS.parents[1] / "web/src/vpp/pages/About.tsx").read_text(encoding="utf-8")
    share = round(100 * s["shortage_cut_kwh"] / s["shortage_kwh"])
    assert f"covered {share}% of the shortage on those {s['evenings']} evenings and made it larger on 3" in about


def test_the_evenings_left_out_can_be_run_again():
    for name in ("vpp_evenings_missed.py", "vpp_evenings_high_demand.py"):
        script = DOCS.parents[1] / "scripts" / name
        r = subprocess.run([sys.executable, str(script), "--check"], capture_output=True, text=True, check=False)
        assert r.returncode == 0, r.stdout + r.stderr


def test_the_site_shows_relief_and_harm_of_single_phases(published):
    manifest = json.loads((DOCS / "results" / "demo_manifest_vpp-1.1.json").read_text(encoding="utf-8"))
    s = evenings.for_site(published, manifest)
    assert s["relieved"] == {"typical": {}, "favourable": {"A": 30}, "adverse": {}}
    assert s["settled"] == 89  # four events were refused, so they have no phase, refill or money figures
    bad = s["chosen"]["adverse"]["row"]
    phases = manifest["evenings"]["adverse"]["phase_minutes_over_100_percent"].values()
    assert bad["phase_new_over_minutes"] + bad["phase_worse_minutes"] == 30
    assert sum(p["new_over"] + p["worse_while_over"] for p in phases) == 30


# --- the closing lists -----------------------------------------------------------------------------------------------

QUIET_METRICS = {"gap_kwh_without": 2.0, "gap_kwh_with": 1.5, "delivered_kwh": 0.6, "reserve_breaches": 0, "export_kwh": 0.0,
                 "backup_harm_h": 0.0, "loss_kwh": 0.3}  # fmt: skip


def told(
    states: list[str], started: int, net: float | None = -5.0, by_transformer: bool = False, **metrics: Any
) -> dict[str, list[str]]:
    return lessons.lessons(
        QUIET_METRICS | metrics, states, started, 3.0, by_transformer, None, 0, {"net": {"combined": net}}
    )


def test_bad_news_is_said_as_plainly_as_good_news():
    fine = told(["COMPLETED", "DECLINED"], 1)
    assert any("fell from 2.00 kWh to 1.50 kWh" in x for x in fine["worked"])
    assert any("1 of the 2 homes asked did not" in x for x in fine["did_not"])
    assert any("lost ₹5.00" in x for x in fine["did_not"])
    worse = told(["COMPLETED"], 1, gap_kwh_with=2.1, reserve_breaches=1, backup_harm_h=1.5)
    text = " ".join(worse["did_not"])
    assert "made the shortage larger" in text and "below the charge" in text and "lost 1.5 hours" in text
    assert not any("shortage fell" in x or "No battery went below" in x for x in worse["worked"])


def test_energy_given_is_not_called_cover_when_the_request_was_for_single_transformers():
    """What a home gives on one transformer relieves no other, so neither 20% nor 130% says how much was covered."""
    assert any(
        "gave 20% of the 3.00 kWh requested. The rest was not covered." in x for x in told(["COMPLETED"], 1)["did_not"]
    )
    for given in (0.6, 3.9):
        bad = " ".join(told(["COMPLETED"], 1, by_transformer=True, delivered_kwh=given)["did_not"])
        assert f"gave {given:.2f} kWh and 3.00 kWh was requested. That does not show how much was covered" in bad
        assert "The rest was not covered" not in bad


def test_an_evening_without_homes_or_prices_does_not_look_like_a_success():
    none = told(["DECLINED"], 0, None, gap_kwh_with=2.0, delivered_kwh=0.0)
    assert "No home took part, so the event changed nothing." in none["did_not"]
    assert any("Prices are missing" in x for x in none["did_not"])
    assert not any("battery" in x for x in none["worked"])
    assert len(none["untested"]) == 5
