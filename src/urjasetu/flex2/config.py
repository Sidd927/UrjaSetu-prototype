"""Scenario configuration for flex v2. Every parameter states its evidence class: SOURCED, CALIBRATED, ASSUMPTION
(planning value, swept in sensitivities) or POLICY (a design choice). No household behaviour here has been measured:
every behavioural probability is an ASSUMPTION (docs/prototype/15 §6, 07 Part II)."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..flex.config import ContextConfig, FeederConfig, FleetConfig, FlexScenario, PolicyConfig, deep_update
from .context_v2 import CONTEXT_V2_PARAMS

ARMS2 = ("baseline", "forecast_only", "curtail", "backup", "combined", "coordinated")
Arm2 = Literal["baseline", "forecast_only", "curtail", "backup", "combined", "coordinated"]
CURTAIL_ARMS = frozenset({"curtail", "combined"})
BACKUP_ARMS = frozenset({"backup", "combined"})
MESSAGE_ARMS = CURTAIL_ARMS | BACKUP_ARMS
REGIMES = ("fixed_roster", "dcl_slots", "quota_credit", "none")
Regime = Literal["fixed_roster", "dcl_slots", "quota_credit", "none"]

# Mission §11.2 strategy labels (em dashes written as escapes to keep the source ASCII).
ARM_LABELS = {
    "baseline": "Baseline \u2014 no UrjaSetu action",
    "forecast_only": "Forecast only \u2014 stress windows identified, no message sent (G, negative control)",
    "curtail": "Primary demonstrator \u2014 Voluntary advisory demand curtailment (A)",
    "backup": "Household resilience comparator \u2014 Critical-load-first guidance (B)",
    "combined": "Combined experimental arm (C = A + B in one message)",
    "coordinated": "Research only / gated \u2014 Coordinated inverter charging (H2 failed) (F)",
}
REGIME_LABELS = {
    "fixed_roster": "Conservative operating scenario \u2014 Fixed roster (exogenous shedding; default)",
    "dcl_slots": "Fixed DCL-group clock slots \u2014 MSEDCL Circular 56 Annexure-A shape (exogenous)",
    "quota_credit": "Conditional utility-allocation scenario \u2014 Quota-responsive (HYPOTHETICAL)",
    "none": "No utility shedding \u2014 faults and physical DT protection only",
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AdvisoryConfig(_Strict):
    """advisory-v2 household response model. All probabilities are ASSUMPTIONS (no measured behaviour exists)."""

    sms_share: tuple[float, float, float] = Field(
        (0.55, 0.70, 0.80), description="Share with a working registered mobile for SMS, LOW/MIDDLE/HIGHER (ASSUMPTION)")
    ivr_share: tuple[float, float, float] = Field(
        (0.20, 0.12, 0.08), description="Share reachable only by IVR voice call (ASSUMPTION); the rest have no channel")
    voice_preferring_share: tuple[float, float, float] = Field(
        (0.25, 0.10, 0.05), description="Low literacy / visual impairment: SMS understood less (ASSUMPTION)")
    language_mismatch_share: float = Field(0.05, ge=0, le=1, description="Message not in a language the home reads "
                                           "(conceptual; ASSUMPTION)")
    p_sms_delivered: float = Field(0.95, ge=0, le=1, description="SMS delivered (ASSUMPTION)")
    p_ivr_answered: float = Field(0.70, ge=0, le=1, description="IVR call answered within 2 attempts (ASSUMPTION)")
    p_sms_understood: float = Field(0.70, ge=0, le=1, description="Delivered SMS read and understood (ASSUMPTION)")
    p_ivr_understood: float = Field(0.85, ge=0, le=1, description="Answered IVR understood / key-press ack (ASSUMPTION)")
    voice_pref_sms_factor: float = Field(0.5, ge=0, le=1, description="Understanding multiplier, SMS to a "
                                         "voice-preferring home (ASSUMPTION)")
    language_mismatch_factor: float = Field(0.5, ge=0, le=1, description="Understanding multiplier (ASSUMPTION)")
    compliance: float = Field(0.30, ge=0, le=1, description="P(act | message understood), before fatigue "
                              "(ASSUMPTION; swept 0-100%)")
    propensity_correlation: float = Field(0.5, ge=0, lt=1, description="Persistent share of response propensity "
                                          "(Gaussian copula rho; ASSUMPTION)")
    fatigue_per_recent_message: float = Field(0.92, gt=0, le=1, description="Compliance multiplier per message "
                                              "received in the previous 7 days (ASSUMPTION)")
    action_fraction_min: float = Field(0.05, ge=0, le=1, description="Smallest cut of curtailable load (ASSUMPTION)")
    action_fraction_max: float = Field(0.35, ge=0, le=1, description="Largest cut of curtailable load (ASSUMPTION)")
    full_persistence_prob: float = Field(0.70, ge=0, le=1, description="Acting home keeps the cut for the whole "
                                         "window; otherwise for the first half (ASSUMPTION)")
    delay_probs: tuple[float, ...] = Field((0.5, 0.3, 0.2), min_length=1, max_length=9,
                                           description="P(response delay = 0,1,2.. blocks) (ASSUMPTION)")
    rebound_share: float = Field(0.30, ge=0, le=1, description="Share of curtailed energy that returns after the "
                                 "action ends (explicit queue; ASSUMPTION)")
    rebound_blocks: int = Field(8, ge=1, le=32, description="Blocks over which rebound returns (ASSUMPTION)")
    optout_base: float = Field(0.01, ge=0, le=1, description="P(opt out) after a received message (ASSUMPTION)")
    optout_per_recent: float = Field(0.01, ge=0, le=1, description="Extra opt-out per message in last 7 d (ASSUMPTION)")
    cap_per_week: int = Field(3, ge=0, le=7, description="Max programme messages per home per rolling 7 days (POLICY)")
    cap_per_month: int = Field(8, ge=0, le=30, description="Max programme messages per home per rolling 30 days "
                               "(POLICY)")
    habit_critical_first_share: float = Field(0.15, ge=0, le=1, description="Inverter homes already running only "
                                              "essentials on battery by habit, in every arm (ASSUMPTION)")
    send_block: int = Field(40, ge=0, lt=96, description="Message send time, block (40 = 10:00) (POLICY)")
    system_trigger_ratio: float = Field(3.8, ge=0, le=5, description="System advisory trigger: forecast deficit after "
                                        "window_start_hour above this x the curtailment trigger. POLICY: the smallest "
                                        "ratio whose expected advisory days <= the 8/month message budget on the "
                                        "calibration seeds (calibration.trigger_for_budget; forecast-only)")
    window_trigger_ratio: float = Field(1.0, ge=0, le=5, description="On a selected day the window spans the blocks "
                                        "whose forecast deficit exceeds this x the curtailment trigger (POLICY)")
    window_start_hour: float = Field(17.0, ge=0, lt=24, description="Earliest advisory window start (POLICY)")
    window_lead_pad_blocks: int = Field(1, ge=0, le=8, description="Window opens this many blocks early (POLICY)")
    max_window_blocks: int = Field(20, ge=1, le=48, description="Longest advisory window, 5 h (POLICY)")
    local_trigger: bool = Field(True, description="Also trigger DT-targeted advice from the DT-loading forecast "
                                "(POLICY)")
    local_trigger_loading: float = Field(1.20, gt=0, le=3, description="Forecast DT loading (x rating) that triggers "
                                         "DT-targeted advice: 5 points below the 125% sustained-trip setting (POLICY; "
                                         "chosen on dev seeds from baseline trips only)")
    local_window_loading: float = Field(1.0, gt=0, le=3, description="On a DT alert day the window spans the blocks "
                                        "with forecast loading above this x rating (POLICY)")
    dt_forecast_sd: float = Field(0.08, ge=0, le=1, description="Day-ahead DT-load forecast log-error sd; the forecast "
                                  "also omits battery charging (ASSUMPTION)")
    gateway_outage_days: tuple[int, ...] = Field((), description="Days on which the (simulated) message gateway is "
                                                 "down: nothing is sent (scenario)")

    @model_validator(mode="after")
    def _check(self) -> AdvisoryConfig:
        for s, i in zip(self.sms_share, self.ivr_share, strict=True):
            if s + i > 1.0 + 1e-9:
                raise ValueError("sms_share + ivr_share must be <= 1 per segment")
        if self.action_fraction_max < self.action_fraction_min:
            raise ValueError("action_fraction_max < action_fraction_min")
        if abs(sum(self.delay_probs) - 1.0) > 1e-6:
            raise ValueError("delay_probs must sum to 1")
        return self


class RegimeConfig(_Strict):
    """shedding-regimes-v2: the utility load-shedding rule simulated (docs/prototype/15 §2, §4)."""

    mode: Regime = Field("fixed_roster", description="fixed_roster (default, conservative), dcl_slots, quota_credit "
                         "(HYPOTHETICAL), none")
    dcl_group: Literal["G1", "G2", "G3"] = Field("G1", description="Circular 56 loss group for dcl_slots (scenario)")


V2_CONTEXT = ContextConfig(**CONTEXT_V2_PARAMS)
V2_FEEDER = FeederConfig(allocation="roster")  # v1 field; ignored by flex-2.0 (the regime decides)


class Flex2Scenario(_Strict):
    name: str = "V0_canonical_fixed_roster"
    description: str = ""
    seed: int = 943001
    season_days: int = Field(30, ge=2, le=120)
    history_days: int = Field(14, ge=7, le=60)
    context: ContextConfig = V2_CONTEXT
    feeder: FeederConfig = V2_FEEDER
    fleet: FleetConfig = FleetConfig()
    policy: PolicyConfig = PolicyConfig()  # used only by the gated coordinated-charging comparator (arm F)
    advisory: AdvisoryConfig = AdvisoryConfig()
    regime: RegimeConfig = RegimeConfig()

    def with_seed(self, seed: int) -> Flex2Scenario:
        return self.model_copy(update={"seed": int(seed)})

    def config_hash(self) -> str:
        body = self.model_dump(mode="json", exclude={"seed", "name", "description"})
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]

    def v1_view(self) -> FlexScenario:
        """The physical world is built by the frozen v1 generator (identical household loads, faults, batteries)."""
        return FlexScenario(name=self.name, seed=self.seed, season_days=self.season_days,
                            history_days=self.history_days, context=self.context, feeder=self.feeder,
                            fleet=self.fleet, policy=self.policy)


def scenario2_with(base: Flex2Scenario, overrides: dict[str, Any]) -> Flex2Scenario:
    """Validated copy of ``base`` with nested overrides (unknown keys are rejected)."""
    return Flex2Scenario.model_validate(deep_update(base.model_dump(mode="python"), overrides))
