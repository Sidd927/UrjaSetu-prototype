"""Shared pieces for the VPP tests: one valid home, one matching slot, and the demo at two sizes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest

from urjasetu.vpp.contracts import HomeRecord, Slot
from urjasetu.vpp.service import Demo

from .vpp_records import GOOD


@pytest.fixture
def home() -> Callable[..., HomeRecord]:
    return lambda **changes: replace(GOOD, **changes)


@pytest.fixture
def slot() -> Callable[..., Slot]:
    def make(kw: float = 0.20, start: int = 76, blocks: int = 4, **changes: Any) -> Slot:
        base = Slot(GOOD.household_id, 0, start, blocks, (kw,) * blocks, kw * blocks / 4, 64, 68)
        return replace(base, **changes)

    return make


@pytest.fixture
def demo() -> Demo:
    return Demo("n40", 2026)


@pytest.fixture
def engine() -> Demo:
    """Engine vpp-1.0 alone, without the grid check: the frozen evening, in which ten homes are asked and one is stopped."""
    return Demo("n40", 2026, grid_check=False)


@pytest.fixture
def finished(demo: Demo) -> Demo:
    demo.create()
    demo.notify()
    demo.dispatch()
    demo.settle()
    return demo
