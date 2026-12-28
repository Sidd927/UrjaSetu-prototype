"""Paired checkpoint attribution for the safety checkpoints S01/S02 (Stage 5F, N-01; measurement_fp).

OBSERVATIONAL ONLY: derived post hoc from the paired runs; no engine change, no random number. SIMULATED on SYNTHETIC
data. These are matched MODEL comparisons, not real-world causal estimates and not field evidence.

What is compared
    Every acted home-event in the UrjaSetu run U has an event-end checkpoint (S01); an EP-1 event whose participant
    forgot to reconnect also has an overrun-end checkpoint (S02). At each checkpoint, U's true SOC is compared with the
    matched baseline run B's true SOC for the SAME home at the SAME block, against the SAME reserve threshold:

    * the pair (B, U) shares the seed, the configuration and therefore the World (households, batteries, reserve).
      Comparability is CHECKED, not assumed (Stage 5H, F-4): U's household descriptors and reserve come from U's World
      (``pd_.ctx``); B's are derived SEPARATELY from the baseline World (``metrics.context(cfg, world_b)``), and each
      descriptor also carries the starting battery energy that run's own engine recorded (``home['e_start_kwh']``).
      Any difference (identity, transformer, mechanism, chemistry, nameplate, SOH, capacity, critical load, inverter
      efficiency, cut-off, reserve) makes the checkpoint UNCLASSIFIABLE with its reason;
    * the checkpoint block c is the block at whose START the engine evaluates the check: S01 at ``actual_end_t``
      (``engine.end_event`` reads the energy before that block's physics), S02 at the overrun window's ``t_stop``.
      The SOC at the start of block c is ``soc_start[c]`` (= end of block c-1); for c = T (season end) it is the SOC
      at the end of the last block. Nothing after the checkpoint is read, so drain AFTER the checkpoint (for example
      during an outage that starts there) never enters the comparison.
    * the reserve is the true protected reserve r_h of ``metrics.true_reserve_soc`` (the measurement-side copy of
      engine.py:71-74, validated against every engine breach flag), identical for B and U by construction.

    Classification of a valid pair (V_X = SOC_X < r - 1e-9, the engine's own breach convention):

    =========  =========  ======================================
    V_U        V_B        class
    =========  =========  ======================================
    True       False      PAIRED_PROGRAMME_ASSOCIATED_EXPOSURE
    True       True       SHARED_RESERVE_EXPOSURE
    False      True       PAIRED_IMPROVEMENT
    False      False      NEITHER_RUN_BELOW_RESERVE
    =========  =========  ======================================

    and UNCLASSIFIABLE (with a reason) when an observation or the threshold is missing, non-finite or out of range,
    when the two thresholds differ, or when the household descriptors differ. Unclassifiable checkpoints stay in every
    count.

    Severity is kept next to the class, so a shared threshold exposure cannot hide a worse UrjaSetu outcome:
    D_X = max(0, r - SOC_X), dD = D_U - D_B; margins M_X = SOC_X - r, dM = M_U - M_B; all in SOC fraction (0-1) of
    the battery's usable capacity basis ``emax``; kWh = SOC fraction x emax (stored DC energy, the engine's own E basis).

Grid state at the checkpoint
    U and B share every exogenous draw, but trips and shedding depend on load and can differ. The DT cause code of the
    home's transformer is recorded for both runs (energised / fault outage / shedding / trip) at TWO blocks: the
    checkpoint block c (``grid_relation``; for an outage-shortened S01 this is the outage onset) and the preceding block
    c-1 (``grid_relation_preceding``), whose service conditions produced the compared SOC. Each is summarised as a
    relation (both energised, both de-energised, only U de-energised, only B de-energised). Fault outages are
    exogenous and identical in both runs; trips and shedding are treatment-dependent. Nothing is discarded; the
    relation is reported next to every class.

Event level
    A home-event (identity ``metrics.event_key`` = (home, first event block)) is counted ONCE in event totals but keeps
    the class of each of its checkpoints. Events whose checkpoints disagree are MIXED. The event-level outcome
    signature (for example ``S01=NEITHER_RUN_BELOW_RESERVE|S02=PAIRED_PROGRAMME_ASSOCIATED_EXPOSURE``) is tabulated so
    every event-level number can be audited back to checkpoints.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from .config import ScenarioConfig
from .domain import MECH_NAMES
from .engine import CAUSE_FAULT, CAUSE_OK, CAUSE_SHED, CAUSE_TRIP, RunResult
from .metrics import SOC_TOL, PairDerived, context, event_key
from .synth import World

PPA = "PAIRED_PROGRAMME_ASSOCIATED_EXPOSURE"
SHARED = "SHARED_RESERVE_EXPOSURE"
IMPROVED = "PAIRED_IMPROVEMENT"
NEITHER = "NEITHER_RUN_BELOW_RESERVE"
UNCLASSIFIABLE = "UNCLASSIFIABLE"
CLASSES = (PPA, SHARED, IMPROVED, NEITHER, UNCLASSIFIABLE)
VALID_CLASSES = (PPA, SHARED, IMPROVED, NEITHER)
KINDS = ("S01", "S02")
BREACH_EPS = 1e-9          # engine.py:123 breach convention (strictly below r - 1e-9)
SEVERITY_TOL = SOC_TOL     # float32 SOC tolerance: |dD| <= 1e-6 counts as equal severity
SOC_RANGE_TOL = 1e-6
CAUSE_LABELS = {CAUSE_OK: "energised", CAUSE_FAULT: "fault_outage", CAUSE_SHED: "shedding", CAUSE_TRIP: "trip"}
GRID_RELATIONS = ("both_energised", "both_deenergised", "only_urjasetu_deenergised", "only_baseline_deenergised",
                  "unknown")
CHEMS = ("LA", "LFP")
INTERPRETATION = (
    "Observed reserve violations in the UrjaSetu simulation are reported separately from paired baseline comparisons. "
    "Paired programme-associated exposure identifies checkpoints where the UrjaSetu SOC falls below the applicable "
    "reserve while the matched baseline SOC does not. Shared exposure identifies checkpoints where both runs are below "
    "reserve. Paired improvement identifies checkpoints where only the baseline is below reserve. Continuous deficit "
    "differences quantify the relative severity of paired outcomes. All results are synthetic model comparisons and "
    "are not real-world causal estimates.")


# ------------------------------------------------------------------------------------------------ pure core

@dataclass(frozen=True)
class CheckpointObservation:
    """One matched checkpoint: the two SOC values, their thresholds and household descriptors, all in SOC fraction."""

    soc_u: float | None
    soc_b: float | None
    reserve_u: float | None
    reserve_b: float | None
    household_u: tuple[Any, ...] | None
    household_b: tuple[Any, ...] | None
    capacity_kwh: float | None = None


@dataclass(frozen=True)
class CheckpointComparison:
    classification: str
    reason: str | None
    below_u: bool | None
    below_b: bool | None
    deficit_u: float | None
    deficit_b: float | None
    delta_deficit: float | None
    margin_u: float | None
    margin_b: float | None
    delta_margin: float | None
    deficit_u_kwh: float | None
    deficit_b_kwh: float | None
    delta_deficit_kwh: float | None
    severity: str | None   # for valid pairs: "urjasetu_worse", "equal", "urjasetu_better"


def _finite(x: float | None) -> bool:
    return x is not None and isinstance(x, int | float | np.floating | np.integer) and math.isfinite(float(x))


def _unclassifiable(reason: str) -> CheckpointComparison:
    return CheckpointComparison(UNCLASSIFIABLE, reason, None, None, None, None, None, None, None, None, None, None, None,
                                None)


def classify_checkpoint(obs: CheckpointObservation) -> CheckpointComparison:
    """Classify one matched checkpoint and measure its severity. Pure; never raises on bad data (UNCLASSIFIABLE)."""
    for name, v in (("urjasetu SOC", obs.soc_u), ("baseline SOC", obs.soc_b)):
        if not _finite(v):
            return _unclassifiable(f"{name} missing or non-finite")
        if not (-SOC_RANGE_TOL <= float(v) <= 1.0 + SOC_RANGE_TOL):  # type: ignore[arg-type]
            return _unclassifiable(f"{name} outside [0, 1]")
    for name, v in (("urjasetu reserve", obs.reserve_u), ("baseline reserve", obs.reserve_b)):
        if not _finite(v) or not (0.0 < float(v) <= 1.0):  # type: ignore[arg-type]
            return _unclassifiable(f"{name} missing, non-finite or outside (0, 1]")
    if float(obs.reserve_u) != float(obs.reserve_b):  # type: ignore[arg-type]
        return _unclassifiable("reserve thresholds differ between the paired runs")
    if obs.household_u is None or obs.household_b is None:
        return _unclassifiable("household descriptor missing")
    if obs.household_u != obs.household_b:
        return _unclassifiable("household characteristics differ between the paired runs")
    r, su, sb = float(obs.reserve_u), float(obs.soc_u), float(obs.soc_b)  # type: ignore[arg-type]
    below_u, below_b = su < r - BREACH_EPS, sb < r - BREACH_EPS
    cls = {(True, False): PPA, (True, True): SHARED, (False, True): IMPROVED, (False, False): NEITHER}[(below_u, below_b)]
    du, db = max(0.0, r - su), max(0.0, r - sb)
    mu, mb = su - r, sb - r
    dd = du - db
    sev = "urjasetu_worse" if dd > SEVERITY_TOL else ("urjasetu_better" if dd < -SEVERITY_TOL else "equal")
    cap = float(obs.capacity_kwh) if _finite(obs.capacity_kwh) and float(obs.capacity_kwh) > 0 else None  # type: ignore[arg-type]
    return CheckpointComparison(cls, None, below_u, below_b, du, db, dd, mu, mb, mu - mb,
                                du * cap if cap is not None else None, db * cap if cap is not None else None,
                                dd * cap if cap is not None else None, sev)


def soc_at_block_start(soc: np.ndarray, soc_start: np.ndarray, c: int, h: int) -> float | None:
    """True SOC at the START of block c (= end of block c-1); for c == T, the end of the last block. None if out of
    range. Never reads anything after the checkpoint."""
    T = soc.shape[0]
    if 0 <= c < T:
        return float(soc_start[c, h])
    if c == T and T > 0:
        return float(soc[T - 1, h])
    return None


def grid_relation(cause_u: int | None, cause_b: int | None) -> str:
    if cause_u is None or cause_b is None:
        return "unknown"
    off_u, off_b = cause_u != CAUSE_OK, cause_b != CAUSE_OK
    return {(False, False): "both_energised", (True, True): "both_deenergised",
            (True, False): "only_urjasetu_deenergised", (False, True): "only_baseline_deenergised"}[(off_u, off_b)]


# ------------------------------------------------------------------------------------------------ aggregation (pure)

def _zero_counts() -> dict[str, int]:
    return dict.fromkeys(CLASSES, 0)


def summarise(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Checkpoint- and event-level totals from checkpoint records (the dicts produced by ``compute``). Pure.

    Checkpoint level: per kind, eligible / valid / unclassifiable and the class counts; for SHARED pairs the severity
    split; grid relations per class; outage-shortened checkpoints per class.
    Event level: each home-event once. An event has a class if ANY of its checkpoints has it (so these counts can
    overlap and do not sum to the event total); MIXED = checkpoints disagree; the signature table partitions events."""
    ck: dict[str, Any] = {}
    for kind in KINDS:
        rs = [r for r in records if r["kind"] == kind]
        counts = _zero_counts()
        for r in rs:
            counts[r["classification"]] += 1
        shared = [r for r in rs if r["classification"] == SHARED]
        ck[kind] = {
            "eligible": len(rs), "valid": len(rs) - counts[UNCLASSIFIABLE], "unclassifiable": counts[UNCLASSIFIABLE],
            "by_class": counts,
            "urjasetu_below_reserve": sum(1 for r in rs if r["below_u"]),
            "baseline_below_reserve": sum(1 for r in rs if r["below_b"]),
            "shared_severity": {s: sum(1 for r in shared if r["severity"] == s)
                                for s in ("urjasetu_worse", "equal", "urjasetu_better")},
            "delta_deficit_soc_sum_valid": float(sum(r["delta_deficit"] for r in rs if r["delta_deficit"] is not None)),
            "delta_deficit_soc_sum_shared": float(sum(r["delta_deficit"] for r in shared)),
            "delta_deficit_kwh_sum_valid": float(sum(r["delta_deficit_kwh"] for r in rs if r["delta_deficit_kwh"] is not None)),
            "grid_relation_by_class": {c: {g: sum(1 for r in rs if r["classification"] == c and r["grid_relation"] == g)
                                           for g in GRID_RELATIONS} for c in CLASSES},
            "grid_relation_preceding_by_class": {
                c: {g: sum(1 for r in rs if r["classification"] == c and r.get("grid_relation_preceding", "unknown") == g)
                    for g in GRID_RELATIONS} for c in CLASSES},
            "outage_shortened": {"eligible": sum(1 for r in rs if r["outage_shortened"]),
                                 "by_class": {c: sum(1 for r in rs if r["outage_shortened"] and r["classification"] == c)
                                              for c in CLASSES}},
            "unclassifiable_reasons": _reasons(rs),
        }
    events: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for r in records:
        events.setdefault((r["h"], r["start_t"]), []).append(r)
    sig: dict[str, int] = {}
    n: dict[str, int] = dict.fromkeys(("with_s02", "urjasetu_below", "baseline_below", "mixed", "unclassifiable",
                                       "outage_shortened"), 0)
    by_class = dict.fromkeys(CLASSES, 0)
    by_checkpoints = {"S01_only": 0, "S02_only": 0, "both": 0}
    for rs in events.values():
        by_kind = {r["kind"]: r for r in rs}
        if len(by_kind) != len(rs):
            raise ValueError("a home-event has two checkpoints of the same kind")
        classes = {r["classification"] for r in rs}
        n["with_s02"] += "S02" in by_kind
        below = {k for k, r in by_kind.items() if r["below_u"]}
        n["urjasetu_below"] += bool(below)
        n["baseline_below"] += any(bool(r["below_b"]) for r in rs)
        if below:
            by_checkpoints["both" if len(below) == 2 else f"{next(iter(below))}_only"] += 1
        for c in classes:
            by_class[c] += 1
        n["mixed"] += len(classes) > 1
        n["unclassifiable"] += UNCLASSIFIABLE in classes
        n["outage_shortened"] += any(bool(r["outage_shortened"]) for r in rs)
        key = "|".join(f"{k}={by_kind[k]['classification']}" for k in KINDS if k in by_kind)
        sig[key] = sig.get(key, 0) + 1
    ev: dict[str, Any] = {
        "acted_events": len(events), "events_with_s02_checkpoint": n["with_s02"],
        "events_urjasetu_below_reserve": n["urjasetu_below"], "events_baseline_below_reserve": n["baseline_below"],
        "events_with_class": by_class, "events_mixed": n["mixed"], "events_with_unclassifiable": n["unclassifiable"],
        "events_with_outage_shortened_checkpoint": n["outage_shortened"],
        "events_urjasetu_below_by_checkpoints": by_checkpoints, "signatures": dict(sorted(sig.items())),
        "note": "an event is counted under every class one of its checkpoints has, so class counts can overlap; "
                "signatures partition the events"}
    return {"checkpoints": ck, "events": ev}


def _reasons(rs: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rs:
        if r["reason"]:
            out[r["reason"]] = out.get(r["reason"], 0) + 1
    return out


# ------------------------------------------------------------------------------------------------ from the paired runs

HOUSEHOLD_FIELDS = ("hh_id", "dt", "mechanism", "has_inverter", "participant", "lfp", "nominal_kwh", "soh", "emax_kwh",
                    "run_e_start_kwh", "critical_kw", "eta_inv", "cutoff_frac")


def _household(world: World, h: int, emax: np.ndarray, run: RunResult) -> tuple[Any, ...] | None:
    """Descriptors of home h (``HOUSEHOLD_FIELDS``) from ONE run's World, that World's capacity basis ``emax`` and the
    starting battery energy the run's engine recorded. None if the World or the run has no home h."""
    pop = world.pop
    e0 = run.home.get("e_start_kwh")
    if not 0 <= h < pop.n or h >= len(emax) or e0 is None or h >= len(e0):
        return None
    return (pop.hh_id[h], int(pop.dt[h]), int(pop.mechanism[h]), bool(pop.has_inverter[h]), bool(pop.participant[h]),
            bool(pop.lfp[h]), float(pop.nominal_kwh[h]), float(pop.soh[h]), float(emax[h]), float(e0[h]),
            float(pop.critical_kw[h]), float(pop.eta_inv[h]), float(pop.cutoff_frac[h]))


def _stratum(mech: int, lfp: bool) -> str:
    return f"{MECH_NAMES[mech]}_{'LFP' if lfp else 'LA'}"


def checkpoint_records(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult, pd_: PairDerived,
                       world_b: World | None = None) -> list[dict[str, Any]]:
    """One record per checkpoint of every acted U home-event (S01 always; S02 where an overrun window exists).

    ``world`` is the UrjaSetu run's World and ``world_b`` the baseline run's World. The harness simulates both runs on
    one World (``orchestration.execute_pair``), so ``world_b`` defaults to it, but the comparability check is genuine:
    U's descriptors and reserve come from ``pd_.ctx`` (U's World), B's are re-derived independently from ``world_b``
    with ``metrics.context(cfg, world_b)``, and each side also carries its own run's recorded starting energy. A
    baseline World or run that differs for a home makes that home's checkpoints UNCLASSIFIABLE (Stage 5H, F-4)."""
    world_b = world if world_b is None else world_b
    pop = world.pop
    ctx, du, db = pd_.ctx, pd_.urja, pd_.base
    if du.soc.shape != db.soc.shape:
        raise ValueError("paired runs have different SOC array shapes")
    T = du.soc.shape[0]
    ctx_b = context(cfg, world_b)       # the baseline side, derived from the baseline World alone
    r_u, r_b = ctx.reserve, ctx_b.reserve
    windows = {tuple(w["event_key"]): w for w in du.forget_windows}
    records: list[dict[str, Any]] = []
    seen: set[tuple[int, int]] = set()
    for o in du.acted:
        key = event_key(o)
        if key in seen:
            raise ValueError(f"home-event identity is not unique: {key}")
        seen.add(key)
        h = key[0]
        checkpoints = [("S01", int(o["actual_end_t"]), o["end_reason"] == "OUTAGE_SUPERSEDED",
                        "event ended by mains loss" if o["end_reason"] == "OUTAGE_SUPERSEDED" else None)]
        w = windows.get(key)
        if w is not None:
            checkpoints.append(("S02", int(w["t_stop"]), w["ended_by"] == "outage",
                                "overrun cut short by an outage" if w["ended_by"] == "outage" else
                                ("overrun truncated at season end" if w["ended_by"] == "season_end" else None)))
        for kind, c, shortened, note in checkpoints:
            g = min(c, T - 1)   # grid state at the checkpoint block (the last block if c == T) ...
            cu, cb = int(urja.dt_cause[g, pop.dt[h]]), int(base.dt_cause[g, pop.dt[h]])
            gp = c - 1          # ... and at the preceding block, whose service produced the compared SOC
            pu = int(urja.dt_cause[gp, pop.dt[h]]) if 0 <= gp < T else None
            pb = int(base.dt_cause[gp, pop.dt[h]]) if 0 <= gp < T else None
            obs = CheckpointObservation(
                soc_u=soc_at_block_start(du.soc, du.soc_start, c, h), soc_b=soc_at_block_start(db.soc, db.soc_start, c, h),
                reserve_u=float(r_u[h]), reserve_b=float(r_b[h]) if h < len(r_b) else None,
                household_u=_household(world, h, ctx.emax, urja), household_b=_household(world_b, h, ctx_b.emax, base),
                capacity_kwh=float(ctx.emax[h]))
            cmp_ = classify_checkpoint(obs)
            records.append({
                "kind": kind, "h": h, "hh_id": pop.hh_id[h], "start_t": key[1], "block": c,
                "end_reason": o["end_reason"], "stratum": _stratum(int(o["mechanism"]), bool(pop.lfp[h])),
                "outage_shortened": bool(shortened), "outage_note": note,
                "soc_urjasetu": obs.soc_u, "soc_baseline": obs.soc_b, "reserve": obs.reserve_u,
                "capacity_kwh": obs.capacity_kwh,   # emax, the kWh basis (Stage 5H: kWh re-derivable from the record)
                "cause_urjasetu": CAUSE_LABELS.get(cu, str(cu)), "cause_baseline": CAUSE_LABELS.get(cb, str(cb)),
                "grid_relation": grid_relation(cu, cb),
                "cause_urjasetu_preceding": CAUSE_LABELS.get(pu, str(pu)) if pu is not None else None,
                "cause_baseline_preceding": CAUSE_LABELS.get(pb, str(pb)) if pb is not None else None,
                "grid_relation_preceding": grid_relation(pu, pb), **asdict(cmp_)})
    return records


def compute(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult, pd_: PairDerived,
            world_b: World | None = None) -> dict[str, Any]:
    """Paired checkpoint attribution for one pair: totals, strata, event level and the auditable records."""
    records = checkpoint_records(cfg, world, base, urja, pd_, world_b)
    total = summarise(records)
    strata = {}
    for m in MECH_NAMES:
        for c in CHEMS:
            key = f"{m}_{c}"
            strata[key] = summarise([r for r in records if r["stratum"] == key])
    return {"provenance": "SIMULATED (synthetic feeder); post-hoc matched comparison, no engine change",
            "interpretation": INTERPRETATION,
            "classes": {PPA: "U below reserve, matched B at or above", SHARED: "both below reserve",
                        IMPROVED: "only B below reserve", NEITHER: "neither below reserve",
                        UNCLASSIFIABLE: "missing, invalid or non-comparable observation (kept in every count)"},
            "checkpoint_definition": "SOC at the START of the checkpoint block (S01: actual_end_t; S02: overrun t_stop); "
                                     "nothing after the checkpoint is read",
            "severity_definition": "D = max(0, r - SOC); dD = D_U - D_B (SOC fraction of emax; kWh = x emax); "
                                   f"|dD| <= {SEVERITY_TOL} is equal severity",
            "total": total, "strata": strata, "records": records}


def flat(p: dict[str, Any]) -> dict[str, float]:
    """Replicate-row keys (prefix pc_). Counts and sums only; every value finite."""
    t = p["total"]
    out: dict[str, float] = {}
    for kind in KINDS:
        k = t["checkpoints"][kind]
        pre = f"pc_{kind.lower()}"
        out[f"{pre}_eligible"] = k["eligible"]
        out[f"{pre}_valid"] = k["valid"]
        out[f"{pre}_unclassifiable"] = k["unclassifiable"]
        for c in VALID_CLASSES:
            out[f"{pre}_{_short(c)}"] = k["by_class"][c]
        for s, n in k["shared_severity"].items():
            out[f"{pre}_shared_{s}"] = n
        out[f"{pre}_delta_deficit_soc_sum"] = k["delta_deficit_soc_sum_valid"]
        out[f"{pre}_outage_shortened"] = k["outage_shortened"]["eligible"]
        for c in VALID_CLASSES:
            out[f"{pre}_outage_shortened_{_short(c)}"] = k["outage_shortened"]["by_class"][c]
        for g in GRID_RELATIONS:
            out[f"{pre}_grid_{g}"] = sum(k["grid_relation_by_class"][c][g] for c in CLASSES)
    e = t["events"]
    out["pc_events_acted"] = e["acted_events"]
    out["pc_events_urjasetu_below"] = e["events_urjasetu_below_reserve"]
    out["pc_events_baseline_below"] = e["events_baseline_below_reserve"]
    for c in CLASSES:
        out[f"pc_events_{_short(c)}"] = e["events_with_class"][c]
    out["pc_events_mixed"] = e["events_mixed"]
    out["pc_events_outage_shortened_checkpoint"] = e["events_with_outage_shortened_checkpoint"]
    for key, st in p["strata"].items():
        out[f"pc_{key}_events_ppa"] = st["events"]["events_with_class"][PPA]
        out[f"pc_{key}_events_shared"] = st["events"]["events_with_class"][SHARED]
        out[f"pc_{key}_events_improved"] = st["events"]["events_with_class"][IMPROVED]
    return {k: float(v) for k, v in out.items()}


def _short(c: str) -> str:
    return {PPA: "ppa", SHARED: "shared", IMPROVED: "improved", NEITHER: "neither", UNCLASSIFIABLE: "unclassifiable"}[c]


# R0 null control (U identical to B, no events): every count is zero.
NULL_ZERO_PREFIX = "pc_"
