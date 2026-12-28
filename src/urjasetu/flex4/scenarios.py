"""Designed scenarios for section 13 of the Phase 4 mission (SIMULATED). Never a gate.

Each scenario places one DT with a known condition in a small synthetic subdivision (2 feeders x 6 DTs). Feeder 1 is
exempt from the roster; feeder 2 is shed at every curtailment event. Every other DT is lightly loaded, so it cannot
interfere. The scenario tests state what must and must not happen; the UI shows the same cases.

| Code | Condition | What must hold |
|---|---|---|
| S1 | Low renewable output with local stress | Gap-window events happen and UrjaSetu flags the DT |
| S2 | Low renewable output without local stress | No event and P(event) = 0: a system gap alone never flags a DT |
| S3 | Local stress outside the gap windows | Events happen mostly outside W_ext; the gap-aware P(event) is below the all-hours one |
| S4 | Daytime solar | Rooftop PV lowers the midday current; the evening peak, inside the gap window, remains |
| S5 | Combined: roster restoration with surge | Events follow roster restorations and count as gap-window interruptions |
| S6 | High missingness on a vulnerable DT | Confidence is not High and the reasons say why; missing blocks are never used as measured |
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from .config import WorldConfig
from .world import World, build_world, set_dt

SCENARIO_SEED = 965010            # a demonstration seed (02 A11): never a gate
SCENARIO_WORLD = WorldConfig(n_feeders=2, dts_per_feeder=6, rho_med=0.5)
SCENARIOS: dict[str, dict[str, Any]] = {
    # split: each circuit's share of every phase. Imbalance, not nameplate loading, trips an MCCB: two 90 A circuits
    # carry 135% of a 100 kVA DT's full-load current per phase (MMC:MSC/DB/01/2018).
    "S1": {"dt": 0, "title": "Low renewable output with local stress",
           "set": {"area": "dense_li", "kva": 100, "rho": 1.05}, "split": (0.70, 0.30)},
    "S2": {"dt": 1, "title": "Low renewable output without local stress",
           "set": {"area": "dense_li", "kva": 100, "rho": 0.45}, "split": (0.50, 0.50)},
    "S3": {"dt": 2, "title": "Local stress outside the gap windows",
           "set": {"area": "commercial", "kva": 200, "rho": 1.00}, "split": (0.60, 0.20, 0.20)},
    "S4": {"dt": 3, "title": "Daytime solar",
           "set": {"area": "mi_pv", "kva": 100, "rho": 1.00, "pv_kwp": 35.0}, "split": (0.70, 0.30)},
    "S5": {"dt": 6, "title": "Combined: roster restoration with surge",
           "set": {"area": "dense_li", "kva": 100, "rho": 1.00}, "split": (0.62, 0.38)},
    "S6": {"dt": 7, "title": "High missingness on a vulnerable DT",
           "set": {"area": "dense_li", "kva": 63, "rho": 1.10}, "split": (0.68, 0.32)},
}


@dataclass
class ScenarioWorld:
    world: World
    dts: dict[str, int]


def _hook(pop: dict[str, Any]) -> None:
    pop["exempt_feeder"] = 0
    pop["roster_order"] = (1,)
    pop["rho"][:] = np.minimum(pop["rho"], 0.5)
    pop["badly_unbalanced"][:] = False
    for spec in SCENARIOS.values():
        i = spec["dt"]
        kw = dict(spec["set"])
        area, kva = kw.pop("area"), kw.pop("kva")
        split = spec["split"]
        c = np.zeros((3, 3))
        c[:, : len(split)] = split
        pop["metered"][i] = True
        customers = round(kva * dict(SCENARIO_WORLD.cust_per_kva)[area])
        set_dt(pop, i, area=area, kva=kva, w=np.full(3, 1.0 / 3.0), c=c, growth=0.05, customers=customers,
               pv_kwp=kw.pop("pv_kwp", 0.0), **kw)


def scenario_world() -> ScenarioWorld:
    world = build_world(SCENARIO_SEED, SCENARIO_WORLD, pop_hook=_hook)
    return ScenarioWorld(world=world, dts={k: v["dt"] for k, v in SCENARIOS.items()})
