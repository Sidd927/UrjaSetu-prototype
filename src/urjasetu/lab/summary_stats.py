"""Across-seed summary statistics for a replicate set (measurement_fp).

Moved verbatim out of ``runner.replicate`` at 878e182 (lines 288-301). Each key gets its own percentile bootstrap with
a fresh ``np.random.default_rng(0)``, so adding new row keys never changes the statistics of existing keys. That RNG is
an analysis RNG; it is not one of the simulation's named streams.
"""

from __future__ import annotations

from typing import Any

import numpy as np


def summarise(rows: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, int]]:
    """Return (stats per numeric key, verdict counts), exactly as replicate() computed them at 878e182."""
    stats = {}
    for k in rows[0]:
        if k in ("seed", "verdict"):
            continue
        v = np.array([r[k] for r in rows], dtype=float)
        # Percentile bootstrap of the mean across seeds (fixed resampling seed). Rough with 10 seeds: read it as
        # "how settled is the mean", not as a field confidence interval.
        boot = np.random.default_rng(0).choice(v, size=(2000, len(v)), replace=True).mean(axis=1)
        stats[k] = {"mean": float(v.mean()), "sd": float(v.std(ddof=1)) if len(v) > 1 else 0.0,
                    "min": float(v.min()), "p10": float(np.percentile(v, 10)), "p50": float(np.median(v)),
                    "p90": float(np.percentile(v, 90)), "max": float(v.max()),
                    "ci95_mean": [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))],
                    "share_positive": float((v > 0).mean()), "share_negative": float((v < 0).mean())}
    verdicts = {v: sum(1 for r in rows if r["verdict"] == v) for v in {r["verdict"] for r in rows}}
    return stats, verdicts
