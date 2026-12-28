"""Test savings measurement on REAL meters: does it raise false alarms, and does it recover a known effect?

Input:  data/emarc/homes_hourly.csv (from scripts/prepare_emarc.py).
Output: data/emarc/measurement_validation.json, shown by the demo, API and console. Takes a few minutes.
Dates stop before India's COVID lockdown, when household load changed abruptly.

Run:
    python scripts/validate_measurement.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu.measurement import validate_method
from urjasetu.pipeline import EMARC_HOMES, MEASUREMENT_VALIDATION


def main() -> None:
    meters = pd.read_csv(EMARC_HOMES, index_col=0, parse_dates=True)
    results = validate_method(meters[meters.index < "2020-03-22"])
    from urjasetu.lab.safe_io import write_new_file

    write_new_file(MEASUREMENT_VALIDATION, json.dumps(results, indent=1))  # never overwrites
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
