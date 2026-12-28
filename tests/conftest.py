"""Repository-wide guard (Stage 4 v1.3, REQ-PROV-04 / REQ-REG-08): no test may change a protected file.

At session start every file under the protected roots (docs/, submission/, scenarios/, published reports, ...) is
hashed; at session end the hashes are compared. Any change, addition or deletion fails the session. The published
benchmark is additionally pinned to the SHA-256 it had at the audited commit 878e182. The comparison logic lives in
``tests/_protected_guard.py`` so that a test can prove the guard really fails a session (Stage 5B, F-13).

The session header also states whether this interpreter is the pinned reference platform for EXACT legacy regression
(DEC-12): there the legacy-projection tests are strict; elsewhere they are report-only (Stage 5B, F-01).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from _protected_guard import problems, snapshot

REPO = Path(__file__).resolve().parents[1]
PUBLISHED_BENCHMARK = REPO / "docs" / "results" / "benchmark.json"
PUBLISHED_BENCHMARK_SHA256 = "d681869fb5db91b060525891cbf0f1d0602c42e966035447fe54242b29fbc6ee"
# Roots that tests must never modify. src/ and tests/ are excluded here only because importing them writes
# __pycache__; the result writers refuse them regardless (safe_io.BUILTIN_PROTECTED).
GUARDED = ("docs", "submission", "scenarios", "research", "evidence", "README.md", "RUNNING.md", "CLAUDE.md",
           "protected_paths.txt", "constraints.txt", "pyproject.toml")

_BEFORE: dict[str, str] = {}


def pytest_report_header(config: pytest.Config) -> list[str]:
    from urjasetu.lab.provenance import reference_platform_status

    st = reference_platform_status()
    if st["is_reference"]:
        return ["legacy regression platform: REFERENCE (exact legacy-projection assertions are STRICT)"]
    return [f"legacy regression platform: NON-REFERENCE (legacy-projection comparison is REPORT-ONLY; "
            f"differs from reference in {sorted(st['mismatches'])})"]


def pytest_sessionstart(session: pytest.Session) -> None:
    _BEFORE.update(snapshot(REPO, GUARDED))


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    found = problems(_BEFORE, snapshot(REPO, GUARDED), PUBLISHED_BENCHMARK, PUBLISHED_BENCHMARK_SHA256)
    if found:
        print("\nPROTECTED-PATH GUARD FAILED:\n  " + "\n  ".join(found))
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
