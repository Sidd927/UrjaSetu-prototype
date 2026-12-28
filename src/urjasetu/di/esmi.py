"""Reading the Prayas ESMI files into the daily table (docs/phase5/05 A3, A12). Untrusted input: validated, never
executed. Nothing here downloads anything; the owner downloads ESMI v2.0 through the Dataverse guestbook.

HONESTY NOTES
- REAL PUBLIC DATA once the owner supplies it. Until then this module has run only on SYNTHETIC files written in the
  ESMI layout by ``synth.write_esmi_fixture``.
- Files are identified by their header, not their name: the 14 archival sizes are registered (docs/phase5/03 §5),
  the names are not. An unknown header, a missing registered file or an unexpected size stops the audit.
- ESMI locations are consumer premises. The data have no asset mapping, no load and no cause; ESMI dates and hours
  are taken as IST (ASSUMED; the dataset does not say).
- Location names stay in git-ignored run directories; committed outputs aggregate across locations.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..outage_risk import normalise_location
from .config import EXCLUDED_FROM, MIN_PER_DAY, P_DATA_END, V_NO_SUPPLY
from .minutes import DAILY_FIELDS, DAILY_FLOAT, QC_BAD_HOUR, QC_CONFLICT, QC_DUPLICATE, QC_RENAMED, daily_from_minutes

MINUTE_COLS = tuple(f"Min {i}" for i in range(60))
EXPECTED_DATA = ("Location name", "Date", "Hour", *MINUTE_COLS)
EXPECTED_LOCATIONS = ("Location name", "From date", "To date", "District", "State", "Category", "Connection type")
# docs/phase5/03 §3.1 and §5: the 14 archival sizes of ESMI v2.0 (DataCite and Dataverse metadata, 2026-12-23).
REGISTERED_SIZES = (15_311_456, 644_407, 56_731, 205_062_222, 235_647_532, 208_964_288, 187_685_638, 181_410_105,
                    180_982_884, 168_156_428, 141_815_974, 232_186_851, 186_876_236, 241_193_056)
REGISTERED_VERSION = "2.0"
IEX_SHA256 = "d226cc6b5a8442ec8864af312c27485ee317623221fd175e6e2391655016a707"
IEX_SIZE = 3_358_288
CHUNK_ROWS = 100_000


def _clean(col: str) -> str:
    return str(col).replace("\ufeff", "").strip().strip('"').strip()


def sniff(path: Path) -> tuple[str, str]:
    """(kind, separator) from the first line: kind is "data", "locations", "pdf" or "unknown"."""
    with Path(path).open("rb") as fh:
        head = fh.read(65_536)
    if head.startswith(b"%PDF"):
        return "pdf", ""
    line = head.split(b"\n", 1)[0].decode("utf-8", errors="replace").rstrip("\r")
    sep = "\t" if "\t" in line else ","
    cols = tuple(_clean(c) for c in line.split(sep))
    if cols == EXPECTED_DATA:
        return "data", sep
    if cols == EXPECTED_LOCATIONS:
        return "locations", sep
    return "unknown", sep


def parse_dates(values: pd.Series) -> pd.Series:
    """ESMI mixes dd-mm-yyyy (2014-2018) and m/d/yyyy (2019); archival files may use yyyy-mm-dd. The separator and
    the position of the four-digit year disambiguate; anything else is BAD_DATE (NaT)."""
    d = values.astype(str).str.strip().str.strip('"')
    iso = pd.to_datetime(d.where(d.str.match(r"^\d{4}-\d{1,2}-\d{1,2}")), format="%Y-%m-%d", errors="coerce")
    dashed = pd.to_datetime(d.where(d.str.match(r"^\d{1,2}-\d{1,2}-\d{4}")), format="%d-%m-%Y", errors="coerce")
    slashed = pd.to_datetime(d.where(d.str.match(r"^\d{1,2}/\d{1,2}/\d{4}")), format="%m/%d/%Y", errors="coerce")
    return iso.fillna(dashed).fillna(slashed)


def epoch_days(dates: pd.Series) -> np.ndarray:
    """Days since 1970-01-01 (NaT becomes a large negative number; callers drop NaT rows first)."""
    return np.asarray(dates.to_numpy("datetime64[ns]").astype("datetime64[D]").astype(np.int64))


def day_iso(epoch_day: int) -> str:
    return str(np.datetime64(int(epoch_day), "D"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


@dataclass
class FileDaily:
    """One data file's daily table: per location key, the first day (days since 1970-01-01) and the A3 fields."""

    first_day: dict[str, int] = field(default_factory=dict)
    daily: dict[str, dict[str, np.ndarray]] = field(default_factory=dict)
    stats: dict[str, Any] = field(default_factory=dict)
    bad_date_by_key: Counter[str] = field(default_factory=Counter)


def read_data_file(path: Path, start: pd.Timestamp | None = None, end: pd.Timestamp | None = None,
                   no_supply_below: float = V_NO_SUPPLY, chunk_rows: int = CHUNK_ROWS) -> FileDaily:
    """Parse one ESMI minute-wise file into the A3 daily table, with the A3 quality flags.

    Rows outside [start, end] are dropped (05 A11: data end 2019-06-30; the July-December 2019 file is left out).
    BAD_DATE and BAD_HOUR rows are dropped and counted; identical repeated (location, date, hour) rows are kept once
    (DUPLICATE); repeated rows that differ make that hour unknown (CONFLICT).
    """
    kind, sep = sniff(path)
    if kind != "data":
        raise ValueError(f"{Path(path).name}: not an ESMI minute-wise file (header {kind})")
    end = end if end is not None else pd.Timestamp(P_DATA_END)
    cut = min(end, pd.Timestamp(EXCLUDED_FROM) - pd.Timedelta(days=1))
    codes: dict[str, int] = {}
    parts: list[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = []
    out = FileDaily()
    st: Counter[str] = Counter()
    bad_hour_days: dict[int, set[int]] = {}
    raw_names: dict[str, Counter[str]] = {}
    reader = pd.read_csv(path, sep=sep, header=None, skiprows=1, names=list(EXPECTED_DATA),
                         dtype={"Location name": str, "Date": str, "Hour": str}, chunksize=chunk_rows,
                         low_memory=False, keep_default_na=True)
    for chunk in reader:
        st["rows"] += len(chunk)
        names = chunk["Location name"].fillna("").astype(str).str.strip()
        keys = names.map(normalise_location)
        dates = parse_dates(chunk["Date"])
        days = epoch_days(dates)
        hour_num = pd.to_numeric(chunk["Hour"].astype(str).str.strip().str.strip('"'), errors="coerce")
        no_name = keys == ""
        st["no_name"] += int(no_name.sum())
        bad_date = dates.isna() & ~no_name
        for k in keys[bad_date]:
            out.bad_date_by_key[k] += 1
        st["bad_date"] += int(bad_date.sum())
        ok_hour = hour_num.notna() & (hour_num == np.floor(hour_num)) & (hour_num >= 0) & (hour_num <= 23)
        bad_hour = ~no_name & ~bad_date & ~ok_hour
        st["bad_hour"] += int(bad_hour.sum())
        for k, dd in zip(keys[bad_hour], days[bad_hour.to_numpy()], strict=True):
            bad_hour_days.setdefault(codes.setdefault(k, len(codes)), set()).add(int(dd))
        keep = ~no_name & ~bad_date & ok_hour
        if start is not None:
            keep &= dates >= start
        outside = keep & (dates > cut)
        st["outside_window"] += int(outside.sum())
        keep &= ~outside
        if not keep.any():
            continue
        km = keep.to_numpy()
        mins = chunk.loc[keep, list(MINUTE_COLS)].apply(pd.to_numeric, errors="coerce").to_numpy(np.float64)
        k_codes = np.array([codes.setdefault(k, len(codes)) for k in keys[keep]], np.int64)
        hrs = hour_num[keep].to_numpy(np.int64)
        for k, nm in zip(keys[keep], names[keep], strict=True):
            raw_names.setdefault(k, Counter())[nm] += 1
        parts.append((k_codes, days[km], hrs, mins, names[keep].to_numpy(object)))
    inv = {c: k for k, c in codes.items()}
    # RENAMED: rows that came from a variant of the location's usual raw name (an "[Offline]" or spacing variant)
    usual = {k: c.most_common(1)[0][0] for k, c in raw_names.items()}
    out.stats = {"file": Path(path).name, **st}
    if not parts:
        out.stats.update({"locations": 0, "duplicate_rows": 0, "conflict_hours": 0})
        return out
    kc = np.concatenate([p[0] for p in parts])
    od = np.concatenate([p[1] for p in parts])
    hr = np.concatenate([p[2] for p in parts])
    mn = np.concatenate([p[3] for p in parts])
    raw = np.concatenate([p[4] for p in parts])
    rn = np.array([nm != usual[inv[int(c)]] for c, nm in zip(kc, raw, strict=True)], bool)
    order = np.lexsort((hr, od, kc))
    kc, od, hr, mn, rn = kc[order], od[order], hr[order], mn[order], rn[order]
    same_slot = (kc[1:] == kc[:-1]) & (od[1:] == od[:-1]) & (hr[1:] == hr[:-1])
    slot_start = np.concatenate(([True], ~same_slot))
    slot_id = np.cumsum(slot_start) - 1
    n_slots = int(slot_id[-1]) + 1
    first_idx = np.flatnonzero(slot_start)
    sizes = np.bincount(slot_id, minlength=n_slots)
    dup_slots: set[int] = set()
    conflict_slots: set[int] = set()
    for s in np.flatnonzero(sizes > 1):
        rows = mn[first_idx[s]: first_idx[s] + sizes[s]]
        if all(np.array_equal(rows[0], r, equal_nan=True) for r in rows[1:]):
            dup_slots.add(int(s))
        else:
            conflict_slots.add(int(s))
    keep_rows = first_idx
    kc, od, hr, mn = kc[keep_rows], od[keep_rows], hr[keep_rows], mn[keep_rows].copy()
    renamed_slot = np.zeros(n_slots, bool)
    np.logical_or.at(renamed_slot, slot_id, rn)
    for cs in conflict_slots:
        mn[cs, :] = np.nan
    flag = np.zeros(n_slots, np.int32)
    flag[list(dup_slots)] |= QC_DUPLICATE
    flag[list(conflict_slots)] |= QC_CONFLICT
    flag[renamed_slot] |= QC_RENAMED
    out.stats.update({"duplicate_rows": int((sizes[list(dup_slots)] - 1).sum()) if dup_slots else 0,
                      "conflict_hours": len(conflict_slots)})
    bounds = np.flatnonzero(np.concatenate(([True], kc[1:] != kc[:-1], [True])))
    for a, b in pairwise(bounds):
        key = inv[int(kc[a])]
        d0, d1 = int(od[a:b].min()), int(od[a:b].max())
        nd = d1 - d0 + 1
        grid = np.full((nd, 24, 60), np.nan)
        grid[od[a:b] - d0, hr[a:b], :] = mn[a:b]
        daily = daily_from_minutes(grid.reshape(nd * MIN_PER_DAY), no_supply_below)
        day_flags = np.zeros(nd, np.int32)
        np.bitwise_or.at(day_flags, od[a:b] - d0, flag[a:b])
        for day in bad_hour_days.get(int(kc[a]), ()):
            if d0 <= day <= d1:
                day_flags[day - d0] |= QC_BAD_HOUR
        daily["qc"] = daily["qc"] | day_flags
        out.first_day[key] = d0
        out.daily[key] = daily
    out.stats["locations"] = len(out.daily)
    return out


def merge_files(files: list[FileDaily]) -> tuple[dict[str, int], dict[str, dict[str, np.ndarray]], Counter[str]]:
    """Merge files location by location. A location-day present in two files is kept once if the two daily rows are
    identical (DUPLICATE); otherwise the day becomes unknown (CONFLICT; clarification recorded in 05 Part B)."""
    spans: dict[str, tuple[int, int]] = {}
    for f in files:
        for k, d0 in f.first_day.items():
            d1 = d0 + len(f.daily[k]["known_min"]) - 1
            lo, hi = spans.get(k, (d0, d1))
            spans[k] = (min(lo, d0), max(hi, d1))
    first: dict[str, int] = {}
    merged: dict[str, dict[str, np.ndarray]] = {}
    counts: Counter[str] = Counter()
    for k, (lo, hi) in sorted(spans.items()):
        nd = hi - lo + 1
        acc = {f: (np.full(nd, np.nan) if f in DAILY_FLOAT else np.zeros(nd, np.int32)) for f in DAILY_FIELDS}
        filled = np.zeros(nd, bool)
        for f in files:
            if k not in f.daily:
                continue
            dd, off = f.daily[k], f.first_day[k] - lo
            n = len(dd["known_min"])
            sl = slice(off, off + n)
            has = dd["known_min"] > 0
            both = filled[sl] & has
            for i in np.flatnonzero(both):
                j = off + i
                same = all(np.array_equal(np.atleast_1d(acc[fl][j]), np.atleast_1d(dd[fl][i]), equal_nan=True)
                           for fl in DAILY_FIELDS if fl != "qc")
                if same:
                    acc["qc"][j] |= QC_DUPLICATE
                    counts["cross_file_duplicate_days"] += 1
                else:
                    for fl in DAILY_FIELDS:
                        if fl in DAILY_FLOAT:
                            acc[fl][j] = np.nan
                        elif fl != "qc":
                            acc[fl][j] = 0
                    acc["qc"][j] |= QC_CONFLICT | dd["qc"][i]
                    counts["cross_file_conflict_days"] += 1
            new = has & ~filled[sl]
            for fl in DAILY_FIELDS:
                tgt = acc[fl][sl]
                tgt[new] = dd[fl][new]
                if fl == "qc":
                    tgt[~has] |= dd["qc"][~has]
            filled[sl] |= has
        first[k] = lo
        merged[k] = acc
    return first, merged, counts


def read_locations(path: Path) -> pd.DataFrame:
    """The location file, keyed by the normalised name. Duplicated keys keep their first row (counted)."""
    kind, sep = sniff(path)
    if kind != "locations":
        raise ValueError(f"{Path(path).name}: not the ESMI location file (header {kind})")
    df = pd.read_csv(path, sep=sep, dtype=str, keep_default_na=False)
    df.columns = [_clean(c) for c in df.columns]
    df["key"] = df["Location name"].map(normalise_location)
    df.attrs["duplicate_keys"] = int(df["key"].duplicated().sum())
    return df.drop_duplicates("key").set_index("key")


def identity(src: Path) -> dict[str, Any]:
    """Size and SHA-256 of every file in ``src``, matched against the registered archival sizes (a multiset)."""
    rows: list[dict[str, Any]] = []
    for p in sorted(Path(src).iterdir()):
        if not p.is_file() or p.name.startswith("."):
            continue
        kind, sep = sniff(p)
        rows.append({"name": p.name, "size": p.stat().st_size, "sha256": sha256_file(p), "kind": kind,
                     "separator": {"\t": "tab", ",": "comma"}.get(sep, "")})
    want = Counter(REGISTERED_SIZES)
    have = Counter(r["size"] for r in rows)
    missing = sorted((want - have).elements())
    for r in rows:
        r["registered_size"] = r["size"] in want
    unknown = [r["name"] for r in rows if r["kind"] == "unknown" and r["name"].lower().endswith((".tab", ".csv"))]
    n_loc = sum(r["kind"] == "locations" for r in rows)
    ok = not missing and not unknown and n_loc == 1 and any(r["kind"] == "data" for r in rows)
    return {"files": rows, "missing_registered_sizes": missing, "unknown_tabular_files": unknown,
            "location_files": n_loc, "ok": ok}


def iex_identity(path: Path) -> dict[str, Any]:
    size = Path(path).stat().st_size
    sha = sha256_file(path)
    return {"name": Path(path).name, "size": size, "sha256": sha, "ok": sha == IEX_SHA256 and size == IEX_SIZE}
