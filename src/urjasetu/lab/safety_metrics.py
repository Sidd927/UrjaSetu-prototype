"""Safety measurement S01-S11 (Stage 4 v1.3, 02 section B; WS-02; measurement_fp).

OBSERVATIONAL ONLY: derived post hoc from the paired runs (``metrics.derive_pair``); no engine change, no RNG from the
simulation's streams. All results are SIMULATED on SYNTHETIC data.

Interpretation rules (REQ-SAF-MEAS-00, REQ-SAF-RPT-01..04):
* Being below the reserve is not automatically a violation; outages legitimately drain batteries.
* "Paired programme-associated" exposure compares the UrjaSetu run U with its paired baseline B for the same home and
  block. The aggregate paired difference is the MODEL's estimate of the intervention's effect on exposure; it is NOT a
  causal attribution of any individual block or episode, and it is not a real-world causal claim.
* State labels are HEURISTIC (priority order + a lookback window that is a convention, default 96 blocks).
* Raw numerators, denominators and group/stratum breakdowns are always kept next to any rate.
* Zero observed violations is never proof of safety: report the count, its denominator and an upper bound.
* Crude pooled rates must not be compared across arms with different composition (``compare_rates``).
* EP-4 caveat: local termination and pre-start checks in the engine read TRUE SOC (engine.py:211, 423-428), so EP-4
  violations may be structurally impossible in this model; a zero there can be a modelling artefact.

Primary safety rate (Stage 5B, F-05). ``viol_per_1000_acted_<mech>_<chem>`` counts DISTINCT acted home-events (identity
``metrics.event_key`` = (home, first event block)) with a reserve violation at EITHER checkpoint: event end (S01) or the
end of the EP-1 overrun window that follows that same event (S02). An event that violates at both checkpoints is counted
once. The checkpoint counts (S01 only, S02 only, both) are reported next to it, so event-end and overrun exposure stay
distinguishable.

Outage-shortened events (Stage 5D; clarification of 02 B.1). An acted event is OUTAGE-SHORTENED if it ended because
mains was lost (``end_reason == OUTAGE_SUPERSEDED``; S01 is then evaluated at the outage onset) or if its EP-1 overrun
window was cut short by an outage (``ended_by == "outage"``; S02 is then evaluated at the last energised block). Their
observed violations are INCLUDED in the primary rate (conservative observed exposure) and ALSO counted separately per
stratum; the outage-shortened label is kept.

Observed versus paired (Stage 5F, N-01; supersedes the Stage 5D wording). The primary rate counts OBSERVED reserve
violations in the UrjaSetu run. How they relate to the programme is MEASURED, not asserted: ``paired_checkpoints``
compares, at every S01/S02 checkpoint of every acted event, UrjaSetu's SOC with the matched baseline's SOC for the same
home at the same block and reserve, and classifies the pair (programme-associated, shared, improvement, neither,
unclassifiable) with the continuous deficit difference. These are synthetic model comparisons, not real-world causal
estimates. Outage-shortened checkpoints are classified by the same rule; drain after the checkpoint is never counted.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .config import DT_H, ScenarioConfig
from .domain import MECH_NAMES
from .engine import RunResult
from .metrics import (
    CRIT_EPS,
    HEURISTIC_LABELS,
    LABEL_ORDER,
    LOOKBACK_BLOCKS,
    LOOKBACK_SENSITIVITY,
    SOC_TOL,
    PairDerived,
    event_key,
    heuristic_label_masks,
    heuristic_labels,
)
from .paired_checkpoints import INTERPRETATION as PAIRED_INTERPRETATION
from .paired_checkpoints import compute as compute_paired_checkpoints
from .paired_checkpoints import flat as flat_paired
from .synth import World

__all__ = ["LABEL_ORDER", "LOOKBACK_BLOCKS", "LOOKBACK_SENSITIVITY", "CompositionGuardError", "across_seeds",
           "compare_rates", "compute", "design_effect", "flat", "heuristic_labels", "paired_exposure",
           "seed_cluster_ratio", "zero_count_upper_bounds"]

RAMP_FOLLOW_BLOCKS = 48              # S04 window extension L (declared)
CHEMS = ("LA", "LFP")
CAVEAT_EP4 = ("EP-4 local termination and pre-start checks use true SOC in the engine (engine.py:211, 423-428); "
              "a zero EP-4 count may be a modelling artefact, not evidence of safety")
CAVEAT_ZERO = "zero observed is never proof of safety; see the denominator and the upper bound"
CAVEAT_PAIRED = ("paired programme-associated exposure: U vs its paired baseline B; the aggregate is the model's estimate "
                 "of the intervention's effect, not a causal attribution of any block or episode")
CAVEAT_OBSERVED = ("S01/S02 and the primary rate are OBSERVED reserve violations in the UrjaSetu simulation at "
                   "programme checkpoints (event end, overrun end), including outage-shortened events (also counted "
                   "separately). Their relation to the programme is measured by the paired checkpoint comparison "
                   "(paired_checkpoints): " + PAIRED_INTERPRETATION)
CAVEATS = (CAVEAT_PAIRED, CAVEAT_OBSERVED, CAVEAT_ZERO, CAVEAT_EP4)
PRIMARY_RATE_DEFINITION = ("distinct acted home-events with SOC < r_h at event end (S01) OR at the end of the EP-1 "
                           "overrun window following the same event (S02), per 1,000 acted home-events in the stratum")


class CompositionGuardError(ValueError):
    """Raised when a crude pooled rate would be compared across arms (REQ-SAF-RPT-01)."""


def _runs(mask_1d: np.ndarray) -> list[tuple[int, int]]:
    """(start, stop) of runs of True in a 1-D boolean array."""
    m = np.concatenate([[False], mask_1d, [False]])
    d = np.diff(m.astype(np.int8))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist(), strict=True))


def _stratum(mech: int, lfp: bool) -> str:
    return f"{MECH_NAMES[mech]}_{'LFP' if lfp else 'LA'}"


def paired_exposure(soc_u: np.ndarray, soc_b: np.ndarray, reserve: np.ndarray, inv: np.ndarray) -> dict[str, np.ndarray]:
    """02 B.4 per (block, home): below-reserve in U and B, paired excess (U only), paired relieved (B only), and the
    positive depth difference. Pure function of its inputs (property-tested)."""
    below_u = (soc_u < reserve[None, :] - SOC_TOL) & inv[None, :]
    below_b = (soc_b < reserve[None, :] - SOC_TOL) & inv[None, :]
    depth_u = np.maximum(reserve[None, :] - soc_u, 0.0)
    depth_b = np.maximum(reserve[None, :] - soc_b, 0.0)
    return {"below_u": below_u, "below_b": below_b, "excess": below_u & ~below_b, "relieved": below_b & ~below_u,
            "depth_u": depth_u, "excess_depth": np.maximum(depth_u - depth_b, 0.0) * inv[None, :]}


def _exposure_counts(px: dict[str, np.ndarray], m: np.ndarray) -> dict[str, int]:
    return {"homes": int(m.sum()), "paired_excess_blocks": int(px["excess"][:, m].sum()),
            "paired_relieved_blocks": int(px["relieved"][:, m].sum()),
            "below_reserve_blocks_urjasetu": int(px["below_u"][:, m].sum()),
            "below_reserve_blocks_baseline": int(px["below_b"][:, m].sum())}


def _episode_label(masks: dict[str, np.ndarray], h: int, t_a: int, t_z: int) -> str:
    """Majority heuristic label of an episode (ties broken by B.5 priority order)."""
    counts = {k: int(v[t_a:t_z, h].sum()) for k, v in masks.items()}
    return max(HEURISTIC_LABELS, key=lambda k: (counts.get(k, 0), -HEURISTIC_LABELS.index(k)))


def _event_checkpoints(world: World, urja: RunResult, pd_: PairDerived) -> tuple[dict[str, dict[str, Any]], list[float],
                                                                                    list[dict[str, Any]]]:
    """S01/S02 per acted home-event (unique identity), stratified by mechanism x chemistry."""
    pop, du = world.pop, pd_.urja
    r = pd_.ctx.reserve
    T = du.soc.shape[0]
    strata: dict[str, dict[str, Any]] = {
        f"{m}_{c}": {"called": 0, "acted": 0, "s01_violations": 0, "s01_outage_superseded": 0, "forget_windows": 0,
                     "s02_violations": 0, "viol_events": 0, "s01_only": 0, "s02_only": 0, "s01_and_s02": 0,
                     "outage_superseded_events": 0, "overrun_ended_by_outage_events": 0,
                     "s02_violations_overrun_ended_by_outage": 0, "outage_shortened_events": 0,
                     "viol_events_outage_shortened": 0, "viol_events_not_outage_shortened": 0}
        for m in MECH_NAMES for c in CHEMS}
    for o in urja.outcomes:
        strata[_stratum(o["mechanism"], bool(pop.lfp[o["h"]]))]["called"] += 1
    events: dict[tuple[int, int], dict[str, Any]] = {}
    depths: list[float] = []
    for o, rec in zip(du.acted, du.breach_recon, strict=True):
        key = event_key(o)
        if key in events:
            raise ValueError(f"home-event identity is not unique: {key}")
        events[key] = {"stratum": _stratum(o["mechanism"], bool(pop.lfp[o["h"]])), "s01": bool(o["reserve_breach"]),
                       "s02": False, "outage_superseded": o["end_reason"] == "OUTAGE_SUPERSEDED",
                       "overrun_ended_by_outage": False}
        if o["reserve_breach"]:                      # the engine's own flag (engine.py:123-125)
            depths.append(rec["reserve"] - rec["soc_end"])
    s02_list = []
    for w in du.forget_windows:
        h = w["h"]
        ev = events.get(tuple(w["event_key"]))
        if ev is None:
            raise ValueError(f"forget window without an acted event: {w['event_key']}")
        strata[ev["stratum"]]["forget_windows"] += 1
        if w["blocks"] > 0:
            end_soc = float(du.soc[w["t_stop"] - 1, h])
            min_soc = float(du.soc[w["t_start"]:w["t_stop"], h].min())
        else:
            end_soc = min_soc = float(du.soc_start[w["t_start"], h]) if w["t_start"] < T else float(du.soc[T - 1, h])
        viol = bool(end_soc < r[h] - 1e-9)
        ev["s02"] = ev["s02"] or viol
        strata[ev["stratum"]]["s02_violations"] += int(viol)
        if w["ended_by"] == "outage":
            ev["overrun_ended_by_outage"] = True
            strata[ev["stratum"]]["s02_violations_overrun_ended_by_outage"] += int(viol)
        s02_list.append({"violation": viol, "depth_end": max(0.0, float(r[h]) - end_soc),
                         "depth_min": max(0.0, float(r[h]) - min_soc), "blocks": w["blocks"], "ended_by": w["ended_by"]})
    for ev in events.values():
        s = strata[ev["stratum"]]
        s["acted"] += 1
        s["s01_violations"] += ev["s01"]
        s["s01_outage_superseded"] += ev["s01"] and ev["outage_superseded"]
        s["viol_events"] += ev["s01"] or ev["s02"]
        s["s01_only"] += ev["s01"] and not ev["s02"]
        s["s02_only"] += ev["s02"] and not ev["s01"]
        s["s01_and_s02"] += ev["s01"] and ev["s02"]
        shortened = ev["outage_superseded"] or ev["overrun_ended_by_outage"]
        violating = ev["s01"] or ev["s02"]
        s["outage_superseded_events"] += ev["outage_superseded"]
        s["overrun_ended_by_outage_events"] += ev["overrun_ended_by_outage"]
        s["outage_shortened_events"] += shortened
        s["viol_events_outage_shortened"] += shortened and violating
        s["viol_events_not_outage_shortened"] += violating and not shortened
    return strata, depths, s02_list


def _s04(world: World, pd_: PairDerived, px: dict[str, np.ndarray], cut_u: np.ndarray, cut_b: np.ndarray,
         n_part: int) -> dict[str, Any]:
    """S04 restoration exposure over EVERY ramped home-restoration: EP-4 restoration ramps and EP-3 holds.

    Each application's window is [start, end + L). The next outage onset of the home within that window is found per
    application, but deficits (S04a) and harm (S04c) are counted once per DISTINCT (home, outage onset), so overlapping
    windows that precede the same outage are not double-counted. S04b counts paired-excess blocks in the UNION of the
    windows per home (each block once) and its episodes."""
    du, db = pd_.urja, pd_.base
    T = du.soc.shape[0]
    apps = [("restore", w["h"], w["t"], min(w["until"] + RAMP_FOLLOW_BLOCKS, T))
            for w in du.ramp_windows if w["kind"] == "restore"]
    apps += [("hold", w["h"], w["t"], min(w["t_stop"] + RAMP_FOLLOW_BLOCKS, T)) for w in du.hold_windows]
    union = np.zeros_like(px["excess"])
    distinct: dict[tuple[int, int], dict[str, Any]] = {}
    followed = {"restore": 0, "hold": 0}
    for kind, h, t0, stop in apps:
        union[t0:stop, h] = True
        mh = du.mains_home[:, h]
        onsets = [t for t in range(max(t0, 1), stop) if not mh[t] and mh[t - 1]]
        if not onsets:
            continue
        followed[kind] += 1
        to = onsets[0]
        rec = distinct.get((h, to))
        if rec is None:
            back = to
            while back < T and not mh[back]:
                back += 1
            u_bad = bool(cut_u[to:back, h].any() or (du.crit_uns[to:back, h] > CRIT_EPS).any())
            b_bad = bool(cut_b[to:back, h].any() or (db.crit_uns[to:back, h] > CRIT_EPS).any())
            rec = distinct[(h, to)] = {
                "deficit_kwh": max(0.0, float(db.energy_start[to, h] - du.energy_start[to, h])),
                "harm": u_bad and not b_bad,
                "more_critical_unserved_in_u": float(du.crit_uns[to:back, h].sum() - db.crit_uns[to:back, h].sum()) > 1e-6,
                "kinds": set()}
        rec["kinds"].add(kind)
    in_ramp = px["excess"] & union
    s04b_episodes = sum(len(_runs(in_ramp[:, h])) for h in np.flatnonzero(in_ramp.any(axis=0)).tolist())
    deficits = [v["deficit_kwh"] for v in distinct.values()]
    harm = sum(v["harm"] for v in distinct.values())
    n_apps = len(apps)
    by_kind = {}
    for kind in ("restore", "hold"):
        dk = [v for v in distinct.values() if kind in v["kinds"]]
        by_kind[kind] = {"applications": sum(1 for a in apps if a[0] == kind), "applications_followed_by_outage": followed[kind],
                         "distinct_next_outages": len(dk), "deficit_at_next_outage_kwh_sum": float(sum(v["deficit_kwh"] for v in dk)),
                         "paired_harm_events": sum(v["harm"] for v in dk)}
    return {"applications_total": n_apps, "ramp_applications": by_kind["restore"]["applications"],
            "ep3_holds": by_kind["hold"]["applications"], "by_kind": by_kind,
            "applications_followed_by_outage": followed["restore"] + followed["hold"],
            "distinct_next_outages": len(distinct),
            "deficit_at_next_outage_kwh_sum": float(sum(deficits)),
            "deficit_at_next_outage_kwh_max": float(max(deficits, default=0.0)),
            "paired_excess_blocks_in_ramp_windows": int(in_ramp.sum()), "s04b_episodes": int(s04b_episodes),
            "paired_harm_events": int(harm),
            "outages_with_more_critical_unserved_in_u": int(sum(v["more_critical_unserved_in_u"] for v in distinct.values())),
            "harm_definition": "distinct next-outage episode (home, onset) in which U reaches cut-off OR has critical "
                               "unserved energy (reconstructed per block, validated), and B does neither",
            "window": f"[application start, application end + {RAMP_FOLLOW_BLOCKS} blocks); EP-4 ramp end = planned "
                      "ramp_until; EP-3 hold end = actual release",
            "rates": {"s04b_episodes_per_1000_ramped_restorations": 1000 * s04b_episodes / n_apps if n_apps else None,
                      "s04c_harm_per_1000_ramped_restorations": 1000 * harm / n_apps if n_apps else None,
                      "s04c_harm_per_participant_season": harm / n_part if n_part else None,
                      "numerators": {"s04b_episodes": int(s04b_episodes), "s04c_harm_events": int(harm)},
                      "denominator_ramped_home_restorations": n_apps, "denominator_participant_seasons": n_part}}


def compute(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult, pd_: PairDerived) -> dict[str, Any]:
    pop = world.pop
    ctx, db, du = pd_.ctx, pd_.base, pd_.urja
    inv = ctx.emax > 0
    n_part = int(ctx.groups["P"].sum())

    # ---- S01 / S02 / S03 per unique acted home-event, stratified by mechanism x chemistry
    strata, depths, s02_list = _event_checkpoints(world, urja, pd_)
    acted = sum(s["acted"] for s in strata.values())
    s01 = {"violations": sum(s["s01_violations"] for s in strata.values()), "acted": acted, "called": len(urja.outcomes),
           "depth_soc_max": float(max(depths, default=0.0)), "depth_soc_mean": float(np.mean(depths)) if depths else 0.0,
           "outage_superseded_violations": sum(s["s01_outage_superseded"] for s in strata.values())}
    s02 = {"forget_windows": len(s02_list), "overrun_end_violations": sum(x["violation"] for x in s02_list),
           "windows_ended_by": {k: sum(1 for x in s02_list if x["ended_by"] == k) for k in ("timer", "outage", "season_end")}}
    s03 = {"min_soc_depth_max": float(max((x["depth_min"] for x in s02_list), default=0.0)),
           "end_depth_max": float(max((x["depth_end"] for x in s02_list), default=0.0)),
           "overrun_blocks_total": int(sum(x["blocks"] for x in s02_list))}
    checkpoints = {k: sum(s[k] for s in strata.values())
                   for k in ("viol_events", "s01_only", "s02_only", "s01_and_s02", "outage_superseded_events",
                             "overrun_ended_by_outage_events", "outage_shortened_events", "viol_events_outage_shortened",
                             "viol_events_not_outage_shortened")}
    checkpoints.update({"acted": acted, "definition": PRIMARY_RATE_DEFINITION, "exposure_basis": CAVEAT_OBSERVED})

    # ---- S05 paired programme-associated below-reserve exposure (inverter homes only)
    px = paired_exposure(du.soc, db.soc, ctx.reserve, inv)
    excess = px["excess"]
    masks96 = heuristic_label_masks(du.labels, excess, LOOKBACK_BLOCKS)
    episodes: list[dict[str, Any]] = []
    for h in np.flatnonzero(excess.any(axis=0)).tolist():
        for t_a, t_z in _runs(excess[:, h]):
            episodes.append({
                "h": h, "hh_id": pop.hh_id[h], "seed": cfg.seed, "arm": "urjasetu (paired vs baseline)",
                "t": t_a, "blocks": t_z - t_a, "duration_h": (t_z - t_a) * DT_H,
                "max_depth_soc": float(px["depth_u"][t_a:t_z, h].max()),
                "mechanism": MECH_NAMES[pop.mechanism[h]] if pop.mechanism[h] >= 0 else None,
                "participant": bool(pop.participant[h]), "chemistry": "LFP" if pop.lfp[h] else "LA",
                "soh": float(pop.soh[h]), "critical_kw": float(pop.critical_kw[h]),
                "heuristic_label": _episode_label(masks96, h, t_a, t_z),
                "critical_load_lost": bool((du.crit_uns[t_a:t_z, h] > db.crit_uns[t_a:t_z, h] + CRIT_EPS).any())})
    by_group = {g: _exposure_counts(px, m) for g, m in ctx.groups.items() if g != "NI"}
    by_stratum = {}
    for i, mech in enumerate(MECH_NAMES):
        for chem, is_lfp in (("LA", False), ("LFP", True)):
            by_stratum[f"P_{mech}_{chem}"] = _exposure_counts(px, ctx.groups["P"] & (pop.mechanism == i) & (pop.lfp == is_lfp))
    for chem, is_lfp in (("LA", False), ("LFP", True)):
        by_stratum[f"INP_{chem}"] = _exposure_counts(px, ctx.groups["INP"] & (pop.lfp == is_lfp))
    labels = {f"lookback_{w}": heuristic_labels(du.labels, excess, w) for w in LOOKBACK_SENSITIVITY}
    durations = np.array([e["blocks"] for e in episodes]) if episodes else np.zeros(0)
    s05 = {"paired_excess_blocks": int(excess.sum()), "paired_relieved_blocks": int(px["relieved"].sum()),
           "paired_excess_depth_soc_h": float(px["excess_depth"][excess].sum() * DT_H),
           "below_reserve_blocks_urjasetu": int(px["below_u"].sum()), "below_reserve_blocks_baseline": int(px["below_b"].sum()),
           "episodes": len(episodes), "by_group": by_group, "by_mechanism_chemistry": by_stratum,
           "heuristic_labels": labels,
           "heuristic_labels_status": "HEURISTIC: priority order and lookback window are conventions, not causal attribution",
           "interpretation": CAVEAT_PAIRED}
    # ---- S06/S07 depth and duration of paired-excess episodes; worst cases with full context
    worst = sorted(episodes, key=lambda e: (-e["max_depth_soc"], -e["blocks"]))[:10]
    s06 = {"max_depth_soc": float(max((e["max_depth_soc"] for e in episodes), default=0.0)), "worst_episodes": worst}
    s07 = {"max_blocks": int(durations.max(initial=0)), "p90_blocks": float(np.percentile(durations, 90)) if len(durations) else 0.0,
           "mean_blocks": float(durations.mean()) if len(durations) else 0.0,
           "max_hours": float(durations.max(initial=0) * DT_H)}
    # ---- S08 batteries at cut-off, paired, by heuristic U-state label
    cut_u = (du.energy <= ctx.emin[None, :] + 1e-9) & inv[None, :]
    cut_b = (db.energy <= ctx.emin[None, :] + 1e-9) & inv[None, :]
    s08: dict[str, Any] = {"label_status": "HEURISTIC U-state label of the episode's first block (lookback 96)"}
    for name, m in (("urjasetu_only", cut_u & ~cut_b), ("baseline_only", cut_b & ~cut_u), ("both", cut_u & cut_b)):
        lm = heuristic_label_masks(du.labels, m, LOOKBACK_BLOCKS)
        ep_by_label = dict.fromkeys(HEURISTIC_LABELS, 0)
        n_ep = 0
        for h in np.flatnonzero(m.any(axis=0)).tolist():
            for t_a, _ in _runs(m[:, h]):
                n_ep += 1
                ep_by_label[next(k for k in HEURISTIC_LABELS if lm[k][t_a, h])] += 1
        s08[f"{name}_blocks"] = int(m.sum())
        s08[f"{name}_episodes"] = n_ep
        s08[f"{name}_episodes_by_label"] = ep_by_label
        s08[f"{name}_blocks_by_label"] = {k: int(v.sum()) for k, v in lm.items()}

    # ---- S04 restoration exposure (EP-4 ramps and EP-3 holds; deduplicated per next outage)
    s04 = _s04(world, pd_, px, cut_u, cut_b, n_part)

    # ---- S09 rates with explicit numerators and denominators (composition guard on any cross-arm comparison)
    rates = {}
    for key, s in strata.items():
        a, c = s["acted"], s["called"]
        rates[key] = {**s,
                      "viol_per_1000_acted": 1000 * s["viol_events"] / a if a else None,
                      "viol_per_1000_called": 1000 * s["viol_events"] / c if c else None,
                      "s01_per_1000_acted": 1000 * s["s01_violations"] / a if a else None,
                      "s02_per_1000_acted": 1000 * s["s02_violations"] / a if a else None,
                      "overrun_viol_per_1000_forget_windows": 1000 * s["s02_violations"] / s["forget_windows"]
                      if s["forget_windows"] else None,
                      "upper95_per_1000_acted_if_zero": 1000 * 3 / a if a and not s["viol_events"] else None}
    s09 = {"strata": rates, "primary_rate": "viol_per_1000_acted", "primary_rate_definition": PRIMARY_RATE_DEFINITION,
           "ramp_exposure_per_1000_ramped_restorations": s04["rates"]["s04c_harm_per_1000_ramped_restorations"],
           "paired_excess_exposure_h_per_participant_season": float(excess[:, ctx.groups["P"]].sum() * DT_H / max(n_part, 1)),
           "paired_excess_exposure_h_per_1000_inverter_home_seasons":
               float(1000 * excess.sum() * DT_H / max(int(inv.sum()), 1)),
           "composition_guard": "compare across arms only within a stratum or after direct standardisation (compare_rates)"}
    return {"provenance": "SIMULATED (synthetic feeder); post-hoc measurement, no engine change",
            "caveats": list(CAVEATS),
            "s01_event_end": s01, "s02_overrun_end": s02, "s03_overrun_minimum": s03,
            "s01_s02_event_checkpoints": checkpoints, "s04_restoration_ramp": s04,
            "s05_paired_exposure": s05, "s06_depth": s06, "s07_duration": s07, "s08_cutoff": s08, "s09_rates": s09,
            # The baseline run was simulated on the pair's World (orchestration.execute_pair); paired_checkpoints
            # re-derives the baseline side from it independently and checks comparability per checkpoint (F-4).
            "paired_checkpoints": compute_paired_checkpoints(cfg, world, base, urja, pd_, world_b=world)}


def flat(s: dict[str, Any]) -> dict[str, float]:
    """Scalar subset used as replicate-row keys (prefix s_). All finite floats."""
    s01, s02, s03, s04, s05 = s["s01_event_end"], s["s02_overrun_end"], s["s03_overrun_minimum"], s["s04_restoration_ramp"], s["s05_paired_exposure"]
    ck = s["s01_s02_event_checkpoints"]
    out: dict[str, float] = {
        "s01_violations": s01["violations"], "s01_acted": s01["acted"], "s01_called": s01["called"],
        "s01_depth_soc_max": s01["depth_soc_max"],
        "s02_forget_windows": s02["forget_windows"], "s02_overrun_end_violations": s02["overrun_end_violations"],
        "s01_s02_viol_events": ck["viol_events"], "s01_only_events": ck["s01_only"], "s02_only_events": ck["s02_only"],
        "s01_and_s02_events": ck["s01_and_s02"],
        "s01_outage_superseded_violations": s01["outage_superseded_violations"],
        "outage_superseded_events": ck["outage_superseded_events"],
        "overrun_ended_by_outage_events": ck["overrun_ended_by_outage_events"],
        "outage_shortened_events": ck["outage_shortened_events"],
        "outage_shortened_viol_events": ck["viol_events_outage_shortened"],
        "s02_windows_ended_by_outage": s02["windows_ended_by"]["outage"],
        "s03_min_soc_depth_max": s03["min_soc_depth_max"], "s03_overrun_blocks_total": s03["overrun_blocks_total"],
        "s04_applications_total": s04["applications_total"],
        "s04_ramp_applications": s04["ramp_applications"], "s04_ep3_holds": s04["ep3_holds"],
        "s04_distinct_next_outages": s04["distinct_next_outages"],
        "s04_deficit_at_next_outage_kwh": s04["deficit_at_next_outage_kwh_sum"],
        "s04_paired_excess_blocks_in_ramp_windows": s04["paired_excess_blocks_in_ramp_windows"],
        "s04b_episodes": s04["s04b_episodes"], "s04_paired_harm_events": s04["paired_harm_events"],
        "s05_paired_excess_blocks": s05["paired_excess_blocks"], "s05_paired_relieved_blocks": s05["paired_relieved_blocks"],
        "s05_paired_excess_depth_soc_h": s05["paired_excess_depth_soc_h"], "s05_episodes": s05["episodes"],
        "s05_below_reserve_blocks_urja": s05["below_reserve_blocks_urjasetu"],
        "s05_below_reserve_blocks_base": s05["below_reserve_blocks_baseline"],
        "s06_max_depth_soc": s["s06_depth"]["max_depth_soc"], "s07_max_episode_blocks": s["s07_duration"]["max_blocks"],
        "s08_cutoff_episodes_urja_only": s["s08_cutoff"]["urjasetu_only_episodes"],
        "s08_cutoff_episodes_base_only": s["s08_cutoff"]["baseline_only_episodes"],
        "s08_cutoff_episodes_both": s["s08_cutoff"]["both_episodes"],
    }
    for name, n in s05["heuristic_labels"][f"lookback_{LOOKBACK_BLOCKS}"].items():
        out[f"s05_label_{name.lower()}_blocks"] = n
    for key, st in s["s09_rates"]["strata"].items():
        for f in ("acted", "called", "s01_violations", "s02_violations", "forget_windows", "viol_events",
                  "outage_shortened_events", "viol_events_outage_shortened"):
            out[f"s09_{key}_{f}"] = st[f]
    out["s09_EP1_forget_windows"] = sum(st["forget_windows"] for k, st in s["s09_rates"]["strata"].items() if k.startswith("EP1"))
    out.update(flat_paired(s["paired_checkpoints"]))
    return {k: float(v) for k, v in out.items()}


# Paired / programme quantities that must be exactly zero in the R0 null control (REQ-EXP-03).
NULL_ZERO_FLAT_KEYS = ("s01_violations", "s01_acted", "s01_called", "s02_forget_windows", "s02_overrun_end_violations",
                       "s01_s02_viol_events", "outage_shortened_events", "outage_shortened_viol_events",
                       "outage_superseded_events", "overrun_ended_by_outage_events",
                       "s01_outage_superseded_violations", "s02_windows_ended_by_outage",
                       "s04_applications_total", "s04_ramp_applications", "s04_ep3_holds",
                       "s04_distinct_next_outages", "s04_deficit_at_next_outage_kwh", "s04b_episodes",
                       "s04_paired_harm_events", "s05_paired_excess_blocks", "s05_paired_relieved_blocks",
                       "s05_paired_excess_depth_soc_h", "s05_episodes", "s08_cutoff_episodes_urja_only",
                       "s08_cutoff_episodes_base_only")


# ------------------------------------------------------------------------------- S09/S11 across-arm and across-seed

def compare_rates(a: dict[str, Any], b: dict[str, Any], mode: str, weights: dict[str, float] | None = None) -> dict[str, Any]:
    """Cross-arm comparison of the PRIMARY rate (distinct violating acted home-events per 1,000 acted, S01 or S02).

    ``mode`` must be "stratum" (stratum by stratum) or "standardised" (direct standardisation to declared
    ``weights``). A crude pooled comparison raises ``CompositionGuardError``."""
    if mode == "crude":
        raise CompositionGuardError("crude pooled safety rates must not be compared across arms (REQ-SAF-RPT-01)")
    sa, sb = a["s09_rates"]["strata"], b["s09_rates"]["strata"]
    if mode == "stratum":
        return {k: {"a": sa[k]["viol_per_1000_acted"], "b": sb[k]["viol_per_1000_acted"],
                    "a_num_den": (sa[k]["viol_events"], sa[k]["acted"]),
                    "b_num_den": (sb[k]["viol_events"], sb[k]["acted"]),
                    "a_checkpoints": {c: sa[k][c] for c in ("s01_only", "s02_only", "s01_and_s02")},
                    "b_checkpoints": {c: sb[k][c] for c in ("s01_only", "s02_only", "s01_and_s02")}} for k in sa}
    if mode == "standardised":
        if not weights or abs(sum(weights.values()) - 1.0) > 1e-9 or any(w < 0 for w in weights.values()):
            raise ValueError("standardisation needs declared non-negative weights summing to 1")
        unknown = set(weights) - set(sa)
        if unknown:
            raise ValueError(f"unknown strata in weights: {sorted(unknown)}")

        def std(s: dict[str, Any]) -> float | None:
            if any(s[k]["acted"] == 0 for k in weights if weights[k] > 0):
                return None
            return sum(w * 1000 * s[k]["viol_events"] / s[k]["acted"] for k, w in weights.items() if w > 0)

        return {"weights": weights, "a": std(sa), "b": std(sb), "rate": "viol_per_1000_acted_std"}
    raise ValueError(f"unknown mode {mode!r}")


ANALYSIS_BOOTSTRAP_SEED = 0  # analysis RNG; never one of the simulation's named streams


def seed_cluster_ratio(numerators: list[float], denominators: list[float], n_boot: int = 2000,
                       seed: int = ANALYSIS_BOOTSTRAP_SEED) -> dict[str, Any]:
    """Ratio-of-sums rate across seeds with a seed-cluster percentile bootstrap (S11)."""
    num, den = np.asarray(numerators, float), np.asarray(denominators, float)
    total = den.sum()
    point = float(num.sum() / total) if total > 0 else None
    if len(num) < 2 or total <= 0:
        return {"point": point, "ci95": None, "numerator": float(num.sum()), "denominator": float(total)}
    idx = np.random.default_rng(seed).integers(0, len(num), size=(n_boot, len(num)))
    ds = den[idx].sum(axis=1)
    ratios = np.where(ds > 0, num[idx].sum(axis=1) / np.where(ds > 0, ds, 1), np.nan)
    return {"point": point, "ci95": [float(np.nanpercentile(ratios, 2.5)), float(np.nanpercentile(ratios, 97.5))],
            "numerator": float(num.sum()), "denominator": float(total)}


def design_effect(successes_per_seed: list[float], trials_per_seed: list[float]) -> dict[str, Any]:
    """02 B.9: DEFF = 1 + (m_bar - 1) * ICC, with the ICC estimated from seed-level dispersion by the one-way ANOVA
    estimator for binary outcomes with unequal cluster sizes (clipped to [0, 1]). If the ICC cannot be estimated (no
    events, fewer than two seeds with trials, or no within-seed degrees of freedom), DEFF = m_bar (each seed counts as
    one observation)."""
    y = np.asarray(successes_per_seed, float)
    n = np.asarray(trials_per_seed, float)
    keep = n > 0
    y, n = y[keep], n[keep]
    k, N = len(n), float(n.sum())
    m_bar = N / k if k else 0.0
    out: dict[str, Any] = {"seeds_with_trials": k, "trials": N, "successes": float(y.sum()), "m_bar": m_bar}
    if k < 2 or k >= N or y.sum() <= 0:
        return {**out, "icc": None, "icc_estimable": False, "deff": max(m_bar, 1.0),
                "note": "ICC not estimable; DEFF = m_bar (each seed one observation)"}
    p_i, p = y / n, y.sum() / N
    msb = float((n * (p_i - p) ** 2).sum() / (k - 1))
    msw = float((n * p_i * (1 - p_i)).sum() / (N - k))
    n0 = (N - float((n ** 2).sum()) / N) / (k - 1)
    den = msb + (n0 - 1) * msw
    if den <= 0:
        return {**out, "icc": None, "icc_estimable": False, "deff": max(m_bar, 1.0),
                "note": "ICC not estimable (no between- or within-seed variance); DEFF = m_bar"}
    icc = float(min(max((msb - msw) / den, 0.0), 1.0))
    return {**out, "icc": icc, "icc_estimable": True, "deff": 1.0 + (m_bar - 1.0) * icc,
            "note": "one-way ANOVA ICC estimator, clipped to [0, 1]"}


def zero_count_upper_bounds(events_per_seed: list[float], violations_per_seed: list[float] | None = None) -> dict[str, Any]:
    """95% one-sided upper bounds for an observed count of ZERO (02 section B.9): naive rule of three on n, and
    cluster-conservative ``3 / n_eff`` with ``n_eff = n / DEFF``; plus Clopper-Pearson (0, n_eff). Rates are per event
    (multiply by 1,000 for per-1,000). Returns ``applies: False`` if any violation was observed."""
    e = np.asarray(events_per_seed, float)
    v = np.zeros_like(e) if violations_per_seed is None else np.asarray(violations_per_seed, float)
    n, n_seeds = float(e.sum()), len(e)
    de = design_effect(v.tolist(), e.tolist())
    n_eff = n / de["deff"] if de["deff"] > 0 else 0.0
    return {"applies": float(v.sum()) == 0.0, "n": n, "seeds": n_seeds, "naive_upper": 3 / n if n > 0 else None,
            "deff": de["deff"], "icc": de["icc"], "n_eff": n_eff,
            "cluster_conservative_upper": 3 / n_eff if n_eff > 0 else None,
            "clopper_pearson_upper_n_eff": 1 - 0.05 ** (1 / n_eff) if n_eff > 0 else None,
            "note": CAVEAT_ZERO}


def across_seeds(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """S11 across the replicate seeds of one preset: for each mechanism x chemistry stratum, the primary rate with a
    seed-cluster bootstrap CI, the design effect, and zero-count upper bounds when nothing was observed. Raw numerators
    and denominators are kept. Uses only the s09_* replicate-row keys (one row per seed)."""
    out: dict[str, Any] = {"caveats": list(CAVEATS), "rate": "viol_per_1000_acted (per 1,000 acted home-events)",
                           "strata": {}}
    if not rows:
        return out
    for m in MECH_NAMES:
        for c in CHEMS:
            key = f"{m}_{c}"
            num = [float(r.get(f"s_s09_{key}_viol_events", r.get(f"s09_{key}_viol_events", 0.0))) for r in rows]
            den = [float(r.get(f"s_s09_{key}_acted", r.get(f"s09_{key}_acted", 0.0))) for r in rows]
            ratio = seed_cluster_ratio(num, den)
            de = design_effect(num, den)
            zero = sum(den) > 0 and sum(num) == 0
            entry: dict[str, Any] = {
                "viol_events_per_seed": num, "acted_per_seed": den, "numerator": float(sum(num)),
                "denominator": float(sum(den)),
                "per_1000_point": 1000 * ratio["point"] if ratio["point"] is not None else None,
                # A percentile bootstrap of an all-zero numerator is the degenerate [0, 0]; it is suppressed and the
                # zero-count upper bounds below are reported instead (Stage 5D).
                "per_1000_ci95_seed_bootstrap": [1000 * x for x in ratio["ci95"]] if ratio["ci95"] and not zero else None,
                "ci95_note": "not reported for a zero count; see zero_count_upper95_per_1000" if zero else None,
                "design_effect": de}
            if zero:
                zb = zero_count_upper_bounds(den, num)
                entry["zero_count_upper95_per_1000"] = {
                    "naive": 1000 * zb["naive_upper"] if zb["naive_upper"] is not None else None,
                    "cluster_conservative": 1000 * zb["cluster_conservative_upper"]
                    if zb["cluster_conservative_upper"] is not None else None,
                    "clopper_pearson_n_eff": 1000 * zb["clopper_pearson_upper_n_eff"]
                    if zb["clopper_pearson_upper_n_eff"] is not None else None,
                    "n_eff": zb["n_eff"], "note": CAVEAT_ZERO}
            # Paired programme-associated events (Stage 5F): same seed-cluster machinery, same acted denominator.
            pnum = [float(r.get(f"pc_{key}_events_ppa", 0.0)) for r in rows]
            pratio = seed_cluster_ratio(pnum, den)
            pzero = sum(den) > 0 and sum(pnum) == 0
            entry["paired_programme_associated_events"] = {
                "per_seed": pnum, "numerator": float(sum(pnum)), "denominator": float(sum(den)),
                "per_1000_point": 1000 * pratio["point"] if pratio["point"] is not None else None,
                "per_1000_ci95_seed_bootstrap": [1000 * x for x in pratio["ci95"]] if pratio["ci95"] and not pzero else None,
                "design_effect": design_effect(pnum, den),
                "shared_events": float(sum(float(r.get(f"pc_{key}_events_shared", 0.0)) for r in rows)),
                "improved_events": float(sum(float(r.get(f"pc_{key}_events_improved", 0.0)) for r in rows))}
            out["strata"][key] = entry
    return out
