"""shedding-regimes-v2: the utility's load-shedding rule as an explicit, visible model decision.

``fixed_roster`` and ``dcl_slots`` are computed *before any arm runs* from exogenous inputs only (the SLDC curtailment
signal of the system context and exogenous DT faults), so every arm sees byte-identical scheduled shedding: a
household's advisory response cannot change it (docs/prototype/15 §2, §4). ``quota_credit`` is the v1 hypothesis in
which the group's own lower load reduces its shed DT-blocks; it is evaluated inside the engine because it depends on
simulated load, and it is labelled HYPOTHETICAL everywhere it is shown.
"""

from __future__ import annotations

import numpy as np

from ..flex.config import BLOCKS_PER_DAY
from ..flex.context import SystemContext

MIN_SHED_BLOCKS = 4  # one hour per shed slot (as v1)

# MSEDCL Load-Shedding Circular No. 56 (18.04.2022), Annexure-A, non-Ag sheddable feeders: [start, end) blocks.
# G1 (58-66% DCL, 4 h 15 m): G1-A 02:30-04:30 + 18:45-21:00; G1-B 04:30-06:30 + 21:45-24:00.
# G2 (66-74% DCL, 4 h 30 m): G2-A 02:30-04:45 + 16:30-18:45; G2-B 00:15-02:30 + 19:15-21:30.
# G3 (>74% DCL, 5 h):        G3-A 00:00-02:30 + 14:00-16:30; G3-B 04:30-07:00 + 21:30-24:00.
DCL_SLOTS: dict[str, dict[str, tuple[tuple[int, int], ...]]] = {
    "G1": {"A": ((10, 18), (75, 84)), "B": ((18, 26), (87, 96))},
    "G2": {"A": ((10, 19), (66, 75)), "B": ((1, 10), (77, 86))},
    "G3": {"A": ((0, 10), (56, 66)), "B": ((18, 28), (86, 96))},
}


def fixed_roster_schedule(ctx: SystemContext, fault: np.ndarray, n_dt: int) -> np.ndarray:
    """(S, n_dt, 96) bool. The v1 rotational rule (pool share x DTs, least-recently-shed first, >= 1 h per slot)
    driven only by the SLDC curtailment signal and exogenous faults - never by simulated household load."""
    S = ctx.curtail.shape[0]
    sched = np.zeros((S, n_dt, BLOCKS_PER_DAY), dtype=bool)
    cum_target, cum_done = 0.0, 0
    shed_until = np.full(n_dt, -1, dtype=np.int64)
    last_shed = np.full(n_dt, -(10**6), dtype=np.int64)
    for d in range(S):
        for b in range(BLOCKS_PER_DAY):
            t = d * BLOCKS_PER_DAY + b
            if ctx.curtail[d, b] > 0:
                on = ~fault[d, :, b]
                cum_target += float(ctx.pool_shed[d, b]) * n_dt
                forced = on & (shed_until > t)
                k_need = int(np.clip(round(cum_target - cum_done), 0, int(on.sum())))
                shed = forced.copy()
                extra = k_need - int(forced.sum())
                if extra > 0:
                    pool = [k for k in np.argsort(last_shed, kind="stable").tolist() if on[k] and not forced[k]]
                    for k in pool[:extra]:
                        shed[k] = True
                        shed_until[k] = t + MIN_SHED_BLOCKS
                cum_done += int(shed.sum())
                last_shed[shed] = t
                sched[d, :, b] = shed
            else:
                cum_target, cum_done = 0.0, 0
                shed_until[:] = -1
    return sched


def dcl_slot_schedule(ctx: SystemContext, n_dt: int, group: str) -> np.ndarray:
    """(S, n_dt, 96) bool. Circular-56 clock slots for one loss group, invoked on every day with any SLDC curtailment
    (the circular: 'as per system requirement only'). First half of the DTs in sub-group A, second half in B."""
    S = ctx.curtail.shape[0]
    invoked = (ctx.curtail > 0).any(axis=1)
    sched = np.zeros((S, n_dt, BLOCKS_PER_DAY), dtype=bool)
    slots = DCL_SLOTS[group]
    for k in range(n_dt):
        sub = "A" if k < (n_dt + 1) // 2 else "B"
        for s, e in slots[sub]:
            sched[invoked, k, s:e] = True
    return sched


def scheduled_shedding(mode: str, ctx: SystemContext, fault: np.ndarray, n_dt: int, group: str) -> np.ndarray | None:
    """Exogenous schedule for the fixed regimes; ``None`` for quota_credit (engine rule) and none (no shedding)."""
    if mode == "fixed_roster":
        return fixed_roster_schedule(ctx, fault, n_dt)
    if mode == "dcl_slots":
        return dcl_slot_schedule(ctx, n_dt, group)
    if mode in ("quota_credit", "none"):
        return None
    raise ValueError(f"unknown regime {mode!r}")
