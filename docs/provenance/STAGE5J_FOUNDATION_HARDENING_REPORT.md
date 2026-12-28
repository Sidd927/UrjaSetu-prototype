# Stage 5J report: N-02, N-03, Linux validation and the limitations register

_Branch `feature/ws01-ws02-measurement-provenance` · on top of the accepted N-01 commit `4e84814` (Stage 5I verdict:
ACCEPT WITH EXPLICIT LIMITATIONS) · 2026-12-10 · pushed to the feature branch only, not merged. Everything here is
SIMULATED on SYNTHETIC data. Nothing is real grid data or grid export. The paired classes are matched MODEL
comparisons, not real-world causal estimates._

## 1. Summary

| Item | Finding | Resolution | Commits |
|---|---|---|---|
| **N-02** | Output protection did not cover other checkouts. Code run from a feature worktree could create files in the main checkout, for example in its `docs/results/` | `safe_io` enforces a checkout boundary on every writer. The boundary is read from git's own metadata, and every write is refused if it cannot be established (§2) | `7242a07` |
| **N-03** | The legacy regression checker treated a changed seed list, description or verdict count as a VALUE difference. Off the reference Mac these are report-only, so a candidate with a different experimental design exited 0. Unexpected keys, changed JSON types, NaN/Infinity, duplicate keys and unreadable files were not handled | Two tiers. STRUCTURE fails on every platform; VALUES are STRICT on the reference Mac and REPORT-ONLY elsewhere, with per-key diagnostics (§3) | `f9c2870` |
| **Linux** | The `ci` workflow (ubuntu-latest) failed on `4e84814` with 8 test failures. The cause was fixed-seed fixtures whose scenario depended on Mac forecast floats. CI also never ran a benchmark, the regression checker or the evidence scripts | Fixtures now check their precondition and search seeds deterministically, never skipping (§4.2). A new `linux-evidence` workflow runs the benchmark, regression, derivation and paired summary on Linux (§4.3) | `4324270`, `692782e`, `5a1ce73`, `263002c`, `16ff5d1` |

Not changed: physics, orchestration, safety policy, battery reserve assumptions, forecast models, random-seed
configuration, experimental methodology, N-01 classification logic and historical benchmark values. The fingerprints
`physics_fp` `895f4706…`, `orchestration_fp` `b4b8c0f7…` and `measurement_fp` `4816468c…` are unchanged. `harness_fp`
moved (`d3048c40…` → `2be1bca6…`) because `safe_io.py` changed. It is deliberately excluded from `run_id`. F-5 to F-13
were not implemented. WS-03 was not started.

## 2. N-02: cross-checkout path protection

**Rule.** A write may go into this checkout (outside its protected paths) or outside every checkout. It may never go
into another checkout of the same repository, protected or not, or into the repository's git directory.

**Boundary discovery.** `safe_io.checkout_boundary()` reads only git's files, with no git process and no fixed paths:
- the `.git` file or directory;
- `gitdir:` and `commondir` pointers, relative or absolute;
- `<common>/worktrees/*/gitdir`.

It fails closed. A `.git` that is not a file or directory, an unreadable or malformed pointer, a missing target, or a
worktree entry it cannot read raises `RepositoryIdentityError`, and the write is refused. A tree with no `.git` is its
own boundary.

**Enforcement.** The rule applies in both the path check (`check_not_protected`) and the descriptor check
(`check_fd_not_protected`), for every writer: `write_new_file`, `SafeDir`, `new_output_dir`, `append_log` and
`replace_state_file`. The deepest checkout that contains a target owns it. Ownership is judged by case-folded real path
and by the filesystem identity (`st_dev`, `st_ino`) of the target's ancestors, so nested worktrees, symlinks (including a
symlinked `runs/`), relative paths, `..` traversal and case variants all resolve correctly. `new_output_dir` also rejects
the kinds `.`, `\` and NUL. Before this, `new_output_dir(".")` wrote into the root of `runs/`.

**Tests.** `tests/lab/test_stage5j_n02_cross_checkout.py` has 64 tests. They use real `git worktree` repositories in a
temporary directory: main, two sibling worktrees, a nested worktree under `main/.claude/worktrees/` and a bare
repository. Every refusal is checked against a before-and-after snapshot (nothing created or changed). Coverage:
- main to worktree and worktree to main, sibling to sibling, nested;
- relative and absolute paths, `..` traversal, case variants;
- four symlink escapes and a symlinked `runs/`;
- protected archives, output-directory collisions, nonexistent paths and malformed names;
- five broken-metadata cases (garbage `.git`, missing gitdir, broken commondir, a worktree entry replaced by a
  directory, `.git` as a FIFO);
- a stale worktree, a bare repository and a tree with no git;
- the boundary checked against `git worktree list`.

All 64 pass on macOS and on Linux (ubuntu-latest CI).

**Real-repository check.** From this worktree, the main checkout's `docs/results`, `runs` and `.git` are refused. This
worktree's `runs/` and `/tmp` are allowed.

## 3. N-03: structural regression checking

`scripts/check_legacy_regression.py` now has two tiers. Both compare the parsed documents. Neither tier compares the
files by whole-file hash; the SHA-256 of the reference only proves the reference is the published one.

**Tier 1, STRUCTURE (exit 1 on every platform)**
- Well-formed input: no NaN or Infinity tokens, no duplicate keys, the top level is an object, valid UTF-8, and the
  file is readable (a missing file used to crash with a traceback).
- The experimental design is unchanged: `base_seed`, `seeds_per_preset`, the preset set, each preset's `seeds` and
  `description`, and the row seed order. This is the N-03 fix.
- Historical metric preservation: each row has `seed`, `verdict` and the 21 legacy keys. Each preset's `stats` has
  every legacy key, each with all 10 statistic fields.
- Exact JSON types for legacy values. An integer count stays an integer, a float stays a float, `ci95_mean` stays a
  two-element list, and a bool is never accepted as a number. Every legacy value is finite.
- Verdicts come from `NET BENEFIT`, `NET HARM` and `NO MATERIAL CHANGE`. The verdict counts are non-negative integers
  that add up to the number of rows and agree with the rows' own verdicts.
- The `note` still labels the output SIMULATED.
- Every non-historical key is an APPROVED extension and well formed. The approved extensions are the Stage 4/5 metric
  prefixes `m_`, `pc_`, `s01_`–`s09_`, `s04b_`, `outage_shortened_*`, `outage_superseded_events` and
  `overrun_ended_by_outage_events`, plus the preset section `safety_uncertainty`. Their values must be finite numbers
  or null, and their statistics must carry the same fields. Any other new top-level key, preset section, row key,
  statistics key or statistic field is a fault.
- An import-time assertion guarantees the extension pattern never matches a historical key, so renaming a legacy
  metric into an extension namespace still fails as a missing metric.

**Tier 2, VALUES**

What is compared:
- every legacy row value and row verdict;
- every legacy statistic;
- the verdict counts.

Tolerance is zero (`TOLERANCE`), and values are compared as parsed numbers. Key order, whitespace, CRLF, exponent
notation and `-0.0` therefore cannot produce a difference.

The mode depends on the platform:
- On the pinned reference Mac the mode is STRICT, exactly as before.
- Elsewhere it is REPORT-ONLY (DEC-12). Every difference is counted and recorded, and the report summarises each key:
  how many values differ, and the largest absolute and relative difference.

**Excluded.** Only `provenance` and the text of `note` are excluded, and the report names them with the reason.
Nothing else in a candidate goes unchecked: every key is compared, checked as an approved extension, or rejected.

**Tests.** `tests/lab/test_stage5j_n03_structural_regression.py` has 164 tests. Each one runs the real `main()` in both
platform modes. The cases:
- 19 removals;
- 5 value changes;
- a whole-platform value shift, which is what a Linux benchmark looks like;
- 7 design changes;
- 33 type or schema changes;
- 10 malformed or missing inputs;
- a changed reference;
- a re-serialised document (other key order, CRLF, exponent notation, `-0.0`) that must stay exact;
- approved extensions, which must pass.

The Stage 5D test `test_regression_script_structural_faults_fail_in_every_mode` still passes unchanged.

**Results on real outputs.**
- All seven historical Mac benchmark files in `runs/benchmarks/` give 0 structural faults and 0 value differences.
- The accepted N-01 benchmark (`20261209T180704Z-58000415`) passes STRICT:
  - 11,547 structure checks;
  - 9,093 values compared;
  - 0 differences.
- The value count is lower than the old checker's 9,303 because seeds, descriptions and seed lists are now structural
  checks rather than values.

## 4. Linux validation

### 4.1 What the `ci` workflow tests

The `python` job runs on `ubuntu-latest` (x86_64) with Python 3.12 and the pinned `requirements-dev.txt` and
`constraints.txt` (numpy 2.4.6, scipy 1.18.1, scikit-learn 1.7.2, lightgbm 4.7.0). It runs:
1. `ruff check src tests scripts`;
2. `mypy`, which covers the `urjasetu` package only;
3. `pytest`, the default suite;
4. `pytest -m slow`, the 22 scenario-suite tests;
5. `scripts/run_demo.py` on the synthetic fallback.

The `web` job runs lint, types, vitest and builds for `web/` and `console/`. The `e2e` job runs Playwright and axe, but
only when `python` and `web` pass.

The `ci` workflow does NOT run:
- a benchmark;
- `check_legacy_regression.py`;
- `validate_measurement_derivation.py`;
- `summarise_paired_attribution.py`;
- the evidence archive checks.

It is therefore not comprehensive Linux validation on its own.

### 4.2 Why `ci` failed on Linux, and the fix

The same seed gives different forecast floats on Linux x86_64 than on macOS arm64, with identical package versions.
sklearn's HistGradientBoosting is the cause, and every legacy section differs on Linux, starting with `forecast`.
Several test fixtures assumed that seed 4242 produced a specific scenario: an event violating at both checkpoints, a
true reserve breach within the planner's SOC bias, every paired class, or an outage-superseded breach.

These fixtures now:
- state their exact precondition;
- try seeds in a fixed order (`tests/lab/conftest.py::first_scenario`);
- warn when they use a substitute seed;
- FAIL, never skip, if no seed qualifies.

On the reference Mac every fixture still uses its original scenario, with no warnings.

How the fixes went on CI:
- `4324270` and `692782e` fixed 7 of the 8 original failures.
- `5a1ce73` widened the N-01 paired-coverage search across the mixed, both and outage feeders. PAIRED_IMPROVEMENT
  appears in only about 3 of 64 runs per feeder on the Mac.
- `263002c` pinned the outage test to the forced event's record. On Linux the household has a second superseded event.

No assertion was weakened.

### 4.3 The `linux-evidence` workflow

`.github/workflows/linux-evidence.yml` runs on `ubuntu-latest` with the same Python and pins. It triggers on pushes to
`feature/**` that touch the lab, these scripts, the reference, the dependency pins or the workflow itself, and on
`workflow_dispatch`. Its steps:
1. `urjasetu benchmark --seeds 10`: 21 presets × 10 burned seeds.
2. `check_legacy_regression.py` on that benchmark. The STRUCTURE tier must pass; VALUES are REPORT-ONLY.
3. `validate_measurement_derivation.py`: the derivation checked against the engine, the paired invariants and the R0
   null control.
4. `summarise_paired_attribution.py` on that output. Every check must pass except "historical observed figures
   unchanged", which is reported, never hidden. Those figures are validated only for the burned benchmark on the
   reference Mac.
5. Everything it produced is uploaded as the `linux-evidence` artifact.

### 4.4 Platform coverage

Linux runs:
- **`ci` run `48475639365`.** Commit `16ff5d1`, ubuntu-latest (Ubuntu 26.04, x86_64), Python 3.12.16, same pins.
  Green.
- **`linux-evidence` run `48475639471`.** Same commit and runner image. Green after 30 minutes. Its artifact
  `linux-evidence` (id 16368649456) holds the benchmark, regression, derivation and summary outputs and is kept until
  2027-01-09. Its `reference_platform_status()` reported `is_reference: false`, with mismatches `system`
  (Darwin → Linux) and `machine` (arm64 → x86_64). numpy, scipy and scikit-learn are identical to the reference.

**FULL on Linux** (the same checks and pass criteria as on the reference Mac):

| Check | Result on Linux |
|---|---|
| `ruff check src tests scripts`; `mypy` (package `urjasetu`) | pass |
| Default pytest suite | 893 passed, 1 skipped by design. This includes all 64 N-02 and all 164 N-03 tests, the measurement and provenance tests (WS-01/WS-02, 5B, 5D) and the N-01 tests (5F, 5H) |
| `pytest -m slow` (scenario suite) | 22 passed |
| `scripts/run_demo.py` on the synthetic fallback | pass |
| Front ends: lint, types, vitest, builds | web 25 and console 36 tests passed |
| Playwright + axe end to end against a real server | 25 passed |
| `urjasetu benchmark --seeds 10` (21 presets × 10 burned seeds) | completed |
| `check_legacy_regression.py` STRUCTURE tier on the Linux benchmark | 11,547 checks, **0 structural faults**, reference unchanged |
| `validate_measurement_derivation.py` (derivation vs engine, paired invariants, R0 null control) | **PASS**: 210 pairs, 31,198 breach flags, 0 mismatches, 0 restoration mismatches, 0 null-control failures over 210 runs, worst unrounded error 1.4e-6 kWh |
| `summarise_paired_attribution.py`, 7 internal-consistency checks | all pass |

The 7 consistency checks are:
1. every one of the 32,144 records re-derives from its raw values;
2. the records cover every pair with an acted event;
3. every `pc_*` row key equals the records;
4. the observed S01/S02 counts equal the records;
5. the records reproduce the derivation totals;
6. the seed-clustered rates and CIs reproduce;
7. the benchmark and derivation fingerprints match.

**PARTIAL on Linux** (run, but the result is not the reference result by design):

- **Legacy regression VALUE tier.** It ran in REPORT-ONLY mode. 4,267 of 9,093 legacy values differ from the
  published reference.
  - Example: `delivered_kwh` differs in 134 of 210 rows, by up to 62.1 kWh.
  - The per-key diagnostics are in the artifact's `legacy_regression.json`.
  - The published figures are not reproduced on Linux.
- **Historical observed safety figures.** The check "historical observed figures unchanged" ran and FAILED on Linux;
  the workflow reports this rather than hiding it. On the same burned seeds, code and package versions, Linux gives:

  | Figure | Linux | Reference Mac |
  |---|---|---|
  | Acted events | 31,198 | 32,426 |
  | S01 violations | 78 | 98 |
  | S02 violations | 355 | 388 |
  | Events violating at both checkpoints | 19 | 22 |
  | Distinct violating events | 414 | 464 |
  | Outage-shortened events | 3,208 | 3,147 |
  | Outage-shortened violating events | 2 | 2 |

  This is a **material platform dependence of the simulated results**, not only of the legacy values. The forecast
  model's floats differ, so dispatch differs, and so do the counts. The measurement is consistent with itself on Linux:
  every internal check above passes. The published numbers belong to the reference platform alone (limitation 5).
- **Integration fixtures.** Three fixtures used a substitute seed on Linux, each with a warning:
  - a true reserve breach within the planner's SOC bias: seed 4253;
  - events violating at both checkpoints: seed 4243;
  - paired coverage: the outage feeder at seed 4252.

  Their assertions are unchanged.

**NOT RUN on Linux:**
- the strict, exact legacy regression (it is STRICT only on the reference Mac by design);
- `scripts/archive_evidence.py` and the verification of the archived evidence manifests (run only on the Mac: 6
  archives);
- the N-02 checks against this machine's real main checkout and worktree (on Linux, N-02 was exercised only through
  its tests' temporary git repositories);
- `scripts/measure_performance.py`, `make_benchmark_tables.py`, the real-data pipeline on real data, and the container.

No other operating system or architecture was run, Windows included. Linux on arm64 was not run either.

## 5. Limitations register (carried from Stage 5I, plus Stage 5J)

These are recorded here so they are not lost. None was removed or reworded to make it disappear.

1. **Linux, Stage 5I.** Stage 5I did not independently confirm Linux behaviour. Stage 5J's Linux coverage is in §4.4;
   anything not listed there as FULL is not verified on Linux.
2. **F-5 to F-13 remain deferred.** None was needed to unblock N-02, N-03 or Linux validation, so none was implemented.
3. **Schema-history `-2` wording (unresolved).** `BUNDLE_SCHEMA_HISTORY` in `provenance.py` and RUNNING.md describe
   `bundle-ws01-ws02-2` as having "no paired checkpoint attribution". The pre-fix Stage 5F output also carried `-2` and
   did include the paired sections, as the N-01 report addendum records. This is wording only: INV-14 rejects that output
   correctly. It is left unchanged because editing `provenance.py` would change the harness fingerprint recorded with
   the accepted evidence.
4. **Zero-deficit `capacity_kwh` tamper check.** The paired summary re-derives every class from the raw values in the
   records file. One edit is not caught by those semantic checks: changing `capacity_kwh` on a record whose deficits
   are zero. Such an edit does not change any reported figure. Any byte change to the records file is caught by the
   SHA-256 that the derivation report declares.
5. **Historical figures are benchmark-specific and platform-specific.** The observed safety figures (32,426 acted
   events; 98 S01, 388 S02; 464 distinct violating events; and the N-01 class counts) are validated only for the
   documented 21-preset × 10-burned-seed benchmark on the reference Mac. Stage 5J measured how much they move on
   Linux x86_64 with the same seeds, code and pins (§4.4): 31,198 acted events, 78 S01, 355 S02, 414 distinct
   violating events. They are SIMULATED model results, not real-world rates, and must not be generalised: not to
   other seeds, not to other platforms, not to the field.
6. **Stage 5J: legacy values are platform-specific.** On Linux the legacy values differ from the published reference,
   because forecast floats differ. The regression is REPORT-ONLY there by design (DEC-12). The published figures are
   reproducible exactly only on the pinned reference Mac.
7. **Stage 5J: test fixtures off the reference platform.** Off the reference Mac, some integration tests use a
   substitute seed (it is warned) so that their scenario exists. On the Mac they test exactly the scenarios they always
   did.
8. **Stage 5J: checkout boundary scope.** N-02 protects checkouts that git's own metadata links to this one. A separate
   clone of the repository is an unrelated directory to this checkout and is not protected by N-02. It is still
   protected by the ordinary protected-path rules for its own writes.

## 6. Reproduction

```bash
PYTHONPATH=$PWD/src .venv/bin/pytest                                   # 894 run by default: 893 pass, 1 skipped by design
PYTHONPATH=$PWD/src .venv/bin/pytest tests/lab/test_stage5j_n02_cross_checkout.py tests/lab/test_stage5j_n03_structural_regression.py
.venv/bin/urjasetu benchmark --seeds 10
.venv/bin/python scripts/check_legacy_regression.py runs/benchmarks/<UTC>-<hex>/benchmark.json
.venv/bin/python scripts/validate_measurement_derivation.py
.venv/bin/python scripts/summarise_paired_attribution.py --records runs/derivation_validation/<dir>/paired_checkpoint_records.jsonl.gz \
    --derivation runs/derivation_validation/<dir>/derivation_validation.json --benchmark runs/benchmarks/<dir>/benchmark.json
# Linux: push a change under the linux-evidence paths to a feature/** branch (GitHub accepts `gh workflow run linux-evidence`
# only once the workflow file is on the default branch), then download the `linux-evidence` artifact
```

## 7. Reference-Mac evidence and integrity (2026-12-10)

**Evidence run.** Run at `f9c2870` on the reference platform and archived in
`evidence/stage4-ws01-ws02/stage5j-hardening/20261210T045219Z-225ef148/`, which is added to `protected_paths.txt`.
- **Benchmark.** All 145,864 non-provenance values equal the accepted N-01 benchmark
  (`runs/benchmarks/20261209T180704Z-58000415`).
- **Two-tier regression.** STRICT: 11,547 structure checks, 9,093 values, 0 structural faults, 0 differences.
- **Derivation.** PASS.
- **Paired summary.** PASS on all 8 checks. The historical figures are unchanged: 32,426 acted events; 98 S01; 388
  S02; 22 both; 464 distinct violating; 3,147 outage-shortened, of which 2 are violating.

**Integrity.**
- The main checkout (`/Users/…/UrjaSetu`, branch `release/hackathon-submission`, `b662179`) has 0 status lines and 0
  stashes.
- `origin/main` (`87cd0a6`) and `origin/release/hackathon-submission` (`878e182`) were not touched.
- The 5 earlier evidence archives (148 files) verify against their manifests with 0 mismatches.
- Fingerprints: physics `895f4706…`, orchestration `b4b8c0f7…` and measurement `4816468c…` are unchanged. Only
  `harness_fp` changed (N-02).

**Commits, all pushed to `origin/feature/ws01-ws02-measurement-provenance`:**
- `4324270`: Linux portability of the scenario-dependent lab tests.
- `692782e`: exact preconditions of three Linux-fragile fixtures.
- `7242a07`: N-02, Checkpoint A.
- `5a1ce73`: N-01 paired-coverage search widened for Linux.
- `263002c`: N-01 outage test pinned to the forced event.
- `f9c2870`: N-03, Checkpoint B.
- `16ff5d1`: the Linux evidence workflow and the Mac evidence archive.
- This report: Checkpoint C.

No force-push, no history rewrite, no merge.
