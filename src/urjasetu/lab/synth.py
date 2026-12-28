"""Deterministic SYNTHETIC data generation (kept separate from the simulation engine).

Everything produced here is SYNTHETIC: stylised load shapes, weather, renewable availability,
outages, communication availability and household behaviour draws. Nothing is calibrated to a
real feeder (see docs/MODEL_AND_ASSUMPTIONS.md §2). All randomness comes from named, seeded
streams, so baseline and intervention runs share identical exogenous conditions (common random
numbers) and any run is reproducible from (config, seed).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np

from .config import BLOCKS_PER_DAY, MECHANISMS, SEGMENTS, ScenarioConfig

SYNTH_VERSION = "synth-1.0"


def stream(seed: int, *keys: str) -> np.random.Generator:
    """Independent, named random stream: same (seed, keys) -> same draws on every platform."""
    key_ints = tuple(int.from_bytes(hashlib.sha256(k.encode()).digest()[:4], "little") for k in keys)
    return np.random.default_rng(np.random.SeedSequence(entropy=seed, spawn_key=key_ints))


def _hourly_to_blocks(hourly: np.ndarray) -> np.ndarray:
    """Linear interpolation of 24 hourly values (at hh:00) to 96 blocks, wrapping midnight."""
    x = np.arange(24, dtype=float)
    xb = np.arange(BLOCKS_PER_DAY) / 4.0
    return np.interp(xb, np.append(x, 24.0), np.append(hourly, hourly[0]))


# Non-AC household load shapes, kW at scale 1.0 (SYNTHETIC, stylised; EA-14)
_SHAPES_KW = {
    "LOW": [0.10, 0.09, 0.09, 0.09, 0.10, 0.14, 0.22, 0.24, 0.18, 0.14, 0.13, 0.13,
            0.14, 0.14, 0.14, 0.15, 0.18, 0.24, 0.34, 0.40, 0.42, 0.38, 0.28, 0.16],
    "MIDDLE": [0.16, 0.14, 0.13, 0.13, 0.15, 0.24, 0.40, 0.45, 0.35, 0.28, 0.26, 0.26,
               0.27, 0.27, 0.27, 0.29, 0.34, 0.44, 0.60, 0.70, 0.72, 0.66, 0.48, 0.28],
    "HIGHER": [0.25, 0.22, 0.20, 0.20, 0.22, 0.35, 0.60, 0.70, 0.55, 0.45, 0.42, 0.42,
               0.44, 0.44, 0.44, 0.46, 0.55, 0.70, 0.90, 1.00, 1.02, 0.95, 0.70, 0.42],
}
_SHAPE_BLOCKS = np.stack([_hourly_to_blocks(np.array(_SHAPES_KW[s])) for s in SEGMENTS])  # (3, 96)
_FAN_KW_PER_C = np.array([0.006, 0.009, 0.010])  # fans/coolers above 28 °C, by segment
_AC_SHARE = np.array([0.03, 0.25, 0.70])
_AC_HOUR_FACTOR = _hourly_to_blocks(np.array(
    [1.0, 1.0, 1.0, 1.0, 1.0, 0.9, 0.4, 0.2, 0.2, 0.3, 0.4, 0.5,
     0.5, 0.5, 0.5, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 1.0, 1.0, 1.0]))
_FRIDGE_KW = np.array([0.0, 0.06, 0.08])
# Per-DT segment tilt: DT0 lower-income heavy ... last DT higher-income heavy (SYNTHETIC)
_DT_TILT = [(0.65, 0.28, 0.07), (0.5, 0.35, 0.15), (0.45, 0.37, 0.18), (0.35, 0.40, 0.25)]


@dataclass(frozen=True)
class Population:
    """Static household attributes (truth). Arrays are length H. SYNTHETIC."""

    hh_id: list[str]
    dt: np.ndarray            # int DT index
    segment: np.ndarray       # int 0=LOW 1=MIDDLE 2=HIGHER
    has_inverter: np.ndarray  # bool
    participant: np.ndarray   # bool (consented)
    mechanism: np.ndarray     # int -1 none, 0..3 = EP1..EP4
    plug_connected: np.ndarray
    lfp: np.ndarray           # bool chemistry
    nominal_kwh: np.ndarray   # nameplate energy (0 if no inverter)
    soh: np.ndarray           # true state of health (hidden from planner)
    charger_kw: np.ndarray    # AC draw at bulk charge
    eta_inv: np.ndarray       # DC->AC discharge efficiency
    eta_chg: np.ndarray       # AC->DC stored charge efficiency
    cutoff_frac: np.ndarray   # inverter low-voltage cut-off as fraction of capacity
    float_kw: np.ndarray      # float/standby draw while full
    inverter_kw: np.ndarray   # max backed load the inverter supports
    has_ac: np.ndarray
    ac_units: np.ndarray
    scale: np.ndarray         # household size/usage multiplier
    backed_share: np.ndarray  # share of non-AC load on the inverter circuit
    critical_kw: np.ndarray   # essential load (fan + light) during outages
    medical: np.ndarray       # critical/medical dependency -> never dispatched

    @property
    def n(self) -> int:
        return len(self.hh_id)

    def capacity_kwh(self, energy_scale: float = 1.0) -> np.ndarray:
        return self.nominal_kwh * self.soh * energy_scale


def make_population(cfg: ScenarioConfig) -> Population:
    f = cfg.fleet
    rng = stream(cfg.seed, "population")
    n_dt, per = f.n_transformers, f.homes_per_transformer
    H = n_dt * per
    dt = np.repeat(np.arange(n_dt), per)
    base_mix = np.array([f.segment_mix[s] for s in SEGMENTS])
    segment = np.empty(H, dtype=int)
    for d in range(n_dt):
        tilt = np.array(_DT_TILT[d % len(_DT_TILT)])
        mix = 0.5 * base_mix + 0.5 * tilt
        mix = mix / mix.sum()
        segment[d * per:(d + 1) * per] = rng.choice(3, size=per, p=mix)
    own_p = np.array([f.inverter_ownership[s] for s in SEGMENTS])[segment]
    has_inv = rng.random(H) < own_p
    participant = has_inv & (rng.random(H) < f.participation_rate)
    plug = has_inv & (rng.random(H) < f.plug_connected_share)
    mech_p = np.array([f.mechanism_mix[m] for m in MECHANISMS])
    mechanism = np.full(H, -1, dtype=int)
    draw = rng.choice(4, size=H, p=mech_p)
    # EP-2/EP-3 physically require a plug-connected inverter input; otherwise fall back to EP-1.
    draw = np.where((draw == 1) | (draw == 2), np.where(plug, draw, 0), draw)
    mechanism[participant] = draw[participant]

    lfp = has_inv & np.where(mechanism == 3, rng.random(H) < f.lfp_share_oem, rng.random(H) < f.lfp_share_other)
    size_u = rng.random(H)
    nominal = np.zeros(H)
    volts24 = np.zeros(H, dtype=bool)
    for i in range(H):
        if not has_inv[i]:
            continue
        if lfp[i]:
            nominal[i] = 2.0 if size_u[i] < 0.6 else 2.5
            continue
        s = segment[i]
        if s == 0:
            nominal[i] = 1.2 if size_u[i] < 0.4 else 1.8
        elif s == 1:
            nominal[i] = 1.8 if size_u[i] < 0.6 else (3.6 if size_u[i] < 0.85 else 2.4)
            volts24[i] = nominal[i] == 3.6
        else:
            nominal[i] = 3.6 if size_u[i] < 0.6 else 4.8
            volts24[i] = True
    soh = np.clip(rng.normal(f.soh_mean, f.soh_sd, H), 0.45, 1.0) * has_inv
    soh = np.where(lfp, np.clip(soh + 0.1, 0, 1.0), soh)
    charger = np.where(lfp, 0.30, np.where(volts24, 0.35, 0.20)) * has_inv
    eta_inv = np.where(lfp, 0.88, 0.80)
    eta_chg = np.where(lfp, 0.92, 0.72)
    cutoff = np.where(lfp, 0.08, 0.20)
    float_kw = np.where(lfp, 0.004, 0.008) * has_inv
    inverter_kw = np.where(volts24, 1.0, 0.65) * has_inv
    has_ac = rng.random(H) < _AC_SHARE[segment]
    ac_units = np.where(has_ac, np.where((segment == 2) & (rng.random(H) < 0.5), 2, 1), 0)
    scale = np.exp(rng.normal(0.0, 0.25, H))
    backed_share = rng.uniform(0.28, 0.50, H) * has_inv
    evening_nonac = _SHAPE_BLOCKS[segment][:, 76:88].mean(axis=1) * scale
    critical = np.clip(0.35 * evening_nonac, 0.04, 0.12)
    medical = rng.random(H) < f.medical_critical_share
    ids = [f"hh_{hashlib.sha256(f'{cfg.seed}:{i}'.encode()).hexdigest()[:8].upper()}" for i in range(H)]
    assert len(set(ids)) == H, "pseudonymous id collision"
    return Population(
        hh_id=ids, dt=dt, segment=segment, has_inverter=has_inv, participant=participant, mechanism=mechanism,
        plug_connected=plug, lfp=lfp, nominal_kwh=nominal, soh=soh, charger_kw=charger, eta_inv=eta_inv,
        eta_chg=eta_chg, cutoff_frac=cutoff, float_kw=float_kw, inverter_kw=inverter_kw, has_ac=has_ac,
        ac_units=ac_units, scale=scale, backed_share=backed_share, critical_kw=critical, medical=medical,
    )


def make_weather(cfg: ScenarioConfig) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Temperature actual and day-ahead forecast (°C, shape (days, 96)) and weekend flags.

    Stylised hot semi-arid (Jaipur-like) climate. SYNTHETIC.
    """
    days = cfg.history_days + cfg.season_days
    rng = stream(cfg.seed, "weather")
    doy = (cfg.season_start_doy - cfg.history_days + np.arange(days)) % 365
    tmax_clim = 30.5 + 11.0 * np.cos(2 * np.pi * (doy - 140) / 365.0)
    monsoon = np.exp(-0.5 * ((doy - 215) / 25.0) ** 2)
    tmax_clim = tmax_clim - 4.5 * monsoon
    anomaly = np.zeros(days)
    for i in range(1, days):
        anomaly[i] = 0.72 * anomaly[i - 1] + rng.normal(0, 1.6)
    tmax = tmax_clim + anomaly
    swing = 13.0 - 5.0 * monsoon
    hour_shape = _hourly_to_blocks(np.array(
        [0.12, 0.08, 0.05, 0.02, 0.0, 0.02, 0.10, 0.25, 0.42, 0.58, 0.72, 0.84,
         0.93, 0.98, 1.0, 0.97, 0.90, 0.78, 0.62, 0.48, 0.36, 0.27, 0.20, 0.15]))
    temp = (tmax - swing)[:, None] + swing[:, None] * hour_shape[None, :]
    temp = temp + rng.normal(0, 0.4, temp.shape)
    fc_err = rng.normal(cfg.forecast.temp_forecast_bias_c, cfg.forecast.temp_forecast_error_sd_c, days)
    temp_fc = temp + fc_err[:, None] + rng.normal(0, 0.3, temp.shape)
    weekend = ((np.arange(days) + 3) % 7) >= 5
    return temp, temp_fc, weekend


def household_demand_day(pop: Population, temp_day: np.ndarray, weekend: bool,
                         rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Return (total_kw, backed_kw), each shape (H, 96). SYNTHETIC demand model (MODEL_AND_ASSUMPTIONS §2.2)."""
    H = pop.n
    seg = pop.segment
    base = _SHAPE_BLOCKS[seg] * pop.scale[:, None] * (1.06 if weekend else 1.0)
    day_mult = np.exp(rng.normal(0.0, 0.10, H))[:, None]
    noise = np.exp(rng.normal(0.0, 0.10, (H, BLOCKS_PER_DAY)))
    nonac = base * day_mult * noise + _FAN_KW_PER_C[seg][:, None] * np.maximum(temp_day[None, :] - 28.0, 0.0)
    duty = np.clip((temp_day[None, :] - 31.0) / 9.0, 0.0, 1.0) * _AC_HOUR_FACTOR[None, :]
    ac = 1.3 * pop.ac_units[:, None] * duty * np.exp(rng.normal(0, 0.15, (H, 1)))
    total = nonac + ac + _FRIDGE_KW[seg][:, None]
    backed = np.minimum(nonac * pop.backed_share[:, None], pop.inverter_kw[:, None])
    return total, backed


@dataclass(frozen=True)
class World:
    """All exogenous inputs for one scenario. Day index 0 = first season day; history uses negative days."""

    pop: Population
    temp: np.ndarray            # (history+season, 96) °C actual
    temp_fc: np.ndarray         # day-ahead forecast °C
    weekend: np.ndarray         # (history+season,) bool
    dt_underlying_kw: np.ndarray  # (history+season, n_dt, 96) demand with no outages/charging
    season_total_kw: np.ndarray   # (season, H, 96)
    season_backed_kw: np.ndarray  # (season, H, 96)
    backed_profile_est: np.ndarray  # (H, 96) mean backed load over last 14 history days
    renewable_index: np.ndarray   # (season,)
    shortfall_depth: np.ndarray   # (season,) 0 = none
    shortfall_announced: np.ndarray  # (season,) bool
    exo_outage: np.ndarray        # (season, n_dt, 96) bool
    comm_ok: np.ndarray           # (season, H) bool
    u_compliance: np.ndarray      # (season, H) uniform draws
    u_forget: np.ndarray
    u_device: np.ndarray
    u_optout: np.ndarray          # (season, H, 96)
    z_soc: np.ndarray             # (season, H) standard normal
    z_soh: np.ndarray             # (H,)
    z_backed: np.ndarray          # (H,)
    jitter: np.ndarray            # (H,) int in [0, 1e6)
    history_days: int
    season_days: int

    def dt_rating_kw(self, cfg: ScenarioConfig) -> float:
        return cfg.fleet.transformer_rating_kva * cfg.fleet.power_factor


def make_world(cfg: ScenarioConfig) -> World:
    pop = make_population(cfg)
    temp, temp_fc, weekend = make_weather(cfg)
    hist, S, n_dt = cfg.history_days, cfg.season_days, cfg.fleet.n_transformers
    days = hist + S
    rng_d = stream(cfg.seed, "demand")
    dt_under = np.zeros((days, n_dt, BLOCKS_PER_DAY))
    season_total = np.zeros((S, pop.n, BLOCKS_PER_DAY))
    season_backed = np.zeros((S, pop.n, BLOCKS_PER_DAY))
    backed_acc = np.zeros((pop.n, BLOCKS_PER_DAY))
    onehot = np.eye(n_dt)[pop.dt]  # (H, n_dt)
    nonres_shape = cfg.fleet.non_residential_kw * (0.5 + 0.5 * (_hourly_to_blocks(np.array(
        [1.0] * 6 + [0.3] * 12 + [1.0] * 6))))
    for d in range(days):
        total, backed = household_demand_day(pop, temp[d], bool(weekend[d]), rng_d)
        dt_under[d] = onehot.T @ total + nonres_shape[None, :]
        if d >= hist:
            season_total[d - hist] = total
            season_backed[d - hist] = backed
        elif d >= hist - 14:
            backed_acc += backed
    backed_est = backed_acc / 14.0

    g = cfg.grid
    rng_r = stream(cfg.seed, "renewable")
    r = np.zeros(S)
    prev = g.renewable_mean
    for d in range(S):
        prev = g.renewable_mean + 0.6 * (prev - g.renewable_mean) + rng_r.normal(0, 0.15)
        r[d] = float(np.clip(prev, 0.0, 1.0))
    if g.shortfall_enabled:
        depth = np.where(r < g.shortfall_renewable_threshold,
                         g.shortfall_max_depth * np.clip((g.shortfall_renewable_threshold - r)
                                                         / max(g.shortfall_renewable_threshold, 1e-9) * 2.0, 0.2, 1.0),
                         0.0)
    else:
        depth = np.zeros(S)
    announced = (depth > 0) & (rng_r.random(S) < g.shortfall_announced_prob)

    rng_o = stream(cfg.seed, "outages")
    exo = np.zeros((S, n_dt, BLOCKS_PER_DAY), dtype=bool)
    for d in range(S):
        for k in range(n_dt):
            for _ in range(rng_o.poisson(g.exogenous_outage_rate_per_dt_day)):
                start = int(rng_o.integers(0, BLOCKS_PER_DAY))
                dur = max(1, round(rng_o.exponential(g.exogenous_outage_mean_blocks)))
                exo[d, k, start:min(BLOCKS_PER_DAY, start + dur)] = True
    for k, d, start, n in cfg.faults.forced_outages:
        exo[d, k, start:min(BLOCKS_PER_DAY, start + n)] = True

    rng_b = stream(cfg.seed, "behaviour")
    comm_ok = rng_b.random((S, pop.n)) < cfg.devices.comm_availability
    return World(
        pop=pop, temp=temp, temp_fc=temp_fc, weekend=weekend, dt_underlying_kw=dt_under,
        season_total_kw=season_total, season_backed_kw=season_backed, backed_profile_est=backed_est,
        renewable_index=r, shortfall_depth=depth, shortfall_announced=announced, exo_outage=exo,
        comm_ok=comm_ok, u_compliance=rng_b.random((S, pop.n)), u_forget=rng_b.random((S, pop.n)),
        u_device=rng_b.random((S, pop.n)), u_optout=rng_b.random((S, pop.n, BLOCKS_PER_DAY)),
        z_soc=rng_b.standard_normal((S, pop.n)), z_soh=rng_b.standard_normal(pop.n),
        z_backed=rng_b.standard_normal(pop.n), jitter=rng_b.integers(0, 1_000_000, pop.n),
        history_days=hist, season_days=S,
    )
