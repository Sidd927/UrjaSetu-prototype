"""Seeded SYNTHETIC fixture in the Prayas ESMI file layout, for the reliability investigation workbench (inv-1.0).

HONESTY NOTES
- SYNTHETIC: every location, name, reading and gap here comes from ``FIXTURE_SEED``. It is not ESMI data, not utility
  data and not any real premises. The dates (June-July 2025) lie outside any ESMI period (described as 2014-2018) on
  purpose, so the fixture cannot be mistaken for a slice of the real dataset.
- The layout follows the ESMI v2.0 minute-wise files as registered in docs/phase5/03 §5. That covers the columns,
  dd-mm-yyyy dates, one row per hour and the " [Offline]" name suffix. The district, state, category and
  connection-type words are ASSUMED placeholders.
- The fixture is built so that the problems the workbench must handle all occur:
  - gaps, zero readings that touch a gap, and a monitor that stops logging part-way through an interruption;
  - a stuck sensor and a retired monitor;
  - conflicting and identical duplicate rows;
  - implausible spikes, bad timestamps and a late-starting monitor.
  Rates are stationary over the five weeks. Nothing is tuned to make one ranking method win; the comparison in the
  workbench is computed, not written in.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

FIXTURE_SEED = 20_261_224
FIXTURE_VERSION = "inv-fixture-1"
PERIOD_START = date(2025, 6, 2)          # a Monday
N_DAYS = 35                              # five weeks: 2025-06-02 .. 2025-07-06
DISTRICTS = ("Synthetic District A", "Synthetic District B", "Synthetic District C")
STATE = "Synthetic State"


@dataclass(frozen=True)
class Profile:
    """How one synthetic monitor behaves. Rates are per day; voltages in volts."""

    name: str
    district: int
    category: str
    connection: str
    sust_rate: float = 0.1
    evening_mult: float = 1.0
    brief_rate: float = 0.1
    v_base: float = 236.0
    ev_drop: float = 6.0
    missing_hour_p: float = 0.01
    first_day: int = 0
    long_events: tuple[tuple[int, int, int], ...] = ()       # (day, start minute, minutes)
    flatline_days: tuple[int, int] | None = None            # [from, to] inclusive
    offline_from: int | None = None                         # rows renamed "[Offline]" from this day ...
    offline_last: int | None = None                         # ... and absent after this day
    conflict_hours: int = 0
    duplicate_hours: int = 0
    implausible_min: int = 0
    bad_time_rows: int = 0
    outage_blank_p: float = 0.0                             # monitor stops logging part-way through an interruption
    note: str = ""


PROFILES: tuple[Profile, ...] = (
    Profile("SYN Site 01", 0, "Urban", "Domestic", 0.02, 1.0, 0.1, 237, 6, note="steady supply"),
    Profile("SYN Site 02", 0, "Urban", "Domestic", 0.25, 4.0, 0.2, 232, 10, note="repeated evening interruptions"),
    Profile("SYN Site 03", 1, "Peri-urban", "Domestic", 0.06, 1.5, 0.2, 221, 22, note="chronic evening low voltage"),
    Profile("SYN Site 04", 1, "Peri-urban", "Commercial", 0.04, 1.0, 1.3, 234, 8, note="many brief interruptions"),
    Profile("SYN Site 05", 2, "Rural", "Domestic", 0.03, 1.0, 0.2, 230, 9,
            long_events=((23, 840, 410),), note="one long interruption"),
    Profile("SYN Site 06", 2, "Rural", "Domestic", 0.15, 2.0, 0.2, 229, 10, offline_from=18, offline_last=20,
            note="monitor retired by the source"),
    Profile("SYN Site 07", 0, "Urban", "Commercial", 0.10, 1.5, 0.2, 233, 8, flatline_days=(14, 22),
            note="stuck sensor"),
    Profile("SYN Site 08", 1, "Peri-urban", "Domestic", 0.20, 2.0, 0.6, 228, 12, missing_hour_p=0.42,
            note="patchy feed"),
    Profile("SYN Site 09", 2, "Rural", "Domestic", 0.15, 2.0, 0.3, 227, 12, conflict_hours=4, duplicate_hours=6,
            note="duplicate and conflicting rows"),
    Profile("SYN Site 10", 2, "Rural", "Agricultural", 0.30, 0.6, 0.3, 226, 8, note="frequent daytime interruptions"),
    Profile("SYN Site 11", 1, "Peri-urban", "Domestic", 0.08, 2.0, 0.3, 231, 11, outage_blank_p=0.75,
            note="monitor stops logging during interruptions"),
    Profile("SYN Site 12", 0, "Urban", "Commercial", 0.015, 1.0, 0.1, 238, 5, note="steady supply"),
    Profile("SYN Site 13", 1, "Peri-urban", "Domestic", 0.07, 1.5, 0.2, 233, 9, implausible_min=40,
            note="implausible spikes"),
    Profile("SYN Site 14", 0, "Urban", "Domestic", 0.12, 2.0, 0.2, 232, 9, first_day=10,
            note="monitor installed later"),
    Profile("SYN Site 15", 2, "Rural", "Domestic", 0.10, 1.5, 0.3, 225, 17, outage_blank_p=0.25,
            note="low voltage; some interruptions not fully logged"),
    Profile("SYN Site 16", 1, "Peri-urban", "Domestic", 0.15, 3.0, 0.2, 231, 10, bad_time_rows=12,
            note="bad timestamps"),
)

MINUTES = np.arange(1440)
EVENING = (MINUTES >= 1080) & (MINUTES < 1320)
_EVENING_SHAPE = np.exp(-(((MINUTES - 1200) / 95.0) ** 2))
_DAY_SHAPE = 2.0 * np.sin((MINUTES - 360) / 1440 * 2 * np.pi)


@dataclass(frozen=True)
class Fixture:
    data_csv: str
    locations_csv: str
    seed: int
    version: str = FIXTURE_VERSION

    @property
    def data_sha256(self) -> str:
        return hashlib.sha256(self.data_csv.encode()).hexdigest()

    @property
    def locations_sha256(self) -> str:
        return hashlib.sha256(self.locations_csv.encode()).hexdigest()


def _day_minutes(p: Profile, rng: np.random.Generator, day: int) -> np.ndarray:
    """One day of readings (V, NaN for a blank cell) before rows are dropped."""
    v = p.v_base - p.ev_drop * _EVENING_SHAPE + _DAY_SHAPE + rng.normal(0.0, 2.5, 1440)
    v = np.round(v)
    weights = np.where(EVENING, p.evening_mult, 1.0)
    weights = weights / weights.sum()
    events: list[tuple[int, int]] = []
    for _ in range(rng.poisson(p.sust_rate)):
        start = int(rng.choice(1440, p=weights))
        events.append((start, int(np.clip(round(rng.lognormal(np.log(45.0), 0.8)), 16, 360))))
    for _ in range(rng.poisson(p.brief_rate)):
        events.append((int(rng.choice(1440, p=weights)), int(rng.integers(2, 16))))
    for start, dur in events:
        v[start:start + dur] = 0.0
        if p.outage_blank_p and rng.random() < p.outage_blank_p:
            # the monitor logs a few zero minutes, then nothing until supply returns: the length is unknowable
            v[start + int(rng.integers(1, 6)):start + dur] = np.nan
    for _ in range(rng.poisson(0.3)):                       # one-minute dropouts: quality only
        v[int(rng.integers(0, 1440))] = 0.0
    for d, start, dur in p.long_events:
        if d == day:
            v[start:start + dur] = 0.0
    blank = rng.random(1440) < 0.002                        # scattered blank cells
    v[blank] = np.nan
    if p.flatline_days and p.flatline_days[0] <= day <= p.flatline_days[1]:
        v[:] = 228.0                                         # a stuck reading hides whatever happened
    return v


def _format(prefixes: list[str], rows: list[np.ndarray]) -> list[str]:
    """CSV lines: whole volts, a blank cell for an unknown minute."""
    if not rows:
        return []
    m = np.vstack(rows)
    whole = np.where(np.isnan(m), 0.0, m).astype(np.int64).astype(str)    # in memory; nothing is written here
    cells = np.where(np.isnan(m), "", whole)
    return [f"{p}," + ",".join(r) for p, r in zip(prefixes, cells.tolist(), strict=True)]


def build_fixture(seed: int = FIXTURE_SEED) -> Fixture:
    """The whole fixture as CSV text in the ESMI minute-wise and locations layouts. Deterministic for a seed."""
    rng = np.random.default_rng(seed)
    header = "Location name,Date,Hour," + ",".join(f"Min {i}" for i in range(60))
    pre: list[str] = []
    mats: list[np.ndarray] = []
    xpre: list[str] = []
    xmats: list[np.ndarray] = []
    loc_rows = ["Location name,From date,To date,District,State,Category,Connection type"]
    for p in PROFILES:
        prng = np.random.default_rng(rng.integers(0, 2**63))
        last = p.offline_last if p.offline_last is not None else N_DAYS - 1
        data_rows: list[tuple[str, str, int, np.ndarray]] = []
        for day in range(N_DAYS):
            v = _day_minutes(p, prng, day)                   # drawn every day, so profiles stay aligned in time
            if day < p.first_day or day > last:
                continue
            d = PERIOD_START + timedelta(days=day)
            dstr = d.strftime("%d-%m-%Y")
            name = p.name + (" [Offline]" if p.offline_from is not None and day >= p.offline_from else "")
            for h in range(24):
                if prng.random() < p.missing_hour_p:
                    continue
                data_rows.append((name, dstr, h, v[h * 60:(h + 1) * 60]))
        if p.implausible_min and data_rows:
            for _ in range(p.implausible_min):
                r = data_rows[int(prng.integers(0, len(data_rows)))][3]
                m = int(prng.integers(0, 60))
                if not np.isnan(r[m]) and r[m] > 0:
                    r[m] = float(prng.integers(450, 521))
        for name, dstr, h, mins in data_rows:
            pre.append(f"{name},{dstr},{h}")
            mats.append(mins)
        picks = prng.choice(len(data_rows), size=p.conflict_hours + p.duplicate_hours, replace=False)
        for i, idx in enumerate(picks):
            name, dstr, h, mins = data_rows[int(idx)]
            if i < p.conflict_hours:
                alt = mins.copy()
                alt[np.flatnonzero(~np.isnan(alt))[:20]] += 7.0  # a second, different reading for the same hour
                xpre.append(f"{name},{dstr},{h}")
                xmats.append(alt)
            else:
                xpre.append(f"{name},{dstr},{h}")
                xmats.append(mins.copy())
        for i in range(p.bad_time_rows):
            dstr = "31-06-2025" if i % 2 else (PERIOD_START + timedelta(days=int(prng.integers(0, N_DAYS)))).strftime(
                "%d-%m-%Y")
            hour = "7" if i % 2 else "24"
            xpre.append(f"{p.name},{dstr},{hour}")
            xmats.append(np.full(60, 230.0))
        f = PERIOD_START + timedelta(days=p.first_day)
        t = PERIOD_START + timedelta(days=last)
        loc_name = p.name + (" [Offline]" if p.offline_from is not None else "")
        loc_rows.append(f"{loc_name},{f:%d-%m-%Y},{t:%d-%m-%Y},{DISTRICTS[p.district]},{STATE},{p.category},"
                        f"{p.connection}")
    lines = [header, *_format(pre, mats), *_format(xpre, xmats)]
    return Fixture("\n".join(lines) + "\n", "\n".join(loc_rows) + "\n", seed)
