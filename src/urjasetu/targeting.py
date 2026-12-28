"""Where to start: rank real ESMI locations by how poor their supply was.

HONESTY NOTES
- Outage minutes and voltages are real readings at consumer sockets, for the study year. ESMI's monitors are a small
  sample chosen by volunteers and partners, so this ranks monitored locations and does not map a district's supply.
- A reading says nothing about the feeder behind it, and no location here has been assessed for an actual deployment.
- Missing minutes count as unknown, not as an outage, so a location's shares are of the minutes it reported.
"""

from __future__ import annotations

import pandas as pd

from urjasetu.feeder_twin import LOW_VOLTAGE_LIMIT_V
from urjasetu.reliability import EVENING_HOURS

MIN_COVERAGE = 0.8


def rank_locations(voltage: pd.DataFrame, info: pd.DataFrame, n_hours: int, top: int = 10) -> dict:
    """voltage: hourly rows with zone, minutes_read, minutes_out, minutes_low. info: zone, district, state.
    Poor supply means minutes with no supply or under the low-voltage limit."""
    evening = voltage[voltage.index.hour.isin(list(EVENING_HOURS))]
    all_day = voltage.groupby("zone")[["minutes_read", "minutes_out", "minutes_low"]].sum()
    eve = evening.groupby("zone")[["minutes_read", "minutes_out", "minutes_low"]].sum()
    rows = pd.DataFrame({
        "coverage": voltage.groupby("zone").size() / n_hours,
        "outage_share": all_day["minutes_out"] / all_day["minutes_read"],
        "low_voltage_share": all_day["minutes_low"] / all_day["minutes_read"],
        "evening_outage_share": eve["minutes_out"] / eve["minutes_read"],
        "evening_low_voltage_share": eve["minutes_low"] / eve["minutes_read"],
    })
    rows = rows[rows["coverage"] >= MIN_COVERAGE]
    rows["poor_supply_share"] = rows["outage_share"] + rows["low_voltage_share"]
    rows["evening_poor_supply_share"] = rows["evening_outage_share"] + rows["evening_low_voltage_share"]
    rows = rows.sort_values("evening_poor_supply_share", ascending=False)
    rows = rows.join(info.drop_duplicates("zone").set_index("zone")[["district", "state"]])
    rows["rank"] = range(1, len(rows) + 1)
    records = rows.rename_axis("location").reset_index().astype(object).where(lambda f: f.notna(), None).to_dict("records")
    median = rows[["outage_share", "low_voltage_share", "evening_poor_supply_share"]].median()
    return {
        "locations_ranked": len(rows),
        "low_voltage_limit_v": LOW_VOLTAGE_LIMIT_V,
        "median": {key: float(value) for key, value in median.items()},
        "top": records[:top],
        "pune": [r for r in records if r["district"] == "Pune"],
    }
