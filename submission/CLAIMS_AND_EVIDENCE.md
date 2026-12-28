# Claims and Evidence

_Every claim UrjaSetu makes in its submission, landing page, video or demo, with the evidence behind it and the command
that reproduces it. If a claim is not in this table, do not make it. Release branch `release/hackathon-submission`,
2026-11-03._

**Labels.** **SIMULATED**: produced by the software on a synthetic feeder or simulated fleet. **REAL DATA**: computed from
a public dataset. **ASSUMPTION**: a stated planning value, not measured. **VERIFIED IN SOFTWARE**: checked by automated
tests. Nothing in UrjaSetu is a field measurement, a deployment or a partnership.

## 1. What the system is and does

| # | Claim | Label | Evidence | Reproduce |
|---|---|---|---|---|
| C1 | UrjaSetu is a software simulation and decision-support prototype. No household, device or grid is contacted. Nothing is exported to the grid | VERIFIED IN SOFTWARE | Every API response carries `X-UrjaSetu-Mode: SIMULATION`; the lab imports no network library; no-export invariant tests | `make test` |
| C2 | It coordinates existing home inverter batteries behind the meter: a called home briefly runs its own backed circuit from its battery, so it draws less from its transformer | SIMULATED | `docs/MODEL_AND_ASSUMPTIONS.md`; `src/urjasetu/lab/engine.py`; `src/urjasetu/dispatch_engine.py` | — |
| C3 | Each decision is explained: the deciding reason, the margin against each safety limit and every rule checked, in English and a draft Hindi | VERIFIED IN SOFTWARE | Dispatch view; `tests/lab/`; E2E `simulator.spec.ts` | `make e2e` |
| C4 | An independent safety gate, written separately from the selection logic, re-checks every proposed call in both engines and can veto it | VERIFIED IN SOFTWARE | `src/urjasetu/safety_gate.py`, `src/urjasetu/lab/safety.py`; single-rule, mutation and property tests | `make test` |
| C5 | With the dispatch engine deliberately broken so every home looks eligible, the gate approves 1 of 8 test homes and vetoes 7, each with its rule | VERIFIED IN SOFTWARE | `submission/ASSETS/safety_gate_demo.txt` | `.venv/bin/python scripts/demo_safety_gate.py` |
| C6 | The system fails closed: an unknown outage risk, a missing load value or an invalid target excludes homes instead of calling them | VERIFIED IN SOFTWARE | `tests/test_safety_gate.py` (parametrised fail-closed cases) | `make test` |
| C7 | Emergency stop ends active events, blocks later commands and is written to a hash-chained audit trail | SIMULATED, VERIFIED IN SOFTWARE | `estop_demo` in `docs/results/scenario_suite.md` (47 events ended); `test_emergency_stop_recovery_is_defined` | `make suite` |
| C8 | Failed, undelivered or cancelled calls are never counted as delivered energy | VERIFIED IN SOFTWARE | Suite invariants (T8 of `docs/FINAL_BENCHMARK_REPORT.md`) | `make suite` |
| C9 | The audit trail is tamper-evident (reordering, deletion, insertion, edits and truncation are detected). It is not immutable or signed | VERIFIED IN SOFTWARE | `tests/lab/test_lab_econ_fair_report.py`; `docs/SECURITY.md` | `make test` |
| C10 | Results are reproducible: the same configuration gives the same result hash on the same platform | VERIFIED IN SOFTWARE | Determinism tests; `run_id` and `result_hash` in every bundle | `make lab-run` twice |

## 2. Results (scenario lab, synthetic feeder, 21 presets × 10 paired seeds)

| # | Claim | Label | Evidence | Reproduce |
|---|---|---|---|---|
| R1 | **Coordination is not automatically beneficial.** On the default feeder, 4 of 10 seeds show a net benefit, 5 no material change and 1 a small harm | SIMULATED | T1 | `make benchmark` |
| R2 | 19 of the 20 presets that call homes have at least one seed with net harm | SIMULATED | T1 | `make benchmark` |
| R3 | Benefit concentrates where transformers trip near the margin: `weak_transformers` mean +110 critical-load household-hours avoided per season, 95% interval 24 to 232, with 3 harm seeds | SIMULATED | T1 | `make benchmark` |
| R4 | On the featured `weak_transformers` seed (20261121, macOS), critical-load interruption falls from 3,175.5 to 2,933.25 household-hours (+242.25) and simulated overload trips from 36 to 31. **This is one draw; quote R3 for the distribution** | SIMULATED | `runs/run_90f1ed4a8d2b6355/`; the same seed on Linux gives +336.5 (T5) | `make lab-run PRESET=weak_transformers` |
| R5 | Rebound always exceeds the energy displaced: recharge draws 1.55 to 3.0 times the energy delivered | SIMULATED | T2 | `make benchmark` |
| R6 | Feeder peak reduction is 0.2 to 2.9 kW on a feeder rated about 360 kW. This is a margin tool for a stressed transformer, not peak shaving | SIMULATED | T2 | `make benchmark` |
| R7 | The resource value (a TRC-like test) is negative in all 200 seeds of the 20 presets that call homes | SIMULATED on ASSUMPTION costs | T4; `docs/ECONOMICS.md` | `make benchmark` |
| R8 | Calling more often is worse: `asset_protection_policy` has 3.5× the energy, 3× the rebound and the most harm seeds (5 of 10) | SIMULATED | T1, T2 | `make benchmark` |
| R9 | Requiring battery telemetry (`strict_safety`) removes every reserve breach and cuts the benefit to +15.4 h | SIMULATED | T1, T3 | `make benchmark` |
| R10 | The lab forecast (gradient boosting) beats persistence, seasonal-naive, a 4-week mean and ridge: test MAE 3.84 vs 5.30 kW for the best baseline | SIMULATED | T6 | `make lab-run` |
| R11 | Single seeds differ between macOS and Linux; preset means stay inside each other's 95% intervals and the ranking is unchanged | SIMULATED | T5; `docs/DEPLOYMENT.md` | see T5 |

## 3. Real-data pipeline

| # | Claim | Label | Evidence | Reproduce |
|---|---|---|---|---|
| P1 | The pipeline can run on real Pune load (Prayas eMARC), real Pune-district outages (Prayas ESMI), real IEX day-ahead prices and Open-Meteo weather, when each user prepares those datasets. Otherwise it runs on a labelled synthetic fallback | REAL DATA (inputs) | `RUNNING.md` "Real data"; every response's `sources` field | `make demo` |
| P2 | On the synthetic fallback, **none of the 29 homes that join** ends below the reserve on the simulated true charge (76 calls approved by the gate; only a home that presses 1 discharges). After the 3 Nov fix it was 0 of 77; before it, 12 of 67, lowest 42.3% against a 50% reserve | SIMULATED | T7; `docs/FINAL_PROJECT_AUDIT.md` P0-1 | `make demo`; `GET /api/safety` |
| P3 | The pipeline's quantile forecast beats seasonal-naive on held-out hours (1.46 vs 1.83 kW) but its P10–P90 band covers 66% of hours, not 80% | SIMULATED | T7 | `make demo` |
| P4 | The outage-risk model is weak once supply is on (AUC 0.61, recall 0.03), so its exclusion rule rarely fires | SIMULATED | T7 | `make demo` |
| P5 | Every called home gets a planned call and texts in English, draft Hindi and draft Marathi; a gate refuses any send without live mode, recorded consent, allowed hours and a run cap; no log holds a phone number | VERIFIED IN SOFTWARE | `tests/test_notify.py`, `tests/test_api.py` | `make demo` (writes `out/notifications.jsonl`, sends nothing) |
| P6 | A "2" on the call, real or simulated, reruns dispatch without that home and calls the next ready one; a keypress without the secret, or for a call not placed here, is refused. **Tested against a faked Exotel; no real call has been made** | VERIFIED IN SOFTWARE | `tests/test_telephony.py`, `tests/test_api.py`, `tests/test_dispatch_safety.py` | `.venv/bin/pytest tests/test_telephony.py tests/test_api.py` |

## 4. Not claimed until rerun (team's earlier real-data figures)
The team's real-data reliability study, targeting ranking and feeder twin were run before this release, on real Pune data,
and reported figures such as "critical load served 97.5% vs 94.2% with backup-first" and "Pune's best-ranked location is
55th of 172". **These are not claims of this submission yet**, because:
1. the datasets are not on the release machine, so the figures could not be reproduced;
2. they predate this release's fix to the pipeline's reserve accounting, which changes how much each call drains;
3. the full feeder-twin run had not finished when they were reported.

They may be quoted only after `scripts/run_reliability_study.py`, `scripts/prepare_esmi_voltage.py` and
`scripts/run_feeder_twin.py` are rerun on this branch, and then labelled REAL DATA (inputs) + SIMULATED (fleet). The
direction they reported (peak calls do not reduce outages; backup-first shedding is where the reliability gain comes from)
may be described as "the team's earlier finding, being re-verified". When rerun, the study's peak calls assume switched
participation (every approved home takes part, at any hour), not the phone flow's join-only counting and calling window, so
its peak-call figures are an upper bound for phone participation (`src/urjasetu/reliability.py`, honesty notes).

## 5. Things UrjaSetu does not claim
- No working pilot, deployment, live household, utility or DISCOM partnership, or field measurement.
- No grid export, and no "virtual power plant" in the market sense.
- No verified way for a home to take part automatically. Interrupting an inverter's mains input (EP-2/EP-3) is
  **unverified and possibly unsafe**: it must not be tried outside a supervised bench test (S-1) with certified equipment
  and qualified electrical review. EP-4 (manufacturer control) assumes an interface that has not been shown to exist.
  EP-1 (the household switches when asked) needs no hardware but its response rate is assumed.
- No positive economics on any tested preset. No claim that the scheme pays for itself.
- No claim of outages prevented on a real network. "Trips avoided" are simulated trips in a stylised protection model.
- No battery-health diagnosis.

**Retired idea-round claims** (decision D-08; none appears in current materials, checked by search in
`docs/FINAL_VERIFICATION_REPORT.md`): "working pilot"; "real simulation output … 99.2%"; "35.4 W/m²"; "zero new hardware
capex" alongside a retrofit; "no rewiring"; "aggregator earns ₹0.20 Cr/MW"; "1,200+ cycles … barely touches backup life";
"90%+ life fully charged"; "100% centralised"; "no Indian competitor"; the "$1.5 B Uplight round"; "Schneider bet twice".

## 6. Assumptions that drive the numbers
Participation and response odds, the critical-load share, battery health priors where there is no telemetry, inverter
efficiency (0.85 in the pipeline; drawn per home in the lab), the reserve and depth-of-discharge limits, programme capex and opex per profile, participant credits,
the value of lost load (₹60/kWh) and any DFPO incentive (₹2,000/kW-year, only if a programme exists). All are in
`scenarios/*.yaml` or `src/urjasetu/schemas.py`, with sources and reasoning in `docs/MODEL_AND_ASSUMPTIONS.md` and
`docs/ECONOMICS.md`. Every one can be changed in the scenario lab and the run re-computed.

Table references (T1–T8) are to `docs/FINAL_BENCHMARK_REPORT.md`, generated from `docs/results/` by
`scripts/make_benchmark_tables.py`.
