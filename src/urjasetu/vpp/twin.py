"""ACT: the simulated neighbourhood. Batteries, transformers, supply gap, power cuts and recharge, block by block.

What an event does, and the only thing it does: for the length of its slot, a home's backed-up circuit runs from its own
battery. Import falls by that load. When the slot ends the inverter recharges, and import rises. There is no path from a
battery to the street: a home's import is never below the load that is not backed up, and a test asserts it.

A day is simulated once with the event and once without, from the same starting state and the same random draws.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace

import numpy as np

from .battery import floor_soc
from .config import BLOCK_HOURS, BLOCKS_PER_DAY, CHEMISTRY, Chemistry, Route
from .contracts import Slot
from .safety import check_slot
from .telemetry import charge_error, snapshot
from .world import World

Array = np.ndarray
NEVER = 10**9


@dataclass
class FleetState:
    """What carries over from one day to the next."""

    energy: Array  # kWh in the battery, DC
    event_days: list[list[int]]
    opted_out: Array
    last_outage_end: Array  # absolute block, -1 when none
    dc_today: Array

    @classmethod
    def fresh(cls, world: World) -> FleetState:
        n = world.fleet.n
        return cls(
            world.fleet.usable_kwh.copy(), [[] for _ in range(n)], np.zeros(n, bool), np.full(n, -1), np.zeros(n)
        )

    def copy(self) -> FleetState:
        return FleetState(
            self.energy.copy(),
            [list(x) for x in self.event_days],
            self.opted_out.copy(),
            self.last_outage_end.copy(),
            self.dc_today.copy(),
        )


@dataclass
class Outcome:
    """What happened to one planned slot."""

    household_id: str
    home: int
    slot: Slot
    reply: str  # accepted, declined, no_answer
    status: str = (
        "planned"  # completed, ended_early, refused_at_start, declined, no_answer, device_failed, stopped, power_cut
    )
    detail: str = ""
    delivered_kwh: float = 0.0  # AC served from the battery during the slot with mains available
    overrun_kwh: float = 0.0  # AC served after the slot because the home reconnected late
    discharge_dc_kwh: float = 0.0
    soc_start: float | None = None
    soc_end: float | None = None
    end_block: int | None = None
    max_load_kw: float = 0.0  # highest true quarter-hour load on the battery during the event
    over_rate: bool = False  # the true load passed the battery's discharge limit
    over_depth: bool = False  # the event, with any late return, drew the battery deeper than the limit for one event
    reserve_breach: bool = False
    floor_soc: float | None = None


@dataclass
class DayResult:
    day: int
    dt_load: Array  # (K, 96) kW drawn from each transformer
    dt_out: Array  # (K, 96) bool, no supply
    home_import: Array  # (H, 96) kW
    soc: Array  # (H, 96) end of block
    event_ac: Array  # (H, 96) kWh served from the battery because of an event
    recharge_ac: Array  # (H, 96) kWh drawn to recharge
    battery_dc: Array  # (H,) kWh taken out of batteries in the day, any reason
    essential_unserved_h: Array  # (H,) hours with essential load unserved
    backup_short: Array  # (H, 96) bool, no supply and the battery could not carry the whole block
    unserved_kwh: Array  # (H,) kWh not served
    shed: Array  # (K, 96) bool, cut by the operator because supply was short
    outcomes: list[Outcome] = field(default_factory=list)
    log: list[tuple[int, str, str]] = field(default_factory=list)

    @property
    def total_load(self) -> Array:
        return self.dt_load.sum(axis=0)


def _drain(ac_kw: Array, nominal: Array, eta: Array, k: Array) -> Array:
    """Vector form of the discharge loss: battery kWh per kWh served."""
    side = ac_kw / np.maximum(eta, 1e-9)
    rate = np.where(nominal > 0, side / np.maximum(nominal / 10.0, 1e-9), 0.0)
    return np.maximum(1.0, np.power(np.maximum(rate, 1e-12), k - 1.0)) / np.maximum(eta, 1e-9)


def reply_of(world: World, day: int, i: int) -> str:
    """The simulated household's answer. Drawn once per day, so asking twice gives the same answer."""
    route = world.fleet.route[i]
    if route is None:
        return "no_answer"
    r = world.cfg.response
    x = world.u["reply"][day, i]
    if x < r.accept[route.value]:
        return "accepted"
    return "declined" if x < r.accept[route.value] + r.decline[route.value] else "no_answer"


def _late_blocks(world: World, day: int, i: int) -> int:
    """How late a home that switches back by hand does so. Plugs and maker firmware end on their own timer."""
    if world.fleet.route[i] != Route.HOUSEHOLD:
        return 0
    x, r = world.u["forget"][day, i], world.cfg.response
    return r.forget_long_blocks if x < r.forget_long else r.forget_blocks if x < r.forget_reconnect else 0


def run_day(
    world: World,
    state: FleetState,
    day: int,
    slots: list[Slot],
    *,
    manage_recharge: bool = False,
    recharge_ok: Array | None = None,
    estop_block: int | None = None,
    shedding: bool = False,
    replies: dict[str, str] | None = None,
    on_block: Callable[[int], None] | None = None,
    stop_before: int = BLOCKS_PER_DAY,
) -> tuple[DayResult, FleetState]:
    """Simulate one day. ``slots`` were approved at planning time; each is checked again on fresh readings as it starts.

    recharge_ok: (K, 96) bool, blocks in which managed homes may recharge (from the forecast, not from the outcome).
    stop_before: simulate only the blocks before this one, to know the state of the batteries at that time.
    """
    cfg, f = world.cfg, world.fleet
    pol, sc = cfg.safety, cfg.scenario
    K, H = sc.n_transformers, f.n
    st = state.copy()
    st.dc_today[:] = 0.0
    inv = f.has_inverter
    usable = f.usable_kwh
    emin = f.cutoff * usable
    maker = np.array([r == Route.MAKER for r in f.route])
    remote = np.array([r in (Route.MAKER, Route.PLUG) for r in f.route])
    supply = world.supply(world.hist + day, forecast=False)
    street = world.dt_demand[world.hist + day] - world.total[day].reshape(K, -1, BLOCKS_PER_DAY).sum(axis=1)
    index = {h: i for i, h in enumerate(f.household_id)}
    outcomes = [
        Outcome(
            s.household_id,
            index[s.household_id],
            s,
            (replies or {}).get(s.household_id) or reply_of(world, day, index[s.household_id]),
        )
        for s in slots
    ]
    starting: dict[int, list[Outcome]] = {}
    for o in outcomes:
        starting.setdefault(o.slot.start_block, []).append(o)
    res = DayResult(
        day=day,
        dt_load=np.zeros((K, 96)),
        dt_out=np.zeros((K, 96), bool),
        home_import=np.zeros((H, 96)),
        soc=np.zeros((H, 96)),
        event_ac=np.zeros((H, 96)),
        recharge_ac=np.zeros((H, 96)),
        battery_dc=np.zeros(H),
        essential_unserved_h=np.zeros(H),
        backup_short=np.zeros((H, 96), bool),
        unserved_kwh=np.zeros(H),
        shed=np.zeros((K, 96), bool),
        outcomes=outcomes,
    )
    active = np.zeros(H, bool)
    until = np.zeros(H, int)
    late_until = np.zeros(H, int)  # late reconnection by phone homes
    late_of: dict[int, Outcome] = {}
    floor = np.full(H, pol.min_floor_soc)
    ended = np.full(H, NEVER)  # block in which today's slot ended
    current: dict[int, Outcome] = {}
    ran: set[int] = set()
    shed_ptr, shed_left = day % K, np.zeros(K, int)
    stopped = False
    asked: set[int] = set()  # hand-switched homes asked to switch back by the emergency stop

    def finish(i: int, block: int, status: str, detail: str) -> None:
        o = current.pop(i)
        o.status, o.detail, o.end_block = status, detail, block
        o.soc_end = float(st.energy[i] / usable[i])
        active[i] = False
        ended[i] = block

    for b in range(stop_before):
        t = day * 96 + b
        if on_block:
            on_block(b)
        if estop_block is not None and b >= estop_block and not stopped:
            stopped = True
            at_once = [i for i in current if remote[i]]
            for i in at_once:
                finish(i, b, "stopped", "Emergency stop ended it")
            # Nobody can end these from outside. The household is asked to switch back and needs a quarter hour at best.
            asked = set(current)
            for i in asked:
                until[i] = min(until[i], b + 1)
            text = f"{len(at_once)} homes returned to normal supply at once; {len(asked)} asked to switch back by hand; no further starts"
            res.log.append((b, "emergency_stop", text))
        # a slot ends on time, by an early exit, or when a monitored battery reads its floor
        for i in list(current):
            o = current[i]
            seen = st.energy[i] / usable[i] + charge_error(world, i, world.z["soc_start"][day, i])
            if b >= until[i]:
                if i in asked:
                    finish(i, b, "stopped", "Asked to switch back by hand after the emergency stop")
                else:
                    finish(i, b, "completed", "Ended on time")
                late = _late_blocks(world, day, i)
                if late:
                    late_until[i] = b + late
                    late_of[i] = o
                    o.detail = f"Switched back about {late * 15} minutes late"
            elif world.u["exit"][day, i, b] < cfg.response.early_exit_per_block:
                finish(i, b, "ended_early", "Household ended it early")
            elif remote[i] and seen <= floor[i]:
                finish(i, b, "ended_early", "Battery reading reached its protected reserve")
        # starts, with a second safety check on fresh readings
        for o in starting.get(b, []):
            i = o.home
            if o.reply != "accepted":
                o.status = o.reply
                o.detail = "Declined the request" if o.reply == "declined" else "Did not answer"
                continue
            if stopped:
                o.status, o.detail = "stopped", "Emergency stop before the start"
                continue
            rec = snapshot(world, st, day, b, at_start=True, homes=[i])[0]
            fresh = replace(
                o.slot, approved_at_block=b, valid_until_block=min(95, b + pol.approval_valid_minutes // 15)
            )
            verdict = check_slot(
                fresh, rec, pol, now_block=b, estop=stopped, already_running=bool(active[i]) or i in ran
            )
            if not verdict.approved:
                o.status, o.detail = "refused_at_start", "; ".join(v.text for v in verdict.violations)
                continue
            if world.u["execute"][day, i] >= cfg.response.execute[f.route[i].value]:  # type: ignore[union-attr]
                o.status, o.detail = "device_failed", "Accepted, but the inverter did not switch to battery"
                continue
            active[i], until[i] = True, o.slot.end_block
            ran.add(i)
            current[i] = o
            assert rec.chemistry is not None  # the check above refuses a home with no known battery
            floor[i] = floor_soc(rec, CHEMISTRY[Chemistry(rec.chemistry)], pol, o.slot.start_block, o.slot.end_block)
            o.floor_soc = float(floor[i])
            o.soc_start = float(st.energy[i] / usable[i])
            o.status = "running"
            st.event_days[i].append(day)

        # power available?
        faulted = world.fault[day, :, b].copy()
        load, back = world.total[day, :, b], world.backed[day, :, b] * inv
        soc = np.where(inv, st.energy / np.maximum(usable, 1e-9), 0.0)
        on_batt = active | (late_until > b)
        want = inv & ~on_batt & (st.energy < usable - 1e-9)
        rate = np.where(soc > 0.80, np.clip((1.0 - soc) / 0.20, 0.12, 1.0), 1.0)
        if manage_recharge and recharge_ok is not None:
            # Only homes that took part today and whose maker's firmware could do it. Two hours at most, never below the
            # protected floor: a battery that waits is a battery that is not ready for a power cut.
            late_enough = b >= ended + cfg.dispatch.recharge_wait_blocks
            managed = maker & (ended < NEVER) & (soc >= floor)
            want &= ~(managed & ~late_enough & ~recharge_ok[f.dt, b])
            rate = np.where(managed & ~late_enough, rate * cfg.dispatch.recharge_ramp, rate)
        room = np.maximum(usable - st.energy, 0.0)
        chg = np.where(want, np.minimum(f.charge_kw * rate, room / np.maximum(f.eta_chg, 1e-9) / BLOCK_HOURS), 0.0)
        draw = np.where(on_batt, load - back, load) + chg
        dark = faulted[f.dt] | world.home_cut[day, :, b]
        by_dt = np.bincount(f.dt, np.where(dark, 0.0, draw), K) + np.where(faulted, 0.0, street[:, b])
        shed = np.zeros(K, bool)
        if shedding:
            shed_left = np.maximum(shed_left - 1, 0)
            shed |= shed_left > 0
            total = float(by_dt[~shed].sum())
            limit = float(supply[b]) * (1.0 + sc.shed_tolerance)
            for j in range(K):
                if total <= limit:
                    break
                k = (shed_ptr + j) % K
                if shed[k] or faulted[k]:
                    continue
                shed[k], shed_left[k] = True, 2  # half an hour at a time, in rotation
                total -= float(by_dt[k])
                shed_ptr = (k + 1) % K
        res.shed[:, b] = shed
        out = faulted | shed
        dark = out[f.dt] | world.home_cut[day, :, b]
        for i in [i for i in current if dark[i]]:
            finish(i, b, "power_cut", "A power cut overtook the event; the home stayed on its battery")
        late_until[dark] = 0
        on_batt = active | (late_until > b)

        # physics
        serving = inv & (on_batt | dark)
        need = back * BLOCK_HOURS
        per = _drain(back, f.nominal_kwh, f.eta_dis, f.peukert)
        dc_need = np.where(serving, need * per, 0.0)
        have = np.maximum(st.energy - emin, 0.0)
        frac = np.where(dc_need > 1e-12, np.minimum(1.0, have / np.maximum(dc_need, 1e-12)), 1.0)
        dc = dc_need * frac
        served = np.where(serving, need * frac, 0.0)
        chg = np.where(dark | on_batt, 0.0, chg)
        st.energy = np.minimum(st.energy - dc + chg * BLOCK_HOURS * f.eta_chg, usable)
        st.dc_today += dc
        imp = np.where(dark, 0.0, np.where(on_batt, load - back, load) + chg)
        # A home whose battery hits cut-off during an event falls back to the mains through its inverter.
        fallback = on_batt & ~dark & (frac < 1.0)
        imp = np.where(fallback, imp + back * (1 - frac), imp)
        res.home_import[:, b] = imp
        res.dt_load[:, b] = np.bincount(f.dt, imp, K) + np.where(out, 0.0, street[:, b])
        res.dt_out[:, b] = out
        res.recharge_ac[:, b] = chg * BLOCK_HOURS
        res.battery_dc += dc
        res.unserved_kwh += np.where(dark, load * BLOCK_HOURS - served, 0.0)
        res.essential_unserved_h += np.where(dark, np.where(inv, 1.0 - frac, 1.0), 0.0) * BLOCK_HOURS
        res.backup_short[:, b] = dark & inv & (frac < 1.0 - 1e-9)
        ev = on_batt & ~dark
        res.event_ac[:, b] = np.where(ev, served, 0.0)
        for i in np.flatnonzero(ev).tolist():
            o2 = current.get(i)
            if o2 is not None:
                o2.delivered_kwh += float(served[i])
                o2.discharge_dc_kwh += float(dc[i])
            else:
                o2 = late_of[i]
                o2.overrun_kwh += float(served[i])
                o2.discharge_dc_kwh += float(dc[i])
            o2.max_load_kw = max(o2.max_load_kw, float(back[i]))
        res.soc[:, b] = np.where(inv, st.energy / np.maximum(usable, 1e-9), 0.0)
        st.last_outage_end = np.where(dark, t + 1, st.last_outage_end)
    for i in list(current):
        finish(i, 95, "completed", "Ended at midnight")
    for o in outcomes:
        if o.soc_start is None or o.floor_soc is None:
            continue
        # The lowest true charge while the event, or its late reconnection, was drawing on the battery.
        blocks = np.flatnonzero(res.event_ac[o.home] > 0)
        low = float(res.soc[o.home, blocks].min()) if len(blocks) else o.soc_start
        o.reserve_breach = low < o.floor_soc - 1e-9
        spec = CHEMISTRY[Chemistry(f.chemistry[o.home])]  # type: ignore[arg-type]
        o.over_rate = o.max_load_kw / spec.eta_discharge > spec.max_discharge_c * float(f.nominal_kwh[o.home]) + 1e-9
        o.over_depth = o.discharge_dc_kwh > spec.max_event_depth * float(usable[o.home]) + 1e-9
    return res, st


def state_at(world: World, state: FleetState, day: int, block: int, shedding: bool = False) -> FleetState:
    """The fleet at a time of day: charge, battery use and power cuts since midnight, before any event starts."""
    return run_day(world, state, day, [], shedding=shedding, stop_before=block)[1]


def baseline_day(world: World, state: FleetState, day: int, shedding: bool = False) -> DayResult:
    """The same day with no event and no managed recharge."""
    return run_day(world, state, day, [], shedding=shedding)[0]
