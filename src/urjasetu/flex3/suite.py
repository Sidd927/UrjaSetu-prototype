"""The protocol-v3 run plan (docs/phase3/02 §A2, §A7, §A10) and its evaluation by gate-v3. SIMULATED.

One suite is: the five gate scenarios with every arm; the compliance sweep in the two qualifying scenarios; the two
protection variants (G-9); the pessimistic operator restoration (the operator's G-3 analogue); and labelled
sensitivities on unmeasured assumptions, which are reported and never used to choose a policy.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .config import (
    ARMS3,
    COMPLIANCE_LEVELS3,
    GATE_SCENARIOS,
    HOUSEHOLD_ARMS,
    QUALIFYING,
    SENSITIVITIES3,
    SPECIFIC_ARMS,
    TRIP_VARIANTS3,
    Flex3Scenario,
    scenario3_with,
    with_compliance,
)
from .experiment import assemble3, pmap_seeds, versions3
from .gate import evaluate_suite
from .seeds import DEV_SEEDS, HOLDOUT_SEEDS, check_seeds3

SENSITIVITY_ARMS: dict[str, tuple[str, ...]] = {
    "return_share_0.3": ("baseline", *sorted(SPECIFIC_ARMS)),
    "return_share_1.0": ("baseline", *sorted(SPECIFIC_ARMS)),
    "restart_follow_0.4": ("baseline", *sorted(SPECIFIC_ARMS)),
    "restart_follow_1.0": ("baseline", *sorted(SPECIFIC_ARMS)),
    "operator_restore_3": ("baseline", "operator_support"),
    "restoration_2h": ARMS3,
    "no_cold_load": ARMS3,
}


def seeds_for(purpose: str) -> tuple[list[int], list[int]]:
    """(seeds for P63 and P70 in the gate group, seeds for everything else), as registered in 02 §A7."""
    if purpose == "dev":
        return list(DEV_SEEDS), list(DEV_SEEDS)
    if purpose == "holdout":
        return list(HOLDOUT_SEEDS), list(HOLDOUT_SEEDS[:30])
    raise ValueError(f"unknown suite purpose {purpose!r}")


def suite_jobs(purpose: str, policy: dict[str, Any] | None = None,
               scenarios: Sequence[str] | None = None) -> list[dict[str, Any]]:
    """Every (group, key) run of one suite. ``policy`` overrides Phase3Policy values (development only)."""
    long, short = seeds_for(purpose)
    names = list(scenarios) if scenarios else list(GATE_SCENARIOS)

    def sc(name: str) -> Flex3Scenario:
        base = GATE_SCENARIOS[name]
        return scenario3_with(base, {"policy": policy}) if policy else base

    jobs: list[dict[str, Any]] = []
    for name in names:
        jobs.append({"group": "gate", "key": name, "sc": sc(name), "arms": ARMS3,
                     "seeds": long if name in QUALIFYING else short})
    for q in (n for n in QUALIFYING if n in names):
        for c in COMPLIANCE_LEVELS3:
            jobs.append({"group": "compliance", "key": f"{q}/{c:.2f}", "sc": with_compliance(sc(q), c),
                         "arms": ("baseline", *HOUSEHOLD_ARMS), "seeds": short})
        for v, ov in TRIP_VARIANTS3.items():
            jobs.append({"group": "trip_variants", "key": f"{q}/{v}", "sc": scenario3_with(sc(q), ov),
                         "arms": ("baseline", *HOUSEHOLD_ARMS, "operator_support"), "seeds": short})
        jobs.append({"group": "operator_pessimistic", "key": q,
                     "sc": scenario3_with(sc(q), {"assumptions": {"operator_restore_blocks": 3}}),
                     "arms": ("baseline", "operator_support"), "seeds": short})
        for s, ov in SENSITIVITIES3.items():
            jobs.append({"group": "sensitivities", "key": f"{q}/{s}", "sc": scenario3_with(sc(q), ov),
                         "arms": SENSITIVITY_ARMS[s], "seeds": short})
    return jobs


def run_suite3(purpose: str, workers: int | None = None, policy: dict[str, Any] | None = None,
               scenarios: Sequence[str] | None = None) -> dict[str, Any]:
    jobs = suite_jobs(purpose, policy, scenarios)
    for j in jobs:
        check_seeds3(j["seeds"], purpose)
    tasks = [(j["sc"].model_dump(mode="json"), s, tuple(j["arms"])) for j in jobs for s in j["seeds"]]
    flat = pmap_seeds(tasks, workers)
    out: dict[str, Any] = {"gate": {}, "compliance": {}, "trip_variants": {}, "operator_pessimistic": {},
                           "sensitivities": {}}
    i = 0
    for j in jobs:
        n = len(j["seeds"])
        res = assemble3(j["sc"], j["seeds"], purpose, j["arms"], flat[i:i + n])
        i += n
        if j["group"] in ("gate", "operator_pessimistic"):
            out[j["group"]][j["key"]] = res
        else:
            q, sub = j["key"].split("/", 1)
            out[j["group"]].setdefault(q, {})[sub] = res
    return {"purpose": purpose, "policy_overrides": policy or {}, "versions": versions3(), "results": out,
            "gate_evaluation": evaluate_suite(out) if "P63" in out["gate"] else None,
            "n_tasks": len(tasks)}
