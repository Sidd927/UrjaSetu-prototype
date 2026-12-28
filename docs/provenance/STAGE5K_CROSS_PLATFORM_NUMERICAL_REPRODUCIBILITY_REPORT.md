# Stage 5K report: cross-platform numerical reproducibility (forensic diagnosis)

_Branch `feature/ws01-ws02-measurement-provenance`, based on the accepted Stage 5J closeout `4697d47`. Diagnostic
commits: `84226b3`, `3ad77ae` and this report's commit. Dated 2026-12-10. Pushed to the feature branch only, not merged.

This stage is **diagnostic only**. No production forecast, simulation, orchestration, physics, safety, threshold,
random-number, seed-list or parameter code or value was changed. No published value or evidence archive was modified.
Everything here is **SIMULATED on SYNTHETIC data**; nothing is real grid data or grid export. The results of each
platform are reported separately. They are never pooled, and platforms are not treated as independent seeds._

## 1. Executive finding

The same code, seeds and package versions give different benchmark figures on macOS arm64 and on Linux. Stage 5K
traced that difference bit by bit, and it is **not a defect in UrjaSetu's logic**:

- **The source.** Three last-bit (ULP) differences in compiled numerical libraries, each shown bit for bit (§3).
- **The amplifier.** One mechanism turns those into large forecast differences. It sits in the forecast's
  time-of-day features and HistGradientBoosting's feature binning.
- **The engine.** The simulation, dispatch and safety engine is **decision-for-decision equivalent** across
  platforms when it receives the same forecast.

| Question (brief §13) | Answer |
|---|---|
| 1. Where is the first genuine divergence? | In the synthetic **World**, before any forecast. On the Mac, `pop.soh`, `pop.backed_share` and `temp` differ from Linux by 1–4 ULP (§3.1). These differences never change a decision. The first divergence that matters is in the **forecast feature matrix**: 12 of the 576 sin/cos time-of-day harmonic values (columns 7–12) differ by 1 ULP. HistGradientBoosting turns that into different bins, every one of its 150 trees changes, and the GBM forecast moves by up to 3.43 kW (§3.2). |
| 2. What causes it; what is unproven? | **Demonstrated bit for bit:** <br>• D1: the macOS arm64 numpy wheel contracts `a + b*c` into a fused multiply-add (FMA) in `Generator.normal`/`uniform` and `np.interp`; Linux does not. <br>• D2: Apple libm and glibc differ in the last bit of `sin`/`cos`/`exp`/`log`; numpy's AVX-512 `exp`/`log` on x86-64-v4 CPUs differ again. <br>• D3: Accelerate and OpenBLAS (per CPU kernel and thread count) differ in matrix products and the ridge solve. <br>• D4: the harmonic-feature binning amplification. <br>**Not proven:** the compiler-flag reason for D1 (§12). |
| 3. How large are the continuous differences? | World arrays: at most 9 ULP (≤1e-13 kW). Harmonic features: 1 ULP. Ridge forecasts: ≤1.2e-10 kW. GBM forecasts: up to **3.43 kW**, mean 0.17–0.41 kW per forecast. For scale, the GBM's own validation evening MAE is about 2.2 kW (§6.1). |
| 4. How do they change decisions and safety metrics? | **97 of 210 pairs** change at least one dispatch decision; 134 rows differ. Every one uses a GBM-selected forecast (§7). That accounts for all of: <br>• acted events 32,426 → 31,198; <br>• S01 98 → 78; S02 388 → 355; <br>• distinct violating events 464 → 414; <br>• the 4,267 of 9,093 differing legacy values. <br>Replacing only the forecast reproduces the other platform's figures exactly. |
| 5. Is the downstream engine equivalent with identical forecasts? | **Yes, at decision level, on every pair.** Given the Mac's exact forecasts, Linux arm64 and Linux x86_64 reproduce every Mac decision record in 210/210 pairs: plans, per-home decisions with reason codes, event outcomes, reserve breaches and trips. macOS x86_64 does so in 30/30 (subset-a). The reverse replay matches too. Every published (rounded) value agrees. The only difference is an unrounded validation residual of about 1e-15 kWh (§6.3). |
| 6. Is exact numerical parity achievable, and worth it? | **Bitwise parity across operating systems and architectures: no.** It would need the same compiler contraction, libm and BLAS kernels, which in practice means the same binaries on the same CPU features. **Decision-level parity: very probably, with one small, separately approved forecast change.** Replacing the 576 harmonic feature values with the Mac's, and nothing else, makes Linux x86_64 and Linux arm64 reproduce every Mac decision record in all 210 pairs, and macOS x86_64 in 30 of 30 (§6.4). That change would alter the Mac's own published figures, so it needs its own mission and a re-baseline (§9, §10). |
| 7. Which environment should be canonical? | **For published, historical figures: the reference Mac, unchanged.** **For future development and CI: a pinned Linux container environment**, with its architecture, numpy CPU dispatch and BLAS core type and threads fixed and fingerprinted. The proposal is `linux/amd64` with numpy's AVX-512 paths disabled and the OpenBLAS `Haswell` kernel. That setting reproduces the Stage 5J Linux benchmark exactly, and it equals Linux arm64 in every row and decision. The *deployment* platform is not established: there is no deployment, and the container was only ever tested as Linux aarch64. So the owner must choose and record the architecture; it is not assumed here (§10). |
| 8. What must change in the reproducibility and validation strategy? | <br>• Keep the platform-specific baselines separate (Option C) and compare decisions, not floats, across environments. <br>• Move CI's canonical benchmark to the pinned container (Option B for development). <br>• Make test fixtures that check engine mechanics independent of forecast floats (§8). <br>• Through a separate, approved mission, remove the binning amplification (Option D) and then re-baseline (§10). |

## 2. Method and evidence

**Tool.** `scripts/stage5k_platform_trace.py` is a non-production diagnostic. It imports the production modules and
calls them unchanged, in production order: `make_world` → `forecast._run_forecast` → `simulate(baseline)` →
`simulate(urjasetu)` → `measure`. It records SHA-256 hashes, and where needed exact float64 arrays, at every stage.
- The first forecast of every configuration is checked to be bit-identical to the plain production call.
- Its modes:
  - `fingerprint`, `kernels`: deterministic probes of the RNG, distributions, libm, BLAS and LAPACK.
  - `trace`: stage-by-stage hashes, the first differing GBM tree and feature day, and decision records.
  - `trace --forecast-from DIR`: replays another trace's frozen float64 season forecasts through this engine.
  - `trace --inject-harmonics DIR`: replaces only the harmonic feature values with another platform's.
  - `trace --world-counterfactual fused,seqblas`: rebuilds the World with an exact FMA emulation and sequential sums.
  - `compare`.
- Every injection or counterfactual is a diagnostic patch inside the tool's own process. Production code never
  sees it.

`scripts/stage5k_divergence_analysis.py` adds:
- `reconcile`: the aggregate, event and legacy reconciliation;
- `replay-ops`: per-pair operational differences with one World and two forecasts;
- `sensitivity`: forecast perturbation.

**Pairs.** The burned benchmark is 21 presets × 10 seeds (20261121–20261130), 210 pairs, using 30 distinct forecast
computations. Two subsets were declared in the tool before any result was seen:
- **subset-a**: `normal`, `asset_protection_policy` and `stress_forecast_error` (one preset per forecast
  configuration) × 10 seeds = 30 pairs, covering all 30 forecasts;
- **subset-n**: `normal` × 10 seeds.

Expansion to all 210 pairs was done where a claim needed it. The seed list was not changed.

**Reference.**
- The reference-Mac fixture `evidence/stage4-ws01-ws02/stage5k-mac-reference/20261210T064151Z-377e151c` is the
  kernels and the full 210-pair trace. It is archived and protected.
- The Stage 5J Mac and Linux benchmarks and derivation records are used as archived.
- The committed tool `stage5k-trace-3` was re-run on the reference Mac. It reproduces the fixture: kernels arrays
  identical, and 210/210 pairs identical in world, forecast, runs and rows.

### 2.1 GitHub workflow runs (exact)

| Run | Workflow, commit | Job (runner CPU) | Result |
|---|---|---|---|
| 48475639471 | linux-evidence, `16ff5d1` (Stage 5J) | benchmark, regression, derivation, summary on ubuntu-latest | success (the source of the Linux figures) |
| 48490031949 | stage5k-platform-diagnostics round 1, `84226b3` | linux-x86_64-native-all (AMD EPYC 9V45) | success |
| | | linux-x86_64-replay-all (AMD EPYC 7763) | success |
| | | linux-x86_64-variants (AMD EPYC 9V74) | success |
| | | linux-arm64-light (Neoverse-N2) | success |
| | | macos-arm64-light (Apple M2 Pro, virtual) | success |
| | | macos-x86_64-light | **failure at install**: no macOS x86_64 wheel for `llvmlite 0.50.0` (needed by `numba 0.68.1`), and the source build found no LLVM (CMake error) |
| 48490031980 | ci, `84226b3` | | success |
| 48521421773 | stage5k-platform-diagnostics round 2, `3ad77ae` | linux-x86_64-counterfactual-all (AMD EPYC 9V74) | success |
| | | linux-x86_64-replay-all-r2 (Intel Xeon Platinum 8370C) | success |
| | | linux-arm64-counterfactual-all (Arm Neoverse-V3) | success |
| | | linux-arm64-replay-all (Neoverse-N2) | success |
| | | macos-x86_64-medium (Intel Core i7-8700B, macOS 15.7.9) | success (lab-only install, below) |
| 48521421837 | ci, `3ad77ae` | | success |

**The macOS x86_64 install, fixed in round 2.** `numba` is used only by the pandapower feeder twin
(`src/urjasetu/feeder_twin.py`, the real-data pipeline). The scenario lab never imports pandapower, numba or lightgbm.
So in round 2 this one job alone installs the lab's numerical stack at the same pins (`-c constraints.txt`: numpy,
scipy, scikit-learn, threadpoolctl, joblib, pydantic, PyYAML, pandas, fastapi, uvicorn). Every other job,
including `ci` and `linux-evidence`, still installs the full requirements. No dependency was removed from them.

**A round-1 design flaw, reported as found.** The round-1 "AVX-512 disabled" variant set
`NPY_DISABLE_CPU_FEATURES=AVX512F,…,AVX512_ICL` only. numpy 2.4 groups its x86 dispatch as `X86_V3`/`X86_V4`, so that
variant did not take effect: it was bit-identical to native. Round 2 disables the `X86_V4` and `AVX512_*` groups and
sets `OPENBLAS_CORETYPE=Haswell`. The flawed round-1 variant is not used as evidence for anything.

## 3. First point of divergence

The table follows the brief's stage order. It compares Linux x86_64 (EPYC 9V45) and Linux arm64 with the reference
Mac on the same (preset, seed) pairs. "Propagates" means the difference reaches the next stage.

| # | Stage | Equal? | First difference (example: seed 20261121) | dtype | Size | Kind | Propagates? |
|---|---|---|---|---|---|---|---|
| 1 | RNG bit generators and states (PCG64 / SeedSequence streams) | **yes** | none: the raw `random()`, `standard_normal`, `exponential`, integer and choice streams are bit-identical on all platforms (8,192 draws per probe) | f8 / i8 | 0 | | |
| 2 | Synthetic feeder, transformers, households (categorical attributes) | **yes** | none (segments, AC units, inverters, transformers, outages, comms) | i8 / bool | 0 | categorical | |
| 3a | Household continuous attributes | no | `pop.soh[53]`, `pop.backed_share[9]` (D1). `pop.scale`, `pop.critical_kw` (D2, `exp`: in 105/210 worlds on arm64, more often on AVX-512 x86). `z_soc` for one seed, 20261128 (see §12) | f8 | ≤2 ULP; soh 7–12/400 values, backed_share 28–29/400, scale up to 24/400 | continuous | yes, at ULP level |
| 3b | Exogenous inputs and load profiles | no | `temp[98,15]` and `temp_fc[98,15]` (D2 and D1); `dt_underlying_kw`, `backed_profile_est` | f8 | temp ≤4 ULP (≤1.4e-14 °C); `dt_underlying_kw` ≤9 ULP (≤1e-13 kW); backed profile ≤5 ULP | continuous | yes, at ULP level |
| 4 | Forecast feature matrices | no | first day 0. Columns 0–5 (loads and temperatures, from stage 3) at ULP level; **columns 7–12 (time-of-day harmonics): 12 of 576 values, 1 ULP (D2)** | f8 | 1 ULP | continuous | **yes: amplified** |
| 5 | Forecast configuration, training data, random state | configuration **yes**; data no | `HistGradientBoostingRegressor(max_iter=150, random_state=0, …)` identical; training targets differ at ULP level | f8 | ULP | | yes |
| 6 | Fitted parameters | no | ridge coefficients (D3, ≤1e-10 relative). **GBM `n_bins_non_missing` on the harmonic columns: Mac [87, 85, 79, 87, 81, 81], Linux [87, 84, 79, 89, 82, 82]**. Bin thresholds differ in 11–12 features; **tree 0 already differs in structure; all 150 trees differ** | f8 | structural | categorical (tree structure) | yes |
| 7 | Forecast predictions (p50) | no | every one of the 11,520 season values of a GBM-selected forecast | f8 | GBM up to 3.43 kW (16 forecasts); ridge ≤1.2e-10 kW (9); same-block mean ≤2.8e-14 kW (5) | continuous | yes |
| 8 | Post-processing (quantiles, model selection) | selection **yes** (30/30) | the p90 follows p50; the selected model is the same in all 30 forecasts | f8 / str | as row 7 | | yes |
| 9 | Dispatch and eligibility decisions | no | 97/210 pairs; all GBM-selected | categorical | 12,145 per-home decision changes | categorical | yes |
| 10 | Engine outputs | no | 134/210 benchmark rows | f8 | §7 | | yes |
| 11 | Safety checkpoint classification and final metrics | no | S01/S02, distinct violating events, acted events; 5 classification changes among events acted on both platforms | categorical | §7.1 | categorical | final |

### 3.1 The World: real, demonstrated, decision-irrelevant

- **D1: FMA contraction in the macOS arm64 numpy wheel.** numpy computes `normal(loc, scale)` as
  `loc + scale*z` and `uniform(low, high)` as `low + (high-low)*u`. The `kernels` probe draws 8,192 `uniform(0.28, 0.50)`
  values:
  - the Mac equals an **exact single-rounding FMA** of the same raw draws in **8,192/8,192**;
  - Linux arm64 and Linux x86_64 equal the **unfused** two-rounding result in 8,192/8,192;
  - 1,213 of the 8,192 values differ between the platforms.

  Rebuilding the Mac's World with numpy's two location/scale draws unfused reproduces the Linux `pop.soh` and
  `pop.backed_share` bit for bit on both Linux architectures. Only three synth draws have a non-zero location (`soh`,
  `backed_share`, the weather `fc_err`). Their effect on the rest of the World is the ULP propagation seen in rows 3a–3b.

  The rebuild matched on every non-reference machine: Linux x86_64 (EPYC 9V45 and EPYC 9V74), Linux arm64
  (Neoverse-N2 and Neoverse-V3) and macOS x86_64. Each equals the unfused result exactly, and the Mac equals the exact FMA.

  The same contraction occurs in **`np.interp`** (`slope*(x-x_j) + y_j`). On this Mac it equals the exact-FMA
  emulation at all 96 blocks of the weather hour shape; the unfused value differs at block 15.

  The wheels' recorded compilers are clang 15.0.0 (macOS arm64), clang 17.0.0 (macOS x86_64) and gcc 14.2.1 (Linux).
  macOS x86_64 does not fuse: its wheel's baseline instruction set has no FMA. The compiler-flag mechanism is a
  hypothesis (§12); the effect is demonstrated.
- **D2: libm.** glibc's `sin`, `cos`, `exp` and `log` are bit-identical between Linux x86_64 and Linux arm64 on all
  probes. They differ from Apple libm in the last bit, as counted on 8,192 inputs per function:

  | Function | Mac vs glibc |
  |---|---|
  | `cos` | 343 differ |
  | `sin` | 370 |
  | `exp` | 16 (±1 range) and 7 (±6 range) |
  | `log` | 5 |

  On x86 CPUs with x86-64-v4 (AVX-512), numpy dispatches its own SIMD `exp`/`log`, which differ from glibc as well
  (`exp`: 385/8,192 vs the Mac). AVX2-only CPUs (the EPYC 7763) use the glibc result.

  macOS x86_64's libm is a **third implementation**. Against the Mac's, its `cos` differs in 1,293/8,192 probes and
  its harmonics in 76/576 values; against glibc, in 1,254 probes and 78 values.

  **Weather transplant.** On the Mac, `temp` and `temp_fc` were rebuilt with only three substitutions: Linux's
  climatology `cos` and monsoon `exp` terms (from the round-2 `kernels.npz`), and unfused `np.interp`. The rebuilt
  arrays equal the candidate's dumps bit for bit, **0 of 43,200 values differing**, for seeds 20261121 and 20261122
  on each of:
  - Linux arm64 Neoverse-N2 and Neoverse-V3;
  - Linux x86_64 (Xeon 8370C and EPYC 9V74). Here the monsoon `exp` terms come from numpy's AVX-512 `exp`: 20 of
    450 differ from the Mac's, against 3 for glibc;
  - macOS x86_64, with its own libm terms; it is unfused like Linux.

  Before the transplant, 86–192 values differed.
- **D3: BLAS.** The world's one-hot aggregations (`gemm`, `gemv`) and the ridge normal equations
  (`ZᵀZ`, `Zᵀy`, `solve`) differ between Accelerate and OpenBLAS:

  | Case | Result |
  |---|---|
  | One-hot `gemm` | equals the sequential sum on the Mac, on x86 OpenBLAS and on the arm64 Neoverse-V3 (`armv8sve` kernel); differs on the Neoverse-N2 (`neoversev2` kernel, 233/384) and on macOS x86_64 Accelerate (86/384) |
  | `gemv` | differs on every Linux machine |
  | Ridge products | differ on every pair of machines, including M5 vs M2 Accelerate and the OpenBLAS SkylakeX vs Haswell kernels. Two SkylakeX machines agree |

  On Linux x86_64, `OMP_NUM_THREADS=1` changes the ridge coefficients (§5).

**World counterfactual (round 2, subset-a).** `--world-counterfactual fused,seqblas` replaces numpy's location/scale
draws with an exact-FMA emulation and recomputes `dt_underlying_kw` as a sequential sum.
- On Linux arm64 (Neoverse-V3) it changes exactly the D1 fields, `pop.soh` and `pop.backed_share` (and what is
  derived from them), in all 30 pairs. It changes no forecast: features, every tree and p50 are bit-identical to
  arm64 native in 30/30. Every decision record is identical in 30/30. (On this CPU the one-hot `gemm` is already
  sequential, so `seqblas` changes nothing.)
- Combined with the Mac's harmonics, **every published row value equals the Mac's in 30/30 pairs**, the `m_valid_*`
  residuals included; the harmonics alone give 25/30. The World still differs in its libm-dependent fields (`temp`,
  `temp_fc`, `dt_underlying_kw`, `pop.scale`, …), and those differences are decision-irrelevant.
- On Linux x86_64 (EPYC 9V74) the result is the same:
  - it changes exactly `pop.soh` and `pop.backed_share` (and what derives from them) in 30/30 pairs;
  - it changes no forecast, and every decision record equals x86 native in 30/30.
  - Combined with the Mac's harmonics, every decision record equals the Mac's in 30/30. The published rows differ
    only in the `m_valid_*` residuals (23/30 fully identical), because this CPU's AVX-512 `exp` keeps `pop.scale`,
    `temp` and what derives from them different.

**Why the World does not matter for decisions.** Frozen-forecast replay (§6.3) runs each platform's own World with the
other platform's forecast. It gives identical decisions in 210/210 pairs, so the World's ULP differences change no
plan, no event outcome and no trip on this benchmark.

### 3.2 The amplifier: harmonic time-of-day features and HistGradientBoosting binning (D4)

`forecast.py` builds six harmonic columns: `sin` and `cos` of `2π·h·b/96`, for h = 1, 2, 3 and block b. Each column has
only 49, 25 or 17 distinct *mathematical* values. In float64 the same mathematical value is computed at different
arguments, so it lands on different nearby floats: **79 to 89 distinct floats per column**, a different count on each
platform. HistGradientBoosting bins a feature by its distinct values when it has fewer than `max_bins`, so its
`n_bins_non_missing` equals these counts:

| Column | sin h=1 | sin h=2 | sin h=3 | cos h=1 | cos h=2 | cos h=3 |
|---|---|---|---|---|---|---|
| mathematical distinct values | 49 | 25 | 17 | 49 | 25 | 17 |
| reference Mac (Apple libm) | 87 | 85 | 79 | 87 | 81 | 81 |
| Linux x86_64 and arm64 (glibc) | 87 | 84 | 79 | 89 | 82 | 82 |

Twelve 1-ULP differences among 576 values change three columns' bin counts. That changes the bin edges, so the very
first tree splits differently, and boosting compounds the change over 150 trees.

**Counterfactual proof** (`--inject-harmonics`): on Linux, only the 576 harmonic values are replaced by the Mac's
bits. World, targets and BLAS stay Linux's own. Then:
- the bin counts equal the Mac's;
- GBM p50 differences fall from up to 3.43 kW to:
  - **≤1.3e-12 kW** on x86_64 (subset-a; exactly 0 for 7 of the 16 GBM forecasts);
  - **≤4.3e-14 kW** on arm64 Neoverse-V3 (all 210 pairs; exactly 0 for 14 of the 16);
  - **≤3.2e-11 kW** on arm64 Neoverse-N2 (subset-n), whose OpenBLAS `gemm` kernel makes its World differ more;
- decision-level differences from the Mac vanish:
  - round 1: 0 substantive row differences on subset-a on two x86 CPUs, and on subset-n on arm64;
  - round 2: every decision record equals the Mac's in **210/210 pairs on Linux x86_64 (EPYC 9V74) and on Linux
    arm64 (Neoverse-V3)**, and in 30/30 on macOS x86_64 (§6.4).

## 4. Environment comparison

| | Reference Mac | macOS CI | Linux x86_64 CI | Linux arm64 CI | macOS x86_64 CI |
|---|---|---|---|---|---|
| CPU | Apple M5 (Mac17,4), 10 cores | Apple M2 Pro (virtual), 5 | AMD EPYC 9V45 (Zen 5), 9V74 (Zen 4), 7763 (Zen 3); Intel Xeon Platinum 8370C; 2 vCPU | Arm Neoverse-N2 and Neoverse-V3, 2 vCPU | Intel Core i7-8700B (AVX2, no AVX-512), 4 |
| OS, kernel | macOS 27.0.1 (26A434), Darwin 27 | macOS 26.7.2 | Ubuntu 26.04, Linux 7.0.0-azure, **glibc 2.43** | Ubuntu 24.04.5, Linux 7.0.0-1020-azure, **glibc 2.39** | macOS 15.7.9 (24G830), Darwin 24.6 |
| Python | 3.12.13 (clang 21) | 3.12.10 | 3.12.16 (gcc 15.2) | 3.12.16 | 3.12.10 |
| numpy / scipy / scikit-learn | 2.4.6 / 1.18.1 / 1.7.2 | same | same | same | same |
| numpy wheel compiler | clang 15.0.0 | clang 15.0.0 | gcc 14.2.1 | gcc 14.2.1 | clang 17.0.0 |
| BLAS / LAPACK | Accelerate (numpy and scipy) | Accelerate | scipy-openblas 0.3.31, DYNAMIC_ARCH: **SkylakeX** kernel on Zen 4, Zen 5 and Ice Lake; **Haswell** on Zen 3 | scipy-openblas 0.3.31: **neoversev2** kernel on N2, **armv8sve** on V3 | Accelerate (numpy and scipy) |
| numpy SIMD | baseline NEON/ASIMD; dispatch ASIMDHP/DP/FHM | same | baseline X86_V2; dispatch X86_V3, **X86_V4** (used on Zen 4, Zen 5 and Ice Lake), AVX512_ICL, AVX512_SPR | as Mac, plus SVE | baseline X86_V2; dispatch X86_V3 (used), X86_V4, AVX512_ICL |
| OpenMP (scikit-learn) | libomp, 10 threads | libomp, 5 | libgomp, 2 | libgomp, 2 | libomp, 4 |
| libm (`sin`/`cos`/`exp`/`log`) | Apple libm, arm64 | Apple libm, arm64 (equal to the reference on all probes) | glibc 2.43; numpy's own AVX-512 `exp`/`log` on X86_V4 CPUs | glibc 2.39 (equal to glibc 2.43 on all probes) | Apple libm, x86_64: a third implementation |
| FMA in numpy's `normal`/`uniform`/`interp` | fused | fused | unfused | unfused | unfused (the x86_64 wheel's baseline has no FMA instruction) |
| Harmonic distinct floats (sin h=1..3, cos h=1..3; mathematically 49, 25, 17) | 87, 85, 79, 87, 81, 81 | same as reference | 87, 84, 79, 89, 82, 82 | 87, 84, 79, 89, 82, 82 | 89, 86, 82, 88, 84, 82 |
| Numerical env vars | `KMP_DUPLICATE_LIB_OK=True` and `KMP_INIT_AT_FORK=FALSE` everywhere, set by scikit-learn's own `__init__`; nothing else | same | same | same | same |
| Estimator configuration | identical everywhere: ridge λ, `HistGradientBoostingRegressor(max_iter=150, random_state=0)`, selection by lowest validation evening MAE | | | | |

Identical version strings did **not** mean identical compiled numerics. The wheels are different binaries: each
fingerprint records SHA-256 hashes of numpy's, scipy's and scikit-learn's compiled extensions, and none is shared
between macOS and Linux. Each of the D1–D3 causes lives in those binaries or the system libraries they call.

## 5. Within-platform and cross-environment reproducibility

| Comparison | Result |
|---|---|
| Reference Mac, three full 210-pair runs (fixture; v3 pre-commit; v3 committed tool) | **bit-identical**: World, features, every tree, p50, runs, rows |
| Reference Mac, `VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1`, subset-a | bit-identical to the fixture (30/30, ridge coefficients included); p50 identical for 1, 2, 4 and 8 threads |
| Reference Mac M5 vs macOS CI M2 Pro (macOS 26.7.2, Python 3.12.10), subset-n | World, features and all GBM trees identical. **Only the ridge coefficients differ** (Accelerate kernel); the 2 ridge-selected forecasts differ at ~1e-10 kW. Rows identical 10/10 |
| Linux x86_64, same runner, repeated (EPYC 9V74), subset-a | bit-identical 30/30 |
| Linux x86_64, `OMP_NUM_THREADS=1` vs default 2 threads, subset-a | ridge coefficients differ in all 30 forecasts (OpenBLAS threading); GBM identical; rows identical 30/30 |
| Linux x86_64 (EPYC 9V74), all 210, `OMP_NUM_THREADS=1` vs default (round 2) | ridge coefficients differ in all 30 forecasts, the 9 ridge-selected p50s by ≤9e-13 kW. World, features and all GBM trees identical. **Every row value and decision record identical 210/210** |
| Linux x86_64 across runners and CPU generations: EPYC 9V45 (Zen 5, round 1) vs EPYC 9V74 (Zen 4, round 2), native, all 210 | **bit-identical 210/210**: World, features, every tree, ridge coefficients, p50, decision records, rows and unrounded values |
| Linux x86_64 native (EPYC 9V45, and EPYC 9V74) vs the Stage 5J `linux-evidence` benchmark (CPU not recorded) | rows identical except unrounded validation residuals in 210/210 (47 differ only in those residuals) |
| **Linux arm64 (Neoverse-V3) native trace vs the Stage 5J Linux x86_64 benchmark** | **every row value identical, 210/210, unrounded residuals included**: an arm64 machine reproduces the Linux x86_64 benchmark exactly |
| Linux x86_64 (EPYC 9V74), AVX2 emulation vs native, all 210 (round 2). The emulation disables numpy's AVX-512 dispatch (`X86_V4`, `AVX512_*`) and sets `OPENBLAS_CORETYPE=Haswell` | in the probes, only numpy's `exp`/`log` and the BLAS products change. `pop.scale` changes in 210/210 worlds and `pop.critical_kw` in 147, along with `temp` and `dt_underlying_kw`. GBM p50 within 1.8e-11 kW. Rows identical except unrounded validation residuals 210/210 (163 fully); decision records identical 210/210 |
| **Linux x86_64 AVX2 emulation (EPYC 9V74) vs the Stage 5J Linux x86_64 benchmark** | **every row value identical, 210/210, unrounded residuals included** |
| **Linux x86_64 AVX2 emulation (EPYC 9V74) vs Linux arm64 (Neoverse-V3), native, all 210** | **World bit-identical 210/210; features and all trees of every GBM identical 30/30; every row value and decision record identical 210/210.** Only the ridge coefficients differ (BLAS kernel); the 9 ridge-selected p50s by ≤5.5e-11 kW. Its `exp`/`log`/`sin`/`cos` probes equal arm64's (glibc) in every value |
| Linux arm64 (Neoverse-V3) vs Linux x86_64 (EPYC 9V45), native, all 210 | **rows identical except unrounded validation residuals 210/210** (163 fully identical). Same harmonics; GBM p50 within 1.8e-11 kW (6 of 30 forecasts bit-identical) |
| Linux arm64, `OMP_NUM_THREADS=1` vs default, all 210 (Neoverse-V3) | bit-identical 210/210, ridge coefficients included |
| Linux vs reference Mac, native | 134/210 rows differ substantively (all GBM-selected); the selected model is equal in 30/30 |

So the divergence:
- is **not** present across repeated runs on one machine;
- is present between builds of the same OS: M5 vs M2 Accelerate, and SkylakeX vs Haswell OpenBLAS kernels. There
  it stays at float level, with no decision change observed;
- **is decision-relevant only between different `sin`/`cos` implementations**: Apple's arm64 libm, Apple's x86_64
  libm and glibc, through the libm–harmonics–binning chain.
- **does not come from the architecture itself.** With numpy's AVX-512 paths disabled, Linux x86_64 and Linux arm64
  build bit-identical Worlds and GBM forecasts and identical rows. numpy's AVX-512 `exp`/`log`, the OpenBLAS thread
  count and the Accelerate builds (M5 vs M2) changed at most unrounded validation residuals and ridge floats.
  macOS x86_64 has a third libm and differs from both the reference Mac (16 of 30 subset-a pairs) and Linux (15 of
  30).

## 6. Forecast and downstream sensitivity

### 6.1 Forecast-generation divergence

Of the 30 forecasts, 16 select the GBM, 9 the ridge and 5 the same-block 4-week mean. Each selection is the same on
both platforms.

| Selected model | Forecasts | Max abs p50 difference |
|---|---|---|
| GBM | 16 | 1.62–3.43 kW (mean abs 0.17–0.41 kW; 11,520/11,520 values differ) |
| Ridge | 9 | 5e-11 to 1.2e-10 kW |
| Same-block mean | 5 | 2.8e-14 kW |

Example, forecast `20261121_d100e61ca2`:
- mean absolute difference 0.249 kW; median 0.180; p95 0.697; p99 1.05; max 1.62 kW;
- median relative difference 0.37%, p95 1.6%.

The GBM's own validation evening MAE for seed 20261121 is 2.19 kW on the Mac and 2.27 kW on Linux. So the platform
moves the forecast by roughly a tenth to a fifth of its own error, and by up to 1.5 times that error at the worst
block.

**Selection margins.** The platform shifts a GBM validation MAE by up to 0.091 kW. The closest call in the benchmark
is forecast `20261127_ee42f43d28`: GBM vs the next model by 0.035 kW on the Mac and 0.032 kW on Linux. No selection
flipped in the 30 forecasts, but a flip is plausible for other seeds. A flip would change a forecast by whole
kilowatts, not fractions of one.

### 6.2 Forecast-to-decision sensitivity (diagnostic perturbation)

On the Mac, the `normal` × 10 seed pairs were rerun with the season forecast shifted uniformly by ±δ. Only the
forecast changed. Results:

| δ (kW) | Pairs with a decision change | Per-home decision changes | Acted-status changes | Event-day flips | \|Δ S02\| | \|Δ S01\| |
|---|---|---|---|---|---|---|
| ±1e-9, ±1e-6 | 0 | 0 | 0 | 0 | 0 | 0 |
| +0.001 / −0.001 | 0 / 0 | 0 / 0 | 2 / 0 | 0 | 0 | 0 |
| +0.01 / −0.01 | 1 / 1 | 4 / 1 | 23 / 0 | 0 | 0 | 0 |
| +0.1 / −0.1 | 5 / 4 | 244 / 17 | 80 / 22 | 1 / 0 | 0 | 0 |
| +0.5 / −0.5 | 7 / 5 | 1,607 / 542 | 322 / 202 | 7 / 2 | 3 / 2 | 0 |
| +1 / −1 | 8 / 5 | 3,597 / 1,114 | 855 / 477 | 16 / 4 | 5 / 3 | 0 |
| +2 / −2 | 9 / 7 | 6,532 / 2,783 | 1,397 / 896 | 29 / 11 | 8 / 7 | 1 / 1 |

The mechanism is **threshold-based and therefore discontinuous**. Platform-sized forecast differences (0.1–0.4 kW)
move per-home decisions in about half the pairs. The safety counts move only when the forecast moves by 0.5 kW or
more, and then by single events per 10 pairs. Sub-micro-kilowatt perturbations, the size left after harmonic
injection, change nothing.

Near-threshold mass on the Mac's own forecasts, all 210 pairs: **6,163 dispatch-window cells lie within 1 kW of the
trigger loading, and 534 within 0.1 kW.** Across the platforms, 1,300 window cells cross the trigger. Where they
cross, the nearer forecast is at most 0.82 kW from the trigger.

### 6.3 The downstream engine with identical forecasts

This experiment tests **engine** divergence alone. Each platform runs its own World (which differs at ULP level) with
the other platform's exact float64 season forecasts.

| Replay | Pairs | Decision records identical (UrjaSetu / baseline) | Rows identical except unrounded validation residuals |
|---|---|---|---|
| Linux arm64 engine, Mac forecasts (round 2) | 210 | **210 / 210** | 210 (171 fully identical) |
| Linux x86_64 engine (Xeon 8370C), Mac forecasts (round 2) | 210 | **210 / 210** | 210 (135 fully identical) |
| Linux x86_64 engine (EPYC 7763), Mac forecasts (round 1) | 210 | not recorded in round 1 | 210 (171 fully identical) |
| macOS x86_64 engine (Intel i7-8700B), Mac forecasts (round 2), subset-a | 30 | **30 / 30** | 30 (25 fully identical) |
| Mac engine, Linux x86_64 (EPYC 9V45) forecasts (`replay-ops`) | 210 | rows only | 210 against the Stage 5J Linux benchmark rows (171 fully identical) |
| Mac engine, Linux arm64 (Neoverse-V3) forecasts | 210 | **210 / 210** (against the arm64 run's own records) | 210 (171 fully identical) |
| macOS CI M2 engine, Mac forecasts (round 1) | 10 | | 10 fully identical |

A decision record covers:
- the plan of every day: status, window, selected (home, start, end) slots, vetoes, and every per-home decision with
  its reason codes;
- every event outcome: home, start block, end reason, end block, reserve breach;
- every trip: block, transformer.

The only differing published keys are `m_valid_*`. These are unrounded residuals of the derivation self-check,
for example `discharge_max_abs_err_kwh`, of order 1e-15 kWh. They are not decisions, and the measurement rounds them
nowhere.

**Conclusion.** With identical forecasts, the simulation and safety engine is decision-equivalent across macOS
arm64, Linux arm64 and Linux x86_64 on every benchmark pair, and on macOS x86_64 on every pair tested. All decision
divergence is forecast-generation divergence.

### 6.4 Harmonic injection on the full benchmark (round 2)

The Mac's 576 harmonic feature values are injected; World, targets and BLAS stay the candidate's own. Compared with
the reference Mac's committed-tool run (`mac3c`, decision records included):

| Candidate | Pairs | GBM forecasts bit-identical to the Mac's (of 16) | Max GBM p50 difference | Bin counts equal | Decision records identical (UrjaSetu / baseline) | Rows identical except residuals (fully) |
|---|---|---|---|---|---|---|
| Linux arm64, Neoverse-V3, all | 210 | 14 | 4.3e-14 kW | 16/16 | **210 / 210** | 210 (171) |
| Linux arm64, Neoverse-V3, plus World counterfactual, subset-a | 30 | 14 | 4.3e-14 kW | 16/16 | **30 / 30** | 30 (**30**) |
| Linux x86_64, AMD EPYC 9V74, all | 210 | 7 | 1.3e-12 kW | 16/16 | **210 / 210** | 210 (135) |
| Linux x86_64, AMD EPYC 9V74, plus World counterfactual, subset-a | 30 | 7 | 1.3e-12 kW | 16/16 | **30 / 30** | 30 (23) |
| macOS x86_64, Intel i7-8700B, subset-a | 30 | 2 | 3.1e-12 kW | 16/16 | **30 / 30** | 30 (25) |
| Round 1: Linux x86_64, EPYC 9V45 and EPYC 9V74 (identical results), subset-a | 30 | 7 | 1.3e-12 kW | 16/16 | not recorded in round 1 | 30 (19) |
| Round 1: Linux arm64, Neoverse-N2, subset-n | 10 | 0 (of 7) | 3.2e-11 kW | 7/7 | not recorded in round 1 | 10 (8) |

"Fully" means every published row value, the `m_valid_*` residuals included.

Without injection, the same comparisons give 70/210 identical UrjaSetu decision records on Linux arm64 and on Linux
x86_64, and 14/30 on macOS x86_64.

**The harmonic features alone account for every decision difference** between these platforms and the Mac: on the
full benchmark for both Linux architectures, and on subset-a for macOS x86_64. Even macOS x86_64, which has a third
libm and a third BLAS, agrees with the Mac on every decision once only its harmonics are replaced.

## 7. Operational impact

### 7.1 Reconciliation of the reported figures

| Metric | Reference Mac | Linux | On both | Mac only | Linux only |
|---|---|---|---|---|---|
| Acted events | 32,426 | 31,198 | 23,107 (22,565 identical in every recorded field) | 9,319 | 8,091 |
| S01 violations | 98 | 78 | 69 | 29 (event absent on Linux) | 9 (event absent on Mac) |
| S02 violations | 388 | 355 | 212 | 174 absent + 2 present but not violating | 140 absent + 3 present but not violating |
| Distinct violating events | 464 | 414 | 263 | 199 absent + 2 present | 148 absent + 3 present |
| Reserve breaches | 98 | 78 | | | |
| Events violating at both checkpoints | 22 | 19 | | | |

**Source of the differences.**
- **Different synthetic inputs: no.** The World differs only at ULP level and changes no decision (§6.3).
- **Different forecast predictions: yes**, in the 16 GBM-selected forecasts.
- **Different operational decisions: yes, and these carry almost all of it.** An acted event exists on one platform
  only because the plan differs.
- **Different classifications: marginally.** Of the 23,107 events acted on both, 542 differ in some recorded field
  and 5 change S02 class: 2 NEITHER → PAIRED, 2 PAIRED → NEITHER, 1 none → PAIRED. Their state of charge differs
  because other decisions differ.

Replaying the Linux forecasts through the Mac's engine reproduces every Linux aggregate exactly, and the reverse
holds too.

**The 4,267 of 9,093 differing legacy values** are all forecast-driven:

| Component | Differing values | Where they occur |
|---|---|---|
| Row values | 1,908 | all in the 134 pairs whose GBM forecast differs |
| Summary statistics | 2,351 | only in presets that have differing rows |
| Verdict counts | 8 | one seed's verdict moves in each of 4 presets |

The 4 presets with a moved verdict:

| Preset | Mac B/N/H | Linux B/N/H |
|---|---|---|
| `frequent_shortfall` | 7/2/1 | 6/3/1 |
| `high_renewable` | 3/5/2 | 3/6/1 |
| `pessimistic` | 3/4/3 | 3/5/2 |
| `weak_transformers` | 6/1/3 | 7/1/2 |

No legacy value differs in a pair whose forecast differs only at float level. The Mac benchmark equals the published
`docs/results/benchmark.json` exactly (0 differences).

### 7.2 Operational decomposition (all 210 pairs, same World, Mac vs Linux forecast)

| Quantity | Mac forecast | Linux forecast | Difference |
|---|---|---|---|
| Pairs with any per-home decision change or event-day flip | | | **97** (all GBM-selected) |
| Pairs with any transformer-loading difference | | | 134 |
| Trigger crossings, window cells | | | 1,300 (at most 0.82 kW from the trigger) |
| Trip-risk days flipped | | | 76 |
| Event-status days flipped | | | 79 |
| Dispatch-window days differing | | | 229 |
| Per-home decision changes (eligible, selected, excluded) | | | 12,145 |
| Selected household-days | 61,945 | 60,222 | 58,715 common |
| Trips | 1,245 | 1,249 | |
| Trip or shed blocks | 11,476 | 11,491 | |
| Reserve breaches (S01) | 98 | 78 | |

The ridge-selected and same-block-mean pairs (68 pair-uses, forecasts ≤1.2e-10 kW apart) change no decision.

**Interpretation.** These differences are not errors of either platform. Two ULP-level perturbations land on
opposite sides of thousands of hard thresholds: trigger loading, eligibility, reserve. This sensitivity belongs to
the mechanism; seed-to-seed variation exercises it just as much. A single seed's figures are not robust to a 0.1 kW
change in the forecast. That is why the project already quotes distributions over seeds, not single runs
(`docs/FINAL_BENCHMARK_REPORT.md` §2 item 10).

## 8. Fixture and test portability assessment (Stage 5J substitute seeds)

`tests/lab/conftest.py::first_scenario` was reviewed against the brief's checklist.

- **Bounded and deterministic: yes.** The seeds are tried in a fixed order, `SCENARIO_SEEDS = 4242…4257`. The first is
  `small_cfg`'s own seed, so on the reference Mac every fixture keeps its original scenario.
- **Assertions unchanged: yes.** Only the scenario is searched. Each test's behavioural assertions are untouched.
- **Substitutes visible: yes.** A `UserWarning` names the requirement, the original seed and the substitute. On Linux
  (`linux-evidence` 48475639471 and ci) three appear:
  - "events violating at both checkpoints": seed 4243;
  - "a true reserve breach within the planner's SOC bias": seed 4253;
  - "paired coverage": the outage feeder at seed 4252.
- **Failure diagnostics: yes.** If no seed qualifies, the test fails with "no fixture seed in 4242..4257 produces
  <requirement> on this platform". It is never skipped.
- **Coverage not silently weaker: yes, with a caveat.** Each property the test needs is checked, not assumed, so
  coverage of *that property* is equal. But a substitute seed is a different scenario, so its incidental coverage
  differs.
- **Not presented as cross-platform parity: correct.** Neither the docstring nor the Stage 5J report claims
  scenario parity.

Stage 5K explains *why* the substitution is needed: the 4242 fixture forecast goes through the same
harmonics–binning chain. Recommended distinction (not implemented here):

1. **Deterministic unit fixtures for engine physics and safety mechanics.** Feed a **frozen forecast** (a small
   archived float64 array) instead of training one. §6.3 shows the engine is decision-equivalent across platforms
   given identical forecasts. Such fixtures would test identical scenarios on every platform and would not need a
   seed search.
2. **Integration scenarios** keep the bounded, warned seed search for representative behaviour, as now.
3. **Full-platform benchmark tests** run in the canonical environment only. Their values are STRICT there and
   REPORT-ONLY elsewhere (N-03, unchanged).

## 9. Reproducibility architecture options

| | A. Cross-platform numerical reproducibility | B. Canonical environment | C. Platform-specific baselines | D. Robustness of model and control |
|---|---|---|---|---|
| Feasibility | **Bitwise: not practical.** Needs control of compiler FMA contraction inside the numpy wheels, of libm (software `sin`/`cos`/`exp`) and of BLAS reduction order. No environment variable reaches the first two. **Decision-level: feasible** through D | High: container image digest plus pinned arch, `NPY_DISABLE_CPU_FEATURES`, `OPENBLAS_CORETYPE` and thread counts | High: the regression tiers already exist (N-03) | One small, demonstrated change: harmonic features computed so each mathematical value has one float (for example by symmetry from the first quadrant), or rounded harmonics. Needs a separate mission |
| Reproducibility | Bitwise cross-OS: no. Decision-level: demonstrated with the harmonics fixed (identical decision records in 210/210 pairs on two Linux architectures) | Exact within the pinned environment. The Linux floats vary with CPU features and threads unless those are pinned | Exact within each environment; explicitly different across them | Removes the main amplifier. Residual sensitivity: a forecast within ~1e-11 kW of a threshold (none observed) |
| Scientific validity | High if achieved; forcing it by quantising predictions would be artificial (forbidden) | High, if the environment is fingerprinted and declared | High, if the baselines are never pooled | High; must be re-validated, because fewer distinct harmonic floats remove spurious split points the GBM may currently exploit |
| Deployment | None | Aligns CI with the only deployment artefact (a Linux container); the deployment architecture itself is undecided | None | Changes the production forecast, so a new model version and a re-baseline |
| Maintenance | Very high (custom builds) | Low to moderate (image refresh) | Moderate (two baselines, comparison rules) | Low once done |
| Risk of artificial agreement | High if done by rounding outputs | Low | Low | Low if justified by the injection evidence, not by matching outputs |
| Effect on published results | n/a | None: the Mac figures stay the historical reference | None | **The Mac's own published figures would change.** The old figures stay archived as history; new figures need a new benchmark |

## 10. Recommendation

**Adopt C now, B for future development, and D as a separately approved change.** In order:

1. **Option C, immediately and without production change.** The reference-Mac benchmark remains the immutable
   baseline for every published figure. The Stage 5J Linux benchmark (run 48475639471) and the Stage 5K traces are
   kept as a separately identified Linux baseline, with their fingerprints. Comparison rules:
   - STRICT value comparison only within one environment class;
   - across classes, compare decision records and distributions over seeds, and report differences.

   Never pool. Never call the second platform a replication.
2. **Option B for future development and CI.** Define one canonical benchmark environment: a pinned Linux container
   (image digest, Python, the `constraints.txt` pins), with its architecture, `NPY_DISABLE_CPU_FEATURES` and
   `OPENBLAS_CORETYPE` set, threads fixed, and the Stage 5K fingerprint recorded with every benchmark.
   - The evidence for Linux:
     - it is reproducible by anyone and matches the only deployment artefact;
     - two x86 CPU generations (Zen 4, Zen 5) gave bit-identical full runs;
     - with identical forecasts, 4 x86 CPU models and 2 arm64 cores took identical decisions.
   - The *deployment* architecture is **not established**. `docs/DEPLOYMENT.md` records no public deployment, and the
     container was tested only as Linux aarch64. So the owner must choose and record the canonical architecture; it
     is not inferred here.

   **Recommended canonical numerical environment (proposal for the owner's decision).**
   - **Platform and pins:** `linux/amd64`, `python:3.12-slim` at a recorded image digest, the `constraints.txt` pins.
   - **CPU dispatch:** `OPENBLAS_CORETYPE=Haswell`, and `NPY_DISABLE_CPU_FEATURES` set to the AVX-512 dispatch
     groups the host offers. This is the round-2 "AVX2 emulation". The value tested was `X86_V4 AVX512_ICL` on a
     Zen 4; the workflow derives the list from numpy itself, and the fingerprint confirmed the OpenBLAS `Haswell`
     kernel.
   - **Threads:** fixed and recorded (`OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`).
   - **Fingerprint:** the Stage 5K fingerprint stored with every benchmark.

   The reasons:
   - On an x86-64-v4 CPU this setting reproduces the existing, archived Stage 5J Linux benchmark exactly (210/210,
     residuals included).
   - It gives the same result on AVX-512 and AVX2-only CPUs, where the native setting does not.
   - It is bit-identical to Linux arm64 (Neoverse-V3) in the World, every GBM and every row and decision, differing
     only in ridge floats. So an aarch64 deployment of the same container would take the same decisions on this
     benchmark.
   - It runs on GitHub's standard runners.

   If the owner chooses `linux/arm64` instead, pin `OPENBLAS_CORETYPE` there too: the Neoverse-N2 and Neoverse-V3
   OpenBLAS kernels differ in the one-hot `gemm`.

   Not yet tested: this exact combination with single-threaded OpenBLAS, and the container image itself. Both
   belong to the mission that adopts it.
3. **Option D, as a separate mission.** Make the harmonic time-of-day features exact per mathematical value. The
   evidence: injecting the Mac's 576 harmonic values brings the GBM forecasts within 1.3e-12 kW on Linux x86_64 and
   4.3e-14 kW on Linux arm64 Neoverse-V3. It also makes every decision record identical to the Mac's in 210/210
   pairs on both.
   - Expected cost: a forecast-module change, a new model version, a full re-benchmark on the canonical environment,
     and an accuracy comparison against the current model.
   - The Mac's published figures stay archived as the historical reference.
   - Without D, B and C still give exact, honest reproducibility within an environment; D is what makes the
     environments agree on decisions.
4. **Not recommended:** chasing bitwise cross-OS parity (Option A by itself). Rounding, quantising or clipping
   forecasts to force agreement is excluded.

**Next product-engineering phase.**
- Do (3) only through a separately approved mission.
- Before WS-03 builds on benchmark figures, fix the canonical environment (2).
- Convert engine-mechanics fixtures to frozen forecasts (§8).
- WS-03 was not started.

## 11. Historical evidence and scientific claims

- **Historical Mac figures are reproducible only in the reference-Mac environment.** They reproduced bit for bit in
  3 full runs on the reference Mac, and a different Apple machine (the M2 CI) reproduced the rows. Elsewhere they are
  not reproducible.
- **Linux figures are reproducible within the tested Linux environment, at decision level.**
  - Two x86 CPU generations with the same numerical kernels gave bit-identical full runs.
  - Without numpy's AVX-512 paths, x86_64 and arm64 gave identical rows and decisions.
  - Elsewhere the floats vary with CPU features and OpenBLAS threads, below decision level.
- **Cross-platform numerical equivalence is rejected**, at both float and decision level, for the native pipeline.
- **The engine's decision-level equivalence given identical forecasts is demonstrated.**
- **Interpretation of prior results.** The direction and verdict structure of the published results is unchanged.
  Single-seed values and exact counts are platform-specific:
  - verdict counts move by at most one seed in 4 of 21 presets;
  - acted events −3.8%, S01 −20, S02 −33, distinct violating events −50.

  Prior claims that need narrower wording:

  | Document | Current claim | Narrower wording |
  |---|---|---|
  | `docs/DEPLOYMENT.md` | "does not depend on thread count" | true on the Mac and at decision level; Linux OpenBLAS floats do depend on it |
  | Stage 5J report | "sklearn's HistGradientBoosting is the cause" | HGB *amplifies* a 1-ULP libm difference in the harmonic features. The World also differs, but at a decision-irrelevant level |
  | Stage 5J limitation 5 | "material platform dependence of the simulated results" | stands; its mechanism is now identified |

  This report records these qualifications. The original documents are not rewritten, apart from a pointer added to
  `docs/DEPLOYMENT.md`.
- No figure from either platform is real-world evidence.

## 12. Limitations and unresolved questions

1. **Mechanism of D1 (hypothesis).** The FMA effect is demonstrated bit for bit. That it comes from clang's default
   `-ffp-contract=on` on macOS versus gcc's ISO-mode default `off` on Linux is inferred from the wheels' recorded
   compilers. No compiler flags or disassembly were inspected.
2. **`exp` as the source of the `pop.scale` and `pop.critical_kw` differences (`scale = exp(normal(0, 0.25))`).**
   - **Within Linux x86_64: demonstrated.** The AVX2-emulation run changes only numpy's `exp`/`log` dispatch and the
     BLAS kernel, and `pop.scale` uses no BLAS. `pop.scale` then changes in 210/210 worlds, and the whole World
     becomes bit-identical to Linux arm64's (glibc).
   - **Between Apple libm and glibc: inferred by elimination, not rebuilt.** `normal(0, 0.25)` computes `0.25·z`,
     which is exact with or without FMA, and the raw normal draws are identical on every platform. So `exp` is the
     only operation left, apart from the rare ziggurat case of item 3. `pop.scale` is not among the dumped arrays, so
     no bit-for-bit rebuild was made.

   These fields are decision-irrelevant either way (§6.3).
3. **`z_soc` for seed 20261128 (hypothesis).** On Linux, the standard-normal array `z_soc` differs from the Mac's for
   that one seed, in all 21 of its presets. Raw `standard_normal` probes were identical everywhere. numpy's ziggurat
   sampler evaluates `log1p` in its rare tail branch and `exp` in its wedge test, so a libm difference can reach a rare
   standard-normal draw. This was not reconstructed bit for bit. It is decision-irrelevant: the frozen-forecast
   replays are decision-identical for all 21 pairs of that seed.
4. **Unseen selection flips.** No forecast changed its selected model across platforms, but one margin is only
   0.03 kW. Other seeds could flip a selection, with larger consequences than reported here.
5. **The Stage 5J Linux run's CPU was not recorded** by the benchmark provenance. Its rows equal, value for value
   with residuals included, both:
   - what an x86_64 runner produces without numpy's AVX-512 paths;
   - what Linux arm64 Neoverse-V3 produces.

   That is consistent with an AVX2-only CPU such as the EPYC 7763, but the CPU itself remains unknown.
6. **The round-1 "AVX-512 disabled" variant was ineffective** (§2.1). It is not used as evidence.
7. **The weather-term probe** of `stage5k-trace-3` was evaluated for start day-of-year 152, while the presets start at
   130; the tool's comment wrongly calls these the exact terms of `synth.make_weather`. Its 450 consecutive days cover
   every day of year, and each term depends only on the integer day of year, so the transplant looks values up by
   day of year. The tool is left byte-identical to the version that produced the evidence, so the comment is
   corrected here rather than in the code.
8. **Privacy of the reference fixture.** The Stage 5K Mac fixture, archived and pushed in `84226b3`, contains this
   machine's hostname (fingerprint and kernels JSON) and the home-directory path (threadpool library paths and
   manifest paths). It is protected evidence and history is not rewritten, so it stays.
   - From `stage5k-trace-3` on, the tool omits the hostname and writes `~` for the home directory.
   - One exception remains: `safe_io`'s own manifest records the absolute output directory. That is production harness
     code and is not changed here, so Stage 5K outputs were written under `/tmp`.
   - Round-1 CI artefacts are archived unmodified and contain GitHub-hosted runner VM names; these are not personal.
9. **Platforms not covered:** Windows; Linux on other libcs (musl); numpy builds other than the PyPI wheels; GPU.
   macOS x86_64 was covered at subset-a level only (30 pairs, Intel Core i7-8700B, macOS 15.7.9).
10. **Scope.** The 21 × 10 burned benchmark only. Other seeds, presets or durations may cross other thresholds.

## 13. Exact reproduction commands

```bash
# environment and probes (any machine)
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_platform_trace.py fingerprint
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_platform_trace.py kernels
# full trace against the reference fixture (dumps the first differing tree / feature day / world arrays)
MT=evidence/stage4-ws01-ws02/stage5k-mac-reference/20261210T064151Z-377e151c/runs__stage5k_diagnostics__20261210T063721Z-a514bc87__
MK=evidence/stage4-ws01-ws02/stage5k-mac-reference/20261210T064151Z-377e151c/runs__stage5k_diagnostics__20261210T063718Z-d40b63fe__
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_platform_trace.py trace --pairs all --reference $MT --root /tmp/s5k
# frozen-forecast replay: this engine, the reference Mac's forecasts
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_platform_trace.py trace --pairs all --forecast-from $MT --root /tmp/s5k
# harmonic counterfactual: only the 576 harmonic feature values replaced by the Mac's
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_platform_trace.py trace --pairs all --inject-harmonics $MK --root /tmp/s5k
# AVX2 emulation on an x86-64-v4 CPU (disable the AVX-512 groups numpy reports as available on the host)
NPY_DISABLE_CPU_FEATURES="X86_V4 AVX512_ICL" OPENBLAS_CORETYPE=Haswell \
  PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_platform_trace.py trace --pairs all --root /tmp/s5k
# world counterfactual: exact-FMA location/scale draws and sequential one-hot sums
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_platform_trace.py trace --pairs subset-a --world-counterfactual fused,seqblas --root /tmp/s5k
# compare any two kernels/trace directories (writes comparison.json)
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_platform_trace.py compare --a $MT --b /tmp/s5k/stage5k_diagnostics/<UTC>-<hex> --root /tmp/s5k
# reconciliation, operational replay and perturbation analyses
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_divergence_analysis.py reconcile --help
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_divergence_analysis.py replay-ops --help
PYTHONPATH=$PWD/src .venv/bin/python scripts/stage5k_divergence_analysis.py sensitivity --help
# Linux / other runners: push a change under the workflow's paths to a feature/** branch; the
# stage5k-platform-diagnostics workflow uploads <label>-reports and <label>-data artifacts
```

The one-off checks are archived with the evidence (`checks/`, outputs in `checks_out/`), each with its usage line:
- for §3.1: the FMA check, the unfused World rebuild, the weather transplant, the World difference statistics and
  the three-way probe comparison;
- for §3.2: the harmonic distinct-value count;
- for §5: the row classification against a benchmark, and the thread-count check;
- for the archive itself: the staging, spec and privacy-redaction scripts, and the report summariser.

## 14. Evidence archive

`evidence/stage4-ws01-ws02/stage5k-platform-divergence/20261210T105956Z-9a65fb71/` is protected in
`protected_paths.txt`. It was created by `scripts/archive_evidence.py` from a temporary detached worktree of `3ad77ae`
under `/tmp`, so no home path is recorded. Its `git_dirty: true` reflects only the archive's own files, which were
untracked there. Its `NOTES.md` describes the layout. In outline:

- **Size.** 581 files, about 96 MB, roughly 50 MB compressed. Git stores byte-identical files once.
- **Contents.**
  - all 130 diagnostic output directories: both CI rounds, the reference-Mac runs and the local comparisons;
  - the three analyses;
  - the Stage 5J `linux-evidence` outputs, preserved past the 30-day artifact expiry as the separately identified
    Linux baseline;
  - `checks/` and `checks_out/`: the one-off scripts and their outputs.
- **Index.** `_index/index.json` maps each directory to its round, job and label.
- **Hash verification.** Every file's SHA-256 is in the archive MANIFEST and was verified after copying. Each source
  directory's own MANIFEST was checked against the archived copies: 375 entries verify by hash. The other 80 are 61
  bulky data files deliberately not archived and 19 privacy-redacted originals. Each of these is listed in
  `_index/omitted_files.json` with its SHA-256; no entry is unaccounted for.
- **Privacy.** The round-1 tool copied the reference fixture's host name into its comparisons against the fixture.
  Those 19 files are archived as `comparison.redacted.json`, identical except for that one value (see `NOTES.md`).
  A scan of every archived file, compressed traces and npz arrays included, found no host name, username or home
  path. The GitHub runner paths `/home/runner` and `/Users/runner` remain.
- **What it shows directly.** Several decision-record files are byte-identical across platforms, and the
  MANIFEST's hashes show it:
  - the reference Mac's native run equals the harmonic-injected and Mac-forecast-replay runs on Linux x86_64 and
    Linux arm64;
  - Linux arm64 native, Linux x86_64 native and its AVX2 emulation all equal the Mac engine replaying Linux
    forecasts.

The accepted Mac benchmark (`stage5j-hardening`) and the reference fixture (`stage5k-mac-reference`) are unchanged.
