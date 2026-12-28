"""The synthetic subdivision (docs/phase4/02 A2): network, customers, loads, system context, roster, gap windows.

SIMULATED. Nothing here is MSEDCL data. Asset IDs look like ``SYN-F3-DT07`` so that no one can mistake them for real
codes. The system context is the frozen v1 generator with the v2 calibration, imported read-only.
"""

from __future__ import annotations

import hashlib
import itertools
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..flex.context import SystemContext, make_context, pv_shape
from ..flex2.config import V2_CONTEXT
from .config import AREA_TYPES, BLOCK_H, BLOCKS_PER_DAY, LTDB_SPEC, SHAPES, V_PHASE_KV, WorldConfig


def rng(seed: int, *keys: str) -> np.random.Generator:
    """An independent stream per (seed, keys); the same pattern as the frozen context generator."""
    key_ints = tuple(int.from_bytes(hashlib.sha256(k.encode()).digest()[:4], "little") for k in keys)
    return np.random.default_rng(np.random.SeedSequence(entropy=seed, spawn_key=key_ints))


def hourly_blocks(hourly: tuple[float, ...] | np.ndarray) -> np.ndarray:
    """24 hourly values at hh:00 -> 96 blocks by linear interpolation, wrapping midnight."""
    x = np.arange(24, dtype=float)
    h = np.asarray(hourly, dtype=float)
    return np.interp(np.arange(BLOCKS_PER_DAY) / 4.0, np.append(x, 24.0), np.append(h, h[0]))


SHAPE_BLOCKS = np.stack([hourly_blocks(SHAPES[a]) for a in AREA_TYPES])   # (4, 96)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) of each run of True in a 1-D mask; end is exclusive."""
    m = np.concatenate([[False], mask.astype(bool), [False]])
    d = np.diff(m.astype(np.int8))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist(), strict=True))


@dataclass
class World:
    seed: int
    cfg: WorldConfig
    n: int
    ids: list[str]
    feeder: np.ndarray            # (n,) int
    pos: np.ndarray               # (n,) position along the feeder
    area: np.ndarray              # (n,) index into AREA_TYPES
    kva: np.ndarray               # (n,) 63 / 100 / 200
    i_fl: np.ndarray              # (n,) full-load current per phase (A)
    mccb_set: np.ndarray          # (n,) MCCB fixed setting (A)
    fuse_in: np.ndarray           # (n,) incoming fuse (A)
    fuse_tc_h: np.ndarray         # (n,) conventional time (h)
    n_circ: np.ndarray            # (n,) 2 or 3
    valid: np.ndarray             # (n, 3, 3) [dt, phase, circuit]
    rho: np.ndarray
    growth: np.ndarray
    w: np.ndarray                 # (n, 3) phase load shares
    c: np.ndarray                 # (n, 3, 3) circuit share within each phase
    badly_unbalanced: np.ndarray  # (n,) bool
    customers: np.ndarray         # (n,)
    n_cp: np.ndarray              # (n, 3, 3) customers per circuit-phase
    pv_kwp: np.ndarray
    metered: np.ndarray           # (n,) bool
    neighbours: list[list[tuple[int, str, float]]]   # (j, "tie" | "link", length km)
    exempt_feeder: int
    roster_order: tuple[int, ...]
    ctx: SystemContext
    days: int
    t0: int                       # first horizon block
    gap: np.ndarray               # (T,) bool, W
    shed: np.ndarray              # (n_feeders, T) bool, rostered shedding
    wext_f: np.ndarray            # (n_feeders, T) bool, W_ext
    demand: np.ndarray            # (n, 3, 3, T) float32, true circuit-phase current (A) before surge and outages
    net_kw: np.ndarray            # (n, days) float32, daily net energy (kWh) of the DT's customers
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def T(self) -> int:
        return self.demand.shape[-1]

    @property
    def area_names(self) -> list[str]:
        return [AREA_TYPES[i] for i in self.area]

    def shed_of(self, dts: np.ndarray | list[int]) -> np.ndarray:
        return self.shed[self.feeder[np.asarray(dts, dtype=int)]]

    def wext_of(self, dts: np.ndarray | list[int]) -> np.ndarray:
        return self.wext_f[self.feeder[np.asarray(dts, dtype=int)]]

    def fingerprint(self) -> str:
        h = hashlib.sha256()
        for a in (self.kva, self.w, self.c, self.n_cp, self.shed, self.demand[..., :: 97]):
            h.update(np.ascontiguousarray(a).tobytes())
        h.update(self.ctx.fingerprint().encode())
        return h.hexdigest()[:16]


def _largest_remainder(total: int, weights: np.ndarray) -> np.ndarray:
    if total <= 0 or weights.sum() <= 0:
        return np.zeros_like(weights)
    raw = total * weights / weights.sum()
    out = np.floor(raw)
    rem = int(total - out.sum())
    if rem > 0:
        order = np.argsort(-(raw - out), kind="stable")[:rem]
        out[order] += 1
    return out


def make_population(seed: int, cfg: WorldConfig) -> dict[str, Any]:
    """Network, customers and loading. Each group of draws has its own stream, so a sensitivity or control switch
    (coverage, balance, ties) changes only what it names: the 35% metered set is a subset of the 80% set, and a
    balanced world keeps the primary world's ratings, customers, topology and roster."""
    ra = rng(seed, "flex4-pop-assets")
    rl = rng(seed, "flex4-pop-loading")
    rs = rng(seed, "flex4-pop-shares")
    rc = rng(seed, "flex4-pop-customers")
    rp = rng(seed, "flex4-pop-pv")
    rm = rng(seed, "flex4-metering")
    rt = rng(seed, "flex4-pop-topology")
    rr = rng(seed, "flex4-pop-roster")
    n = cfg.n_feeders * cfg.dts_per_feeder
    feeder = np.repeat(np.arange(cfg.n_feeders), cfg.dts_per_feeder)
    pos = np.tile(np.arange(cfg.dts_per_feeder), cfg.n_feeders)
    area = np.empty(n, dtype=int)
    u_dom = ra.random(n)
    u_other = ra.random(n)
    for i in range(n):
        dom = AREA_TYPES.index(cfg.feeder_dominant[feeder[i]])
        if u_dom[i] < cfg.p_dominant:
            area[i] = dom
        else:
            others = [a for a in range(len(AREA_TYPES)) if a != dom]
            area[i] = others[min(len(others) - 1, int(u_other[i] * len(others)))]
    u_kva = ra.random(n)
    kva = np.empty(n, dtype=int)
    for i in range(n):
        cum = np.cumsum(cfg.area_param(cfg.rating_probs, AREA_TYPES[area[i]]))
        kva[i] = (63, 100, 200)[min(2, int(np.searchsorted(cum, u_kva[i] * cum[-1], side="right")))]
    spec = [LTDB_SPEC[int(k)] for k in kva]
    i_fl = np.array([s.i_fl for s in spec])
    mccb_set = np.array([s.mccb_set for s in spec])
    fuse_in = np.array([s.fuse_in for s in spec])
    fuse_tc_h = np.array([s.fuse_tc_h for s in spec])
    n_circ = np.array([s.n_circ for s in spec])
    valid = np.zeros((n, 3, 3), dtype=bool)
    for i in range(n):
        valid[i, :, : n_circ[i]] = True

    lo, hi = cfg.rho_bounds
    z_rho = rl.standard_normal(n)
    rho = np.clip(cfg.rho_med * cfg.rho_scale * np.exp(cfg.rho_sigma * z_rho), lo * cfg.rho_scale, hi)
    if cfg.rho_floor is not None:
        rho = np.maximum(rho, cfg.rho_floor)
    growth = rl.uniform(*cfg.growth, n)
    bad = rl.random(n) < cfg.bad_unbalanced_share
    if cfg.force_balanced:
        bad[:] = False
    w = np.empty((n, 3))
    c = np.zeros((n, 3, 3))
    for i in range(n):
        alpha = cfg.alpha_bad if bad[i] else cfg.area_param(cfg.alpha_phase, AREA_TYPES[area[i]])
        beta, conc = cfg.beta_circuit, cfg.per_phase_conc
        if cfg.force_balanced:
            alpha, beta, conc = 200.0, 200.0, 200.0
        w[i] = rs.dirichlet([alpha] * 3)
        k = int(n_circ[i])
        base = rs.dirichlet([beta] * k)
        for p in range(3):
            c[i, p, :k] = rs.dirichlet(conc * base + 1e-9)
    cpk = np.array([cfg.area_param(cfg.cust_per_kva, AREA_TYPES[a]) for a in area])
    customers = np.maximum(1, np.round(kva * cpk * np.exp(cfg.cust_sigma * rc.standard_normal(n)))).astype(int)
    n_cp = np.zeros((n, 3, 3))
    for i in range(n):
        share = (w[i][:, None] * c[i]).reshape(-1)
        n_cp[i] = _largest_remainder(int(customers[i]), share).reshape(3, 3)
    pv = np.zeros(n)
    pv_tab = dict(cfg.pv_kwp_per_kva)
    u_pv = rp.random(n)
    for i in range(n):
        a = AREA_TYPES[area[i]]
        if a in pv_tab:
            lo_pv, hi_pv = pv_tab[a]
            pv[i] = (lo_pv + (hi_pv - lo_pv) * u_pv[i]) * kva[i]
    metered = np.zeros(n, dtype=bool)
    metered[rm.permutation(n)[: round(cfg.metered_share * n)]] = True

    neighbours: list[list[tuple[int, str, float]]] = [[] for _ in range(n)]
    for f in range(cfg.n_feeders):
        idx = np.flatnonzero(feeder == f)
        for a_, b_ in itertools.pairwise(idx):
            spacing = rt.uniform(*cfg.spacing_km)
            tie = rt.random() < cfg.tie_prob
            if cfg.no_ties_or_links:
                continue
            kind = "tie" if tie else "link"
            length = 0.0 if tie else float(np.clip(cfg.link_factor * spacing, *cfg.link_km_bounds))
            neighbours[a_].append((int(b_), kind, length))
            neighbours[b_].append((int(a_), kind, length))
    exempt = int(rr.integers(cfg.n_feeders))
    order = [f for f in rr.permutation(cfg.n_feeders).tolist() if f != exempt]
    ids = [f"SYN-F{int(feeder[i]) + 1}-DT{int(pos[i]) + 1:02d}" for i in range(n)]
    return dict(n=n, ids=ids, feeder=feeder, pos=pos, area=area, kva=kva, i_fl=i_fl, mccb_set=mccb_set,
                fuse_in=fuse_in, fuse_tc_h=fuse_tc_h, n_circ=n_circ, valid=valid, rho=rho, growth=growth, w=w, c=c,
                badly_unbalanced=bad, customers=customers, n_cp=n_cp, pv_kwp=pv, metered=metered,
                neighbours=neighbours, exempt_feeder=exempt, roster_order=tuple(order))


def make_roster(ctx: SystemContext, n_feeders: int, exempt: int, order: tuple[int, ...],
                zero: bool) -> tuple[np.ndarray, np.ndarray]:
    """Rostered shedding (02 A2.3): each curtailment event sheds the next n feeders in rotation for the whole event."""
    days = ctx.deficit.shape[0]
    T = days * BLOCKS_PER_DAY
    gap = np.zeros(T, dtype=bool) if zero else ctx.gap_window.reshape(-1).copy()
    shed = np.zeros((n_feeders, T), dtype=bool)
    if zero:
        return gap, shed
    curt = (ctx.curtail > 0).reshape(-1)
    pool = ctx.pool_shed.reshape(-1)
    ptr = 0
    pool_n = len(order)
    for s, e in _runs(curt):
        k = min(pool_n, max(1, round(pool_n * float(pool[s:e].max()))))
        for j in range(k):
            shed[order[(ptr + j) % pool_n], s:e] = True
        ptr = (ptr + k) % pool_n
    _ = exempt
    return gap, shed


def make_wext(gap: np.ndarray, shed: np.ndarray, post_h: float) -> np.ndarray:
    """W_ext(f) = W plus the post_h hours after every end of a rostered shed of feeder f (02 A7)."""
    post = round(post_h / BLOCK_H)
    out = np.repeat(gap[None, :], shed.shape[0], axis=0)
    for f in range(shed.shape[0]):
        for _, e in _runs(shed[f]):
            out[f, e: e + post] = True
    return out


def make_loads(seed: int, cfg: WorldConfig, pop: dict[str, Any], ctx: SystemContext) -> tuple[np.ndarray, np.ndarray]:
    """True circuit-phase demand current (A) per 15-min block, and the DT's daily net energy (02 A2.2)."""
    r = rng(seed, "flex4-loads")
    n = pop["n"]
    days = ctx.demand.shape[0]
    dm = ctx.demand.mean(axis=1)
    z = (dm - dm.mean()) / dm.std() if dm.std() > 0 else np.zeros(days)
    a = np.empty((n, days))
    a[:, 0] = r.standard_normal(n)
    eps = r.standard_normal((n, days))
    for d in range(1, days):
        a[:, d] = cfg.phi_dt * a[:, d - 1] + np.sqrt(1 - cfg.phi_dt ** 2) * eps[:, d]
    f = np.exp(cfg.sigma_sys * z[None, :] + cfg.sigma_dt * a)
    dayno = np.arange(days) - cfg.history_days
    gf = (1.0 + pop["growth"][:, None]) ** (dayno[None, :] / 365.0)
    base = (pop["rho"][:, None, None] * (gf * f)[:, :, None] * SHAPE_BLOCKS[pop["area"]][:, None, :])  # (n,d,96)
    share = (3.0 * pop["w"][:, :, None] * pop["c"]).astype(np.float32)                                # (n,3,3)
    T = days * BLOCKS_PER_DAY
    amps = (base * pop["i_fl"][:, None, None]).reshape(n, T).astype(np.float32)                        # (n, T)
    net = share[:, :, :, None] * amps[:, None, None, :]                                                # (n,3,3,T)
    noise = r.standard_normal(net.shape, dtype=np.float32)
    noise *= np.float32(cfg.sigma_block)
    np.exp(noise, out=noise)
    net *= noise
    del noise
    pvk = (pop["pv_kwp"][:, None, None] * pv_shape()[None, None, :] * ctx.clearness[None, :, None])     # (n,d,96)
    pv_a = (pvk / (3.0 * V_PHASE_KV)).reshape(n, T).astype(np.float32)                                 # A per phase
    net -= share[:, :, :, None] * pv_a[:, None, None, :]
    net_kw_block = net.sum(axis=(1, 2)) * np.float32(V_PHASE_KV)                                       # (n, T) kW
    net_kwh_day = (net_kw_block.reshape(n, days, BLOCKS_PER_DAY) * BLOCK_H).sum(axis=2).astype(np.float32)
    np.abs(net, out=net)
    net *= pop["valid"][:, :, :, None]
    return net, net_kwh_day


def set_dt(pop: dict[str, Any], i: int, *, area: str | None = None, kva: int | None = None, **fields: Any) -> None:
    """Overwrite one DT of a population before its loads are drawn (designed scenarios and tests only; the
    registered runs never call this). Changing the rating also changes the LTDB devices and the circuits."""
    if area is not None:
        pop["area"][i] = AREA_TYPES.index(area)
    if kva is not None:
        sp = LTDB_SPEC[kva]
        pop["kva"][i], pop["i_fl"][i], pop["mccb_set"][i] = kva, sp.i_fl, sp.mccb_set
        pop["fuse_in"][i], pop["fuse_tc_h"][i], pop["n_circ"][i] = sp.fuse_in, sp.fuse_tc_h, sp.n_circ
        pop["valid"][i] = False
        pop["valid"][i, :, : sp.n_circ] = True
        k = sp.n_circ
        if not pop["c"][i, :, :k].any() or pop["c"][i, :, k:].any():
            pop["c"][i] = 0.0
            pop["c"][i, :, :k] = 1.0 / k
    for name, value in fields.items():
        pop[name][i] = value
    share = (pop["w"][i][:, None] * pop["c"][i]).reshape(-1)
    pop["n_cp"][i] = _largest_remainder(int(pop["customers"][i]), share).reshape(3, 3)


def build_world(seed: int, cfg: WorldConfig | None = None, post_restoration_h: float = 3.0,
                pop_hook: Callable[[dict[str, Any]], None] | None = None) -> World:
    """One synthetic subdivision. ``pop_hook`` may edit the population before the loads are drawn; it exists for the
    designed scenarios of the mission's section 13 and for tests, never for a registered run."""
    cfg = cfg or WorldConfig()
    days = cfg.history_days + cfg.horizon_days
    ctx = make_context(V2_CONTEXT, seed, days)
    pop = make_population(seed, cfg)
    if pop_hook is not None:
        pop_hook(pop)
    gap, shed = make_roster(ctx, cfg.n_feeders, pop["exempt_feeder"], pop["roster_order"], cfg.zero_context)
    wext = make_wext(gap, shed, post_restoration_h)
    demand, net_kwh = make_loads(seed, cfg, pop, ctx)
    return World(seed=seed, cfg=cfg, ctx=ctx, days=days, t0=cfg.history_days * BLOCKS_PER_DAY, gap=gap, shed=shed,
                 wext_f=wext, demand=demand, net_kw=net_kwh, **pop)
