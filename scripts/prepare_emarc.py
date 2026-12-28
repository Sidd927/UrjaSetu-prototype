"""Build a REAL-load pseudo-feeder from Prayas eMARC whole-home meters, with real weather, and evaluate the forecast.

Input:  data/emarc/raw/{load_blocks.csv, info.xlsx} (doi:10.7910/DVN/YJ5SP1, CC0).
Output: data/emarc/feeder_hourly.csv and homes_hourly.csv (per meter). Needs network once for weather, then uses the cache.

Run:
    python scripts/prepare_emarc.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu.forecast import evaluate, load_emarc_feeder
from urjasetu.lab.safe_io import write_new_file
from urjasetu.measurement import load_emarc_homes
from urjasetu.weather import cached_archive

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "emarc" / "raw"
PUNE = (18.5204, 73.8567)
LOCKDOWN_START = pd.Timestamp("2020-03-22")  # India's first COVID curfew: household load shifts abruptly


def main() -> None:
    load = load_emarc_feeder(str(RAW / "load_blocks.csv"), str(RAW / "info.xlsx"))
    start, end = load.index.min().date().isoformat(), load.index.max().date().isoformat()
    weather = cached_archive("pune", *PUNE, start, end, ROOT / "data" / "weather")
    feeder = load.join(weather)
    out = ROOT / "data" / "emarc" / "feeder_hourly.csv"
    write_new_file(out, feeder.to_csv())  # never overwrites; move an old file aside to regenerate
    print(f"wrote {out}: {len(feeder):,} hours, {feeder.net_load_kw.notna().mean():.1%} with load, "
          f"homes reporting {feeder.homes_reporting.min():.0f}-{feeder.homes_reporting.max():.0f}, {start} -> {end}")
    print(feeder.groupby(feeder.index.hour).net_load_kw.mean().round(1).to_dict())

    homes = load_emarc_homes(str(RAW / "load_blocks.csv"), str(RAW / "info.xlsx"))
    write_new_file(ROOT / "data" / "emarc" / "homes_hourly.csv", homes.to_csv())
    print(f"wrote homes_hourly.csv: {homes.shape[1]} meters, {homes.notna().mean().mean():.1%} of meter-hours present")

    pre = feeder[feeder.index < LOCKDOWN_START]
    print("\nREAL load, real reanalysis weather. Pre-lockdown, last 90 days held out:")
    print(json.dumps(evaluate(pre, test_days=90), indent=1))
    print("\nLast 14 days of May 2019 held out (the demo's period):")
    print(json.dumps(evaluate(feeder[feeder.index < "2019-06-01"], test_days=14), indent=1))
    print("\nLockdown stress test, trained before it, scored from 22 Mar 2020 on:")
    print(json.dumps(evaluate(feeder, test_days=(feeder.index.max() - LOCKDOWN_START).days), indent=1))


if __name__ == "__main__":
    main()
