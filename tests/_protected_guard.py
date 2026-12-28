"""The protected-file session guard as plain functions (Stage 4 v1.3, REQ-REG-08; Stage 5B F-13).

``tests/conftest.py`` snapshots every file under the guarded roots at session start and compares at session end; any
change, addition or deletion, or a published-benchmark hash other than the pinned one, fails the session.
``tests/lab/test_stage5b_remediation.py`` runs a throw-away pytest session against a temporary repository to prove the
guard actually fails a session that modifies a guarded file.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from pathlib import Path


def snapshot(repo: Path, guarded: Iterable[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for rel in guarded:
        p = repo / rel
        if not p.exists():
            continue
        files = [p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file() and "__pycache__" not in x.parts)
        for f in files:
            out[f.relative_to(repo).as_posix()] = hashlib.sha256(f.read_bytes()).hexdigest()
    return out


def problems(before: dict[str, str], after: dict[str, str], benchmark: Path, benchmark_sha256: str) -> list[str]:
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    bench = hashlib.sha256(benchmark.read_bytes()).hexdigest() if benchmark.exists() else None
    out = []
    if changed:
        out.append(f"protected files changed during the test session: {changed[:20]}")
    if bench != benchmark_sha256:
        out.append(f"published benchmark.json hash is {bench}, expected {benchmark_sha256}")
    return out
