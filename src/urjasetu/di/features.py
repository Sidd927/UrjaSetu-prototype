"""The weekly point-in-time panel (docs/phase5/05 A2, A4-A6): features, decision-time sets, budget and labels.

Everything a method sees at ``as_of`` comes from days that were available then: day d of location l is usable only
if d + 1 + latency(l, d) <= the as_of day. Labels come from the week after as_of and are never inputs.

HONESTY NOTES
- Every feature is an observed-history feature. Nothing is forecast, announced or taken from the future.
- On ESMI the unit is a monitored consumer premise, not a DT or feeder; voltage sag stands in for local loading
  (PUBLIC-DATA PROXY), because ESMI has no load data.
- Gap context (G) is system-level: the IEX price stress share (Track P, all-India prices) or the synthetic stress
  share (Track S). It says nothing about any one location's supply.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import SYNTHETIC_LABEL
from .config import (
    BUDGET_SHARE,
    EXCLUSION_CODES,
    G_MIN_DAYS,
    GROUP_B_BYTE,
    H_REC_NONE,
    H_REC_SEARCH,
    INCOMPLETE_MIN_OBS,
    LABEL_MIN_DAYS,
    LATENCY_DAYS,
    Q_MIN_EV_OBS28,
    R_FROM,
    R_TO,
    ROSTER_LOOKBACK,
    ROSTER_MIN,
    SEVERE_EV_MIN,
    SHORT_HISTORY_MIN_EV_OBS,
    SLY_FROM,
    SLY_MIN_EV_OBS,
    SLY_TO,
    STALE_DAYS,
    W7,
    W28,
    W84,
)
from .minutes import QC_FLATLINE, ev_observed, observed

FEATURES = ("h_ev7", "h_ev28", "h_ev84", "h_all7", "h_all28", "h_all84", "h_evmin84", "h_rec", "lh_rec", "v_low7",
            "v_low_d", "v_drop", "v_brief7", "v_brief_d", "g_stress7", "g_expo84", "g_int", "s_ly", "cov7",
            "stale_days", "ev_cov84")


def key_hash(key: str) -> int:
    return int.from_bytes(hashlib.sha256(key.encode("utf-8")).digest()[:8], "big")


def in_group_b(key: str) -> bool:
    """05 A11: group B holds the locations whose SHA-256 (of the key, UTF-8) begins with a byte below 77."""
    return hashlib.sha256(key.encode("utf-8")).digest()[0] < GROUP_B_BYTE


@dataclass
class Dataset:
    """The A3 daily table of one track, as dense (location, day) arrays. Day 0 is a Monday."""

    name: str
    track: str                                  # "S" (SYNTHETIC) or "P" (REAL PUBLIC DATA)
    keys: list[str]
    daily: dict[str, np.ndarray]
    latency: np.ndarray                         # (n_loc, n_days): day d is usable from the start of d + 1 + latency
    attrs: dict[str, np.ndarray]
    stress_share: np.ndarray | None = None      # (n_days,) evening stress share, NaN unknown
    stressed_evening: np.ndarray | None = None  # (n_days,) True, False; meaningful where stress_share is known
    base_latency: int = LATENCY_DAYS            # L in D = as_of day - 1 - L
    day0: int | None = None                     # Track P: days since 1970-01-01 of day 0
    label: str = SYNTHETIC_LABEL
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def n_loc(self) -> int:
        return len(self.keys)

    @property
    def n_days(self) -> int:
        return int(self.daily["known_min"].shape[1])

    def group_b(self) -> np.ndarray:
        return np.array([in_group_b(k) for k in self.keys], bool)

    def hashes(self) -> np.ndarray:
        return np.array([key_hash(k) for k in self.keys], np.uint64)


@dataclass
class Panel:
    """One row per (as_of week, location). Week index w has as_of day 7w (Monday 00:00)."""

    weeks: np.ndarray
    as_of: np.ndarray
    D: np.ndarray
    X: dict[str, np.ndarray]
    codes: dict[str, np.ndarray]
    E: np.ndarray
    Q: np.ndarray
    K: np.ndarray
    y: np.ndarray
    y_all: np.ndarray
    severe: np.ndarray
    lead_h: np.ndarray

    def index(self, week: int) -> int:
        return int(np.flatnonzero(self.weeks == week)[0])


def _rate(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(den > 0, 7.0 * num / np.maximum(den, 1), np.nan)


def _ratio(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(den > 0, num / np.maximum(den, 1), np.nan)


def _nanmedian_rows(x: np.ndarray) -> np.ndarray:
    out = np.full(x.shape[0], np.nan)
    has = np.isfinite(x).any(axis=1)
    if has.any():
        out[has] = np.nanmedian(x[has], axis=1)
    return out


class _Pre:
    """Per-dataset arrays computed once."""

    def __init__(self, ds: Dataset) -> None:
        d = ds.daily
        self.obs = observed(d)
        self.evobs = ev_observed(d)
        self.clean = (d["qc"] & QC_FLATLINE) == 0
        self.known = d["known_min"] > 0
        self.nev = d["n_ev_sust"].astype(float)
        self.nsust = d["n_sust"].astype(float)
        self.nbrief = d["n_brief"].astype(float)
        self.evmin = d["ev_sust_min"].astype(float)
        self.evsup = d["ev_sup_min"].astype(float)
        self.evlow = d["ev_low_min"].astype(float)
        self.meanv = d["ev_mean_v"].astype(float)
        self.fes = d["first_ev_start"].astype(float)
        self.lat = ds.latency.astype(np.int64)


def week_frame(ds: Dataset, week: int, pre: _Pre | None = None) -> dict[str, Any]:
    """Features, codes, sets and budget at as_of(week), from days available then only."""
    pre = pre or _Pre(ds)
    a = 7 * week
    D = a - 1 - ds.base_latency
    n = ds.n_loc
    lo = max(0, D - SLY_FROM)
    if D < 0:
        raise ValueError(f"week {week}: no usable day before as_of")
    sl = slice(lo, D + 1)
    days = np.arange(lo, D + 1)
    vis = (days[None, :] + 1 + pre.lat[:, sl]) <= a

    def cols(back_from: int, back_to: int) -> slice:
        s = max(D - back_from, lo) - lo
        e = D - back_to - lo + 1
        return slice(s, max(s, e))

    c7, c28, c84, cR, cS, cRec = cols(W7 - 1, 0), cols(W28 - 1, 0), cols(W84 - 1, 0), cols(R_FROM, R_TO), \
        cols(SLY_FROM, SLY_TO), cols(H_REC_SEARCH, 0)
    obs = pre.obs[:, sl] & vis
    evobs = pre.evobs[:, sl] & vis
    clean = pre.clean[:, sl] & vis
    known = pre.known[:, sl] & vis
    nev = np.where(vis, pre.nev[:, sl], 0.0)
    ev_any = nev > 0
    nev_e = nev * evobs
    X: dict[str, np.ndarray] = {}
    for w, c in (("7", c7), ("28", c28), ("84", c84)):
        X[f"h_ev{w}"] = _rate(nev_e[:, c].sum(1), evobs[:, c].sum(1))
        X[f"h_all{w}"] = _rate((pre.nsust[:, sl] * obs)[:, c].sum(1), obs[:, c].sum(1))
    X["h_evmin84"] = _ratio((pre.evmin[:, sl] * evobs)[:, c84].sum(1), evobs[:, c84].sum(1))
    rec = ev_any[:, cRec][:, ::-1]
    X["h_rec"] = np.where(rec.any(1), rec.argmax(1), H_REC_NONE).astype(float)
    X["lh_rec"] = np.log1p(X["h_rec"])
    low, sup = pre.evlow[:, sl] * clean, pre.evsup[:, sl] * clean
    X["v_low7"] = _ratio(low[:, c7].sum(1), sup[:, c7].sum(1))
    X["v_low_d"] = X["v_low7"] - _ratio(low[:, cR].sum(1), sup[:, cR].sum(1))
    mv = np.where(clean, pre.meanv[:, sl], np.nan)
    X["v_drop"] = _nanmedian_rows(mv[:, c7]) - _nanmedian_rows(mv[:, cR])
    br = pre.nbrief[:, sl] * obs
    X["v_brief7"] = _rate(br[:, c7].sum(1), obs[:, c7].sum(1))
    X["v_brief_d"] = X["v_brief7"] - _rate(br[:, cR].sum(1), obs[:, cR].sum(1))
    if ds.stress_share is not None and ds.stressed_evening is not None:
        share = ds.stress_share[sl]
        s7 = share[c7]
        g7 = float(np.nanmean(s7)) if np.isfinite(s7).any() else np.nan
        X["g_stress7"] = np.full(n, g7)
        st_known = np.isfinite(share[cR])
        st = ds.stressed_evening[sl][cR].astype(bool) & st_known
        ot = ~ds.stressed_evening[sl][cR].astype(bool) & st_known
        eoR, neR = evobs[:, cR], nev_e[:, cR]
        n_st, n_ot = (eoR & st[None, :]).sum(1), (eoR & ot[None, :]).sum(1)
        r_st = _rate((neR * st[None, :]).sum(1), n_st)
        r_ot = _rate((neR * ot[None, :]).sum(1), n_ot)
        X["g_expo84"] = np.where((n_st >= G_MIN_DAYS) & (n_ot >= G_MIN_DAYS), r_st - r_ot, 0.0)
        X["g_int"] = X["g_stress7"] * X["g_expo84"]
    else:
        for f in ("g_stress7", "g_expo84", "g_int"):
            X[f] = np.full(n, np.nan)
    n_sly = evobs[:, cS].sum(1)
    X["s_ly"] = np.where(n_sly >= SLY_MIN_EV_OBS, _rate(nev_e[:, cS].sum(1), n_sly), np.nan)
    X["cov7"] = obs[:, c7].sum(1) / 7.0
    kn = known[:, c84][:, ::-1]
    X["stale_days"] = np.where(kn.any(1), kn.argmax(1), W84).astype(float)
    X["ev_cov84"] = evobs[:, c84].sum(1) / float(W84)

    codes: dict[str, np.ndarray] = {}
    codes["STALE"] = known[:, cols(STALE_DAYS - 1, 0)].sum(1) == 0
    codes["INCOMPLETE"] = obs[:, c7].sum(1) < INCOMPLETE_MIN_OBS
    codes["SHORT_HISTORY"] = evobs[:, c84].sum(1) < SHORT_HISTORY_MIN_EV_OBS
    codes["MAPPING_UNCERTAIN"] = np.asarray(ds.attrs.get("mapping_low", np.zeros(n, bool)), bool).copy()
    eo = evobs[:, c84][:, ::-1]
    sel = eo & (np.cumsum(eo, axis=1) <= ROSTER_LOOKBACK)
    with np.errstate(invalid="ignore"):
        hour = np.floor(pre.fes[:, sl][:, c84][:, ::-1] / 60.0)
    evd = ev_any[:, c84][:, ::-1] & sel
    best = np.zeros(n, np.int64)
    for h in (18, 19, 20, 21):
        best = np.maximum(best, (evd & (hour == h)).sum(1))
    codes["ROSTER_PATTERN"] = best >= ROSTER_MIN
    any_code = np.zeros(n, bool)
    for code in EXCLUSION_CODES:
        any_code |= codes[code]
    E = (known[:, c7].sum(1) >= 1) & ~any_code
    Q = E & (ev_any[:, c28].sum(1) == 0) & (evobs[:, c28].sum(1) >= Q_MIN_EV_OBS28)
    K = max(1, math.ceil(BUDGET_SHARE * int(E.sum())))
    return {"week": week, "as_of": a, "D": D, "X": X, "codes": codes, "E": E, "Q": Q, "K": K}


def week_labels(ds: Dataset, week: int, pre: _Pre | None = None) -> dict[str, np.ndarray]:
    """A4 labels for the week after as_of(week): days 7w .. 7w+6. NaN where unknown (or past the data end)."""
    pre = pre or _Pre(ds)
    a, n = 7 * week, ds.n_loc
    nan = np.full(n, np.nan)
    if a + 6 >= ds.n_days:
        return {"y": nan.copy(), "y_all": nan.copy(), "severe": nan.copy(), "lead_h": nan.copy()}
    c = slice(a, a + 7)
    y_known = pre.evobs[:, c].sum(1) >= LABEL_MIN_DAYS
    has_ev = pre.nev[:, c] > 0
    y = np.where(y_known, has_ev.any(1).astype(float), np.nan)
    ya_known = pre.obs[:, c].sum(1) >= LABEL_MIN_DAYS
    y_all = np.where(ya_known, (pre.nsust[:, c] > 0).any(1).astype(float), np.nan)
    sev = np.where(y_known, ((y == 1) & (pre.evmin[:, c].sum(1) >= SEVERE_EV_MIN)).astype(float), np.nan)
    j = has_ev.argmax(1)
    fes = pre.fes[:, c][np.arange(n), j]
    lead = np.where(has_ev.any(1), 24.0 * j + fes / 60.0, np.nan)
    return {"y": y, "y_all": y_all, "severe": sev, "lead_h": lead}


def build_panel(ds: Dataset, weeks: list[int] | tuple[int, ...]) -> Panel:
    pre = _Pre(ds)
    frames = [week_frame(ds, w, pre) for w in weeks]
    labels = [week_labels(ds, w, pre) for w in weeks]
    stack = np.stack
    return Panel(weeks=np.array(weeks, np.int64), as_of=np.array([f["as_of"] for f in frames], np.int64),
                 D=np.array([f["D"] for f in frames], np.int64),
                 X={k: stack([f["X"][k] for f in frames]) for k in FEATURES},
                 codes={k: stack([f["codes"][k] for f in frames]) for k in EXCLUSION_CODES},
                 E=stack([f["E"] for f in frames]), Q=stack([f["Q"] for f in frames]),
                 K=np.array([f["K"] for f in frames], np.int64),
                 y=stack([lab["y"] for lab in labels]), y_all=stack([lab["y_all"] for lab in labels]),
                 severe=stack([lab["severe"] for lab in labels]), lead_h=stack([lab["lead_h"] for lab in labels]))


def dataset_from_world(world: Any) -> Dataset:
    """Wrap a synth.World (SYNTHETIC) as a Dataset."""
    return Dataset(name=f"SYN-{world.seed}", track="S", keys=list(world.keys), daily=world.daily,
                   latency=world.latency, attrs=world.attrs, stress_share=world.stress_share,
                   stressed_evening=world.stressed_evening, base_latency=LATENCY_DAYS,
                   meta={"seed": world.seed, "world_type": world.wtype})
