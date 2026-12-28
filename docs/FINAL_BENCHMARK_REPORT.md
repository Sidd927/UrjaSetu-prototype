# Final Benchmark Report

_Release branch `release/hackathon-submission`, 2026-11-03. Every number in the tables at the end is generated from the
result files by `scripts/make_benchmark_tables.py`; none is typed by hand. All results are **simulated**. The scenario lab
runs on a **synthetic** feeder; the real-data pipeline ran here on its **synthetic fallback**, because the real datasets
are not installed on this machine. Nothing here is a field measurement._

## 1. What was run

| Run | Command | Output |
| --- | --- | --- |
| Scenario-lab benchmark: 21 presets × 10 paired seeds (20261121–20261130) | `make benchmark` (= `urjasetu benchmark --seeds 10`) | `docs/results/benchmark.json` (per-seed rows, statistics, provenance) |
| Scenario suite: every preset once, expected behaviour + invariants | `urjasetu suite` | `docs/results/scenario_suite.{json,md}` (21/21 pass) |
| Cross-platform check: 3 presets × 10 seeds in the Linux container | see T5 | `docs/results/benchmark_linux_subset.json` |
| Real-data pipeline, synthetic fallback | `make demo` / `run_pipeline(load="synthetic", …)` | T7 |
| Performance | `scripts/measure_performance.py` | `docs/results/performance.json` |

**Paired design.** Each seed simulates the same feeder twice, with and without coordination, on identical weather,
demand, outages, household behaviour and random draws (common random numbers). "Avoided" is baseline minus UrjaSetu.
The headline is **critical-load household-hours of interruption**: hours in which a home's essential fans and lights had no
supply. A seed's verdict is NET BENEFIT above +0.25 h, NET HARM below −0.25 h, and NO MATERIAL CHANGE otherwise.

**Uncertainty.** P10–P90 shows the spread across seeds. The 95% interval is a percentile bootstrap of the mean over the 10
seeds (2,000 resamples, fixed resampling seed). With 10 seeds it says how settled the mean is; it is not a field
confidence interval. Per-seed values are in `benchmark.json`, so no favourable seed can be quoted without the others.

**Trips are simulated.** "Overload trips" come from a stylised protection model: a sustained overload above the
configured ratio for a set number of blocks, or an instantaneous trip. "Trips avoided" means simulated trips that did not
occur in the coordinated run. It is not a claim about outages prevented on a real network.

## 2. Findings

1. **Coordination is not automatically beneficial.** Every preset that calls homes has a positive mean, but the medians
   are near zero and most seeds show no material change (T1). In the default feeder, 4 of 10 seeds benefit, 5 show no
   material change and 1 shows small harm. 19 of the 20 presets that call homes have at least one harm seed; only the
   hypothetical `oem_solar_recharge` has none.

2. **It helps where transformers trip near the margin, and the spread is wide.** `weak_transformers` has the largest mean
   (+110 h, 95% interval 24 to 232) and the most trips avoided (2.6 a season), and still 3 harm seeds. `frequent_shortfall`
   benefits on 7 of 10 seeds. On this feeder most of the default benefit comes from avoided trips rather than avoided
   shedding: with shedding all but gone (`high_renewable`), the mean barely moves (+40.9 h against +43.4 h).

3. **Rebound always exceeds the energy displaced.** In every preset, recharge after the event draws 1.55 to 3.0 times the
   energy delivered during it (T2), because of round-trip losses and because chargers recharge straight away. Feeder peak
   reduction is 0.2 to 2.9 kW on a feeder rated at about 360 kW. This is a margin tool for a stressed transformer on a
   bad evening, not a peak-shaving resource. The net change in energy bought is small and can go either way, because
   avoided outages also avoid the battery recharge that follows an outage.

4. **Calling more often is worse.** `asset_protection_policy` (call whenever loading exceeds 95%) delivers 3.5 times the
   energy of the default with 3 times the rebound, and has the most harm seeds (5 of 10).

5. **Safety constraints cost flexibility, by design.** `strict_safety` (no dispatch without battery-side telemetry) cuts
   delivered energy by two thirds (20 vs 60 kWh) and the mean benefit to +15.4 h, and removes every reserve breach (T3). Where
   battery health is poor or reported charge is too high (`poor_battery_health`, `stress_low_soc`), breaches rise to about 2.8
   a season (up to 8 in the worst seed). Over 10 seeds, all 28 breaches under `poor_battery_health` and 26 of 27 under
   `stress_low_soc` fall on homes without battery-side telemetry (EP-1, EP-2), judged on the assumed health prior; the other
   one is an EP-4 home whose telemetry the fault itself over-reports.
   Whether to accept that risk for the extra benefit is a human policy decision (D-17), left open.

6. **Failures cut the benefit and are never counted as delivered.** Communication loss, missing telemetry, high device
   failure and mass withdrawal each cut the mean to about +27 to +32 h. The scenario suite checks that no failed,
   undelivered or cancelled call is counted as energy (T8 invariants).

7. **Forecast error mis-targets events.** With a cool-biased, noisy temperature forecast, the planner calls more homes on
   the wrong evenings (394 home-events against 304 on the suite's seed), season forecast error rises, stress recall falls,
   and the mean benefit drops to +13.9 h.

8. **The economics are negative everywhere tested.** The resource value is negative in all 200 seeds of the 20 presets that
   call homes (T4). A standard inverter recharges at once at night prices close to the evening peak, so displaced energy is
   worth little after losses, and fixed per-participant costs exceed it. The societal view, which adds an assumed value of
   lost load, is negative on average in every preset; individual seeds turn positive in 10 presets, on the evenings where
   many hours of lost load are avoided. Viability would need
   solar-hour recharge (a manufacturer capability that has not been verified), near-zero operating cost, or an explicit,
   paid value for reliability. See `docs/ECONOMICS.md`.

9. **The forecast beats honest baselines, but its choice matters.** In the lab, gradient boosting beats persistence,
   seasonal-naive, the four-week mean and ridge on validation (2.19 vs 2.71 kW for the best naive baseline), on the held-out
   test (3.84 vs 5.30 kW) and on the season (T6). It was selected on validation alone. In the pipeline's synthetic fallback, the LightGBM
   quantile forecast beats seasonal-naive (1.46 vs 1.83 kW), but its P10–P90 band covers only 66% of hours against a
   nominal 80%, and the outage-risk model is weak once supply is on (AUC 0.61, recall 0.03), so its exclusion rule rarely
   triggers (T7).

10. **Results hold across platforms; single seeds do not.** The same code and seeds on Linux change 4 to 6 of 10 seeds'
    headline values, because the boosted-tree forecaster differs at floating-point level. Preset means stay inside each
    other's 95% intervals, verdict counts move by at most one seed, the resource value changes by under 2%, and the
    ranking is unchanged (T5). Quote distributions, not single runs.

## 3. Safety-violation analysis

| Engine | What is measured | Result |
| --- | --- | --- |
| Real-data pipeline | Calls ending below the reserve on the simulated **true** charge | **0 of 29** homes that joined (76 calls approved; only a home that presses 1 discharges) since the 28 Nov phone-flow changes, and **0 of 77** after the 3 Nov fix. Before that fix, **12 of 67** (lowest 42.3% against a 50% reserve), because the planner ignored inverter losses and telemetry error (`docs/FINAL_PROJECT_AUDIT.md`, P0-1) |
| Real-data pipeline | Calls vetoed by the independent gate | 0 on this run. The gate's tests show it blocks every unsafe call when the engine is deliberately broken |
| Scenario lab | Events ending below a household's true reserve | 0 to 0.3 a season in most presets; 2.7 to 2.8 with worn or over-reported batteries; 0 under `strict_safety` (T3) |
| Scenario lab | Homes vetoed by its independent gate | Reported per run in the simulator; covered by single-violation, mutation and property tests |

## 4. Real-data evidence: what this report can and cannot say
The team's real-data pipeline has also been run on real Pune load, outages and prices. Its year-long reliability study
found that peak calls do not reduce outages, and that the gain comes from backup-first shedding of non-critical load during
long cuts. Those figures are **not reproduced here**:
- the datasets are not on this machine (ESMI downloads need a guestbook form in a browser);
- they were produced **before** this release fixed the pipeline's reserve accounting, which changes how much each call
  drains;
- the full feeder-twin run had not finished when they were reported.

They must be rerun with `scripts/run_reliability_study.py` and `scripts/run_feeder_twin.py` on this branch before anyone
quotes them. See `submission/CLAIMS_AND_EVIDENCE.md`.

## 5. Reproduce
```bash
make benchmark                                   # docs/results/benchmark.json, a few minutes
.venv/bin/urjasetu suite                         # docs/results/scenario_suite.{json,md}
.venv/bin/python scripts/make_benchmark_tables.py   # regenerates the tables below from those files
```

## 6. Tables
<!-- tables:start -->
<!-- generated by scripts/make_benchmark_tables.py from benchmark.json, benchmark_linux_subset.json, scenario_suite.json; do not edit by hand -->

Provenance: `urjasetu benchmark --seeds 10` · Darwin arm64 · lab 0.2.0 · code `98e61ff58153` · numpy 2.4.6 · scikit-learn 1.7.2 · seeds 20261121–20261130

### T1. Critical-load household-hours avoided (paired, per preset, 10 seeds)

| Preset | Mean | 95% CI of mean | Median | P10 | P90 | SD | Seeds benefit / none / harm |
|---|---|---|---|---|---|---|---|
| `weak_transformers` | 110.2 | [24.3, 232.2] | 22.8 | −1.3 | 274.9 | 184.1 | 6 / 1 / 3 |
| `oem_solar_recharge` | 73.7 | [19.8, 136.7] | 27.1 | 0.0 | 190.8 | 100.9 | 7 / 3 / 0 |
| `stress_restoration_rebound` | 54.7 | [11.7, 110.1] | 11.8 | −0.8 | 137.0 | 87.1 | 6 / 2 / 2 |
| `optimistic` | 53.9 | [16.4, 93.4] | 27.5 | −0.2 | 150.4 | 66.2 | 6 / 3 / 1 |
| `frequent_shortfall` | 47.4 | [15.4, 84.2] | 12.4 | −0.3 | 129.2 | 62.9 | 7 / 2 / 1 |
| `capacity_greedy` | 43.4 | [3.1, 85.8] | 0.0 | −0.4 | 145.3 | 67.9 | 4 / 5 / 1 |
| `normal` | 43.4 | [3.1, 85.6] | 0.0 | −0.4 | 144.7 | 67.9 | 4 / 5 / 1 |
| `high_renewable` | 40.9 | [−0.2, 82.2] | 0.0 | −0.8 | 133.6 | 66.7 | 3 / 5 / 2 |
| `stress_low_soc` | 36.0 | [4.5, 69.5] | 4.8 | −0.7 | 128.5 | 56.9 | 5 / 3 / 2 |
| `asset_protection_policy` | 35.0 | [2.2, 69.1] | −0.2 | −1.1 | 126.8 | 57.5 | 4 / 1 / 5 |
| `poor_battery_health` | 34.9 | [1.9, 69.4] | 0.0 | −1.6 | 128.8 | 58.3 | 4 / 3 / 3 |
| `stress_mass_withdrawal` | 32.2 | [3.1, 67.5] | 0.0 | −0.4 | 131.6 | 56.6 | 4 / 5 / 1 |
| `stress_high_failure` | 27.6 | [3.1, 55.8] | 0.0 | −0.4 | 103.0 | 47.5 | 4 / 5 / 1 |
| `stress_comms_failure` | 27.1 | [3.1, 52.4] | 0.0 | −0.4 | 85.6 | 41.8 | 4 / 5 / 1 |
| `stress_missing_telemetry` | 27.0 | [3.1, 54.7] | 0.0 | −0.4 | 81.4 | 44.9 | 4 / 5 / 1 |
| `pessimistic` | 23.3 | [−0.3, 53.8] | 0.0 | −1.3 | 96.3 | 48.2 | 3 / 4 / 3 |
| `strict_safety` | 15.4 | [−0.1, 41.5] | 0.0 | −0.3 | 24.3 | 40.7 | 3 / 6 / 1 |
| `estop_demo` | 14.2 | [−0.4, 41.0] | 0.0 | −0.8 | 23.9 | 41.8 | 2 / 6 / 2 |
| `stress_forecast_error` | 13.9 | [1.7, 30.2] | 0.0 | −0.5 | 45.7 | 25.8 | 4 / 5 / 1 |
| `low_participation` | 13.0 | [−0.5, 39.6] | 0.0 | −0.4 | 13.2 | 41.8 | 1 / 8 / 1 |
| `no_eligible` | 0.0 | [0.0, 0.0] | 0.0 | 0.0 | 0.0 | 0.0 | 0 / 10 / 0 |

### T2. Energy, rebound and peak (season, mean of 10 seeds)

| Preset | Requested kWh | Delivered kWh | Failed kWh | Curtailed kWh | Recharge needed kWh | Rebound extra import kWh | Rebound ÷ delivered | Net import change kWh | Largest rebound step kW | Feeder peak reduction kW | Trips avoided |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `weak_transformers` | 99.9 | 47.9 | 39.9 | 12.2 | 80.1 | 97.5 | 2.03 | −31.0 | 5.7 | 1.5 | 2.6 |
| `oem_solar_recharge` | 128.8 | 98.2 | 21.3 | 8.3 | 151.7 | 186.3 | 1.90 | −22.6 | 10.3 | 2.9 | 1.7 |
| `stress_restoration_rebound` | 96.6 | 57.4 | 35.4 | 4.7 | 95.9 | 108.2 | 1.89 | −1.6 | 9.0 | 1.6 | 1.2 |
| `optimistic` | 150.0 | 103.0 | 41.4 | 6.8 | 171.3 | 175.7 | 1.71 | 30.2 | 9.4 | 1.5 | 1.2 |
| `frequent_shortfall` | 141.0 | 41.9 | 67.0 | 6.8 | 69.8 | 125.8 | 3.01 | 3.2 | 5.9 | 1.3 | 0.7 |
| `capacity_greedy` | 99.8 | 60.4 | 35.5 | 5.0 | 100.9 | 106.1 | 1.76 | 7.7 | 6.2 | 2.1 | 1.0 |
| `normal` | 99.9 | 60.2 | 36.1 | 4.7 | 100.6 | 105.8 | 1.76 | 7.7 | 6.1 | 2.0 | 1.0 |
| `high_renewable` | 103.0 | 71.1 | 33.2 | 3.9 | 118.7 | 112.7 | 1.58 | 13.1 | 6.3 | 1.8 | 1.0 |
| `stress_low_soc` | 100.0 | 57.3 | 38.8 | 4.9 | 95.9 | 99.9 | 1.74 | 10.6 | 6.4 | 1.2 | 0.8 |
| `asset_protection_policy` | 298.3 | 209.8 | 92.6 | 8.3 | 351.5 | 324.5 | 1.55 | 98.6 | 9.9 | 2.8 | 0.8 |
| `poor_battery_health` | 91.5 | 52.5 | 35.7 | 4.6 | 87.8 | 92.6 | 1.76 | 8.2 | 6.0 | 1.0 | 0.8 |
| `stress_mass_withdrawal` | 99.9 | 42.2 | 36.2 | 20.4 | 70.6 | 78.9 | 1.87 | 6.9 | 4.6 | 0.9 | 0.7 |
| `stress_high_failure` | 101.3 | 37.0 | 58.2 | 6.4 | 61.8 | 75.1 | 2.03 | 7.7 | 4.2 | 0.9 | 0.6 |
| `stress_comms_failure` | 92.6 | 49.4 | 38.6 | 4.9 | 82.5 | 89.6 | 1.81 | 13.2 | 5.6 | 1.3 | 0.6 |
| `stress_missing_telemetry` | 70.8 | 42.0 | 25.1 | 4.7 | 70.1 | 73.5 | 1.75 | 7.4 | 4.4 | 0.8 | 0.6 |
| `pessimistic` | 60.3 | 30.3 | 26.4 | 3.8 | 50.6 | 56.6 | 1.87 | 3.6 | 4.7 | 0.8 | 0.5 |
| `strict_safety` | 24.8 | 20.0 | 1.5 | 3.1 | 32.3 | 53.3 | 2.67 | 3.0 | 1.9 | 0.9 | 0.3 |
| `estop_demo` | 50.9 | 27.2 | 18.8 | 3.9 | 45.5 | 47.4 | 1.74 | 8.6 | 4.3 | 0.2 | 0.3 |
| `stress_forecast_error` | 78.1 | 47.8 | 27.1 | 2.7 | 80.1 | 94.5 | 1.98 | 21.0 | 4.8 | 0.7 | 0.3 |
| `low_participation` | 41.9 | 22.8 | 16.9 | 2.6 | 37.9 | 42.7 | 1.87 | 5.3 | 2.6 | 0.6 | 0.3 |
| `no_eligible` | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | n/a | 0.0 | 0.0 | 0.0 | 0.0 |

### T3. Safety and participant risk (season, mean of 10 seeds)

| Preset | Reserve breaches (mean; max seed) | Backed load left dark during events kWh | Added critical unserved for worse-off participants kWh |
|---|---|---|---|
| `weak_transformers` | 0.2; 1 | 0.05 | 0.19 |
| `oem_solar_recharge` | 0.0; 0 | 0.02 | 0.19 |
| `stress_restoration_rebound` | 0.2; 1 | 0.08 | 0.10 |
| `optimistic` | 0.3; 2 | 0.19 | 0.15 |
| `frequent_shortfall` | 0.1; 1 | 0.07 | 0.13 |
| `capacity_greedy` | 0.2; 1 | 0.10 | 0.09 |
| `normal` | 0.2; 1 | 0.09 | 0.09 |
| `high_renewable` | 0.2; 1 | 0.09 | 0.09 |
| `stress_low_soc` | 2.7; 7 | 0.39 | 0.26 |
| `asset_protection_policy` | 1.0; 6 | 0.38 | 0.18 |
| `poor_battery_health` | 2.8; 8 | 0.42 | 0.27 |
| `stress_mass_withdrawal` | 0.2; 1 | 0.09 | 0.09 |
| `stress_high_failure` | 0.2; 1 | 0.07 | 0.07 |
| `stress_comms_failure` | 0.2; 1 | 0.06 | 0.08 |
| `stress_missing_telemetry` | 0.2; 1 | 0.05 | 0.06 |
| `pessimistic` | 0.9; 3 | 0.09 | 0.07 |
| `strict_safety` | 0.0; 0 | 0.00 | 0.03 |
| `estop_demo` | 0.0; 0 | 0.06 | 0.06 |
| `stress_forecast_error` | 0.0; 0 | 0.09 | 0.07 |
| `low_participation` | 0.2; 1 | 0.04 | 0.02 |
| `no_eligible` | 0.0; 0 | 0.00 | 0.00 |

### T4. Economics (₹ per year for the 400-home feeder, under stated assumptions)

| Preset | Resource mean | Resource P10 to P90 | Societal mean | Societal P10 to P90 | Seeds with negative resource value |
|---|---|---|---|---|---|
| `weak_transformers` | −72,601 | −89,120 to −57,854 | −19,267 | −62,195 to 44,210 | 10/10 |
| `oem_solar_recharge` | −64,945 | −85,645 to −52,035 | −24,442 | −58,952 to 23,541 | 10/10 |
| `stress_restoration_rebound` | −69,608 | −84,873 to −57,594 | −40,792 | −62,764 to −9,151 | 10/10 |
| `optimistic` | −104,852 | −128,076 to −89,343 | −74,455 | −100,974 to −39,597 | 10/10 |
| `frequent_shortfall` | −66,807 | −77,738 to −57,897 | −43,903 | −62,144 to −16,742 | 10/10 |
| `capacity_greedy` | −69,050 | −86,425 to −57,895 | −44,319 | −67,787 to −4,846 | 10/10 |
| `normal` | −69,022 | −86,444 to −57,854 | −44,300 | −67,814 to −4,622 | 10/10 |
| `high_renewable` | −69,925 | −86,979 to −56,965 | −46,029 | −68,354 to −4,882 | 10/10 |
| `stress_low_soc` | −68,304 | −81,229 to −58,011 | −48,357 | −64,797 to −12,814 | 10/10 |
| `asset_protection_policy` | −84,269 | −96,114 to −72,154 | −63,817 | −86,823 to −20,292 | 10/10 |
| `poor_battery_health` | −67,888 | −80,360 to −57,685 | −48,347 | −67,681 to −12,249 | 10/10 |
| `stress_mass_withdrawal` | −66,761 | −78,982 to −57,157 | −49,117 | −66,725 to −8,048 | 10/10 |
| `stress_high_failure` | −65,116 | −75,393 to −56,205 | −49,790 | −65,349 to −22,027 | 10/10 |
| `stress_comms_failure` | −66,289 | −78,934 to −55,800 | −51,049 | −65,368 to −27,806 | 10/10 |
| `stress_missing_telemetry` | −65,435 | −75,868 to −56,528 | −50,310 | −65,400 to −26,635 | 10/10 |
| `pessimistic` | −45,203 | −54,120 to −37,325 | −33,529 | −47,371 to −9,831 | 10/10 |
| `strict_safety` | −61,796 | −69,726 to −55,510 | −53,542 | −63,814 to −45,648 | 10/10 |
| `estop_demo` | −62,691 | −70,625 to −57,238 | −54,802 | −67,105 to −49,136 | 10/10 |
| `stress_forecast_error` | −64,722 | −70,866 to −59,178 | −56,688 | −69,641 to −44,065 | 10/10 |
| `low_participation` | −28,589 | −36,856 to −21,467 | −21,272 | −34,361 to −14,626 | 10/10 |
| `no_eligible` | 0 | 0 to 0 | 0 | 0 to 0 | 0/10 |

### T5. Cross-platform check (same code, same seeds)

Linux run: `docker run --rm urjasetu urjasetu benchmark --seeds 10 --presets normal,weak_transformers,frequent_shortfall` on Linux aarch64 (docker image urjasetu:release on Apple silicon).

| Preset | macOS mean [95% CI] | Linux mean [95% CI] | macOS B/N/H | Linux B/N/H | Seeds with identical headline | Resource mean macOS vs Linux |
|---|---|---|---|---|---|---|
| `frequent_shortfall` | 47.4 [15.4, 84.2] | 39.8 [7.9, 79.5] | 7 / 2 / 1 | 6 / 3 / 1 | 5/10 | −66,807 vs −65,637 |
| `normal` | 43.4 [3.1, 85.6] | 35.8 [3.3, 70.0] | 4 / 5 / 1 | 4 / 5 / 1 | 6/10 | −69,022 vs −67,816 |
| `weak_transformers` | 110.2 [24.3, 232.2] | 136.2 [30.4, 285.1] | 6 / 1 / 3 | 7 / 1 / 2 | 4/10 | −72,601 vs −74,320 |

### T6. Lab forecast models, default preset, seed 20261121 (selected: `gbm`, lowest validation evening MAE (2.19 kW); best baseline seasonal_d7 = 2.71 kW)

| Model | Validation MAE kW | Test MAE kW | Test RMSE kW | Test MAPE % | Test bias kW | Test stress precision / recall | Season MAE kW | Season stress precision / recall |
|---|---|---|---|---|---|---|---|---|
| Persistence (same block, D-2) | 3.37 | 5.30 | 6.91 | 7.4 | −0.35 | 0.57 / 0.53 | 6.54 | 0.76 / 0.82 |
| Seasonal naive (same block, D-7) | 2.71 | 6.66 | 8.63 | 9.1 | −2.22 | 0.32 / 0.18 | 8.01 | 0.54 / 0.74 |
| Same-block mean of last 4 weeks | 2.83 | 6.58 | 8.73 | 8.6 | −5.03 | n/a / 0.00 | 9.26 | 0.21 / 0.26 |
| Ridge regression (temperature + lags + calendar) | 2.69 | 5.14 | 6.53 | 7.1 | −0.85 | 0.56 / 0.26 | 5.68 | 0.69 / 0.80 |
| Gradient boosting (sklearn HistGradientBoosting) (selected) | 2.19 | 3.84 | 5.03 | 5.4 | −0.99 | 0.68 / 0.55 | 4.39 | 0.68 / 0.92 |

Uncertainty band from validation residuals: −1.82 to +5.02 kW, covering 80% of validation evenings (nominal 80%).

### T7. Real-data pipeline on its synthetic fallback (reproducible without the datasets)

| Quantity | Value |
|---|---|
| Sources | load: SYNTHETIC load and weather; outages: SYNTHETIC outages, not ESMI-calibrated; grid_stress: none: feeder peaks only; fleet: SIMULATED households, batteries and telemetry; dispatch: SIMULATED: no household or device is contacted; replies: SIMULATED: a called home counts only if it presses 1; without a reply, 45% are assumed to (an unmeasured assumption shared with the scenario lab); meters: none: homes are limited by mean feeder load |
| Day-ahead forecast MAE, held-out hours | 1.46 kW vs 1.83 kW seasonal-naive (evening 1.77 vs 2.24) |
| P10–P90 coverage | 66% (nominal 80%) |
| Outage-risk model | AUC 0.72 overall, 0.61 with supply on; Brier 0.077 vs base rate 0.088; with supply on, precision 0.10 and recall 0.03 |
| Dispatch | 7 rounds, 15.2 kWh from homes that joined against 18.6 kWh planned; 76 calls approved by the gate, 0 vetoed; 29 homes joined and 47 gave no answer (assumed answers at a 45% planning join rate; only joined homes count) |
| Reserve breaches on true (simulated) charge | 0 |

### T8. Scenario suite (`urjasetu suite`, seed 20261121): 21/21 pass

| Preset | Condition | Expected | Observed | Safety response | Reliability (critical h avoided) | Rebound kWh | Resource ₹/yr | Pass |
|---|---|---|---|---|---|---|---|---|
| `normal` | Evening peak in a heat wave (default feeder) | Events are called only on forecast-stressed evenings | 4 event evenings, 304 home-events | vetoes 0, reserve breaches 0 | no material change, +0.0 | 123 | -67,613 | PASS |
| `weak_transformers` | Transformer overload near the protection margin | Overload trips occur in the baseline and coordination can avoid some | baseline trips 36, avoided 5 | vetoes 0, reserve breaches 0 | net benefit, +242.2 | 113 | -85,873 | PASS |
| `frequent_shortfall` | Renewable variability: frequent supply shortfall | More shedding than the default feeder | baseline shed DT-h 47.5 vs 4.75 in normal | vetoes 0, reserve breaches 0 | net benefit, +11.5 | 121 | -65,031 | PASS |
| `high_renewable` | High renewable availability | Less shedding than the default feeder | baseline shed DT-h 0 vs 4.75 in normal | vetoes 0, reserve breaches 0 | no material change, +0.0 | 115 | -67,574 | PASS |
| `stress_forecast_error` | Forecast error (cool-biased, noisy temperature) | Season forecast error rises and stress recall falls, so events are mis-targeted | season MAE 5.71 vs 4.39 kW, stress recall 0.82 vs 0.92; home-events 394 vs 304 | vetoes 0, reserve breaches 0 | no material change, +0.0 | 156 | -69,831 | PASS |
| `stress_low_soc` | Low battery reserve (SOC over-reported by 15 points, older fleet) | Reserve breaches are measured and reported, never hidden | reserve breaches 5 vs 0 in normal | vetoes 0, reserve breaches 5 | net benefit, +11.2 | 114 | -68,205 | PASS |
| `poor_battery_health` | Poor battery health (true SOH mean 0.60) | More homes excluded as degraded than on the default feeder | degraded exclusions 28 vs 0 in normal | vetoes 0, reserve breaches 4 | net harm, -1.5 | 105 | -67,331 | PASS |
| `stress_missing_telemetry` | Missing household telemetry (60% daily reachability) | More homes excluded for missing telemetry; none dispatched on it | telemetry exclusions 185 vs 24 in normal | vetoes 0, reserve breaches 0 | no material change, +0.0 | 80 | -64,932 | PASS |
| `stress_comms_failure` | Communication failure after the decision | Commands are not delivered on the outage day and nothing is counted | 66 undelivered commands, all at 0 kWh | vetoes 0, reserve breaches 0 | no material change, +0.0 | 87 | -64,895 | PASS |
| `low_participation` | Low household participation (25% consent) | Fewer participants and less energy than the default | participants 60 vs 122 in normal | vetoes 0, reserve breaches 0 | no material change, +0.0 | 55 | -34,189 | PASS |
| `stress_mass_withdrawal` | Multiple household withdrawals mid-event (10% per block) | Many events end by opt-out and count as curtailed | opt-out endings 80 vs 6 in normal | vetoes 0, reserve breaches 0 | no material change, +0.0 | 94 | -66,403 | PASS |
| `stress_restoration_rebound` | Rebound charging spike after restoration | Restoration staggers and pre-start cancellations engage | 21 staggers, 6 cancelled at start, rebound 109 kWh | vetoes 0, reserve breaches 0 | net benefit, +11.2 | 109 | -67,130 | PASS |
| `estop_demo` | Emergency stop during an active event | Active events end, no dispatch afterwards, the stop is audited | 47 events ended by the stop; later days blocked | vetoes 0, reserve breaches 0, e-stop | no material change, +0.0 | 88 | -66,818 | PASS |
| `stress_high_failure` | High failure rate (devices, compliance, overrides) | More energy fails than on the default; none of it is counted | failed kWh 56.646 vs 35.673 in normal | vetoes 0, reserve breaches 0 | no material change, +0.0 | 87 | -64,874 | PASS |
| `strict_safety` | Strict safety (no dispatch without battery telemetry) | No reserve breaches, at the cost of flexibility | breaches 0, delivered 24.3 vs 74.5 kWh | vetoes 0, reserve breaches 0 | no material change, +0.0 | 57 | -62,122 | PASS |
| `no_eligible` | No flexibility (nobody consents) | A valid zero result identical to the baseline | no events; ledger identical to baseline | vetoes 0, reserve breaches 0 | no material change, +0.0 | 0 | 0 | PASS |
| `optimistic` | Optimistic participation and compliance | More energy delivered than the default | delivered kWh 128.153 vs 74.499 in normal | vetoes 0, reserve breaches 2 | no material change, +0.0 | 210 | -101,558 | PASS |
| `pessimistic` | Pessimistic participation, compliance and batteries | Less energy delivered than the default | delivered kWh 39.311 vs 74.499 in normal | vetoes 0, reserve breaches 2 | net benefit, +11.8 | 58 | -44,646 | PASS |
| `oem_solar_recharge` | Hypothetical OEM control with solar-hour recharge | More OEM participants, recharge deferred to solar hours | EP-4 participants 79 vs 12 | vetoes 0, reserve breaches 0 | no material change, +0.0 | 215 | -58,838 | PASS |
| `asset_protection_policy` | Policy: call whenever loading exceeds 95% | More event evenings than the scarcity-only default | event evenings 22 vs 4 in normal | vetoes 0, reserve breaches 0 | net harm, -0.5 | 355 | -86,500 | PASS |
| `capacity_greedy` | Policy: largest batteries first | Calls correlate with battery size at least as much as under rotation | corr(calls, capacity) 0.10 vs 0.10 | vetoes 0, reserve breaches 0 | no material change, +0.0 | 122 | -67,583 | PASS |
<!-- tables:end -->
