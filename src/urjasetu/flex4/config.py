"""flex-4.0 configuration. Every value is registered in docs/phase4/02 Part A (A2-A6) unless marked "tunable", which
UrjaSetu's internal parameters may be on development seeds only (A12). Values marked (A) are assumptions with no public
source; sourced values cite their document. Units: A, kVA, kW, kWh, h, minutes where stated, rupees.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field, replace
from typing import Any

AREA_TYPES = ("dense_li", "mixed", "mi_pv", "commercial")
AREA_LABELS = {"dense_li": "Dense low-income residential", "mixed": "Mixed residential and commercial",
               "mi_pv": "Middle-income residential with rooftop PV", "commercial": "Commercial / market"}
RATINGS = (63, 100, 200)
BLOCKS_PER_DAY = 96
BLOCK_H = 0.25
V_PHASE_KV = 0.25  # 433 V line-to-line, 3-phase 4-wire (MMC:MSC/DB/01/2018 cl. 1): 433/sqrt(3) = 250 V


@dataclass(frozen=True)
class LTDBSpec:
    """MSEDCL spec MMC:MSC/DB/01/2018, urban LT distribution box with MCCBs (docs/phase4/00 §4)."""

    kva: int
    i_fl: float          # full-load current per phase (A)
    n_circ: int          # outgoing circuits
    mccb_set: float      # fixed overload setting of each single-pole MCCB (A)
    fuse_in: float       # incoming HRC fuse link (A); gG assumed (class not stated in the spec)
    fuse_tc_h: float     # IS 13703 (Part 1):1993 Table II conventional time for that In (h)


LTDB_SPEC: dict[int, LTDBSpec] = {
    63: LTDBSpec(63, 84.0, 2, 60.0, 100.0, 2.0),
    100: LTDBSpec(100, 133.0, 2, 90.0, 160.0, 2.0),
    200: LTDBSpec(200, 270.0, 3, 120.0, 315.0, 3.0),
}

# Illustrative daily shapes (hourly, peak 1.0; 02 A2.2). Listed hours equal the Part A table.
SHAPES: dict[str, tuple[float, ...]] = {
    "dense_li": (.45, .40, .37, .36, .38, .48, .62, .66, .60, .52, .48, .47,
                 .48, .47, .46, .48, .55, .70, .88, 1.0, .97, .86, .70, .55),
    "mixed": (.42, .38, .35, .34, .36, .44, .56, .64, .66, .68, .70, .70,
              .70, .68, .67, .68, .72, .80, .92, 1.0, .96, .85, .68, .52),
    "mi_pv": (.62, .55, .50, .47, .46, .52, .62, .68, .62, .55, .52, .54,
              .58, .60, .60, .60, .62, .70, .82, .92, .98, 1.0, .92, .76),
    "commercial": (.25, .22, .21, .21, .22, .24, .30, .42, .60, .80, .92, .97,
                   1.0, 1.0, .99, .97, .93, .88, .82, .75, .62, .45, .33, .28),
}
# Peak period in which a clamp reading is taken (02 A4): [start, end) hours.
PEAK_PERIOD_H: dict[str, tuple[float, float]] = {"dense_li": (19.0, 22.0), "mixed": (19.0, 22.0),
                                                 "mi_pv": (20.0, 23.0), "commercial": (11.0, 16.0)}
# A deliberately crude shape used by UrjaSetu only when no DT in the subdivision is metered (control N4).
GENERIC_SHAPE: tuple[float, ...] = tuple([0.5] * 6 + [0.7] * 12 + [1.0] * 5 + [0.6])

# MCCB clause 7.2 (multiples of the setting) and the registered regime curves (02 A3), minutes.
MCCB_KNOTS = (1.05, 1.2, 1.3, 1.4, 2.5, 4.0)
MCCB_MIN_MULTIPLE = 1.05      # conventional non-tripping multiple: no accumulation below it


def _loglog(x: float, x0: float, y0: float, x1: float, y1: float) -> float:
    s = (math.log(y1) - math.log(y0)) / (math.log(x1) - math.log(x0))
    return math.exp(math.log(y0) + s * (math.log(x) - math.log(x0)))


def _conservative_curve() -> tuple[float, ...]:
    # Defined by (1.05, 150), (1.2, 10), (4.0, 2 s); log-log between 1.2 and 4.0 for 1.3, 1.4 and 2.5.
    return (150.0, 10.0, *(_loglog(m, 1.2, 10.0, 4.0, 2.0 / 60.0) for m in (1.3, 1.4, 2.5)), 2.0 / 60.0)


def _lenient_curve() -> tuple[float, ...]:
    # (1.05, 24 h), (1.2, 120), (1.3, 30), (1.4, 10), (2.5, 1); 4.0 extrapolated on the 1.4-2.5 segment.
    return (1440.0, 120.0, 30.0, 10.0, 1.0, _loglog(4.0, 1.4, 10.0, 2.5, 1.0))


MCCB_CONSERVATIVE_MIN = _conservative_curve()
MCCB_LENIENT_MIN = _lenient_curve()
FUSE_X = {"conservative": 1.25, "nominal": 1.425, "lenient": 1.6}   # operating threshold, multiple of In
FUSE_GROSS_MULTIPLE = 2.0       # (A) at >= 2 In the fuse accumulates four times faster
REGIME_U = {"conservative": 0.0, "nominal": 0.5, "lenient": 1.0}    # position in the band, log-time


def _h(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


# The A2.4 calibration result (02 A2.4), recorded in Part B. None until the calibration has run; development and
# holdout runs refuse to start without it.
RHO_MED_CALIBRATED: float | None = 0.6438   # runs/flex4/20261223T082334Z-64944471, commit c2e53e1


@dataclass(frozen=True)
class WorldConfig:
    """The synthetic subdivision (02 A2). ``rho_med`` is passed in from the A2.4 calibration (0.80 is only the
    uncalibrated default used by unit tests)."""

    n_feeders: int = 6
    dts_per_feeder: int = 20
    feeder_dominant: tuple[str, ...] = ("dense_li", "dense_li", "mixed", "mi_pv", "mi_pv", "commercial")
    p_dominant: float = 0.7
    rating_probs: tuple[tuple[str, tuple[float, float, float]], ...] = (
        ("dense_li", (0.35, 0.45, 0.20)), ("mixed", (0.20, 0.50, 0.30)),
        ("mi_pv", (0.10, 0.45, 0.45)), ("commercial", (0.10, 0.40, 0.50)))
    cust_per_kva: tuple[tuple[str, float], ...] = (("dense_li", 2.0), ("mixed", 1.3), ("mi_pv", 0.9),
                                                   ("commercial", 0.6))
    cust_sigma: float = 0.25
    rho_med: float = 0.80                     # uncalibrated default; runs pass RHO_MED_CALIBRATED
    rho_sigma: float = 0.20
    rho_bounds: tuple[float, float] = (0.35, 1.45)
    growth: tuple[float, float] = (0.02, 0.08)
    alpha_phase: tuple[tuple[str, float], ...] = (("dense_li", 25.0), ("mixed", 40.0), ("mi_pv", 50.0),
                                                  ("commercial", 35.0))
    bad_unbalanced_share: float = 0.12
    alpha_bad: float = 6.0
    beta_circuit: float = 5.0
    per_phase_conc: float = 60.0
    sigma_sys: float = 0.04
    sigma_dt: float = 0.05
    phi_dt: float = 0.6
    sigma_block: float = 0.05
    pv_kwp_per_kva: tuple[tuple[str, tuple[float, float]], ...] = (("mi_pv", (0.15, 0.35)),
                                                                   ("commercial", (0.0, 0.10)))
    tie_prob: float = 0.3
    spacing_km: tuple[float, float] = (0.15, 0.45)
    link_factor: float = 0.5
    link_km_bounds: tuple[float, float] = (0.10, 0.40)
    metered_share: float = 0.80
    history_days: int = 90
    horizon_days: int = 30
    # Control and sensitivity switches (02 A9, A14). Defaults are the primary world.
    rho_scale: float = 1.0                   # low-stress world 0.9; N1 0.55
    rho_floor: float | None = None           # N5: every DT's rho >= 0.90
    force_balanced: bool = False             # N1, N3: alpha = beta = 200 for every DT
    zero_context: bool = False               # N2: deficit and curtailment set to 0
    no_ties_or_links: bool = False           # N3

    def area_param(self, table: tuple[tuple[str, Any], ...], area: str) -> Any:
        return dict(table)[area]

    def digest(self) -> str:
        return _h(asdict(self))


@dataclass(frozen=True)
class TruthConfig:
    """The simulated physics (02 A3)."""

    protection: str = "banded"               # banded | conservative | nominal | lenient | off (N8a)
    surge: str = "primary"                   # primary | none | high
    surge_tau_min: float = 45.0
    mccb_restore_h: tuple[float, float, float] = (0.5, 1.5, 4.0)
    fuse_restore_h: tuple[float, float, float] = (1.0, 2.5, 6.0)
    post_restoration_h: float = 3.0
    surge_primary: tuple[float, float, float] = (1.05, 1.20, 1.35)
    surge_high: tuple[float, float, float] = (1.2, 1.4, 1.6)

    def digest(self) -> str:
        return _h(asdict(self))


DATA_VARIANTS: dict[str, tuple[str, float, int]] = {
    # name: (missingness model, share missing, lag days)  (02 A4)
    "D0": ("none", 0.0, 0), "D1": ("mcar", 0.20, 0), "D2": ("mnar", 0.20, 0), "D3": ("none", 0.0, 1),
    "D4": ("mcar", 0.20, 1), "D5": ("mnar", 0.20, 1), "D6": ("mnar", 0.45, 1),
}


@dataclass(frozen=True)
class DataConfig:
    variant: str = "D0"
    meter_noise: float = 0.01
    clamp_noise: float = 0.02
    quarterly_recent_share: float = 0.85
    old_reading_days: tuple[int, int] = (91, 180)
    complaint_record_prob: float = 0.75
    billing_days: tuple[int, int] = (60, 89)
    billing_eff: tuple[tuple[str, float], ...] = (("dense_li", 0.80), ("mixed", 0.92), ("mi_pv", 0.97),
                                                 ("commercial", 0.95))
    mnar_ratio: float = 3.0
    mnar_top_share: float = 0.20
    all_readings_old: bool = False           # N4

    def __post_init__(self) -> None:
        if self.variant not in DATA_VARIANTS:
            raise ValueError(f"unknown data variant {self.variant!r}")

    def digest(self) -> str:
        return _h(asdict(self))


@dataclass(frozen=True)
class Costs:
    """Rupees (02 A6). Cost Data 2024-25 Activity Rates: tender cost central, DPR amount a sensitivity."""

    visit: float = 2_500.0                   # (A)
    rebalance: float = 8_000.0               # (A); no Cost Data item exists
    tie_transfer: float = 5_000.0            # (A)
    link_per_km: float = 333_200.0           # item 1401 tender, Rs 3.332 lakh/km (DPR 4.691)
    link_fixed: float = 10_000.0             # (A)
    aug: tuple[tuple[int, float], ...] = ((63, 234_500.0), (100, 419_600.0), (200, 344_500.0))
    # 63->100 item 1301, 100->200 item 1302, 200: a new 100 kVA DTC item 1203 (tender)

    def aug_cost(self, kva: int) -> float:
        return dict(self.aug)[kva]


COSTS_DPR = Costs(link_per_km=469_100.0, aug=((63, 330_100.0), (100, 590_600.0), (200, 485_000.0)))


@dataclass(frozen=True)
class ActionConfig:
    """The field rule, budget and lead times, identical for every method (01 §6.2, 02 A6). Registered, frozen."""

    k: int = 12
    budget: float = 300_000.0
    visits_per_day: int = 2
    cp_hi: float = 0.90                      # a circuit-phase at >= 90% of its MCCB setting
    even_ok: float = 0.85                    # ... and an even split brings every circuit-phase to <= 85%
    dt_hi: float = 0.95                      # DT at >= 95% of rating
    donor_target: float = 0.80
    recv_max: float = 0.85
    share_max: float = 0.6
    rebalance_eta: float = 0.7
    lead_rebalance: tuple[int, int] = (3, 7)
    lead_tie: tuple[int, int] = (2, 5)
    lead_link: tuple[int, int] = (14, 28)
    lead_aug: tuple[int, int] = (60, 180)
    planned_rebalance_h: float = 1.0
    planned_tie_h: float = 1.0
    planned_link_h: float = 2.0
    planned_start_h: float = 11.0
    corrective_enabled: bool = True          # N8b: inspection only
    costs: Costs = field(default_factory=Costs)

    def digest(self) -> str:
        return _h(asdict(self))


@dataclass(frozen=True)
class EconConfig:
    """G-E1 conversion (02 A8): the platform's assumed running cost spent instead on more of a baseline."""

    platform_per_cycle: float = 5_000.0      # (A) per subdivision per 30 days

    def delta_k(self, visit_cost: float) -> int:
        return math.ceil(self.platform_per_cycle / visit_cost - 1e-9)


@dataclass(frozen=True)
class UrjaConfig:
    """UrjaSetu's own model (02 A5). Structure registered; values tunable on development seeds (A12)."""

    replays: int = 64                        # development change D-4 (was 32): halves the Monte Carlo variance
    day_pool: int = 56
    kappa0: float = 150.0                    # Dirichlet concentration of circuit shares for a fresh reading
    kappa_halflife_days: float = 60.0
    surge_k: float = 1.20                    # assumed, never the truth draw
    surge_tau_min: float = 45.0
    regime: str = "nominal"
    min_valid_share: float = 0.20            # below this a metered DT is modelled like an unmetered one
    complaint_mask_blocks: int = 16          # blocks after an undetected recorded complaint masked as not measured
    drop_ratio: float = 0.75                 # a phase below this x its high reference is masked as censored
    drop_ref_pct: float = 90.0               # the high reference: this percentile over the pool, per block of day
    # censoring reconstruction (development change D-2): a step down that matches losing one circuit whose estimated
    # current was near its MCCB setting starts a censored run; the run ends at a matching step up, a data gap or the cap
    uncensor: bool = True
    step_min_share: float = 0.25             # circuits below this share of a phase are not detectable
    step_hot: float = 0.90                   # the circuit's estimated current before the step, x its MCCB setting
    step_tol: float = 0.12                   # |observed ratio - (1 - share)| for a match
    step_up_frac: float = 0.50               # a restoration step is at least this fraction of the expected jump
    step_cap_blocks: int = 16                # the longest run (4 h, the slowest assumed MCCB reset)
    tie_complaints: bool = True              # risk-list ties broken by recorded complaints, then consequence (D-3)
    conf_high_valid: float = 0.70
    conf_low_valid: float = 0.30
    conf_fresh_days: int = 90
    expected_visit_day: int = 3              # days after the decision, for the predicted action's start
    allhours: bool = False                   # ablation U-allhours: W_ext -> all hours, surge off

    def digest(self) -> str:
        return _h(asdict(self))


def with_(cfg: Any, **kw: Any) -> Any:
    return replace(cfg, **kw)


def registry_digest(world: WorldConfig, truth: TruthConfig, data: DataConfig, action: ActionConfig,
                    urja: UrjaConfig) -> str:
    return _h({"world": asdict(world), "truth": asdict(truth), "data": asdict(data), "action": asdict(action),
               "urja": asdict(urja)})
