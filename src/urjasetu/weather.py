"""Historical hourly weather from Open-Meteo (free, no key, CC BY 4.0), cached on disk.

Archive values are REANALYSIS observations. Using them as model inputs stands in for a weather forecast,
so day-ahead load scores built on them are somewhat optimistic compared with a live forecast.
"""

from __future__ import annotations

import contextlib
import re
import time
from pathlib import Path
from typing import Any, cast

import pandas as pd
import requests

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY_VARS = "temperature_2m,shortwave_radiation,cloud_cover"


# ESMI district names the geocoder does not know, mapped to the district's main town. Weather is regional, so
# the town stands in for the district.
DISTRICT_ALIASES = {
    "Anantpur": "Anantapur", "Barabanki": "Bara Banki", "Central Delhi": "New Delhi", "Chamoli": "Gopeshwar",
    "East Delhi": "New Delhi", "East Godavari": "Kakinada", "Gautam Buddh Nagar": "Noida",
    "Gurgaon": "Gurugram", "Hoshangabad": "Narmadapuram", "Kamrup Metro": "Guwahati", "Kancheepuram": "Kanchipuram",
    "Mumbai Suburban District": "Mumbai", "North 24 Parganas": "Barasat", "North East Delhi": "New Delhi",
    "North Goa": "Panaji", "North West Delhi": "New Delhi", "Prakasam": "Ongole", "Rangareddy": "Hyderabad",
    "Sahibzada Ajit Singh Nagar": "Mohali", "Salcete": "Margao", "South Delhi": "New Delhi", "South Goa": "Margao",
    "South West Delhi": "New Delhi", "Thiruvallur": "Tiruvallur", "West Delhi": "New Delhi",
}


def state_names(state: str) -> set[str]:
    """ESMI state labels can hold variants: "Uttaranchal/Uttarakhand", "Chandigarh (UT)"."""
    return {re.sub(r"\s*\(.*?\)", "", part).strip().lower() for part in state.split("/")}


def pick_geocode_result(results: list[dict], state: str) -> dict | None:
    """Prefer a match in the right state: Indian district names repeat across states."""
    names = state_names(state)
    for r in results:
        if str(r.get("admin1", "")).strip().lower() in names:
            return r
    return None


def geocode_district(district: str, state: str) -> tuple[float, float] | None:
    """Latitude and longitude of a district, or None when no result falls in the given state."""
    alias = DISTRICT_ALIASES.get(district.strip())
    name = alias or re.sub(r"\s+(Urban|Rural|City|District)$", "", district.strip(), flags=re.I)
    resp = requests.get(GEOCODE_URL, params={"name": name, "count": "20", "country_code": "IN"}, timeout=30)
    resp.raise_for_status()
    results = resp.json().get("results") or []
    # An alias is hand-checked, so if the geocoder files it under another state label, trust the top result.
    hit = pick_geocode_result(results, state) or (results[0] if alias and results else None)
    return (hit["latitude"], hit["longitude"]) if hit else None


def fetch_archive(lat: float, lon: float, start: str, end: str, retries: int = 3) -> pd.DataFrame:
    """Hourly temp_c, ghi_wm2 and cloud_pct in India local time, matching ESMI and eMARC timestamps."""
    for attempt in range(retries):
        resp = requests.get(
            ARCHIVE_URL,
            params=cast(dict[str, Any], {
                "latitude": lat, "longitude": lon, "start_date": start, "end_date": end,
                "hourly": HOURLY_VARS, "timezone": "Asia/Kolkata",
            }),
            timeout=120,
        )
        if resp.status_code == 429 and attempt < retries - 1:
            time.sleep(65)  # per-minute rate limit: wait for the window to reset
            continue
        resp.raise_for_status()
        h = resp.json()["hourly"]
        return pd.DataFrame(
            {"temp_c": h["temperature_2m"], "ghi_wm2": h["shortwave_radiation"], "cloud_pct": h["cloud_cover"]},
            index=pd.to_datetime(h["time"]),
        )
    raise RuntimeError("Open-Meteo rate limit: retries exhausted")


def cached_archive(key: str, lat: float, lon: float, start: str, end: str, cache_dir: str | Path) -> pd.DataFrame:
    """fetch_archive with a per-location CSV cache, so reruns need no network."""
    path = Path(cache_dir) / f"{re.sub(r'[^a-z0-9]+', '_', key.lower())}_{start}_{end}.csv"
    if path.exists():
        return pd.read_csv(path, index_col=0, parse_dates=True)
    df = fetch_archive(lat, lon, start, end)
    from urjasetu.lab.safe_io import OutputExistsError, write_new_file

    # A cache entry is written once, exclusively; protected paths are refused. If another process wrote it
    # concurrently, theirs is kept.
    with contextlib.suppress(OutputExistsError):
        write_new_file(path, df.to_csv(), manifest=False)
    time.sleep(1.5)  # stay well inside the free tier's rate limit
    return df
