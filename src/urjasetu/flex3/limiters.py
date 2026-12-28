"""Why the household arms miss G-5(b): a one-at-a-time limiter decomposition on development seeds. SIMULATED.

Explanatory only (docs/phase3/03 §3). In the two qualifying scenarios it lifts one response limiter at a time and
reports the window demand reduction, the relative effect and harm/benefit of each household arm.

* ``policy`` rows change one of the four Phase3Policy values, which 02 §A8 lets development seeds tune.
* ``consent`` and ``assumption`` rows change a message cap (a consent constraint) or an unmeasured household
  behaviour ASSUMPTION. The protocol forbids tuning either, so these rows can never select a policy. They only show
  which assumption the failure depends on, and so what a field pilot would have to measure.
* ``bound`` rows lift every limiter at once, giving an upper bound under the v2 household model.

This module is outside the flex-3.0 fingerprint (it decides nothing the holdout uses), and it refuses every seed
outside the development range.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .config import HOUSEHOLD_ARMS, QUALIFYING, gate_scenario, scenario3_with
from .experiment import assemble3, pmap_seeds, versions3
from .seeds import DEV_SEEDS, check_seeds3

_CAPS_OFF = {"cap_per_week": 7, "cap_per_month": 30}
_NO_FATIGUE = {"fatigue_per_recent_message": 1.0, "optout_base": 0.0, "optout_per_recent": 0.0}
_CUT_MAX = {"action_fraction_min": 0.35, "action_fraction_max": 0.35}
_PERSIST = {"full_persistence_prob": 1.0, "delay_probs": (1.0,)}

LIMITER_VARIANTS: dict[str, tuple[str, dict[str, Any]]] = {
    "registered": ("registered", {}),
    "trigger_1.10": ("policy", {"policy": {"targeted_trigger_loading": 1.10}}),
    "trigger_1.30": ("policy", {"policy": {"targeted_trigger_loading": 1.30}}),
    "window_0.90": ("policy", {"policy": {"targeted_window_loading": 0.90}}),
    "window_1.10": ("policy", {"policy": {"targeted_window_loading": 1.10}}),
    "restart_0.85_stagger_8": ("policy", {"policy": {"restart_loading": 0.85, "restart_stagger_blocks": 8}}),
    "caps_7_per_week_30_per_month": ("consent", {"base": {"advisory": dict(_CAPS_OFF)}}),
    "no_fatigue_no_optout": ("assumption", {"base": {"advisory": dict(_NO_FATIGUE)}}),
    "cut_always_0.35": ("assumption", {"base": {"advisory": dict(_CUT_MAX)}}),
    "full_persistence_no_delay": ("assumption", {"base": {"advisory": dict(_PERSIST)}}),
    "all_lifted": ("bound", {"base": {"advisory": {**_CAPS_OFF, **_NO_FATIGUE, **_CUT_MAX, **_PERSIST}}}),
    "all_lifted_compliance_1.0": ("bound", {"base": {"advisory": {**_CAPS_OFF, **_NO_FATIGUE, **_CUT_MAX, **_PERSIST,
                                                                  "compliance": 1.0}}}),
}


def _row(res: dict[str, Any], arm: str) -> dict[str, Any]:
    sm = res["summary"][arm]
    w = sm["window_demand_reduction_pct"]
    return {"window_demand_reduction_pct": w["mean"], "window_demand_reduction_ci95": w["ci95"],
            "relative_effect_pct": 100 * sm["relative_improvement"], "effect_k": sm["improvement_k"]["mean"],
            "effect_ci95": sm["improvement_k"]["ci95"], "harm_to_benefit": sm["harm_to_benefit"],
            "trip_change": sm["trip_change"]["mean"], "messages_per_home_month": sm["messages_per_home_month_mean"],
            "capped_requests_share": (sm["funnel_mean"]["capped"] / sm["funnel_mean"]["requested"]
                                      if sm["funnel_mean"]["requested"] else None)}


def limiter_decomposition(seeds: Sequence[int] = DEV_SEEDS, variants: Sequence[str] | None = None,
                          scenarios: Sequence[str] = QUALIFYING, arms: Sequence[str] = HOUSEHOLD_ARMS,
                          workers: int | None = None) -> dict[str, Any]:
    seeds = check_seeds3(seeds, "dev")
    names = list(variants) if variants else list(LIMITER_VARIANTS)
    jobs = []
    for q in scenarios:
        for v in names:
            kind, ov = LIMITER_VARIANTS[v]
            jobs.append((q, v, kind, scenario3_with(gate_scenario(q), ov) if ov else gate_scenario(q)))
    run_arms = ("baseline", *arms)
    flat = pmap_seeds([(sc.model_dump(mode="json"), s, run_arms) for _, _, _, sc in jobs for s in seeds], workers)
    rows: dict[str, Any] = {}
    for i, (q, v, kind, sc) in enumerate(jobs):
        res = assemble3(sc, seeds, "dev", run_arms, flat[i * len(seeds):(i + 1) * len(seeds)])
        rows.setdefault(q, {})[v] = {"kind": kind, "overrides": LIMITER_VARIANTS[v][1],
                                     "arms": {a: _row(res, a) for a in arms}}
    return {"purpose": "dev", "seeds": [seeds[0], seeds[-1]], "n_seeds": len(seeds), "versions": versions3(),
            "note": "Explanatory decomposition on development seeds. Only 'policy' rows may inform a policy (02 §A8); "
                    "'consent', 'assumption' and 'bound' rows change constraints or unmeasured assumptions that the "
                    "protocol forbids tuning.", "rows": rows}
