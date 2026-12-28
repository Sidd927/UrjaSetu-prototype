"""The field rule, budget and physical effect of each action (docs/phase4/01 §6, 02 A6). Identical for every method.

No false benefits:
- A visit changes no load. Only an executed corrective work, after its lead time, changes the simulated currents.
- A proposed augmentation adds no capacity inside the horizon. Its lead time is at least 60 days, so it cannot
  complete within the 30-day cycle; this is asserted.
- Deferred work (budget exhausted) has no effect.
- Planned outages are counted as customer-interruption hours.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from .config import AREA_TYPES, BLOCKS_PER_DAY, PEAK_PERIOD_H, ActionConfig, Costs
from .data import Observations
from .protection import SimOut, TruthRun, simulate
from .world import World, _largest_remainder, rng

CORRECTIVE = ("rebalance", "tie", "link")
MIN_TRANSFER_SHARE = 0.10   # a transfer of less than 10% of a circuit is not worth a work order (02 Part B)


@dataclass
class Decision:
    kind: str                     # rebalance | tie | link | augment | watch
    cost: float = 0.0             # corrective cost (rupees)
    capex: float = 0.0            # proposed augmentation capital (rupees)
    receiver: int = -1
    share: float = 0.0
    circuit: int = -1
    recv_circuit: int = -1
    length_km: float = 0.0
    note: str = ""


def decision_cost(kind: str, length_km: float, costs: Costs) -> float:
    """Corrective cost of a work order under a cost table (02 A6). Augmentation and watch cost nothing here."""
    if kind == "rebalance":
        return costs.rebalance
    if kind == "tie":
        return costs.tie_transfer
    if kind == "link":
        return costs.link_fixed + costs.link_per_km * length_km
    return 0.0


def receiver_estimate(world: World, obs: Observations, j: int) -> tuple[np.ndarray, np.ndarray]:
    """What the engineer knows about a receiving DT: its DT meter's 99th-percentile phase current over the last 28
    days if metered with >= 50% valid data, else its quarterly reading. Returns (phase (3,), circuit-phase (3, 3))."""
    lo = max(0, obs.cutoff_block - 28 * BLOCKS_PER_DAY)
    win = obs.meter[j, :, lo:obs.cutoff_block]
    rp = obs.read_cp[j].sum(axis=1)
    if obs.metered[j] and win.shape[1] and float((~np.isnan(win[0])).mean()) >= 0.5:
        phase = np.nanpercentile(win, 99, axis=1)
    else:
        phase = rp.copy()
    scale = np.divide(phase, rp, out=np.ones(3), where=rp > 1e-9)
    return phase, obs.read_cp[j] * scale[:, None]


def decide(dt: int, snap: np.ndarray, world: World, obs: Observations, acfg: ActionConfig) -> Decision:
    """The field rule on a measured (or, for UrjaSetu's prediction, estimated) circuit-phase snapshot. Uses only the
    network's static description (ratings, settings, topology) and decision-time data, never the true loads."""
    valid = world.valid[dt]
    k = int(world.n_circ[dt])
    setv, ifl = float(world.mccb_set[dt]), float(world.i_fl[dt])
    snap = np.where(valid, snap, 0.0)
    m_cp = snap / setv
    phase = snap.sum(axis=1)
    dt_load = float(phase.max() / ifl)
    even = float(snap.sum() / (3 * k) / setv)
    if m_cp.max() >= acfg.cp_hi and even <= acfg.even_ok:
        return Decision("rebalance", cost=acfg.costs.rebalance, note=f"circuit-phase at {m_cp.max():.0%} of setting")
    # transfer if the DT is at >= 95% of its rating, or a circuit-phase is still at >= 90% when the DT is balanced
    # (the second clause implies the first under the LTDB specification; it is kept as registered)
    if dt_load >= acfg.dt_hi or (m_cp.max() >= acfg.cp_hi and even >= acfg.cp_hi):
        cstar = int(np.argmax(snap.sum(axis=0)[:k]))
        col = snap[:, cstar]
        with np.errstate(divide="ignore", invalid="ignore"):
            need_p = np.where(col > 1e-9, (phase - acfg.donor_target * ifl) / col, np.where(
                phase > acfg.donor_target * ifl, np.inf, 0.0))
        sigma = float(min(max(float(need_p.max()), 0.0), acfg.share_max))
        cands = []
        for j, kind, length in world.neighbours[dt]:
            ph_j, cp_j = receiver_estimate(world, obs, j)
            head = acfg.recv_max * float(world.i_fl[j]) - float(ph_j.max())
            cands.append((head, j, kind, length, ph_j, cp_j))
        for _head, j, kind, length, ph_j, cp_j in sorted(cands, key=lambda x: (-x[0], x[1])):
            kj = int(world.n_circ[j])
            c_r = int(np.argmin(cp_j.sum(axis=0)[:kj]))
            moved = snap[:, cstar]
            with np.errstate(divide="ignore", invalid="ignore"):
                cap1 = np.where(moved > 1e-9, (acfg.recv_max * world.i_fl[j] - ph_j) / moved, np.inf)
                cap2 = np.where(moved > 1e-9, (acfg.recv_max * world.mccb_set[j] - cp_j[:, c_r]) / moved, np.inf)
            s_ok = float(min(sigma, cap1.min(), cap2.min()))
            if s_ok >= MIN_TRANSFER_SHARE:
                return Decision(kind, cost=decision_cost(kind, float(length), acfg.costs), receiver=int(j), share=s_ok,
                                circuit=cstar, recv_circuit=c_r, length_km=float(length),
                                note=f"DT at {dt_load:.0%}; receiver passes the check")
        if dt_load >= acfg.dt_hi:
            return Decision("augment", capex=acfg.costs.aug_cost(int(world.kva[dt])),
                            note=f"DT at {dt_load:.0%}; no neighbour passes the headroom check")
    return Decision("watch", note=f"DT at {dt_load:.0%}, highest circuit-phase {m_cp.max():.0%}")


def visit_snapshot(world: World, dt: int, visit_day: int, clamp_noise: float = 0.02) -> np.ndarray:
    """Clamp-meter reading of every circuit-phase at one block of the DT's peak period on the visit day."""
    r = rng(world.seed, "flex4-visit", str(dt))
    a, b = PEAK_PERIOD_H[AREA_TYPES[world.area[dt]]]
    blocks = np.arange(int(a * 4), int(b * 4))
    blk = int(blocks[int(r.random() * len(blocks))])
    noise = r.standard_normal((3, 3))
    t = min(world.T - 1, visit_day * BLOCKS_PER_DAY + blk)
    return np.asarray(world.demand[dt, :, :, t], dtype=float) * (1.0 + clamp_noise * noise) * world.valid[dt]


def lead_days(world: World, dt: int, kind: str, acfg: ActionConfig) -> int:
    lo, hi = {"rebalance": acfg.lead_rebalance, "tie": acfg.lead_tie, "link": acfg.lead_link,
              "augment": acfg.lead_aug}[kind]
    return int(rng(world.seed, "flex4-lead", str(dt), kind).integers(lo, hi + 1))


@dataclass
class ActionRecord:
    dt: int
    rank: int
    visit_day: int
    decision: Decision
    executed: bool = False
    deferred: bool = False
    lead: int = 0
    done_block: int = -1          # absolute block at which the change takes effect
    planned: tuple[int, int] = (-1, -1)   # absolute [start, end) of the planned outage
    effective: bool = False       # takes effect inside the horizon
    snapshot: np.ndarray = field(default_factory=lambda: np.zeros((3, 3)))

    def to_dict(self, world: World) -> dict[str, Any]:
        d = self.decision
        return {"dt": world.ids[self.dt], "rank": self.rank + 1, "visit_day": self.visit_day, "action": d.kind,
                "executed": self.executed, "deferred": self.deferred, "cost": round(d.cost, 2) if self.executed else 0.0,
                "deferred_cost": round(d.cost, 2) if self.deferred else 0.0, "capex_proposed": round(d.capex, 2),
                "lead_days": self.lead, "effective_in_horizon": self.effective,
                "receiver": world.ids[d.receiver] if d.receiver >= 0 else None, "share": round(d.share, 3),
                "note": d.note}


def plan_records(world: World, obs: Observations, plan: np.ndarray | list[int], acfg: ActionConfig,
                 first_day: int | None = None) -> list[ActionRecord]:
    """Visits in the method's order, the field rule on each measurement, and the budget in visit order."""
    first = world.cfg.history_days if first_day is None else first_day
    remaining = acfg.budget
    out: list[ActionRecord] = []
    for rank, dt in enumerate(list(plan)[: acfg.k]):
        vday = first + rank // acfg.visits_per_day
        snap = visit_snapshot(world, int(dt), vday)
        dec = decide(int(dt), snap, world, obs, acfg)
        rec = ActionRecord(dt=int(dt), rank=rank, visit_day=vday, decision=dec, snapshot=snap)
        if dec.kind in CORRECTIVE:
            if not acfg.corrective_enabled:
                rec.decision = Decision("watch", note="corrective works disabled (control N8b)")
            elif dec.cost <= remaining + 1e-9:
                remaining -= dec.cost
                rec.executed = True
                rec.lead = lead_days(world, int(dt), dec.kind, acfg)
                done_day = vday + rec.lead
                hours = {"rebalance": acfg.planned_rebalance_h, "tie": acfg.planned_tie_h,
                         "link": acfg.planned_link_h}[dec.kind]
                s = done_day * BLOCKS_PER_DAY + int(acfg.planned_start_h * 4)
                e = s + round(hours * 4)
                rec.planned = (s, e)
                rec.done_block = e
                rec.effective = e < world.T
            else:
                rec.deferred = True
        elif dec.kind == "augment":
            rec.lead = lead_days(world, int(dt), "augment", acfg)
            if (vday + rec.lead) * BLOCKS_PER_DAY < world.T:
                raise AssertionError("an augmentation would complete inside the horizon; flex-4.0 does not model it")
        out.append(rec)
    return out


@dataclass
class PlanOutcome:
    records: list[ActionRecord]
    cih_gap: np.ndarray           # (n,) per DT, with the plan
    cih_all: np.ndarray           # (n,) unplanned
    cih_planned: np.ndarray       # (n,)
    n_events: np.ndarray
    unserved_kwh: np.ndarray
    over100_h: np.ndarray
    affected: np.ndarray          # DT indices whose currents changed
    harmed: np.ndarray            # DT indices with more unplanned CIH than with no action
    receiver_harm: list[int]      # executed effective transfers whose receiver gained an operation (receiver index)
    spend_visits: float
    spend_corrective: float
    capex_proposed: float
    deferred_cost: float

    def summary(self, base: SimOut) -> dict[str, Any]:
        recs = self.records
        transfers = [r for r in recs if r.executed and r.decision.kind in ("tie", "link")]
        return {
            "avoided_gap_cih": float(base.cih_gap.sum() - self.cih_gap.sum()),
            "avoided_all_cih": float(base.cih_all.sum() + base.cih_planned.sum()
                                     - self.cih_all.sum() - self.cih_planned.sum()),
            "gap_cih": float(self.cih_gap.sum()), "all_cih": float(self.cih_all.sum()),
            "planned_cih": float(self.cih_planned.sum()),
            "avoided_events": int(base.n_events.sum() - self.n_events.sum()),
            "avoided_unserved_kwh": float(base.unserved_kwh.sum() - self.unserved_kwh.sum()),
            "harmed_dts": len(self.harmed), "transfers_executed": len(transfers),
            "transfers_effective": sum(1 for r in transfers if r.effective),
            "receiver_harm": len(self.receiver_harm),
            "spend_visits": self.spend_visits, "spend_corrective": self.spend_corrective,
            "capex_proposed": self.capex_proposed, "deferred_cost": self.deferred_cost,
            "deferred": sum(1 for r in recs if r.deferred),
            "mix": {k: sum(1 for r in recs if r.decision.kind == k and (r.executed or k in ("augment", "watch")))
                    for k in ("rebalance", "tie", "link", "augment", "watch")},
            "effective_works": sum(1 for r in recs if r.effective),
        }


def apply_many(world: World, truth: TruthRun, scenarios: list[list[ActionRecord]],
               acfg: ActionConfig) -> list[PlanOutcome]:
    """Re-simulate the horizon, in one batch, for every DT whose currents an executed, effective work changes. Each
    scenario gets its own copies of its affected DTs, so scenarios never interact."""
    t0, T = world.t0, world.T
    base = truth.horizon
    outs: list[PlanOutcome] = []
    inst_dt: list[int] = []
    blocks: list[tuple[int, list[ActionRecord], dict[int, int]]] = []   # (scenario, effective records, dt -> inst)
    for si, records in enumerate(scenarios):
        eff = sorted([r for r in records if r.executed and r.effective], key=lambda r: (r.done_block, r.rank))
        aff = sorted({r.dt for r in eff} | {r.decision.receiver for r in eff if r.decision.kind in ("tie", "link")})
        outs.append(PlanOutcome(
            records=records, cih_gap=base.cih_gap.copy(), cih_all=base.cih_all.copy(),
            cih_planned=base.cih_planned.copy(), n_events=base.n_events.copy(), unserved_kwh=base.unserved_kwh.copy(),
            over100_h=base.over100_h.copy(), affected=np.array(aff, dtype=int), harmed=np.array([], dtype=int),
            receiver_harm=[], spend_visits=float(len(records)) * acfg.costs.visit,
            spend_corrective=float(sum(r.decision.cost for r in records if r.executed)),
            capex_proposed=float(sum(r.decision.capex for r in records if r.decision.kind == "augment")),
            deferred_cost=float(sum(r.decision.cost for r in records if r.deferred))))
        if aff:
            m: dict[int, int] = {}
            for dt_ in aff:
                m[dt_] = len(inst_dt)
                inst_dt.append(dt_)
            blocks.append((si, eff, m))
    if not inst_dt:
        return outs
    idx = np.array(inst_dt, dtype=int)
    dem = np.array(world.demand[idx][..., t0:], dtype=np.float32, copy=True)
    ncp0 = world.n_cp[idx].astype(float).copy()
    ncp = ncp0.copy()
    valid = world.valid[idx]
    forced = np.zeros(dem.shape, dtype=bool)
    changes: list[tuple[int, int, np.ndarray]] = []
    extra_planned = np.zeros(len(idx))
    for _si, eff, m in blocks:
        for r in eff:
            d = r.decision
            a = m[r.dt]
            tb = r.done_block - t0
            ps, pe = r.planned[0] - t0, r.planned[1] - t0
            if d.kind == "rebalance":
                forced[a, :, :, max(0, ps):max(0, pe)] = valid[a][..., None]
                cur = dem[a, :, :, tb:].astype(float)
                mu = cur.mean(axis=-1) * valid[a]
                tot = mu.sum()
                if tot > 1e-9:
                    s = mu / tot
                    nv = int(valid[a].sum())
                    target = np.where(valid[a], s + acfg.rebalance_eta * (1.0 / nv - s), 0.0)
                    scale = np.divide(target, s, out=np.ones_like(s), where=s > 1e-12)
                    dem[a, :, :, tb:] *= scale[..., None].astype(np.float32)
                    new = _largest_remainder(round(float(ncp[a].sum())), target.reshape(-1)).reshape(3, 3)
                    ncp[a] = new
                    changes.append((tb, a, new.copy()))
            else:
                b = m[d.receiver]
                moved = d.share * dem[a, :, d.circuit, tb:]
                dem[a, :, d.circuit, tb:] -= moved
                dem[b, :, d.recv_circuit, tb:] += moved
                mc = np.round(d.share * ncp[a][:, d.circuit])
                ncp[a][:, d.circuit] -= mc
                ncp[b][:, d.recv_circuit] += mc
                changes.append((tb, a, ncp[a].copy()))
                changes.append((tb, b, ncp[b].copy()))
                hours = acfg.planned_tie_h if d.kind == "tie" else acfg.planned_link_h
                extra_planned[a] += float(mc.sum()) * hours
    shed = world.shed[world.feeder[idx]][:, t0:]
    wext = world.wext_f[world.feeder[idx]][:, t0:]

    def f(t: int) -> np.ndarray:
        return dem[..., t]

    sim = simulate(f, T - t0, t0, truth.dev.take(idx), ncp0, valid, shed, wext, state=truth.state_t0.take(idx),
                   forced=forced, cust_changes=changes)
    for si, eff, m in blocks:
        o = outs[si]
        dts = np.array(sorted(m), dtype=int)
        ins = np.array([m[d] for d in dts], dtype=int)
        o.cih_gap[dts] = sim.cih_gap[ins]
        o.cih_all[dts] = sim.cih_all[ins]
        o.cih_planned[dts] = sim.cih_planned[ins] + extra_planned[ins]
        o.n_events[dts] = sim.n_events[ins]
        o.unserved_kwh[dts] = sim.unserved_kwh[ins]
        o.over100_h[dts] = sim.over100_h[ins]
        o.harmed = dts[sim.cih_all[ins] > base.cih_all[dts] + 1e-6]
        for r in eff:
            if r.decision.kind in ("tie", "link"):
                j = r.decision.receiver
                if sim.n_events[m[j]] > base.n_events[j]:
                    o.receiver_harm.append(j)
    return outs


def apply_records(world: World, truth: TruthRun, records: list[ActionRecord], acfg: ActionConfig) -> PlanOutcome:
    return apply_many(world, truth, [records], acfg)[0]


def execute_plan(world: World, truth: TruthRun, obs: Observations, plan: np.ndarray | list[int],
                 acfg: ActionConfig) -> PlanOutcome:
    return apply_records(world, truth, plan_records(world, obs, plan, acfg), acfg)


def isolated_benefits(world: World, truth: TruthRun, obs: Observations,
                      acfg: ActionConfig) -> tuple[np.ndarray, list[Decision]]:
    """Realised avoided gap CIH if each DT alone were visited first (rank 0) with no budget limit, for the O-benefit
    oracle (not deployable). Returns (benefit (n,), the field rule's decision for each DT)."""
    unlimited = replace(acfg, budget=1e12, k=1)
    scen = [plan_records(world, obs, [dt], unlimited) for dt in range(world.n)]
    outs = apply_many(world, truth, scen, unlimited)
    total = truth.horizon.cih_gap.sum()
    benefit = np.array([float(total - o.cih_gap.sum()) for o in outs])
    return benefit, [recs[0].decision for recs in scen]
