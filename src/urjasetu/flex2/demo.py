"""One-seed paired bundle for the advisory-first operator view (SIMULATION; SYNTHETIC inputs).

Runs every arm on one world, then packages: the system context and stress windows, the feeder/DT constraint and the
shedding regime, the household population and funnel, the advice text and why it was issued, paired results against
the baseline with the mechanism attribution, safety checks, plain-language "no effect" explanations, and provenance.
The default day is the *first* advisory day of the month (deterministic, not chosen for a flattering result).
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

import numpy as np

from ..flex.config import BLOCKS_PER_DAY
from ..flex.world import make_world
from . import SIMULATION_LABEL
from .advice import render_message, unsafe_phrases
from .config import ARM_LABELS, ARMS2, MESSAGE_ARMS, REGIME_LABELS, Flex2Scenario
from .engine import CAUSE_NAMES, simulate2
from .events import forecast_skill, plan_events
from .experiment import versions
from .household import CH_IVR, CH_NONE, CH_SMS, make_behaviour, run_funnel
from .metrics import arm_metrics2, paired_metrics2
from .regimes import scheduled_shedding

PAIRED_KEYS = ("effect_k", "relative_improvement", "benefit_k", "gross_harm_k", "effect_all_k",
               "critical_kwh_rg_improvement", "critical_kwh_all_improvement", "households_helped",
               "households_harmed", "window_demand_reduction_pct", "window_demand_reduction_kwh",
               "kw_per_acting_home_event", "dt_max_loading_change_pct", "scheduled_shedding_identical",
               "effect_inverter_k", "effect_no_inverter_k", "effect_by_segment_k", "attribution", "bridge")
ARM_KEYS = ("clhi_rg_k", "clhi_all_k", "critical_unserved_kwh_rg", "households_affected_rg", "overload_trips",
            "shed_dt_blocks_rg", "max_dt_loading_pct", "dt_blocks_over_rating", "curtailed_kwh", "rebound_kwh",
            "shifted_kwh", "battery_served_kwh", "critical_first_outage_blocks", "funnel", "homes_messaged",
            "charge_control_commands", "medical_curtailment_requests", "interruptions", "advice_days")


_GIT: dict[str, Any] = {}


def _git_state() -> dict[str, Any]:
    """Commit of the running code, read once per process (the served code does not change while running)."""
    if not _GIT:
        from ..lab.provenance import git_record
        rec = git_record()
        _GIT.update({"git_commit": rec.get("git_commit"), "git_dirty": rec.get("git_dirty")})
    return _GIT


def _r(x: np.ndarray, nd: int = 3) -> list[float]:
    return [round(float(v), nd) for v in x]


def explanations(sc: Flex2Scenario, base: dict[str, Any], paired: dict[str, dict[str, Any]]) -> list[str]:
    out: list[str] = []
    mode = sc.regime.mode
    if mode in ("fixed_roster", "dcl_slots"):
        out.append("Fixed roster: the utility's shedding schedule is computed before any household acts and is "
                   "identical in every arm, so advice cannot shorten a scheduled interruption.")
    if mode == "quota_credit":
        out.append("Quota credit is a HYPOTHETICAL operating rule (not in MSEDCL Circular 56): any 'grid-side, "
                   "allocation' benefit shown here exists only if a DISCOM adopted such a rule.")
    if base["overload_trips"] == 0:
        out.append("No transformer reached its protection limit in the baseline, so demand curtailment has no "
                   "physical interruption to avoid here; its effect is the kW reduction only.")
    if base["critical_unserved_kwh_rg_inverter"] == 0:
        out.append("No inverter battery ran out during an outage in the baseline, so critical-load-first guidance "
                   "cannot improve critical service in this run.")
    if base["advice_days"] == 0:
        out.append("No stress was forecast, so no advice was issued (no-event control).")
    for arm, p in paired.items():
        if arm in MESSAGE_ARMS and abs(p["effect_all_k"]) < 1e-9 and p["window_demand_reduction_pct"] > 0:
            out.append(f"{ARM_LABELS[arm]}: demand fell {p['window_demand_reduction_pct']:.2f}% in the advisory "
                       "windows but no household's critical-load interruption changed.")
    return out


def bundle2(sc: Flex2Scenario, seed: int, day: int | None = None, arms: tuple[str, ...] = ARMS2) -> dict[str, Any]:
    sc = sc.with_seed(seed)
    world = make_world(sc.v1_view())
    fl, ctx = world.fleet, world.ctx
    S, n_dt = world.season_days, sc.feeder.n_transformers
    rating = sc.feeder.transformer_rating_kva * sc.feeder.power_factor
    beh = make_behaviour(sc, fl, S)
    plan = plan_events(sc, world)
    sched = scheduled_shedding(sc.regime.mode, ctx, world.fault, n_dt, sc.regime.dcl_group)
    f0 = run_funnel(sc, fl, beh, plan, "baseline")
    base = simulate2(sc, world, beh, plan, f0, sched, "baseline")
    base_m = arm_metrics2(sc, world, plan, f0, base)
    adv_days = np.flatnonzero(plan.event.any(axis=1))
    d = int(day) if day is not None else (int(adv_days[0]) if adv_days.size else 0)
    d = int(np.clip(d, 0, S - 1))
    sl = slice(d * BLOCKS_PER_DAY, (d + 1) * BLOCKS_PER_DAY)
    arm_out: dict[str, Any] = {}
    paired: dict[str, dict[str, Any]] = {}
    traces: dict[str, Any] = {"baseline": {"dt_loading_pct": [_r(base.dt_load_kw[sl, k] / rating * 100, 1)
                                                              for k in range(n_dt)],
                                           "dt_cause": base.dt_cause[sl].T.tolist(),
                                           "household_kw": _r(base.demand_kw[sl])}}
    funnels = {}
    for arm in arms:
        if arm == "baseline":
            continue
        fn = run_funnel(sc, fl, beh, plan, arm)
        r = simulate2(sc, world, beh, plan, fn, sched, arm)
        am = arm_metrics2(sc, world, plan, fn, r)
        pm = paired_metrics2(sc, world, plan, fn, base, r)
        arm_out[arm] = {k: am[k] for k in ARM_KEYS}
        paired[arm] = {k: pm[k] for k in PAIRED_KEYS}
        funnels[arm] = {"month": fn.counts(), "day": {k: int(getattr(fn, k)[d].sum()) for k in (
            "requested", "no_channel", "opted_out", "capped", "gateway_down", "sent", "delivered", "understood",
            "engaged", "curtail_act", "backup_act")}}
        traces[arm] = {"dt_loading_pct": [_r(r.dt_load_kw[sl, k] / rating * 100, 1) for k in range(n_dt)],
                       "dt_cause": r.dt_cause[sl].T.tolist(), "household_kw": _r(r.demand_kw[sl]),
                       "curtailed_kw": _r(r.curtailed_kw[sl]), "rebound_kw": _r(r.rebound_kw[sl])}
    sk = forecast_skill(sc, world, plan, base.trips)
    typical = int(np.flatnonzero(~fl.medical & (beh.channel != CH_NONE))[0])
    medical = np.flatnonzero(fl.medical)
    s0, e0 = (int(x) for x in plan.win[d, fl.dt[typical]])
    msgs = {arm: render_message(arm, s0, e0) for arm in ("curtail", "backup", "combined")}
    if medical.size:
        mh = int(medical[0])
        ms, me = (int(x) for x in plan.win[d, fl.dt[mh]])
        msgs["combined_to_medical_exempt_home"] = render_message("combined", ms, me, medical=True)
    deficit_peak = float(np.max(-ctx.fc_margin[d, 68:])) if np.isfinite(ctx.fc_margin[d]).all() else None
    why = []
    if plan.sys_event[d] and deficit_peak is not None:
        why.append(f"System: day-ahead forecast deficit peaks at {deficit_peak * 100:.1f}% of demand after 17:00 "
                   f"(day selected above {sc.advisory.system_trigger_ratio:g} x the {sc.context.curtail_trigger_pu * 100:.2f}% "
                   "curtailment trigger: the month's most severe forecast days, within the message budget).")
    for k in range(n_dt):
        if plan.loc_event[d, k]:
            why.append(f"DT {k + 1}: forecast loading peaks at {plan.fc_dt_loading[d, k, 68:].max() * 100:.0f}% of "
                       f"rating (alert above {sc.advisory.local_trigger_loading * 100:.0f}%).")
    if not why:
        why.append("No advice today: no stress was forecast for the system or any DT.")
    key = f"{sc.config_hash()}|{seed}|{d}|{versions()['code_fingerprint']}"
    git = _git_state()
    return {
        "label": SIMULATION_LABEL,
        "provenance": {"run_id": hashlib.sha256(key.encode()).hexdigest()[:12], "scenario": sc.name,
                       "config_hash": sc.config_hash(), "seed": seed, "day": d, "versions": versions(),
                       "git_commit": git.get("git_commit"), "git_dirty": git.get("git_dirty"),
                       "computed_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "cache": "computed for this request (deterministic for the inputs above)"},
        "scenario": {"name": sc.name, "description": sc.description, "regime": sc.regime.mode,
                     "regime_label": REGIME_LABELS[sc.regime.mode], "dcl_group": sc.regime.dcl_group,
                     "n_dt": n_dt, "homes_per_dt": sc.feeder.homes_per_transformer,
                     "dt_rating_kva": sc.feeder.transformer_rating_kva, "season_days": S,
                     "compliance": sc.advisory.compliance},
        "arm_labels": ARM_LABELS, "regime_labels": REGIME_LABELS,
        "context": {"day": d, "advisory_days": adv_days.tolist(),
                    "deficit_pct": _r(ctx.deficit[d] * 100, 2), "curtail_pct": _r(ctx.curtail[d] * 100, 2),
                    "forecast_deficit_pct": _r(-ctx.fc_margin[d] * 100, 2),
                    "gap_window": ctx.gap_window[d].astype(int).tolist(),
                    "solar_pu": _r(ctx.solar[d]), "wind_pu": _r(ctx.wind[d]), "demand_pu": _r(ctx.demand[d]),
                    "system_window": plan.sys_window[d].tolist(), "dt_windows": plan.win[d].tolist(),
                    "scheduled_shed": sched[d].astype(int).tolist() if sched is not None else None,
                    "evidence": "CALIBRATED SYNTHETIC system context (MSLDC Sep-2026 monthly statistics)"},
        "population": {"homes": fl.n, "inverter": int(fl.has_inverter.sum()), "medical_exempt": int(fl.medical.sum()),
                       "sms": int((beh.channel == CH_SMS).sum()), "ivr": int((beh.channel == CH_IVR).sum()),
                       "no_channel": int((beh.channel == CH_NONE).sum()),
                       "voice_preferring": int(beh.voice_pref.sum()), "critical_first_habit": int(beh.habit_cf.sum()),
                       "assumptions": sc.advisory.model_dump(mode="json"),
                       "evidence": "SYNTHETIC households; every behavioural probability is an ASSUMPTION"},
        "advice": {"messages": msgs, "why": why,
                   "unsafe_phrases_found": sorted({p for m in msgs.values() for p in unsafe_phrases(m)}),
                   "sent_for_real": 0, "note": "SIMULATED messages: rendered for display; nothing is transmitted"},
        "funnels": funnels,
        "baseline": {k: base_m[k] for k in (*ARM_KEYS, "clhi_rg_inverter_k", "clhi_rg_no_inverter_k",
                                            "critical_unserved_kwh_rg_inverter")},
        "arms": arm_out, "paired": paired, "traces": traces, "cause_names": CAUSE_NAMES,
        "forecast_skill": sk,
        "safety": {"medical_curtailment_requests": int(sum(a["medical_curtailment_requests"] for a in arm_out.values())),
                   "charge_control_commands_advisory_arms": int(sum(a["charge_control_commands"] for a, n in
                                                                    zip(arm_out.values(), arm_out, strict=True)
                                                                    if n in MESSAGE_ARMS)),
                   "live_messages_sent": 0, "live_device_commands": 0},
        "explanations": explanations(sc, base_m, paired),
    }
