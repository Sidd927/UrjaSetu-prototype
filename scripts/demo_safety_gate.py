"""Demonstrate the independent safety gate by breaking the dispatch engine on purpose.

FAULT INJECTION, for demonstration only. In normal runs the engine's own eligibility rules exclude unsafe homes first,
so the gate vetoes nothing (every preset in docs/results/scenario_suite.md shows 0 vetoes). Here the engine's
eligibility is replaced by "every home is eligible for 2 kWh", the kind of bug a future optimisation could introduce, on
a small fleet built to contain one home per unsafe condition. The real, unmodified gate then re-checks every proposed
call. Everything is SIMULATED; no household or device is contacted.

Run:  .venv/bin/python scripts/demo_safety_gate.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu import dispatch_engine
from urjasetu.dispatch_engine import FairnessTracker, run_dispatch_round
from urjasetu.safety_gate import GateLedger, gate_round
from urjasetu.schemas import BatteryChemistry, BatteryState, Household, SafetyConfig

CASES = [  # (id, what is wrong, household overrides, state overrides, outage risk)
    ("home_ok", "nothing: a safe home", {}, {}, 0.05),
    ("home_opted_out", "the household opted out", {"opted_in": False}, {}, 0.05),
    ("home_in_cut", "supply is already cut; the battery is its backup", {}, {"grid_outage_active": True}, 0.05),
    ("home_low_charge", "charge barely above the reserve", {}, {"soc_fraction": 0.56}, 0.05),
    ("home_old_reading", "telemetry is 90 minutes old", {}, {"telemetry_age_minutes": 90.0}, 0.05),
    ("home_unsure", "telemetry confidence is 0.3", {}, {"telemetry_confidence": 0.3}, 0.05),
    ("home_cut_likely", "a cut looks likely in the next 3 h", {}, {}, 0.8),
    ("home_no_risk_value", "the risk model returned no value", {}, {}, math.nan),
]


def main() -> int:
    cfg = SafetyConfig()
    homes, states, risk = [], [], {}
    for hid, _, h_over, s_over, r in CASES:
        homes.append(Household(household_id=hid, battery_capacity_kwh=2.0, battery_age_years=2.0,
                               chemistry=BatteryChemistry.LITHIUM, **({"opted_in": True} | h_over)))
        states.append(BatteryState(household_id=hid, timestep=0, **({"soc_fraction": 0.95, "telemetry_age_minutes": 5.0,
                                   "telemetry_confidence": 0.9, "grid_outage_active": False} | s_over)))
        risk[hid] = r
    load = 0.4  # each home's usual load this hour, kWh

    original = dispatch_engine.evaluate_household
    dispatch_engine.evaluate_household = lambda *a, **k: (True, "", 2.0)  # type: ignore[assignment]  # THE INJECTED BUG
    try:
        proposed = run_dispatch_round(homes, states, 10.0, cfg, FairnessTracker(24), outage_risk=risk, max_per_household_kwh=load)
    finally:
        dispatch_engine.evaluate_household = original  # type: ignore[assignment]
    ledger = GateLedger(24)
    gated = gate_round(homes, states, proposed, cfg, ledger, outage_risk=risk, max_per_household_kwh=load)

    print("FAULT INJECTION: the dispatch engine's eligibility is broken on purpose (every home 'eligible').\n")
    print(f"Broken engine proposes {len(proposed.selected_household_ids)} of {len(homes)} homes "
          f"({proposed.total_offered_kwh:.2f} kWh). The independent gate re-checks each one:\n")
    by_id = {d.household_id: d for d in gated.decisions}
    for hid, what, *_ in CASES:
        d = by_id[hid]
        verdict = "APPROVED" if d.selected else "VETOED  "
        print(f"  {verdict} {hid:<20} ({what})")
        if not d.selected:
            print(f"           {d.reason}")
    print(f"\nApproved {len(gated.selected_household_ids)} call(s), {gated.total_offered_kwh:.2f} kWh; "
          f"vetoed {len(ledger.vetoes)}. A veto never counts as a call.")
    return 0 if gated.selected_household_ids == ["home_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
