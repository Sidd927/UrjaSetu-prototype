# WS-01 / WS-02 implementation report (Stage 4 v1.3)

_Branch `feature/ws01-ws02-measurement-provenance` in an isolated worktree created from audited commit `878e182`.
Uncommitted, unmerged, unpushed. Prepared 2026-12-02 for G1 review. Everything measured here is SIMULATED on
SYNTHETIC data, using only the burned exploratory seeds 20261121–20261130._

## 1. Scope delivered
**WS-01 (measurement and provenance):**
- four fingerprints and the exact v1.3 `run_id`;
- the dependency and import-graph review;
- the `runner.py` split;
- post-hoc outcome metrics with a validated derivation layer;
- the safe writer, and output protection for every result writer;
- provenance records and manifests;
- README and `RUNNING.md` updates.

**WS-02 (safety measurement, observational):** S01–S11 in a new `safety_metrics.py`, with:
- EP-1 overrun reconstruction;
- restoration-ramp exposure;
- paired programme-associated below-reserve exposure;
- raw numerators, denominators and strata;
- heuristic labels with lookback sensitivity;
- the composition guard;
- across-seed uncertainty helpers.

**Not touched:**
- physics files (`config`, `synth`, `engine`, `dispatch`, `eligibility`, `safety`, `domain`, `forecast`);
- legacy measurement modules (`ledger`, `economics`, `fairness`);
- random-stream consumption.

## 2. Files
| File | Change | Fingerprint set |
|---|---|---|
| `src/urjasetu/lab/provenance.py` | new: four fingerprints, `run_id`, environment/git/invocation records | harness |
| `src/urjasetu/lab/orchestration.py` | new: `execute_pair`, `seed_sequence`, `execute_replicates` (moved verbatim) | orchestration |
| `src/urjasetu/lab/measure.py` | new: legacy measurement sequence and replicate row (moved verbatim) | measurement |
| `src/urjasetu/lab/summary_stats.py` | new: replicate statistics (moved verbatim) | measurement |
| `src/urjasetu/lab/metrics.py` | new: derivation layer, validation, outcome metrics, R0 null-control assertion | measurement |
| `src/urjasetu/lab/safety_metrics.py` | new: S01–S11, composition guard, S11 helpers | measurement |
| `src/urjasetu/lab/safe_io.py` | new: safe writer (exclusive create, unique dirs, protected-path and symlink refusal, fd re-checks) | harness |
| `src/urjasetu/lab/runner.py` | modified: delegates execution and measurement; new `measurement` and `safety_measurement` sections; new row keys | harness |
| `src/urjasetu/lab/report.py` | modified: `write_bundle` writes a new attempt directory via the safe writer; `latest_bundle_path`; 32-hex run ids | harness |
| `src/urjasetu/lab/cli.py` | modified: safe unique defaults for `run`, `benchmark` and `suite`; protected-path refusal; no overwrite or force option | harness |
| `src/urjasetu/lab/api/app.py` | modified: reads the newest persisted attempt; health reports the fingerprints | harness |
| `scripts/measure_performance.py`, `scripts/make_benchmark_tables.py` | modified: safe writer; no writes or in-place edits under `docs/` | — |
| `scripts/check_legacy_regression.py`, `scripts/validate_measurement_derivation.py` | new: validation tools | — |
| `protected_paths.txt` | new: protected-path manifest (adds to a built-in minimum) | — |
| `tests/conftest.py` | new: session guard (protected files and published benchmark hash) | — |
| `tests/lab/test_ws01_*.py`, `tests/lab/test_ws02_safety_metrics.py`, `tests/lab/fixtures/legacy_projection_878e182.json` | new: 108 tests and the reference fixture captured from pristine `878e182` | — |
| `README.md`, `RUNNING.md`, `Makefile`, `docs/provenance/*` | documentation | — |

## 3. Architecture
See `FINGERPRINT_DEPENDENCY_REVIEW.md` for the generated import graph.

**Flow:**
1. **Orchestration** (`execute_pair` / `execute_replicates`) runs the physics: world → forecast → simulate baseline → simulate UrjaSetu.
2. **Measurement** runs in two parts: `measure_pair` / `replicate_row` (legacy, unchanged order), then `metrics.compute` → `safety_metrics.compute` (new, post hoc, after every legacy value).
3. The **harness** (`runner`) assembles, rounds and hashes.

**Run identity:**
- `run_id = run_ + SHA-256(run-id-2 | canonical config | synth-1.0 | safety-gate-1.1 | physics_fp | orchestration_fp | measurement_fp)[:32]`.
- `harness_fp` is excluded.

**Final fingerprints:**

| Fingerprint | Value |
|---|---|
| `physics_fp` | `895f4706…95697`, identical to pristine `878e182` |
| `orchestration_fp` | `b4b8c0f7…b3a09` |
| `measurement_fp` | `7990b473…bb4bf` |
| `harness_fp` | `7af09897…a24a4f` |
| Legacy `code_fingerprint` | `2fe1dc6d1ec6` (was `98e61ff58153`) |

## 4. Validation results (reference platform: Darwin arm64, Python 3.12.13, numpy 2.4.6, scikit-learn 1.7.2; `pip freeze` = `constraints.txt`)

| # | Required check | Result |
|---|---|---|
| 1 | Exact legacy-value regression, 21 presets × 10 seeds, via the real `urjasetu benchmark` | **EXACT**: 210 rows, 9,303 values (21 legacy keys + seed + verdict per row; 10 statistics per key; seeds, verdicts, descriptions). 0 differences. Run twice (pre- and post-final edit) |
| 2 | Physics-file identity vs `878e182` | **PASS**: `git diff 878e182` over the 8 physics files and 3 legacy measurement modules is empty; `physics_fp` equals the pristine copy |
| 3 | Legacy bundle projection | **EXACT** for `normal`, `weak_transformers`, `oem_solar_recharge`, `estop_demo` and `stress_restoration_rebound` at seed 20261121, and for the small test config. Per-section hashes of every legacy top-level section plus non-volatile meta, against fixtures captured from pristine `878e182` before any change |
| 4 | Post-hoc derivation validation (210 seed-pairs, both runs, unrounded) | **PASS**: 32,426 breach flags with 0 mismatches (0 at boundary); 4,755 `RESTORATION_STAGGER` entries with 0 EP-4 and 0 EP-3 count mismatches; max discharge error 9.9e-7 kWh (relative 3.9e-7); max charge error 1.4e-6 kWh; max event-discharge error 5.1e-7 kWh |
| 5 | R0 null control and measurement invariants | **PASS** on all 210 seed-pairs (events off via trigger 2.0 plus no announced shortfall; restoration ramp off). This is the executed confirmation of AF-22. Invariant tests: group sums = ledger; harm = ledger criterion; energy decomposition residual 0; S01 = legacy breaches; strata partition acted and called; labels partition the paired excess; identical runs give zero paired metrics |
| 6 | Four-fingerprint and `run_id` sensitivity | **PASS**: an exact formula test; harness edits (`runner`, `report`, `cli`) leave `run_id` unchanged; orchestration, measurement and physics edits change it; CRLF-normalised; every lab module classified exactly once |
| 7 | Dependency and import-graph review | **DONE**: `FINGERPRINT_DEPENDENCY_REVIEW.md`. The import-direction test passes for all 27 lab modules. `fairness.py` confirmed as measurement; `runner.py` is harness after the split |
| 8 | Output protection, every writer | **PASS**: safe-writer primitives (exclusive create, unique directories, `..`/symlink/protected refusal, planted-symlink not followed, fd re-check); `urjasetu benchmark`/`suite` (protected, existing and published targets refused; `--force`/`--overwrite` rejected; unique defaults); `urjasetu run` and `write_bundle` (a rerun creates a second directory and leaves the first byte-identical; protected roots refused); lab API persistence; both scripts (`make_benchmark_tables` run end to end with stubbed inputs: no `docs/` file changed) |
| 9 | Published benchmark hash unchanged | **PASS**: `d681869f…` before and after every test session (session guard) and in both regression reports |
| 10 | Full Python test suite | **PASS**: 498 run, 497 passed, 1 skipped (the pre-existing by-design skip); slow suite 22 passed; `ruff check src tests scripts` clean; `mypy` clean (47 files) |

**WS-02 scenario, mutation and property tests (all pass):**
- T-SC-01: forced EP-1 forgetting. 50 windows; S02 equals an independent oracle; S02 exceeds legacy breaches.
- T-SC-02: an outage inside a forget window ends it at exactly 2 blocks; windows match the oracle.
- T-SC-04: restoration ramp followed by a forced second outage. S04a/b/c measured; reconstruction still exact.
- T-SC-05: e-stop. No ramps after the e-stop; reconstruction exact.
- T-SC-06: comms outage. Undelivered commands are not counted as acted.
- Mutants M2 (overrun windows dropped) and M9 (breach read from the biased planner estimate) are both killed.
- Composition guard: a crude comparison raises; stratum and standardised comparisons work.
- Hypothesis properties: label partition, run reconstruction, ratio-of-sums bootstrap, excess/relieved disjointness.

**Validation artefacts** (worktree `runs/`, git-ignored, each with a `MANIFEST.json`):
- `runs/benchmarks/20261201T204448Z-1995b3e4/`
- `runs/regression/20261201T210114Z-e495eaa8/`
- `runs/derivation_validation/20261202T035013Z-d0788bf4/`
- earlier pre-final-edit runs `…200855Z…` and `…201111Z…`

## 5. Exploratory observations (burned seeds; not evidence)
On the small test config with forced EP-1 forgetting, 30 of 50 forget windows ended below the reserve, while legacy event-end breaches were 0. The overrun undercount (AF-01) is now measured. Restoration-ramp exposure and paired excess are now reported per run. No results from them are claimed here.

## 6. Known limitations and deviations
1. **Not implemented in WS-01/WS-02 (by scope):**
   - M-R11 thermal ageing (parameters need mentor input);
   - economic metrics M-$02..$06 (WS-07);
   - S11 across-seed analysis is provided as functions only (used by WS-05);
   - no standardisation reference composition is declared yet (DEC);
   - `CIHH_θ` variant;
   - `arm_spec_sha256` and seed-block provenance fields (WS-04);
   - per-home SOC trajectory persistence (DEC-23 not selected; trajectories are in-memory only).
2. **S04c "harm" uses a cut-off proxy.** The engine does not record per-home per-block critical unserved energy. The definition is stated in the output.
3. **The derivation layer mirrors engine rules at `878e182`.** If WS-03 changes the engine, the reconstruction must change with it. The validation checks will detect divergence.
4. **Heuristic labels are not causal attribution.** On the presets checked, a material share of paired-excess blocks is `UNCLASSIFIED_OR_DIVERGENCE` (for example 133 of 290 on `weak_transformers`, seed 20261121).
5. **Run-id scheme change.**
   - All `run_id`s changed once, from 16 to 32 hex. Results are unchanged.
   - The API still reads legacy flat `runs/<16-hex id>/bundle.json`.
   - Each new persisted run gets a new attempt directory, so disk use grows.
6. **Benchmark files are larger:** 129 keys per row (57 `m_*` and 49 `s_*` new) plus statistics for each.
7. **Published docs and submission files still describe the old output paths** (for example `make benchmark → docs/results/benchmark.json`). They are protected and were not edited; they are for WS-10 to correct.
8. **Not run:** the cross-platform (Linux) regression (DEC-12, report-only); web and console tests and Playwright e2e (no front-end source changed, but the run id is now 36 characters and `/health` has new fields); UI behaviour was not checked in a browser.
9. **Race protection is best-effort.** The fd real-path re-check uses `F_GETPATH` (macOS) or `/proc` (Linux). On other platforms only the path-based checks apply.
10. **`git_dirty` is true** in every provenance record of this work, because nothing is committed (commits need separate approval).
11. **One wall-clock anomaly.** The final derivation run shows 6 h 49 m wall time at 4% CPU because the machine slept. Results are unaffected.

## 7. G1 assessment
| G1 criterion (07 §1) | Status |
|---|---|
| (a) Legacy-value regression, zero differences | PASS |
| (b) Physics files byte-identical to `878e182` | PASS |
| (c) Post-hoc derivation validation | PASS |
| (d) New metrics computed on burned seeds only | PASS |
| (e) Four-fingerprint/run-id tests, import-direction test, written dependency review | PASS |
| (f) Output-protection tests for every writer; published benchmark hash unchanged | PASS |

**Recommendation: G1 criteria met, for team review.** The limitations in §6 are disclosed, not failures. G1 is verification in the isolated worktree only. Committing, merging (DEC-35), pushing and WS-03 each need separate approval.

## 8. Decision record
- **2026-12-02: G1 accepted by the team** for WS-01/WS-02 in this isolated worktree, on the evidence above.
- G1 is not a merge. Still separate decisions:
  - committing this work;
  - DEC-35 (whether and where to merge);
  - pushing;
  - authorising WS-03 or any later workstream.
