"""System-level renewable / net-load / deficit context (CALIBRATED SYNTHETIC; per-unit of DISCOM mean demand).

This is the *system level* of the three-level chain (system -> distribution -> household). It produces, for every
15-minute block, the DISCOM's demand, solar and wind output, available firm supply, the resulting deficit or surplus,
the SLDC-instructed curtailment and the share of a rotational-curtailment pool that must be shed. It also produces a
day-ahead *forecast* of the same quantities with error, and the window labels the coordinator acts on.

It is calibrated so that its monthly statistics resemble the MSLDC September 2026 System Overview Report (see
``CALIBRATION_TARGETS`` and ``calibration_report``). It does not reproduce the real hourly trace, which is not public
in machine-readable form. A state-level deficit is NOT a measurement of any local transformer: the translation to a
feeder group is an explicit allocation assumption (``FeederConfig.allocation``), done in the engine.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

import numpy as np

from .config import BLOCKS_PER_DAY, ContextConfig

LABEL_NEUTRAL, LABEL_GAP_RISK, LABEL_SOLAR = 0, 1, 2
LABEL_NAMES = {LABEL_NEUTRAL: "neutral", LABEL_GAP_RISK: "gap-risk", LABEL_SOLAR: "solar window"}
HOURS = np.arange(BLOCKS_PER_DAY) / 4.0 + 0.125  # block mid-points, hours
SOLAR_HOURS = (HOURS >= 6.25) & (HOURS < 18.5)    # MSLDC reporting: non-solar = outside 06:15-18:30
EVENING = (HOURS >= 18.0) & (HOURS < 20.0)
MIN_CURTAIL_RUN = 4                                # an SLDC curtailment event lasts at least 1 h

# MSLDC System Overview Report, September 2026 (SHA-256 34b6cd68...; docs/prototype/00 §6). Per-unit values are
# relative to MSEDCL's mean demand (541.10 MU/day -> 22,546 MW) unless stated.
CALIBRATION_TARGETS: dict[str, dict[str, Any]] = {
    "evening_blocks_short_share": {"target": 0.64, "source": "Table 3.8: MSEDCL short in 64% of 18:00-20:00 blocks"},
    "evening_mean_deficit_when_short_pu": {"target": 554 / 22546, "source": "Table 3.8: 554 MW average when short"},
    "evening_worst_deficit_pu": {"target": 1645 / 22546, "source": "Table 3.8: 1,645 MW worst block"},
    "curtailment_days_share": {"target": 17 / 30, "source": "Table 1.1: load curtailment on 17 of 30 days"},
    "curtailment_events_per_month": {"target": 29, "source": "Table 1.1: 29 events"},
    "curtailed_energy_share": {"target": 43.368 / (541.10 * 30), "source": "Table 1.1 / Table 2.2: 43.368 MU of ~16,233 MU"},
    "curtailed_energy_nonsolar_share": {"target": 43.30 / 43.40, "source": "Table 3.5 energy column: 26.20 + 17.10 of 43.40 MU"},
    "curtailed_energy_evening_share": {"target": 26.20 / 43.40, "source": "Table 3.5: evening non-solar 26.20 MU"},
    "solar_curtailment_days_share": {"target": 4 / 30, "source": "Table 3.7: solar curtailed on 4 days"},
    "solar_mean_pu": {"target": 944 / 720 / 26.383, "source": "Table 2.5: solar 944 MU in Sep (state mean 26,383 MW)"},
    "wind_mean_pu": {"target": 689 / 720 / 26.383, "source": "Table 2.5: wind 689 MU in Sep"},
}


def _stream(seed: int, *keys: str) -> np.random.Generator:
    key_ints = tuple(int.from_bytes(hashlib.sha256(k.encode()).digest()[:4], "little") for k in keys)
    return np.random.default_rng(np.random.SeedSequence(entropy=seed, spawn_key=key_ints))


def hourly_to_blocks(hourly: np.ndarray) -> np.ndarray:
    """Linear interpolation of 24 hourly values (at hh:00) to 96 blocks, wrapping midnight."""
    x = np.arange(24, dtype=float)
    return np.interp(np.arange(BLOCKS_PER_DAY) / 4.0, np.append(x, 24.0), np.append(hourly, hourly[0]))


def pv_shape() -> np.ndarray:
    """Clear-sky PV shape for Maharashtra in September (sunrise ~06:15, sunset ~18:30), peak 1 at solar noon."""
    x = np.clip((HOURS - 6.25) / (18.5 - 6.25), 0.0, 1.0)
    return np.where(SOLAR_HOURS, np.sin(np.pi * x) ** 1.2, 0.0)


@dataclass(frozen=True)
class SystemContext:
    """Arrays are (days, 96). 'pu' = per-unit of DISCOM mean demand."""

    demand: np.ndarray
    solar: np.ndarray
    wind: np.ndarray
    firm: np.ndarray
    deficit: np.ndarray          # fraction of demand not covered (>= 0)
    surplus: np.ndarray          # midday excess above must-run + absorbable (pu, >= 0): solar-curtailment proxy
    curtail: np.ndarray          # SLDC-instructed curtailment, fraction of DISCOM demand
    pool_shed: np.ndarray        # fraction of the curtailment pool's load to shed (0..1)
    fc_margin: np.ndarray        # day-ahead forecast (supply - demand) / demand
    fc_solar_share: np.ndarray   # day-ahead forecast solar / demand
    label: np.ndarray            # int8 LABEL_*
    fc_gap_day: np.ndarray       # (days,) bool: day-ahead forecast of an evening curtailment risk
    clearness: np.ndarray        # (days,)

    @property
    def net_load(self) -> np.ndarray:
        return self.demand - self.solar - self.wind

    @property
    def gap_window(self) -> np.ndarray:
        """Renewable-gap window W: actual deficit > 0 (exogenous, identical in every arm)."""
        return self.deficit > 1e-12

    def fingerprint(self) -> str:
        h = hashlib.sha256()
        for a in (self.demand, self.solar, self.wind, self.firm, self.curtail, self.label):
            h.update(np.ascontiguousarray(a).tobytes())
        return h.hexdigest()[:16]


def _drop_short_runs(mask: np.ndarray, min_len: int) -> np.ndarray:
    flat = mask.reshape(-1).copy()
    i, n = 0, flat.size
    while i < n:
        if flat[i]:
            j = i
            while j < n and flat[j]:
                j += 1
            if j - i < min_len:
                flat[i:j] = False
            i = j
        else:
            i += 1
    return flat.reshape(mask.shape)


def make_context(cfg: ContextConfig, seed: int, days: int) -> SystemContext:
    rng = _stream(seed, "context")
    shape = hourly_to_blocks(np.array(cfg.demand_shape, dtype=float))
    day_dev = rng.normal(0.0, cfg.demand_day_sd, days)
    intra = np.zeros((days, BLOCKS_PER_DAY))
    eps = rng.normal(0.0, 0.004, (days, BLOCKS_PER_DAY))
    for b in range(1, BLOCKS_PER_DAY):
        intra[:, b] = 0.85 * intra[:, b - 1] + eps[:, b]
    demand = shape[None, :] * (1.0 + day_dev[:, None]) * (1.0 + intra)

    clear = np.zeros(days)
    prev = 0.0
    for d in range(days):
        prev = 0.5 * prev + rng.normal(0.0, cfg.solar_clear_sd)
        clear[d] = float(np.clip(cfg.solar_clear_mean + prev, 0.15, 1.0))
    cloud = np.exp(rng.normal(0.0, 0.10, (days, BLOCKS_PER_DAY)))
    solar = cfg.solar_peak_pu * pv_shape()[None, :] * np.minimum(1.0, clear[:, None] * cloud)

    wz = np.zeros(days)
    prev = 0.0
    for d in range(days):
        prev = 0.6 * prev + rng.normal(0.0, cfg.wind_day_sd * np.sqrt(1 - 0.36))
        wz[d] = prev
    wday = np.exp(wz - 0.5 * cfg.wind_day_sd ** 2)
    wshape = 1.0 + 0.25 * np.sin(2 * np.pi * (HOURS - 9.0) / 24.0)
    wind = cfg.wind_mean_pu * wday[:, None] * wshape[None, :] * np.exp(rng.normal(0, 0.08, (days, BLOCKS_PER_DAY)))

    uz = np.zeros(days)
    prev = 0.0
    for d in range(days):
        prev = 0.7 * prev + rng.normal(0.0, cfg.unavail_sd_pu * np.sqrt(1 - 0.49))
        uz[d] = prev
    unavail = np.clip(cfg.unavail_mean_pu + uz, 0.0, 0.6)
    pv = pv_shape()
    night = (HOURS < 6.25).astype(float)
    # Thermal unavailability is a non-solar phenomenon in the MSLDC report (§3.6), so it fades with the PV shape; in
    # solar hours the DISCOM can also buy cheap exchange power (MERC: surplus sold ~Rs 3/unit in solar hours).
    firm = (cfg.firm_pu - unavail[:, None] * (1.0 - pv[None, :]) + cfg.night_firm_offset_pu * night[None, :]
            + cfg.solar_hour_market_pu * pv[None, :])

    supply = firm + solar + wind
    deficit = np.maximum(demand - supply, 0.0) / demand
    must_run = cfg.must_run_share * (cfg.firm_pu - unavail[:, None])
    surplus = np.maximum(must_run + solar + wind - demand - cfg.surplus_absorb_pu, 0.0)

    # SLDC load curtailment is a non-solar-hour instrument in the report (Table 3.5: 0.10 of 43.40 MU in solar hours):
    # inside 06:15-18:30 a shortfall is met by deviation / exchange purchases, so it is a deficit but not a curtailment.
    active = _drop_short_runs((deficit > cfg.curtail_trigger_pu) & ~SOLAR_HOURS[None, :], MIN_CURTAIL_RUN)
    curtail = np.where(active, cfg.curtail_fraction * deficit, 0.0)
    pool_shed = np.minimum(1.0, curtail / cfg.exposure_share)

    # Day-ahead forecast (made the day before). Errors are per day; the coordinator never sees the actuals.
    rf = _stream(seed, "context-forecast")
    clear_f = np.clip(clear + rf.normal(0.0, cfg.forecast_clear_sd, days), 0.1, 1.0)
    unav_f = np.clip(unavail + rf.normal(0.0, cfg.forecast_unavail_sd, days), 0.0, 0.6)
    wind_f = wind * np.exp(rf.normal(0.0, 0.30, days))[:, None]
    dem_f = shape[None, :] * (1.0 + day_dev[:, None] + rf.normal(0.0, 0.01, days)[:, None])
    solar_f = cfg.solar_peak_pu * pv_shape()[None, :] * clear_f[:, None]
    firm_f = (cfg.firm_pu - unav_f[:, None] * (1.0 - pv[None, :]) + cfg.night_firm_offset_pu * night[None, :]
              + cfg.solar_hour_market_pu * pv[None, :])
    fc_margin = (firm_f + solar_f + wind_f - dem_f) / dem_f
    fc_solar_share = solar_f / dem_f
    label = np.full((days, BLOCKS_PER_DAY), LABEL_NEUTRAL, dtype=np.int8)
    label[fc_margin < cfg.risk_margin_pu] = LABEL_GAP_RISK
    solar_ok = (fc_solar_share >= cfg.preferred_min_solar_share) & (fc_margin >= cfg.risk_margin_pu)
    label[solar_ok] = LABEL_SOLAR
    evening_late = HOURS >= 17.0
    fc_gap_day = np.asarray(((-fc_margin)[:, evening_late] > 0.75 * cfg.curtail_trigger_pu).any(axis=1))
    return SystemContext(demand=demand, solar=solar, wind=wind, firm=firm, deficit=deficit, surplus=surplus,
                         curtail=curtail, pool_shed=pool_shed, fc_margin=fc_margin, fc_solar_share=fc_solar_share,
                         label=label, fc_gap_day=fc_gap_day, clearness=clear)


def _runs(mask: np.ndarray) -> int:
    flat = mask.reshape(-1).astype(np.int8)
    return int(((flat[1:] == 1) & (flat[:-1] == 0)).sum() + flat[0])


def calibration_stats(ctx: SystemContext) -> dict[str, float]:
    days = ctx.demand.shape[0]
    ev = ctx.deficit[:, EVENING]
    short = ev > 1e-12
    curtailed_e = ctx.curtail * ctx.demand
    total_e = float(ctx.demand.sum())
    ce = float(curtailed_e.sum())
    nonsolar = ~SOLAR_HOURS
    evening_ns = HOURS >= 18.5
    return {
        "evening_blocks_short_share": float(short.mean()),
        "evening_mean_deficit_when_short_pu": float((ev * ctx.demand[:, EVENING])[short].mean()) if short.any() else 0.0,
        "evening_worst_deficit_pu": float((ctx.deficit * ctx.demand)[:, EVENING].max()),
        "curtailment_days_share": float((ctx.curtail > 0).any(axis=1).mean()),
        "curtailment_events_per_month": _runs(ctx.curtail > 0) * 30.0 / days,
        "curtailed_energy_share": ce / total_e,
        "curtailed_energy_nonsolar_share": float(curtailed_e[:, nonsolar].sum()) / ce if ce > 0 else float("nan"),
        "curtailed_energy_evening_share": float(curtailed_e[:, evening_ns].sum()) / ce if ce > 0 else float("nan"),
        "solar_curtailment_days_share": float((ctx.surplus > 0).any(axis=1).mean()),
        "solar_mean_pu": float(ctx.solar.mean()),
        "wind_mean_pu": float(ctx.wind.mean()),
    }


def calibration_report(cfg: ContextConfig, seeds: list[int], days: int = 30) -> dict[str, Any]:
    """Mean of each statistic over ``seeds`` against its published target (no tuning happens here)."""
    rows = [calibration_stats(make_context(cfg, s, days)) for s in seeds]
    out: dict[str, Any] = {}
    for k, spec in CALIBRATION_TARGETS.items():
        vals = np.array([r[k] for r in rows], dtype=float)
        out[k] = {"target": spec["target"], "simulated_mean": float(np.nanmean(vals)),
                  "simulated_p10": float(np.nanpercentile(vals, 10)), "simulated_p90": float(np.nanpercentile(vals, 90)),
                  "source": spec["source"]}
    return {"n_seeds": len(seeds), "days": days, "statistics": out,
            "note": "CALIBRATED SYNTHETIC context; targets from MSLDC Sep-2026 summary tables; not a trace reproduction"}
