"""Offline tests for weather helpers: no network calls."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pandas as pd

from urjasetu import weather


def test_geocode_picks_result_in_the_right_state():
    results = [{"admin1": "Bihar", "latitude": 1.0}, {"admin1": "Maharashtra", "latitude": 2.0}]
    assert weather.pick_geocode_result(results, "maharashtra")["latitude"] == 2.0
    assert weather.pick_geocode_result(results, "Kerala") is None


def test_state_label_variants_are_understood():
    results = [{"admin1": "Uttarakhand", "latitude": 3.0}, {"admin1": "Chandigarh", "latitude": 4.0}]
    assert weather.pick_geocode_result(results, "Uttaranchal/Uttarakhand")["latitude"] == 3.0
    assert weather.pick_geocode_result(results, "Chandigarh (UT)")["latitude"] == 4.0


def test_cached_archive_only_fetches_once(tmp_path, monkeypatch):
    calls = []

    def fake_fetch(lat, lon, start, end):
        calls.append(1)
        return pd.DataFrame({"temp_c": [30.0]}, index=pd.to_datetime(["2019-01-01 00:00"]))

    monkeypatch.setattr(weather, "fetch_archive", fake_fetch)
    monkeypatch.setattr(weather.time, "sleep", lambda s: None)
    first = weather.cached_archive("Pune", 18.5, 73.8, "2019-01-01", "2019-01-02", tmp_path)
    second = weather.cached_archive("Pune", 18.5, 73.8, "2019-01-01", "2019-01-02", tmp_path)
    assert len(calls) == 1
    assert second["temp_c"].iloc[0] == first["temp_c"].iloc[0]
