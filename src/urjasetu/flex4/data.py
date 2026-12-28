"""Decision-time data (docs/phase4/02 A4). The cut-off is 00:00 IST on day 90. Nothing from the horizon is visible.

Missing values are NaN and are never treated as measured. Supply-off blocks (roster shed, fuse operated) are flagged
separately. A tripped MCCB is not flagged: the phase current simply drops, as it would on a real DT meter.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import AREA_TYPES, BLOCKS_PER_DAY, DATA_VARIANTS, PEAK_PERIOD_H, DataConfig
from .protection import TruthRun
from .world import World, rng


@dataclass
class Observations:
    variant: str
    lag_days: int
    cutoff_block: int                 # first block not available from DT meters
    metered: np.ndarray               # (n,) bool
    meter: np.ndarray                 # (n, 3, t0) float32, NaN where not usable
    meter_missing: np.ndarray         # (n, t0) bool: no reading (communication, lag or no meter)
    supply_off: np.ndarray            # (n, 3, t0) bool flag
    read_cp: np.ndarray               # (n, 3, 3) quarterly clamp reading (A)
    read_age_days: np.ndarray         # (n,) int
    read_block: np.ndarray            # (n,) block of day of the reading
    billed_kwh: np.ndarray            # (n,)
    complaints: list[tuple[int, int, int]]   # (dt, circuit or -1, block)
    complaint_count: np.ndarray       # (n,)
    roster_hist: np.ndarray           # (n_feeders, t0) bool
    gap_hist: np.ndarray              # (t0,) bool
    wext_hist: np.ndarray             # (n_feeders, t0) bool

    @property
    def t0(self) -> int:
        return self.meter.shape[-1]

    def valid_share(self, days: int) -> np.ndarray:
        """Share of usable DT-meter blocks in the last ``days`` available days (0 for unmetered DTs)."""
        lo = max(0, self.cutoff_block - days * BLOCKS_PER_DAY)
        ok = ~np.isnan(self.meter[:, 0, lo:self.cutoff_block])
        return ok.mean(axis=1) if ok.shape[1] else np.zeros(self.meter.shape[0])


def _missing_mask(world: World, truth: TruthRun, cfg: DataConfig) -> np.ndarray:
    model, share, _ = DATA_VARIANTS[cfg.variant]
    n, t0 = world.n, world.t0
    r = rng(world.seed, "flex4-missing", cfg.variant)
    if model == "none" or share <= 0:
        return np.zeros((n, t0), dtype=bool)
    u = r.random((n, t0))
    if model == "mcar":
        return u < share
    assert truth.hist.flows is not None
    total = truth.hist.flows.sum(axis=1)                                  # (n, t0)
    q = np.quantile(total, 1.0 - cfg.mnar_top_share, axis=1)
    top = total >= q[:, None]
    p_lo = share / (cfg.mnar_top_share * cfg.mnar_ratio + (1 - cfg.mnar_top_share))
    p_hi = min(1.0, cfg.mnar_ratio * p_lo)
    return u < np.where(top, p_hi, p_lo)


def quarterly_readings(world: World, truth: TruthRun, cfg: DataConfig) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """One clamp reading per circuit-phase, in the DT's peak period (02 A4). Common to every data variant."""
    r = rng(world.seed, "flex4-quarterly")
    n, hd = world.n, world.cfg.history_days
    read = np.zeros((n, 3, 3))
    age = np.zeros(n, dtype=int)
    bod = np.zeros(n, dtype=int)
    recent = r.random(n) < cfg.quarterly_recent_share
    days = r.integers(0, hd, n)
    old_age = r.integers(cfg.old_reading_days[0], cfg.old_reading_days[1] + 1, n)
    off = r.random(n)
    noise = r.standard_normal((n, 3, 3))
    assert truth.hist.supply_off is not None
    for i in range(n):
        a, b = PEAK_PERIOD_H[AREA_TYPES[world.area[i]]]
        blocks = np.arange(int(a * 4), int(b * 4))
        blk = int(blocks[int(off[i] * len(blocks))])
        d = int(days[i])
        if recent[i] and not cfg.all_readings_old:
            # the crew reads an energised DT: up to 3 h later the same evening if the supply is off
            t = d * BLOCKS_PER_DAY + blk
            for k in range(12):
                if t + k < world.t0 and not truth.hist.supply_off[i, :, t + k].any():
                    t += k
                    break
            read[i] = world.demand[i, :, :, t]
            age[i] = hd - d
            bod[i] = t % BLOCKS_PER_DAY
        else:
            # back-cast from a history day's load with the DT's growth (the reading is 91-180 days old)
            t = d * BLOCKS_PER_DAY + blk
            d_old = hd - int(old_age[i])
            read[i] = world.demand[i, :, :, t] * (1.0 + world.growth[i]) ** ((d_old - d) / 365.0)
            age[i] = int(old_age[i])
            bod[i] = blk
    read = read * (1.0 + cfg.clamp_noise * noise) * world.valid
    return np.maximum(read, 0.0), age, bod


def observe(world: World, truth: TruthRun, cfg: DataConfig | None = None) -> Observations:
    cfg = cfg or DataConfig()
    _, _, lag = DATA_VARIANTS[cfg.variant]
    n, t0 = world.n, world.t0
    assert truth.hist.flows is not None and truth.hist.supply_off is not None
    metered = world.metered.copy()
    miss = _missing_mask(world, truth, cfg)
    cutoff = t0 - lag * BLOCKS_PER_DAY
    miss[:, cutoff:] = True
    miss[~metered] = True
    r = rng(world.seed, "flex4-meter-noise")
    meter = truth.hist.flows * (1.0 + cfg.meter_noise * r.standard_normal(truth.hist.flows.shape)).astype(np.float32)
    meter = meter.astype(np.float32)
    meter[np.repeat(miss[:, None, :], 3, axis=1)] = np.nan
    meter[truth.hist.supply_off] = np.nan
    read, age, bod = quarterly_readings(world, truth, cfg)
    eff = np.array([dict(cfg.billing_eff)[AREA_TYPES[a]] for a in world.area])
    d0, d1 = cfg.billing_days
    billed = world.net_kw[:, d0: d1 + 1].sum(axis=1) * eff
    rc = rng(world.seed, "flex4-complaints")
    complaints: list[tuple[int, int, int]] = []
    for (i, _p, c, t) in truth.hist.events:
        if t < t0 and rc.random() < cfg.complaint_record_prob:
            complaints.append((i, c, t))
    count = np.zeros(n, dtype=int)
    for i, _, _ in complaints:
        count[i] += 1
    return Observations(variant=cfg.variant, lag_days=lag, cutoff_block=cutoff, metered=metered, meter=meter,
                        meter_missing=miss, supply_off=truth.hist.supply_off.copy(), read_cp=read,
                        read_age_days=age, read_block=bod, billed_kwh=billed, complaints=complaints,
                        complaint_count=count, roster_hist=world.shed[:, :t0].copy(), gap_hist=world.gap[:t0].copy(),
                        wext_hist=world.wext_f[:, :t0].copy())
