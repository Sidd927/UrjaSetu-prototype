"""flex-3.0 scenario configuration (SIMULATED). Gate and protocol: docs/phase3/02.

A ``Flex3Scenario`` wraps a frozen v2 scenario (world, feeder, shedding regime, advisory-v2 central behaviour) and
adds only what Phase 3 tests:

* per-DT ratings (``dt_ratings_kva``), so one weak DT can sit among adequate ones (M70);
* ``Phase3Policy``: design choices that development may tune on development seeds only (02 §A8);
* ``Phase3Assumptions``: unmeasured behaviour and operations, changed only in labelled sensitivities.

No household behaviour here has been measured. No quota or allocation-credit rule exists in flex-3.0.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..flex.config import deep_update
from ..flex2.config import Flex2Scenario, scenario2_with
from ..flex2.scenarios import named2

ARMS3 = ("baseline", "forecast_only", "broad", "broad_specific", "targeted", "targeted_specific",
         "operator_support")
HOUSEHOLD_ARMS = ("broad", "broad_specific", "targeted", "targeted_specific")
SPECIFIC_ARMS = frozenset({"broad_specific", "targeted_specific"})
LOCAL_PLAN_ARMS = frozenset({"forecast_only", "targeted", "targeted_specific", "operator_support"})
ARM_LABELS3 = {
    "baseline": "Baseline - no UrjaSetu action",
    "forecast_only": "Forecast only - DT alerts computed, nothing sent or done (negative control)",
    "broad": "Broad advisory - v2 arm A rules: system or local trigger, generic curtailment advice",
    "broad_specific": "Broad advisory, load-specific - named deferrable loads and a staggered restart time",
    "targeted": "Targeted advisory - only homes on a DT forecast to approach its protection limit; generic advice",
    "targeted_specific": "Targeted advisory, load-specific - targeted homes; named loads and a staggered restart time",
    "operator_support": "Operator decision support - no household message; a pre-positioned crew restores an "
                        "overload trip on an alerted DT faster (operational ASSUMPTION)",
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Phase3Policy(_Strict):
    """POLICY: may be tuned on development seeds only, before protocol-v3 is registered (02 §A8)."""

    targeted_trigger_loading: float = Field(1.20, gt=0, le=3, description="Forecast DT loading (x rating) after "
                                            "17:00 that triggers a targeted alert (v2 local trigger value)")
    targeted_window_loading: float = Field(1.00, gt=0, le=3, description="On an alerted DT-day the window spans the "
                                           "blocks forecast above this x rating (v2 value)")
    restart_loading: float = Field(0.95, gt=0, le=3, description="Load-specific advice: the advised restart is the "
                                   "first block at or after the window end whose forecast loading is below this")
    restart_stagger_blocks: int = Field(4, ge=1, le=16, description="Advised restart times are spread over this many "
                                        "blocks across homes on the DT")


class Phase3Assumptions(_Strict):
    """ASSUMPTION: unmeasured; changed only in labelled sensitivities, never tuned."""

    specific_return_share: float = Field(0.60, ge=0, le=1, description="Share of the cut energy that returns when the "
                                         "advice names deferrable loads (pump, laundry, iron): deferred tasks still "
                                         "get done. Generic advice keeps the v2 rebound share (0.30). Swept 0.3/1.0")
    restart_follow_prob: float = Field(0.70, ge=0, le=1, description="Share of acting homes that wait for their "
                                       "advised restart time; the rest restart as soon as they stop. Swept 0.4/1.0")
    operator_restore_blocks: int = Field(2, ge=1, le=16, description="Blocks an overload trip on an alerted DT-day "
                                         "stays out when a crew is pre-positioned (v2: 4). Pessimistic case: 3")


class Flex3Scenario(_Strict):
    name: str = "P63"
    description: str = ""
    base: Flex2Scenario = Field(default_factory=lambda: named2("V8_weak_dt_fixed_roster"))
    dt_ratings_kva: tuple[float, ...] | None = Field(None, description="Per-DT rating, kVA; None = the v2 feeder "
                                                     "rating on every DT")
    policy: Phase3Policy = Phase3Policy()
    assumptions: Phase3Assumptions = Phase3Assumptions()

    @model_validator(mode="after")
    def _check(self) -> Flex3Scenario:
        if self.base.regime.mode == "quota_credit":
            raise ValueError("flex-3.0 has no quota or allocation-credit rule (docs/phase3/02 §A2)")
        if self.dt_ratings_kva is not None:
            if len(self.dt_ratings_kva) != self.base.feeder.n_transformers:
                raise ValueError("dt_ratings_kva needs one rating per DT")
            if min(self.dt_ratings_kva) <= 0:
                raise ValueError("DT ratings must be positive")
        return self

    @property
    def seed(self) -> int:
        return self.base.seed

    def with_seed(self, seed: int) -> Flex3Scenario:
        return self.model_copy(update={"base": self.base.with_seed(seed)})

    def ratings_kva(self) -> np.ndarray:
        n = self.base.feeder.n_transformers
        r = self.dt_ratings_kva if self.dt_ratings_kva is not None else (self.base.feeder.transformer_rating_kva,) * n
        return np.asarray(r, dtype=float)

    def ratings_kw(self) -> np.ndarray:
        """(n_dt,) kW rating = kVA x power factor (the same product v2 forms for its scalar rating)."""
        return np.asarray([kva * self.base.feeder.power_factor for kva in self.ratings_kva()], dtype=float)

    def uniform_rating(self) -> bool:
        r = self.ratings_kva()
        return bool(np.all(r == r[0]))

    def config_hash(self) -> str:
        body = self.model_dump(mode="json", exclude={"name", "description"})
        body["base"].pop("seed", None)
        body["base"].pop("name", None)
        body["base"].pop("description", None)
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]


def scenario3_with(base: Flex3Scenario, overrides: dict[str, Any]) -> Flex3Scenario:
    """Validated copy with nested overrides (unknown keys are rejected). v2 keys go under ``base``."""
    return Flex3Scenario.model_validate(deep_update(base.model_dump(mode="python"), overrides))


def _v2(name: str, overrides: dict[str, Any] | None = None) -> Flex2Scenario:
    sc = named2(name)
    return scenario2_with(sc, overrides) if overrides else sc


# Gate scenarios (02 §A2). Utility shedding is exogenous and identical in every arm.
GATE_SCENARIOS: dict[str, Flex3Scenario] = {
    "P63": Flex3Scenario(name="P63", description="v2 V8: 63 kVA DTs, fixed roster (chronic overload)",
                         base=_v2("V8_weak_dt_fixed_roster")),
    "P70": Flex3Scenario(name="P70", description="V8 with 70 kVA DTs, fixed roster (occasional overload)",
                         base=_v2("V8_weak_dt_fixed_roster", {"feeder": {"transformer_rating_kva": 70.0}})),
    "M70": Flex3Scenario(name="M70", description="v2 V0 world with DT ratings 70, 100, 100, 100 kVA (targeting)",
                         base=_v2("V0_canonical_fixed_roster"), dt_ratings_kva=(70.0, 100.0, 100.0, 100.0)),
    "N100": Flex3Scenario(name="N100", description="v2 V0: 100 kVA, fixed roster (no false benefit)",
                          base=_v2("V0_canonical_fixed_roster")),
    "N100-DCL": Flex3Scenario(name="N100-DCL", description="v2 V2: 100 kVA, MSEDCL Circular 56 G1 clock slots "
                              "(no false benefit)", base=_v2("V2_dcl_slots_G1")),
}
QUALIFYING = ("P63", "P70")
NO_BENEFIT = ("N100", "N100-DCL")
COMPLIANCE_LEVELS3 = (0.05, 0.10, 0.20, 0.30, 0.50, 0.70, 1.00)

# Protection-model variants for G-9 (the same overrides as the Phase B diagnosis, docs/phase3/01 §5).
TRIP_VARIANTS3: dict[str, dict[str, Any]] = {
    "slower": {"base": {"feeder": {"sustained_overload_blocks": 8}}},
    "fuse_like": {"base": {"feeder": {"sustained_overload_ratio": 1.40, "overload_trip_ratio": 1.60}}},
}
# Labelled sensitivities on unmeasured assumptions (reported; never used to pick a policy).
SENSITIVITIES3: dict[str, dict[str, Any]] = {
    "return_share_0.3": {"assumptions": {"specific_return_share": 0.3}},
    "return_share_1.0": {"assumptions": {"specific_return_share": 1.0}},
    "restart_follow_0.4": {"assumptions": {"restart_follow_prob": 0.4}},
    "restart_follow_1.0": {"assumptions": {"restart_follow_prob": 1.0}},
    "operator_restore_3": {"assumptions": {"operator_restore_blocks": 3}},
    "restoration_2h": {"base": {"feeder": {"trip_restore_blocks": 8}}},
    "no_cold_load": {"base": {"feeder": {"cold_load_factor": 1.0}}},
}


def gate_scenario(name: str) -> Flex3Scenario:
    if name not in GATE_SCENARIOS:
        raise KeyError(f"unknown Phase 3 scenario {name!r}; known: {sorted(GATE_SCENARIOS)}")
    return GATE_SCENARIOS[name]


def with_compliance(sc: Flex3Scenario, c: float) -> Flex3Scenario:
    return scenario3_with(sc, {"base": {"advisory": {"compliance": float(c)}}})
