"""Phase 5 seed registry (docs/phase5/05 A13). Every earlier range is forbidden for every Phase 5 purpose.

The whole 970000-979999 space was searched on 2026-12-23 on every local and remote ref and in ``runs/``: no tracked
file or run uses a seed in it; the only matches were hexadecimal fragments inside SHA-256 strings, decimal fractions
and two byte sizes (docs/phase5/03, Gate 2).
"""

from __future__ import annotations

from collections.abc import Iterable

from .config import WORLD_TYPES

CALIBRATION_SEEDS = tuple(range(970001, 970011))   # base-hazard calibration, type I only
DEV_SEEDS = tuple(range(971001, 971041))           # development: I, N, G, IW repeating (10 of each)
DEMO_SEEDS = tuple(range(975001, 975005))          # the workbench: I, N, G, IW; never a gate
HOLDOUT_SEEDS = tuple(range(979001, 979061))       # protocol-v5 Track S holdout: once, from the registered commit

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
    ("Phase 4 calibration", 960001, 960010),
    ("Phase 4 development", 961001, 961040),
    ("Phase 4 demonstration", 965001, 965010),
    ("Phase 4 holdout", 969001, 969060),
)

_PURPOSES = {"calibration": CALIBRATION_SEEDS, "dev": DEV_SEEDS, "demo": DEMO_SEEDS, "holdout": HOLDOUT_SEEDS}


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


def world_type(seed: int) -> str:
    """Calibration worlds are type I; the other ranges repeat I, N, G, IW in seed order (05 A13)."""
    purpose = purpose_of(seed)
    if purpose is None:
        raise ValueError(f"seed {seed} is not a registered Phase 5 seed")
    if purpose == "calibration":
        return "I"
    return WORLD_TYPES[(seed - _PURPOSES[purpose][0]) % len(WORLD_TYPES)]


def check_seeds5(seeds: Iterable[int], purpose: str) -> list[int]:
    """Refuse any earlier seed, and any seed outside the purpose's own Phase 5 range."""
    if purpose not in _PURPOSES:
        raise ValueError(f"unknown Phase 5 seed purpose {purpose!r}")
    out = [int(s) for s in seeds]
    if not out:
        raise ValueError("no seeds")
    bad = [(s, forbidden_reason(s)) for s in out if forbidden_reason(s)]
    if bad:
        raise ValueError(f"seed {bad[0][0]} is forbidden for Phase 5 work ({bad[0][1]})")
    wrong = sorted(set(out) - set(_PURPOSES[purpose]))
    if wrong:
        raise ValueError(f"seeds {wrong[:5]} are not registered for Phase 5 purpose {purpose!r}")
    return out
