"""Measurable fairness of dispatch burden (FR-FAIR-01/02).

Jain's index J = (Σx)^2 / (n Σx^2) is 1 when burden is equal and 1/n when one home carries all of it.
Limitation: it treats every unit of burden alike and ignores need, consent intensity, battery size and
the fact that ineligible homes carry zero burden by design; we therefore compute it only over homes
that were eligible at least once, and also report burden normalised by battery capacity and group
selection rates.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .config import SEGMENTS
from .domain import MECH_NAMES
from .engine import RunResult
from .synth import World


def jain(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=float)
    if len(x) == 0 or np.all(x == 0):
        return float("nan")
    return float(x.sum() ** 2 / (len(x) * (x ** 2).sum()))


def gini(x: np.ndarray) -> float:
    x = np.sort(np.asarray(x, dtype=float))
    if len(x) == 0 or x.sum() == 0:
        return float("nan")
    n = len(x)
    return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum()))


def fairness_report(world: World, urja: RunResult) -> dict[str, Any]:
    pop = world.pop
    H = pop.n
    eligible_once = np.zeros(H, dtype=bool)
    for p in urja.plans:
        for d in p.decisions:
            if d.get("decision") in ("SELECTED", "ELIGIBLE_NOT_SELECTED", "VETOED"):
                eligible_once[d["h"]] = True
    called = urja.home["events_called"]
    delivered = urja.home["delivered_kwh"]
    cap = pop.nominal_kwh * pop.soh
    burden_cycles = np.where(cap > 0, urja.home["event_discharge_dc_kwh"] / np.maximum(cap, 1e-9), 0.0)
    m = eligible_once
    out: dict[str, Any] = {
        "population": {"eligible_at_least_once": int(m.sum()), "participants": int(pop.participant.sum())},
        "jain_events_called": jain(called[m]),
        "jain_delivered_kwh": jain(delivered[m]),
        "jain_capacity_normalised_burden": jain(burden_cycles[m]),
        "gini_events_called": gini(called[m]),
        "events_called_mean": float(called[m].mean()) if m.any() else 0.0,
        "events_called_max": int(called[m].max()) if m.any() else 0,
        "metric_note": "Computed over homes eligible at least once. Jain=1 is perfectly equal burden.",
    }
    groups: dict[str, Any] = {}
    for si, s in enumerate(SEGMENTS):
        g = m & (pop.segment == si)
        groups[f"segment_{s}"] = _group(g, called, delivered, burden_cycles)
    if m.any():
        terciles = np.quantile(cap[m], [1 / 3, 2 / 3])
        labels = ["battery_small", "battery_medium", "battery_large"]
        bins = np.digitize(cap, terciles)
        for i, lab in enumerate(labels):
            groups[lab] = _group(m & (bins == i), called, delivered, burden_cycles)
    for i, mech in enumerate(MECH_NAMES):
        groups[f"mechanism_{mech}"] = _group(m & (pop.mechanism == i), called, delivered, burden_cycles)
    out["groups"] = groups
    if m.sum() > 2 and np.std(cap[m]) > 0 and np.std(called[m]) > 0:
        out["corr_events_vs_capacity"] = float(np.corrcoef(cap[m], called[m])[0, 1])
    else:
        out["corr_events_vs_capacity"] = float("nan")
    return out


def _group(mask: np.ndarray, called: np.ndarray, delivered: np.ndarray, burden: np.ndarray) -> dict[str, Any]:
    n = int(mask.sum())
    if n == 0:
        return {"homes": 0}
    return {"homes": n, "events_per_home": float(called[mask].mean()),
            "delivered_kwh_per_home": float(delivered[mask].mean()),
            "capacity_normalised_burden": float(burden[mask].mean())}
