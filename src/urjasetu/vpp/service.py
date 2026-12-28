"""The demonstration: one neighbourhood, one evening, one event, step by step. Deterministic for a scenario and a seed.

The clock stands at 16:00 on the event day. The fourteen days before were simulated with the same rules, so homes have a
real history of (simulated) events. Reset returns to 16:00 with everything as it was.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import Counter, OrderedDict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from typing import Any

import numpy as np

from . import VPP_VERSION
from .battery import backup_hours, floor_soc
from .config import CHEMISTRY, DEMO_SEED, SCENARIOS, Chemistry, DispatchPolicy, RunConfig, SelectionRule
from .contracts import HomeRecord, Reason, Slot
from .dispatch import Plan, expected_refill, make_plan
from .economics import programme
from .eligibility import assess
from .events import AuditTrail, EventError, State, advance
from .evidence import Evidence, interface_register
from .forecast import METHOD_LABEL, Forecaster, Requirement, fit, recharge_windows, requirement
from .metrics import compare, fairness
from .network import check as network_check
from .network import moments
from .notifications import SimMessage, as_dicts, clock, in_hours, invite, thanks
from .ops import ADVERSE_SEED, DEFAULT_SEED, PRODUCT_VERSION, accounts, evenings, grid, lessons, lifecycle
from .safety import N_RULES, SAFETY_VERSION
from .season import NOW_BLOCK, autopilot_day
from .settlement import PRICE_BOOKS, PriceBook, settle
from .telemetry import snapshot
from .twin import DayResult, FleetState, baseline_day, reply_of, run_day, state_at
from .world import World, make_world

SIM_LABEL = "SIMULATION. Synthetic homes, simulated batteries, no real household, device, message or payment."
SERVED = 0.02  # kW. The planner takes a quarter hour as covered when less than this is missing
TOO_LITTLE = "Passes every home check, but alone it could cover very little of what is still missing. The planner asks a home only for {} kWh or more"
POOLED = "Passes every home check and could still help its transformer. This way of choosing counts all transformers together, and by that count the home would add too little"
RULE_LABEL = {
    "forecast": "Forecast-led rotation",
    "fair": "Rotation only",
    "random": "Random eligible homes",
    "fixed": "Fixed list",
}


REASON_LABEL = {
    "not_enrolled": "Not in the programme",
    "too_little_spare": "Too little charge above the reserve",
    "circuit_too_large": "Circuit too large for the battery",
    "not_available": "Household not available today",
    "no_battery_reading": "No battery monitor",
    "charge_unknown": "No charge reading today",
    "circuit_unknown": "Circuit not surveyed",
    "medical": "Medical equipment at home",
    "health_low": "Battery too worn",
    "battery_fault": "Battery fault",
    "reading_old": "Last reading too old",
    "quality_low": "Readings too patchy",
    "charge_uncertain": "Charge too uncertain",
    "temperature": "Battery too hot or cold",
    "temperature_unknown": "Battery temperature missing",
    "outage_risk": "A power cut is too likely",
    "recovering": "Recovering from a power cut",
    "on_outage": "In a power cut now",
    "opted_out": "Household opted out",
    "daily_limit": "Already used today",
    "weekly_limit": "Used three times this week",
    "consecutive_limit": "Used two days running",
    "yearly_limit": "Yearly limit reached",
    "no_load": "Nothing running on the circuit",
}


@dataclass
class Setting:
    """Everything up to 16:00 on the event day. Built once per scenario and seed, then only read."""

    cfg: RunConfig
    world: World
    forecaster: Forecaster
    state: FleetState
    past: list[dict[str, Any]]
    imports: np.ndarray  # (days before today, homes, 96) kW, what the meters recorded
    eligible_ever: np.ndarray
    build_seconds: float

    @property
    def today(self) -> int:
        return self.cfg.season_days - 1


@lru_cache(maxsize=6)
def build(scenario: str, seed: int) -> Setting:
    t0 = time.perf_counter()
    cfg = RunConfig(scenario=SCENARIOS[scenario], seed=seed)
    world = make_world(cfg)
    fc = fit(world).fresh()
    st = FleetState.fresh(world)
    past: list[dict[str, Any]] = []
    imports = np.zeros((cfg.season_days - 1, world.fleet.n, 96), dtype=np.float32)
    ever = np.zeros(world.fleet.n, bool)
    for d in range(cfg.season_days - 1):
        res, st, plan, need = autopilot_day(world, fc, st, d, cfg.dispatch)
        imports[d] = res.home_import
        if plan is None:
            continue
        ever |= np.array([x.status in ("selected", "standby", "refused") for x in plan.decisions])
        past.append(
            {
                "day": d,
                "date": world.date_of(d).isoformat(),
                "window": [clock(x) for x in plan.window],
                "drivers": need.drivers,
                "requested_kwh": plan.summary["requested_kwh"],
                "asked": len(res.outcomes),
                "took_part": sum(o.soc_start is not None for o in res.outcomes),
                "delivered_kwh": float(sum(o.delivered_kwh for o in res.outcomes)),
                "homes": [o.household_id for o in res.outcomes if o.soc_start is not None],
            }
        )
    return Setting(cfg, world, fc, st, past, imports, ever, time.perf_counter() - t0)


@dataclass
class Event:
    id: str
    operator: str
    note: str
    state: State
    need: Requirement
    policy: DispatchPolicy
    plan: Plan
    source: str  # forecast or operator
    alternatives: list[dict[str, Any]]
    grid: dict[str, Any] | None = None  # the grid check of this plan
    replies: dict[str, str] = field(default_factory=dict)
    messages: list[SimMessage] = field(default_factory=list)
    closing: list[SimMessage] = field(default_factory=list)  # with the credit, so written again when the prices change
    base: DayResult | None = None
    result: DayResult | None = None
    metrics: dict[str, Any] | None = None
    settlement: dict[str, Any] | None = None
    network: dict[str, Any] | None = None
    journeys: dict[str, dict[str, Any]] = field(default_factory=dict)
    price_book: str = "base"
    estop_block: int | None = None
    repeats: int = 0  # dispatch requests that came after the first and changed nothing


class Demo:
    """One session. Every public method is a step or a view; views never change anything.

    ``grid_check=False`` leaves out everything that ``ops`` adds to the planning and gives the evening of engine vpp-1.0
    exactly as it was frozen (docs/vpp/results/demo_manifest.json).
    """

    def __init__(self, scenario: str = "n40", seed: int = DEFAULT_SEED, *, grid_check: bool = True) -> None:
        if scenario not in SCENARIOS:
            raise EventError("unknown_scenario", f"Unknown scenario. Choose one of {', '.join(SCENARIOS)}.")
        self.lock = threading.RLock()
        self.scenario, self.seed = scenario, seed
        self.setting = build(scenario, seed)
        self.fc = self.setting.forecaster.day(self.setting.today)
        self._grid = self._grid_forecast() if grid_check else None
        self._clear()

    def _grid_forecast(self) -> grid.GridForecast:
        s = self.setting
        first = s.world.hist
        seen = s.forecaster.filled[first : first + s.today]
        return grid.GridForecast(
            s.world, self.fc, s.imports, seen, grid.assumed_map(s.world), s.cfg.scenario.transformer_kva
        )

    def _refill_windows(self, quantile: str = "p50") -> np.ndarray:
        """(transformers, 96): when refill that can wait may run.

        The planner's rule asks for spare supply in the middle forecast. A plan made for the high end of demand asks for it
        there, or its refill could run in the very hours the plan is meant for.
        """
        fc = self.fc if quantile == "p50" else {**self.fc, "p50": self.fc["p90"], "dt_p50": self.fc["dt_p90"]}
        ok = recharge_windows(fc, self.setting.world)
        return ok if self._grid is None else self._grid.refill_may_run(ok)

    def _clear(self) -> None:
        self.state = self.setting.state.copy()
        self._now: tuple[FleetState, FleetState] | None = None
        self.event: Event | None = None
        self.estop = False
        self.counter = 0
        self.audit = AuditTrail()
        self.audit.add(
            NOW_BLOCK,
            "system",
            "demo ready",
            scenario=self.scenario,
            seed=self.seed,
            engine=VPP_VERSION,
            safety=SAFETY_VERSION,
            **({} if self._grid is None else {"grid": grid.GRID_VERSION}),
            config=self.setting.cfg.config_hash()[:16],
        )

    # --- steps -------------------------------------------------------------------------------------------------------

    def reset(self) -> None:
        with self.lock:
            self._clear()

    def records(self) -> list[HomeRecord]:
        """What the operator can know at 16:00: today's cuts, battery use and charge so far, not last midnight's."""
        if self._now is None or self._now[0] is not self.state:
            now = state_at(self.setting.world, self.state, self.setting.today, NOW_BLOCK)
            self._now = (self.state, now)
        return snapshot(self.setting.world, self._now[1], self.setting.today, NOW_BLOCK)

    def need(self, quantile: str = "p50") -> Requirement:
        return requirement(self.fc, self.setting.world, quantile=quantile)

    def create(
        self,
        *,
        operator: str = "Demo operator",
        note: str = "",
        rule: SelectionRule = "forecast",
        rebound_aware: bool = True,
        quantile: str = "p50",
        start_block: int | None = None,
        minutes: int | None = None,
        target_kw: float | None = None,
    ) -> Event:
        with self.lock:
            if self.estop:
                raise EventError("emergency_stop", "The emergency stop is on. Clear it before planning an event.")
            if self.event is not None and self.event.state not in (State.CANCELLED,):
                raise EventError("event_exists", "There is already an event today. Cancel it or reset the demo.")
            custom = [start_block, minutes, target_kw]
            if any(x is not None for x in custom) and any(x is None for x in custom):
                raise EventError(
                    "incomplete_request", "Give the start, the length and the target together, or none of them."
                )
            pol = self.setting.cfg.dispatch.model_copy(
                update={"rule": rule, "rebound_aware": rebound_aware, "requirement_quantile": quantile}
            )
            if start_block is not None and minutes is not None and target_kw is not None:
                need = self._custom(start_block, minutes, target_kw)
                source = "operator"
            else:
                need, source = self.need(quantile), "forecast"
                if need.window is None:
                    raise EventError(
                        "no_need",
                        "The forecast shows no shortage large enough to plan for. Set your own window and target to run an event anyway.",
                    )
            plan, checked = self._plan_checked(need, pol)
            self.counter += 1
            ev = Event(
                id=f"EV-{self.scenario}-{self.seed}-{self.counter}",
                operator=operator.strip()[:60] or "Demo operator",
                note=note.strip()[:300],
                state=State.PLANNED,
                need=need,
                policy=pol,
                plan=plan,
                source=source,
                alternatives=self._alternatives(need, pol),
                grid=checked,
            )
            self.event = ev
            assert need.window is not None
            self.audit.add(
                NOW_BLOCK,
                ev.operator,
                "event planned",
                event=ev.id,
                source=source,
                window=[clock(x) for x in need.window],
                rule=rule,
                rebound_aware=rebound_aware,
                requested_kwh=round(plan.summary["requested_kwh"], 3),
                planned_kwh=round(plan.summary["planned_kwh"], 3),
                note=ev.note,
            )
            self.audit.add(
                NOW_BLOCK,
                "safety check",
                "plan checked",
                approved=len(plan.slots),
                refused=len(plan.safety.refused),
                version=SAFETY_VERSION,
            )
            for slot, verdict in plan.safety.refused:
                self.audit.add(
                    NOW_BLOCK,
                    "safety check",
                    "home refused",
                    home=slot.household_id,
                    rules=[v.code for v in verdict.violations],
                )
            self._audit_grid(ev)
            return ev

    def _audit_grid(self, ev: Event) -> None:
        if ev.grid is None:
            return
        self.audit.add(
            NOW_BLOCK,
            "grid check",
            f"plan {ev.grid['status']}",
            kept=ev.grid["kept"],
            held_back=len(ev.grid["held_back"]),
            phases_checked=ev.grid["phases_checked"],
            version=ev.grid["version"],
        )
        for h in ev.grid["held_back"]:
            self.audit.add(NOW_BLOCK, "grid check", "home held back", home=h["id"], why=h["reason"])

    def _custom(self, start: int, minutes: int, kw: float) -> Requirement:
        pol = self.setting.cfg.dispatch
        n = minutes // 15
        if minutes % 15 or not 2 <= n <= pol.max_window_blocks:
            raise EventError(
                "bad_window", f"The window must be 30 to {pol.max_window_blocks * 15} minutes, in steps of 15."
            )
        if start < pol.window_first_block or start + n > pol.window_last_block:
            raise EventError(
                "bad_window",
                f"The window must sit between {clock(pol.window_first_block)} and {clock(pol.window_last_block)}.",
            )
        if not (
            np.isfinite(kw) and 0 < kw <= self.setting.cfg.scenario.rating_kw * self.setting.cfg.scenario.n_transformers
        ):
            raise EventError(
                "bad_target",
                f"The target must be above zero and at most {self.setting.cfg.scenario.rating_kw * self.setting.cfg.scenario.n_transformers:,.1f} kW, which is all the transformers can carry.",
            )
        total = np.zeros(96)
        total[start : start + n] = kw
        base = self.need()
        return Requirement(total, base.gap, np.zeros_like(base.by_dt), (start, start + n), ["operator request"])

    def _plan(self, need: Requirement, pol: DispatchPolicy, skip: frozenset[str] = frozenset()) -> Plan:
        return make_plan(
            self.records(),
            need,
            self.setting.cfg.safety,
            pol,
            now_block=NOW_BLOCK,
            estop=self.estop,
            rng=np.random.default_rng(self.seed),
            dt_load=self.fc["dt_p50"],
            rating_kw=self.setting.cfg.scenario.rating_kw,
            skip=skip,
        )

    def _plan_checked(self, need: Requirement, pol: DispatchPolicy) -> tuple[Plan, dict[str, Any] | None]:
        """Plan, test against the grid, hold back the homes that do not fit, and plan again without them until all fit.

        Every round holds back at least one more home, so this ends. Each new plan passes the 38 safety rules again.
        """
        plan = first = self._plan(need, pol)
        g = self._grid
        if g is None:
            return plan, None
        by_id = {r.household_id: r for r in self.records()}
        index = {h: i for i, h in enumerate(by_id)}
        everyone = pol.model_copy(update={"assumed_response": dict.fromkeys(pol.assumed_response, 1.0)})
        windows = self._refill_windows(pol.requirement_quantile)
        seen: dict[tuple[str, int, int, bool], np.ndarray] = {}

        def refill(s: Slot, may_wait: bool) -> np.ndarray:
            key = (s.household_id, s.start_block, s.blocks, may_wait)
            if key not in seen:
                seen[key] = expected_refill([s], by_id, everyone, windows if may_wait else None, NOW_BLOCK)
            return seen[key]

        held: dict[str, tuple[Slot, grid.Added]] = {}
        while True:
            result = grid.check(plan.slots, g, index, refill)
            if not result.held:
                break
            held |= {s.household_id: (s, why) for s, why in result.held}
            plan = self._plan(need, pol, frozenset(held))
        result.held = list(held.values())
        assert need.window is not None
        a, b = need.window
        for d in plan.decisions:
            if "circuit_too_large" in d.codes and d.household_id in by_id:
                f = assess(by_id[d.household_id], a, b - a, self.setting.cfg.safety).feasible
                d.reason = lifecycle.clearer(d.reason, f)
            if d.household_id in held:
                s, why = held[d.household_id]
                d.status, d.codes = "held_back", [f"grid_{why.where}"]
                d.reason = grid.sentence(why, s.transformer)
        whole, _, over = self._parts(need, self._expected(plan))
        if float(whole.max()) >= SERVED:
            for d in plan.decisions:
                if d.status == "standby":  # the engine says "homes ahead cover the request", which is not so here
                    d.codes, d.reason = ["no_useful_slot"], TOO_LITTLE.format(pol.min_slot_kwh)
                    r, n = by_id[d.household_id], min((d.minutes or 0) // 15, b - a)
                    use = np.minimum(np.array(r.backed_profile_kw), over[r.transformer])
                    best = max(float(use[i : i + n].sum()) for i in range(a, b - n + 1)) / 4
                    if pol.rule != "forecast" and best >= pol.min_slot_kwh:  # only that rule looks at each transformer
                        d.reason = POOLED
        plan.eligible += len(held)
        plan.summary |= {"eligible": plan.eligible, "held_back": len(held)}
        short, before = (float(self._parts(need, self._by_dt(p))[0].sum()) / 4 for p in (plan, first))
        costs = {"costs_kwh": max(0.0, short - before)}  # what is missing only because of this check, if all say yes
        return plan, grid.plan_view(g, result, index, refill) | costs

    def _alternatives(self, need: Requirement, pol: DispatchPolicy) -> list[dict[str, Any]]:
        """The same request planned in other ways, so the operator can compare before approving. Nothing is run."""
        out = []
        for key in ("forecast", "fair", "random", "fixed"):
            p, _ = self._plan_checked(need, pol.model_copy(update={"rule": key}))
            repeat = sum(
                1
                for d in p.decisions
                if d.status == "selected"
                and (r := next((x for x in [self._by_id(d.household_id)] if x), None))
                and r.events_7d > 0
            )
            out.append(
                {
                    "rule": key,
                    "label": RULE_LABEL[key],
                    "current": key == pol.rule,
                    "selected": len(p.slots),
                    **({} if self._grid is None else {"held_back": p.summary["held_back"]}),
                    "planned_kwh": p.summary["planned_kwh"],
                    "expected_kwh": p.summary["expected_kwh"],
                    "expected_unserved_kwh": float(self._parts(need, self._expected(p))[0].sum()) / 4,
                    "asked_again_this_week": repeat,
                }
            )
        return out

    def _by_id(self, hid: str) -> HomeRecord | None:
        if not hasattr(self, "_index") or self._index[0] is not self.state:
            self._index: tuple[FleetState, dict[str, HomeRecord]] = (
                self.state,
                {r.household_id: r for r in self.records()},
            )
        return self._index[1].get(hid)

    def _need_event(self) -> Event:
        if self.event is None:
            raise EventError("no_event", "No event yet. Plan one first.")
        return self.event

    def notify(self) -> Event:
        with self.lock:
            ev = self._need_event()
            if ev.state in (State.NOTIFIED, State.DISPATCHED, State.SETTLED):
                return ev  # asking twice sends nothing twice
            if ev.grid is not None and ev.grid["status"] == "refused":
                raise EventError(
                    "grid_refused",
                    "The grid check held back every home, so there is nobody to ask. Cancel this plan and try another window.",
                )
            nxt = advance(ev.state, State.NOTIFIED)
            w, day = self.setting.world, self.setting.today
            if not in_hours(NOW_BLOCK):
                raise EventError("outside_hours", "Messages may only go out between 08:00 and 21:00.")
            idx = {h: i for i, h in enumerate(w.fleet.household_id)}
            ev.replies = {s.household_id: reply_of(w, day, idx[s.household_id]) for s in ev.plan.slots}
            reserves = {s.household_id: self._floor(s) for s in ev.plan.slots}
            ev.messages = invite(w, day, ev.plan.slots, ev.replies, reserves, NOW_BLOCK)
            ev.state = nxt
            c = Counter(ev.replies.values())
            self.audit.add(
                NOW_BLOCK,
                ev.operator,
                "notifications simulated",
                homes=len(ev.replies),
                accepted=c["accepted"],
                declined=c["declined"],
                no_answer=c["no_answer"],
                sent_for_real=0,
            )
            return ev

    def _floor(self, s: Slot) -> float:
        r = self._by_id(s.household_id)
        assert r is not None and r.chemistry is not None
        return floor_soc(r, CHEMISTRY[Chemistry(r.chemistry)], self.setting.cfg.safety, s.start_block, s.end_block)

    def set_reply(self, hid: str, reply: str) -> Event:
        """Play a household that changes its mind before dispatch. It can always say no. Nobody can turn a no into a yes."""
        with self.lock:
            ev = self._need_event()
            if ev.state != State.NOTIFIED:
                raise EventError(
                    "wrong_step", "Replies can be changed only after the notifications and before the dispatch."
                )
            if hid not in ev.replies:
                raise EventError("unknown_home", "That home was not asked.")
            if reply not in ("accepted", "declined", "no_answer"):
                raise EventError("bad_reply", "A reply is accepted, declined or no_answer.")
            if reply == ev.replies[hid]:
                return ev
            if reply == "accepted":
                raise EventError(
                    "reply_final", "A home that did not say yes cannot be changed to yes. Only the household can agree."
                )
            before, ev.replies[hid] = ev.replies[hid], reply
            self.audit.add(
                NOW_BLOCK + 1, "demo user, playing the household", "reply changed", home=hid, before=before, reply=reply
            )
            return ev

    def opt_out(self, hid: str, out: bool) -> None:
        """Household opt-out. Takes effect at once, also inside a planned event."""
        with self.lock:
            idx = {h: i for i, h in enumerate(self.setting.world.fleet.household_id)}
            if hid not in idx:
                raise EventError("unknown_home", "No such home.")
            if not self.setting.world.fleet.enrolled[idx[hid]]:
                raise EventError("not_enrolled", "That home is not in the programme.")
            if self.event is not None and self.event.state in (State.DISPATCHED, State.SETTLED):
                raise EventError("event_closed", "The event has already run. Reset the demo to try an opt-out.")
            self.state = self.state.copy()
            self.state.opted_out[idx[hid]] = out
            self.audit.add(
                NOW_BLOCK, "demo user, playing the household", "opted out" if out else "opted back in", home=hid
            )
            ev = self.event
            if (
                ev is not None
                and ev.state in (State.PLANNED, State.NOTIFIED)
                and out
                and any(s.household_id == hid for s in ev.plan.slots)
            ):
                if ev.state == State.PLANNED:
                    ev.plan, ev.grid = self._plan_checked(ev.need, ev.policy)
                    ev.alternatives = self._alternatives(ev.need, ev.policy)
                    self.audit.add(
                        NOW_BLOCK,
                        "system",
                        "event planned again after opt-out",
                        planned_kwh=round(ev.plan.summary["planned_kwh"], 3),
                    )
                    self._audit_grid(ev)
                else:
                    ev.replies[hid] = "declined"

    def cancel(self) -> Event:
        with self.lock:
            ev = self._need_event()
            ev.state = advance(ev.state, State.CANCELLED)
            self.audit.add(NOW_BLOCK, ev.operator, "event cancelled", event=ev.id)
            return ev

    def set_estop(self, on: bool) -> None:
        with self.lock:
            if on == self.estop:
                return
            self.estop = on
            self.audit.add(NOW_BLOCK, "operator", "emergency stop on" if on else "emergency stop cleared")
            if on and self.event is not None and self.event.state in (State.PLANNED, State.NOTIFIED):
                self.event.state = State.CANCELLED
                self.audit.add(NOW_BLOCK, "system", "event cancelled by emergency stop", event=self.event.id)

    def dispatch(self, estop_block: int | None = None) -> Event:
        with self.lock:
            ev = self._need_event()
            if ev.state in (State.DISPATCHED, State.SETTLED):  # a second request changes nothing, and says so
                ev.repeats += 1
                self.audit.add(95, ev.operator, "repeated dispatch ignored", event=ev.id)
                return ev
            if self.estop:
                raise EventError("emergency_stop", "The emergency stop is on. Nothing can be dispatched.")
            nxt = advance(ev.state, State.DISPATCHED)
            if estop_block is not None and not ev.plan.window[0] <= estop_block <= ev.plan.window[1]:
                raise EventError("bad_stop_time", "The stop time must be inside the event.")
            w, day = self.setting.world, self.setting.today
            ev.base = baseline_day(w, self.state, day)
            ev.result, _ = run_day(
                w,
                self.state,
                day,
                ev.plan.slots,
                manage_recharge=ev.policy.rebound_aware,
                recharge_ok=self._refill_windows(ev.policy.requirement_quantile),
                estop_block=estop_block,
                replies=ev.replies,
            )
            ev.estop_block = estop_block
            ev.metrics = compare(w, ev.base, ev.result, ev.plan.window)
            ev.journeys = self._journeys(ev)
            ev.state = nxt
            c = Counter(o.status for o in ev.result.outcomes)
            self.audit.add(
                ev.plan.window[0],
                ev.operator,
                "simulated dispatch",
                event=ev.id,
                slots=len(ev.plan.slots),
                real_devices=0,
            )
            for o in ev.result.outcomes:
                if o.status in ("refused_at_start", "device_failed", "ended_early", "power_cut", "stopped"):
                    self.audit.add(
                        o.slot.start_block if o.end_block is None else o.end_block,
                        "safety check" if o.status == "refused_at_start" else "simulation",
                        o.status.replace("_", " "),
                        home=o.household_id,
                        why=o.detail,
                    )
            for b, action, detail in ev.result.log:
                self.audit.add(b, "operator", action.replace("_", " "), detail=detail)
            self.audit.add(
                95,
                "system",
                "event finished",
                outcome=dict(sorted(c.items())),
                delivered_kwh=round(ev.metrics["delivered_kwh"], 4),
                reserve_breaches=ev.metrics["reserve_breaches"],
                exported_kwh=round(ev.metrics["export_kwh"], 4),
            )
            return ev

    def _journeys(self, ev: Event) -> dict[str, dict[str, Any]]:
        """Each asked home from planning to its end, with what each of the two safety checks knew."""
        assert ev.result is not None
        w, day, pol = self.setting.world, self.setting.today, self.setting.cfg.safety
        planned = {r.household_id: r for r in self.records()}
        then: dict[int, FleetState] = {}
        out = {}
        grid_text = None
        if ev.grid is not None:
            known = ev.grid["phases_checked"]
            grid_text = f"Its refill fits on its {'phase and transformer' if known else 'transformer. The phases were not checked'}"
        for o in ev.result.outcomes:
            b = o.slot.start_block
            before = lifecycle.project(planned[o.household_id], o.slot, pol)
            now: lifecycle.Projection | None = None
            violations: list[Reason] = []
            if o.status == "refused_at_start" or o.soc_start is not None:
                if b not in then:
                    then[b] = state_at(w, self.state, day, b)
                rec, violations = lifecycle.recheck(w, then[b], day, o, pol)
                now = lifecycle.project(rec, o.slot, pol)
            out[o.household_id] = lifecycle.journey(o, before, now, violations, NOW_BLOCK, grid_text)
        return out

    def settle(self, price_book: str = "base", custom: PriceBook | None = None) -> Event:
        with self.lock:
            ev = self._need_event()
            if ev.state == State.SETTLED and ev.price_book == price_book and custom is None:
                return ev
            if ev.state != State.SETTLED:
                advance(ev.state, State.SETTLED)
            if custom is None and price_book not in PRICE_BOOKS:
                raise EventError("unknown_prices", f"Unknown price set. Choose one of {', '.join(PRICE_BOOKS)}.")
            assert ev.base is not None and ev.result is not None
            book = custom or PRICE_BOOKS[price_book]
            ev.settlement = settle(
                self.setting.world,
                ev.base,
                ev.result,
                ev.plan.summary,
                ev.plan.window,
                {r.household_id: r for r in self.records()},
                self.state.event_days,
                book,
                self.setting.imports,
            )
            ev.price_book, ev.state = "custom" if custom else price_book, State.SETTLED
            out = accounts.published(ev.settlement)
            ev.closing = thanks(self.setting.world, out["rows"], ev.plan.window[1])  # again when the prices change
            credits = next(x["amounts"]["households"] for x in out["accounts"]["lines"] if x["key"] == "credits")
            self.audit.add(
                95,
                ev.operator,
                "settlement calculated",
                prices=book.name,
                status=out["accounts"]["status"],
                credits_inr=credits,
                combined_net_inr=out["accounts"]["net"]["combined"],
                payments_made=0,
            )
            return ev

    # --- views -------------------------------------------------------------------------------------------------------

    def meta(self) -> dict[str, Any]:
        s = self.setting
        return {
            "label": SIM_LABEL,
            "engine": VPP_VERSION,
            "product": PRODUCT_VERSION if self._grid else VPP_VERSION,
            "safety": SAFETY_VERSION,
            "grid_check": grid.GRID_VERSION if self._grid else None,
            "scenario": self.scenario,
            "seed": self.seed,
            "demo_seed": DEFAULT_SEED,
            "evenings": [
                {"key": "typical", "seed": DEFAULT_SEED, "title": evenings.TITLES["typical"][0]},
                {"key": "favourable", "seed": DEMO_SEED, "title": evenings.TITLES["favourable"][0]},
                {"key": "adverse", "seed": ADVERSE_SEED, "title": evenings.TITLES["adverse"][0]},
            ],
            "scenarios": [
                {
                    "key": k,
                    "title": x.title,
                    "homes": x.n_homes,
                    "transformers": x.n_transformers,
                    "kva": x.transformer_kva,
                    "purpose": x.purpose,
                }
                for k, x in SCENARIOS.items()
            ],
            "date": s.world.date_of(s.today).isoformat(),
            "now": clock(NOW_BLOCK),
            "config_hash": s.cfg.config_hash(),
            "build_seconds": s.build_seconds,
            "event_state": self.event.state.value if self.event else None,
            "event_id": self.event.id if self.event else None,
            "estop": self.estop,
            "scripted_day": "The last day is scripted: 41 °C or more, weak wind, and no transformer fault after 15:00.",
            "ran": self.event is not None and self.event.result is not None,
            "price_books": {k: b.name for k, b in PRICE_BOOKS.items()},
            "rules": RULE_LABEL,
        }

    def overview(self) -> dict[str, Any]:
        s, sc = self.setting, self.setting.cfg.scenario
        need = self.need()
        fc = self.fc
        recs = self.records()
        f = s.world.fleet
        window = need.window
        blocks = window or (76, 84)
        ok = [assess(r, blocks[0], blocks[1] - blocks[0], s.cfg.safety) for r in recs]
        eligible = [a for a in ok if a.eligible and a.feasible]
        dts = []
        for k in range(sc.n_transformers):
            here = [a for a, r in zip(ok, recs, strict=True) if r.transformer == k]
            peak = int(68 + np.argmax(fc["dt_p50"][k, 68:92]))
            dts.append(
                {
                    "transformer": k + 1,
                    "kva": sc.transformer_kva,
                    "rating_kw": sc.rating_kw,
                    "homes": sc.homes_per_transformer,
                    "enrolled": sum(r.enrolled for r in recs if r.transformer == k),
                    "eligible": sum(a.eligible for a in here),
                    "forecast_peak_kw": float(fc["dt_p50"][k, 68:92].max()),
                    "forecast_peak_time": clock(peak),
                    "loading": float(fc["dt_p50"][k, 68:92].max() / sc.rating_kw),
                    "loading_high": float(fc["dt_p90"][k, 68:92].max() / sc.rating_kw),
                    "feasible_kw": float(sum(a.feasible.power_kw for a in here if a.eligible and a.feasible)),
                    "need_kwh": float(need.by_dt[k].sum() / 4),
                }
            )
        return {
            "homes": f.n,
            "inverter_homes": int(f.has_inverter.sum()),
            "enrolled": int(f.enrolled.sum()),
            "eligible": len(eligible),
            "flexible_kw": float(sum(a.feasible.power_kw for a in eligible if a.feasible)),
            "flexible_kwh": float(sum(a.feasible.power_kw * a.feasible.minutes / 60 for a in eligible if a.feasible)),
            "battery_kwh": float(f.usable_kwh[f.enrolled].sum()),
            "transformers": dts,
            "transformer_kva": sc.transformer_kva,
            "local_solar_kwp": sc.local_solar_kwp,
            "need": self._need_view(need),
            "outlook": self._outlook(need),
            "past_events": [{k: v for k, v in p.items() if k != "homes"} for p in s.past],
            "homes_map": self._map(recs, ok),
            "evidence": Evidence.SYNTHETIC.value,
        }

    def _outlook(self, need: Requirement) -> dict[str, Any] | None:
        """What a plan made now would be expected to give, and what would still be missing. Nothing is created."""
        if need.window is None or self.estop:  # with the emergency stop on, no plan can be made at all
            return None
        p, checked = self._plan_checked(need, self.setting.cfg.dispatch)
        return {
            "eligible": p.summary["eligible"],
            "grid": checked,
            "asked": len(p.slots),
            "expected_kwh": p.summary["expected_kwh"],
            "still_short": self._open(need, self._expected(p), p),
            "effect": self._effect(p),
        }

    def _held_now(self, need: Requirement) -> list[dict[str, Any]]:
        if need.window is None:
            return []
        _, checked = self._plan_checked(need, self.setting.cfg.dispatch)
        return checked["held_back"] if checked else []

    def _effect(self, p: Plan, quantile: str = "p50") -> dict[str, Any]:
        """The evening's shortage by forecast, without the plan and with it, refill included. Known before approval.

        A plan made for the high end of demand is judged on that forecast as well, under ``high``.
        """
        hours = slice(68, 96)
        records = {r.household_id: r for r in self.records()}
        refill = expected_refill(p.slots, records, self._policy(p), self._refill_windows(quantile), NOW_BLOCK)

        def by(demand: np.ndarray) -> dict[str, Any]:
            net = demand - self.fc["supply"]
            without = np.maximum(net, 0.0)[hours]
            with_ = np.maximum(net - p.expected_kw + refill, 0.0)[hours]
            return {
                "short_kwh_without": float(without.sum()) / 4,
                "short_kwh_with": float(with_.sum()) / 4,
                "refill_kwh": float(refill.sum()) / 4,
                "peak_kw_without": float(demand[hours].max()),
                "peak_kw_with": float((demand - p.expected_kw + refill)[hours].max()),
                "worse": bool(with_.sum() > without.sum() + 0.04),  # 0.01 kWh
            }

        return by(self.fc["p50"]) | {"high": by(self.fc["p90"]) if quantile == "p90" else None}

    def _policy(self, p: Plan) -> DispatchPolicy:
        return self.setting.cfg.dispatch.model_copy(update={"rebound_aware": p.rebound_aware})

    def _wind_view(self, need: Requirement) -> dict[str, Any]:
        """How much of the expected supply gap is there because the wind is weak: the same evening with average wind."""
        fc, pol = self.fc, self.setting.cfg.dispatch
        hours = slice(pol.window_first_block, pol.window_last_block)
        average = self.setting.world.wind_kw
        gap = np.maximum(fc["p50"] - fc["supply"], 0.0)[hours]
        usual = np.maximum(fc["p50"] - (fc["supply"] - fc["wind_kw"] + average), 0.0)[hours]
        return {
            "forecast_kw": fc["wind_kw"],
            "average_kw": average,
            "gap_kwh": float(gap.sum()) / 4,
            "gap_kwh_with_average_wind": float(usual.sum()) / 4,
        }

    def _map(self, recs: list[HomeRecord], ok: list[Any]) -> list[dict[str, Any]]:
        chosen = {d.household_id: d.status for d in self.event.plan.decisions} if self.event else {}
        done = (
            {o.household_id: o.status for o in self.event.result.outcomes} if self.event and self.event.result else {}
        )
        out = []
        for r, a in zip(recs, ok, strict=True):
            kind = (
                "no_inverter"
                if r.nominal_kwh is None
                else "not_enrolled"
                if not r.enrolled
                else "eligible"
                if a.eligible
                else "not_eligible"
            )
            out.append(
                {
                    "id": r.household_id,
                    "transformer": r.transformer + 1,
                    "kind": kind,
                    "plan": chosen.get(r.household_id),
                    "outcome": done.get(r.household_id),
                }
            )
        return out

    def _need_view(self, need: Requirement) -> dict[str, Any]:
        if need.window is None:
            return {"needed": False, "drivers": [], "requested_kwh": 0.0, "gap_kwh": float(need.gap.sum() / 4)}
        a, b = need.window
        return {
            "needed": True,
            "start_block": a,
            "end_block": b,
            "start": clock(a),
            "end": clock(b),
            "minutes": (b - a) * 15,
            "drivers": need.drivers,
            "requested_kwh": float(need.total.sum() / 4),
            # The request also covers load above the transformer's rating. This is the part that is missing power.
            "gap_kwh": float(need.gap.sum() / 4),
            "peak_kw": float(need.total.max()),
            "by_block": need.total.tolist(),
            "gap_by_block": need.gap.tolist(),
            "transformer_excess_by_block": need.by_dt.sum(axis=0).tolist(),
        }

    def forecast_view(self) -> dict[str, Any]:
        s, w, fc = self.setting, self.setting.world, self.fc
        ran = self.event is not None and self.event.result is not None
        day = w.hist + s.today
        hist = s.forecaster.filled[day - 7 : day].sum(axis=1)
        m = dict(s.forecaster.metrics)
        high = self.need("p90")
        return {
            "times": [clock(b) for b in range(96)],
            "demand": {k: fc[k].tolist() for k in ("p10", "p50", "p90")},
            "solar": {"p50": fc["solar"].tolist(), "low": fc["solar_low"].tolist(), "high": fc["solar_high"].tolist()},
            "supply": fc["supply"].tolist(),
            "net_load": (fc["p50"] - fc["solar"]).tolist(),
            "firm_kw": fc["firm_kw"],
            "wind_kw": fc["wind_kw"],
            "wind_average_kw": w.wind_kw,
            "firm_ratio": s.cfg.scenario.firm_supply_ratio,
            "last_7_days_mean": hist.mean(axis=0).tolist(),
            "temperature": w.temp_fc[day].tolist(),
            "actual": w.dt_demand[day].sum(axis=0).tolist() if ran else None,
            "actual_supply": w.supply(day, False).tolist() if ran else None,
            "actual_note": "What really happened in the simulation is added to the chart only after the event has run, so the plan cannot have used it.",
            "metrics": m,
            "method_labels": METHOD_LABEL,
            "need": self._need_view(self.need()),
            "need_high": self._need_view(high),
            "wind": self._wind_view(self.need()),
            "transformers": [
                {"transformer": k + 1, **{q: fc[f"dt_{q}"][k].tolist() for q in ("p10", "p50", "p90")}}
                for k in range(min(w.n_dt, 20))
            ],
            "rating_kw": s.cfg.scenario.rating_kw,
            "evidence": Evidence.SYNTHETIC.value,
        }

    def fleet_view(self) -> dict[str, Any]:
        pol = self.setting.cfg.safety
        need = self.need()
        ev = self.event
        a, b = ev.plan.window if ev else need.window or (76, 84)
        rows = []
        plan = {d.household_id: d for d in ev.plan.decisions} if ev else {}
        # Before anything is planned: the homes that a plan made now would leave out for the grid's sake.
        held = {} if ev or self.estop else {h["id"]: h["reason"] for h in self._held_now(need)}
        for r in self.records():
            x = assess(r, a, b - a, pol)
            d = plan.get(r.household_id)
            f = x.feasible if x.eligible else None
            rows.append(
                {
                    "id": r.household_id,
                    "transformer": r.transformer + 1,
                    "phase": self._phase(r.household_id),
                    "enrolled": r.enrolled,
                    "has_inverter": r.nominal_kwh is not None,
                    "opted_out": r.opted_out,
                    "chemistry": CHEMISTRY[Chemistry(r.chemistry)].label if r.chemistry else None,
                    "nominal_kwh": r.nominal_kwh,
                    "soc": r.soc,
                    "soh": r.soh,
                    "backed_kw": None if r.backed_profile_kw is None else float(np.mean(r.backed_profile_kw[a:b])),
                    "circuit_kw": r.circuit_rating_kw,
                    "inverter_kw": r.inverter_kw,
                    "reserve": x.feasible.floor_soc if x.feasible else r.reserve_pref,
                    "reading_age_min": r.reading_age_min,
                    "quality": r.quality,
                    "route": r.route.value if r.route else None,
                    "sensing": r.sensing.value,
                    "events_7d": r.events_7d,
                    "events_total": r.events_365d,
                    "days_since_event": r.days_since_event,
                    "eligible": x.eligible,
                    "feasible_kw": f.power_kw if f else None,
                    "feasible_kwh": f.power_kw * f.minutes / 60 if f else None,
                    "minutes": f.minutes if f else None,
                    "reason_codes": [c.code for c in x.reasons],
                    "reason": lifecycle.clearer("; ".join(c.text for c in x.reasons), x.feasible),
                    "grid_reason": held.get(r.household_id),
                    "plan": d.status if d else None,
                    "plan_reason": d.reason if d else None,
                }
            )
        return {
            "rows": rows,
            "window": [clock(a), clock(b)],
            "policy": pol.model_dump(),
            "evidence": Evidence.SIMULATED.value,
            "chemistry": {CHEMISTRY[c].label: CHEMISTRY[c].model_dump() for c in Chemistry},
        }

    def home_view(self, hid: str) -> dict[str, Any]:
        r = self._by_id(hid)
        if r is None:
            raise EventError("unknown_home", "No such home.")
        s = self.setting
        ev = self.event
        a, b = ev.plan.window if ev else self.need().window or (76, 84)
        x = assess(r, a, b - a, s.cfg.safety)
        d = next((d for d in ev.plan.decisions if d.household_id == hid), None) if ev else None
        o = next((o for o in ev.result.outcomes if o.household_id == hid), None) if ev and ev.result else None
        i = s.world.fleet.household_id.index(hid)
        fields = [
            _field(
                "Battery type", CHEMISTRY[Chemistry(r.chemistry)].label if r.chemistry else None, "", Evidence.SYNTHETIC
            ),
            _field("Battery size", r.nominal_kwh, "kWh", Evidence.SYNTHETIC),
            _field("Battery health", r.soh, "share", Evidence.SIMULATED),
            _field("State of charge", r.soc, "share", Evidence.SIMULATED),
            _field("Charge error", r.soc_sigma, "share", Evidence.ASSUMED),
            _field("Inverter rating", r.inverter_kw, "kW", Evidence.SYNTHETIC),
            _field("Circuit rating", r.circuit_rating_kw, "kW", Evidence.SYNTHETIC),
            _field(
                "Backed-up load in the window",
                None if r.backed_profile_kw is None else float(np.mean(r.backed_profile_kw[a:b])),
                "kW",
                Evidence.SYNTHETIC,
            ),
            _field("Reserve the household chose", r.reserve_pref, "share", Evidence.SYNTHETIC),
            _field("Essential load in a cut", r.essential_kw, "kW", Evidence.SYNTHETIC),
            _field("Battery temperature", r.temp_c, "°C", Evidence.SIMULATED),
            _field("Last reading", r.reading_age_min, "minutes ago", Evidence.SIMULATED),
            _field("Data quality", r.quality, "0 to 1", Evidence.DERIVED),
            _field("Chance of a cut, next 4 h", r.outage_risk, "share", Evidence.SYNTHETIC),
        ]
        return {
            "id": hid,
            "transformer": r.transformer + 1,
            "phase": self._phase(hid),
            "enrolled": r.enrolled,
            "opted_out": r.opted_out,
            "medical": r.medical,
            "available": r.available,
            "route": r.route.value if r.route else None,
            "sensing": r.sensing.value,
            "language": r.language,
            "fields": fields,
            "eligible": x.eligible,
            "reasons": [asdict(c) | {"text": lifecycle.clearer(c.text, x.feasible)} for c in x.reasons],
            "feasible": asdict(x.feasible) if x.feasible else None,
            "backup_hours_now": backup_hours(r.soc, r)
            if r.soc is not None and r.chemistry and r.soh and r.essential_kw
            else None,
            "past_events": [p["date"] for p in s.past if hid in p["homes"]],
            "decision": _decision(d) if d else None,
            "outcome": None
            if o is None or ev is None or ev.result is None
            else {
                "status": o.status,
                "detail": o.detail,
                "journey": ev.journeys.get(hid),
                "delivered_kwh": o.delivered_kwh,
                "soc_start": o.soc_start,
                "soc_end": o.soc_end,
                "soc": ev.result.soc[i].tolist(),
                "soc_without": ev.base.soc[i].tolist() if ev.base else None,
                "reserve": o.floor_soc,
            },
        }

    def event_view(self) -> dict[str, Any]:
        ev = self.event
        if ev is None:
            return {"event": None, "need": self._need_view(self.need()), "estop": self.estop}
        p = ev.plan
        codes = Counter(c for d in p.decisions if d.status == "excluded" for c in d.codes[:1])
        texts = {c: d.reason.split(";")[0] for d in p.decisions if d.status == "excluded" for c in d.codes[:1]}
        out: dict[str, Any] = {
            "event": {
                "id": ev.id,
                "operator": ev.operator,
                "note": ev.note,
                "state": ev.state.value,
                "source": ev.source,
                "rule": ev.policy.rule,
                "rule_label": RULE_LABEL.get(ev.policy.rule, ev.policy.rule),
                "rebound_aware": ev.policy.rebound_aware,
                "quantile": ev.policy.requirement_quantile,
                "need": self._need_view(ev.need),
                "summary": p.summary,
                "still_short": self._open(ev.need, self._expected(p), p),
                "open_after_answers": self._open_after_answers(ev),
                "short_even_if_all_say_yes": _still_short(self._parts(ev.need, self._by_dt(p))[0]),
                "effect": self._effect(p, ev.policy.requirement_quantile),
                "curves": {
                    "times": [clock(b) for b in range(96)],
                    "requested": p.requested_kw.tolist(),
                    "planned": p.planned_kw.tolist(),
                    "expected": p.expected_kw.tolist(),
                },
                "decisions": [
                    _decision(d) | self._precheck(d)
                    for d in p.decisions
                    if d.status != "excluded" or self.setting.world.fleet.n <= 400 or d.codes != ["not_enrolled"]
                ],
                "excluded_by_reason": [
                    {"code": c, "label": REASON_LABEL.get(c, texts[c]), "count": n, "example": texts[c]}
                    for c, n in codes.most_common()
                ],
                "alternatives": ev.alternatives,
                "safety": {
                    "version": SAFETY_VERSION,
                    "rules_per_home": N_RULES,
                    "checked": len(p.slots) + len(p.safety.refused),
                    "approved": len(p.slots),
                    "refused": len(p.safety.refused),
                },
                "grid": ev.grid,
                "replies": ev.replies,
                "repeated_requests": ev.repeats,
                "price_book": ev.price_book,
                "estop_block": ev.estop_block,
            },
            "estop": self.estop,
        }
        return out

    def _open_after_answers(self, ev: Event) -> dict[str, Any] | None:
        """What the request still lacks once the homes have answered: only those that said yes are counted."""
        if not ev.replies:
            return None
        given = self._by_dt(ev.plan, lambda s: float(ev.replies.get(s.household_id) == "accepted"))
        return self._open(ev.need, given, ev.plan)

    def _by_dt(self, p: Plan, share: Callable[[Slot], float] = lambda _: 1.0) -> np.ndarray:
        """(transformers, 96) kW that the homes of a plan take off, each home on its own transformer."""
        out = np.zeros((self.setting.cfg.scenario.n_transformers, 96))
        for s in p.slots:
            out[s.transformer, s.start_block : s.end_block] += np.array(s.planned_kw) * share(s)
        return out

    def _expected(self, p: Plan) -> np.ndarray:
        """The same after the usual share of refusals and faults. Added up it is the plan's own expected_kw."""
        route = {r.household_id: r.route.value for r in self.records() if r.route is not None}
        usual = self.setting.cfg.dispatch.assumed_response
        return self._by_dt(p, lambda s: usual[route[s.household_id]])

    def _parts(self, need: Requirement, given: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """What stays open, in kW: of the request (96,), of the missing power (96,) and above each rating (transformers, 96).

        A home relieves its own transformer only, so what one gives is never set against the load on another. A target typed
        by the operator is taken as it is, and the other two then come from the forecast.
        """
        typed = need.drivers == ["operator request"]
        real, total = self.need() if typed else need, given.sum(axis=0)
        power, over = np.maximum(real.gap - total, 0.0), np.maximum(real.by_dt - given, 0.0)
        return np.maximum(need.total - total, 0.0) if typed else np.maximum(power, over.sum(axis=0)), power, over

    def _open(self, need: Requirement, given: np.ndarray, p: Plan) -> dict[str, Any]:
        """What a request still lacks, by the two things it is made of.

        ``power`` is missing power. It can come from elsewhere. ``over_rating`` is load above a transformer's rating. Power from
        elsewhere reaches the homes through that same transformer, so it cannot help there. ``overlap`` says whether both fall
        in the same quarter hour, where they must not be added. ``no_use`` counts the chosen homes that can do nothing for
        this request: the forecast shows no power missing and nothing above their transformer's rating. The planner asks them all the same.
        """
        whole, power, over = self._parts(need, given)
        typed, left = need.drivers == ["operator request"], over.sum(axis=1) / 4
        on = {int(k) for k in np.flatnonzero(left > 0.005)}
        idle = not typed and float(need.gap.max()) <= 0
        return _still_short(whole) | {
            "typed": typed,
            "power": _still_short(power),
            "overlap": bool(((power > 0.005) & (over.sum(axis=0) > 0.005)).any()),
            "over_rating": {"kwh": float(left.sum()), "on": [k + 1 for k in sorted(on)], "of": len(left)},
            "chosen": len(p.slots),
            "chosen_on": sum(s.transformer in on for s in p.slots),
            "no_use": sum(float(need.by_dt[s.transformer].max()) <= 0 for s in p.slots) if idle else 0,
        }

    def _phase(self, hid: str) -> str | None:
        """A, B or C as the network model assumes it, or None where phases are not modelled."""
        g = self._grid
        if g is None or not g.phases_known or g.phases is None:
            return None
        p = g.phases.phase[self.setting.world.fleet.household_id.index(hid)]
        return None if p is None else grid.PHASES[p]

    def lessons_view(self) -> dict[str, Any]:
        """What worked, what did not and what nobody has tested, from this evening's own figures."""
        ev = self._need_event()
        if ev.metrics is None:
            raise EventError("not_dispatched", "The event has not run yet.")
        s = accounts.reconcile(ev.settlement) if ev.settlement else None
        started = sum(j["steps"][-1]["phase"] == "event" for j in ev.journeys.values())
        return lessons.lessons(
            ev.metrics,
            [j["state"] for j in ev.journeys.values()],
            started,
            ev.plan.summary["requested_kwh"],
            len(ev.need.by_dt) > 1 and "transformer load" in ev.need.drivers,
            self.network_view(),
            len(ev.grid["held_back"]) if ev.grid else 0,
            s,
        )

    def _precheck(self, d: Any) -> dict[str, Any]:
        """The numbers behind the safety check at planning, and whether the second check could well say no at the start."""
        r = self._by_id(d.household_id)
        if d.status != "selected" or d.slot is None or r is None:
            return {}
        p = lifecycle.project(r, d.slot, self.setting.cfg.safety)
        return {"precheck": p.view() if p else None, "close_to_reserve": lifecycle.close_to_reserve(p)}

    def messages_view(self) -> dict[str, Any]:
        ev = self._need_event()
        return {
            "messages": as_dicts(ev.messages + ev.closing),
            "sent_for_real": 0,
            "replies": ev.replies,
            "evidence": Evidence.SIMULATED.value,
            "note": "No message has left this computer. No phone number is stored. Hindi and Marathi drafts have not been checked by a native speaker.",
        }

    def results_view(self) -> dict[str, Any]:
        ev = self._need_event()
        if ev.result is None or ev.base is None or ev.metrics is None:
            raise EventError("not_dispatched", "The event has not run yet.")
        w = self.setting.world
        supply = w.supply(w.hist + self.setting.today, False)
        k = ev.metrics["worst_transformer"] - 1
        return {
            "times": [clock(b) for b in range(96)],
            "without": ev.base.total_load.tolist(),
            "with": ev.result.total_load.tolist(),
            "supply": supply.tolist(),
            "worst_transformer": {
                "number": k + 1,
                "without": ev.base.dt_load[k].tolist(),
                "with": ev.result.dt_load[k].tolist(),
                "rating_kw": self.setting.cfg.scenario.rating_kw,
            },
            "still_short": _still_short(np.maximum(ev.result.total_load[68:] - supply[68:], 0.0), 68),
            "refill_adds": self._refill_adds(ev, supply),
            "delivered_kw": (ev.result.event_ac.sum(axis=0) * 4).tolist(),
            "requested_kw": ev.plan.requested_kw.tolist(),
            "expected_kw": ev.plan.expected_kw.tolist(),
            "extra_recharge_kw": ((ev.result.recharge_ac - ev.base.recharge_ac).sum(axis=0) * 4).tolist(),
            "metrics": ev.metrics,
            "outcomes": [
                {
                    "id": o.household_id,
                    "transformer": o.slot.transformer + 1,
                    "status": o.status,
                    "detail": o.detail,
                    "start": clock(o.slot.start_block),
                    "planned_end": clock(o.slot.end_block),
                    "end": clock(o.end_block) if o.end_block is not None else None,
                    "planned_kwh": o.slot.planned_kwh,
                    "delivered_kwh": o.delivered_kwh,
                    "soc_start": o.soc_start,
                    "soc_end": o.soc_end,
                    "reserve": o.floor_soc,
                    "breach": o.reserve_breach,
                    **ev.journeys[o.household_id],
                }
                for o in ev.result.outcomes
            ],
            "window": [clock(x) for x in ev.plan.window],
            "window_blocks": list(ev.plan.window),
            "evidence": Evidence.SIMULATED.value,
            "fairness": self._fairness(ev),
        }

    def _refill_adds(self, ev: Event, supply: np.ndarray) -> dict[str, Any] | None:
        """Shortage that the refill itself adds after the event, if any."""
        assert ev.result is not None and ev.base is not None
        z = ev.plan.window[1]
        more = np.maximum(ev.result.total_load - supply, 0.0) - np.maximum(ev.base.total_load - supply, 0.0)
        extra = np.maximum(more[z:], 0.0)
        if float(extra.sum()) / 4 < 0.01:
            return None
        at = z + int(np.argmax(extra))
        return {
            "kwh": float(extra.sum()) / 4,
            "time": clock(at),
            "short_kw_without": float(max(0.0, ev.base.total_load[at] - supply[at])),
            "short_kw_with": float(max(0.0, ev.result.total_load[at] - supply[at])),
        }

    def _fairness(self, ev: Event) -> dict[str, Any]:
        assert ev.result is not None
        ever = self.setting.eligible_ever | np.array(
            [d.status in ("selected", "standby", "refused") for d in ev.plan.decisions]
        )
        days = [list(x) for x in self.state.event_days]
        for o in ev.result.outcomes:
            if o.soc_start is not None:
                days[o.home].append(self.setting.today)
        return fairness(days, ever)

    def network_view(self) -> dict[str, Any]:
        with self.lock:
            ev = self._need_event()
            if ev.result is None or ev.base is None:
                raise EventError("not_dispatched", "The event has not run yet.")
            if ev.network is None:
                ev.network = self._network(ev, ev.base, ev.result)
            return ev.network

    def _network(self, ev: Event, base: DayResult, res: DayResult) -> dict[str, Any]:
        w, window = self.setting.world, ev.plan.window
        g = self._grid
        if g is None:
            return network_check(w, base, res, window)
        low = grid.outcome_view(g, base, res, moments(base, res, window))
        change = grid.transformer_change(w, base, res)
        if low is None:
            before, after = (float(x.total_load[grid.EVENING].max()) for x in (base, res))
            low = network_check(w, base, res, window) | {
                "phases": [],
                "busiest_phase": None,
                "summary": grid.explain_transformers(before, after, change),
            }
        return low | {
            "transformers": change,
            "phases_checked": g.phases_known,
            "missing": g.problems,
            "evidence": "SIMULATED on an ASSUMED network",
            "note": "Shows the direction and size of the effect inside this model only.",
        }

    def settlement_view(self) -> dict[str, Any]:
        ev = self._need_event()
        if ev.settlement is None:
            raise EventError("not_settled", "The settlement has not been calculated yet.")
        return {**accounts.published(ev.settlement), "price_key": ev.price_book, "event_id": ev.id}

    def economics_view(self, events_per_year: int = 40, capacity: float | None = None) -> dict[str, Any]:
        """Programme economics from season averages, whatever this evening's event did: one evening can be lucky."""
        return {
            **programme(events_per_year=events_per_year, capacity_inr_per_kw_year=capacity),
            "basis": "What a home gives is averaged over the 40 neighbourhoods and 28 days of the final simulated test, not taken from this event. "
            "That test ran before the grid check was added. The check asks fewer homes, so the payment needed is probably higher than shown",
        }

    def report(self) -> dict[str, Any]:
        """The full event report. Everything needed to repeat it: scenario, seed, configuration hash, engine version."""
        ev = self._need_event()
        body: dict[str, Any] = {
            "title": "UrjaSetu event report",
            "label": SIM_LABEL,
            "scenario": self.scenario,
            "seed": self.seed,
            "engine": VPP_VERSION,
            "product": PRODUCT_VERSION if self._grid else VPP_VERSION,
            "safety": SAFETY_VERSION,
            "grid_check": grid.GRID_VERSION if self._grid else None,
            "config_hash": self.setting.cfg.config_hash(),
            "date": self.setting.world.date_of(self.setting.today).isoformat(),
            "event": self.event_view()["event"],
            "results": ev.metrics,
            "homes": ev.journeys,
            "network": self.network_view() if ev.result is not None else None,
            "settlement": accounts.published(ev.settlement) if ev.settlement else None,
            "interfaces": interface_register(),
            "audit": self.audit.export(),
        }
        body["content_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
        return body


def _still_short(left: np.ndarray, first: int = 0) -> dict[str, Any]:
    """What is missing, from its kW by quarter hour: energy, highest power and when. All zero when nothing is missing."""
    top = int(np.argmax(left))
    return {
        "kwh": float(left.sum()) / 4,
        "peak_kw": float(left[top]),
        "peak_time": clock(first + top) if left[top] > 0 else None,
    }


def _field(name: str, value: Any, unit: str, evidence: Evidence) -> dict[str, Any]:
    return {
        "name": name,
        "value": value,
        "unit": unit,
        "evidence": evidence.value if value is not None else Evidence.UNAVAILABLE.value,
    }


def _decision(d: Any) -> dict[str, Any]:
    s = d.slot
    return {
        "id": d.household_id,
        "transformer": d.transformer + 1,
        "status": d.status,
        "codes": d.codes,
        "reason": d.reason,
        "feasible_kw": d.feasible_kw,
        "feasible_kwh": d.feasible_kwh,
        "minutes": d.minutes,
        "power_binding": d.power_binding,
        "energy_binding": d.energy_binding,
        "score": d.score,
        "score_parts": d.score_parts,
        "slot": None
        if s is None
        else {
            "start": clock(s.start_block),
            "end": clock(s.end_block),
            "start_block": s.start_block,
            "blocks": s.blocks,
            "planned_kwh": s.planned_kwh,
            "planned_kw": sum(s.planned_kw) / len(s.planned_kw),
        },
    }


@lru_cache(maxsize=1)
def scale_table(seed: int = DEFAULT_SEED) -> list[dict[str, Any]]:
    """The three sizes, each planned, checked and run as the site does it, with timings. Says nothing about a real grid."""
    out = []
    for key, sc in SCENARIOS.items():
        t0 = time.perf_counter()
        cfg = RunConfig(scenario=sc, seed=seed)
        world = make_world(cfg)
        t1 = time.perf_counter()
        fit(world)
        t2 = time.perf_counter()
        d = Demo(key, seed)
        need = d.need()
        row: dict[str, Any] = {
            "key": key,
            "title": sc.title,
            "homes": sc.n_homes,
            "transformers": sc.n_transformers,
            "kva": sc.transformer_kva,
            "world_s": t1 - t0,
            "forecast_s": t2 - t1,
            "needed": need.window is not None,
        }
        if need.window is not None:
            t3 = time.perf_counter()
            ev = d.create()
            row |= {"grid": ev.grid["status"], "phases_checked": ev.grid["phases_checked"]} if ev.grid else {}
            if ev.plan.slots:
                d.notify()
                d.dispatch()
            row["plan_and_run_s"] = time.perf_counter() - t3
        if d.event is not None and d.event.metrics is not None and d.event.result is not None:
            plan, m, res = d.event.plan, d.event.metrics, d.event.result
            row |= {
                "held_back": plan.summary["held_back"],
                "window": [clock(x) for x in plan.window],
                "enrolled": plan.candidates,
                "eligible": plan.eligible,
                "asked": len(plan.slots),
                "took_part": sum(o.soc_start is not None for o in res.outcomes),
                "requested_kwh": plan.summary["requested_kwh"],
                "feasible_kwh": plan.summary["feasible_kwh"],
                "delivered_kwh": m["delivered_kwh"],
                "delivered_share": m["delivered_kwh"] / plan.summary["requested_kwh"],
                "peak_kw_without": m["peak_kw_without"],
                "peak_kw_with": m["peak_kw_with"],
                "peak_cut_share": 1 - m["peak_kw_with"] / m["peak_kw_without"],
                "gap_kwh_without": m["gap_kwh_without"],
                "gap_kwh_with": m["gap_kwh_with"],
                "gap_minutes_without": m["gap_minutes_without"],
                "gap_minutes_with": m["gap_minutes_with"],
                "overload_minutes_without": m["overload_minutes_without"],
                "overload_minutes_with": m["overload_minutes_with"],
                "rebound_kw_max": m["rebound_kw_max"],
                "new_peak_created": m["new_peak_created"],
                "reserve_breaches": m["reserve_breaches"],
                "loss_kwh": m["loss_kwh"],
            }
        out.append(row)
    return out


@lru_cache(maxsize=4)
def showcase(seed: int = DEFAULT_SEED) -> dict[str, Any]:
    """The front page's evening: the demonstration run from start to finish in a private session, 40 homes. SIMULATED."""
    d = Demo("n40", seed)
    d.create()
    d.notify()
    d.dispatch()
    ev = d.event
    assert ev is not None and ev.result is not None and ev.base is not None
    r = d.results_view()
    ended = {o.household_id: o for o in ev.result.outcomes}
    extra = ev.result.recharge_ac - ev.base.recharge_ac
    homes = []
    for i, h in enumerate(d.overview()["homes_map"]):
        o = ended.get(h["id"])
        ran = o is not None and o.soc_start is not None
        blocks = np.flatnonzero(extra[i] > 0.01).tolist() if ran else []
        homes.append(
            {
                "id": h["id"],
                "kind": h["kind"],
                "reply": ev.replies.get(h["id"]),
                "on_battery": [o.slot.start_block, o.end_block] if ran and o is not None else None,
                "recharging": [blocks[0], blocks[-1] + 1] if blocks else None,
            }
        )
    return {
        "seed": seed,
        "asked": len(ev.replies),
        "first_block": 64,
        "times": r["times"],
        "without": r["without"],
        "with": r["with"],
        "supply": r["supply"],
        "delivered_kw": r["delivered_kw"],
        "rating_kw": r["worst_transformer"]["rating_kw"],
        "window_blocks": r["window_blocks"],
        "homes": homes,
        "metrics": r["metrics"],
        "all_said_yes": all(x == "accepted" for x in ev.replies.values()),
        "chance_all_say_yes": _chance_all_say_yes(d, ev),
        "evidence": Evidence.SIMULATED.value,
    }


def _chance_all_say_yes(d: Demo, ev: Event) -> float:
    """How often every asked home would agree, by the reply rates this simulation assumes."""
    f, accept = d.setting.world.fleet, d.setting.cfg.response.accept
    routes = [f.route[f.household_id.index(h)] for h in ev.replies]
    return float(np.prod([accept[r.value] for r in routes if r is not None]))


class Sessions:
    """A few independent demos, so two browser windows or tests do not disturb each other. In memory only."""

    def __init__(self, limit: int = 12) -> None:
        self.limit, self.lock = limit, threading.Lock()
        self.items: OrderedDict[str, Demo] = OrderedDict()

    def get(self, key: str) -> Demo:
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
        demo = Demo()
        return self._put(key, demo)

    def _put(self, key: str, demo: Demo) -> Demo:
        with self.lock:
            self.items[key] = demo
            self.items.move_to_end(key)
            while len(self.items) > self.limit:
                self.items.popitem(last=False)
            return demo

    def start(self, key: str, scenario: str, seed: int) -> Demo:
        return self._put(key, Demo(scenario, seed))
