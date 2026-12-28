"""The hash-chained decision ledger (docs/phase5/05 A8), built on ``lab.audit``.

Every location-week decision is an entry; its outcome is appended as a new entry when the label becomes known.
Nothing is overwritten. The chain is tamper-evident, not tamper-proof (see ``lab/audit.py``): the head hash and the
entry count are recorded in the run manifest beside it.

HONESTY NOTES
- A decision entry records a PROPOSED inspection list. No entry records an issued, authorised or completed action.
"""

from __future__ import annotations

import json
from typing import Any

from ..lab.audit import chain, head, verify


def build(entries: list[dict[str, Any]]) -> tuple[str, str, int]:
    """(JSONL text, head hash, entry count)."""
    chained = chain(entries)
    text = "".join(json.dumps(r, sort_keys=True, separators=(",", ":"), default=str) + "\n" for r in chained)
    return text, head(chained), len(chained)


def parse(text: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def check(text: str, expected_head: str | None = None, expected_count: int | None = None) -> tuple[bool, int | None]:
    return verify(parse(text), expected_head, expected_count)


def append(text: str, entries: list[dict[str, Any]]) -> tuple[str, str, int]:
    """Append entries. The earlier part of the chain is re-derived and must be byte-identical (append-only)."""
    old = parse(text)
    ok, bad = verify(old)
    if not ok:
        raise ValueError(f"the existing ledger does not verify (first bad entry {bad})")
    bodies = [{k: v for k, v in r.items() if k not in ("seq", "prev_hash", "hash")} for r in old]
    new_text, new_head, n = build(bodies + entries)
    if not new_text.startswith(text):
        raise ValueError("append would change existing entries")
    return new_text, new_head, n
