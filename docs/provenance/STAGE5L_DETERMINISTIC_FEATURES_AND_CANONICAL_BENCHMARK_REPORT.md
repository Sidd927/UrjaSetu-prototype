# Stage 5L report: deterministic cyclical features, forecast robustness and the canonical benchmark environment

Branch `feature/ws01-ws02-measurement-provenance`, based on the Stage 5K closeout `ff58fce`. Dated 2026-12-10.
Pushed to the feature branch only; not merged, not deployed.

| Checkpoint | Commit | What it delivered |
|---|---|---|
| A | `d52303b` | The features |
| B | `5d13871` | The canonical environment |
| B fixes | `1d60c25` | cloudpickle added to the wheel set |
| B fixes | `a329ab6` | Workflow fixes and the canonical traces |
| C | this report's commit | The archived canonical benchmark and its pins |

Everything here is **SIMULATED on SYNTHETIC data**. Nothing is real grid data or grid export.
- **Seeds.** Only the burned benchmark design was used: 21 presets × seeds 20261121–20261130. No seed was added,
  dropped or chosen from results.
- **Unchanged.** No reserve threshold, safety policy, simulation physics, orchestration, random-number generation, FMA
  behaviour or forecast threshold changed.
- **Historical evidence.** It was read, never modified. The historical Mac benchmark
  (`docs/results/benchmark.json`, benchmark-v1) remains the immutable reference.
- **Nature of the comparison.** The new benchmark is a **versioned implementation comparison**, not a confirmatory
  experiment.
- **Platforms.** Results from different platforms are reported side by side, never pooled. A second platform is
  never called a replication.

## 1. Summary

| Question | Answer |
|---|---|
| What was changed? | One thing, behind a version switch: the forecast's six time-of-day harmonic features (§3). <br>• `tod-harmonics-libm-v1` is the historical run-time `np.sin`/`np.cos`. It is still the default. <br>• `tod-harmonics-canonical-v2` is a fixed table of 25 correctly rounded binary64 constants plus exact symmetry. <br>The two have different `config_hash`, `run_id` and `benchmark_version`. |
| Is the historical path intact? | **Yes.** Through the Stage 5L code, v1 reproduces the archived Stage 5K reference-Mac trace in 210/210 pairs. That covers the World, all 30 forecasts (every feature, GBM tree and P50) and every published and unrounded row (§4). <br>v1 in the canonical Linux image reproduces the archived Stage 5J Linux benchmark exactly: content SHA-256 `5ca3d004…` in both. |
| Are the v2 features identical across platforms? | **Yes, bit for bit.** Checked on the reference Mac (macOS arm64), macOS arm64 CI, macOS x86_64, Linux x86_64 and Linux arm64. <br>• SHA-256 `fd59beeb…`; 49/25/17 distinct values per column. <br>• The same bits reach the model input. <br>• The values are stable across fresh processes. <br>The v1 table has three different bit patterns on those five platforms (§5.1). |
| Do platforms now take the same decisions? | **Not everywhere, but far more often.** Native v2, compared with the reference Mac's native v2 (§5.3): <br>• identical dispatch decisions in **210/210 pairs** in the canonical environment, on native Linux x86_64 and on native Linux arm64. With v1, Stage 5K found 97 pairs with changed decisions. <br>• identical decisions in **26/30** on the macOS arm64 runner (macOS 15.8.2) and **28/30** on macOS x86_64. <br>With identical (frozen) forecasts, the engine is decision-identical in every pair on every platform (Tier 2). |
| Did all numerical differences vanish? | **No.** The World still differs at ULP level between platforms (Stage 5K D1–D3). Those differences reach the continuous forecast inputs, and on some platforms they still move GBM forecasts by up to 0.22 kW (§5.3, §5.4). <br>The canonical environment and the reference Mac agree in every published value. They still differ in unrounded validation residuals (40 of 210 rows, at most 7.1e-15 kWh) and in World and ridge floats. |
| What does v2 do to the forecast? | **Model selection is unchanged** in 30/30 forecast configurations on both the Mac and the canonical environment. <br>• The GBM is a different model: bins 87/85/79/87/81/81 become 49/25/17/49/25/17, and about 2.6% of trees are structurally equal. <br>• Its accuracy is statistically indistinguishable: mean GBM validation evening-MAE change −0.005 kW, test −0.009 kW, range ±0.16 kW, against a typical GBM error near 2.2 kW (§6.1). |
| How robust is model selection? | **Weak, under either version** (§6.2). Of the 20 distinct forecast problems: <br>• in 14 the bootstrap gives the validation winner under 80% probability of being best; <br>• in 16 the margin's 95% interval includes zero; <br>• in 9 (v2) the selected model is not the best on the test period. <br>A one-standard-error parsimony rule (C1) would be worse on test in 13 of 14 changed choices. It is **not** recommended. |
| What does v2 do to decisions and safety? | **On the reference Mac, v1 → v2** (§7): <br>• dispatch decisions change in 140 of 210 pairs; <br>• acted events 32,426 → 31,181; S01 reserve breaches 98 → 78; S02 violations 388 → 364; distinct violating events 464 → 423; <br>• avoided critical-interruption household-hours 7,670 → 7,880; delivered energy 11,785 → 11,285 kWh; <br>• one seed's verdict moves in each of 4 of 21 presets. <br>**In the canonical environment, v1 → v2**: decisions change in 120 pairs, and one seed's verdict moves in 3 presets. <br>These are the same kind of threshold sensitivity Stage 5K documented. They are not an improvement or a regression of the controller. |
| Is the canonical environment reproducible and checked? | **Yes**, profile `urjasetu-canonical-linux-amd64-1` (§8). <br>• **Same content.** Three v2 benchmarks on two x86_64 CPU models (AMD EPYC 7763, Zen 3, AVX2 only; AMD EPYC 9V45, Zen 5, AVX-512) gave identical content. So did two v1 benchmarks. The A/B ran on a third model (Intel Xeon 6975P-C) and gave the same totals. <br>• **Every property checked.** Each property is checked in the running process. The bare runner and a container with `OMP_NUM_THREADS=4` are reported **not canonical**, with each mismatch named. <br>• **Reference pinned.** The canonical v2 benchmark is archived and pinned as the Tier-1 STRICT reference, and the workflow now checks every canonical run against it. |
| Is the deployment architecture decided? | **No.** The canonical profile is a benchmark and CI environment. Choosing a deployment architecture, and adopting v2 as the default, are the owner's decisions (§11, §12). |

## 2. The original issue

Stage 5K showed that the same code, seeds and pinned packages gave different benchmark figures on the reference Mac
and on Linux, and traced that difference bit for bit:

- **D1–D3, the source.** Last-bit (ULP) differences in compiled numerical code:
  - D1: the macOS arm64 numpy wheel fuses `a + b*c` into an FMA in some random draws and in `np.interp`;
  - D2: Apple libm and glibc round `sin`/`cos`/`exp`/`log` differently in the last bit;
  - D3: BLAS kernels and thread counts reduce in different orders.

  These move the synthetic World by a few ULP and, given identical forecasts, change no decision.
- **D4, the amplifier.** The day-ahead forecast's six time-of-day harmonics, `sin`/`cos(2πhb/96)` for h = 1, 2, 3 in
  feature columns 7–12, were computed at run time with `np.sin`/`np.cos`.
  - One mathematical value landed on several nearby floats: 79–89 distinct floats per column instead of the
    mathematical 49/25/17. Each libm produced a *different* set.
  - HistGradientBoosting bins a column that has fewer than 255 distinct values by those values. So a 1-ULP difference
    in 12 of the 576 harmonic values changed the bins and all 150 trees, and moved the GBM forecast by up to 3.43 kW.
  - That reached 97 of 210 pairs' dispatch decisions.

Stage 5K recommended three things (its §10):
- **Option D, as a separately approved change:** make the harmonics exact per mathematical value;
- **Option B, for development and CI:** a pinned canonical Linux environment;
- **Option C:** keep the reference-Mac benchmark as the immutable historical baseline.

Stage 5L implements B and D and keeps C.

## 3. The canonical representation (checkpoint A, `d52303b`)

`src/urjasetu/lab/time_features.py` versions the six harmonic columns explicitly:

| Version | How the 96 × 6 table is made | Distinct values per column | Same bits on every platform? |
|---|---|---|---|
| `tod-harmonics-libm-v1` (historical; the default) | `np.sin`/`np.cos` of `2*pi*h*b/96` at run time, the pre-5L expression verbatim | 87/85/79/87/81/81 on the reference Mac; other sets elsewhere (§5.1) | No (libm-dependent) |
| `tod-harmonics-canonical-v2` | 25 binary64 constants `sin(kπ/48)`, k = 0..24, written as hexadecimal literals, each correctly rounded; every other entry by exact symmetry (indexing and negation only) | 49/25/17/49/25/17, the mathematical counts | Yes: SHA-256 `fd59beebd1943a21c13b8006d1b11d34d3f1073465e7af247894b37d1341cb3b`, verified on import |

- **No run-time `sin`/`cos`** in v2. The quarter-wave constants were derived by two independent high-precision
  methods, which agree to 3.5e-78 before rounding. The tests re-derive them independently.
- **Exact properties.** Periodicity, odd/even symmetry and `cos(x) = sin(x + π/2)` hold bit for bit, because each
  mathematical value has exactly one float. `sin² + cos² = 1` holds only to rounding.
- **Documented as approximations.** Apart from 0, ±1/2 and ±1, the values are correctly rounded binary64
  approximations of irrational numbers, not exact representations.
- **Clear errors.** A block index outside 0..95, a non-integer index or an unknown version raises a `ValueError` that
  names it.
- **Selection and identity.**
  - The version is chosen by `forecast.harmonic_features` (a preset field; CLI `--harmonic-features` on
    `run`/`benchmark`/`suite`).
  - The default, v1, is omitted from serialised configurations, so every pre-5L configuration and `config_hash` is
    unchanged. A v2 configuration serialises the field, so it has its own `config_hash` and `run_id`.
  - Benchmarks record `benchmark_version` (`benchmark-v1-libm-harmonics` or `benchmark-v2-canonical-harmonics`), the
    feature version and its table SHA-256. Bundles record the version and its SHA-256 in `meta.versions`.
- **Model input.** The model input dtype is float64, so the table enters the model without conversion.
- **Nothing else changed:** not the other 12 feature columns, the models, the selection rule, the random-number
  generation, FMA behaviour, reserves or thresholds.

## 4. Feature, fingerprint and history verification

- **Feature tests.** `tests/lab/test_stage5l_time_features.py`, 29 tests, check:
  - the bit patterns against an independent derivation and a committed fixture;
  - symmetry, periodicity and distinct-value counts;
  - the invalid-index errors;
  - that v1 equals the historical expression bit for bit, and that a v1 configuration serialises as before;
  - that the forecast's real feature matrix carries exactly the table;
  - GBM binning (49/25/17 bins for v2);
  - frozen-forecast replay.

  Expected values are the same on every platform, except for one test that compares with the reference Mac's own
  Stage 5K libm kernels. That test is skipped elsewhere.
- **Fingerprints.** `time_features.py` is a physics module, so the physics fingerprint changed once, at checkpoint A
  (now `f4051e2f…`). New runs therefore have new `run_id`s even with v1, because a new physics module is a code change
  and is recorded as one.
  - The v1 `config_hash` and every result value are unchanged.
  - v1 bundles of three pairs were compared with `ff58fce`. Every section other than `meta` is byte-identical, and so
    is the `config_hash`. `meta` carries the new `run_id` and fingerprints and gains the two new `meta.versions` keys.
  - `BUNDLE_SCHEMA` was not bumped (§10, limitation 6).
  - `canonical_env.py` (checkpoint B) is a harness module: it is recorded, but not in `run_id`.
- **History preserved.** The Stage 5K tracer was run with v1 through the Stage 5L code on the reference Mac, against
  the archived Stage 5K reference trace:
  - all 210 pairs identical in the World, the forecast used, both runs and every published and unrounded row;
  - all 30 forecasts identical in every feature, target, P50, selected model, GBM tree and ridge coefficient.

  The archive is `evidence/stage4-ws01-ws02/stage5l-mac-reference/…/external__20261210T123052Z-e8404074__comparison.json`.
- **The same holds in the canonical image.** v1 run there (slots d and e) equals the archived Stage 5J Linux benchmark
  in every row, statistic and verdict, with identical content SHA-256. So adding a single thread and the container to
  Stage 5K's "AVX2 emulation" changes nothing.

## 5. Cross-platform results

GitHub run 48548599283 (`stage5l-cross-platform-features`, commit `5d13871`; `src/` and `scripts/` are the same at
`a329ab6`) and run 48550246147 (`stage5l-canonical-benchmark`, `a329ab6`); every job succeeded.
- **Reference.** The reference Mac's v2 trace of all 210 pairs, archived in `stage5l-mac-reference`.
- **Coverage.** Linux jobs and the canonical image ran all 210 pairs. macOS runners ran subset-a: 30 pairs covering
  all 30 forecasts, declared in Stage 5K before any result.

### 5.1 The feature tables (Tier 2: exact canonical features)

| Platform | CPU | libc | v2 table | v1 table vs the reference Mac |
|---|---|---|---|---|
| reference Mac, macOS 27.0.1 | Apple M5 | Apple | `fd59beeb…`, 49/25/17 | (the reference) |
| macOS arm64 runner, macOS 15.8.2 | Apple M1 (virtual) | Apple | identical | identical |
| macOS x86_64 runner, macOS 15 | Intel Core i7-8700B | Apple | identical | 76 values differ by 1 ULP (89/86/82/88/84/82 distinct) |
| Linux x86_64 runner | Intel Xeon Platinum 8573C | glibc 2.43 | identical | 12 values differ by 1 ULP |
| Linux arm64 runner | Arm Neoverse-N2 | glibc 2.39 | identical | 12 values differ by 1 ULP |

On every platform:
- the v2 table is identical in bits, SHA-256, dtype and shape;
- it is identical in three fresh interpreter processes;
- it is exactly what the forecast's real feature matrix carries.

The workflow fails if the v2 table differs anywhere by one bit; a test proves that. The final job compared all five
fixtures: PASS.

### 5.2 Frozen forecasts (Tier 2: identical decisions given identical forecasts)

The reference Mac's exact v2 season forecasts were replayed through each platform's engine:

| Platform | Pairs | Decision records identical | Rows identical | Rows identical except unrounded validation residuals |
|---|---|---|---|---|
| canonical image (AMD EPYC 9V45) | 210 | **210** | 170 | **210** |
| Linux x86_64 native | 210 | **210** | 134 | **210** |
| Linux arm64 native | 210 | **210** | 170 | **210** |
| macOS arm64 (15.8.2) | 30 | **30** | 30 | 30 |
| macOS x86_64 | 30 | **30** | 22 | 30 |

The engine is decision-equivalent on every platform when it receives the same forecast, as Stage 5K found for v1.

### 5.3 Native runs (Tier 3: residual differences reported)

Each platform ran its own v2 forecast and was compared stage by stage with the reference Mac's native v2 trace:

| Platform | World identical | Forecast feature columns differing | GBM-selected P50 identical | Max P50 difference: GBM / other models | Decision records identical | Rows identical except unrounded residuals |
|---|---|---|---|---|---|---|
| **canonical image** (AMD EPYC 7763) | 0/210 | 0–2, in all 30 | **16/16**, bit for bit | 0 / 1.2e-10 kW | **210/210** | **210/210** |
| Linux x86_64 native (Xeon 8573C, AVX-512) | 0/210 | 0–2, in all 30 | 7/16 | 2.3e-11 / 1.2e-10 kW | **210/210** | **210/210** |
| Linux arm64 native (Neoverse-N2) | 0/210 | 0–2, in all 30 | 0/16 | 0.145 / 1.2e-10 kW | **210/210** | **210/210** |
| macOS arm64 runner (M1, macOS 15.8.2) | 0/30 | 0–2, in all 30 | 0/16 | 0.145 / 1.2e-10 kW | 26/30 | 26/30 |
| macOS x86_64 runner (i7-8700B) | 0/30 | 0–2, in all 30 | 8/16 | 0.220 / 1.2e-10 kW | 28/30 | 29/30 |
| *Stage 5K, v1, Linux x86_64 native (for comparison)* | | *0–5 and 7–12* | | *3.43 / 1.2e-10 kW* | *113/210* | *76/210* |

The macOS runners ran subset-a (30 pairs), which still covers all 30 forecasts, so 16 of them are GBM-selected there
too.

**What v2 removed.** The amplifier is gone. With identical harmonic columns, every platform keeps the same selected
model in all 30 forecasts.
- In the canonical environment, the GBM forecasts are **bit-identical** to the reference Mac's in all 16
  GBM-selected forecasts. Their trees differ from the Mac's only in split thresholds, at ULP level, in 0–37 of 150
  trees.
- Every Linux pair takes the reference Mac's decisions.

**What remains (reported, not hidden).**
- **The World still differs.** In the canonical image and on Linux, the differing fields are:
  - the population draws: `pop.soh`, `pop.scale`, `pop.backed_share`, `pop.critical_kw`;
  - the weather: `temp`, `temp_fc`;
  - the underlying load: `dt_underlying_kw`;
  - quantities derived from these: the season totals, the backed-profile estimate, `z_soc`.

  On the macOS arm64 runner only `dt_underlying_kw` differs, although its wheel binaries are bit-identical to the
  reference Mac's: its Apple libm is a different version. These are Stage 5K's D1–D3, unchanged by Stage 5L and
  documented there.
- **The load-lag columns carry those differences.** Forecast columns 0–2 are the load 2 days earlier, 7 days earlier
  and the 4-week same-block mean. They differ at ULP level in every forecast on every platform. The temperature
  columns 3–5, the harmonics and the other columns are identical.

  Columns 0–2 are continuous, so HistGradientBoosting bins them by quantile, and ULP shifts in the load shift their
  bin thresholds by ULPs.
  - In the canonical image this changed no GBM prediction at all.
  - On native Linux x86_64 it moved GBM forecasts by at most 2.3e-11 kW.
  - On the arm64 and macOS runners it moved some GBM forecasts by more than 1e-6 kW:
    - Linux arm64: one problem (seed 20261122 of the common configuration), up to 0.145 kW;
    - macOS arm64: two (seeds 20261122 and 20261124), up to 0.145 and 0.110 kW;
    - macOS x86_64: one (seed 20261122), up to 0.220 kW.

    Every other forecast on those runners moved by less than 1e-6 kW.
- **Consequences.**
  - On the Linux arm64 runner those forecast changes crossed no decision threshold.
  - On the macOS arm64 runner they changed decisions in 4 of 30 pairs: `normal` and `asset_protection_policy`, seeds
    20261122 and 20261124.
  - On macOS x86_64 they changed decisions in 2 of 30: the same two presets, seed 20261122.
- **macOS is not one numerical environment.** The macOS arm64 runner (Darwin 24.6) and the reference Mac (Darwin 27)
  use the same wheel binaries, bit for bit, yet produce different Worlds.

### 5.4 The Stage 5K counterfactual, repeated

| Setting | Stage 5K, v1: pairs whose decisions differ from the reference Mac | Stage 5L, v2 |
|---|---|---|
| Native Linux x86_64 | 97 / 210 | **0 / 210** |
| Canonical (AVX2 emulation; now the image) | 97 / 210 (= the Stage 5J Linux benchmark) | **0 / 210** |
| Native Linux arm64 | 97 / 210 (rows equal to Linux x86_64 AVX2) | **0 / 210** |
| Harmonic values injected from the Mac (5K) / canonical table (5L) | 0 / 210 | 0 / 210 (that *is* v2) |
| Frozen forecasts replayed | 0 / 210 | 0 / 210 |

The Stage 5K injection experiment predicted that exact harmonics would make Linux decision-identical with the Mac.
With the real v2 table that prediction holds on the full benchmark: in the canonical image, on native Linux x86_64 and
on native Linux arm64. It does not extend to every macOS runner (§5.3).

## 6. Forecast sensitivity and model-selection robustness

`scripts/stage5l_ab.py ab --pairs all --bootstrap 2000` runs both versions in **one process on one World per pair**,
so the difference is the feature version alone. It ran on the reference Mac and in the canonical image.
- **Forecast problems.** The 21 presets use three forecast configurations × 10 seeds = 30 forecasts.
  - `e415a469a3` is used by 19 presets, `normal` included.
  - `d100e61ca2` belongs to `asset_protection_policy`. It poses the identical forecast problem to `e415a469a3` (same
    inputs, same outputs), so it is counted once.
  - `ee42f43d28` belongs to `stress_forecast_error`.

  That gives **20 distinct forecast problems**. Rates below are over those 20, so a duplicate is never counted twice.
- **Selection metric.** Evening (16:00–22:00) MAE in kW. The production rule is unchanged: lowest validation MAE.
- **Bootstrap.** A day-block bootstrap of the validation days (seed 20261210, 2,000 resamples).

### 6.1 What v2 does to the forecast (reference Mac; the canonical A/B agrees)

| Quantity | Result |
|---|---|
| Selected model, v1 → v2 | unchanged in **30/30** configurations (Mac and canonical). Over the 20 distinct problems: GBM 9, ridge 7, same-block-mean 4 |
| Validation ranking of the other models | reordered in 2 configurations (Mac) / 3 (canonical); the winner never changed |
| GBM harmonic bins | 87/85/79/87/81/81 (Mac v1), 87/84/79/89/82/82 (Linux v1) → **49/25/17/49/25/17** (v2) |
| GBM trees structurally equal, v1 vs v2 | 2.6% on average (0–6%) over 46 fits: a different model, as intended |
| GBM validation evening MAE, v2 − v1 (20 problems) | mean −0.005 kW, median −0.002, range −0.163 to +0.052 (canonical: mean −0.016, range −0.083 to +0.075) |
| GBM test evening MAE, v2 − v1 (20 problems) | mean −0.009 kW, median +0.003, range −0.092 to +0.081 (canonical: mean −0.014, range −0.160 to +0.065) |
| Ridge | evening MAE differs by at most 1.4e-14 kW (the harmonic columns' last bits); persistence, seasonal and same-block-mean identical |
| P50 forecast, v1 vs v2 | identical in 5/30 configurations (those selecting same-block-mean); max absolute difference up to 4.81 kW, mean absolute difference per forecast up to 0.44 kW |
| Residual quantiles (decision inputs) | q10 change mean −0.013 kW (−0.155 to +0.113), q90 change mean −0.006 kW (−0.189 to +0.175) |

**Reading.** v2 does not make the forecast better or worse in any way these data can detect. The accuracy changes
are hundredths of a kW, with both signs, against GBM errors near 2.2 kW. But it is a **different model**. Its P50
moves by up to several kW in individual blocks, and those moves cross dispatch thresholds (§7). This is why v2 is a
new benchmark version and not a silent fix.

### 6.2 How robust is the choice of model? (unchanged algorithm, measured)

Per distinct problem on the reference Mac: the validation winner-to-runner-up margin, its bootstrap 95% interval and
the probability that the winner is best. The canonical A/B gives the same v2 values to the table's precision, and the
same selections, test winners and C1 choices.

| Seed | Configuration | Selected (v1 = v2) | Margin kW v1 / v2 [v2 95% CI] | P(winner best) v1 / v2 | Test-best v1 / v2 |
|---|---|---|---|---|---|
| 20261121 | common | gbm | 0.505 / 0.507 [0.26, 0.76] | 0.92 / 0.94 | gbm / gbm |
| 20261122 | common | gbm | 1.390 / 1.338 [0.47, 2.24] | 1.00 / 1.00 | gbm / gbm |
| 20261123 | common | ridge | 0.093 / 0.068 [−0.47, 0.63] | 0.61 / 0.58 | gbm / gbm |
| 20261124 | common | gbm | 0.248 / 0.214 [−0.25, 0.84] | 0.79 / 0.73 | gbm / gbm |
| 20261125 | common | gbm | 1.421 / 1.423 [0.17, 2.79] | 0.97 / 0.97 | gbm / gbm |
| 20261126 | common | gbm | 0.048 / 0.096 [−0.31, 0.48] | 0.62 / 0.70 | gbm / gbm |
| 20261127 | common | gbm | 0.187 / 0.138 [−0.38, 0.76] | 0.66 / 0.59 | gbm / gbm |
| 20261128 | common | ridge | 0.083 / 0.099 [−0.30, 0.53] | 0.54 / 0.56 | ridge / **gbm** |
| 20261129 | common | gbm | 0.755 / 0.792 [0.39, 1.31] | 0.96 / 0.97 | gbm / gbm |
| 20261130 | common | same_block_mean_4w | 0.050 / 0.050 [−0.44, 0.59] | 0.47 / 0.41 | gbm / gbm |
| 20261121 | stress_forecast_error | ridge | 0.003 / 0.003 [−0.32, 0.35] | 0.23 / 0.26 | gbm / gbm |
| 20261122 | stress_forecast_error | gbm | 0.402 / 0.350 [−0.22, 0.97] | 0.89 / 0.84 | ridge / ridge |
| 20261123 | stress_forecast_error | ridge | 0.305 / 0.293 [−0.29, 0.82] | 0.83 / 0.81 | ridge / ridge |
| 20261124 | stress_forecast_error | same_block_mean_4w | 0.062 / 0.062 [−0.62, 0.55] | 0.57 / 0.57 | ridge / ridge |
| 20261125 | stress_forecast_error | ridge | 0.407 / 0.319 [−0.43, 1.13] | 0.63 / 0.57 | ridge / ridge |
| 20261126 | stress_forecast_error | same_block_mean_4w | 0.234 / 0.244 [−0.25, 0.86] | 0.76 / 0.77 | ridge / ridge |
| 20261127 | stress_forecast_error | gbm | 0.035 / 0.040 [−0.20, 0.30] | 0.43 / 0.45 | ridge / ridge |
| 20261128 | stress_forecast_error | ridge | 0.162 / 0.162 [−0.48, 0.99] | 0.58 / 0.58 | ridge / ridge |
| 20261129 | stress_forecast_error | ridge | 0.177 / 0.177 [−0.79, 1.49] | 0.49 / 0.51 | ridge / ridge |
| 20261130 | stress_forecast_error | same_block_mean_4w | 0.038 / 0.038 [−0.45, 0.57] | 0.55 / 0.56 | ridge / ridge |

("common" = `e415a469a3`, used by 19 presets, and `d100e61ca2`, used by `asset_protection_policy`, which is the
identical problem.)

- **Margins too small to justify the choice.**
  - In 14 of 20 problems the winner is best in fewer than 80% of resamples. That holds under either version.
  - In 16 of 20 the margin's 95% interval includes zero.
  - The smallest margin is 0.003 kW: ridge over GBM, for seed 20261121 of `stress_forecast_error`.
  - The median relative margin is 5.8% (v2).
- **Out of sample.** The selected model is not the test-period best in 9 of 20 problems (v2) or 8 (v1). The
  production rule's mean test regret, against the test-best model, is 0.45 kW (median 0; at most 3.78 kW).
- **Frequency.** The same selections under both versions in all 20 problems: GBM 9, ridge 7, same-block-mean 4.

**Candidate policy, evaluated separately (not adopted).** C1 is the one-standard-error parsimony rule: choose the
simplest model whose validation MAE is within one bootstrap standard error of the best, in the order persistence,
seasonal, same-block-mean, ridge, GBM.
- It differs from production in 14 of 20 problems.
- In those 14 it is better on test in 1 and worse in 13.
- Its mean test regret against production is +1.55 kW (at most 5.23 kW).

C1 is **not recommended**: what it buys in parsimony costs real accuracy here. The selection rule was not changed in
this mission. A more robust selection rule is a separate proposal (§12).

## 7. Decision A/B (v1 vs v2, one World per pair)

| Quantity, 210 pairs | Reference Mac v1 → v2 | Canonical image v1 → v2 |
|---|---|---|
| Baseline (no-programme) runs | identical in 210/210 | identical in 210/210 |
| Pairs with identical UrjaSetu decision records | 70 | 90 |
| Per-home eligibility/selection decisions changed | 18,873 | 3,014 |
| Event days flipped / dispatch windows changed | 80 / 238 | 3 / 183 |
| Slot-timing changes | 14,218 | 14,184 |
| Selected household-days (v1 / v2 / common) | 61,945 / 60,082 / 58,244 | 60,222 / 60,082 / 59,059 |
| Transformer trips (engine) | 1,245 → 1,241 | 1,249 → 1,241 |
| Acted events | 32,426 → 31,181 | 31,198 → 31,181 |
| S01 reserve breaches | 98 → 78 | 78 → 78 |
| S02 event-end violations | 388 → 364 | 355 → 364 |
| Events violating at both checkpoints | 22 → 19 | 19 → 19 |
| Distinct violating events | 464 → 423 | 414 → 423 |
| Outage-shortened events | 3,147 → 3,148 | 3,208 → 3,148 |
| Paired checkpoint classes (programme-associated / shared / improved / mixed) | 460 / 4 / 1 / 366 → 419 / 4 / 1 / 345 | 411 / 3 / 1 / 336 → 419 / 4 / 1 / 345 |
| Avoided critical-interruption household-hours | 7,670.25 → 7,879.50 | 7,560.75 → 7,879.50 |
| Avoided unserved energy | 15,517 → 16,021 kWh | 15,102 → 16,021 kWh |
| Delivered energy | 11,785 → 11,285 kWh | 11,237 → 11,285 kWh |
| Avoided transformer trips | 170 → 174 | 166 → 174 |
| Event-caused unserved energy | 24.44 → 21.57 kWh | 22.04 → 21.57 kWh |
| Rows with a different verdict | 4: `frequent_shortfall`, `high_renewable`, `pessimistic` (NET HARM → NO MATERIAL CHANGE), `low_participation` (NO MATERIAL CHANGE → NET HARM); one seed each | 3: `frequent_shortfall`, `low_participation`, `weak_transformers`; one seed each |

- **Both v2 columns are the same.** The v2 figures are identical on the Mac and in the canonical image.
- **The v1 columns reproduce history.** The Mac's are the historical published figures; the canonical image's are
  Stage 5K's Linux figures.
- **The v1 → v2 difference is not a controller change.** No threshold, policy or physics changed. Changing the
  forecast's model inputs changes the forecast, and Stage 5K showed that ~0.1 kW forecast changes cross thousands of
  hard thresholds (trigger loading, eligibility, reserve). Seed-to-seed variation exercises exactly that
  sensitivity. So the v1 → v2 movement is evidence of that sensitivity, not of a better or worse controller.
- **Report distributions.** Single-seed figures move with the implementation version as they did with the platform.
  The project already reports distributions over seeds.

## 8. The canonical Linux/amd64 environment (checkpoint B, pinned at C)

**Profile `urjasetu-canonical-linux-amd64-1`** (`src/urjasetu/lab/canonical_env.py`,
`docker/canonical-benchmark.Dockerfile`, `docker/canonical-requirements.txt`). It starts from Stage 5K's validated
"AVX2 emulation".

| Property | Pinned value | How it is enforced |
|---|---|---|
| Image | `docker.io/library/python:3.12-slim@sha256:4a68d316…` (linux/amd64 manifest; index `sha256:5b5fe805…`): Debian trixie, glibc 2.41, CPython 3.12.16 | `FROM` by digest; the CI job pulls by digest; libc and Python version checked in the process |
| Packages | the lab's runtime closure, 11 wheels at the `constraints.txt` versions, each pinned by PyPI SHA-256 | `pip --require-hashes --only-binary=:all: --no-deps`, then `pip check`; versions checked in the process; a test proves the set is closed under its declared dependencies |
| Compiled numerical code | SHA-256 over every numpy/scipy/scikit-learn extension module and vendored OpenBLAS/gfortran/OpenMP library: `7dae6d47…` | measured in the process and pinned at checkpoint C |
| numpy dispatch | `NPY_DISABLE_CPU_FEATURES="X86_V4 AVX512_ICL AVX512_SPR"`, so exactly `X86_V3` (AVX2/FMA) kernels in use | the dispatch in use is checked, not the variable alone |
| CPU | x86-64-v3 instructions (avx, avx2, fma, f16c, bmi1, bmi2, abm, movbe) | flags checked; the CPU model is recorded, not pinned |
| BLAS | `OPENBLAS_CORETYPE=Haswell`, one OpenBLAS thread | the kernel and thread count each OpenBLAS reports are checked |
| OpenMP and others | `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `PYTHONHASHSEED=0` | the OpenMP pool size and scikit-learn's effective thread count are checked |

- **An image label alone is not the pin.** `profile_status` re-derives the profile from the manifest every
  benchmark records (`provenance.numerical_environment`) and names every mismatch. The compatibility report and the
  Tier-1 checker re-derive it too; neither trusts the run's own claim.
- **The image digest in the manifest is declared, not measured.** The image's own environment states it. What is
  measured is libc, Python, the packages, the compiled-code hash, the dispatch, the CPU flags and the thread pools.
- **The compiled-code hash pins the wheels, not the image.** The bare runner's pip-installed wheels have the same hash.

**Validation, GitHub run 48550246147:**

| Run | CPU | Features | Profile | Content SHA-256 |
|---|---|---|---|---|
| canonical a | AMD EPYC 7763 (Zen 3, AVX2 only) | v2 | canonical | `45d6443d…` |
| canonical b | AMD EPYC 7763 | v2 | canonical | `45d6443d…` |
| canonical c | AMD EPYC 9V45 (Zen 5, AVX-512) | v2 | canonical | `45d6443d…` |
| canonical d | AMD EPYC 9V45 | v1 | canonical | `5ca3d004…` = archived Stage 5J Linux benchmark |
| canonical e | AMD EPYC 7763 | v1 | canonical | `5ca3d004…` |
| canonical A/B | Intel Xeon 6975P-C | v1 and v2 | canonical | totals equal canonical d/e and a/b/c |
| bare runner | AMD EPYC 9V74 | — | **not canonical**: libc 2.43, image, 6 variables, dispatch `X86_V3+X86_V4+AVX512_ICL`, OpenBLAS `SkylakeX` with 2 threads, OpenMP 2 threads | — |
| bare runner with the profile's variables | AMD EPYC 9V74 | — | **not canonical**: libc 2.43, image | — |
| container with `OMP_NUM_THREADS=4` | AMD EPYC 7763 | — | **not canonical**: OpenMP threads (pool and effective) | — |

- **Same content on every run.** Every canonical run of one version gave identical content: every row, unrounded
  residuals included, every statistic, verdict and uncertainty block.
- **Same execution profile.** All six canonical processes (the five benchmarks and the A/B) share one
  execution-profile hash (`138031e0…`), which includes the compiled-code hash.
- **Report.** The machine-readable platform compatibility report (`platform_compatibility.json`, status PASS)
  records:
  - each run's re-derived status and CPU model;
  - the row classification of each run against the Stage 5J Linux and historical Mac references;
  - the incompatible manifests.
- **v2 evidence job.** Slot a also ran:
  - the measurement derivation (PASS);
  - the paired summary (PASS on all eight checks). Its records reproduce every pc_* key and every observed S01/S02
    count of every row, and the seed-clustered rates and intervals. The benchmark and the derivation used the same
    feature version. The v1 historical figures were reported, not compared;
  - the cross-version legacy report (REPORT-ONLY by design).
- **v1 slots.** Slots d and e ran the legacy regression: structure passes, values are REPORT-ONLY off the reference
  Mac, as designed.

**Validation tiers, as implemented.**
- **Tier 1, canonical.**
  - The canonical v2 benchmark is archived; content `45d6443d…`; file SHA-256 `d4a26d74…`. It is the default
    reference of `scripts/check_canonical_regression.py`.
  - That checker is STRICT with zero tolerance on everything except `provenance` and `note`, but only when the
    candidate's re-derived profile is canonical.
  - Elsewhere it is REPORT-ONLY, or fails with `--require-canonical`. Another version or design is refused.
  - From checkpoint C the canonical workflow runs it on every v2 run with `--require-canonical`.
- **Tier 2, cross-platform.** Exact v2 feature bits (the fixture comparison), structural compatibility (the legacy
  checker's structure tier, the profile manifest) and identical decisions given frozen forecasts (§5.2).
- **Tier 3, native.** Native results on any platform are compared and every residual difference is reported (§5.3, §9).
  They are never presented as canonical.
- **The historical reference.** The reference-Mac benchmark-v1 stays its own reference with its own checker
  (`check_legacy_regression.py`). That checker refuses a v2 candidate unless asked for a cross-version, report-only
  comparison.

## 9. Historical-to-new relationships (the four benchmark cells)

Each cell is a full benchmark of 210 rows. Totals are row sums; verdicts are row counts (benefit / no material
change / harm).

| | Reference Mac (macOS arm64, native) | Canonical (Linux/amd64 image) |
|---|---|---|
| **v1** (historical features) | **the published benchmark** (`docs/results/benchmark.json`; Stage 5J archive). Verdicts 85/92/33. Avoided critical-interruption household-hours 7,670.25; delivered 11,785 kWh; reserve breaches 98; home events called 61,905 | = the Stage 5J Linux benchmark (identical content). Verdicts 85/95/30. 7,560.75; 11,237 kWh; 78; 60,190 |
| **v2** (canonical features) | Verdicts 85/94/31. 7,879.50; 11,285 kWh; 78; 60,058 (non-canonical, Tier 3) | **the new canonical reference** (archived, Tier 1). Verdicts 85/94/31. 7,879.50; 11,285 kWh; 78; 60,058 |

How the cells relate (rows that differ out of 210; "published" means a non-`m_` row key):

| Comparison | Rows differing | Rows differing only in unrounded validation residuals | Rows with a different verdict | What it measures |
|---|---|---|---|---|
| Mac v1 → canonical v1 | 150 | 16 | 5 (4 presets' counts) | the platform, under v1 (= Stage 5K's finding) |
| Mac v1 → Mac v2 | 134 | 0 | 4 | the feature version, on the Mac |
| canonical v1 → canonical v2 | 117 | 0 | 3 | the feature version, canonical |
| **Mac v2 → canonical v2** | **40** | **40** (max 7.1e-15 kWh) | **0** | the platform, under v2: no published value, statistic or verdict differs |
| Mac v1 (historical) → canonical v2 (new) | 150 | 16 | 4 | the whole change from the historical to the new benchmark |

The historical benchmark and the new canonical benchmark are **different implementation versions**. Their differences
are reported here, not reconciled away. The 4 moved verdicts are `frequent_shortfall` (7/2/1 → 7/3/0),
`high_renewable` (3/5/2 → 3/6/1), `pessimistic` (3/4/3 → 3/5/2) and `low_participation` (1/8/1 → 1/7/2). The other 17
presets have the same verdict counts. The direction and structure of the published results are unchanged:
- the same 85 NET BENEFIT rows in total;
- net harm concentrated in the same presets;
- every figure still SIMULATED.

## 10. Limitations

1. **Bitwise cross-platform parity is not achieved, and was not the aim.** The World differs between platforms at ULP
   level (Stage 5K D1–D3, unchanged). On arm64 runners and on macOS x86_64 those differences still move GBM forecasts
   through the continuous columns' quantile bins, and change a few decisions on the macOS runners. Only the canonical
   environment is exactly repeatable.
2. **macOS is not one environment.** The macOS 15.8.2 arm64 runner differs from the reference Mac (macOS 27.0.1) in
   the World, with the same wheels. `provenance.REFERENCE_PLATFORM`, which decides where the legacy checker is
   STRICT, pins the OS family, architecture and package versions, but not the macOS version. A macOS 15 arm64
   machine would therefore be treated as the reference platform. This was not tested with v1; a proposal follows in
   §12.
3. **The canonical image's libm is pinned through the image digest, not hashed in the manifest.** The manifest
   records the glibc version, and the digest is declared by the image's own environment. The compiled-code hash covers
   the wheels only.
4. **Three x86_64 CPU models.** The canonical profile was exercised on AMD EPYC 7763, AMD EPYC 9V45 and Intel Xeon
   6975P-C (the A/B), all on GitHub-hosted runners. Other x86-64-v3 CPUs are expected to match, because they use the
   same pinned kernels, but that was not shown.
5. **Selection evidence covers 20 distinct forecast problems** from three configurations on ten burned seeds. The
   bootstrap resamples validation days within each problem. It does not cover other seeds, presets or durations.
6. **`BUNDLE_SCHEMA` was not bumped.** Bundles written from checkpoint A on carry `meta.versions.forecast_harmonic_features`
   and its SHA-256. A bundle without them predates Stage 5L and is v1. The study-report layout (INV-14) is unchanged.
7. **Run records.**
   - Checkpoint A's `linux-evidence` run (48544585915) was cancelled, superseded by checkpoint B's run (48548599138,
     success).
   - Checkpoint B's first canonical run (48548599307) failed at the image build: `pip check` showed joblib 1.6 needs
     cloudpickle, fixed in `1d60c25`.
   - The second (48549494786) built the image but failed an informational `docker image inspect` of the base and was
     cancelled; the fix is `a329ab6`.
   - Run 48550246147 is the evidence. None of these failures was in published code.
8. **The reference-Mac A/B's `fingerprint.git_head` reads `a329ab6`.** The run started at `5d13871` and its
   fingerprint is taken at the end. `src/` and `scripts/` are identical between the two.

## 11. Deployment implications

- **No deployment architecture is decided.** The canonical profile is the benchmark and CI environment. It does not
  establish that production runs on linux/amd64; the only deployment artefact so far, the container, was tested as
  Linux aarch64 (Stage 5K).
- **If the owner chooses linux/amd64:** this profile is ready. Its results are pinned, archived and checkable.
- **If the owner chooses linux/arm64:**
  - The same feature version gives the reference Mac's decisions in all 210 pairs on the Neoverse-N2 runner, but its
    GBM forecasts differ by up to 0.145 kW.
  - An arm64 canonical profile would need its own image digest, `OPENBLAS_CORETYPE` and archived reference.
  - It must not be validated against the amd64 reference in STRICT mode.
- **Whatever is chosen, adopting v2 as the default is a separate owner decision.** It would:
  - make `benchmark-v2-canonical-harmonics` the current benchmark;
  - leave the historical Mac figures archived as v1;
  - require the published documents to cite the version.
- **No production forecast is affected by this branch.** v1 remains the default everywhere.

## 12. Next phase and separate proposals (not done here)

1. **Owner decisions:** adopt v2 as the default; choose and record the deployment architecture. Re-baseline published
   figures only after both.
2. **Proposal: pin the macOS version in `REFERENCE_PLATFORM`.** Add the OS major version, or a libm identity, so the
   legacy checker is STRICT only on the reference Mac's OS. This touches the historical checker's platform policy, so
   it needs approval.
3. **Proposal: hash the loaded libm in the environment manifest** (`/proc/self/maps` on Linux) and pin it alongside the
   compiled-code hash.
4. **Forecasting proposals**, each to be evaluated on new, unburned seeds with a pre-registered protocol, not on this
   benchmark:
   - a selection rule that accounts for margin uncertainty, such as an ensemble or a margin threshold with a stated
     default;
   - reducing the GBM's sensitivity to ULP shifts in continuous columns, for example by fixing bin edges from a
     reference sample. That would change the model, so it needs its own mission.
5. **WS-03 was not started.**

## 13. Reproduction commands

```bash
# features: derive the canonical table independently; write and compare a platform fixture
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5l_features.py derive --root /tmp/s5l
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5l_features.py fixture --root /tmp/s5l
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5l_features.py compare --dirs <reference fixture dir> <fixture dir> --root /tmp/s5l
# the Stage 5K tracer with a feature version (native; or --forecast-from DIR to replay frozen forecasts)
MV2=evidence/stage4-ws01-ws02/stage5l-mac-reference/20261210T123316Z-b194b29a/external__20261210T122256Z-c46bf2b4__
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5l_ab.py trace --harmonic-features tod-harmonics-canonical-v2 --pairs all --reference $MV2 --root /tmp/s5l
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_platform_trace.py compare --a $MV2 --b /tmp/s5l/stage5k_diagnostics/<UTC>-<hex> --root /tmp/s5l
# v1-vs-v2 A/B (forecast, selection robustness, decisions) and its summary
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5l_ab.py ab --pairs all --bootstrap 2000 --root /tmp/s5l
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5l_ab.py summary --dirs /tmp/s5l/stage5l_ab/<UTC>-<hex> --root /tmp/s5l
# a benchmark with a feature version (native: Tier 3)
.venv/bin/urjasetu benchmark --seeds 10 --harmonic-features tod-harmonics-canonical-v2
# the canonical environment (an x86_64 host; under emulation it is NOT canonical and says so)
docker build --platform linux/amd64 -f docker/canonical-benchmark.Dockerfile -t urjasetu-canonical:1 docker
docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" -v "$PWD:/work" urjasetu-canonical:1 \
  python scripts/stage5l_canonical_env.py manifest --require-canonical
docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" -v "$PWD:/work" urjasetu-canonical:1 \
  python -m urjasetu.lab.cli benchmark --seeds 10 --harmonic-features tod-harmonics-canonical-v2
# Tier 1: STRICT against the archived canonical reference (default --reference)
docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" -v "$PWD:/work" urjasetu-canonical:1 \
  python scripts/check_canonical_regression.py --require-canonical runs/benchmarks/<UTC>-<hex>/benchmark.json
# platform compatibility report over any benchmarks
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5l_canonical_env.py compare --benchmarks A=a.json B=b.json \
  --reference historical-mac=docs/results/benchmark.json
# GitHub: a push to feature/** touching the workflows' paths runs stage5l-cross-platform-features and
# stage5l-canonical-benchmark
```

The analysis scripts behind §5–§9 are archived with the evidence (`external__checks__*`), each with its usage line:
- `two_by_two.py`: the four benchmark cells;
- `trace_table.py`: the tracer comparisons;
- `selection_table.py`: the selection table;
- `stage_archive.py`: the staging of the archive.

## 14. Evidence archive

`evidence/stage4-ws01-ws02/stage5l-canonical-benchmark/20261210T153730Z-cb706b68/` is protected in
`protected_paths.txt`. It holds 168 files, about 25 MB, mostly JSON. It was created by `scripts/archive_evidence.py`
from a detached worktree of `a329ab6` under `/tmp`, so no home path is recorded. A scan of every file, compressed
contents included, found no host name, user name or home path.
- **The canonical v2 reference.** The benchmark, its measurement derivation, the paired summary and the environment
  manifests.
- **The other canonical runs.** Their full provenance; their benchmark content is identical to an archived file, so
  the files are omitted and listed with SHA-256.
- **Traces.** The canonical v2 trace with its forecasts and decisions, and both canonical trace comparisons.
- **Reports and A/Bs.** The platform compatibility report; the canonical and reference-Mac A/Bs with their summaries;
  the reference Mac's native v2 benchmark.
- **Cross-platform features.** Every platform's feature fixture and trace comparison.
- **Analysis scripts** with their outputs.
- **Omitted.** About 33 MB of redundant or reproducible data, each file listed with SHA-256 in `omitted_files.json`.
  `NOTES.md` explains the eight source directories whose own MANIFEST cannot verify, because the workflow uploaded
  their trace data as a separate artifact.

The reference-Mac v2 trace and fixture used as the cross-platform reference are in
`evidence/stage4-ws01-ws02/stage5l-mac-reference/20261210T123316Z-b194b29a/` (checkpoint B, protected).
