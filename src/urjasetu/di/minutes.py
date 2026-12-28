"""Minute classes, interruptions and the daily table (docs/phase5/05 A3). Pure array functions; no I/O.

HONESTY NOTES
- The classes follow the ESMI publisher's FAQ (docs/phase5/03 §3.1): a reading below 131 V ("130 and less") is no
  supply, 131 V to below 205 V is low voltage, and above 400 V is implausible (treated as unknown and flagged).
- A blank minute is unknown, never an outage. An unknown minute ends an interruption, which keeps its observed
  length, so an interruption that runs into a data gap is counted shorter than it may have been.
- Nothing here knows the cause of an interruption, whether it was planned, or which asset serves the premises.
"""

from __future__ import annotations

import numpy as np

from .config import (
    BRIEF_MAX,
    BRIEF_MIN,
    EV_END,
    EV_MEAN_V_MIN_SUPPLIED,
    EV_OBSERVED_MIN,
    EV_START,
    FLATLINE_RUN,
    MIN_PER_DAY,
    OBSERVED_MIN,
    SUSTAINED_MIN,
    V_IMPLAUSIBLE,
    V_LOW,
    V_NO_SUPPLY,
)

# Quality flags, one bit each (A3). None of them repairs data silently.
QC_DUPLICATE, QC_CONFLICT, QC_BAD_HOUR, QC_BAD_DATE = 1, 2, 4, 8
QC_FLATLINE, QC_IMPLAUSIBLE, QC_RENAMED = 16, 32, 64
QC_NAMES = {QC_DUPLICATE: "DUPLICATE", QC_CONFLICT: "CONFLICT", QC_BAD_HOUR: "BAD_HOUR", QC_BAD_DATE: "BAD_DATE",
            QC_FLATLINE: "FLATLINE", QC_IMPLAUSIBLE: "IMPLAUSIBLE", QC_RENAMED: "RENAMED"}
DAILY_INT = ("known_min", "ev_known_min", "n_sust", "n_ev_sust", "ev_sust_min", "n_brief", "ev_sup_min",
             "ev_low_min", "qc")
DAILY_FLOAT = ("first_ev_start", "ev_mean_v")
DAILY_FIELDS = DAILY_INT + DAILY_FLOAT


def qc_names(bits: int) -> list[str]:
    return [name for bit, name in QC_NAMES.items() if bits & bit]


def runs(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Start index and length of every maximal run of True in a 1-D boolean array."""
    m = np.concatenate(([False], np.asarray(mask, bool), [False]))
    edges = np.flatnonzero(m[1:] != m[:-1])
    starts, ends = edges[0::2], edges[1::2]
    return starts, ends - starts


def empty_daily(n_days: int) -> dict[str, np.ndarray]:
    out = {f: np.zeros(n_days, np.int32) for f in DAILY_INT}
    out.update({f: np.full(n_days, np.nan) for f in DAILY_FLOAT})
    return out


def daily_from_minutes(v: np.ndarray, no_supply_below: float = V_NO_SUPPLY) -> dict[str, np.ndarray]:
    """The A3 daily table for one location's contiguous minute series (length a multiple of 1440, NaN = blank).

    Runs are cut at both ends of the series (a file boundary). Returns one array per field, one entry per day.
    """
    v = np.asarray(v, float)
    if v.ndim != 1 or v.size % MIN_PER_DAY:
        raise ValueError("a minute series must be 1-D and a whole number of days")
    nd = v.size // MIN_PER_DAY
    out = empty_daily(nd)
    if nd == 0:
        return out
    finite = np.isfinite(v)
    implausible = finite & (v > V_IMPLAUSIBLE)
    known = finite & ~implausible
    nosup = known & (v < no_supply_below)
    sup = known & ~nosup
    low = sup & (v < V_LOW)
    mod = np.tile(np.arange(MIN_PER_DAY), nd)
    in_ev = (mod >= EV_START) & (mod < EV_END)

    def per_day(x: np.ndarray) -> np.ndarray:
        return np.asarray(x.reshape(nd, MIN_PER_DAY).sum(axis=1), dtype=np.int64)

    out["known_min"] = per_day(known).astype(np.int32)
    out["ev_known_min"] = per_day(known & in_ev).astype(np.int32)
    ev_sup = sup & in_ev
    out["ev_sup_min"] = per_day(ev_sup).astype(np.int32)
    out["ev_low_min"] = per_day(low & in_ev).astype(np.int32)
    vsum = np.where(ev_sup, v, 0.0).reshape(nd, MIN_PER_DAY).sum(axis=1)
    cnt = out["ev_sup_min"].astype(float)
    out["ev_mean_v"] = np.where(cnt >= EV_MEAN_V_MIN_SUPPLIED, vsum / np.maximum(cnt, 1.0), np.nan)

    starts, lens = runs(nosup)
    day_of = starts // MIN_PER_DAY
    brief = (lens >= BRIEF_MIN) & (lens <= BRIEF_MAX)
    sust = lens >= SUSTAINED_MIN
    out["n_brief"] = np.bincount(day_of[brief], minlength=nd).astype(np.int32)
    out["n_sust"] = np.bincount(day_of[sust], minlength=nd).astype(np.int32)
    # An evening interruption is a sustained run with at least one minute in E; it belongs to the day of its first
    # minute in E. E recurs daily, so that minute is the run's start (if inside E) or the next 18:00 after it.
    ms = starts % MIN_PER_DAY
    cand = np.where((ms >= EV_START) & (ms < EV_END), starts,
                    np.where(ms < EV_START, day_of * MIN_PER_DAY + EV_START, (day_of + 1) * MIN_PER_DAY + EV_START))
    has_ev = sust & (cand < starts + lens)
    first = cand[has_ev]
    ev_day = first // MIN_PER_DAY
    out["n_ev_sust"] = np.bincount(ev_day, minlength=nd).astype(np.int32)
    fes = np.full(nd, np.inf)
    np.minimum.at(fes, ev_day, (first % MIN_PER_DAY).astype(float))
    out["first_ev_start"] = np.where(np.isfinite(fes), fes, np.nan)
    delta = np.zeros(v.size + 1, np.int64)
    np.add.at(delta, starts[sust], 1)
    np.add.at(delta, starts[sust] + lens[sust], -1)
    in_sust = np.cumsum(delta[:-1]) > 0
    out["ev_sust_min"] = per_day(in_sust & in_ev).astype(np.int32)

    qc = np.zeros(nd, np.int32)
    qc[per_day(implausible) > 0] |= QC_IMPLAUSIBLE
    # FLATLINE: at least FLATLINE_RUN consecutive supplied minutes with exactly the same reading. Every day the run
    # touches counts as unobserved (clarification: a stuck sensor is stuck across midnight too).
    same = sup[1:] & sup[:-1] & (v[1:] == v[:-1])
    fs, fl = runs(same)
    for s, n in zip(fs[fl >= FLATLINE_RUN - 1], fl[fl >= FLATLINE_RUN - 1], strict=True):
        qc[s // MIN_PER_DAY: (s + n) // MIN_PER_DAY + 1] |= QC_FLATLINE
    out["qc"] = qc
    return out


def observed(daily: dict[str, np.ndarray]) -> np.ndarray:
    """Observed day: at least 80% of minutes known and no FLATLINE (A3)."""
    return np.asarray((daily["known_min"] >= OBSERVED_MIN) & ((daily["qc"] & QC_FLATLINE) == 0))


def ev_observed(daily: dict[str, np.ndarray]) -> np.ndarray:
    """Evening-observed day: at least 80% of the evening window known and no FLATLINE (A3)."""
    return np.asarray((daily["ev_known_min"] >= EV_OBSERVED_MIN) & ((daily["qc"] & QC_FLATLINE) == 0))
