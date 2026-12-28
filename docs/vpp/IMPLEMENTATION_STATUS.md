# Implementation status

State of every requirement in [`PRODUCT_REQUIREMENTS.md`](PRODUCT_REQUIREMENTS.md), with the proof to look at.

## Labels

| Label | Meaning |
|---|---|
| IMPLEMENTED AND TESTED | The code does it and automatic tests check it |
| SIMULATED ONLY | The software runs, but the thing it stands for (a battery, a call, a payment) is simulated |
| IMPLEMENTED BUT NOT FIELD-VALIDATED | The method runs and is tested on synthetic data. Real data could prove it wrong |
| PARTIALLY IMPLEMENTED | Some of it works; the gap is named |
| PROPOSED | Described, not built |
| NOT IMPLEMENTED | Not there |
| EXTERNAL DEPENDENCY | Needs somebody outside the team |
| UNKNOWN | Nobody knows yet |

## Requirements

| ID | State | Where to see it |
|---|---|---|
| SE-1 household record | IMPLEMENTED BUT NOT FIELD-VALIDATED | `contracts.HomeRecord`; `/fleet`, open a home |
| SE-2 age, error and quality; missing stays missing | IMPLEMENTED AND TESTED | `telemetry.py`; `test_vpp_limits.py`, `test_vpp_safety.py` |
| SE-3 evidence class on each field | IMPLEMENTED AND TESTED | `/fleet`, open a home; `test_vpp_api.py` |
| FO-1 day-ahead forecasts with a range | PARTIALLY IMPLEMENTED | Demand has a range for the neighbourhood and for each transformer. Solar is forecast for the neighbourhood only, without a range |
| FO-2 to FO-4 need, time order, score | IMPLEMENTED BUT NOT FIELD-VALIDATED | `forecast.py`; `/forecast`; `test_vpp_forecast.py` |
| DE-1, DE-2 circuit-level power and energy | IMPLEMENTED BUT NOT FIELD-VALIDATED | `battery.py`; `test_vpp_limits.py` |
| DE-3 unknown means no | IMPLEMENTED AND TESTED | `eligibility.py`; `test_vpp_limits.py` |
| DE-4 independent check | IMPLEMENTED AND TESTED | `safety.py`; `test_vpp_safety.py` |
| DE-5 limits on how often, opt-out, medical, stop, expiry | IMPLEMENTED AND TESTED | `safety.py`, `service.py`; `test_vpp_demo.py` |
| DE-6 a reason for every home | IMPLEMENTED AND TESTED | `/operator/event` |
| DE-7 compare before approving | IMPLEMENTED AND TESTED | `/operator/event`, other ways to choose |
| Plan for high demand on a quiet evening | IMPLEMENTED AND TESTED | `/operator/event`; `test_vpp_demo.py`. It can make an evening worse, limitation 48 |
| DE-8 planning and start kept apart | IMPLEMENTED AND TESTED | `ops/lifecycle.py`; `/dispatch`, open a home; `test_vpp_lifecycle.py` |
| AC-1 calls, texts, replies | SIMULATED ONLY | `notifications.py`; `/dispatch` |
| AC-2 a no removes the home and is final | SIMULATED ONLY | `test_vpp_demo.py`; browser test |
| AC-3 one dispatch | IMPLEMENTED AND TESTED | `events.py`; `test_vpp_demo.py`, `test_vpp_api.py` |
| AC-4 emergency stop | SIMULATED ONLY | Ends plug and maker homes; phone homes are asked. `/dispatch`; `test_vpp_twin.py`, `test_vpp_demo.py` |
| SL-1 to SL-3 separate energies, losses, wear | IMPLEMENTED AND TESTED on simulated energy | `settlement.py`; `/settlement`; `test_vpp_settlement.py` |
| SL-4 missing price is "awaiting input" | IMPLEMENTED AND TESTED | `/settlement`, choose no prices |
| SL-5 report and audit trail | IMPLEMENTED AND TESTED | `/api/vpp/event/report`, `report.csv`; `scripts/vpp_verify_report.py` checks a saved file |
| SL-6 three accounts that add up | IMPLEMENTED AND TESTED on simulated energy | `ops/accounts.py`; `/settlement`; `test_vpp_accounts.py` |
| GR-1 transformer loading and rebound | IMPLEMENTED BUT NOT FIELD-VALIDATED | `metrics.py`, `network.py`; `/dispatch` |
| GR-2, GR-3 40, 400 and 2,000 homes | IMPLEMENTED BUT NOT FIELD-VALIDATED | `/scenarios` |
| GR-4 no refill onto a full phase | IMPLEMENTED BUT NOT FIELD-VALIDATED for 40 homes. **PARTIALLY IMPLEMENTED** for 400 and 2,000: transformer totals only | `ops/grid.py`; `/operator/event`, `/dispatch`; `test_vpp_grid.py` |
| WE-1 to WE-4 website | IMPLEMENTED AND TESTED | `web/src/vpp/`; browser tests in `web/e2e/` |

## Experiments

| Item | State |
|---|---|
| Registered one-time test, 40 neighbourhoods | Run once. **6 of 14 claims held** ([`EXPERIMENT_REGISTER.md`](EXPERIMENT_REGISTER.md)) |
| Backup is not shortened by events | **Shown to be false** in the simulation, by a small amount |
| Peak relief for a transformer | **Not shown**: 0.6% |
| Choice of the three demonstration evenings | EXPLORATORY, by a protocol written first ([`SCENARIO_REPRESENTATIVENESS.md`](SCENARIO_REPRESENTATIVENESS.md)) |
| The one-time test with the grid check | NOT IMPLEMENTED. It would need a new register and new seeds |
| Any result on real homes | NOT IMPLEMENTED |

## Outside the software

| Item | State |
|---|---|
| Battery monitor, plug, or any sensor | PROPOSED |
| Remote battery mode in an inverter | EXTERNAL DEPENDENCY (a maker) |
| Delayed or slower refill | EXTERNAL DEPENDENCY (a maker) |
| DISCOM load, meter and outage data | EXTERNAL DEPENDENCY (a DISCOM) |
| The phase of each home | EXTERNAL DEPENDENCY (a DISCOM). Assumed in the simulation |
| Sending calls and texts | NOT IMPLEMENTED on purpose. Needs an account, template approval and consent |
| Payments | NOT IMPLEMENTED on purpose |
| Login, roles, database | NOT IMPLEMENTED |
| Real response rate, real circuit load | UNKNOWN |
| Rule on whether this counts as demand flexibility | UNKNOWN |

## Five parts in one line each

| Part | State |
|---|---|
| Sense | IMPLEMENTED BUT NOT FIELD-VALIDATED: the record and its checks are real software, the readings are simulated |
| Forecast | IMPLEMENTED BUT NOT FIELD-VALIDATED |
| Decide | IMPLEMENTED AND TESTED |
| Act | SIMULATED ONLY |
| Settle | IMPLEMENTED AND TESTED, on simulated energy and illustrative prices |
