"""DECIDE: which homes, for how long, and why.

Limits come first (eligibility.py) and are never traded against anything. Among homes that pass, a score out of 100
orders the calls. The parts of the score are shown to the operator:

    rotation 40   longer since the last event and fewer events than others
    backup   20   more charge left above the protected reserve
    wear     15   less battery wear per kWh served
    energy   15   more useful energy, so fewer homes are disturbed
    quality  10   better data

A home gives its whole backed-up circuit for one slot of 30 to 120 minutes. Slots are placed where the need is still
largest. Selection stops when the need is covered, after allowing for homes that will not answer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .battery import slot_dc_kwh, wear_inr
from .config import BLOCK_HOURS, BLOCKS_PER_DAY, CHEMISTRY, Chemistry, DispatchPolicy, Route, SafetyPolicy
from .contracts import HomeRecord, Slot
from .eligibility import Assessment, assess
from .forecast import Requirement
from .safety import SafetyReport, check_all

Array = np.ndarray
APPROVAL_BLOCKS = 4


@dataclass(slots=True)
class Decision:
    household_id: str
    transformer: int
    status: str  # selected, standby, excluded, refused
    codes: list[str]
    reason: str
    feasible_kw: float | None = None
    feasible_kwh: float | None = None
    minutes: int | None = None
    power_binding: str | None = None
    energy_binding: str | None = None
    score: float | None = None
    score_parts: dict[str, float] | None = None
    slot: Slot | None = None


@dataclass
class Plan:
    window: tuple[int, int]
    requested_kw: Array  # (96,)
    decisions: list[Decision]
    slots: list[Slot]
    safety: SafetyReport
    planned_kw: Array  # (96,) if every chosen home takes part
    expected_kw: Array  # (96,) after the assumed response
    feasible_kw: Array  # (96,) best case if every eligible home ran at once, limited by energy
    eligible: int
    candidates: int
    rule: str
    rebound_aware: bool
    summary: dict[str, Any] = field(default_factory=dict)


def _score(r: HomeRecord, a: Assessment, pol: DispatchPolicy, most_events: int) -> dict[str, float]:
    assert a.feasible is not None and r.chemistry is not None and r.nominal_kwh and r.soh
    f = a.feasible
    spec = CHEMISTRY[Chemistry(r.chemistry)]
    since = 1.0 if r.days_since_event is None else min(r.days_since_event, 14) / 14.0
    fewer = 1.0 - (r.events_365d / most_events if most_events else 0.0)
    kwh = f.power_kw * f.minutes / 60.0
    wear = wear_inr(kwh * f.drain_factor, r.nominal_kwh, r.soh, spec) / max(kwh, 1e-9)
    return {
        "rotation": pol.weight_rotation * (0.6 * since + 0.4 * fewer),
        "backup": pol.weight_backup * float(np.clip((f.soc_low - f.floor_soc) / 0.45, 0, 1)),
        "wear": pol.weight_wear * float(np.clip(1.0 - wear / 25.0, 0, 1)),
        "energy": pol.weight_energy * float(np.clip(kwh / 0.6, 0, 1)),
        "quality": pol.weight_quality * float(np.clip(((r.quality or 0) - 0.6) / 0.4, 0, 1)),
    }


def _place(kw: Array, blocks: int, left: Array, a: int, b: int, end_cost: Array) -> tuple[int, float]:
    """Best start for a slot: most of the remaining need covered, less a cost for ending where recharge would hurt."""
    best, value = a, -1e18
    for s in range(a, b - blocks + 1):
        gain = float(np.minimum(kw[s : s + blocks], np.maximum(left[s : s + blocks], 0.0)).sum()) * BLOCK_HOURS
        v = gain - float(end_cost[min(s + blocks, 95)])
        if v > value + 1e-9:
            best, value = s, v
    gain = float(np.minimum(kw[best : best + blocks], np.maximum(left[best : best + blocks], 0.0)).sum()) * BLOCK_HOURS
    return best, gain


def make_plan(
    records: list[HomeRecord],
    need: Requirement,
    safety: SafetyPolicy,
    pol: DispatchPolicy,
    *,
    now_block: int,
    estop: bool = False,
    rng: np.random.Generator | None = None,
    dt_load: Array | None = None,
    rating_kw: float | None = None,
    skip: frozenset[str] = frozenset(),
) -> Plan:
    """Choose homes for a requirement. ``skip`` holds homes that said no to this event."""
    assert need.window is not None
    a, b = need.window
    assessed = {r.household_id: assess(r, a, b - a, safety) for r in records}
    by_id = {r.household_id: r for r in records}
    decisions: dict[str, Decision] = {}
    pool: list[tuple[HomeRecord, Assessment, dict[str, float], float]] = []
    most = max((r.events_365d for r in records), default=0)
    feasible_kw = np.zeros(BLOCKS_PER_DAY)
    feasible_kwh = 0.0
    for r in records:
        x = assessed[r.household_id]
        f = x.feasible
        d = Decision(
            r.household_id,
            r.transformer,
            "excluded",
            [c.code for c in x.reasons],
            "; ".join(c.text for c in x.reasons),
            feasible_kw=f.power_kw if f and x.eligible else None,
            feasible_kwh=None if not f or not x.eligible else f.power_kw * f.minutes / 60,
            minutes=f.minutes if f and x.eligible else None,
            power_binding=f.power_binding if f else None,
            energy_binding=f.energy_binding if f else None,
        )
        decisions[r.household_id] = d
        if not x.eligible:
            continue
        assert f is not None and r.backed_profile_kw is not None
        n = f.minutes // 15
        prof = np.array(r.backed_profile_kw)
        feasible_kw[a:b] += (
            prof[a:b] * n / (b - a)
        )  # the same energy spread over the window: what can be held throughout
        # The most this home could give in one unbroken slot inside the window, so a plan can never exceed it.
        feasible_kwh += max(float(prof[i : i + n].sum()) for i in range(a, b - n + 1)) * BLOCK_HOURS
        if r.household_id in skip:
            d.codes, d.reason = ["declined_event"], "The household said no to this event"
            continue
        parts = _score(r, x, pol, most)
        d.score_parts, d.score = parts, sum(parts.values())
        pool.append((r, x, parts, d.score))

    if pol.rule == "fixed":
        pool.sort(key=lambda t: t[0].household_id)  # always the same homes first
    elif pol.rule == "random":
        order = (rng or np.random.default_rng(0)).permutation(len(pool))
        pool = [pool[i] for i in order]
    else:
        pool.sort(key=lambda t: (-t[3], t[0].household_id))
    use_dt = pol.rule == "forecast"

    left = need.total.copy()
    left_dt = need.by_dt.copy()
    end_cost = np.zeros((need.by_dt.shape[0], BLOCKS_PER_DAY))
    if pol.rebound_aware and dt_load is not None and rating_kw:
        # Ending a slot while the transformer is still busy puts the recharge on top of the peak. Cost in kWh-equivalents.
        for k in range(len(end_cost)):
            for t in range(BLOCKS_PER_DAY):
                ahead = dt_load[k, t : t + 6]
                end_cost[k, t] = 0.02 * float(np.clip(ahead / rating_kw - 0.85, 0, None).sum())
    planned, expected = np.zeros(BLOCKS_PER_DAY), np.zeros(BLOCKS_PER_DAY)
    chosen: list[Slot] = []
    until = min(BLOCKS_PER_DAY - 1, now_block + APPROVAL_BLOCKS)
    # Homes on overloaded transformers first, then everyone, each group in score order.
    passes = [True, False] if use_dt and float(need.by_dt.sum()) > 0 else [False]
    taken: set[str] = set()
    for only_dt in passes:
        for r, x, _parts, _s in pool:
            if r.household_id in taken:
                continue
            assert x.feasible is not None and r.backed_profile_kw is not None and r.route is not None
            target = left_dt[r.transformer] if only_dt else left
            if float(target.max()) < 0.02:
                continue
            blocks = min(x.feasible.minutes // 15, b - a)
            share = pol.assumed_response[r.route.value]  # every rule allows for homes that will not take part
            prof = np.array(r.backed_profile_kw)
            start, gain = _place(
                prof * share, blocks, target, a, b, end_cost[r.transformer] if pol.rebound_aware else end_cost[0] * 0
            )
            if gain < pol.min_slot_kwh * share:
                continue
            kws = tuple(float(v) for v in prof[start : start + blocks])
            slot = Slot(r.household_id, r.transformer, start, blocks, kws, sum(kws) * BLOCK_HOURS, now_block, until)
            chosen.append(slot)
            taken.add(r.household_id)
            left[start : start + blocks] -= prof[start : start + blocks] * share
            left_dt[r.transformer, start : start + blocks] -= prof[start : start + blocks] * share

    report = check_all(chosen, by_id, safety, now_block=now_block, estop=estop)
    refused = {s.household_id: v for s, v in report.refused}
    for s in chosen:
        d = decisions[s.household_id]
        d.slot = s
        if s.household_id in refused:
            d.status, d.codes = "refused", [v.code for v in refused[s.household_id].violations]
            d.reason = "Refused by the independent check: " + "; ".join(
                v.text for v in refused[s.household_id].violations
            )
            continue
        d.status, d.codes = "selected", ["selected"]
        d.reason = _why(by_id[s.household_id], assessed[s.household_id], s, pol)
        planned[s.start_block : s.end_block] += np.array(s.planned_kw)
        route = by_id[s.household_id].route
        assert route is not None
        expected[s.start_block : s.end_block] += np.array(s.planned_kw) * pol.assumed_response[route.value]
    for r, _x, _p, _s in pool:
        d = decisions[r.household_id]
        if d.slot is None:
            d.status, d.codes = "standby", ["need_covered"]
            d.reason = "Eligible, not needed: homes ahead in the rotation cover the request"
    out = Plan(
        window=(a, b),
        requested_kw=need.total,
        decisions=[decisions[r.household_id] for r in records],
        slots=report.approved,
        safety=report,
        planned_kw=planned,
        expected_kw=expected,
        feasible_kw=feasible_kw,
        eligible=len(pool),
        candidates=sum(r.enrolled for r in records),
        rule=pol.rule,
        rebound_aware=pol.rebound_aware,
    )
    req = float(need.total.sum()) * BLOCK_HOURS
    exp_used = float(np.minimum(expected, need.total).sum()) * BLOCK_HOURS
    out.summary = {
        "requested_kwh": req,
        "requested_peak_kw": float(need.total.max()),
        "feasible_kwh": feasible_kwh,
        "feasible_kw": float(feasible_kw[a:b].mean()),
        "planned_kwh": float(planned.sum()) * BLOCK_HOURS,
        "planned_peak_kw": float(planned.max()),
        "expected_kwh": float(expected.sum()) * BLOCK_HOURS,
        "expected_unserved_kwh": max(0.0, req - exp_used),
        "selected": len(report.approved),
        "refused": len(report.refused),
        "eligible": len(pool),
        "enrolled": out.candidates,
        "homes": len(records),
    }
    return out


def expected_refill(
    slots: list[Slot], by_id: dict[str, HomeRecord], pol: DispatchPolicy, recharge_ok: Array | None, now_block: int
) -> Array:
    """(96,) kW the batteries are expected to draw to refill because of these slots, after the assumed response.

    The operator needs this before approving: a slot that ends while power is short puts its refill on top of the shortage.
    """
    out = np.zeros(BLOCKS_PER_DAY)
    for s in slots:
        r = by_id[s.household_id]
        assert r.chemistry is not None and r.nominal_kwh and r.soh and r.soc is not None and r.route is not None
        spec = CHEMISTRY[Chemistry(r.chemistry)]
        usable = r.nominal_kwh * r.soh
        used = slot_dc_kwh(s.planned_kw, r.nominal_kwh, spec)
        ok = (
            recharge_ok[r.transformer]
            if recharge_ok is not None and pol.rebound_aware and r.route == Route.MAKER
            else None
        )
        paths = []
        for with_event in (True, False):
            energy, path = r.soc * usable, np.zeros(BLOCKS_PER_DAY)
            for b in range(now_block, BLOCKS_PER_DAY):
                if with_event and s.start_block <= b < s.end_block:
                    energy -= used / s.blocks
                    continue
                soc = energy / usable
                rate = float(np.clip((1.0 - soc) / 0.20, 0.12, 1.0)) if soc > 0.80 else 1.0
                if with_event and ok is not None and s.end_block <= b < s.end_block + pol.recharge_wait_blocks:
                    if not ok[b]:
                        continue
                    rate *= pol.recharge_ramp
                kw = min(
                    spec.max_charge_c * r.nominal_kwh * rate, max(usable - energy, 0.0) / spec.eta_charge / BLOCK_HOURS
                )
                path[b] = kw
                energy += kw * BLOCK_HOURS * spec.eta_charge
            paths.append(path)
        out += (paths[0] - paths[1]) * pol.assumed_response[r.route.value]
    return out


def _why(r: HomeRecord, a: Assessment, s: Slot, pol: DispatchPolicy) -> str:
    f = a.feasible
    assert f is not None
    last = (
        "never asked before"
        if r.days_since_event is None
        else f"last took part {r.days_since_event} day{'s' if r.days_since_event != 1 else ''} ago"
    )
    lead = {"fixed": "Next in the fixed list", "random": "Drawn at random"}.get(pol.rule, f"Chosen by rotation: {last}")
    return f"{lead}. Can run its {f.power_kw:.2f} kW backed-up circuit for {s.minutes} minutes and stay above its {f.floor_soc:.0%} reserve"
