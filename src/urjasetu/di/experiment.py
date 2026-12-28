"""di-5.0 runs (docs/phase5/05 A11-A13): Track S worlds in parallel processes, base-hazard calibration, and the
Track P dataset assembled from the ESMI files (and, optionally, the IEX prices). Nothing is written here: the CLI
writes every output through ``lab.safe_io``.

HONESTY NOTES
- Track S is SYNTHETIC. Track P is REAL PUBLIC DATA and runs only from the frozen command after the owner's download.
- The code fingerprint covers every engine module plus ``outage_risk.py`` and ``grid_stress.py``, which di-5.0 uses.
"""

from __future__ import annotations

import hashlib
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from . import DI_ENGINE_VERSION, ENGINE_MODULES5, PROTOCOL_VERSION, REAL_LABEL, WORLD_VERSION
from .config import (
    CALIBRATION_TARGETS,
    G_STRESSED_HOURS,
    LATENCY_DAYS,
    P_DATA_END,
    P_DEV_FIRST,
    P_DEV_LAST,
    P_HOLD_FIRST,
    P_HOLD_LAST,
    P_INNER_FIRST,
    P_UNUSED,
    REGISTERED_BASE_HAZARD_MEDIAN,
    SYN_EVAL,
    SYN_TRAIN,
    V_NO_SUPPLY,
    config_hash,
)
from .evaluate import SYN_SPLIT, Split, evaluate_dataset
from .features import Dataset, build_panel, dataset_from_world
from .minutes import DAILY_FIELDS, DAILY_FLOAT
from .seeds import world_type
from .synth import build_world

DI_DIR = Path(__file__).resolve().parent
EXTRA_FILES = (DI_DIR.parent / "outage_risk.py", DI_DIR.parent / "grid_stress.py")


def code_fingerprint5() -> str:
    h = hashlib.sha256()
    for name in ENGINE_MODULES5:
        h.update(f"di/{name}".encode())
        h.update((DI_DIR / name).read_bytes())
    for p in EXTRA_FILES:
        h.update(f"urjasetu/{p.name}".encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def versions5() -> dict[str, str]:
    return {"engine": DI_ENGINE_VERSION, "protocol": PROTOCOL_VERSION, "world": WORLD_VERSION,
            "code_fingerprint": code_fingerprint5(), "config_hash": config_hash()}


def workers_default() -> int:
    return max(1, min(8, (os.cpu_count() or 2) - 1))


# ------------------------------------------------------------------------------------------- Track S

def world_dataset(seed: int, base_median: dict[str, float] | None = None) -> Dataset:
    w = build_world(seed, world_type(seed), base_median=base_median)
    return dataset_from_world(w)


def run_world(seed: int, ledger: bool = False, base_median: dict[str, float] | None = None) -> dict[str, Any]:
    ds = world_dataset(seed, base_median)
    res = evaluate_dataset(ds, SYN_SPLIT, ledger=ledger)
    res["seed"] = seed
    res["world_type"] = world_type(seed)
    return res


def _job(args: tuple[int, bool, dict[str, float] | None]) -> dict[str, Any]:
    return run_world(*args)


def run_seeds(seeds: list[int], ledger_seeds: set[int] | None = None, workers: int | None = None,
              base_median: dict[str, float] | None = None) -> list[dict[str, Any]]:
    jobs = [(s, s in (ledger_seeds or set()), base_median) for s in seeds]
    w = workers or workers_default()
    if w <= 1:
        return [_job(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=w) as ex:
        return list(ex.map(_job, jobs))


def world_stats(seed: int, base_median: dict[str, float] | None = None) -> dict[str, float]:
    """A13 calibration statistics from the decision-time sets and labels only (no method is run)."""
    ds = world_dataset(seed, base_median)
    weeks = tuple(range(SYN_TRAIN[0], SYN_EVAL[-1] + 1))
    p = build_panel(ds, weeks)
    E, Q = p.E.sum(), p.Q.sum()
    yq = p.y[p.Q & np.isfinite(p.y)]
    ye = p.y[p.E & np.isfinite(p.y)]
    return {"q_share": float(Q / E) if E else float("nan"), "prev_q": float(yq.mean()) if yq.size else float("nan"),
            "prev_e": float(ye.mean()) if ye.size else float("nan"), "E_mean": float(E / len(weeks)),
            "Q_mean": float(Q / len(weeks))}


def _stats_job(args: tuple[int, dict[str, float] | None]) -> dict[str, float]:
    return world_stats(*args)


def calibrate(seeds: list[int], workers: int | None = None) -> dict[str, Any]:
    """05 A13: check the registered base-hazard medians against the descriptive targets on calibration seeds. If a
    target is missed, search a common multiplier of the two medians (the only change allowed) and report it. The
    search always starts from the registered values, so a rerun reproduces the recorded choice."""

    def evaluate(mult: float) -> dict[str, Any]:
        med = {k: v * mult for k, v in REGISTERED_BASE_HAZARD_MEDIAN.items()}
        w = workers or workers_default()
        jobs = [(s, med) for s in seeds]
        if w <= 1:
            rows = [_stats_job(j) for j in jobs]
        else:
            with ProcessPoolExecutor(max_workers=w) as ex:
                rows = list(ex.map(_stats_job, jobs))
        mean = {k: float(np.mean([r[k] for r in rows])) for k in rows[0]}
        ok = {k: CALIBRATION_TARGETS[k][0] <= mean[k] <= CALIBRATION_TARGETS[k][1] for k in CALIBRATION_TARGETS}
        return {"multiplier": mult, "medians": med, "mean": mean, "ok": ok, "all_ok": all(ok.values())}

    history = [evaluate(1.0)]
    if not history[0]["all_ok"]:
        for mult in (0.9, 0.8, 0.7, 0.6, 0.5, 1.1, 1.25, 1.5):
            history.append(evaluate(mult))
            if history[-1]["all_ok"]:
                break
    chosen = next((h for h in history if h["all_ok"]), None)
    return {"targets": CALIBRATION_TARGETS, "registered_medians": REGISTERED_BASE_HAZARD_MEDIAN, "history": history,
            "ok": chosen is not None, "chosen_medians": chosen["medians"] if chosen else None,
            "changed": bool(chosen and chosen["multiplier"] != 1.0), "seeds": seeds}


# ------------------------------------------------------------------------------------------- Track P

def _epoch(iso: str) -> int:
    return int(np.datetime64(iso, "D").astype(np.int64))


def _monday_on_or_before(epoch_day: int) -> int:
    return epoch_day - ((epoch_day + 3) % 7)        # 1970-01-01 was a Thursday


def track_p_split(day0: int) -> Split:
    def week(iso: str) -> int:
        d = _epoch(iso) - day0
        if d % 7:
            raise ValueError(f"{iso} is not a Monday relative to day 0")
        return d // 7

    dev = tuple(range(week(P_DEV_FIRST), week(P_DEV_LAST) + 1))
    inner = tuple(w for w in dev if w >= week(P_INNER_FIRST))
    hold = tuple(range(week(P_HOLD_FIRST), week(P_HOLD_LAST) + 1))
    return Split(train=dev, inner=inner, evaluate=hold, unused=tuple(week(u) for u in P_UNUSED))


def iex_evening_stress(xlsx: Path, day0: int, n_days: int) -> tuple[np.ndarray, np.ndarray]:
    """Per day: the share of the four evening hours (18-21 IST) priced at or above the trailing 28-day 85th
    percentile (``grid_stress.stress_flags``), and whether at least two were. NaN where any evening hour is unknown."""
    import pandas as pd

    from ..grid_stress import load_iex_dam_hourly, stress_flags

    flags = stress_flags(load_iex_dam_hourly(str(xlsx)))
    ev = flags[flags.index.hour.isin([18, 19, 20, 21])].copy()
    ev["known"] = ev["threshold"].notna() & ev["price_rs_kwh"].notna()
    ev["day"] = (ev.index.normalize() - pd.Timestamp("1970-01-01")).days - day0
    g = ev.groupby("day").agg(n=("known", "sum"), s=("stress", "sum"))
    share = np.full(n_days, np.nan)
    stressed = np.zeros(n_days, bool)
    for d, row in g.iterrows():
        di = int(d)
        if 0 <= di < n_days and int(row["n"]) == 4:
            share[di] = float(row["s"]) / 4.0
            stressed[di] = int(row["s"]) >= G_STRESSED_HOURS
    return share, stressed


def esmi_dataset(src: Path, iex: Path | None = None, no_supply_below: float = V_NO_SUPPLY,
                 latency: int = LATENCY_DAYS) -> tuple[Dataset, dict[str, Any]]:
    """The Track P daily table from every ESMI data file in ``src`` (REAL PUBLIC DATA once supplied)."""
    from .esmi import merge_files, read_data_file, read_locations, sniff

    files = sorted(p for p in Path(src).iterdir() if p.is_file() and sniff(p)[0] == "data")
    loc_files = sorted(p for p in Path(src).iterdir() if p.is_file() and sniff(p)[0] == "locations")
    if not files or len(loc_files) != 1:
        raise ValueError("need at least one ESMI data file and exactly one location file")
    import pandas as pd

    parts = [read_data_file(p, end=pd.Timestamp(P_DATA_END), no_supply_below=no_supply_below) for p in files]
    first, merged, counts = merge_files(parts)
    if not merged:
        raise ValueError("no usable ESMI rows")
    keys = sorted(merged)
    day0 = _monday_on_or_before(min(first.values()))
    n_days = _epoch(P_DATA_END) - day0 + 1
    shape = (len(keys), n_days)
    daily = {f: (np.full(shape, np.nan) if f in DAILY_FLOAT else np.zeros(shape, np.int32)) for f in DAILY_FIELDS}
    for i, k in enumerate(keys):
        off = first[k] - day0
        n = min(len(merged[k]["known_min"]), n_days - off)
        for f in DAILY_FIELDS:
            daily[f][i, off: off + n] = merged[k][f][:n]
    loc = read_locations(loc_files[0])
    attrs: dict[str, np.ndarray] = {}
    for col, name in (("Category", "category"), ("Connection type", "connection_type")):
        attrs[name] = np.array([str(loc[col].get(k, "unknown")) or "unknown" for k in keys])
    attrs["state"] = np.array(["Maharashtra" if str(loc["State"].get(k, "")).strip().lower() == "maharashtra"
                               else ("unknown" if k not in loc.index else "other") for k in keys])
    share = stressed = None
    if iex is not None:
        share, stressed = iex_evening_stress(Path(iex), day0, n_days)
    ds = Dataset(name="ESMI-v2.0", track="P", keys=keys, daily=daily,
                 latency=np.full(shape, latency, np.int16), attrs=attrs, stress_share=share,
                 stressed_evening=stressed, base_latency=latency, day0=day0, label=REAL_LABEL,
                 meta={"no_supply_below": no_supply_below, "latency": latency, "iex": iex is not None})
    report = {"files": [p.stats for p in parts], "merge": dict(counts), "locations": len(keys),
              "located": int(sum(k in loc.index for k in keys)), "day0": str(np.datetime64(day0, "D")),
              "n_days": n_days, "location_file_duplicate_keys": int(loc.attrs.get("duplicate_keys", 0))}
    return ds, report


def run_track_p(ds: Dataset) -> dict[str, Any]:
    """05 A12 step 3: A5-A10 exactly, with the per-location tallies the cluster bootstrap needs."""
    if ds.day0 is None:
        raise ValueError("Track P needs a calendar day 0")
    res = evaluate_dataset(ds, track_p_split(ds.day0), ledger=True, tallies=True)
    return res
