"""di-5.0.1: the point-in-time Track P path (docs/phase5/05 Part C, erratum E3; owner action P5-16).

The defect (docs/phase5/11 §5 finding 15, reproduced on SYNTHETIC files in tests/test_di_pit.py): the frozen
``minutes.daily_from_minutes`` classifies a no-supply run by its full length and credits it to the day it starts,
and FLATLINE marks every day a stuck run touches. So the daily row of the latest usable day D could use minutes of
D + 1, which are not available at as_of.

The registered contract (05 Part C, E3):
- Day d is the half-open interval [d 00:00, d + 1 00:00) IST, minutes 1440 d to 1440 d + 1439.
- At as_of, a location's minutes are usable only for its available days (d + 1 + L <= the as_of day). Every other
  minute is treated exactly as A3 treats an unknown minute: it ends a run, and the run keeps its observed length.
- So a run that crosses the end of D is one right-censored event at as_of: still credited to its start day, with the
  length observed up to the cut. The cut never splits it into two events. Once D + 1 is available, the same event is
  seen with its full length, still credited to its start day. (Runs are not joined across ESMI files, as in the
  frozen reader: a run crossing the boundary between two files is two runs in both tables.)
- Labels (A4) are unchanged: they describe the week after as_of, are computed from the full series and are never
  decision inputs.

How it is built: the frozen di-5.0 modules are not edited, so their fingerprint (05 Part B, ``76b5d949c83a8e03``)
still reproduces the published Track S holdout. This module reuses them unchanged. For the duration of one call it
substitutes the module-level names that the frozen reader and evaluation look up (``esmi.daily_from_minutes``,
``esmi.read_data_file``, ``esmi.merge_files`` and ``evaluate.build_panel``) with versions that also produce the
decision-time view, and it always restores them. Tests check that, with no run crossing midnight, every output
equals the frozen output exactly.

HONESTY NOTES
- Nothing here downloads or reads ESMI by itself. Until the owner supplies the files, this path has run only on
  SYNTHETIC files written in the ESMI layout.
- ESMI records observation times only (date, hour, minute). Availability is modelled (the end of day d plus L,
  ASSUMED), and ingestion time is when the pipeline reads the file. Late or re-sent records cannot be identified.
- Only constant latency is supported (Track P uses L = 1, and L = 3 as a sensitivity). Anything else is refused.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

from . import esmi as _esmi
from . import evaluate as _evaluate
from . import features as _features
from . import minutes as _minutes
from .config import LATENCY_DAYS, MIN_PER_DAY, V_NO_SUPPLY
from .experiment import DI_DIR, ENGINE_MODULES5, EXTRA_FILES, track_p_split
from .features import Dataset, Panel, week_frame, week_labels
from .minutes import DAILY_FIELDS, DAILY_FLOAT, QC_BAD_HOUR, QC_CONFLICT, QC_DUPLICATE, QC_RENAMED

TRACKP_ENGINE_VERSION = "di-5.0.1"
PIT_CONTRACT = ("day d = [d 00:00, d+1 00:00) IST; at as_of only available days are usable; every other minute is "
                "unknown (A3): it ends a run, which keeps its observed length")
# Modules added by di-5.0.1. Its fingerprint covers these plus every di-5.0 engine module and the shared files.
PIT_MODULES = ("pit.py", "interpret.py")
# Quality bits the reader sets per hour slot (A3, C9, C11). daily_from_minutes sets only FLATLINE and IMPLAUSIBLE.
READER_BITS = QC_DUPLICATE | QC_CONFLICT | QC_BAD_HOUR | QC_RENAMED

# The frozen functions, captured at import time, before any substitution.
_FROZEN_DAILY = _minutes.daily_from_minutes
_FROZEN_READ = _esmi.read_data_file
_FROZEN_MERGE = _esmi.merge_files
_FROZEN_BUILD_PANEL = _features.build_panel


def code_fingerprint501() -> str:
    """The di-5.0.1 fingerprint: every di-5.0 engine module, the shared files, then the di-5.0.1 modules."""
    h = hashlib.sha256(TRACKP_ENGINE_VERSION.encode())
    for name in ENGINE_MODULES5:
        h.update(f"di/{name}".encode())
        h.update((DI_DIR / name).read_bytes())
    for p in EXTRA_FILES:
        h.update(f"urjasetu/{p.name}".encode())
        h.update(p.read_bytes())
    for name in PIT_MODULES:
        h.update(f"di/{name}".encode())
        h.update((DI_DIR / name).read_bytes())
    return h.hexdigest()[:16]


@contextmanager
def _substituted(module: Any, name: str, replacement: Callable[..., Any], expected: Callable[..., Any]
                 ) -> Iterator[None]:
    """Replace ``module.name`` for one call and always restore it. Refuses if it is not the frozen function."""
    current = getattr(module, name)
    if current is not expected:
        raise RuntimeError(f"{module.__name__}.{name} is not the frozen di-5.0 function; refusing to substitute it")
    setattr(module, name, replacement)
    try:
        yield
    finally:
        setattr(module, name, current)


# ------------------------------------------------------------------------------------------- minutes

def crossing_days(v: np.ndarray, no_supply_below: float = V_NO_SUPPLY) -> np.ndarray:
    """Days d whose end is crossed by a run the daily row depends on: a no-supply run, or a pair of identical supplied
    readings (a possible FLATLINE). Only these rows can differ when the minutes after d are unknown."""
    v = np.asarray(v, float)
    nd = v.size // MIN_PER_DAY
    if nd < 2:
        return np.zeros(0, np.int64)
    finite = np.isfinite(v)
    known = finite & ~(v > _minutes.V_IMPLAUSIBLE)
    nosup = known & (v < no_supply_below)
    sup = known & ~nosup
    e = np.arange(1, nd) * MIN_PER_DAY - 1           # the last minute of days 0 .. nd - 2
    a, b = v[e], v[e + 1]
    cross = (nosup[e] & nosup[e + 1]) | (sup[e] & sup[e + 1] & (a == b))
    return np.flatnonzero(cross).astype(np.int64)


def cut_daily_from_minutes(v: np.ndarray, no_supply_below: float = V_NO_SUPPLY
                           ) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """(full, cut): the frozen A3 table, and the table in which row d is computed as if every minute after day d were
    unknown. Row d of ``cut`` is what day d's row could be at an as_of whose latest usable day is d.

    Only days crossed by a run differ (``crossing_days``). For those, row d is recomputed by the frozen function on
    days d - 1 and d: a run that began before d - 1 and reaches d is longer than a day in that window, so it is
    sustained and FLATLINE-length either way, and it is credited to a day before d either way."""
    full = _FROZEN_DAILY(v, no_supply_below)
    cut = {f: a.copy() for f, a in full.items()}
    v = np.asarray(v, float)
    for d in crossing_days(v, no_supply_below):
        lo = max(0, int(d) - 1) * MIN_PER_DAY
        w = _FROZEN_DAILY(v[lo: (int(d) + 1) * MIN_PER_DAY], no_supply_below)
        for f in DAILY_FIELDS:
            cut[f][d] = w[f][-1]
    return full, cut


def daily_as_of_reference(v: np.ndarray, last_day: int, no_supply_below: float = V_NO_SUPPLY
                          ) -> dict[str, np.ndarray]:
    """The contract stated directly, for tests: the frozen table of the series truncated at the end of ``last_day``
    (a series end cuts runs, exactly like unknown minutes do)."""
    return _FROZEN_DAILY(np.asarray(v, float)[: (last_day + 1) * MIN_PER_DAY], no_supply_below)


# ------------------------------------------------------------------------------------------- ESMI files

def read_data_file_pit(path: Path, start: Any = None, end: Any = None, no_supply_below: float = V_NO_SUPPLY,
                       chunk_rows: int = _esmi.CHUNK_ROWS) -> tuple[_esmi.FileDaily, _esmi.FileDaily]:
    """The frozen ``esmi.read_data_file`` (unchanged), plus the cut table of every location in the file.

    The reader's own hour-slot flags (DUPLICATE, CONFLICT, BAD_HOUR, RENAMED) are copied to the cut table; they do
    not depend on any later minute."""
    cuts: list[dict[str, np.ndarray]] = []

    def recording(series: np.ndarray, nsb: float = V_NO_SUPPLY) -> dict[str, np.ndarray]:
        full, cut = cut_daily_from_minutes(series, nsb)
        cuts.append(cut)
        return full

    with _substituted(_esmi, "daily_from_minutes", recording, _FROZEN_DAILY):
        fd = _FROZEN_READ(path, start, end, no_supply_below, chunk_rows)
    if len(cuts) != len(fd.daily):
        raise RuntimeError("the frozen reader called daily_from_minutes an unexpected number of times")
    cut_daily: dict[str, dict[str, np.ndarray]] = {}
    for key, cut in zip(fd.daily, cuts, strict=True):
        cut["qc"] = cut["qc"] | (fd.daily[key]["qc"] & READER_BITS)
        cut_daily[key] = cut
    return fd, _esmi.FileDaily(first_day=dict(fd.first_day), daily=cut_daily, stats=fd.stats,
                               bad_date_by_key=fd.bad_date_by_key)


def esmi_dataset_pit(src: Path, iex: Path | None = None, no_supply_below: float = V_NO_SUPPLY,
                     latency: int = LATENCY_DAYS) -> tuple[Dataset, dict[str, np.ndarray], dict[str, Any]]:
    """(dataset, cut table, report). The dataset and report are exactly those of the frozen
    ``experiment.esmi_dataset``; the cut table has the same shape and day 0. Cross-file merging applies the frozen
    rule (C9) to each table separately."""
    from .experiment import esmi_dataset

    cut_parts: list[_esmi.FileDaily] = []
    merged_cut: list[tuple[dict[str, int], dict[str, dict[str, np.ndarray]], Any]] = []

    def reading(path: Path, start: Any = None, end: Any = None, no_supply_below: float = V_NO_SUPPLY,
                chunk_rows: int = _esmi.CHUNK_ROWS) -> _esmi.FileDaily:
        full, cut = read_data_file_pit(path, start, end, no_supply_below, chunk_rows)
        cut_parts.append(cut)
        return full

    def merging(parts: list[_esmi.FileDaily]) -> Any:
        if len(parts) != len(cut_parts):
            raise RuntimeError("merge_files saw a different set of files than were read")
        merged_cut.append(_FROZEN_MERGE(cut_parts))
        return _FROZEN_MERGE(parts)

    with _substituted(_esmi, "read_data_file", reading, _FROZEN_READ), \
            _substituted(_esmi, "merge_files", merging, _FROZEN_MERGE):
        ds, report = esmi_dataset(Path(src), iex, no_supply_below=no_supply_below, latency=latency)
    if len(merged_cut) != 1 or ds.day0 is None:
        raise RuntimeError("the frozen dataset builder did not merge exactly once")
    first, merged, _ = merged_cut[0]
    if sorted(merged) != ds.keys:
        raise RuntimeError("the cut table has different locations from the dataset")
    shape = (ds.n_loc, ds.n_days)
    cut = {f: (np.full(shape, np.nan) if f in DAILY_FLOAT else np.zeros(shape, np.int32)) for f in DAILY_FIELDS}
    for i, k in enumerate(ds.keys):
        off = first[k] - ds.day0
        n = min(len(merged[k]["known_min"]), ds.n_days - off)
        for f in DAILY_FIELDS:
            cut[f][i, off: off + n] = merged[k][f][:n]
    ds.meta["pit"] = TRACKP_ENGINE_VERSION
    return ds, cut, report


def cut_differences(ds: Dataset, cut: dict[str, np.ndarray]) -> dict[str, int]:
    """Location-days on which the cut table differs from the frozen table, per field (descriptive)."""
    out = {f: int((~np.isclose(ds.daily[f], cut[f], equal_nan=True) if f in DAILY_FLOAT
                   else ds.daily[f] != cut[f]).sum()) for f in DAILY_FIELDS}
    rows = np.zeros(ds.daily["known_min"].shape, bool)
    for f in DAILY_FIELDS:
        rows |= ~np.isclose(ds.daily[f], cut[f], equal_nan=True) if f in DAILY_FLOAT else ds.daily[f] != cut[f]
    out["location_days"] = int(rows.sum())
    return out


# ------------------------------------------------------------------------------------------- the as_of view

def as_of_view(ds: Dataset, cut: dict[str, np.ndarray], week: int) -> Dataset:
    """The daily table as it could be computed at as_of(week): days up to D only, with day D's row from the cut
    table. Days after D are not in the view at all."""
    if not np.all(ds.latency == ds.base_latency):
        raise ValueError("di-5.0.1 supports constant latency only (Track P: L = 1, or L = 3 as a sensitivity)")
    a = 7 * week
    D = a - 1 - ds.base_latency
    if D < 0:
        raise ValueError(f"week {week}: no usable day before as_of")
    if ds.n_days <= D:
        raise ValueError(f"week {week}: as_of is after the data end")
    daily = {f: np.concatenate([ds.daily[f][:, :D], cut[f][:, D: D + 1]], axis=1) for f in DAILY_FIELDS}

    def head(x: np.ndarray | None) -> np.ndarray | None:
        return None if x is None else x[: D + 1]

    return Dataset(**{**ds.__dict__, "daily": daily, "latency": ds.latency[:, : D + 1],
                      "stress_share": head(ds.stress_share), "stressed_evening": head(ds.stressed_evening)})


def build_panel_pit(ds: Dataset, cut: dict[str, np.ndarray], weeks: list[int] | tuple[int, ...]) -> Panel:
    """``features.build_panel`` with every decision input taken from the as_of view (frozen ``week_frame``), and the
    labels exactly as registered (frozen ``week_labels`` on the full table)."""
    pre = _features._Pre(ds)
    frames = [week_frame(as_of_view(ds, cut, w), w) for w in weeks]
    labels = [week_labels(ds, w, pre) for w in weeks]
    stack = np.stack
    return Panel(weeks=np.array(weeks, np.int64), as_of=np.array([f["as_of"] for f in frames], np.int64),
                 D=np.array([f["D"] for f in frames], np.int64),
                 X={k: stack([f["X"][k] for f in frames]) for k in _features.FEATURES},
                 codes={k: stack([f["codes"][k] for f in frames]) for k in _features.EXCLUSION_CODES},
                 E=stack([f["E"] for f in frames]), Q=stack([f["Q"] for f in frames]),
                 K=np.array([f["K"] for f in frames], np.int64),
                 y=stack([lab["y"] for lab in labels]), y_all=stack([lab["y_all"] for lab in labels]),
                 severe=stack([lab["severe"] for lab in labels]), lead_h=stack([lab["lead_h"] for lab in labels]))


def evaluate_dataset_pit(ds: Dataset, cut: dict[str, np.ndarray], split: Any, **kwargs: Any) -> dict[str, Any]:
    """The frozen ``evaluate.evaluate_dataset`` (A5-A10, unchanged) on the as_of panel."""

    def panel(ds2: Dataset, weeks: Any) -> Panel:
        if ds2 is not ds:
            raise RuntimeError("evaluate_dataset built a panel for a different dataset")
        return build_panel_pit(ds, cut, weeks)

    with _substituted(_evaluate, "build_panel", panel, _FROZEN_BUILD_PANEL):
        res = _evaluate.evaluate_dataset(ds, split, **kwargs)
    res["pit"] = {"engine": TRACKP_ENGINE_VERSION, "contract": PIT_CONTRACT}
    return res


def run_track_p_pit(ds: Dataset, cut: dict[str, np.ndarray]) -> dict[str, Any]:
    """05 A12 step 3 under erratum E3: A5-A10 exactly, decision inputs from the as_of view."""
    if ds.day0 is None:
        raise ValueError("Track P needs a calendar day 0")
    return evaluate_dataset_pit(ds, cut, track_p_split(ds.day0), ledger=True, tallies=True)


# ------------------------------------------------------------------------------------------- audit counts

def audit_counts(ds: Dataset, report: dict[str, Any]) -> dict[str, Any]:
    """The label-free counts the di-5.0.1 quality gate (``interpret.quality_gate``) reads. Event counts come from
    development days only (before 2017-12-25, the unused week); nothing from the holdout period except whether a
    monitor was observed."""
    from .config import P_HOLD_FIRST, P_UNUSED
    from .interpret import Q_C_MIN_OBSERVED_DAYS, Q_E_MIN_DEV_OBSERVED_DAYS
    from .minutes import QC_FLATLINE, QC_IMPLAUSIBLE, observed

    def day(iso: str) -> int:
        return int(np.datetime64(iso, "D").astype(np.int64)) - int(ds.day0 or 0)

    # Q-T counts only files that contribute rows inside the registered window. The July-December 2019 file, left out
    # by date (A3), has a corrupted Hour column; its bad hours are counted by the frozen reader before the date
    # filter, and must not decide Q-T.
    def in_window(f: dict[str, Any]) -> int:
        return int(f.get("rows", 0) - f.get("no_name", 0) - f.get("bad_date", 0) - f.get("bad_hour", 0)
                   - f.get("outside_window", 0))

    all_files = report.get("files", [])
    files = [f for f in all_files if in_window(f) > 0]
    with_data = ds.daily["known_min"] > 0
    obs = observed(ds.daily)
    dev_end = day(P_UNUSED[0])
    hold_from = day(P_HOLD_FIRST)
    flagged = ((ds.daily["qc"] & QC_FLATLINE) > 0) & with_data
    implausible = ((ds.daily["qc"] & QC_IMPLAUSIBLE) > 0) & with_data
    in_dev = obs[:, :dev_end].sum(axis=1) >= Q_E_MIN_DEV_OBSERVED_DAYS
    dev_sust = ((ds.daily["n_sust"][:, :dev_end] > 0) & obs[:, :dev_end]).any(axis=1) & in_dev
    return {"files_in_window": len(files),
            "files_out_of_window": sorted(str(f.get("file")) for f in all_files if in_window(f) <= 0),
            "named_rows": int(sum(f.get("rows", 0) - f.get("no_name", 0) for f in files)),
            "bad_time_rows": int(sum(f.get("bad_date", 0) + f.get("bad_hour", 0) for f in files)),
            "conflict_hours": int(sum(f.get("conflict_hours", 0) for f in files)),
            "location_days_with_data": int(with_data.sum()), "flagged_location_days": int(flagged.sum()),
            "implausible_location_days": int(implausible.sum()), "locations_with_dev_days": int(in_dev.sum()),
            "locations": int(ds.n_loc), "located": int(report.get("located", 0)),
            "locations_with_dev_sustained": int(dev_sust.sum()),
            "locations_covering_holdout": int((obs[:, hold_from:].sum(axis=1) >= Q_C_MIN_OBSERVED_DAYS).sum())}
