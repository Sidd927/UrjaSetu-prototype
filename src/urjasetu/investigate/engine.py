"""Reading ESMI-layout files to minutes, and classifying minutes, episodes and data quality (inv-1.0).

HONESTY NOTES
- Thresholds are the registered Phase 5 ones (docs/phase5/05 A3, from the ESMI publisher's FAQ):
  - below 131 V is no supply;
  - 131 V to below 205 V is low voltage;
  - above 400 V is implausible (unknown, flagged);
  - 1 minute of no supply is a dropout (quality only), 2-15 minutes is brief, 16 or more is sustained.
  The low-voltage episode minimum (30 minutes) and the ambiguity rule are ASSUMED here.
- A blank minute is unknown, never an outage. A no-supply run that touches unknown minutes, or the as-of cut, has an
  unobserved start or end. It is reported as a lower bound when it is already sustained, and as AMBIGUOUS otherwise.
- One or two unknown minutes with no supply on both sides are bridged into one run (ASSUMED); ``bridged_min`` says
  how many minutes of the run were not observed.
- A stuck sensor (600 identical supplied readings in a row) makes those minutes SUSPECT. They count as not trusted, so
  they can neither show nor hide an interruption.
- Every derived value for an as-of time is computed from minutes before the cut only (``cut_minutes``). This is the
  lesson of P5-16: an episode that runs past the cut must look the way it looked at the cut.
- Nothing here knows the cause of an interruption, whether it was planned, or which transformer or feeder serves
  the premises. Consumer-premise voltage is not certified asset telemetry.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import pairwise
from typing import Any

import numpy as np
import pandas as pd

from ..di.config import BRIEF_MIN, FLATLINE_RUN, OBSERVED_MIN, SUSTAINED_MIN, V_IMPLAUSIBLE, V_LOW, V_NO_SUPPLY
from ..di.esmi import EXPECTED_DATA, EXPECTED_LOCATIONS, MINUTE_COLS, parse_dates
from ..outage_risk import normalise_location

MIN_PER_DAY = 1440
EV_START, EV_END = 1080, 1320            # evening window [18:00, 22:00) IST (docs/phase5/05 A2)
LOW_EPISODE_MIN = 30                     # ASSUMED: a low-voltage run this long is listed as an episode
BRIDGE_MAX = 2                           # ASSUMED: up to 2 unknown minutes between no-supply minutes join one run

# minute classes
UNKNOWN, NO_SUPPLY, LOW, NORMAL, SUSPECT = 0, 1, 2, 3, 4
# hour flags (bits)
F_DUPLICATE, F_CONFLICT, F_IMPLAUSIBLE, F_OFFLINE_MARKED = 1, 2, 4, 8
HOUR_FLAG_NAMES = {F_DUPLICATE: "DUPLICATE", F_CONFLICT: "CONFLICT", F_IMPLAUSIBLE: "IMPLAUSIBLE",
                   F_OFFLINE_MARKED: "OFFLINE_MARKED"}

EPISODE_KINDS = ("SUSTAINED", "BRIEF", "AMBIGUOUS", "DROPOUT", "LOW_VOLTAGE")
CLASSIFICATION_RULES = {
    "SUSTAINED": f"No supply (< {V_NO_SUPPLY:.0f} V) for {SUSTAINED_MIN} or more consecutive minutes.",
    "BRIEF": f"No supply for {BRIEF_MIN}-{SUSTAINED_MIN - 1} minutes with both ends observed.",
    "AMBIGUOUS": (f"No supply for under {SUSTAINED_MIN} minutes, with a start or end that touches unknown minutes "
                  "or the as-of cut. The true length cannot be told from the data."),
    "DROPOUT": "One minute of no supply with both ends observed: counted for quality only, never as an interruption.",
    "LOW_VOLTAGE": (f"Supplied but below {V_LOW:.0f} V for {LOW_EPISODE_MIN} or more consecutive minutes "
                    "(ASSUMED episode length)."),
}


def slug(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")


@dataclass
class Location:
    id: str
    name: str
    district: str
    state: str
    category: str
    connection: str
    listed_from: str | None
    listed_to: str | None
    listed_offline: bool


@dataclass
class Loaded:
    """A dataset at minute resolution: unknown minutes are NaN, implausible readings already removed."""

    start: date
    n_days: int
    locations: dict[str, Location]
    minutes: dict[str, np.ndarray]                     # id -> (n_days*1440,) volts or NaN
    hour_flags: dict[str, np.ndarray]                  # id -> (n_days*24,) bits
    stats: dict[str, dict[str, int]]                   # id -> parse counters
    file_stats: dict[str, int] = field(default_factory=dict)

    def day_iso(self, i: int) -> str:
        return (self.start + timedelta(days=i)).isoformat()

    def day_index(self, iso: str) -> int:
        return (date.fromisoformat(iso) - self.start).days


def _clean(col: str) -> str:
    return str(col).replace("\ufeff", "").strip().strip('"').strip()


def load_esmi_layout(data_csv: str, locations_csv: str, start: date, n_days: int) -> Loaded:
    """Parse text in the ESMI minute-wise and locations layouts. Untrusted input: validated, never executed.

    Rows with an unparseable date or an hour outside 0-23 are dropped and counted (BAD_TIME). Identical repeated
    (location, date, hour) rows are kept once (DUPLICATE). Repeated rows that differ make the hour unknown (CONFLICT).
    Readings above 400 V become unknown (IMPLAUSIBLE). A raw name with " [Offline]" marks that hour OFFLINE_MARKED.
    """
    header = tuple(_clean(c) for c in data_csv.split("\n", 1)[0].rstrip("\r").split(","))
    if header != EXPECTED_DATA:
        raise ValueError("not the ESMI minute-wise layout (unexpected header)")
    lheader = tuple(_clean(c) for c in locations_csv.split("\n", 1)[0].rstrip("\r").split(","))
    if lheader != EXPECTED_LOCATIONS:
        raise ValueError("not the ESMI locations layout (unexpected header)")
    df = pd.read_csv(io.StringIO(data_csv), header=None, skiprows=1, names=list(EXPECTED_DATA),
                     dtype={"Location name": str, "Date": str, "Hour": str}, keep_default_na=True)
    raw = df["Location name"].fillna("").astype(str).str.strip()
    keys = raw.map(normalise_location)
    offline = raw.str.contains(r"\[offline\]", case=False, regex=True).to_numpy()
    dates = parse_dates(df["Date"])
    hour = pd.to_numeric(df["Hour"].astype(str).str.strip(), errors="coerce")
    ok_hour = hour.notna() & (hour == np.floor(hour)) & (hour >= 0) & (hour <= 23)
    bad_time = (dates.isna() | ~ok_hour) & (keys != "")
    day = (dates - pd.Timestamp(start)).dt.days
    in_period = dates.notna() & (day >= 0) & (day < n_days)
    keep = (keys != "") & ~bad_time & in_period
    file_stats = {"rows": len(df), "bad_time_rows": int(bad_time.sum()),
                  "outside_period_rows": int(((keys != "") & ~bad_time & ~in_period).sum()),
                  "no_name_rows": int((keys == "").sum())}

    locs = pd.read_csv(io.StringIO(locations_csv), dtype=str, keep_default_na=False)
    locs.columns = [_clean(c) for c in locs.columns]
    locations: dict[str, Location] = {}
    for _, r in locs.iterrows():
        k = normalise_location(r["Location name"])
        f, t = parse_dates(pd.Series([r["From date"], r["To date"]]))
        locations[slug(k)] = Location(slug(k), k, r["District"], r["State"], r["Category"], r["Connection type"],
                                      None if pd.isna(f) else f.date().isoformat(),
                                      None if pd.isna(t) else t.date().isoformat(),
                                      bool(re.search(r"\[offline\]", r["Location name"], re.I)))
    mins = df[list(MINUTE_COLS)].apply(pd.to_numeric, errors="coerce").to_numpy(np.float64)
    minutes: dict[str, np.ndarray] = {}
    hour_flags: dict[str, np.ndarray] = {}
    stats: dict[str, dict[str, int]] = {}
    for key in sorted(set(keys[keys != ""])):
        lid = slug(key)
        if lid not in locations:                       # a data file location missing from the locations file
            locations[lid] = Location(lid, key, "unknown", "unknown", "unknown", "unknown", None, None, False)
        sel = (keys == key).to_numpy()
        st = {"bad_time_rows": int((sel & bad_time.to_numpy()).sum()), "duplicate_rows": 0, "conflict_hours": 0,
              "implausible_min": 0, "offline_marked_hours": 0, "rows": int(sel.sum())}
        m = np.full(n_days * MIN_PER_DAY, np.nan)
        fl = np.zeros(n_days * 24, np.int32)
        idx = np.flatnonzero(sel & keep.to_numpy())
        slots: dict[int, list[int]] = {}
        for i in idx:
            slots.setdefault(int(day.iloc[i]) * 24 + int(hour.iloc[i]), []).append(int(i))
        for s, rows in slots.items():
            vals = mins[rows[0]]
            if len(rows) > 1:
                if all(np.array_equal(vals, mins[j], equal_nan=True) for j in rows[1:]):
                    fl[s] |= F_DUPLICATE
                    st["duplicate_rows"] += len(rows) - 1
                else:
                    fl[s] |= F_CONFLICT
                    st["conflict_hours"] += 1
                    vals = np.full(60, np.nan)
            vals = vals.copy()
            bad = vals > V_IMPLAUSIBLE
            if bad.any():
                fl[s] |= F_IMPLAUSIBLE
                st["implausible_min"] += int(bad.sum())
                vals[bad] = np.nan
            if any(offline[j] for j in rows):
                fl[s] |= F_OFFLINE_MARKED
                st["offline_marked_hours"] += 1
            m[s * 60:(s + 1) * 60] = vals
        minutes[lid], hour_flags[lid], stats[lid] = m, fl, st
    return Loaded(start, n_days, dict(sorted(locations.items())), minutes, hour_flags, stats, file_stats)


# ------------------------------------------------------------------------------------------- minute classes

def classify(v: np.ndarray) -> np.ndarray:
    """Minute classes. A run of FLATLINE_RUN identical supplied readings becomes SUSPECT."""
    c = np.full(len(v), UNKNOWN, np.int8)
    known = ~np.isnan(v)
    c[known & (v < V_NO_SUPPLY)] = NO_SUPPLY
    c[known & (v >= V_NO_SUPPLY) & (v < V_LOW)] = LOW
    c[known & (v >= V_LOW)] = NORMAL
    supplied = known & (v >= V_NO_SUPPLY)
    for a, b in runs(supplied):
        seg = v[a:b]
        change = np.flatnonzero(np.diff(seg) != 0) + 1
        bounds = np.concatenate(([0], change, [len(seg)]))
        for s, e in pairwise(bounds):
            if e - s >= FLATLINE_RUN:
                c[a + s:a + e] = SUSPECT
    return c


def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) of each run of True."""
    if not len(mask):
        return []
    d = np.diff(np.concatenate(([0], mask.astype(np.int8), [0])))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist(), strict=True))


def _evening_minutes(a: int, b: int) -> int:
    mod = np.arange(a, b) % MIN_PER_DAY
    return int(((mod >= EV_START) & (mod < EV_END)).sum())


def episodes(v: np.ndarray, c: np.ndarray | None = None) -> list[dict[str, Any]]:
    """Episodes in minute index space. ``v`` must already be cut at the as-of time."""
    c = classify(v) if c is None else c
    n = len(c)
    out: list[dict[str, Any]] = []
    ns = c == NO_SUPPLY
    bridge = np.zeros(n, bool)                       # short unknown gaps with no supply on both sides
    for a, b in runs(c == UNKNOWN):
        if b - a <= BRIDGE_MAX and a > 0 and b < n and ns[a - 1] and ns[b]:
            bridge[a:b] = True
    for a, b in runs(ns | bridge):
        length = b - a
        bridged = int(bridge[a:b].sum())
        open_start = a == 0 or c[a - 1] in (UNKNOWN, SUSPECT)
        open_end = b == n or c[b] in (UNKNOWN, SUSPECT)
        touches = open_start or open_end
        if length >= SUSTAINED_MIN:
            kind, conf = "SUSTAINED", ("lower bound" if touches else "complete")
        elif touches:
            kind, conf = "AMBIGUOUS", "ambiguous"
        elif length >= BRIEF_MIN:
            kind, conf = "BRIEF", "complete"
        else:
            kind, conf = "DROPOUT", "complete"
        out.append({"kind": kind, "start": a, "end": b, "minutes": length, "confidence": conf,
                    "open_start": bool(open_start), "open_end": bool(open_end), "bridged_min": bridged,
                    "evening_minutes": _evening_minutes(a, b)})
    for a, b in runs(c == LOW):
        if b - a >= LOW_EPISODE_MIN:
            seg = v[a:b]
            out.append({"kind": "LOW_VOLTAGE", "start": a, "end": b, "minutes": b - a, "confidence": "complete",
                        "open_start": False, "open_end": False, "bridged_min": 0,
                        "evening_minutes": _evening_minutes(a, b),
                        "min_v": float(np.min(seg)), "mean_v": round(float(np.mean(seg)), 1)})
    out.sort(key=lambda e: (e["start"], e["kind"]))
    return out


def cut_minutes(v: np.ndarray, cut_day: int) -> np.ndarray:
    """The minutes known at the as-of cut: days before ``cut_day`` only."""
    return v[: cut_day * MIN_PER_DAY]


@dataclass
class DayStats:
    trusted_min: np.ndarray
    suspect_min: np.ndarray
    no_supply_min: np.ndarray
    low_min: np.ndarray
    ev_supplied_min: np.ndarray
    ev_low_min: np.ndarray
    flags: np.ndarray                                  # OR of hour flags per day


def day_stats(v: np.ndarray, c: np.ndarray, hour_flags: np.ndarray) -> DayStats:
    nd = len(v) // MIN_PER_DAY
    cc = c[: nd * MIN_PER_DAY].reshape(nd, MIN_PER_DAY)
    ev = np.zeros(MIN_PER_DAY, bool)
    ev[EV_START:EV_END] = True
    trusted = np.isin(cc, (NO_SUPPLY, LOW, NORMAL))
    supplied = np.isin(cc, (LOW, NORMAL))
    fl = np.bitwise_or.reduce(hour_flags[: nd * 24].reshape(nd, 24), axis=1) if nd else np.zeros(0, np.int32)
    return DayStats(trusted.sum(1), (cc == SUSPECT).sum(1), (cc == NO_SUPPLY).sum(1), (cc == LOW).sum(1),
                    (supplied & ev).sum(1), ((cc == LOW) & ev).sum(1), fl)


def observed_days(ds: DayStats) -> np.ndarray:
    return ds.trusted_min >= OBSERVED_MIN
