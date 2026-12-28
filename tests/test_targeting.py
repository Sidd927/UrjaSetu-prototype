"""Ranking real ESMI locations: the shares must be of minutes reported, and thin records must not rank."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pandas as pd

from urjasetu.targeting import rank_locations

INDEX = pd.date_range("2019-01-01", periods=48, freq="h")
INFO = pd.DataFrame({"zone": ["good", "bad", "thin"], "district": ["Pune", "Sitapur", "Agra"], "state": ["MH", "UP", "UP"]})


def rows(zone, read, out, low, hours=INDEX):
    return pd.DataFrame({"zone": zone, "mean_v": 230.0, "minutes_read": read, "minutes_out": out, "minutes_low": low}, index=hours)


def ranked():
    return rank_locations(pd.concat([rows("good", 60, 0, 0), rows("bad", 30, 15, 15), rows("thin", 60, 60, 0, INDEX[:5])]), INFO, len(INDEX))


def test_worst_evening_supply_ranks_first_and_shares_are_of_minutes_read():
    top = ranked()["top"][0]
    assert top["location"] == "bad" and top["rank"] == 1
    assert top["outage_share"] == 0.5 and top["low_voltage_share"] == 0.5


def test_a_thinly_recorded_location_does_not_rank():
    assert "thin" not in [r["location"] for r in ranked()["top"]]


def test_pune_locations_are_listed_with_their_rank():
    assert [(r["location"], r["rank"]) for r in ranked()["pune"]] == [("good", 2)]
