"""SYNTHETIC neighbourhood: homes, appliances, weather, demand, solar, supply and power cuts.

Nothing here is calibrated to a real feeder. All randomness comes from named streams, so two runs of the same
configuration share the same weather, demand, cuts and household behaviour. That is what makes a with/without comparison
fair.

The backed-up circuit is built from appliances (fans, lights, television, router, sometimes a fridge). Everything else
(kitchen, pump, air conditioner) stays on the grid and can never be moved by an event.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from urjasetu.lab.synth import stream

from .config import BLOCKS_PER_DAY, CHEMISTRY, Chemistry, Route, RunConfig, Sensing

EVENT_DATE = date(2026, 5, 21)  # a synthetic Thursday in the hot season; the last simulated day
Array = np.ndarray


def _blocks(hourly: list[float]) -> Array:
    """24 hourly values to 96 quarter hours, straight lines between them, joined at midnight."""
    x = np.arange(25, dtype=float)
    return np.interp(np.arange(BLOCKS_PER_DAY) / 4.0, x, np.array([*hourly, hourly[0]]))


# Share of installed appliances switched on, by hour. ASSUMED shapes.
# fmt: off
FAN_USE = _blocks([0.88, 0.88, 0.88, 0.86, 0.82, 0.72, 0.55, 0.42, 0.38, 0.38, 0.42, 0.48, 0.58, 0.62, 0.62, 0.58, 0.55, 0.60, 0.74, 0.85, 0.90, 0.90, 0.90, 0.88])
LIGHT_USE = _blocks([0.04, 0.03, 0.03, 0.03, 0.05, 0.18, 0.22, 0.06, 0.02, 0.02, 0.02, 0.02, 0.02, 0.02, 0.02, 0.02, 0.04, 0.15, 0.55, 0.80, 0.85, 0.75, 0.45, 0.14])
TV_USE = _blocks([0.03, 0.01, 0.0, 0.0, 0.0, 0.02, 0.08, 0.15, 0.14, 0.12, 0.12, 0.14, 0.18, 0.20, 0.18, 0.15, 0.15, 0.22, 0.42, 0.66, 0.80, 0.78, 0.42, 0.12])
OTHER_USE = _blocks([0.30, 0.27, 0.26, 0.26, 0.28, 0.40, 0.66, 0.74, 0.62, 0.52, 0.48, 0.47, 0.48, 0.47, 0.45, 0.46, 0.52, 0.66, 0.88, 1.0, 0.98, 0.86, 0.62, 0.40])
AC_USE = _blocks([1, 1, 1, 1, 1, 0.9, 0.4, 0.15, 0.1, 0.15, 0.25, 0.35, 0.45, 0.5, 0.5, 0.45, 0.45, 0.5, 0.6, 0.75, 0.9, 1, 1, 1])
# fmt: on
OTHER_PEAK_KW = np.array([0.56, 0.95, 1.45])  # small, medium, large home; everything not backed up, without cooling
AC_SHARE = np.array([0.06, 0.30, 0.75])
SIZE_MIX = np.array([0.45, 0.40, 0.15])
# Power-cut model, all ASSUMED: one day in ten is disturbed, faults are then eight times as likely, and the warning
# catches 60% of such days with false alarms on 8% of the others.
DISTURBED_SHARE, DISTURBED_FACTOR, WARNING_HIT, WARNING_FALSE, RISK_HOURS = 0.10, 8.0, 0.60, 0.08, 4.0
SUN = np.clip(np.sin(math.pi * (np.arange(BLOCKS_PER_DAY) / 4.0 - 5.6) / (19.1 - 5.6)), 0, None) ** 1.25


@dataclass(frozen=True)
class Fleet:
    """True household facts. Arrays have one entry per home. The planner never reads this; telemetry.py decides what it sees."""

    household_id: list[str]
    dt: Array
    size: Array
    has_inverter: Array
    enrolled: Array
    chemistry: list[Chemistry | None]
    nominal_kwh: Array
    soh: Array
    inverter_kw: Array
    circuit_kw: Array
    route: list[Route | None]
    sensing: list[Sensing]
    medical: Array
    reserve_pref: Array
    essential_kw: Array
    language: list[str]
    fan_kw: Array
    light_kw: Array
    tv_kw: Array
    steady_kw: Array
    ac_kw: Array
    other_scale: Array
    # battery constants by home, from the chemistry table
    eta_dis: Array
    eta_chg: Array
    cutoff: Array
    peukert: Array
    charge_kw: Array

    @property
    def n(self) -> int:
        return len(self.household_id)

    @property
    def usable_kwh(self) -> Array:
        return self.nominal_kwh * self.soh


@dataclass(frozen=True)
class World:
    cfg: RunConfig
    fleet: Fleet
    first_day: date  # date of history day 0
    temp: Array  # (days, 96) °C
    temp_fc: Array  # day-ahead forecast issued the evening before
    cloud: Array  # (days,) share of sun lost
    cloud_fc: Array
    wind: Array  # (days,) 1.0 is an average evening
    wind_fc: Array
    dt_demand: Array  # (days, K, 96) kW underlying demand: no events, no cuts, no recharge
    dt_seen: Array  # the same as the transformer meters reported it; NaN where a reading is missing
    solar: Array  # (days, 96) kW local solar output
    firm_kw: float
    wind_kw: float
    backed: Array  # (season, H, 96) kW true load on the backed-up circuit
    total: Array  # (season, H, 96) kW true load of the home
    backed_expected: Array  # (H, 96) kW long-run average, which a survey would try to estimate
    fault: Array  # (season, K, 96) bool, transformer or feeder fault
    home_cut: Array  # (season, H, 96) bool, a single home without supply (fuse, service wire)
    dt_risk: Array  # (season, K) chance of a cut in the next four hours, as it could be known in advance
    u: dict[str, Array]  # uniform draws for behaviour, (season, H) or (season, H, 96)
    z: dict[str, Array]  # normal draws for measurement error

    @property
    def hist(self) -> int:
        return self.cfg.history_days

    @property
    def n_dt(self) -> int:
        return self.cfg.scenario.n_transformers

    def date_of(self, season_day: int) -> date:
        return self.first_day + timedelta(days=self.hist + season_day)

    def supply(self, day: int, forecast: bool) -> Array:
        """Supply available to the neighbourhood in each block of a calendar day, kW (firm + wind + local solar)."""
        if not forecast:
            return self.firm_kw + self.wind_kw * self.wind[day] + self.solar[day]
        sun = self.cfg.scenario.local_solar_kwp * 0.78 * SUN * (1 - self.cloud_fc[day])
        return self.firm_kw + self.wind_kw * self.wind_fc[day] + sun


def make_fleet(cfg: RunConfig) -> Fleet:
    s = cfg.scenario
    rng = stream(cfg.seed, "vpp", "fleet")
    K, per = s.n_transformers, s.homes_per_transformer
    H = K * per
    dt = np.repeat(np.arange(K), per)
    size = rng.choice(3, size=H, p=SIZE_MIX)
    has = rng.random(H) < s.inverter_share
    enrolled = has & (rng.random(H) < s.consent_share)
    u_chem = rng.random(H)
    chem: list[Chemistry | None] = [
        None
        if not has[i]
        else Chemistry.TUBULAR
        if u_chem[i] < 0.70
        else Chemistry.FLAT
        if u_chem[i] < 0.85
        else Chemistry.LFP
        for i in range(H)
    ]
    u_cap = rng.random(H)
    nominal = np.zeros(H)
    for i, c in enumerate(chem):
        if c == Chemistry.LFP:
            nominal[i] = 1.28 if u_cap[i] < 0.6 else 2.56
        elif c == Chemistry.FLAT:
            nominal[i] = 1.62
        elif c == Chemistry.TUBULAR:
            nominal[i] = (1.8 if u_cap[i] < 0.75 else 2.4) if size[i] < 2 else (2.4 if u_cap[i] < 0.6 else 2.64)
    soh = np.clip(rng.normal(0.82, 0.11, H), 0.45, 1.0)
    soh = np.where([c == Chemistry.LFP for c in chem], np.clip(soh + 0.10, 0, 1), soh)
    u_inv = rng.random(H)
    inverter = np.select(
        [size == 0, size == 1],
        [np.where(u_inv < 0.5, 0.52, 0.756), np.where(u_inv < 0.5, 0.756, 0.924)],
        np.where(u_inv < 0.6, 0.924, 1.20),
    )
    circuit = rng.choice([0.90, 1.24, 2.07], size=H, p=[0.2, 0.6, 0.2])  # 230 V x 0.9 power factor x breaker size
    routes = list(Route)
    draw = rng.choice(3, size=H, p=[s.route_mix[r.value] for r in routes])
    route: list[Route | None] = [routes[draw[i]] if enrolled[i] else None for i in range(H)]
    u_sense = rng.random(H)
    sensing = [
        Sensing.NONE
        if not enrolled[i]
        else Sensing.MAKER_APP
        if route[i] == Route.MAKER
        else Sensing.MONITOR
        if u_sense[i] < 0.90
        else Sensing.NONE
        for i in range(H)
    ]
    fans = np.maximum(1, np.array([2, 3, 4])[size] + rng.integers(-1, 2, H))
    fan_w = np.where(rng.random(H) < 0.35, 30.0, 72.0)
    lights = np.array([4, 6, 9])[size] + rng.integers(-1, 3, H)
    tv = np.where(rng.random(H) < 0.80, rng.uniform(55, 110, H), 0.0)
    steady = np.where(rng.random(H) < 0.7, 10.0, 0.0) + np.where(rng.random(H) < 0.12, 60.0, 0.0)
    fan_kw, light_kw, tv_kw, steady_kw = fans * fan_w / 1000, lights * 0.009, tv / 1000, steady / 1000
    evening = fan_kw * 0.88 + light_kw * 0.8 + tv_kw * 0.75 + steady_kw
    ac = np.where(rng.random(H) < AC_SHARE[size], np.where((size == 2) & (rng.random(H) < 0.4), 2.0, 1.15), 0.0)
    dt_factor = np.clip(rng.normal(1.0, 0.07, K), 0.85, 1.15)[dt] if K > 1 else np.ones(H)

    def col(attr: str) -> Array:
        return np.array([float(getattr(CHEMISTRY[c], attr)) if c else 0.0 for c in chem])

    return Fleet(
        household_id=[f"T{dt[i] + 1:02d}-H{i % per + 1:03d}" for i in range(H)],
        dt=dt,
        size=size,
        has_inverter=has,
        enrolled=enrolled,
        chemistry=chem,
        nominal_kwh=nominal,
        soh=soh * has,
        inverter_kw=inverter * has,
        circuit_kw=circuit * has,
        route=route,
        sensing=sensing,
        medical=enrolled & (rng.random(H) < 0.03),
        reserve_pref=rng.choice([0.50, 0.60, 0.70], size=H, p=[0.72, 0.20, 0.08]),
        essential_kw=np.clip(0.42 * evening, 0.05, 0.16),
        language=[str(x) for x in rng.choice(["hi", "en", "mr"], size=H, p=[0.7, 0.15, 0.15])],
        fan_kw=fan_kw,
        light_kw=light_kw,
        tv_kw=tv_kw,
        steady_kw=steady_kw,
        ac_kw=ac,
        other_scale=np.exp(rng.normal(0, 0.22, H)) * dt_factor,
        eta_dis=np.where(has, col("eta_discharge"), 1.0),
        eta_chg=np.where(has, col("eta_charge"), 1.0),
        cutoff=col("cutoff_soc"),
        peukert=np.where(has, col("peukert_k"), 1.0),
        charge_kw=col("max_charge_c") * nominal,
    )


def expected_backed(f: Fleet) -> Array:
    raw = (
        np.outer(f.fan_kw, FAN_USE) + np.outer(f.light_kw, LIGHT_USE) + np.outer(f.tv_kw, TV_USE) + f.steady_kw[:, None]
    )
    return raw


def _demand_day(
    f: Fleet, base_backed: Array, temp: Array, weekend: bool, rng: np.random.Generator
) -> tuple[Array, Array]:
    """(backed-up load, whole-home load), kW, (H, 96)."""
    H = f.n
    hot = np.clip((temp - 26.0) / 14.0, 0.0, 1.0)
    fans = 0.55 + 0.45 * np.clip((temp - 22.0) / 8.0, 0, 1)
    mult = np.exp(rng.normal(0, 0.12, (H, 1)) + rng.normal(0, 0.12, (H, BLOCKS_PER_DAY)))
    backed = base_backed * fans[None, :] * mult
    backed = np.where(f.has_inverter[:, None], np.minimum(backed, f.inverter_kw[:, None]), backed)
    other = (
        np.outer(OTHER_PEAK_KW[f.size] * f.other_scale, OTHER_USE)
        * (1.05 if weekend else 1.0)
        * (0.82 + 0.22 * hot[None, :])
        * np.exp(rng.normal(0, 0.10, (H, 1)) + rng.normal(0, 0.15, (H, BLOCKS_PER_DAY)))
    )
    cooling = np.outer(f.ac_kw * f.other_scale, AC_USE) * hot[None, :] * np.exp(rng.normal(0, 0.15, (H, 1)))
    return backed, backed + other + cooling


def _cut_risk(rate_seen: Array, warned: Array) -> Array:
    """(season, K) chance of a transformer fault in the next four hours, from what an operator could know in advance:
    the transformer's past fault rate and an imperfect storm or maintenance warning. It never looks at the outcome."""
    p_dist = np.where(
        warned,
        DISTURBED_SHARE * WARNING_HIT / (DISTURBED_SHARE * WARNING_HIT + (1 - DISTURBED_SHARE) * WARNING_FALSE),
        DISTURBED_SHARE
        * (1 - WARNING_HIT)
        / (DISTURBED_SHARE * (1 - WARNING_HIT) + (1 - DISTURBED_SHARE) * (1 - WARNING_FALSE)),
    )
    quiet = 1 - np.exp(-rate_seen * RISK_HOURS / 24)
    rough = 1 - np.exp(-rate_seen * DISTURBED_FACTOR * RISK_HOURS / 24)
    return np.asarray(p_dist[:, None] * rough[None, :] + (1 - p_dist[:, None]) * quiet[None, :])


def _meter_gaps(cfg: RunConfig, shape: tuple[int, int, int]) -> Array:
    """True where a transformer meter sent nothing: single lost readings and a few outages of the data link."""
    rng = stream(cfg.seed, "vpp", "meter_gaps")
    gap = rng.random(shape) < 0.004
    days, K, _ = shape
    for d, k in np.argwhere(rng.random((days, K)) < 0.03).tolist():
        a = int(rng.integers(0, BLOCKS_PER_DAY))
        gap[d, k, a : a + 4 + int(rng.exponential(12))] = True
    return np.asarray(gap)


def make_world(cfg: RunConfig) -> World:
    s = cfg.scenario
    f = make_fleet(cfg)
    hist, S, K, H = cfg.history_days, cfg.season_days, s.n_transformers, f.n
    days = hist + S
    first = EVENT_DATE - timedelta(days=days - 1)
    rw = stream(cfg.seed, "vpp", "weather")
    # Hot-season weather, warming towards the event date. AR(1) day-to-day anomalies.
    doy = np.array([(first + timedelta(days=int(i))).timetuple().tm_yday for i in range(days)])
    tmax = 38.5 - 12.0 * np.clip((141 - doy) / 141.0, 0, 1) ** 1.2
    anomaly, cloud_x, wind_x = np.zeros(days), np.zeros(days), np.zeros(days)
    for i in range(1, days):
        anomaly[i] = 0.65 * anomaly[i - 1] + rw.normal(0, 1.4)
        cloud_x[i] = 0.5 * cloud_x[i - 1] + rw.normal(0, 0.16)
        wind_x[i] = 0.55 * wind_x[i - 1] + rw.normal(0, 0.30)
    tmax = tmax + anomaly
    cloud = np.clip(0.18 + cloud_x, 0.0, 0.85)
    wind = np.clip(1.0 + wind_x, 0.05, 1.9)
    if cfg.stress_last_day:  # a scripted hot, still evening; disclosed on every screen that uses it
        tmax[-1] = max(tmax[-1], 41.0)
        wind[-1] = 0.15
    shape = _blocks([0.12, 0.08, 0.05, 0.02, 0.0, 0.02, 0.10, 0.25, 0.42, 0.58, 0.72, 0.84, 0.93, 0.98, 1, 0.97, 0.90, 0.78, 0.64, 0.52, 0.42, 0.33, 0.25, 0.18])  # fmt: skip
    temp = (tmax[:, None] - 13.0) + 13.0 * shape[None, :] + rw.normal(0, 0.3, (days, BLOCKS_PER_DAY))
    temp_fc = temp + rw.normal(0, 1.2, (days, 1)) + rw.normal(0, 0.2, temp.shape)
    cloud_fc = np.clip(cloud + rw.normal(0, 0.10, days), 0, 0.9)
    wind_fc = np.clip(wind + rw.normal(0, 0.15, days), 0, 2.0)

    base = expected_backed(f)
    rd = stream(cfg.seed, "vpp", "demand")
    street = s.non_residential_kw * _blocks(
        [1, 1, 1, 1, 1, 0.8, 0.3, 0.25, 0.3, 0.35, 0.4, 0.4, 0.4, 0.4, 0.4, 0.4, 0.45, 0.6, 1, 1, 1, 1, 1, 1]
    )
    dt_demand = np.zeros((days, K, BLOCKS_PER_DAY))
    backed = np.zeros((S, H, BLOCKS_PER_DAY))
    total = np.zeros((S, H, BLOCKS_PER_DAY))
    for d in range(days):
        b, t = _demand_day(f, base, temp[d], (first + timedelta(days=d)).weekday() >= 5, rd)
        dt_demand[d] = t.reshape(K, s.homes_per_transformer, BLOCKS_PER_DAY).sum(axis=1) + street
        if d >= hist:
            backed[d - hist], total[d - hist] = b, t
    solar = (
        s.local_solar_kwp
        * 0.78
        * SUN[None, :]
        * (1 - cloud[:, None])
        * np.exp(rw.normal(0, 0.05, (days, BLOCKS_PER_DAY)))
    )
    # The supply plan is set from the four weeks before the season, as an operator would.
    evening = dt_demand[hist - 28 : hist, :, 72:92].sum(axis=1).max(axis=1)
    usual = float(np.median(evening))

    ro = stream(cfg.seed, "vpp", "outages")
    # Some transformers are weaker than others, and on a few days (storm, maintenance) faults are far more likely.
    weakness = np.exp(ro.normal(0, 0.5, K)) if K > 1 else np.ones(1)
    disturbed = ro.random(S) < DISTURBED_SHARE
    warned = np.where(disturbed, ro.random(S) < WARNING_HIT, ro.random(S) < WARNING_FALSE)
    if cfg.stress_last_day:
        disturbed[-1] = warned[-1] = False
    rate = s.fault_rate_per_dt_day * weakness
    faults_flat = np.zeros((K, S * BLOCKS_PER_DAY), dtype=bool)  # one unbroken time line, so a cut can pass midnight
    cuts_flat = np.zeros((H, S * BLOCKS_PER_DAY), dtype=bool)
    for d in range(S):
        for k in range(K):
            for _ in range(ro.poisson(rate[k] * (DISTURBED_FACTOR if disturbed[d] else 1.0))):
                a = int(ro.integers(0, BLOCKS_PER_DAY))
                at = d * BLOCKS_PER_DAY + a
                faults_flat[k, at : at + max(1, round(ro.exponential(s.fault_mean_blocks)))] = True
        for h in np.flatnonzero(ro.random(H) < 0.10).tolist():
            at = d * BLOCKS_PER_DAY + int(ro.integers(0, BLOCKS_PER_DAY))
            cuts_flat[h, at : at + 2 + int(ro.exponential(5))] = True
    fault = faults_flat.reshape(K, S, BLOCKS_PER_DAY).transpose(1, 0, 2).copy()
    cut = cuts_flat.reshape(H, S, BLOCKS_PER_DAY).transpose(1, 0, 2).copy()
    if cfg.stress_last_day:
        fault[-1, :, 60:] = False  # the demo shows an evening without a transformer fault
    risk = _cut_risk(rate * np.exp(ro.normal(0, 0.2, K)), warned)

    rb = stream(cfg.seed, "vpp", "behaviour")
    rt = stream(cfg.seed, "vpp", "telemetry")
    u = {k: rb.random((S, H)) for k in ("reply", "decline", "execute", "forget", "available", "reply_delay")}
    u["exit"] = rb.random((S, H, BLOCKS_PER_DAY))
    u.update({k: rt.random((S, H)) for k in ("stale", "age", "soc_missing", "temp_missing", "fault", "complete")})
    u.update({k: rt.random(H) for k in ("surveyed", "poor_link")})
    z = {k: rt.standard_normal((S, H)) for k in ("soc_plan", "soc_start", "temp", "meter")}
    z.update({k: rt.standard_normal(H) for k in ("soh", "survey")})
    return World(
        cfg=cfg,
        fleet=f,
        first_day=first,
        temp=temp,
        temp_fc=temp_fc,
        cloud=cloud,
        cloud_fc=cloud_fc,
        wind=wind,
        wind_fc=wind_fc,
        dt_demand=dt_demand,
        dt_seen=np.where(_meter_gaps(cfg, dt_demand.shape), np.nan, dt_demand),
        solar=solar,
        firm_kw=usual * s.firm_supply_ratio,
        wind_kw=usual * s.wind_supply_ratio,
        backed=backed,
        total=total,
        backed_expected=base,
        fault=fault,
        home_cut=cut,
        dt_risk=risk,
        u=u,
        z=z,
    )
