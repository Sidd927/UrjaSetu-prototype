"""Convert every ESMI minute-wise voltage CSV in dataverse_files/ into one hourly outage table with temperature.

Output: data/esmi/hourly_outages.csv (columns: timestamp, zone, outage, temp_c). Git-ignored.
Weather comes from Open-Meteo's archive per district; needs network once, then uses the cache in data/weather/.
Prints time-ordered evaluations on this REAL data, with and without temperature.

The 2019 Jul-Dec file is left out by default. Its Hour column is corrupted, so hours can only be recovered from
row order on location-days with exactly 24 rows, and those days are biased towards good supply: outage rate 0.115
against 0.174 for all its rows (see scripts/validate_esmi_hours.py). --include-recovered-hours opts back in.

Run:
    python scripts/prepare_esmi.py [--src dataverse_files] [--test-days 90] [--no-weather] [--include-recovered-hours]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu.outage_risk import FEATURES, esmi_minutewise_to_hourly, evaluate, normalise_location
from urjasetu.weather import cached_archive, geocode_district

ROOT = Path(__file__).resolve().parent.parent
RECOVERED_HOURS_FROM = pd.Timestamp("2019-07-01")
WEATHER_START, WEATHER_END = "2014-10-22", "2019-12-31"  # fixed, so options never invalidate the weather cache


def attach_weather(hourly: pd.DataFrame, src: Path, cache: Path) -> pd.DataFrame:
    """Add temp_c by joining each location to its district's hourly archive temperature."""
    loc = pd.read_csv(src / "ESMI location information.csv")
    loc["zone"] = loc["Location name"].map(normalise_location)
    loc = loc.drop_duplicates("zone")[["zone", "District", "State"]].dropna()
    temps, missed, failed = [], [], []
    for district, state in sorted(set(zip(loc["District"], loc["State"], strict=True))):
        where = geocode_district(district, state)
        if where is None:
            missed.append(f"{district}, {state}")
            continue
        try:
            w = cached_archive(f"{district}_{state}", *where, WEATHER_START, WEATHER_END, cache)[["temp_c"]].copy()
        except requests.RequestException as err:  # e.g. daily rate limit: rerun later, the cache keeps what we have
            failed.append(f"{district}: {type(err).__name__}")
            continue
        w["District"], w["State"] = district, state
        temps.append(w)
    print(f"weather: {len(temps)} districts ready; not geocoded: {missed or 'none'}; fetch failed: {failed or 'none'}", flush=True)
    t = pd.concat(temps).rename_axis("timestamp").reset_index()
    t = t.merge(loc, on=["District", "State"])[["timestamp", "zone", "temp_c"]]
    merged = hourly.drop(columns="temp_c").rename_axis("timestamp").reset_index().merge(t, on=["timestamp", "zone"], how="left")
    print(f"weather: {merged.temp_c.notna().mean():.1%} of location-hours have temperature", flush=True)
    return merged.set_index("timestamp").sort_index()[["zone", "outage", "temp_c"]]


def show(title: str, metrics: dict) -> None:
    print(f"\n{title}\n{json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in metrics.items()}, indent=1)}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "dataverse_files"))
    ap.add_argument("--test-days", type=int, default=90)
    ap.add_argument("--out", default=str(ROOT / "data" / "esmi" / "hourly_outages.csv"),
                    help="a NEW file outside protected paths (never overwritten; move an old one aside to regenerate)")
    ap.add_argument("--no-weather", action="store_true")
    ap.add_argument("--include-recovered-hours", action="store_true")
    args = ap.parse_args()
    from urjasetu.lab.safe_io import OutputExistsError, check_not_protected

    check_not_protected(Path(args.out))  # fail fast, before minutes of processing
    for p in (Path(args.out), Path(f"{args.out}.MANIFEST.json")):
        if os.path.lexists(p):
            raise OutputExistsError(f"{p} exists; derived data is never overwritten (move it aside to regenerate)")

    files = sorted(Path(args.src).glob("ESMI*voltage data*.csv"))
    if not files:
        sys.exit(f"no ESMI voltage CSVs found in {args.src}")
    frames = []
    for f in files:
        df = esmi_minutewise_to_hourly(str(f))
        print(f"{f.name}: {len(df):,} location-hours, {df.zone.nunique()} locations", flush=True)
        frames.append(df)
    hourly = pd.concat(frames)
    hourly = hourly[~hourly.set_index("zone", append=True).index.duplicated()].sort_index()
    if not args.include_recovered_hours:
        dropped = hourly.index >= RECOVERED_HOURS_FROM
        print(f"left out {dropped.sum():,} recovered-hour rows from 2019 Jul-Dec", flush=True)
        hourly = hourly[~dropped]
    if not args.no_weather:
        hourly = attach_weather(hourly, Path(args.src), ROOT / "data" / "weather")
    out = Path(args.out)
    from urjasetu.lab.safe_io import write_new_file

    write_new_file(out, hourly.rename_axis("timestamp").to_csv())  # never overwrites; protected paths refused
    print(f"\nwrote {out}: {len(hourly):,} rows, {hourly.zone.nunique()} locations, "
          f"{hourly.index.min()} -> {hourly.index.max()}, outage-hour rate {hourly.outage.mean():.3f}", flush=True)

    show(f"REAL data, last {args.test_days} days held out, WITH temperature:", evaluate(hourly, test_days=args.test_days))
    no_temp = [f for f in FEATURES if f != "temp_c"]
    show("Same split, WITHOUT temperature:", evaluate(hourly, test_days=args.test_days, features=no_temp))


if __name__ == "__main__":
    main()
