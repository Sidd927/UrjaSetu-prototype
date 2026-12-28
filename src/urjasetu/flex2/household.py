"""advisory-v2 household response: a causally linked funnel, simulated (no real message is ever sent).

eligible -> channel -> delivered -> understood/acknowledged -> engaged -> action (A: curtail, B: critical-load-first).
A household can act only if *its own* message was delivered and understood; B is a consequence of the same message
(never an independent draw). The one exception is a labelled pre-existing habit (some inverter homes already run
only essentials on battery), which applies identically in every arm including the baseline.

All draws are exogenous and keyed by seed (common random numbers): every arm, and every compliance level, sees the
same uniforms, so a home that acts at 30% compliance also acts at 50% (nesting). Opt-out, frequency caps and fatigue
evolve day by day from *message history only*; nothing here depends on simulated outages.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.special import ndtr

from ..flex.context import _stream
from ..flex.world import Fleet
from .config import BACKUP_ARMS, CURTAIL_ARMS, Flex2Scenario
from .events import EventPlan

CH_NONE, CH_SMS, CH_IVR = 0, 1, 2
CHANNEL_NAMES = {CH_NONE: "none", CH_SMS: "SMS", CH_IVR: "IVR"}
FRIDGE_KW_BY_SEGMENT = np.array([0.0, 0.06, 0.08])  # identical to the v1 world generator (tested)


@dataclass(frozen=True)
class Behaviour:
    channel: np.ndarray        # (H,) int8
    voice_pref: np.ndarray     # (H,) bool
    lang_mismatch: np.ndarray  # (H,) bool
    z_prop: np.ndarray         # (H,) persistent propensity (standard normal)
    habit_cf: np.ndarray       # (H,) bool, inverter homes only
    u_deliver: np.ndarray      # (S, H)
    u_understand: np.ndarray
    e_engage: np.ndarray       # (S, H) standard normal
    u_delay: np.ndarray
    u_persist: np.ndarray
    u_size: np.ndarray
    u_optout: np.ndarray


def make_behaviour(sc: Flex2Scenario, fl: Fleet, days: int) -> Behaviour:
    cfg, H = sc.advisory, fl.n
    rs = _stream(sc.seed, "advisory-v2", "static")
    u_ch, u_voice, u_lang, u_habit = (rs.random(H) for _ in range(4))
    z = rs.standard_normal(H)
    seg = fl.segment
    p_sms = np.array(cfg.sms_share)[seg]
    p_ivr = np.array(cfg.ivr_share)[seg]
    channel = np.where(u_ch < p_sms, CH_SMS, np.where(u_ch < p_sms + p_ivr, CH_IVR, CH_NONE)).astype(np.int8)
    re = _stream(sc.seed, "advisory-v2", "event")
    u = {k: re.random((days, H)) for k in ("deliver", "understand", "delay", "persist", "size", "optout")}
    e = re.standard_normal((days, H))
    return Behaviour(channel=channel, voice_pref=u_voice < np.array(cfg.voice_preferring_share)[seg],
                     lang_mismatch=u_lang < cfg.language_mismatch_share, z_prop=z,
                     habit_cf=fl.has_inverter & (u_habit < cfg.habit_critical_first_share),
                     u_deliver=u["deliver"], u_understand=u["understand"], e_engage=e, u_delay=u["delay"],
                     u_persist=u["persist"], u_size=u["size"], u_optout=u["optout"])


@dataclass(frozen=True)
class Funnel:
    """Per (day, home) outcomes of one arm's messaging. All zeros for baseline / forecast_only / coordinated."""

    requested: np.ndarray      # (S, H) the programme wanted to message this home today
    no_channel: np.ndarray
    opted_out: np.ndarray      # requested but already opted out
    capped: np.ndarray         # requested, reachable, but over a frequency cap
    gateway_down: np.ndarray
    sent: np.ndarray
    delivered: np.ndarray
    understood: np.ndarray
    engaged: np.ndarray
    curtail_act: np.ndarray    # (S, H) bool
    cur_start: np.ndarray      # (S, H) block, -1
    cur_end: np.ndarray
    cur_frac: np.ndarray       # (S, H) share of curtailable load cut
    backup_act: np.ndarray     # (S, H) bool (inverter homes without the habit)
    backup_from: np.ndarray    # (S, H) block from which critical-load-first applies, 96 = never
    optout_new: np.ndarray     # (S, H)
    medical_curtail_requests: int  # must be 0 (safety invariant)

    def counts(self) -> dict[str, int]:
        return {k: int(getattr(self, k).sum()) for k in (
            "requested", "no_channel", "opted_out", "capped", "gateway_down", "sent", "delivered", "understood",
            "engaged", "curtail_act", "backup_act", "optout_new")}


def empty_funnel(days: int, H: int) -> Funnel:
    z = np.zeros((days, H), dtype=bool)
    m1 = np.full((days, H), -1, dtype=np.int64)
    return Funnel(requested=z, no_channel=z, opted_out=z, capped=z, gateway_down=z, sent=z, delivered=z,
                  understood=z, engaged=z, curtail_act=z, cur_start=m1, cur_end=m1, cur_frac=np.zeros((days, H)),
                  backup_act=z, backup_from=np.full((days, H), 96, dtype=np.int64), optout_new=z,
                  medical_curtail_requests=0)


def run_funnel(sc: Flex2Scenario, fl: Fleet, beh: Behaviour, plan: EventPlan, arm: str) -> Funnel:
    S, H = beh.u_deliver.shape
    asks_curtail, asks_backup = arm in CURTAIL_ARMS, arm in BACKUP_ARMS
    if not (asks_curtail or asks_backup):
        return empty_funnel(S, H)
    cfg = sc.advisory
    rho = cfg.propensity_correlation
    latent = np.sqrt(rho) * beh.z_prop[None, :] + np.sqrt(1.0 - rho) * beh.e_engage  # (S, H)
    u_eng = ndtr(latent)  # uniform marginal; persistent across days through z_prop
    cum_delay = np.cumsum(cfg.delay_probs)
    p_understand = np.where(beh.channel == CH_SMS,
                            cfg.p_sms_understood * np.where(beh.voice_pref, cfg.voice_pref_sms_factor, 1.0),
                            cfg.p_ivr_understood) * np.where(beh.lang_mismatch, cfg.language_mismatch_factor, 1.0)
    p_deliver = np.where(beh.channel == CH_SMS, cfg.p_sms_delivered, cfg.p_ivr_answered)
    win = plan.win[:, fl.dt, :]  # (S, H, 2)
    out = {k: np.zeros((S, H), dtype=bool) for k in (
        "requested", "no_channel", "opted_out", "capped", "gateway_down", "sent", "delivered", "understood",
        "engaged", "curtail_act", "backup_act", "optout_new")}
    cur_start = np.full((S, H), -1, dtype=np.int64)
    cur_end = np.full((S, H), -1, dtype=np.int64)
    cur_frac = np.zeros((S, H))
    backup_from = np.full((S, H), 96, dtype=np.int64)
    opted = np.zeros(H, dtype=bool)
    medical_requests = 0
    for d in range(S):
        has_event = win[d, :, 0] >= 0
        wants_curtail = has_event & asks_curtail & ~fl.medical  # medical homes are never asked to curtail
        req = has_event & (wants_curtail | asks_backup)
        medical_requests += int((wants_curtail & fl.medical).sum())
        lo7, lo30 = max(0, d - 7), max(0, d - 30)
        week = out["sent"][lo7:d].sum(axis=0)
        month = out["sent"][lo30:d].sum(axis=0)
        recent = out["delivered"][lo7:d].sum(axis=0)
        reach = req & (beh.channel != CH_NONE)
        out["requested"][d] = req
        out["no_channel"][d] = req & (beh.channel == CH_NONE)
        out["opted_out"][d] = reach & opted
        live = reach & ~opted
        under_cap = (week < cfg.cap_per_week) & (month < cfg.cap_per_month)
        out["capped"][d] = live & ~under_cap
        live &= under_cap
        if d in cfg.gateway_outage_days:
            out["gateway_down"][d] = live
            live = np.zeros(H, dtype=bool)
        sent = live
        delivered = sent & (beh.u_deliver[d] < p_deliver)
        understood = delivered & (beh.u_understand[d] < p_understand)
        p_eng = cfg.compliance * cfg.fatigue_per_recent_message ** recent
        engaged = understood & (u_eng[d] < p_eng)
        delay = np.searchsorted(cum_delay, beh.u_delay[d], side="right").clip(0, len(cfg.delay_probs) - 1)
        out["sent"][d], out["delivered"][d], out["understood"][d], out["engaged"][d] = sent, delivered, understood, engaged
        if asks_curtail:
            ws, we = win[d, :, 0], win[d, :, 1]
            half = ws + np.maximum(1, (we - ws) // 2)
            end = np.where(beh.u_persist[d] < cfg.full_persistence_prob, we, half)
            start = ws + delay
            act = engaged & ~fl.medical & (start < end)
            out["curtail_act"][d] = act
            cur_start[d] = np.where(act, start, -1)
            cur_end[d] = np.where(act, end, -1)
            cur_frac[d] = np.where(act, cfg.action_fraction_min + (cfg.action_fraction_max - cfg.action_fraction_min)
                                   * beh.u_size[d], 0.0)
        if asks_backup:
            bact = engaged & fl.has_inverter & ~beh.habit_cf
            out["backup_act"][d] = bact
            backup_from[d] = np.where(bact, min(plan.send_block + 1, 95) + delay, 96)
        new_out = delivered & (beh.u_optout[d] < cfg.optout_base + cfg.optout_per_recent * recent)
        out["optout_new"][d] = new_out
        opted = opted | new_out
    return Funnel(**out, cur_start=cur_start, cur_end=cur_end, cur_frac=cur_frac, backup_from=backup_from,
                  medical_curtail_requests=medical_requests)
