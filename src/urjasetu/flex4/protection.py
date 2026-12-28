"""Protection, restoration and restoration-surge simulator (docs/phase4/02 A3). SIMULATED physics.

The model keeps every device separate:
- Each outgoing circuit has one single-pole MCCB per phase. Each follows a curve inside the clause 7.2 band of
  MMC:MSC/DB/01/2018. The primary truth gives every device its own position in the band.
- Each phase has an incoming gG fuse, with the IS 13703 Table II conventional points.
- The transformer's nameplate is only reported (hours above 100% and 120%). No thermal or ageing model exists.

A tripped circuit-phase stays out until a crew resets it, after a pre-drawn delay. On re-energisation, after any
outage of 15 minutes or more, the load returns with a cold-load-pickup surge that decays over time.
Rostered-shedding hours are excluded from local customer-interruption hours, because supply is off anyway.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace

import numpy as np

from .config import (
    BLOCK_H,
    FUSE_GROSS_MULTIPLE,
    FUSE_X,
    MCCB_CONSERVATIVE_MIN,
    MCCB_KNOTS,
    MCCB_LENIENT_MIN,
    MCCB_MIN_MULTIPLE,
    REGIME_U,
    V_PHASE_KV,
    TruthConfig,
)
from .world import World, rng

LNK = np.log(np.array(MCCB_KNOTS))
LN_CONS = np.log(np.array(MCCB_CONSERVATIVE_MIN))
LN_LEN = np.log(np.array(MCCB_LENIENT_MIN))
J_DRAWS = 48           # pre-drawn restoration delays per device (cycled if exceeded)
NEVER = np.iinfo(np.int64).min // 4


def tri_inv(u: np.ndarray, a: float, c: float, b: float) -> np.ndarray:
    """Inverse CDF of triangular(a, mode c, b)."""
    fc = (c - a) / (b - a)
    return np.where(u < fc, a + np.sqrt(u * (b - a) * (c - a)), b - np.sqrt((1 - u) * (b - a) * (b - c)))


def mccb_trip_minutes(m: np.ndarray | float, u: np.ndarray | float) -> np.ndarray:
    """Trip time (minutes) of an MCCB at multiple m of its setting, for band position u (0 fast, 1 slow).
    Infinite below the conventional non-tripping multiple 1.05."""
    m_arr = np.asarray(m, dtype=float)
    lnT = (1 - np.asarray(u, dtype=float))[..., None] * LN_CONS + np.asarray(u, dtype=float)[..., None] * LN_LEN
    lnT = np.broadcast_to(lnT, m_arr.shape + (len(LNK),))
    x = np.log(np.maximum(m_arr, 1e-9))
    seg = np.clip(np.searchsorted(LNK, x) - 1, 0, len(LNK) - 2)
    y0 = np.take_along_axis(lnT, seg[..., None], -1)[..., 0]
    y1 = np.take_along_axis(lnT, seg[..., None] + 1, -1)[..., 0]
    lnt = y0 + (y1 - y0) / (LNK[seg + 1] - LNK[seg]) * (x - LNK[seg])
    return np.where(m_arr >= MCCB_MIN_MULTIPLE, np.exp(lnt), np.inf)


@dataclass
class Devices:
    mccb_set: np.ndarray          # (N,)
    lnT: np.ndarray               # (N, 3, 3, 6) ln trip minutes at the knots
    fuse_in: np.ndarray           # (N,)
    fuse_x: np.ndarray            # (N, 3)
    fuse_tc_blocks: np.ndarray    # (N,)
    i_fl: np.ndarray              # (N,)
    surge_k: np.ndarray           # (N,)
    tau_blocks: float
    rest_mccb: np.ndarray         # (N, 3, 3, J) int blocks
    rest_fuse: np.ndarray         # (N, 3, J) int blocks
    protection_on: bool = True

    def take(self, idx: np.ndarray) -> Devices:
        return replace(self, mccb_set=self.mccb_set[idx], lnT=self.lnT[idx], fuse_in=self.fuse_in[idx],
                       fuse_x=self.fuse_x[idx], fuse_tc_blocks=self.fuse_tc_blocks[idx], i_fl=self.i_fl[idx],
                       surge_k=self.surge_k[idx], rest_mccb=self.rest_mccb[idx], rest_fuse=self.rest_fuse[idx])


def _blocks(hours: np.ndarray) -> np.ndarray:
    return np.maximum(1, np.ceil(hours / BLOCK_H - 1e-9)).astype(np.int64)


def truth_devices(world: World, truth: TruthConfig) -> Devices:
    """The simulated installed devices. The draws are common to every truth variant (common random numbers)."""
    n = world.n
    r = rng(world.seed, "flex4-devices")
    u_draw = r.random((n, 3, 3))
    x_draw = r.random((n, 3))
    k_draw = r.random(n)
    rm = r.random((n, 3, 3, J_DRAWS))
    rf = r.random((n, 3, J_DRAWS))
    if truth.protection == "banded":
        u, x = u_draw, 1.25 + (1.6 - 1.25) * x_draw
    elif truth.protection in REGIME_U:
        u = np.full((n, 3, 3), REGIME_U[truth.protection])
        x = np.full((n, 3), FUSE_X[truth.protection])
    elif truth.protection == "off":
        u, x = np.full((n, 3, 3), 0.5), np.full((n, 3), FUSE_X["nominal"])
    else:
        raise ValueError(f"unknown protection variant {truth.protection!r}")
    if truth.surge == "none":
        k = np.ones(n)
    elif truth.surge == "primary":
        k = tri_inv(k_draw, *truth.surge_primary)
    elif truth.surge == "high":
        k = tri_inv(k_draw, *truth.surge_high)
    else:
        raise ValueError(f"unknown surge variant {truth.surge!r}")
    lnT = (1 - u)[..., None] * LN_CONS + u[..., None] * LN_LEN
    return Devices(mccb_set=world.mccb_set.astype(float), lnT=lnT, fuse_in=world.fuse_in.astype(float),
                   fuse_x=x, fuse_tc_blocks=world.fuse_tc_h / BLOCK_H, i_fl=world.i_fl.astype(float), surge_k=k,
                   tau_blocks=truth.surge_tau_min / 15.0, rest_mccb=_blocks(tri_inv(rm, *truth.mccb_restore_h)),
                   rest_fuse=_blocks(tri_inv(rf, *truth.fuse_restore_h)),
                   protection_on=truth.protection != "off")


def model_devices(mccb_set: np.ndarray, fuse_in: np.ndarray, fuse_tc_h: np.ndarray, i_fl: np.ndarray,
                  regime: str, surge_k: float, surge_tau_min: float, mccb_mean_h: float,
                  fuse_mean_h: float) -> Devices:
    """UrjaSetu's own model of the devices: one assumed curve, one surge, mean restoration times."""
    n = len(mccb_set)
    u = np.full((n, 3, 3), REGIME_U[regime])
    lnT = (1 - u)[..., None] * LN_CONS + u[..., None] * LN_LEN
    return Devices(mccb_set=mccb_set.astype(float), lnT=lnT, fuse_in=fuse_in.astype(float),
                   fuse_x=np.full((n, 3), FUSE_X[regime]), fuse_tc_blocks=fuse_tc_h / BLOCK_H,
                   i_fl=i_fl.astype(float), surge_k=np.full(n, surge_k), tau_blocks=surge_tau_min / 15.0,
                   rest_mccb=np.full((n, 3, 3, 1), _blocks(np.array(mccb_mean_h))),
                   rest_fuse=np.full((n, 3, 1), _blocks(np.array(fuse_mean_h))))


@dataclass
class State:
    D: np.ndarray             # (N, 3, 3) MCCB accumulators
    F: np.ndarray             # (N, 3) fuse accumulators
    mccb_until: np.ndarray    # (N, 3, 3) absolute block at which the MCCB is back in service
    fuse_until: np.ndarray    # (N, 3)
    off_since: np.ndarray     # (N, 3, 3) absolute block when the current de-energisation began; -1 if energised
    surge_amp: np.ndarray     # (N, 3, 3)
    surge_t0: np.ndarray      # (N, 3, 3)
    n_mccb: np.ndarray        # (N, 3, 3) operations so far (index into the restoration draws)
    n_fuse: np.ndarray        # (N, 3)

    def take(self, idx: np.ndarray) -> State:
        return State(*(getattr(self, f)[idx].copy() for f in State.__dataclass_fields__))

    def copy(self) -> State:
        return State(*(getattr(self, f).copy() for f in State.__dataclass_fields__))


def fresh_state(n: int) -> State:
    z = np.zeros((n, 3, 3))
    zi = np.zeros((n, 3, 3), dtype=np.int64)
    return State(D=z.copy(), F=np.zeros((n, 3)), mccb_until=np.full((n, 3, 3), NEVER, dtype=np.int64),
                 fuse_until=np.full((n, 3), NEVER, dtype=np.int64), off_since=np.full((n, 3, 3), -1, dtype=np.int64),
                 surge_amp=z.copy(), surge_t0=zi.copy(), n_mccb=zi.copy(), n_fuse=np.zeros((n, 3), dtype=np.int64))


@dataclass
class SimOut:
    cih_all: np.ndarray       # (N,) unplanned local customer-interruption hours, all hours
    cih_gap: np.ndarray       # (N,) ... inside W_ext
    cih_planned: np.ndarray   # (N,) planned-works customer-hours
    y_gap: np.ndarray         # (N,) bool: a local outage overlapped W_ext
    y_any: np.ndarray         # (N,) bool
    n_events: np.ndarray      # (N,) local operations (MCCB trips + fuse operations)
    unserved_kwh: np.ndarray  # (N,)
    over100_h: np.ndarray     # (N,) hours with the highest phase above full-load current
    over120_h: np.ndarray
    state: State
    events: list[tuple[int, int, int, int]] = field(default_factory=list)   # (instance, phase, circuit|-1, block)
    flows: np.ndarray | None = None          # (N, 3, T) metered phase current
    supply_off: np.ndarray | None = None     # (N, 3, T) bool


def simulate(demand_fn: Callable[[int], np.ndarray], T: int, t_offset: int, dev: Devices, n_cp: np.ndarray,
             valid: np.ndarray, shed: np.ndarray, wext: np.ndarray, state: State | None = None,
             forced: np.ndarray | None = None, cust_changes: list[tuple[int, int, np.ndarray]] | None = None,
             record: bool = False, lean: bool = False) -> SimOut:
    """Run T blocks starting at absolute block t_offset. ``demand_fn(t)`` gives the (N, 3, 3) demand current at local
    block t. ``shed`` and ``wext`` are (N, T) masks. ``forced`` (N, 3, 3, T) marks planned outages. ``cust_changes``
    lists (local block, instance, new customers (3, 3)) applied from that block on. Every state is per instance."""
    N = valid.shape[0]
    st = (state.copy() if state is not None else fresh_state(N))
    w = n_cp.astype(float).copy()
    changes = sorted(cust_changes or [], key=lambda x: x[0])
    ci = 0
    out = SimOut(cih_all=np.zeros(N), cih_gap=np.zeros(N), cih_planned=np.zeros(N), y_gap=np.zeros(N, dtype=bool),
                 y_any=np.zeros(N, dtype=bool), n_events=np.zeros(N, dtype=np.int64), unserved_kwh=np.zeros(N),
                 over100_h=np.zeros(N), over120_h=np.zeros(N), state=st)
    if record:
        out.flows = np.zeros((N, 3, T), dtype=np.float32)
        out.supply_off = np.zeros((N, 3, T), dtype=bool)
    km1 = (dev.surge_k - 1.0)[:, None, None]
    inv_tc = (1.0 / dev.fuse_tc_blocks)[:, None]
    set3 = dev.mccb_set[:, None, None]
    fin = dev.fuse_in[:, None]
    jm, jf = dev.rest_mccb.shape[-1], dev.rest_fuse.shape[-1]
    no_forced = np.zeros((N, 3, 3), dtype=bool)
    for t in range(T):
        ta = t_offset + t
        while ci < len(changes) and changes[ci][0] <= t:
            w[changes[ci][1]] = changes[ci][2]
            ci += 1
        shed_t = shed[:, t]
        forced_t = forced[..., t] if forced is not None else no_forced
        fuse_out = st.fuse_until > ta                                   # (N, 3)
        dev_out = (st.mccb_until > ta) | fuse_out[:, :, None]
        energised = valid & ~shed_t[:, None, None] & ~dev_out & ~forced_t
        # restoration surge: starts when a circuit-phase is re-energised after >= 1 block off
        back = energised & (st.off_since >= 0)
        if back.any():
            tout = ta - st.off_since[back]
            amp = (km1 * np.ones_like(st.D))[back] * np.minimum(1.0, tout / 4.0)
            st.surge_amp[back] = amp
            st.surge_t0[back] = ta
            st.off_since[back] = -1
        went = valid & ~energised & (st.off_since < 0)
        st.off_since[went] = ta
        dem = demand_fn(t)
        mult = 1.0 + st.surge_amp * np.exp(-(ta - st.surge_t0 + 0.5) / dev.tau_blocks)
        cur = dem * mult * energised
        phase = cur.sum(axis=2)                                         # (N, 3)
        # accounting for this block (the outage state during the block)
        local = valid & ~shed_t[:, None, None] & ~forced_t & dev_out
        if local.any():
            lw = (local * w).sum(axis=(1, 2)) * BLOCK_H
            out.cih_all += lw
            g = wext[:, t]
            out.cih_gap += lw * g
            anyl = local.any(axis=(1, 2))
            out.y_any |= anyl
            out.y_gap |= anyl & g
            if not lean:
                out.unserved_kwh += (dem * local).sum(axis=(1, 2)) * V_PHASE_KV * BLOCK_H
        if forced is not None:
            pl = valid & forced_t & ~shed_t[:, None, None]
            if pl.any():
                out.cih_planned += (pl * w).sum(axis=(1, 2)) * BLOCK_H
        if not lean:
            pmax = phase.max(axis=1)
            out.over100_h += (pmax > dev.i_fl) * BLOCK_H
            out.over120_h += (pmax > 1.2 * dev.i_fl) * BLOCK_H
        if record:
            assert out.flows is not None and out.supply_off is not None
            out.flows[:, :, t] = phase
            out.supply_off[:, :, t] = shed_t[:, None] | fuse_out
        if not dev.protection_on:
            continue
        # incoming fuse per phase
        ratio = phase / fin
        inc = np.where(ratio >= FUSE_GROSS_MULTIPLE, 4.0, np.where(ratio >= dev.fuse_x, 1.0, 0.0)) * inv_tc
        st.F = np.where(ratio < 1.0, 0.0, st.F + inc)
        blow = (st.F >= 1.0) & ~fuse_out
        if blow.any():
            ii, pp = np.nonzero(blow)
            d = dev.rest_fuse[ii, pp, st.n_fuse[ii, pp] % jf]
            st.fuse_until[ii, pp] = ta + 1 + d
            st.n_fuse[ii, pp] += 1
            st.F[ii, pp] = 0.0
            np.add.at(out.n_events, ii, 1)
            if not lean:
                out.events.extend((int(a), int(b), -1, ta) for a, b in zip(ii, pp, strict=True))
        # MCCB per circuit-phase
        m = cur / set3
        st.D = np.where(m < 1.0, 0.0, st.D)
        act = m >= MCCB_MIN_MULTIPLE
        if act.any():
            ii, pp, cc = np.nonzero(act)
            x = np.log(m[ii, pp, cc])
            seg = np.clip(np.searchsorted(LNK, x) - 1, 0, len(LNK) - 2)
            lt = dev.lnT[ii, pp, cc]
            y0 = lt[np.arange(len(seg)), seg]
            y1 = lt[np.arange(len(seg)), seg + 1]
            lnt = y0 + (y1 - y0) / (LNK[seg + 1] - LNK[seg]) * (x - LNK[seg])
            st.D[ii, pp, cc] += 15.0 / np.exp(lnt)
            trip = st.D[ii, pp, cc] >= 1.0
            trip &= energised[ii, pp, cc] & ~blow[ii, pp]
            if trip.any():
                ii, pp, cc = ii[trip], pp[trip], cc[trip]
                d = dev.rest_mccb[ii, pp, cc, st.n_mccb[ii, pp, cc] % jm]
                st.mccb_until[ii, pp, cc] = ta + 1 + d
                st.n_mccb[ii, pp, cc] += 1
                st.D[ii, pp, cc] = 0.0
                np.add.at(out.n_events, ii, 1)
                if not lean:
                    out.events.extend((int(a), int(b), int(c), ta) for a, b, c in zip(ii, pp, cc, strict=True))
    return out


def world_demand_fn(world: World, idx: np.ndarray | None, t_offset: int) -> Callable[[int], np.ndarray]:
    dem = world.demand if idx is None else world.demand[idx]

    def f(t: int) -> np.ndarray:
        return dem[..., t_offset + t]
    return f


@dataclass
class TruthRun:
    """No-action truth: history (days 0-89) and horizon (days 90-119), with the state at the decision time."""

    dev: Devices
    hist: SimOut
    horizon: SimOut
    state_t0: State


def run_truth(world: World, truth: TruthConfig) -> TruthRun:
    dev = truth_devices(world, truth)
    n, t0, T = world.n, world.t0, world.T
    shed, wext = world.shed[world.feeder], world.wext_f[world.feeder]
    hist = simulate(world_demand_fn(world, None, 0), t0, 0, dev, world.n_cp, world.valid, shed[:, :t0],
                    wext[:, :t0], record=True)
    s0 = hist.state.copy()
    hz = simulate(world_demand_fn(world, None, t0), T - t0, t0, dev, world.n_cp, world.valid, shed[:, t0:],
                  wext[:, t0:], state=s0)
    _ = n
    return TruthRun(dev=dev, hist=hist, horizon=hz, state_t0=s0)
