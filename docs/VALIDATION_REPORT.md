# Validation Report (Phase 1)

> **Superseded (2026-11-03).** This is the Phase 1 validation record for the scenario lab alone (`phase-1/prototype-build`),
> kept for history. Its counts (92 tests, 16 presets) and benchmark table predate the integration with the real-data
> pipeline. Current results: `docs/FINAL_BENCHMARK_REPORT.md` (21 presets, uncertainty intervals, cross-platform check) and
> `docs/FINAL_VERIFICATION_REPORT.md` (all checks, current counts).

Executed 2026-10-21 on branch `phase-1/prototype-build`, macOS, Python 3.12.13, Node 26. Every number below comes from commands actually run. All results are **simulated on synthetic data**; none is a field measurement.

## 1. Automated tests
`make check` runs ruff (clean), mypy (no issues, 19 files) and pytest: **92 passed, 1 skipped**, about 6 s.

| File | Tests | Covers |
|---|---|---|
| `test_config_synth.py` | 19 | Config validation and hard safety ceilings; preset loading and path-traversal rejection; seeded-stream determinism; population constraints (EP-2/EP-3 only with plug-connected inverters); participation changes do not perturb demand |
| `test_physics_invariants.py` | 12 | SOC within [cut-off, 1]; battery energy balance (≤ 1e-9 kWh); served + unserved = demand; no export; import = served + charging; delivered reconciles three ways; failed devices never counted; one event per home per day; event duration ≤ policy; no reserve breach in the fixture |
| `test_safety.py` | 22 | 13 single-violation negative tests (each excluded **and** vetoed by the gate); e-stop veto; over-long and over-capacity plans; the lower confidence bound is used; feasible duration shrinks with energy; **mutation test** (eligibility broken ⇒ gate still blocks); **property-based tests** (400 random fleets/plans; 60 random planner runs) against an independently written oracle |
| `test_forecast.py` | 8 | **Leakage test** (perturbing D−1 and later leaves features unchanged); chronological split order; baselines present; selection rule; quantile ordering and coverage; forced-model fallback; metric arithmetic; ridge standardisation fitted on training data only |
| `test_scenarios.py` | 9 | Zero eligible ⇒ valid zero result identical to baseline; dispatch disabled ⇒ baseline; e-stop blocks later dispatch and is audited; comms outage ⇒ commands not delivered and 0 kWh; outage at decision ⇒ pre-start cancellation (regression); optimistic SOC bias contained; determinism and seed sensitivity of the result hash; ledger reconciliation; bundle honesty flags |
| `test_econ_fair_report.py` | 13 | Price profile, CRF, cycle-life interpolation; transfers (credits, DFPO) do not change the resource test; break-even consistency (skipped: the fixture programme is uneconomic at any capex); Jain/Gini; export round trip and tamper detection; no phone/email patterns in exports; run-ID path safety; audit-chain tamper detection; SMS segmenting and MOCK flags |
| `test_api.py` | 10 | Health/presets; run round trip and cache; decisions/household/exports; invalid requests ⇒ problem+json (unsafe config, oversize fleet, bad preset, extra fields); unknown run; oversized body ⇒ 413; zero-eligible via API |

**Defects found by these tests and fixed during the build** (see DECISIONS_LOG):
- dispatch of drained batteries after an outage that began at the decision block (D1-10);
- rebound-induced extra shedding on shortfall days (D1-11);
- e-stop-blocked slots counted as "called" (D1-12);
- forecast model selected on an unrepresentative validation window (D1-07).

## 2. Reproducibility
- Two runs of the same configuration give identical `run_id` and `result_hash` (test). A different seed gives a different hash (test).
- **Fresh clone** (`git clone` into `/tmp`, then only `make setup`, `make test`, `make run`, `make web-install`, `make web-build`, `make serve`):
  - setup through build took 66 s;
  - 92 passed / 1 skipped;
  - the default run produced `run_7475bbe7f02b795d` with result hash `sha256:eb381037…63b4fa`, **identical** to the original checkout;
  - `urjasetu validate` returned VALID;
  - the server answered health, served the dashboard, ran a scenario (201) and rejected an unsafe override (422 problem+json).
- The engine imports no network library. After installation the demo runs offline (fonts bundled).

## 3. Forecast evaluation (default scenario, seed 20261121; SYNTHETIC data)
Target: DT load, evening blocks 17:00–23:30, issued D−1 18:00. Stress = (day, DT) evening peak above 105% of rating.

| Model | Validation MAE kW | Test MAE kW | Test RMSE kW | Test MAPE % | Test bias kW | Test stress P / R (n = 38) | Season MAE kW | Season stress P / R |
|---|---|---|---|---|---|---|---|---|
| Persistence (D−2) | 3.37 | 5.30 | 6.91 | 7.4 | −0.35 | 0.57 / 0.53 | 6.54 | 0.76 / 0.82 |
| Seasonal naive (D−7) | 2.71 | 6.66 | 8.63 | 9.1 | −2.22 | 0.32 / 0.18 | 8.01 | 0.54 / 0.74 |
| 4-week same-block mean | 2.83 | 6.58 | 8.73 | 8.6 | −5.03 | n/a / 0.00 | 9.26 | 0.21 / 0.26 |
| Ridge | 2.69 | 5.14 | 6.53 | 7.1 | −0.85 | 0.56 / 0.26 | 5.68 | 0.69 / 0.79 |
| **Gradient boosting (selected)** | **2.21** | **3.87** | **5.03** | **5.4** | −1.05 | **0.69 / 0.58** | **4.38** | 0.67 / **0.92** |

- Selection used validation evening MAE only (the test and season data were never used for selection).
- The validation window had no stress evenings, so P/R there is undefined.
- The interval from validation residuals (−1.84, +5.17 kW) covers 80% on validation.
- An earlier split that validated in winter selected a naive baseline that failed in the hot test period (D1-07). This is why the validation window now sits just before the season.

## 4. Paired scenario benchmark (10 seeds per preset)
Command: `urjasetu benchmark --seeds 10` (about 2.5 min); output `docs/results/benchmark.json`. "Avoided" = baseline − UrjaSetu on identical exogenous conditions. Verdict threshold ±0.25 critical household-hours. Money is ₹ per year for the 400-home feeder, under assumptions.

| Preset | Critical household-h avoided: mean [P10, P90] | Seeds: benefit / none / harm | Unserved kWh avoided (mean) | Trips avoided (mean) | Delivered kWh | Rebound kWh | Reserve breaches (mean) | Resource ₹/yr (mean) | Societal ₹/yr (mean) |
|---|---|---|---|---|---|---|---|---|---|
| `normal` | 43.4 [-0.4, 145.3] | 4 / 5 / 1 | 91.9 | 1.0 | 59.4 | 104.5 | 0.2 | -68,934 | -44,432 |
| `weak_transformers` | 110.5 [-1.1, 273.6] | 6 / 1 / 3 | 198.1 | 2.6 | 48.2 | 96.0 | 0.2 | -72,692 | -18,981 |
| `frequent_shortfall` | 47.5 [-0.3, 130.1] | 7 / 2 / 1 | 83.9 | 0.7 | 41.8 | 125.6 | 0.1 | -66,813 | -43,991 |
| `oem_solar_recharge` | 73.9 [0.0, 191.1] | 7 / 3 / 0 | 151.5 | 1.7 | 96.3 | 182.9 | 0.0 | -64,852 | -24,315 |
| `optimistic` | 50.4 [-0.2, 138.0] | 6 / 3 / 1 | 105.4 | 1.1 | 99.9 | 170.4 | 0.2 | -104,255 | -76,112 |
| `pessimistic` | 23.4 [-1.3, 97.6] | 3 / 4 / 3 | 45.0 | 0.5 | 31.3 | 59.4 | 0.8 | -45,362 | -33,233 |
| `low_participation` | 8.4 [-0.4, 8.6] | 1 / 8 / 1 | 18.3 | 0.2 | 23.2 | 44.7 | 0.2 | -28,212 | -23,339 |
| `no_eligible` | 0.0 [0.0, 0.0] | 0 / 10 / 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0 | 0 |
| `stress_comms_failure` | 35.5 [-0.4, 118.1] | 4 / 5 / 1 | 74.1 | 0.8 | 51.5 | 91.8 | 0.2 | -67,285 | -47,484 |
| `stress_low_soc` | 40.5 [-0.4, 129.9] | 5 / 4 / 1 | 84.6 | 0.9 | 57.1 | 99.0 | 2.5 | -68,728 | -46,133 |
| `stress_forecast_error` | 13.8 [-0.5, 44.8] | 4 / 5 / 1 | 29.9 | 0.3 | 50.5 | 98.4 | 0.0 | -65,025 | -57,058 |
| `stress_restoration_rebound` | 54.6 [-0.8, 137.1] | 6 / 2 / 2 | 106.8 | 1.2 | 57.5 | 108.4 | 0.2 | -69,598 | -40,905 |
| `estop_demo` | 14.2 [-0.8, 23.9] | 2 / 6 / 2 | 28.3 | 0.3 | 28.2 | 48.6 | 0.0 | -62,671 | -55,070 |
| `asset_protection_policy` | 34.9 [-1.1, 126.4] | 4 / 1 / 5 | 77.8 | 0.8 | 210.5 | 326.4 | 1.0 | -84,306 | -63,660 |
| `capacity_greedy` | 43.4 [-0.4, 145.6] | 4 / 5 / 1 | 92.1 | 1.0 | 59.6 | 104.9 | 0.2 | -68,936 | -44,388 |
| `strict_safety` | 10.8 [-0.3, 19.6] | 3 / 6 / 1 | 21.0 | 0.2 | 20.6 | 54.7 | 0.0 | -61,417 | -55,769 |

Seeds: 20261121 to 20261130 (10 consecutive seeds per preset)

### Reading the benchmark
1. **Benefit is conditional, not universal.** In the default feeder, 4 of 10 seeds benefit, 5 show no material change and 1 shows small harm. Benefit concentrates where outages come from overload trips or shedding near the margin: `weak_transformers` mean +110 h, `frequent_shortfall` 7 of 10 seeds positive. Where outages are fault-driven, a ~0.3 kW-per-home resource cannot help.
2. **Mechanism matters more than optimism.**
   - `oem_solar_recharge` (hypothetical OEM control with solar-hour recharge) is the only preset with **no harm seeds**.
   - `optimistic` participation delivers more energy but costs more and gains little extra reliability.
3. **Calling more often is worse.** `asset_protection_policy` triggers at 95% loading. It delivers 3.5× more energy but produces 3× the rebound and the most harm seeds (5 of 10); its mean benefit is lower than the scarcity-only default.
4. **Fairness ordering does not bind at this participation.** `capacity_greedy` ≈ `normal`, because every eligible home is needed. Fairness becomes a real trade-off only when flexibility exceeds need.
5. **Safety trade-off.**
   - Reserve breaches appear only with degraded batteries in homes without telemetry: mean 0.2 per season by default, 2.5 under `stress_low_soc`.
   - `strict_safety` removes the breaches but cuts the benefit to 10.8 h. This is left as a human decision (D-17).
6. **Economics are negative in every preset** (resource and societal means), even where reliability improves. See [ECONOMICS.md](ECONOMICS.md).
7. **Forecast error costs reliability.** `stress_forecast_error` cuts the mean benefit from 43 h to 14 h, because the planner under-calls on hot evenings.

## 5. Dashboard verification (manual, browser automation on the built app)
- All 11 views were rendered against a live run with no `NaN`, `undefined` or error states (scripted check of every view).
- The e-stop fault run from the Faults view (2.4 s) showed 48 events ended, later slots blocked, audit chain verified.
- A scenario-lab run (OEM share 60% with solar recharge) re-ran the engine, and the comparison table updated.
- Defect found and fixed: the explanation checklist showed unevaluated rules as passed for non-consenting homes.
- **Not done:** automated browser E2E tests in CI; an axe accessibility audit; mobile layout testing beyond CSS breakpoints.

## 6. Not validated (explicitly)
Real feeder data; real household behaviour; inverter input-interruption physics (bench test S-1); certified device behaviour; OEM interfaces; prices and costs; battery degradation; the regulatory eligibility of inverter batteries under RERC rules.
