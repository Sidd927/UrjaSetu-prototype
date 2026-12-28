"""The grid check: would this plan overload a phase or a transformer, or make an overload worse?

An event only takes load off while it runs. Afterwards the batteries refill, and that load lands on the same phase. The
planner sees the neighbourhood's total, so it cannot see that. This check runs after the planner and before approval:

    A home is held back when its refill would push its phase, or its transformer, over the rating in any quarter hour of
    the evening, or add to an overload that is already there.

It uses the high end of the forecast and assumes that every asked home takes part. It does not count on another home's
reduction to make room. Changes below half a percent of the rating are treated as nothing: the model cannot resolve them.

Which phase a home is on is ASSUMED: homes rotate through the three phases, as in the low-voltage network model. That
model exists for one transformer only. At larger sizes no phase is known, so only the transformer totals are checked and
the result says that the phases were not. A home whose phase is missing has to fit on every phase.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

import numpy as np
from pandapower.auxiliary import LoadflowNotConverged
from pandapower.pf.runpp_3ph import runpp_3ph

from urjasetu.feeder_twin import DECLARED_V, LOW_VOLTAGE_LIMIT_V, LV_KV, PHASE_BASE_V, FeederDesign, build_network

from ..contracts import Slot
from ..network import KVA_LOSSES
from ..notifications import clock
from ..twin import DayResult
from ..world import World

GRID_VERSION = "vpp-grid-1"
PHASES = "ABC"
FIRST = 68  # 17:00. The evening is 17:00 to midnight
EVENING = slice(FIRST, 96)
LIMIT = 100.0  # percent of the rating
SMALLEST = 0.5  # percentage points; a smaller change is not resolved
NEAR = 90.0  # shown as close to the limit
WAIT_BELOW = 95.0  # refill that can wait does so until every phase is under this, high forecast
Array = np.ndarray


@dataclass(frozen=True)
class PhaseMap:
    """The phase of each home in fleet order: 0, 1, 2, or None when nobody knows."""

    phase: tuple[int | None, ...]
    source: str

    def missing(self) -> int:
        return sum(p is None for p in self.phase)


def _design(world: World) -> FeederDesign:
    sc = world.cfg.scenario
    fixed, copper = KVA_LOSSES[sc.transformer_kva]
    return FeederDesign("vpp-40", sc.transformer_kva, copper, fixed, 25.0, 0.65, 0.33, 1.0)


def assumed_map(world: World) -> PhaseMap | None:
    """The rotation of the low-voltage model. None where no such model exists: nothing is invented for larger sizes."""
    if world.cfg.scenario.n_transformers != 1:
        return None
    net = build_network(_design(world), world.fleet.n)
    return PhaseMap(tuple(int(x) for x in net.urjasetu_phase), "ASSUMED: homes rotate through the three phases")


@dataclass
class Flow:
    """Three-phase power flow, one column per quarter hour. NaN where it did not converge."""

    loading: Array  # (3, T) low-voltage winding current, percent of its rating
    lowest_v: Array
    homes_low: Array
    losses_kw: Array


def power_flow(world: World, load_kw: Array, phase: Sequence[int]) -> Flow:
    """``load_kw``: homes x quarter hours. Uses the power factor that also turns the kVA rating into kW."""
    sc = world.cfg.scenario
    net = build_network(_design(world), world.fleet.n)
    ph = np.asarray(phase)
    tan = math.tan(math.acos(sc.power_factor))
    rated_ka = sc.transformer_kva / 1000 / (math.sqrt(3) * LV_KV)
    T = load_kw.shape[1]
    out = Flow(np.full((3, T), np.nan), np.full(T, np.nan), np.full(T, np.nan), np.full(T, np.nan))
    for t in range(T):
        for k, name in enumerate("abc"):
            p = np.where(ph == k, load_kw[:, t], 0.0) / 1000
            net.asymmetric_load[f"p_{name}_mw"], net.asymmetric_load[f"q_{name}_mvar"] = p, p * tan
        try:
            runpp_3ph(net)
        except LoadflowNotConverged:
            continue
        r = net.res_trafo_3ph.iloc[0]
        vm = net.res_bus_3ph.loc[net.urjasetu_home_bus, [f"vm_{c}_pu" for c in "abc"]].to_numpy()
        volts = vm[np.arange(len(ph)), ph] * PHASE_BASE_V
        out.loading[:, t] = [100.0 * float(r[f"i_{c}_lv_ka"]) / rated_ka for c in "abc"]
        out.lowest_v[t], out.homes_low[t] = volts.min(), (volts < LOW_VOLTAGE_LIMIT_V).sum()
        drawn = sum(float(net.res_ext_grid_3ph[f"p_{c}_mw"].sum()) for c in "abc") * 1000
        out.losses_kw[t] = drawn - float(load_kw[:, t].sum())
    return out


@dataclass(frozen=True)
class Added:
    """What one home's refill would do to one part of the network."""

    where: str  # "phase" or "transformer"
    phase: int | None
    block: int
    before: float  # percent of rating
    after: float


@dataclass
class GridForecast:
    """The evening ahead, by transformer and, where known, by phase. Built once per evening from what an operator has:
    the transformer forecasts, fourteen days of household meter readings, and the phase map."""

    world: World
    fc: Mapping[str, Any]
    imports: Array  # (days, homes, 96) kW
    seen: Array  # (days, K, 96) kW, the transformer meters over the same days
    phases: PhaseMap | None
    kva: float | None
    rule: str = "p90"  # the forecast a home has to fit under

    @cached_property
    def rating_kw(self) -> float | None:
        if self.kva is None or not math.isfinite(self.kva) or self.kva <= 0:
            return None
        return self.kva * self.world.cfg.scenario.power_factor

    @cached_property
    def problems(self) -> list[str]:
        """What is missing. An empty list means that every check could be made."""
        out = []
        if self.rating_kw is None:
            out.append("The transformer's rating is missing or impossible, so nothing can be shown to fit")
        if self.phases is None:
            out.append("Nobody knows which phase each home is on at this size, so the phases could not be checked")
        elif len(self.phases.phase) != self.world.fleet.n:
            out.append("The phase list does not match the homes, so the phases could not be checked")
        elif self.phases.missing():
            n = self.phases.missing()
            out.append(
                f"The phase of {n} home{'' if n == 1 else 's'} is not recorded, so that load is counted on every phase"
            )
        return out

    @property
    def phases_known(self) -> bool:
        return (
            self.phases is not None
            and len(self.phases.phase) == self.world.fleet.n
            and self.rating_kw is not None
            and self.world.cfg.scenario.n_transformers == 1
        )

    def home_kw(self, quantile: str) -> Array:
        """(H, 28) kW: the transformer forecast, shared out by each home's part in the last fourteen days."""
        mean = self.imports.mean(axis=0)[:, EVENING].astype(float)
        rest = np.maximum(self.seen.mean(axis=0)[0, EVENING] - mean.sum(axis=0), 0.0)  # street lights and shops
        part = mean + rest / len(mean)
        return np.asarray(part / part.sum(axis=0) * self.fc[f"dt_{quantile}"][0, EVENING])

    def _by_phase(self, load: Array) -> Array:
        """(3, 28) kW. Load whose phase is unknown is counted on all three, because it could be on any."""
        assert self.phases is not None
        ph = self.phases.phase
        return np.array([load[[i for i, p in enumerate(ph) if p in (k, None)]].sum(axis=0) for k in range(3)])

    @cached_property
    def phase_cap_kw(self) -> float:
        assert self.rating_kw is not None
        return self.rating_kw / 3.0

    @cached_property
    def uplift(self) -> Array:
        """(3, 28) power-flow loading over plain addition. Losses and voltage drop add several percent, more at high load."""
        load = self.home_kw("p90")
        plain = 100.0 * self._by_phase(load) / self.phase_cap_kw
        assert self.phases is not None
        if self.phases.missing():
            return np.full_like(plain, 1.05)
        flow = power_flow(self.world, load, [int(p or 0) for p in self.phases.phase]).loading
        with np.errstate(invalid="ignore"):
            return np.where(np.isfinite(flow), flow / np.maximum(plain, 1e-9), 1.05)

    def phase_loading(self, quantile: str) -> Array:
        """(3, 28) percent of each phase's rating without an event."""
        return np.asarray(100.0 * self._by_phase(self.home_kw(quantile)) / self.phase_cap_kw * self.uplift)

    @cached_property
    def phase_high(self) -> Array:
        return self.phase_loading(self.rule)

    @cached_property
    def phase_mid(self) -> Array:
        return self.phase_loading("p50")

    @cached_property
    def dt_high(self) -> Array:
        """(K, 28) percent of the transformer rating, three phases together."""
        assert self.rating_kw is not None
        return np.asarray(100.0 * self.fc[f"dt_{self.rule}"][:, EVENING] / self.rating_kw)

    def refill_may_run(self, ok: Array) -> Array:
        """(K, 96) blocks in which refill that can wait may run: the planner's own rule, and room on every phase."""
        if not self.phases_known:
            return ok
        out = ok.copy()
        out[0, EVENING] &= self.phase_high.max(axis=0) <= WAIT_BELOW
        return out

    def _phases_of(self, home: int) -> list[int]:
        assert self.phases is not None
        p = self.phases.phase[home]
        return [0, 1, 2] if p is None else [p]

    def points(self, kw: Array, phase: int) -> Array:
        """(28,) percentage points that ``kw`` (28,) adds to one phase."""
        return np.asarray(100.0 * kw / self.phase_cap_kw * self.uplift[phase])


@dataclass
class GridCheck:
    kept: list[Slot] = field(default_factory=list)
    held: list[tuple[Slot, Added]] = field(default_factory=list)
    waits_for_maker: list[str] = field(default_factory=list)  # pass only because the inverter can hold its refill


def _worst(before: Array, added: Array) -> int | None:
    """The quarter hour where the added load does most harm, or None when it does none that counts."""
    bad = (before + added > LIMIT) & (added > SMALLEST)
    return None if not bad.any() else int(np.argmax(np.where(bad, added, -1.0)))


def check(
    slots: Sequence[Slot], g: GridForecast, index: Mapping[str, int], refill: Callable[[Slot, bool], Array]
) -> GridCheck:
    """Test each planned home in the planner's order. ``refill(slot, may_wait)`` gives (96,) kW of extra charging."""
    out = GridCheck()
    if g.rating_kw is None:
        unknown = Added("rating", None, FIRST, math.nan, math.nan)
        out.held = [(s, unknown) for s in slots]
        return out
    K = g.world.cfg.scenario.n_transformers
    dt_sum, ph_sum = np.zeros((K, 28)), np.zeros((3, 28))

    def problem(s: Slot, kw: Array) -> Added | None:
        if g.phases_known:
            for p in g._phases_of(index[s.household_id]):
                add = ph_sum[p] + g.points(kw, p)
                t = _worst(g.phase_high[p], add)
                if t is not None:
                    before = float(g.phase_high[p, t])
                    return Added("phase", p, FIRST + t, before, before + float(add[t]))
        assert g.rating_kw is not None
        add = dt_sum[s.transformer] + 100.0 * kw / g.rating_kw
        t = _worst(g.dt_high[s.transformer], add)
        if t is None:
            return None
        before = float(g.dt_high[s.transformer, t])
        return Added("transformer", None, FIRST + t, before, before + float(add[t]))

    for s in slots:
        kw = np.maximum(refill(s, True)[EVENING], 0.0)
        why = problem(s, kw)
        if why is not None:
            out.held.append((s, why))
            continue
        if problem(s, np.maximum(refill(s, False)[EVENING], 0.0)) is not None:
            out.waits_for_maker.append(s.household_id)
        if g.phases_known:
            for p in g._phases_of(index[s.household_id]):
                ph_sum[p] += g.points(kw, p)
        dt_sum[s.transformer] += 100.0 * kw / g.rating_kw
        out.kept.append(s)
    return out


def sentence(a: Added, transformer: int) -> str:
    """Why a home was held back, in words that fit on one line."""
    if a.where == "rating":
        return "Held back by the grid check: the transformer's rating is not known"
    place = f"phase {PHASES[a.phase]}" if a.phase is not None else f"transformer {transformer + 1}"
    if a.before > LIMIT:
        return (
            f"Held back by the grid check: around {clock(a.block)} {place} could already be at {a.before:.0f}% of its "
            f"rating, and refilling this battery would add to it"
        )
    return (
        f"Held back by the grid check: refilling this battery around {clock(a.block)} could take {place} from "
        f"{a.before:.0f}% to {a.after:.0f}% of its rating"
    )


def _count(x: Array) -> int:
    return int(np.sum(x)) * 15


def _change(before: Array, after: Array) -> dict[str, int]:
    """Minutes, sorted by what the event did to them. 'Over' is above the rating."""
    ok = np.isfinite(before) & np.isfinite(after)
    a, b = np.where(ok, before, 0.0), np.where(ok, after, 0.0)
    d = b - a
    return {
        "over_without": _count(a > LIMIT),
        "over_with": _count(b > LIMIT),
        "new_over": _count((a <= LIMIT) & (b > LIMIT)),
        "relieved": _count((a > LIMIT) & (b <= LIMIT)),
        "worse_while_over": _count((a > LIMIT) & (d > SMALLEST)),
        "better_while_over": _count((a > LIMIT) & (d < -SMALLEST)),
        "not_solved": _count(~ok),
    }


def _level(peak: float) -> str:
    return "over" if peak > LIMIT else "near" if peak >= NEAR else "ok"


def _effect_kw(s: Slot, refill: Callable[[Slot, bool], Array]) -> Array:
    """(28,) kW that one home's part in the event adds to the network: less while it runs, more while it refills."""
    kw = np.maximum(refill(s, True), 0.0)
    kw[s.start_block : s.end_block] -= s.planned_kw
    return np.asarray(kw[EVENING])


def _plan_summary(kept: int, held: Sequence[tuple[Slot, Added]], g: GridForecast) -> str:
    n = kept + len(held)
    if not n:
        return "No home was chosen, so there was nothing to check."
    if g.rating_kw is None:
        return "The transformer's rating is not known, so no home can be shown to fit. All are held back."
    if not held:
        what = "neither a phase nor the transformer" if g.phases_known else "no transformer"
        who = "The one home fits: its" if n == 1 else "Both homes fit: their" if n == 2 else f"All {n} homes fit: their"
        text = f"{who} refill puts {what} over the rating, as long as demand stays inside the forecast's likely range."
    else:
        full = sum(a.before > LIMIT for _, a in held)
        why = (
            "their refill would add load where the grid could already be over its rating"
            if full == len(held)
            else "their refill could put the grid over its rating, or add to an overload"
        )
        text = f"{len(held)} of {n} homes held back: {why}. " + (
            f"{kept} {'stays' if kept == 1 else 'stay'} in the plan." if kept else "Nobody is left in the plan."
        )
    return text if g.phases_known else f"{text} The phases could not be checked."


def _tipped(places: Sequence[tuple[str, int]]) -> str:
    """The check leaves out changes below ``SMALLEST``. Such a change can still cross the line, and then it is said."""
    names = " and ".join(name for name, _ in places)
    least, most = min(m for _, m in places), max(m for _, m in places)
    how_long = f"{most} minutes" if least == most else f"{least} to {most} minutes"
    return (
        f"If demand runs high, the refill still tips {names} over the rating for {how_long}, by less than half a percent. "
        "The check leaves out changes that small, because the model cannot resolve them."
    )


def plan_view(
    g: GridForecast, result: GridCheck, index: Mapping[str, int], refill: Callable[[Slot, bool], Array]
) -> dict[str, Any]:
    """The check as the operator sees it, before approval. Forecast only."""
    sc = g.world.cfg.scenario
    kept, held = result.kept, result.held
    out: dict[str, Any] = {
        "version": GRID_VERSION,
        "status": "refused" if held and not kept else "restricted" if held else "accepted",
        "phases_checked": g.phases_known,
        "missing": g.problems,
        "checked": len(kept) + len(held),
        "kept": len(kept),
        "held_back": [
            {
                "id": s.household_id,
                "transformer": s.transformer + 1,
                "where": a.where,
                "phase": None if a.phase is None else PHASES[a.phase],
                "time": clock(a.block),
                "before": None if math.isnan(a.before) else a.before,
                "after": None if math.isnan(a.after) else a.after,
                "energy_kwh": s.planned_kwh,
                "reason": sentence(a, s.transformer),
            }
            for s, a in held
        ],
        "waits_for_maker": result.waits_for_maker,
        "rating_kw": g.rating_kw,
        "power_factor": sc.power_factor,
        "limit": LIMIT,
        "smallest_change": SMALLEST,
        "evidence": "SIMULATED on an ASSUMED network",
        "phase_source": g.phases.source if g.phases is not None else None,
        "times": [clock(t) for t in range(FIRST, 96)],
        "phases": [],
        "transformers": [],
        "summary": _plan_summary(len(kept), held, g),
    }
    if g.rating_kw is None:
        return out
    effect = {s.household_id: _effect_kw(s, refill) for s in kept}
    K = sc.n_transformers
    dt_change = np.zeros((K, 28))
    for s in kept:
        dt_change[s.transformer] += 100.0 * effect[s.household_id] / g.rating_kw
    mid_dt = 100.0 * np.asarray(g.fc["dt_p50"])[:, EVENING] / g.rating_kw
    out["transformers"] = [
        {
            "transformer": k + 1,
            "peak_without": float(mid_dt[k].max()),
            "peak_with": float((mid_dt[k] + dt_change[k]).max()),
            "peak_high": float(g.dt_high[k].max()),
            **_change(mid_dt[k], mid_dt[k] + dt_change[k]),
        }
        for k in np.argsort(-g.dt_high.max(axis=1), kind="stable").tolist()
    ][:20]
    if not g.phases_known:
        tips = [_change(g.dt_high[k], g.dt_high[k] + dt_change[k])["new_over"] for k in range(K)]
        _say_tipped(out, [(f"transformer {k + 1}", m) for k, m in enumerate(tips) if m])
        return out
    assert g.phases is not None
    H = g.world.fleet.n
    change = np.zeros((3, 28))
    for s in kept:
        for p in g._phases_of(index[s.household_id]):
            change[p] += g.points(effect[s.household_id], p)
    chosen = {s.household_id for s in kept}
    ids = g.world.fleet.household_id
    for p in range(3):
        homes = [i for i in range(H) if g.phases.phase[i] == p]
        mid, high = g.phase_mid[p], g.phase_high[p]
        after = mid + change[p]
        out["phases"].append(
            {
                "phase": PHASES[p],
                "level": _level(float(high.max())),
                "homes": [ids[i] for i in homes],
                "enrolled": int(sum(g.world.fleet.enrolled[i] for i in homes)),
                "chosen": [ids[i] for i in homes if ids[i] in chosen],
                "held_back": [s.household_id for s, _ in held if index[s.household_id] in homes],
                "without": mid.tolist(),
                "high": high.tolist(),
                "with": after.tolist(),
                "peak": float(mid.max()),
                "peak_high": float(high.max()),
                "peak_time": clock(FIRST + int(np.argmax(mid))),
                "forecast": _change(mid, after),
                "high_forecast": _change(high, high + change[p]),
            }
        )
    tips = [ph["high_forecast"]["new_over"] for ph in out["phases"]]
    _say_tipped(out, [(f"phase {PHASES[p]}", m) for p, m in enumerate(tips) if m])
    return out


def _say_tipped(out: dict[str, Any], places: Sequence[tuple[str, int]]) -> None:
    if not places:
        return
    if out["status"] == "accepted":  # "puts no phase over its rating" would not be true
        n = out["kept"]
        out["summary"] = (
            "The one home passes" if n == 1 else "Both homes pass" if n == 2 else f"All {n} homes pass"
        ) + " the grid check."
        if not out["phases_checked"]:
            out["summary"] += " The phases could not be checked."
    out["summary"] += " " + _tipped(places)


def outcome_view(g: GridForecast, base: DayResult, ev: DayResult, moments: Mapping[str, int]) -> dict[str, Any] | None:
    """What the simulated evening really did to each phase, by power flow. None where phases are not modelled."""
    if not g.phases_known or g.phases is None or g.phases.missing():
        return None
    sc = g.world.cfg.scenario
    street = sc.non_residential_kw / sc.homes_per_transformer
    ph = [int(p or 0) for p in g.phases.phase]
    a = power_flow(g.world, base.home_import[:, EVENING] + street, ph)
    b = power_flow(g.world, ev.home_import[:, EVENING] + street, ph)
    top_a, top_b = a.loading.max(axis=0), b.loading.max(axis=0)
    ran = {o.home for o in ev.outcomes if o.soc_start is not None}
    phases = [
        {
            "phase": PHASES[p],
            "homes": int(sum(x == p for x in ph)),
            "took_part": int(sum(ph[i] == p for i in ran)),
            "without": _list(a.loading[p]),
            "with": _list(b.loading[p]),
            "peak_without": float(np.nanmax(a.loading[p])),
            "peak_with": float(np.nanmax(b.loading[p])),
            "level": _level(float(np.nanmax(b.loading[p]))),
            **_change(a.loading[p], b.loading[p]),
        }
        for p in range(3)
    ]
    busiest = _change(top_a, top_b)
    rows = []
    for name, block in moments.items():
        i = block - FIRST
        rows.append(
            {
                "moment": name,
                "time": clock(block),
                "load_kw_without": float(base.total_load[block]),
                "load_kw_with": float(ev.total_load[block]),
                "loading_without": _num(top_a[i]),
                "loading_with": _num(top_b[i]),
                "phase_without": PHASES[int(np.argmax(a.loading[:, i]))],
                "phase_with": PHASES[int(np.argmax(b.loading[:, i]))],
                "lowest_v_without": _num(a.lowest_v[i]),
                "lowest_v_with": _num(b.lowest_v[i]),
                "homes_low_without": _num(a.homes_low[i]),
                "homes_low_with": _num(b.homes_low[i]),
                "losses_kw_without": _num(a.losses_kw[i]),
                "losses_kw_with": _num(b.losses_kw[i]),
            }
        )
    peak_a, peak_b = float(base.total_load[EVENING].max()), float(ev.total_load[EVENING].max())
    return {
        "level": "Low voltage, 40 homes, three-phase unbalanced",
        "solver": "pandapower runpp_3ph",
        "limit_v": LOW_VOLTAGE_LIMIT_V,
        "declared_v": DECLARED_V,
        "assumptions": [
            f"{sc.transformer_kva:.0f} kVA transformer, three lines of homes 25 m apart, 50 mm² conductor",
            "Homes rotate through the three phases. No real street's phases were available",
            f"Power factor {sc.power_factor:.2f}, the same as in the transformer's kW rating",
            "Loading is the current in one phase of the low-voltage winding, as a share of its rating",
        ],
        "rows": rows,
        "phases": phases,
        "busiest_phase": {
            "times": [clock(t) for t in range(FIRST, 96)],
            "without": _list(top_a),
            "with": _list(top_b),
            "minutes_over_without": busiest["over_without"],
            "minutes_over_with": busiest["over_with"],
            **{k: busiest[k] for k in ("new_over", "relieved", "worse_while_over", "not_solved")},
        },
        "summary": explain(peak_a, peak_b, busiest, phases),
    }


def transformer_change(world: World, base: DayResult, ev: DayResult) -> dict[str, Any]:
    """Every transformer against its rating over the evening, all three phases together, with and without the event."""
    rating = world.cfg.scenario.rating_kw
    a, b = 100.0 * base.dt_load[:, EVENING] / rating, 100.0 * ev.dt_load[:, EVENING] / rating
    each = [_change(a[k], b[k]) for k in range(len(a))]
    return {
        "count": len(each),
        "over_without": sum(x["over_without"] > 0 for x in each),
        "over_with": sum(x["over_with"] > 0 for x in each),
        "longer": sum(x["over_with"] > x["over_without"] for x in each),
        "shorter": sum(x["over_with"] < x["over_without"] for x in each),
        "minutes_without": sum(x["over_without"] for x in each),
        "minutes_with": sum(x["over_with"] for x in each),
        "new_over": sum(x["new_over"] for x in each),
        "worse_while_over": sum(x["worse_while_over"] for x in each),
    }


def explain_transformers(peak_without: float, peak_with: float, t: Mapping[str, int]) -> str:
    """The same for a neighbourhood whose phases are not modelled."""
    return (
        f"{_total(peak_without, peak_with)}. {t['over_without']} of {t['count']} transformers passed their rating without the "
        f"event and {t['over_with']} with it: {t['longer']} for longer, {t['shorter']} for less time. The phases are not "
        "modelled at this size, so a phase could be over its rating without showing here."
    )


def _total(peak_without: float, peak_with: float) -> str:
    cut = peak_without - peak_with
    if abs(cut) <= 0.05:
        return "The highest demand did not change"
    return f"The highest demand {'fell' if cut > 0 else 'rose'} by {abs(cut):.1f} kW"


def explain(
    peak_without: float, peak_with: float, busiest: Mapping[str, int], phases: Sequence[Mapping[str, Any]]
) -> str:
    """One plain statement of what happened to the total and to the phases, above all when they disagree."""
    cut = peak_without - peak_with
    total = _total(peak_without, peak_with)
    a, b = busiest["over_without"], busiest["over_with"]
    if a == b == 0:
        phase = "no phase passed its rating, with or without the event"
    elif b > a:
        phase = f"at least one phase was over its rating for longer: {b} minutes instead of {a}"
    elif b < a:
        phase = f"the time with a phase over its rating fell from {a} to {b} minutes"
    else:
        phase = f"the time with a phase over its rating stayed at {a} minutes"
    against = (cut > 0.05 and b > a) or (cut < -0.05 and b < a)
    text = f"{total}, {'but' if against else 'and'} {phase}."
    worse = [p["phase"] for p in phases if p["new_over"] or p["worse_while_over"]]
    if worse:
        many = len(worse) > 1
        text += (
            f" Refilling batteries added load to phase{'s' if many else ''} {_and(worse)} while {'they were' if many else 'it was'} "
            f"at or over {'their' if many else 'its'} rating."
        )
    for p in phases if b >= a > 0 else []:  # one phase can be relieved while another keeps the time as long as before
        if p["over_with"] < p["over_without"]:
            text += f" Phase {p['phase']} itself was over for {p['over_with']} minutes instead of {p['over_without']}."
    return text


def _and(x: Sequence[str]) -> str:
    return x[0] if len(x) == 1 else f"{', '.join(x[:-1])} and {x[-1]}"


def _num(x: float) -> float | None:
    return float(x) if np.isfinite(x) else None


def _list(x: Array) -> list[float | None]:
    return [_num(v) for v in x]
