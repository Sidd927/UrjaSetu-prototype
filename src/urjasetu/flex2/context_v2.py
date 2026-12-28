"""System-context parameters selected by the deterministic v2 calibration (``python -m urjasetu.flex2.cli calibrate``).

The search starts at the v1 values, uses only the v2 calibration seeds 941001-941030 and only the eleven MSLDC
summary statistics (never a policy outcome), and is validated out-of-calibration on seeds 942001-942020. The full
log is docs/prototype/results/flex2_calibration.json; ``tests/test_flex2.py`` checks that these values equal the
logged selection. CALIBRATED SYNTHETIC generator: it matches monthly summary statistics, not an hourly trace.
"""

from __future__ import annotations

from typing import Any

CONTEXT_V2_PARAMS: dict[str, Any] = {
    "firm_pu": 1.119,
    "unavail_sd_pu": 0.010625,
    "demand_day_sd": 0.015,
    "night_firm_offset_pu": -0.03375,
    "curtail_trigger_pu": 0.0115,
    "curtail_fraction": 1.0,
    "surplus_absorb_pu": 0.028,
    "solar_clear_mean": 0.8,
    "wind_day_sd": 0.3375,
}
