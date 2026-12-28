"""Phase 4 seed registry (docs/phase4/02 A11). Every earlier range is forbidden for every Phase 4 purpose.

The whole 960000-969999 space was searched on 2026-12-23 on all 32 local and remote refs and in ``runs/``: no tracked
file contains a six-digit number in it; the only match in ``runs/`` is a digit fragment (966405) inside a v1 manifest
(docs/phase4/00 §5).
"""

from __future__ import annotations

from collections.abc import Iterable

CALIBRATION_SEEDS = tuple(range(960001, 960011))  # world load level, no-action outcomes only (02 A2.4)
DEV_SEEDS = tuple(range(961001, 961041))          # development (tuning of UrjaSetu's internals allowed, 02 A12)
DEMO_SEEDS = tuple(range(965001, 965011))         # demonstration and user interface; never a gate
HOLDOUT_SEEDS = tuple(range(969001, 969061))      # protocol-v4 confirmatory run: once, from the registered commit
CONTROL_SEEDS = HOLDOUT_SEEDS[:10]                # negative controls N1-N8 inside the holdout (02 A9)
DEV_CONTROL_SEEDS = DEV_SEEDS[:10]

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
    ("Phase 3 diagnosis", 951001, 951040),
    ("Phase 3 development", 952001, 952040),
    ("Phase 3 holdout", 959001, 959060),
)

_PURPOSES = {"calibration": frozenset(CALIBRATION_SEEDS), "dev": frozenset(DEV_SEEDS),
             "demo": frozenset(DEMO_SEEDS), "holdout": frozenset(HOLDOUT_SEEDS)}


def forbidden_reason(seed: int) -> str | None:
    for why, lo, hi in FORBIDDEN_RANGES:
        if lo <= seed <= hi:
            return why
    return None


def purpose_of(seed: int) -> str | None:
    for purpose, members in _PURPOSES.items():
        if seed in members:
            return purpose
    return None


def check_seeds4(seeds: Iterable[int], purpose: str) -> list[int]:
    """Refuse any earlier seed, and any seed outside the purpose's own Phase 4 range."""
    if purpose not in _PURPOSES:
        raise ValueError(f"unknown Phase 4 seed purpose {purpose!r}")
    out = [int(s) for s in seeds]
    if not out:
        raise ValueError("no seeds")
    bad = [(s, forbidden_reason(s)) for s in out if forbidden_reason(s)]
    if bad:
        raise ValueError(f"seed {bad[0][0]} is forbidden for Phase 4 work ({bad[0][1]})")
    wrong = sorted(set(out) - _PURPOSES[purpose])
    if wrong:
        raise ValueError(f"seeds {wrong[:5]} are not registered for Phase 4 purpose {purpose!r}")
    return out
