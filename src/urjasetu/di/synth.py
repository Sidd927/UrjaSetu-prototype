"""Track S: SYNTHETIC known-truth worlds (docs/phase5/05 A13) and ESMI-layout minute fixtures for tests.

A world is 160 synthetic monitored premises over 728 days (day 0 a Monday). It is generated directly as the A3 daily
table, the same contract the ESMI reader produces, so every later step is shared by both tracks.

HONESTY NOTES
- SYNTHETIC. Every parameter is ASSUMED (05 A13); nothing is calibrated to ESMI, MSEDCL or any utility. The only
  calibration allowed is of the two base-hazard medians, to descriptive targets set before any run (05 A13).
- The world types are designed tests of the method: I has a real precursor, N has none (a decoy process produces
  the same voltage shapes without faults), G adds a renewable-gap effect, IW has a weak precursor. A result on them
  says only how the method behaves on that known truth.
- Partial-coverage days thin events with the day's coverage share instead of placing the gap in time (a synthetic
  simplification, recorded in 05 Part B).
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .config import (
    BASE_HAZARD_CAP,
    BASE_HAZARD_MEDIAN,
    BASE_HAZARD_SIGMA,
    BRIEF_RAMP,
    BRIEF_RATE,
    EPISODE_RATE,
    EV_END,
    EV_LEN,
    EV_START,
    EVENT_DURATION,
    EXTRA_LATENCY_DAYS,
    EXTRA_LATENCY_P,
    FAULT_BRIEF,
    FAULT_DAYS,
    FAULT_MULT,
    GAP_EXPOSED_SHARE,
    GAP_MULT,
    LATENCY_DAYS,
    MIN_PER_DAY,
    OFFLINE_DAYS,
    OFFLINE_START_P,
    OTHER_HOURS_FACTOR,
    P_DOMESTIC,
    P_MAPPING_LOW,
    P_MH,
    P_URBAN,
    PARTIAL_COVER,
    PARTIAL_P,
    PRECURSOR_DAYS,
    RETIRE_DAYS,
    RETIRE_SHARE,
    ROSTER_DUR,
    ROSTER_P,
    ROSTER_SHARE_RURAL,
    ROSTER_START,
    SAG,
    SEASON_FACTOR,
    STRESS_MU,
    STRESS_MU_OTHER,
    STRESS_PHI,
    STRESS_SD,
    STRESSED_EVENING_SHARE,
    SYN_DAYS,
    SYN_LOCATIONS,
    SYN_YEAR,
    V0,
    V_DAY_SD,
    V_LOW_EDGE,
    V_MINUTE_SD,
    WORLD_TYPES,
)
from .minutes import DAILY_FLOAT, DAILY_INT


def rng_for(*parts: Any) -> np.random.Generator:
    """A generator seeded from SHA-256 of a fixed text label (05 A10)."""
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return np.random.default_rng(int.from_bytes(digest[:8], "big"))


def _phi(x: np.ndarray) -> np.ndarray:
    from scipy.special import ndtr

    return np.asarray(ndtr(x))


def _expit(x: np.ndarray) -> np.ndarray:
    return np.asarray(1.0 / (1.0 + np.exp(-x)))


@dataclass
class World:
    seed: int
    wtype: str
    keys: list[str]
    daily: dict[str, np.ndarray]
    latency: np.ndarray
    attrs: dict[str, np.ndarray]
    stress_share: np.ndarray
    stressed_evening: np.ndarray
    truth: dict[str, Any] = field(default_factory=dict)


def _spells(rng: np.random.Generator, n_days: int, rate: float, lengths: tuple[int, int]) -> list[tuple[int, int]]:
    """Non-overlapping spells: a new one starts with probability ``rate`` on each day outside a spell."""
    out: list[tuple[int, int]] = []
    t = 0
    while True:
        start = t + int(rng.geometric(rate)) - 1
        if start >= n_days:
            return out
        n = int(rng.integers(lengths[0], lengths[1] + 1))
        out.append((start, n))
        t = start + n


def _episodes(rng: np.random.Generator, n_loc: int, n_days: int, sag_range: tuple[float, float]
              ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[list[dict[str, float]]]]:
    """Episode phases (0 none, 1 precursor, 2 fault), precursor progress, fault multiplier and sag amplitude."""
    phase = np.zeros((n_loc, n_days), np.int8)
    progress = np.zeros((n_loc, n_days))
    mult = np.ones((n_loc, n_days))
    amp = np.zeros((n_loc, n_days))
    record: list[list[dict[str, float]]] = []
    for i in range(n_loc):
        eps: list[dict[str, float]] = []
        t = 0
        while True:
            start = t + int(rng.geometric(EPISODE_RATE)) - 1
            if start >= n_days:
                break
            p = int(rng.integers(PRECURSOR_DAYS[0], PRECURSOR_DAYS[1] + 1))
            f = int(rng.integers(FAULT_DAYS[0], FAULT_DAYS[1] + 1))
            m = float(rng.uniform(*FAULT_MULT))
            a = float(rng.uniform(*sag_range))
            pre = np.arange(start, min(start + p, n_days))
            phase[i, pre] = 1
            progress[i, pre] = (pre - start + 1) / p
            amp[i, pre] = a
            flt = np.arange(start + p, min(start + p + f, n_days))
            phase[i, flt] = 2
            mult[i, flt] = m
            amp[i, flt] = a
            eps.append({"start": start, "precursor_days": p, "fault_days": f, "m": m, "sag": a})
            t = start + p + f
        record.append(eps)
    return phase, progress, mult, amp, record


def build_world(seed: int, wtype: str, n_loc: int = SYN_LOCATIONS, n_days: int = SYN_DAYS,
                base_median: dict[str, float] | None = None) -> World:
    """One Track S world as the A3 daily table (SYNTHETIC)."""
    if wtype not in WORLD_TYPES:
        raise ValueError(f"unknown world type {wtype!r}")
    med_by_area = base_median or BASE_HAZARD_MEDIAN
    rng = rng_for("di-5.0", "world", seed)
    shape = (n_loc, n_days)
    urban = rng.random(n_loc) < P_URBAN
    region = np.where(rng.random(n_loc) < P_MH, "MH", "other")
    conn = np.where(rng.random(n_loc) < P_DOMESTIC, "domestic", "non-domestic")
    mapping_low = rng.random(n_loc) < P_MAPPING_LOW
    roster = ~urban & (rng.random(n_loc) < ROSTER_SHARE_RURAL)
    exposed = rng.random(n_loc) < GAP_EXPOSED_SHARE
    if wtype != "G":
        exposed[:] = False
    med = np.where(urban, med_by_area["urban"], med_by_area["rural"])
    h0 = np.minimum(BASE_HAZARD_CAP, med * np.exp(BASE_HAZARD_SIGMA * rng.standard_normal(n_loc)))
    lam0 = -np.log1p(-h0)            # multipliers act on the daily rate (clarification, 05 Part B)
    days = np.arange(n_days)
    month = (days % SYN_YEAR) * 12 // SYN_YEAR + 1
    season = np.array([SEASON_FACTOR.get(int(m), 1.0) for m in month])
    mu = np.array([STRESS_MU.get(int(m), STRESS_MU_OTHER) for m in month])
    z = np.empty(n_days)
    z[0] = rng.normal(0.0, STRESS_SD / math.sqrt(1.0 - STRESS_PHI ** 2))
    innov = rng.normal(0.0, STRESS_SD, n_days)
    for t in range(1, n_days):
        z[t] = STRESS_PHI * z[t - 1] + innov[t]
    stress = _expit(z + mu)
    stressed = stress >= STRESSED_EVENING_SHARE

    phase, progress, fmult, amp, episodes = _episodes(rng, n_loc, n_days, SAG[wtype])
    if wtype == "N":     # the voltage and brief shapes come from an independent decoy process with the same rates
        sphase, sprog, _, samp, decoys = _episodes(rng, n_loc, n_days, SAG[wtype])
    else:
        sphase, sprog, samp, decoys = phase, progress, amp, []
    sig = np.where(sphase == 1, sprog, np.where(sphase == 2, 1.0, 0.0))
    sag = samp * sig
    brief_mult = np.where(sphase == 1, 1.0 + BRIEF_RAMP[wtype] * sprog, np.where(sphase == 2, FAULT_BRIEF[wtype], 1.0))
    fault = phase == 2
    gap = np.where(exposed[:, None], 1.0 + GAP_MULT * stress[None, :], 1.0)
    lam_ev = lam0[:, None] * season[None, :] * np.where(fault, fmult, 1.0) * gap
    ev_event = rng.random(shape) < -np.expm1(-lam_ev)
    ev_a = rng.integers(EV_START, EV_END, shape)
    ev_len = EVENT_DURATION[0] + np.rint(rng.exponential(EVENT_DURATION[1], shape)).astype(np.int64)
    ros_event = roster[:, None] & (rng.random(shape) < ROSTER_P)
    ros_len = rng.integers(ROSTER_DUR[0], ROSTER_DUR[1] + 1, shape)
    lam_other = OTHER_HOURS_FACTOR * lam0[:, None] * season[None, :] * np.where(fault, fmult / 2.0, 1.0)
    n_other = rng.poisson(lam_other)
    n_brief = rng.poisson(np.where(urban, BRIEF_RATE["urban"], BRIEF_RATE["rural"])[:, None] * brief_mult)

    # coverage: offline spells, partial days, retirement
    offline = np.zeros(shape, bool)
    for i in range(n_loc):
        for s, n in _spells(rng, n_days, OFFLINE_START_P, OFFLINE_DAYS):
            offline[i, s: s + n] = True
    retire_day = np.full(n_loc, n_days)
    retiring = rng.random(n_loc) < RETIRE_SHARE
    retire_day[retiring] = rng.integers(RETIRE_DAYS[0], RETIRE_DAYS[1], int(retiring.sum()))
    offline |= days[None, :] >= retire_day[:, None]
    partial = ~offline & (rng.random(shape) < PARTIAL_P)
    cover = np.where(partial, rng.uniform(PARTIAL_COVER[0], PARTIAL_COVER[1], shape), 1.0)
    cover[offline] = 0.0
    seen_ev = ev_event & (rng.random(shape) < cover)
    seen_ros = ros_event & (rng.random(shape) < cover)
    n_other = rng.binomial(n_other, cover)
    n_brief = rng.binomial(n_brief, cover)

    # evening interruptions: the random one and the roster one, merged where they overlap
    r_a, r_b = ROSTER_START, ROSTER_START + ros_len
    e_a, e_b = ev_a, ev_a + ev_len
    e_in = np.minimum(e_b, EV_END) - e_a
    r_in = np.minimum(r_b, EV_END) - r_a
    overlap = seen_ev & seen_ros & (e_a < r_b) & (r_a < e_b)
    union_in = np.minimum(np.maximum(e_b, r_b), EV_END) - np.minimum(e_a, r_a)
    n_ev = seen_ev.astype(np.int32) + seen_ros.astype(np.int32) - overlap.astype(np.int32)
    ev_sust_min = np.where(overlap, union_in, np.where(seen_ev, e_in, 0) + np.where(seen_ros, r_in, 0))
    first = np.where(seen_ev & seen_ros, np.minimum(e_a, r_a), np.where(seen_ev, e_a, r_a)).astype(float)
    first[n_ev == 0] = np.nan

    known_min = np.rint(MIN_PER_DAY * cover).astype(np.int32)
    ev_known = np.rint(EV_LEN * cover).astype(np.int32)
    ev_sust_min = np.minimum(ev_sust_min, ev_known)
    ev_sup = np.maximum(ev_known - ev_sust_min, 0)
    v0 = np.where(urban, rng.normal(V0["urban"][0], V0["urban"][1], n_loc), rng.normal(V0["rural"][0], V0["rural"][1],
                                                                                      n_loc))
    day_mean = v0[:, None] - sag + rng.normal(0.0, V_DAY_SD, shape)
    low_share = _phi((V_LOW_EDGE - day_mean) / V_MINUTE_SD)
    ev_low = rng.binomial(ev_sup, low_share)
    with np.errstate(divide="ignore", invalid="ignore"):
        mean_v = day_mean + rng.normal(0.0, 1.0, shape) * V_MINUTE_SD / np.sqrt(np.maximum(ev_sup, 1))
    mean_v = np.where(ev_sup >= 60, mean_v, np.nan)

    daily: dict[str, np.ndarray] = {f: np.zeros(shape, np.int32) for f in DAILY_INT}
    daily.update({f: np.full(shape, np.nan) for f in DAILY_FLOAT})
    daily["known_min"] = known_min
    daily["ev_known_min"] = ev_known
    daily["n_sust"] = (n_ev + n_other).astype(np.int32)
    daily["n_ev_sust"] = n_ev.astype(np.int32)
    daily["ev_sust_min"] = ev_sust_min.astype(np.int32)
    daily["first_ev_start"] = first
    daily["n_brief"] = n_brief.astype(np.int32)
    daily["ev_sup_min"] = ev_sup.astype(np.int32)
    daily["ev_low_min"] = ev_low.astype(np.int32)
    daily["ev_mean_v"] = mean_v
    extra = (rng.random(shape) < EXTRA_LATENCY_P) * rng.integers(EXTRA_LATENCY_DAYS[0], EXTRA_LATENCY_DAYS[1] + 1,
                                                                   shape)
    latency = (LATENCY_DAYS + extra).astype(np.int16)
    keys = [f"SYN-{seed}-{i:03d}" for i in range(n_loc)]
    attrs = {"area": np.where(urban, "urban", "rural"), "region": region, "connection": conn,
             "mapping_low": mapping_low}
    truth = {"h0": h0, "exposed": exposed, "roster": roster, "fault": fault, "precursor": phase == 1,
             "episodes": episodes, "decoys": decoys, "retire_day": retire_day, "stress": stress}
    return World(seed, wtype, keys, daily, latency, attrs, stress, stressed, truth)


# ------------------------------------------------------------------------------------------- ESMI-layout fixtures

def fixture_minutes(rng: np.random.Generator, n_days: int, events: Sequence[tuple[int, int]], base_v: float = 230.0,
                    gaps: Sequence[tuple[int, int]] = ()) -> np.ndarray:
    """A synthetic minute series: integer readings around ``base_v``, 0 V during each (start, length) event and blank
    during each (start, length) gap. SYNTHETIC; used only to test the ESMI reader against known truth."""
    v = np.rint(rng.normal(base_v, 4.0, n_days * MIN_PER_DAY))
    for s, n in events:
        v[s: s + n] = 0.0
    for s, n in gaps:
        v[s: s + n] = np.nan
    return v


def esmi_rows(name: str, first_epoch_day: int, minutes: np.ndarray, date_style: str = "dashed",
              sep: str = ",") -> list[str]:
    """Rows in the ESMI minute-wise layout (Location name, Date, Hour, Min 0..Min 59); blank for NaN."""
    nd = minutes.size // MIN_PER_DAY
    grid = minutes.reshape(nd, 24, 60)
    rows = []
    for d in range(nd):
        y, m, dd = str(np.datetime64(first_epoch_day + d, "D")).split("-")
        date = {"dashed": f"{dd}-{m}-{y}", "slashed": f"{int(m)}/{int(dd)}/{y}", "iso": f"{y}-{m}-{dd}"}[date_style]
        for h in range(24):
            vals = ["" if not np.isfinite(x) else str(int(x)) if float(x).is_integer() else str(x) for x in grid[d, h]]
            rows.append(sep.join([name, date, str(h), *vals]))
    return rows


def esmi_text(rows: list[str], sep: str = ",") -> str:
    from .esmi import EXPECTED_DATA

    return sep.join(EXPECTED_DATA) + "\n" + "\n".join(rows) + "\n"


def locations_text(rows: list[dict[str, str]], sep: str = ",") -> str:
    from .esmi import EXPECTED_LOCATIONS

    lines = [sep.join(EXPECTED_LOCATIONS)]
    lines += [sep.join(r.get(c, "") for c in EXPECTED_LOCATIONS) for r in rows]
    return "\n".join(lines) + "\n"
