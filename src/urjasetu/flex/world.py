"""Exogenous SYNTHETIC world for one (scenario, seed): households, demand, faults and behaviour draws.

Everything here is drawn from named, seeded streams, so every arm of a paired comparison sees byte-identical inputs
(common random numbers). Each household attribute is drawn from a *uniform* first and thresholded afterwards, so
changing a share (ownership, enrolment, reachability) nests the populations instead of re-drawing them: the homes
enrolled at 20% are a subset of the homes enrolled at 40%.

Household load shapes, battery sizes, charger ratings and efficiencies follow the Stage-5 lab (``lab/synth.py``,
synth-1.0; docs/MODEL_AND_ASSUMPTIONS.md §2) so the two engines stay comparable; the climate is a stylised Maharashtra
September (monsoon tail) instead of the lab's Jaipur-like summer. None of it is calibrated to a real feeder.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np

from .config import BLOCKS_PER_DAY, SEGMENTS, FlexScenario
from .context import SystemContext, _stream, hourly_to_blocks, make_context

WORLD_VERSION = "flex-world-1.0"

# Non-AC household load shapes, kW at scale 1.0 (SYNTHETIC; identical to lab synth-1.0)
_SHAPES_KW = {
    "LOW": [0.10, 0.09, 0.09, 0.09, 0.10, 0.14, 0.22, 0.24, 0.18, 0.14, 0.13, 0.13,
            0.14, 0.14, 0.14, 0.15, 0.18, 0.24, 0.34, 0.40, 0.42, 0.38, 0.28, 0.16],
    "MIDDLE": [0.16, 0.14, 0.13, 0.13, 0.15, 0.24, 0.40, 0.45, 0.35, 0.28, 0.26, 0.26,
               0.27, 0.27, 0.27, 0.29, 0.34, 0.44, 0.60, 0.70, 0.72, 0.66, 0.48, 0.28],
    "HIGHER": [0.25, 0.22, 0.20, 0.20, 0.22, 0.35, 0.60, 0.70, 0.55, 0.45, 0.42, 0.42,
               0.44, 0.44, 0.44, 0.46, 0.55, 0.70, 0.90, 1.00, 1.02, 0.95, 0.70, 0.42],
}
SHAPE_BLOCKS = np.stack([hourly_to_blocks(np.array(_SHAPES_KW[s])) for s in SEGMENTS])  # (3, 96)
_FAN_KW_PER_C = np.array([0.006, 0.009, 0.010])
_AC_SHARE = np.array([0.03, 0.25, 0.70])
_AC_HOUR_FACTOR = hourly_to_blocks(np.array(
    [1.0, 1.0, 1.0, 1.0, 1.0, 0.9, 0.4, 0.2, 0.2, 0.3, 0.4, 0.5,
     0.5, 0.5, 0.5, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 1.0, 1.0, 1.0]))
_FRIDGE_KW = np.array([0.0, 0.06, 0.08])
_DT_TILT = [(0.65, 0.28, 0.07), (0.5, 0.35, 0.15), (0.45, 0.37, 0.18), (0.35, 0.40, 0.25)]
_TEMP_SHAPE = hourly_to_blocks(np.array(
    [0.12, 0.08, 0.05, 0.02, 0.0, 0.02, 0.10, 0.25, 0.42, 0.58, 0.72, 0.84,
     0.93, 0.98, 1.0, 0.97, 0.90, 0.78, 0.62, 0.48, 0.36, 0.27, 0.20, 0.15]))
_NIGHT_BLOCKS = np.r_[0:24, 72:96]  # 18:00-06:00, used for the readiness estimate


@dataclass(frozen=True)
class Fleet:
    """Static household attributes (truth), length H. SYNTHETIC."""

    hh_id: list[str]
    dt: np.ndarray
    segment: np.ndarray
    has_inverter: np.ndarray
    enrolled: np.ndarray       # consented and connected through a (simulated) OEM channel
    medical: np.ndarray        # exempt: never deferred or held
    reachable: np.ndarray      # reachable by SMS/IVR (advisory)
    lfp: np.ndarray
    nominal_kwh: np.ndarray
    soh: np.ndarray            # true state of health (hidden from the policy)
    charger_kw: np.ndarray
    eta_chg: np.ndarray
    eta_inv: np.ndarray
    cutoff: np.ndarray         # low-voltage cut-off as a fraction of capacity
    float_kw: np.ndarray
    inverter_kw: np.ndarray
    backed_share: np.ndarray
    critical_kw: np.ndarray    # essential load (fan + light) that must stay on
    scale: np.ndarray
    ac_units: np.ndarray

    @property
    def n(self) -> int:
        return len(self.hh_id)

    @property
    def capacity_kwh(self) -> np.ndarray:
        return self.nominal_kwh * self.soh


def make_fleet(sc: FlexScenario) -> Fleet:
    f, fd = sc.fleet, sc.feeder
    rng = _stream(sc.seed, "fleet")
    n_dt, per = fd.n_transformers, fd.homes_per_transformer
    H = n_dt * per
    # Fixed-count draws first (independent of every share parameter), thresholds afterwards.
    u_seg, u_own, u_enrol, u_med, u_reach = (rng.random(H) for _ in range(5))
    u_lfp, u_size, u_ac, u_ac2 = (rng.random(H) for _ in range(4))
    z_soh, z_scale = rng.standard_normal(H), rng.standard_normal(H)
    u_backed = rng.random(H)

    dt = np.repeat(np.arange(n_dt), per)
    base_mix = np.array(f.segment_mix, dtype=float)
    segment = np.empty(H, dtype=np.int64)
    for d in range(n_dt):
        mix = 0.5 * base_mix / base_mix.sum() + 0.5 * np.array(_DT_TILT[d % len(_DT_TILT)])
        cum = np.cumsum(mix / mix.sum())
        sl = slice(d * per, (d + 1) * per)
        segment[sl] = np.searchsorted(cum, u_seg[sl], side="right").clip(0, 2)
    has_inv = u_own < np.array(f.inverter_ownership)[segment]
    enrolled = has_inv & (u_enrol < f.enrolled_share)
    medical = u_med < f.medical_share
    reachable = u_reach < f.reachable_share
    lfp = has_inv & (u_lfp < f.lfp_share)

    nominal = np.zeros(H)
    volts24 = np.zeros(H, dtype=bool)
    for i in np.flatnonzero(has_inv):
        u = u_size[i]
        if lfp[i]:
            nominal[i] = 2.0 if u < 0.6 else 2.5
        elif segment[i] == 0:
            nominal[i] = 1.2 if u < 0.4 else 1.8
        elif segment[i] == 1:
            nominal[i] = 1.8 if u < 0.6 else (3.6 if u < 0.85 else 2.4)
            volts24[i] = nominal[i] == 3.6
        else:
            nominal[i] = 3.6 if u < 0.6 else 4.8
            volts24[i] = True
    soh = np.clip(f.soh_mean + f.soh_sd * z_soh, 0.45, 1.0)
    soh = np.where(lfp, np.clip(soh + 0.1, 0, 1.0), soh) * has_inv
    charger = np.where(lfp, 0.30, np.where(volts24, 0.35, 0.20)) * has_inv * f.charger_multiplier
    eta_inv = np.where(lfp, 0.88, 0.80)
    eta_chg = np.where(lfp, 0.92, 0.72)
    cutoff = np.where(lfp, 0.08, 0.20)
    float_kw = np.where(lfp, 0.004, 0.008) * has_inv
    inverter_kw = np.where(volts24, 1.0, 0.65) * has_inv
    has_ac = u_ac < _AC_SHARE[segment]
    ac_units = np.where(has_ac, np.where((segment == 2) & (u_ac2 < 0.5), 2, 1), 0)
    scale = np.exp(0.25 * z_scale)
    backed_share = (0.28 + 0.22 * u_backed) * has_inv
    evening_nonac = SHAPE_BLOCKS[segment][:, 76:88].mean(axis=1) * scale
    critical = np.clip(0.35 * evening_nonac, 0.04, 0.12)
    ids = [f"hh_{hashlib.sha256(f'flex:{sc.seed}:{i}'.encode()).hexdigest()[:8].upper()}" for i in range(H)]
    return Fleet(hh_id=ids, dt=dt, segment=segment, has_inverter=has_inv, enrolled=enrolled, medical=medical,
                 reachable=reachable, lfp=lfp, nominal_kwh=nominal, soh=soh, charger_kw=charger, eta_chg=eta_chg,
                 eta_inv=eta_inv, cutoff=cutoff, float_kw=float_kw, inverter_kw=inverter_kw,
                 backed_share=backed_share, critical_kw=critical, scale=scale, ac_units=ac_units)


@dataclass(frozen=True)
class World:
    """All exogenous inputs for one (scenario, seed). Season arrays are indexed [day, ..., block]."""

    fleet: Fleet
    ctx: SystemContext
    total_kw: np.ndarray        # (S, H, 96) household demand, no charging
    backed_kw: np.ndarray       # (S, H, 96) part of it on the inverter circuit
    ref_kw: np.ndarray          # (S, 96) group reference demand (no charging): the quota base
    nonres_kw: np.ndarray       # (96,) per-DT non-residential load
    backed_night_p90_kw: np.ndarray  # (H,) history estimate used for readiness
    fault: np.ndarray           # (S, n_dt, 96) bool exogenous fault outages
    comm_ok: np.ndarray         # (S, H)
    stale: np.ndarray           # (S, H, 96)
    override: np.ndarray        # (S, H)
    z_soc: np.ndarray           # (S, H) daily reported-SOC error, standard normal
    u_advisory: np.ndarray      # (S, H)
    u_critical_first: np.ndarray  # (S, H)
    u_stagger: np.ndarray       # (S, H)
    season_days: int

    def fingerprint(self) -> str:
        h = hashlib.sha256(self.ctx.fingerprint().encode())
        for a in (self.total_kw, self.backed_kw, self.fault, self.comm_ok, self.stale, self.override, self.z_soc,
                  self.fleet.capacity_kwh, self.fleet.enrolled):
            h.update(np.ascontiguousarray(a).tobytes())
        return h.hexdigest()[:16]


def _temperature(seed: int, days: int) -> np.ndarray:
    """Stylised Maharashtra September (monsoon tail): Tmax ~31 C, swing ~7 C. SYNTHETIC."""
    rng = _stream(seed, "weather")
    anom = np.zeros(days)
    for i in range(1, days):
        anom[i] = 0.7 * anom[i - 1] + rng.normal(0, 1.0)
    tmax = 31.0 + anom
    swing = 7.0
    t = (tmax - swing)[:, None] + swing * _TEMP_SHAPE[None, :]
    return t + rng.normal(0, 0.3, t.shape)


def _demand_day(fl: Fleet, temp: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    seg = fl.segment
    base = SHAPE_BLOCKS[seg] * fl.scale[:, None]
    day_mult = np.exp(rng.normal(0.0, 0.10, fl.n))[:, None]
    noise = np.exp(rng.normal(0.0, 0.10, (fl.n, BLOCKS_PER_DAY)))
    nonac = base * day_mult * noise + _FAN_KW_PER_C[seg][:, None] * np.maximum(temp[None, :] - 28.0, 0.0)
    duty = np.clip((temp[None, :] - 31.0) / 9.0, 0.0, 1.0) * _AC_HOUR_FACTOR[None, :]
    ac = 1.3 * fl.ac_units[:, None] * duty * np.exp(rng.normal(0, 0.15, (fl.n, 1)))
    total = nonac + ac + _FRIDGE_KW[seg][:, None]
    backed = np.minimum(nonac * fl.backed_share[:, None], fl.inverter_kw[:, None])
    return total, backed


_NIGHT_MULT_MAX = 5.0


def _faults(sc: FlexScenario) -> np.ndarray:
    """Poisson fault outages per DT-day; night (22:00-06:00) faults drawn at the maximum multiplier and thinned, so
    every scenario consumes identical draws and fault sets nest as the multiplier rises."""
    fd, S = sc.feeder, sc.season_days
    if fd.night_fault_multiplier > _NIGHT_MULT_MAX:
        raise ValueError(f"night_fault_multiplier > {_NIGHT_MULT_MAX} is not supported")
    rng = _stream(sc.seed, "faults")
    T = S * BLOCKS_PER_DAY
    lin = np.zeros((fd.n_transformers, T + BLOCKS_PER_DAY), dtype=bool)
    keep_p = fd.night_fault_multiplier / _NIGHT_MULT_MAX
    for k in range(fd.n_transformers):
        for d in range(S):
            n_day = rng.poisson(fd.fault_rate_per_dt_day * 16.0 / 24.0)
            n_night = rng.poisson(fd.fault_rate_per_dt_day * 8.0 / 24.0 * _NIGHT_MULT_MAX)
            s_day = rng.uniform(6.0, 22.0, n_day)
            d_day = rng.exponential(fd.fault_mean_blocks, n_day)
            s_night = rng.uniform(0.0, 8.0, n_night)
            d_night = rng.exponential(fd.fault_mean_blocks, n_night)
            u_keep = rng.random(n_night)
            for s0, du in zip(s_day, d_day, strict=True):
                b0 = d * BLOCKS_PER_DAY + int(s0 * 4)
                lin[k, b0:b0 + max(1, round(du))] = True
            for s0, du, u in zip(s_night, d_night, u_keep, strict=True):
                if u >= keep_p:
                    continue
                b0 = d * BLOCKS_PER_DAY + 88 + int(s0 * 4)  # 22:00 + offset (may run into the next day)
                lin[k, b0:b0 + max(1, round(du * fd.night_fault_duration_multiplier))] = True
    return lin[:, :T].reshape(fd.n_transformers, S, BLOCKS_PER_DAY).transpose(1, 0, 2).copy()


def make_world(sc: FlexScenario) -> World:
    fl = make_fleet(sc)
    S, hist, fd = sc.season_days, sc.history_days, sc.feeder
    ctx = make_context(sc.context, sc.seed, S)
    temp = _temperature(sc.seed, hist + S)
    rng_d = _stream(sc.seed, "demand")
    total = np.zeros((S, fl.n, BLOCKS_PER_DAY))
    backed = np.zeros((S, fl.n, BLOCKS_PER_DAY))
    hist_night = np.zeros((hist, fl.n))
    for d in range(hist + S):
        t_kw, b_kw = _demand_day(fl, temp[d], rng_d)
        if d < hist:
            hist_night[d] = b_kw[:, _NIGHT_BLOCKS].mean(axis=1)
        else:
            total[d - hist], backed[d - hist] = t_kw, b_kw
    p90 = np.percentile(hist_night, 90, axis=0)
    nonres = fd.non_residential_kw * (0.5 + 0.5 * hourly_to_blocks(np.array([1.0] * 6 + [0.3] * 12 + [1.0] * 6)))
    ref = total.sum(axis=1) + fd.n_transformers * nonres[None, :]

    rng_b = _stream(sc.seed, "behaviour")
    f = sc.fleet
    u_comm = rng_b.random((S, fl.n))
    u_stale = rng_b.random((S, fl.n, BLOCKS_PER_DAY))
    u_over = rng_b.random((S, fl.n))
    z_soc = rng_b.standard_normal((S, fl.n))
    u_adv = rng_b.random((S, fl.n))
    u_cf = rng_b.random((S, fl.n))
    u_st = rng_b.random((S, fl.n))
    return World(fleet=fl, ctx=ctx, total_kw=total, backed_kw=backed, ref_kw=ref, nonres_kw=nonres,
                 backed_night_p90_kw=p90, fault=_faults(sc), comm_ok=u_comm < f.comm_availability,
                 stale=u_stale < f.stale_block_prob, override=u_over < f.override_prob_per_day, z_soc=z_soc,
                 u_advisory=u_adv, u_critical_first=u_cf, u_stagger=u_st, season_days=S)
