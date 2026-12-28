"""Phase 3 seed registry (docs/phase3/02 §2). Every earlier range is forbidden for every Phase 3 purpose.

The ranges were checked on 2026-12-23 against the repository, ``runs/`` and git history: no standalone number in
951000-952999 or 959000-959999 had ever been used (the only matches were hash fragments, float digits and a byte count).
"""

from __future__ import annotations

from collections.abc import Iterable

DIAGNOSTIC_SEEDS = tuple(range(951001, 951041))  # Phase B: diagnosis of the frozen v2 engine (no v3 policy runs here)
DEV_SEEDS = tuple(range(952001, 952041))         # Phase C: development of v3 policies (tuning allowed)
HOLDOUT_SEEDS = tuple(range(959001, 959061))     # protocol-v3 confirmatory run: once, after registration

FORBIDDEN_RANGES: tuple[tuple[str, int, int], ...] = (
    ("v1 burned (Stage 5 benchmark)", 20261121, 20261130),
    ("v1 burned (external playbook)", 20261201, 20261230),
    ("v1 development and A-7 calibration", 910001, 910030),
    ("v1 holdout", 920001, 920040),
    ("reserved: arm F readiness redesign (docs/prototype/10)", 930001, 930040),
    ("v2 calibration", 941001, 941030),
    ("v2 calibration validation", 942001, 942020),
    ("v2 development", 943001, 943040),
    ("v2 holdout", 949001, 949060),
)

_PURPOSES = {"diagnostic": frozenset(DIAGNOSTIC_SEEDS), "dev": frozenset(DEV_SEEDS),
             "holdout": frozenset(HOLDOUT_SEEDS)}


def forbidden_reason(seed: int) -> str | None:
    for why, lo, hi in FORBIDDEN_RANGES:
        if lo <= seed <= hi:
            return why
    return None


def check_seeds3(seeds: Iterable[int], purpose: str) -> list[int]:
    """Refuse any earlier seed, and any seed outside the purpose's own Phase 3 range."""
    if purpose not in _PURPOSES:
        raise ValueError(f"unknown Phase 3 seed purpose {purpose!r}")
    out = [int(s) for s in seeds]
    if not out:
        raise ValueError("no seeds")
    bad = [(s, forbidden_reason(s)) for s in out if forbidden_reason(s)]
    if bad:
        raise ValueError(f"seed {bad[0][0]} is forbidden for Phase 3 work ({bad[0][1]})")
    wrong = sorted(set(out) - _PURPOSES[purpose])
    if wrong:
        raise ValueError(f"seeds {wrong[:5]} are not registered for Phase 3 purpose {purpose!r}")
    return out
