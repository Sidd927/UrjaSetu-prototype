"""Ranking methods (docs/phase4/02 A5). Every method sees only decision-time data (``Observations``) and the
network's static description (ratings, settings, topology, customers per DT). None reads the true loads, devices or
the horizon. A test perturbs the horizon and checks that every ranking is unchanged.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .actions import CORRECTIVE, Decision, decide, decision_cost
from .config import (
    AREA_TYPES,
    BLOCKS_PER_DAY,
    FUSE_X,
    GENERIC_SHAPE,
    MCCB_MIN_MULTIPLE,
    PEAK_PERIOD_H,
    ActionConfig,
    UrjaConfig,
)
from .data import Observations
from .protection import model_devices, simulate
from .world import World, hourly_blocks, rng

TRANSPARENT = ("Q", "B", "R", "S", "G", "H")
METHOD_LABELS = {
    "Q": "Quarterly peak-load review (inspired by the 2016 circular)",
    "B": "Billed energy per kVA (weak baseline)",
    "R": "Random",
    "S": "Simple rule: DT-meter peak loading, all hours",
    "G": "Simple rule: DT-meter peak loading, gap windows only",
    "H": "Event history (recorded complaints)",
    "U": "UrjaSetu (gap-aware twin, protection-aware, feasibility-aware)",
    "U-allhours": "Ablation: UrjaSetu without gap conditioning or surge",
    "U-risk": "Ablation: UrjaSetu risk list used as the visit plan",
    "O-stress": "Oracle: realised no-action gap CIH (upper bound, not deployable)",
    "O-benefit": "Oracle: realised avoided gap CIH (upper bound, not deployable)",
}


def order_by(score: np.ndarray, *ties: np.ndarray) -> np.ndarray:
    """Indices sorted by score (high first), then each tie-breaker (high first), then index."""
    n = len(score)
    keys = [np.arange(n)] + [-np.asarray(t, dtype=float) for t in reversed(ties)] + [-np.asarray(score, dtype=float)]
    return np.lexsort(keys)


@dataclass
class Ranking:
    method: str
    risk_order: np.ndarray
    visit_order: np.ndarray
    score: np.ndarray
    extra: dict[str, Any] = field(default_factory=dict)


def _window(obs: Observations, days: int) -> tuple[int, int]:
    return max(0, obs.cutoff_block - days * BLOCKS_PER_DAY), obs.cutoff_block


def score_q(world: World, obs: Observations) -> tuple[np.ndarray, np.ndarray]:
    phase = obs.read_cp.sum(axis=2)
    s = phase.max(axis=1) / world.i_fl
    imb = phase.max(axis=1) / np.maximum(phase.mean(axis=1), 1e-9)
    return s, imb


def score_s(world: World, obs: Observations, gap_only: bool = False) -> np.ndarray:
    lo, hi = _window(obs, 28)
    win = obs.meter[:, :, lo:hi]
    allnan = np.isnan(win).all(axis=1)
    maxp = np.where(allnan, np.nan, np.nanmax(np.where(np.isnan(win), -np.inf, win), axis=1))   # (n, L)
    share = (~np.isnan(maxp)).mean(axis=1) if maxp.shape[1] else np.zeros(world.n)
    if gap_only:
        mask = obs.wext_hist[world.feeder][:, lo:hi]
        maxp = np.where(mask, maxp, np.nan)
    nvalid = (~np.isnan(maxp)).sum(axis=1)
    p99 = np.full(world.n, np.nan)
    ok = nvalid > 0
    if ok.any():
        p99[ok] = np.nanpercentile(maxp[ok], 99, axis=1)
    q, _ = score_q(world, obs)
    use = obs.metered & (share >= 0.5) & (nvalid >= (20 if gap_only else 1))
    return np.where(use, p99 / world.i_fl, q)


def baseline_ranking(method: str, world: World, obs: Observations) -> Ranking:
    if method == "Q":
        s, imb = score_q(world, obs)
        o = order_by(s, imb)
    elif method == "B":
        s = obs.billed_kwh / world.kva
        o = order_by(s)
    elif method == "R":
        s = np.zeros(world.n)
        o = rng(world.seed, "flex4-random-ranking").permutation(world.n)
        s[o] = np.arange(world.n, 0, -1)
    elif method == "S":
        s = score_s(world, obs)
        o = order_by(s)
    elif method == "G":
        s = score_s(world, obs, gap_only=True)
        o = order_by(s)
    elif method == "H":
        s = obs.complaint_count.astype(float)
        o = order_by(s, score_s(world, obs))
    else:
        raise ValueError(method)
    return Ranking(method=method, risk_order=o, visit_order=o, score=s)


# --------------------------------------------------------------------------------------------------- UrjaSetu
@dataclass
class UrjaModel:
    """UrjaSetu's estimates for every DT (the watch-list card fields)."""

    p_event: np.ndarray           # P(gap-window protection event in 30 days)
    consequence: np.ndarray       # expected gap CIH
    p_any: np.ndarray             # P(any local event, all hours), from the same twin
    confidence: np.ndarray        # 0 Low, 1 Medium, 2 High
    valid_share: np.ndarray
    reasons: list[list[str]]
    decisions: list[Decision]
    avoided_hat: np.ndarray       # expected avoided gap CIH of the predicted action
    est_snap: np.ndarray          # (n, 3, 3) estimated peak-period circuit-phase current
    est_phase_p95: np.ndarray     # (n, 3)
    gap_exposure: np.ndarray      # share of the DT's estimated top-decile load blocks inside W_ext
    restorations_30d: np.ndarray  # rostered restorations of the DT's feeder in the last 30 days
    complaints: np.ndarray        # recorded local interruptions in days 0-89 (decision-time data)
    tie_complaints: bool = True   # risk-list tie-break (development change D-3)

    def risk_order(self, allhours: bool = False) -> np.ndarray:
        """The risk list: P(event) (P(any event) for the all-hours ablation), ties by recorded complaints when
        ``tie_complaints``, then by expected consequence."""
        pr = self.p_any if allhours else self.p_event
        if self.tie_complaints:
            return order_by(pr, self.complaints.astype(float), self.consequence)
        return order_by(pr, self.consequence)


def uncensor(raw: np.ndarray, s_hat: np.ndarray, mccb_set: np.ndarray, ucfg: UrjaConfig) -> tuple[np.ndarray,
                                                                                                 np.ndarray]:
    """Reconstruct the demand behind a DT meter's censored blocks (development change D-2).

    The meter reads the sum of the in-service circuits of a phase. When circuit c of phase p trips, the reading falls
    to (1 - s_pc) x the demand, where s_pc is the circuit's share from the quarterly reading. A run starts at a step
    down (block t over block t-1) within ``step_tol`` of (1 - s_pc), for a circuit with s_pc >= ``step_min_share``
    whose estimated current before the step was >= ``step_hot`` x its MCCB setting: a trip needs an overloaded
    circuit. The run's blocks are read as x / (1 - s_pc). It ends at a step up of at least ``step_up_frac`` of the
    expected jump, at a missing block, or after ``step_cap_blocks``. Returns the reconstructed currents and the mask
    of reconstructed blocks. Uses decision-time data only."""
    n, _, T = raw.shape
    out = raw.copy()
    mask = np.zeros(raw.shape, dtype=bool)
    cens = np.zeros((n, 3), dtype=bool)
    lost = np.zeros((n, 3))
    age = np.zeros((n, 3), dtype=int)
    sset = mccb_set[:, None, None]
    cand = 1.0 - s_hat
    usable = s_hat >= ucfg.step_min_share
    for t in range(1, T):
        x, xp = raw[:, :, t], raw[:, :, t - 1]
        ok = ~np.isnan(x) & ~np.isnan(xp)
        xp0 = np.nan_to_num(xp)
        r = np.where(ok, x / np.maximum(xp0, 1e-6), np.nan)
        age = age + cens
        jump = 1.0 + ucfg.step_up_frac * lost / np.maximum(1.0 - lost, 1e-6)
        up = cens & (np.isnan(x) | (ok & (r >= jump)) | (age >= ucfg.step_cap_blocks))
        cens = cens & ~up
        err = np.abs(r[:, :, None] - cand)
        hot = s_hat * xp0[:, :, None] >= ucfg.step_hot * sset
        match = usable & hot & (err <= ucfg.step_tol) & ok[:, :, None]
        new = match.any(axis=2) & ~cens
        best = np.argmin(np.where(match, err, np.inf), axis=2)
        sb = np.take_along_axis(s_hat, best[:, :, None], axis=2)[:, :, 0]
        lost = np.where(new, sb, lost)
        age = np.where(new, 0, age)
        cens = cens | new
        mask[:, :, t] = cens
        out[:, :, t] = np.where(cens, x / np.maximum(1.0 - lost, 1e-6), x)
    return out, mask


def _profiles(world: World, obs: Observations, ucfg: UrjaConfig) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """Per-phase daily profiles (n, 3, P, 96) over the last P available days, for the twin only.

    A DT meter reads low while one of its circuits is tripped: the phase current just drops (A4). Such blocks are
    censored, not measured load:
    - runs that match a tripped circuit are reconstructed (``uncensor``, D-2);
    - the blocks after a recorded complaint that the reconstruction did not detect are masked
      (``complaint_mask_blocks``);
    - blocks where a phase reads below ``drop_ratio`` x its own high reference for that block of day (the
      ``drop_ref_pct`` percentile over the pool), where that reference is at least half a circuit's MCCB setting, are
      masked.
    Masked and missing blocks are imputed from the DT's block-of-day median over the remaining days, else from the
    reference. The valid share (data availability, before censoring) is reported as confidence. DTs without enough
    data get an area shape from metered DTs of the same area type, scaled to their quarterly reading."""
    n = world.n
    cut_day = obs.cutoff_block // BLOCKS_PER_DAY
    P = min(ucfg.day_pool, cut_day)
    d0 = cut_day - P
    raw = obs.meter[:, :, d0 * BLOCKS_PER_DAY: cut_day * BLOCKS_PER_DAY].astype(float).copy()
    valid_share = (~np.isnan(raw[:, 0])).mean(axis=1)
    detected: np.ndarray = np.zeros((n, raw.shape[-1]), dtype=bool)        # (n, T) reconstructed on any phase
    if ucfg.uncensor:
        raw, rec = uncensor(raw, _shares(obs, world.valid), world.mccb_set, ucfg)
        detected = np.asarray(rec.any(axis=1))
    for (dt_c, _c, t) in obs.complaints:
        lt = t - d0 * BLOCKS_PER_DAY
        if 0 <= lt < raw.shape[-1] and not detected[dt_c, lt: lt + 3].any():
            raw[dt_c, :, lt: lt + ucfg.complaint_mask_blocks] = np.nan
    raw = raw.reshape(n, 3, P, BLOCKS_PER_DAY)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        ref = np.nanpercentile(raw, ucfg.drop_ref_pct, axis=2)                 # (n, 3, 96)
        hot = ref >= 0.5 * world.mccb_set[:, None, None]
        drop = hot[:, :, None, :] & (raw < ucfg.drop_ratio * ref[:, :, None, :])
        raw = np.where(drop, np.nan, raw)
        med = np.nanmedian(raw, axis=2)                                         # (n, 3, 96)
        overall = np.nanmedian(raw.reshape(n, 3, -1), axis=2)                  # (n, 3)
    med = np.where(np.isnan(med), ref, med)
    med = np.where(np.isnan(med), overall[:, :, None], med)
    good = obs.metered & (valid_share >= ucfg.min_valid_share)
    prof = np.zeros_like(raw)
    prof[good] = np.where(np.isnan(raw[good]), med[good][:, :, None, :], raw[good])
    prof = np.nan_to_num(prof, nan=0.0)
    # area shapes from DTs with good data: total profile normalised by its own 95th percentile
    tot = prof.sum(axis=1)                                                   # (n, P, 96)
    p95 = np.percentile(tot.reshape(n, -1), 95, axis=1)
    norm = np.where(p95[:, None, None] > 0, tot / np.maximum(p95, 1e-9)[:, None, None], 0.0)
    shapes = {}
    allgood = np.flatnonzero(good)
    for a in range(len(AREA_TYPES)):
        sel = np.flatnonzero(good & (world.area == a))
        if len(sel):
            shapes[a] = norm[sel].mean(axis=0)
        elif len(allgood):
            shapes[a] = norm[allgood].mean(axis=0)
        else:
            shapes[a] = np.tile(hourly_blocks(GENERIC_SHAPE), (P, 1))
    rp = obs.read_cp.sum(axis=2)                                             # (n, 3)
    for i in np.flatnonzero(~good):
        sh = shapes[int(world.area[i])]
        at = float(sh[:, int(obs.read_block[i])].mean())
        scale = rp[i] / max(at, 1e-6)
        prof[i] = sh[None, :, :] * scale[:, None, None]
    return prof, valid_share, good, P


def _shares(obs: Observations, valid: np.ndarray) -> np.ndarray:
    tot = obs.read_cp.sum(axis=2, keepdims=True)
    nv = valid.sum(axis=2, keepdims=True)
    eq = valid / np.maximum(nv, 1)
    s = np.divide(obs.read_cp, tot, out=eq.astype(float).copy(), where=tot > 1e-9)
    return np.where(valid, s, 0.0)


def _replay_shares(seed: int, s: np.ndarray, valid: np.ndarray, age: np.ndarray, ucfg: UrjaConfig,
                   R: int) -> np.ndarray:
    """Dirichlet perturbation of the reading's circuit shares; concentration halves every halflife days of age."""
    r = rng(seed, "flex4-urja-shares")
    n = s.shape[0]
    kappa = ucfg.kappa0 * 0.5 ** (age / ucfg.kappa_halflife_days)
    out = np.zeros((R, n, 3, 3))
    g = r.standard_gamma(np.maximum(kappa[None, :, None, None] * s[None], 1e-3) * valid[None] + 1e-9,
                         size=(R, n, 3, 3))
    g = g * valid[None]
    out = g / np.maximum(g.sum(axis=3, keepdims=True), 1e-12)
    return np.where(valid[None], out, 0.0)


def _twin(world: World, obs: Observations, prof: np.ndarray, shares_r: np.ndarray, didx: np.ndarray,
          dts: np.ndarray, reps: np.ndarray, ucfg: UrjaConfig, mods: dict[str, Any] | None = None) -> Any:
    """Simulate replay instances (reps[i], dts[i]) for 30 days with UrjaSetu's assumed devices."""
    H = world.cfg.horizon_days * BLOCKS_PER_DAY
    P = prof.shape[2]
    # the profile pool ends at the DT-meter cut-off: take the roster and gap history of the same days
    cut_day = obs.cutoff_block // BLOCKS_PER_DAY
    sl = slice((cut_day - P) * BLOCKS_PER_DAY, cut_day * BLOCKS_PER_DAY)
    shed_pool = obs.roster_hist[:, sl].reshape(-1, P, BLOCKS_PER_DAY)
    wext_pool = obs.wext_hist[:, sl].reshape(-1, P, BLOCKS_PER_DAY)
    fe = world.feeder[dts]
    dsel = didx[reps]                                                         # (A, 30)
    shed = shed_pool[fe[:, None], dsel].reshape(len(dts), H)
    wext = (np.ones_like(shed) if ucfg.allhours else wext_pool[fe[:, None], dsel].reshape(len(dts), H))
    dev = model_devices(world.mccb_set[dts], world.fuse_in[dts], world.fuse_tc_h[dts], world.i_fl[dts], ucfg.regime,
                        1.0 if ucfg.allhours else ucfg.surge_k, ucfg.surge_tau_min, 2.0, 19.0 / 6.0)
    sh = shares_r[reps, dts]                                                  # (A, 3, 3)
    ar3 = np.arange(3)
    m: dict[str, Any] = mods or {}
    t_start: Any = m.get("t_start")
    rb: Any = m.get("rebalance")
    sig: Any = m.get("sigma")
    cst: Any = m.get("cstar")
    recv_of: Any = m.get("recv_donor")     # for receiver instances: the donor instance index, else -1
    crr: Any = m.get("crecv")
    valid = world.valid[dts]
    eta: float = m.get("eta", 0.7)

    def f(t: int) -> np.ndarray:
        j, b = t // BLOCKS_PER_DAY, t % BLOCKS_PER_DAY
        ip = prof[dts[:, None], ar3[None, :], dsel[:, j][:, None], b]          # (A, 3)
        cur = sh * ip[:, :, None]
        if t_start is None:
            return cur
        on = t >= t_start
        if rb is not None and (on & rb).any():
            k = on & rb
            ipk = ip[k]
            ip2 = ipk + eta * (ipk.mean(axis=1, keepdims=True) - ipk)
            s2 = np.where(valid[k], sh[k] + eta * (1.0 / np.maximum(valid[k].sum(axis=2, keepdims=True), 1) - sh[k]),
                          0.0)
            cur[k] = s2 * ip2[:, :, None]
        if sig is not None and (on & (sig > 0)).any():
            base = cur.copy()
            k = np.flatnonzero(on & (sig > 0) & (recv_of < 0))
            if len(k):
                cur[k, :, cst[k]] = base[k, :, cst[k]] * (1.0 - sig[k])[:, None]
            kr = np.flatnonzero(on & (recv_of >= 0))
            if len(kr):
                dn = recv_of[kr]
                cur[kr, :, crr[kr]] = base[kr, :, crr[kr]] + sig[kr][:, None] * base[dn, :, cst[dn]]
        return cur

    ncp: np.ndarray = m["ncp"]
    return simulate(f, H, 0, dev, ncp, valid, shed, wext, lean=True)


def urja_model(world: World, obs: Observations, ucfg: UrjaConfig, acfg: ActionConfig) -> UrjaModel:
    n = world.n
    R = ucfg.replays
    prof, valid_share, _good, P = _profiles(world, obs, ucfg)
    valid = world.valid
    s_hat = _shares(obs, valid)
    shares_r = _replay_shares(world.seed, s_hat, valid, obs.read_age_days.astype(float), ucfg, R)
    didx = rng(world.seed, "flex4-urja-replays").integers(0, P, size=(R, world.cfg.horizon_days))
    # customers per circuit-phase, estimated from customers per DT and the estimated load shares
    ph_mean = prof.mean(axis=(2, 3))
    w_hat = ph_mean / np.maximum(ph_mean.sum(axis=1, keepdims=True), 1e-9)
    ncp_hat = world.customers[:, None, None] * w_hat[:, :, None] * s_hat
    # prune instances that cannot operate a device even with the full assumed surge
    ksurge = 1.0 if ucfg.allhours else ucfg.surge_k
    maxI = prof.max(axis=(2, 3))                                             # (n, 3)
    bound = shares_r * maxI[None, :, :, None] * ksurge                        # (R, n, 3, 3)
    can_m = (bound >= MCCB_MIN_MULTIPLE * world.mccb_set[None, :, None, None]).any(axis=(2, 3))
    can_f = (maxI * ksurge >= FUSE_X[ucfg.regime] * world.fuse_in[:, None]).any(axis=1)
    active = can_m | can_f[None, :]
    reps, dts = np.nonzero(active)
    y0 = np.zeros((R, n), dtype=bool)
    c0 = np.zeros((R, n))
    a0 = np.zeros((R, n), dtype=bool)
    if len(dts):
        out = _twin(world, obs, prof, shares_r, didx, dts, reps, ucfg, {"ncp": ncp_hat[dts]})
        y0[reps, dts] = out.y_gap
        c0[reps, dts] = out.cih_gap
        a0[reps, dts] = out.y_any
    p_event = y0.mean(axis=0)
    cons = c0.mean(axis=0)
    p_any = a0.mean(axis=0)
    # estimated peak-period snapshot (what a visit is expected to measure) and decisions on it
    est_snap = np.zeros((n, 3, 3))
    est_p95 = np.percentile(prof.reshape(n, 3, -1), 95, axis=2)
    for i in range(n):
        a, b = PEAK_PERIOD_H[AREA_TYPES[world.area[i]]]
        blk = np.arange(int(a * 4), int(b * 4))
        ip = np.median(prof[i][:, :, blk].reshape(3, -1), axis=1)
        est_snap[i] = ip[:, None] * s_hat[i]
    decisions = [decide(i, est_snap[i], world, obs, acfg) for i in range(n)]
    # expected benefit of the predicted action, in the twin
    avoided = np.zeros(n)
    act = [i for i in range(n) if decisions[i].kind in CORRECTIVE]
    if act:
        lead_mean = {"rebalance": np.mean(acfg.lead_rebalance), "tie": np.mean(acfg.lead_tie),
                     "link": np.mean(acfg.lead_link)}
        inst: list[tuple[int, int, int, bool, float, int, int, int]] = []
        donor_pos: dict[tuple[int, int], int] = {}
        for i in act:
            d = decisions[i]
            start = int((ucfg.expected_visit_day + lead_mean[d.kind]) * BLOCKS_PER_DAY + 48)
            for r in range(R):
                donor_pos[(i, r)] = len(inst)
                inst.append((i, r, start, d.kind == "rebalance", d.share if d.kind != "rebalance" else 0.0,
                             max(d.circuit, 0), -1, 0))
            if d.kind in ("tie", "link"):
                for r in range(R):
                    inst.append((d.receiver, r, start, False, d.share, 0, donor_pos[(i, r)], d.recv_circuit))
        cols = list(zip(*inst, strict=True))
        inst_dt, inst_r, ts, rbm, sg, cs, rd, cr = (list(c) for c in cols)
        dts1 = np.array(inst_dt)
        reps1 = np.array(inst_r)
        ts_arr = np.array(ts)
        mods = {"t_start": ts_arr, "rebalance": np.array(rbm), "sigma": np.array(sg), "cstar": np.array(cs),
                "recv_donor": np.array(rd), "crecv": np.array(cr), "ncp": ncp_hat[dts1], "eta": acfg.rebalance_eta}
        out1 = _twin(world, obs, prof, shares_r, didx, dts1, reps1, ucfg, mods)
        for i in act:
            d = decisions[i]
            ii = np.array([donor_pos[(i, r)] for r in range(R)])
            gain = (c0[np.arange(R), i] - out1.cih_gap[ii]).mean()
            if d.kind in ("tie", "link"):
                jj = np.flatnonzero(np.array(rd) >= 0)
                jj = jj[np.isin(np.array(rd)[jj], ii)]
                gain += (c0[np.arange(R), d.receiver] - out1.cih_gap[jj]).mean()
            avoided[i] = gain
    # confidence and reasons
    age = obs.read_age_days
    conf = np.ones(n, dtype=int)
    conf[obs.metered & (valid_share >= ucfg.conf_high_valid) & (age <= ucfg.conf_fresh_days)] = 2
    conf[((~obs.metered) | (valid_share < ucfg.conf_low_valid)) & (age > ucfg.conf_fresh_days)] = 0
    t0 = obs.roster_hist.shape[1]
    rest = np.zeros(n, dtype=int)
    for f in range(obs.roster_hist.shape[0]):
        sh = obs.roster_hist[f, t0 - 30 * BLOCKS_PER_DAY: t0].astype(np.int8)
        rest[world.feeder == f] = int(((sh[:-1] == 1) & (sh[1:] == 0)).sum())
    tot = prof.sum(axis=1).reshape(n, -1)
    thr = np.percentile(tot, 90, axis=1)
    cut_day = obs.cutoff_block // BLOCKS_PER_DAY
    wpool = obs.wext_hist[:, (cut_day - P) * BLOCKS_PER_DAY: cut_day * BLOCKS_PER_DAY]
    expo = np.array([float(wpool[world.feeder[i]][tot[i] >= thr[i]].mean()) for i in range(n)])
    reasons = [_reasons(i, world, obs, est_snap[i], est_p95[i], s_hat[i], p_event[i], R, conf[i], valid_share[i],
                        expo[i], rest[i], decisions[i]) for i in range(n)]
    return UrjaModel(p_event=p_event, consequence=cons, p_any=p_any, confidence=conf, valid_share=valid_share,
                     reasons=reasons, decisions=decisions, avoided_hat=avoided, est_snap=est_snap,
                     est_phase_p95=est_p95, gap_exposure=expo, restorations_30d=rest,
                     complaints=obs.complaint_count.copy(), tie_complaints=ucfg.tie_complaints)


def _reasons(i: int, world: World, obs: Observations, snap: np.ndarray, p95: np.ndarray, s: np.ndarray, p: float,
             R: int, conf: int, vs: float, expo: float, rest: int, dec: Decision) -> list[str]:
    out = []
    setv, ifl = float(world.mccb_set[i]), float(world.i_fl[i])
    k = int(world.n_circ[i])
    cpmax = float((p95[:, None] * s).max() / setv)
    if cpmax >= 0.9:
        out.append(f"CIRCUIT_NEAR_SETTING: estimated circuit-phase peak {cpmax:.0%} of its MCCB setting")
    if p95.max() / ifl >= 0.95:
        out.append(f"DT_NEAR_RATING: estimated phase peak {p95.max() / ifl:.0%} of full-load current")
    if p95.max() / max(p95.mean(), 1e-9) >= 1.2:
        out.append(f"PHASE_IMBALANCE: highest phase {p95.max() / max(p95.mean(), 1e-9):.2f}x the mean")
    if s[:, :k].max() >= (0.6 if k == 2 else 0.45):
        out.append(f"UNEVEN_CIRCUITS: one circuit carries {s[:, :k].max():.0%} of a phase")
    if expo >= 0.5:
        out.append(f"GAP_COINCIDENT_PEAK: {expo:.0%} of its top-decile load falls in gap or post-restoration windows")
    if rest >= 3 and p > 0:
        out.append(f"RESTORATION_SURGE_EXPOSURE: feeder restored after rostered shedding {rest} times in 30 days")
    if obs.complaint_count[i] > 0:
        out.append(f"RECENT_COMPLAINTS: {int(obs.complaint_count[i])} recorded local interruptions in 90 days")
    if conf == 0 or vs < 0.7:
        out.append(f"DATA_GAPS: {vs:.0%} of DT-meter blocks usable; confidence widened" if obs.metered[i]
                   else "NO_DT_METER: estimate from the quarterly reading and area shape")
    if obs.read_age_days[i] > 90:
        out.append(f"STALE_READING: last circuit reading {int(obs.read_age_days[i])} days old")
    out.append(f"TWIN: {round(p * R)} of {R} replays had a gap-window protection operation")
    if dec.kind in CORRECTIVE or dec.kind == "augment":
        out.append(f"LIKELY_ACTION: {dec.kind} ({dec.note})")
    return out


def greedy_plan(benefit: np.ndarray, cost: np.ndarray, fill: np.ndarray, acfg: ActionConfig,
                tie: np.ndarray | None = None) -> np.ndarray:
    """Visit first the DTs with the largest expected benefit whose corrective cost fits the remaining budget, up to K
    of them; fill the remaining visits in ``fill`` order. Returns a full order of every DT."""
    order = order_by(benefit, tie) if tie is not None else order_by(benefit)
    sel: list[int] = []
    rem = acfg.budget
    for i in order:
        if len(sel) >= acfg.k or benefit[i] <= 1e-9:
            break
        if cost[i] <= rem + 1e-9:
            sel.append(int(i))
            rem -= float(cost[i])
    chosen = set(sel)
    return np.array(sel + [int(i) for i in fill if int(i) not in chosen], dtype=int)


def predicted_costs(decisions: list[Decision], acfg: ActionConfig) -> np.ndarray:
    return np.array([decision_cost(d.kind, d.length_km, acfg.costs) for d in decisions])


def urja_visit_order(m: UrjaModel, acfg: ActionConfig, allhours: bool = False) -> np.ndarray:
    """U's visit plan for a K, budget and cost table: expected avoided gap CIH of the predicted action, ties by
    P(event); remaining visits in risk order (02 A5)."""
    pr = m.p_any if allhours else m.p_event
    risk = m.risk_order(allhours)
    return greedy_plan(m.avoided_hat, predicted_costs(m.decisions, acfg), risk, acfg, tie=pr)


def urja_ranking(world: World, obs: Observations, ucfg: UrjaConfig, acfg: ActionConfig,
                 name: str = "U") -> tuple[Ranking, UrjaModel]:
    m = urja_model(world, obs, ucfg, acfg)
    pr = m.p_any if ucfg.allhours else m.p_event
    risk = m.risk_order(ucfg.allhours)
    visit = urja_visit_order(m, acfg, allhours=ucfg.allhours)
    return Ranking(method=name, risk_order=risk, visit_order=visit, score=pr), m


def oracle_rankings(base_gap: np.ndarray, base_all: np.ndarray, benefit: np.ndarray, decisions: list[Decision],
                    acfg: ActionConfig) -> tuple[Ranking, Ranking]:
    stress = order_by(base_gap, base_all)
    ob = oracle_benefit_order(benefit, decisions, stress, base_gap, acfg)
    return (Ranking("O-stress", stress, stress, base_gap.astype(float)),
            Ranking("O-benefit", ob, ob, benefit.astype(float)))


def oracle_benefit_order(benefit: np.ndarray, decisions: list[Decision], stress: np.ndarray, base_gap: np.ndarray,
                         acfg: ActionConfig) -> np.ndarray:
    return greedy_plan(benefit, predicted_costs(decisions, acfg), stress, acfg, tie=base_gap)
