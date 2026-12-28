"""Test the assumption behind the ESMI 2019 Jul-Dec hour recovery, using 2019 Jan-Jun, whose Hour column is valid.

The Jul-Dec Hour column is all zeros, so the converter takes hour = row position for location-days with
exactly 24 rows. Four checks:
1. In the valid file, how often does row position equal the true hour?
2. In Jul-Dec, is voltage continuous from Min 59 of one row to Min 0 of the next, as in valid files?
3. Does the recovered time-of-day outage profile match the valid file's?
4. Are 24-row days representative of the whole file? They are not, so scripts/prepare_esmi.py leaves this file
   out by default: hour order is sound, but the filter removes outage-heavy days.

Run:
    python scripts/validate_esmi_hours.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path(__file__).resolve().parent.parent / "dataverse_files"
MINUTES = [f"Min {i}" for i in range(60)]


def selection_bias(name: str) -> str:
    """Outage-hour rate of all rows against the 24-row days the recovery would keep."""
    d = pd.read_csv(SRC / name, low_memory=False)
    d.columns = [c.strip() for c in d.columns]
    outage = (d[MINUTES].apply(pd.to_numeric, errors="coerce") < 1).any(axis=1)
    n = d.groupby(["Location name", "Date"], sort=False)["Date"].transform("size")
    return f"all rows {outage.mean():.3f}, 24-row days {outage[n == 24].mean():.3f}, other days {outage[n != 24].mean():.3f}"


def load(name: str) -> pd.DataFrame:
    d = pd.read_csv(SRC / name, low_memory=False)
    d.columns = [c.strip() for c in d.columns]
    d[MINUTES] = d[MINUTES].apply(pd.to_numeric, errors="coerce")
    g = d.groupby(["Location name", "Date"], sort=False)
    d["pos"] = g.cumcount()
    d["n"] = g["Date"].transform("size")
    return d[d["n"] == 24]


def continuity(d: pd.DataFrame) -> tuple[float, float]:
    """Mean absolute voltage jump and correlation across consecutive rows of the same location-day."""
    keys = ["Location name", "Date", "pos"]
    nxt = d[keys + ["Min 0"]].assign(pos=d["pos"] - 1).rename(columns={"Min 0": "next_min_0"})
    pairs = d[keys + ["Min 59"]].merge(nxt, on=keys)
    x, y = pairs["Min 59"].to_numpy(), pairs["next_min_0"].to_numpy()
    m = ~np.isnan(x) & ~np.isnan(y)
    return float(np.mean(np.abs(x[m] - y[m]))), float(np.corrcoef(x[m], y[m])[0, 1])


def main() -> None:
    valid = load("ESMI voltage data 2019 Jan-June.csv")
    recovered = load("ESMI voltage data 2019 July-Dec.csv")
    reference = load("ESMI minute-wise voltage data 2018 Sep-Dec.csv")

    print(f"1. Row position == true hour (valid file): {(valid['pos'] == valid['Hour']).mean():.3%} of rows")
    jump, corr = continuity(recovered)
    ref_jump, ref_corr = continuity(reference)
    print(f"2. Hour-to-hour continuity: Jul-Dec mean jump {jump:.2f} V, corr {corr:.3f}; "
          f"valid 2018 Sep-Dec reference {ref_jump:.2f} V, corr {ref_corr:.3f}")
    out_valid = (valid[MINUTES] < 1).any(axis=1).groupby(valid["Hour"]).mean()
    out_rec = (recovered[MINUTES] < 1).any(axis=1).groupby(recovered["pos"]).mean()
    print(f"3. Time-of-day outage profile correlation, Jul-Dec vs Jan-Jun: {np.corrcoef(out_valid, out_rec)[0, 1]:.3f}")

    print(f"4. Outage-hour rate, Jul-Dec: {selection_bias('ESMI voltage data 2019 July-Dec.csv')}")
    print(f"   Same filter on valid Jan-Jun: {selection_bias('ESMI voltage data 2019 Jan-June.csv')}")


if __name__ == "__main__":
    main()
