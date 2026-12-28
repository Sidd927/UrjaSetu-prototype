"""Coordination policy (planner) and the independent safety gate.

The planner decides, per 15-minute block, which enrolled inverters to *defer* (not charge now), *hold* briefly after a
transformer is re-energised (stagger), or — in the comparator arm only — *substitute* (serve their own backed load from
the battery). Every proposal then passes the :class:`SafetyGate`, which re-derives each hard rule from raw inputs with
its own code path and vetoes anything that breaks one. The fail-safe is always *normal charging*: a home the programme
cannot see, has not got consent for, or that is below its readiness target simply behaves as it would with no
programme.

The planner sees only what a real coordinator could: the day-ahead context labels, the *reported* state of charge
(with error), nameplate battery data and an assumed (not true) state of health. It never sees the actual deficit, the
true SOH or future faults.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import BLOCKS_PER_DAY, DT_H, PolicyConfig
from .context import HOURS, LABEL_SOLAR, SystemContext

NO_WAIT = 10**6

# Gate rule identifiers (docs/prototype/09 §3). Order = order of evaluation; a veto is attributed to the first rule hit.
RULES = ("G1_CONSENT", "G2_MEDICAL_EXEMPT", "G3_PROGRAMME_ACTIVE", "G4_TELEMETRY_FRESH", "G5_HOUSEHOLD_OVERRIDE",
         "G6_READINESS", "G7_MAX_DEFERRAL")


def readiness_targets(nominal_kwh: np.ndarray, cutoff: np.ndarray, eta_inv: np.ndarray, has_inverter: np.ndarray,
                      backed_night_p90_kw: np.ndarray, pol: PolicyConfig) -> np.ndarray:
    """SOC that must be held before any deferral: cut-off + ``readiness_hours`` of the home's 90th-percentile night
    backed load x margin, on an *assumed* (conservative) SOH. Floor ``readiness_min_soc``; 1.0 means never defer."""
    emax_est = nominal_kwh * pol.assumed_soh
    need_kwh = backed_night_p90_kw * pol.readiness_hours * pol.readiness_margin
    with np.errstate(divide="ignore", invalid="ignore"):
        r = cutoff + np.where(emax_est > 0, need_kwh / (eta_inv * emax_est), np.inf)
    return np.where(has_inverter, np.clip(r, pol.readiness_min_soc, 1.0), 1.0)


def next_solar_wait(ctx: SystemContext) -> np.ndarray:
    """Blocks from each block until the next forecast solar-window block, looking at most to the end of the next day
    (a day-ahead forecast). ``NO_WAIT`` when none is visible."""
    S = ctx.label.shape[0]
    flat = ctx.label.reshape(-1)
    T = flat.size
    out = np.full(T, NO_WAIT, dtype=np.int64)
    nxt = NO_WAIT
    horizon_end = np.minimum((np.arange(T) // BLOCKS_PER_DAY + 2) * BLOCKS_PER_DAY, S * BLOCKS_PER_DAY)
    for t in range(T - 1, -1, -1):
        if flat[t] == LABEL_SOLAR:
            nxt = t
        out[t] = nxt - t if nxt < horizon_end[t] else NO_WAIT
    return out


def substitution_start(ctx: SystemContext, pol: PolicyConfig) -> np.ndarray:
    """Comparator arm: per day, the block at which evening substitution starts (centred on the forecast deficit peak
    after 17:00), or -1 on days without a forecast evening gap."""
    late = HOURS >= 17.0
    first = int(np.flatnonzero(late)[0])
    peak = first + np.argmax(-ctx.fc_margin[:, late], axis=1)
    start = np.clip(peak - pol.substitution_blocks // 2, first, BLOCKS_PER_DAY - pol.substitution_blocks)
    return np.where(ctx.fc_gap_day, start, -1)


@dataclass
class GateInputs:
    """Raw per-home facts the gate re-checks (all length H)."""

    enrolled: np.ndarray
    medical: np.ndarray
    comm_ok: np.ndarray
    stale: np.ndarray
    override: np.ndarray
    soc_lcb: np.ndarray
    deferred_blocks: np.ndarray   # blocks the current deferral has already lasted
    programme_active: bool
    nominal_kwh: np.ndarray
    cutoff: np.ndarray
    eta_inv: np.ndarray
    has_inverter: np.ndarray
    backed_night_p90_kw: np.ndarray


@dataclass
class SafetyGate:
    """Independent re-check of every planner proposal. Holds its own copy of the policy limits."""

    pol: PolicyConfig
    soc_sigma: float
    vetoes: dict[str, int] = field(default_factory=lambda: dict.fromkeys(RULES, 0))
    approved: dict[str, int] = field(default_factory=lambda: {"defer": 0, "hold": 0, "substitute": 0})
    _ready: np.ndarray | None = None

    def _readiness(self, g: GateInputs) -> np.ndarray:
        # Deliberately a separate implementation from readiness_targets() (tests assert they agree).
        if self._ready is None:
            cap_assumed = g.nominal_kwh * self.pol.assumed_soh
            hours = self.pol.readiness_hours * self.pol.readiness_margin
            r = np.ones_like(cap_assumed)
            ok = g.has_inverter & (cap_assumed > 0)
            r[ok] = g.cutoff[ok] + g.backed_night_p90_kw[ok] * hours / (g.eta_inv[ok] * cap_assumed[ok])
            self._ready = np.minimum(np.maximum(r, self.pol.readiness_min_soc), 1.0)
        return self._ready

    def check(self, kind: str, proposed: np.ndarray, g: GateInputs, floor: np.ndarray | None = None,
              max_blocks: int | None = None) -> np.ndarray:
        """Return the approved subset of ``proposed``. ``floor`` overrides the readiness SOC (stagger uses the
        minimum-SOC floor); ``max_blocks`` enables the maximum-deferral rule."""
        live = proposed.copy()
        sigma_ok = self.soc_sigma <= self.pol.max_soc_sigma
        tests: list[tuple[str, np.ndarray]] = [
            ("G1_CONSENT", g.enrolled),
            ("G2_MEDICAL_EXEMPT", ~g.medical),
            ("G3_PROGRAMME_ACTIVE", np.full(live.shape, g.programme_active and sigma_ok)),
            ("G4_TELEMETRY_FRESH", g.comm_ok & ~g.stale),
            ("G5_HOUSEHOLD_OVERRIDE", ~g.override),
            ("G6_READINESS", g.soc_lcb >= (self._readiness(g) if floor is None else floor) - 1e-12),
        ]
        if max_blocks is not None:
            tests.append(("G7_MAX_DEFERRAL", g.deferred_blocks < max_blocks))
        for rule, ok in tests:
            bad = live & ~ok
            if bad.any():
                self.vetoes[rule] += int(bad.sum())
                live &= ok
        self.approved[kind] += int(live.sum())
        return live


@dataclass
class PlannerCounters:
    defer_candidates: int = 0
    defer_excluded_readiness: int = 0
    defer_excluded_control: int = 0      # fail-safe reversions: wanted, but no consent/telemetry/override/e-stop
    defer_excluded_max: int = 0
    headroom_deferrals: int = 0
    hold_candidates: int = 0
    substitution_candidates: int = 0


def taper(soc: np.ndarray) -> np.ndarray:
    """Charge-acceptance taper (as lab engine): full rate below 80% SOC, falling to 15% at full."""
    return np.where(soc < 0.8, 1.0, np.clip(1.0 - 0.85 * (soc - 0.8) / 0.2, 0.15, 1.0))


def max_deferral_blocks(pol: PolicyConfig) -> int:
    return round(pol.max_deferral_hours / DT_H)
