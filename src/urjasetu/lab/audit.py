"""Append-only, hash-chained audit trail (FR-AUD-01, TM-09).

Tamper-EVIDENT, not tamper-proof: each entry's SHA-256 covers its content and the previous hash, so editing,
reordering, inserting or deleting an entry breaks the chain, and the head hash plus entry count recorded beside the
chain expose a truncated tail. The hashes are not keyed or signed, so someone who rewrites the whole trail can
recompute them; non-repudiation would need the head hash anchored somewhere the writer cannot change.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

GENESIS = "0" * 64


def _digest(prev: str, entry: dict[str, Any]) -> str:
    body = json.dumps(entry, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256((prev + body).encode()).hexdigest()


def chain(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out, prev = [], GENESIS
    for i, e in enumerate(entries):
        rec = {"seq": i, **e}
        h = _digest(prev, rec)
        out.append({**rec, "prev_hash": prev, "hash": h})
        prev = h
    return out


def head(chained: list[dict[str, Any]]) -> str:
    """Hash of the last entry (GENESIS for an empty trail): recorded beside the chain to expose truncation."""
    return str(chained[-1]["hash"]) if chained else GENESIS


def verify(chained: list[Any], expected_head: str | None = None, expected_count: int | None = None) -> tuple[bool, int | None]:
    """Return (ok, index_of_first_bad_entry). A malformed entry, a broken link, a missing tail (when the expected
    head or count is given) all fail; the index is where the trail stops being trustworthy."""
    prev = GENESIS
    for i, rec in enumerate(chained):
        if not isinstance(rec, dict) or not isinstance(rec.get("hash"), str):
            return False, i
        body = {k: v for k, v in rec.items() if k not in ("prev_hash", "hash")}
        if rec.get("prev_hash") != prev or rec.get("seq") != i or _digest(prev, body) != rec["hash"]:
            return False, i
        prev = rec["hash"]
    if expected_count is not None and len(chained) != expected_count:
        return False, min(len(chained), expected_count)
    if expected_head is not None and prev != expected_head:
        return False, len(chained)
    return True, None
