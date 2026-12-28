"""Every preset through the real engine: invariants hold and each shows the behaviour it exists to test.

Slow (about 25 s): run with `pytest -m slow`; CI runs it as its own step. `urjasetu suite` writes the same results to
docs/results/scenario_suite.{json,md}.
"""

from __future__ import annotations

import pytest

from urjasetu.lab.config import list_presets
from urjasetu.lab.suite import SUITE, run_suite

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def suite() -> dict:
    return run_suite()


def test_every_preset_is_in_the_suite() -> None:
    assert {c.preset for c in SUITE} == set(list_presets())


@pytest.mark.parametrize("preset", [c.preset for c in SUITE])
def test_preset_behaves_as_designed(suite: dict, preset: str) -> None:
    r = next(x for x in suite["rows"] if x["preset"] == preset)
    assert r["invariants_pass"], r["invariant_failures"]
    assert r["behaviour_pass"], f"{r['expected']} -- observed {r['observed']}"
