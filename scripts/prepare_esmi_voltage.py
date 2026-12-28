"""Hourly real voltage and minute counts for the study year, from the raw ESMI files, and the ranking of locations.

Output: data/esmi/hourly_voltage.csv (head voltage for the feeder twin) and data/reliability/targeting.json.
Takes a few minutes.

Run:
    python scripts/prepare_esmi_voltage.py [--src dataverse_files]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu.outage_risk import esmi_minutewise_to_voltage, normalise_location
from urjasetu.pipeline import ESMI_VOLTAGE, TARGETING
from urjasetu.targeting import rank_locations

ROOT = Path(__file__).resolve().parent.parent
START, END = pd.Timestamp("2018-07-01"), pd.Timestamp("2019-06-30 23:00")
FILES = ("ESMI minute-wise voltage data 2018 June-Aug.csv", "ESMI minute-wise voltage data 2018 Sep-Dec.csv", "ESMI voltage data 2019 Jan-June.csv")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "dataverse_files"))
    args = ap.parse_args()
    src = Path(args.src)

    frames = [esmi_minutewise_to_voltage(str(src / name)) for name in FILES]
    hourly = pd.concat(frames)
    hourly = hourly[(hourly.index >= START) & (hourly.index <= END)]
    from urjasetu.lab.safe_io import write_new_file

    write_new_file(ESMI_VOLTAGE, hourly.rename_axis("timestamp").to_csv())  # never overwrites
    print(f"wrote {ESMI_VOLTAGE}: {len(hourly):,} rows, {hourly.zone.nunique()} locations", flush=True)

    loc = pd.read_csv(src / "ESMI location information.csv")
    info = pd.DataFrame({"zone": loc["Location name"].map(normalise_location), "district": loc["District"], "state": loc["State"]})
    ranked = rank_locations(hourly, info, len(pd.date_range(START, END, freq="h")))
    ranked.update(start=str(START.date()), end=str(END.date()))
    write_new_file(TARGETING, pd.Series(ranked).to_json(indent=1))
    print(f"wrote {TARGETING}: {ranked['locations_ranked']} locations ranked", flush=True)


if __name__ == "__main__":
    main()
