# Stage 5M — final engineering closeout report

_2026-12-11. Branch `feature/ws01-ws02-measurement-provenance`. Every benchmark figure in this report is SIMULATED, on
SYNTHETIC data. Nothing was merged into `main`, deployed, published or submitted, and no history was rewritten._

## 1. Summary
Stage 5M implemented the three owner-authorised decisions, then closed out the engineering record:
- the canonical v2 time-of-day features are the default for new runs, and v1 is an explicit legacy mode;
- the macOS reference identity now includes the OS version and build, kept apart from platform and numerical environment;
- canonical profile `urjasetu-canonical-linux-amd64-2` measures, records and pins the mathematical library the process
  resolves.

Every decision is validated by tests and by the GitHub workflows. Historical evidence is unchanged and verifies. Three
product documents and this report complete the handoff (`docs/product/`).

**Final state.**
- Branch `feature/ws01-ws02-measurement-provenance`. Its head is the commit that adds this report (checkpoint D,
  directly after `e128ddd`). It is pushed, and `origin` points at it.
- Stage 5M commits:
  - `a66e064`: checkpoint A, the decisions;
  - `34172aa`: checkpoint B, the handoff;
  - `1b2c21d`: checkpoint C, the product and team documents;
  - `e128ddd`: checkpoint A2, the math-library pins;
  - checkpoint D: this report.
- Local tests at A2: 1,010 run, 1,009 pass, 1 skipped by design. `pytest -m slow` (checkpoint A): 22 pass.
- `main` was not touched (§11).

## 2. The three decisions

### 2.1 Decision 1 — canonical v2 features are the default; v1 is explicit legacy
| What | Where |
|---|---|
| `DEFAULT_VERSION = tod-harmonics-canonical-v2`; `HISTORICAL_VERSION = tod-harmonics-libm-v1` | `src/urjasetu/lab/time_features.py`, `config.py` |
| Presets and YAML specifications resolve to v2; a serialised **record** without the key is restored as v1 (`ScenarioConfig.from_record`), so no historical record is reinterpreted | `config.py`; `tests/lab/test_stage5l_time_features.py` |
| The CLI (`--harmonic-features`), the lab API (`forecast.harmonic_features` override) and the benchmark name the version they ran; a benchmark whose presets resolve to several versions is refused before any computation | `cli.py`, `api/app.py`; `tests/lab/test_stage5m_feature_default.py` |
| The served historical benchmark is labelled `benchmark-v1-libm-harmonics`, and the file is never modified | `api/app.py` `/benchmark` |
| Run identity: v1 and v2 runs never share a `run_id`. A v1 run keeps its historical serialisation and configuration hash, but the physics fingerprint covers `config.py`, `forecast.py` and `time_features.py`, so run identities changed once in Stage 5M: **historical run ids are not reproduced by the current code**, and no historical record is relabelled | `provenance.py`; `RUNNING.md` §Scenario lab |
| Workflows that reproduce historical v1 evidence ask for v1 explicitly | `.github/workflows/linux-evidence.yml` |

Validation:
- On the reference Mac, an explicit v1 benchmark (`runs/benchmarks/20261210T184930Z-011387b7`) is **STRICT** against the
  published `docs/results/benchmark.json`: 0 differences in 9,093 values; candidate identity `reference`.
- The default (v2) benchmark on the same Mac reproduces the archived Stage 5L Mac v2 benchmark exactly: 210/210 rows
  identical, content SHA-256 `a6676e9b…`.
- Regenerated benchmark tables equal the published ones, apart from the T6 heading.

### 2.2 Decision 2 — the macOS reference identity includes OS version and build
- Scheme `reference-identity-2` (`src/urjasetu/lab/provenance.py`) keeps three tiers apart:
  - **platform:** system, machine, Python;
  - **numerical environment:**
    - numpy 2.4.6, scipy 1.18.1, scikit-learn 1.7.2;
    - compiled-code hash `8d04a921…`;
    - math library `libsystem_m.dylib`, UUID `a3fb340f-3ed5-30f4-8b64-9d5860f64d35`;
    - no numeric runtime variables;
  - **OS build:** macOS 27.0.1, build 26A434, Darwin 27.0.0.
- `classify_identity` returns `reference`, `not reference` (each differing field named) or `unverifiable` (a field not
  recorded). Only `reference` permits STRICT historical value regression.

Validation:
- Tests cover 12 single-field identity mutations.
- Unrecorded fields are tested.
- Six archived run records, Mac and Linux, classify as expected.
- The published benchmark record is tested.

### 2.3 Decision 3 — canonical profile `-2` pins the mathematical library
- `canonical_env.math_library()` records what the process actually resolves for `sin`, `cos`, `exp` and `log`:
  - the providing object and its family and version;
  - whether it sits in a system directory and is the mapped file;
  - the SHA-256 of its bytes and the resolved implementation offsets;
  - any pinned numerical binary that defines the functions itself (ELF symbol tables);
  - whether numpy and Python's `math` agree with it bit for bit on a probe set.
- Paths are reduced to public basenames, so no personal paths are recorded.
- A missing, unreadable, substituted or unexpected library is a named mismatch.
- Profile `-2` refines `-1` and leaves every `-1` property unchanged. `-1` is kept in `PROFILES`. The archived Tier-1
  reference recorded `-1`; it is re-derived under its recorded profile, and its execution-profile hash `138031e0…`
  reproduces exactly. A candidate is evaluated under `-2`.
- The canonical image sets `URJASETU_CANONICAL_PROFILE=urjasetu-canonical-linux-amd64-2`.

**Checkpoint A2: values measured, not guessed.**
- At checkpoint A, profile `-2` recorded the math-library values without enforcing them.
- Checkpoint A's canonical run (GitHub run 48624199565) measured identical values in all six canonical processes, on
  four CPU models (AMD EPYC 7763, 9V45, 9V74; Intel Xeon 6973P-C):
  - `libm.so.6`, glibc 2.41, SHA-256 `6d567d53e895273ca14a1f9dc164fc6c8d39aed2f60aa46a733c2784228915f3`;
  - offsets `sin 0x81740`, `cos 0x81f50`, `exp 0x4f840`, `log 0x4f980`;
  - no other definers;
  - numpy and Python's `math` agreeing bit for bit on all 17,581 probe values.
- Checkpoint A2 pins these values and archives the run's manifests (`evidence/stage4-ws01-ws02/stage5m-math-library/`).
  A test checks that the pins equal every archived canonical manifest.

**Negative controls, all refused with named reasons:**
| Process | Named mismatches (under the pinned profile) |
|---|---|
| Container with a byte-altered `libm.so.6` copy first on `LD_LIBRARY_PATH` | `math_library.in_system_directory`, `math_library.sha256` |
| Container whose system `libm.so.6` is altered in place (new CI step in A2) | exactly `math_library.sha256` |
| Bare GitHub runner (glibc 2.43) | `libc`, `math_library.version`, `math_library.sha256`, `math_library.resolved_offsets` and, without the profile's variables, `math_library.numpy_agrees` (numpy's AVX-512 kernels) among others |
| `OMP_NUM_THREADS=4` container | thread settings only; the library matches |

**CI under the pinned profile** (run 48641979247, commit `e128ddd`, success):
- Every canonical process was canonical under the pinned `-2`, with execution profile `4e06fca6…`. That covers slots
  a–e and the A/B job, on AMD EPYC 7763, 9V45 and 9V74 and Intel Xeon Platinum 8573C; with the checkpoint-A run, five
  CPU models in all.
- The three v2 slots were Tier 1 STRICT again: 160,445 values, 0 differences.
- The two v1 slots equal the archived Stage 5J Linux benchmark on all 210 rows.
- The compare report passed.
- The new altered-in-place step was refused with exactly `math_library.sha256`.
- The bare runner (Intel Xeon Platinum 8370C, glibc 2.43) was refused on `math_library.version`, `sha256`,
  `resolved_offsets` and, by default, `numpy_agrees` (numpy agreed only on `cos` and `sin`).

## 3. Commit inventory (branch, oldest first, since `origin/main` `87cd0a6`)
54 commits, including the one that adds this report. The engineering milestones:

| Commit | Date | Milestone |
|---|---|---|
| `c0da3e3` | 2026-10-21 | Simulation core, forecasting, safety-gated dispatch, ledger, economics |
| `4dc6337` | 2026-11-03 | Scenario lab merged into the real-data pipeline |
| `5273457` | 2026-11-03 | Reserve fixes and the independent safety gate |
| `c970fc7` | 2026-11-03 | Final benchmark report (the published `docs/results/benchmark.json`) |
| `1760a21` | 2026-11-22 | Phone-first participation (Exotel behind a consent gate) |
| `878e182` | 2026-11-29 | Code-review fixes merged (pull request 9 of the team's private repository) |
| `88781e2` | 2026-12-02 | Stage 4 WS-01/WS-02: measurement, provenance, output safety; Stage 5B |
| `4e84814` | 2026-12-10 | Stage 5D/5F/5H: P1 remediation, N-01 paired attribution |
| `7242a07`, `f9c2870`, `4697d47` | 2026-12-10 | Stage 5J: N-02 output protection, N-03 two-tier legacy regression, closeout |
| `84226b3`, `ff58fce` | 2026-12-10 | Stage 5K: cross-platform divergence diagnosis and report |
| `d52303b`, `5d13871`, `86cc64b` | 2026-12-10 | Stage 5L: versioned features, canonical environment, canonical v2 benchmark |
| `a66e064` | 2026-12-11 | Stage 5M checkpoint A: the three decisions |
| `34172aa` | 2026-12-11 | Stage 5M checkpoint B: engineering handoff |
| `1b2c21d` | 2026-12-11 | Stage 5M checkpoint C: discovery brief, open-decision register, team onboarding |
| `e128ddd` | 2026-12-11 | Stage 5M checkpoint A2: math library pinned from measured CI values; evidence archive |
| (this commit) | 2026-12-11 | Stage 5M checkpoint D: this report; README links |

The full list: `git log --reverse origin/main..feature/ws01-ws02-measurement-provenance`.

## 4. Remote verification and CI
- **Remote.** `origin` is the team's private repository. Every checkpoint was pushed normally, after a
  fetch showed the branch only ahead of its remote. `git ls-remote` returned the local head each time. There was no
  divergence, force-push or rebase.
- **CI per Stage 5M commit** (GitHub Actions). Path filters decide which workflows run. A documentation-only push runs
  `ci` only, and `ci` cancels a superseded in-progress run of the same branch.

| Commit | `ci` | `linux-evidence` | `stage5l-canonical-benchmark` | `stage5l-cross-platform-features` |
|---|---|---|---|---|
| `a66e064` (A) | 48624199674 success | 48624199595 success | 48624199565 success | 48624199593 success |
| `34172aa` (B) | 48626534509 cancelled, superseded by C's run (same files plus two documents) | not triggered | not triggered | not triggered |
| `1b2c21d` (C) | 48627145131 success | not triggered | not triggered | not triggered |
| `e128ddd` (A2) | 48641979125 success | 48641979276 success | 48641979247 success | not triggered |

- The `ci` workflow runs ruff, mypy, pytest, the scenario suite, both front ends' lint and unit tests, the builds, and
  Playwright with axe.
- `stage5k-platform-diagnostics` is manual-only since Stage 5M and was not dispatched.
- The `ci` result for this report's own commit is recorded outside it: in the closing handoff, and on GitHub.

## 5. Evidence inventory
All 11 archives under `evidence/stage4-ws01-ws02/` were verified on 2026-12-11 with `safe_io.verify_manifest`: every
listed file is present and matches its SHA-256. The archives hold 979 tracked files: 968 listed files plus 11 manifests.
The first ten predate Stage 5M and are unchanged. The eleventh is new in Stage 5M (checkpoint A2).

| Archive | Files (incl. manifest) | `MANIFEST.json` SHA-256 | Verify |
|---|---|---|---|
| `g1-baseline/20261202T053135Z-1253d16b` | 24 | `7005d13ba164ed390af01ef0eed14fd64d43348c1a1563b480dbda7a1a57d80b` | ok |
| `stage5b-remediation/20261202T060530Z-3f466c67` | 24 | `f460f60097e93cf5621a5542b29db416974d3e5412ce51d61415c6d10bf984d4` | ok |
| `stage5d-p1-remediation/20261202T124500Z-315584f0` | 25 | `1c39081f05208d07047cff588b0db7d03c231f39dee5318f7c5bcaa5b7a107db` | ok |
| `n01-paired-attribution/20261209T152127Z-1150f3a6` | 31 | `85fecedce694629c38ca9b39094ac181cac935c42505faf874e1e9ada1d2cc50` | ok |
| `stage5h-n01-fixes/20261209T173247Z-41eddbf2` | 49 | `55b4bcf130631828ba3f1fa312a9ca2a0f1bbe2dbb59b38bd709dc19caec5018` | ok |
| `stage5j-hardening/20261210T045219Z-225ef148` | 12 | `d796ffc95e3c47b13b89fe410884201f5777ac475e1e2d61998d4b8c0d75688a` | ok |
| `stage5k-mac-reference/20261210T064151Z-377e151c` | 12 | `6c2b708305e1b24c9ef6d2e629e5e71fbe500aa0fe988afdb47bfa4fe72e5a0e` | ok |
| `stage5k-platform-divergence/20261210T105956Z-9a65fb71` | 583 | `8e8fa76b5576508790eb242f9bb79c7a5155a3b8cfe8762dc0552785097e79f5` | ok |
| `stage5l-mac-reference/20261210T123316Z-b194b29a` | 17 | `0962bc5d63f03e62224ff633a8f894a96d8653f37e13fc9dde1c22b2ae32105b` | ok |
| `stage5l-canonical-benchmark/20261210T153730Z-cb706b68` | 168 | `320c950929f4a1588b7c4647903e7e4cde2f33b3911af1428654d0f0e85920a9` | ok |
| `stage5m-math-library/20261210T203323Z-3e8df1b7` (new) | 34 | `70afec7d48ccff65bc1b5df6baecfe2d8ee9e9c221355ba3652258bf7165a886` | ok |

Key result files:
| File | SHA-256 |
|---|---|
| `docs/results/benchmark.json` (historical v1, reference Mac) | `d681869fb5db91b060525891cbf0f1d0602c42e966035447fe54242b29fbc6ee` |
| Tier-1 canonical v2 reference (`stage5l-canonical-benchmark/…/external__20261210T130521Z-66208a16__benchmark.json`) | `d4a26d7402b5302704cff6ec8d003f4a475d360e32cd707ea1630d73b9cd27ae` |

## 6. Historical preservation
- Since it was archived, no file under `evidence/` has been modified, deleted or renamed in any commit
  (`git log --diff-filter=MDR -- evidence/` is empty).
- `docs/results/benchmark.json` was last changed in `7d3d428` (2026-11-28), before Stage 4. Its SHA-256 is unchanged.
- Stage 5M modifies, deletes and renames nothing under `evidence/` or `docs/results/`:
  `git diff --diff-filter=MDR 86cc64b HEAD -- evidence/ docs/results/` is empty. Its only addition there is the new
  A2 archive (34 files), which is listed in `protected_paths.txt`.
- The A2 archive was first written from this checkout. The safe writer recorded the absolute output directory, a home
  path, in its `MANIFEST.json`. That copy was never committed: it was deleted and re-created from a temporary clone
  under `/tmp`, as the Stage 5K/5L archives were. The committed archive holds no personal path.
- Records written before Stage 5L carry no feature-version key and are still read as v1. Records written under profile
  `-1` are still judged under `-1`.

## 7. Reproduction status
| Result | Reproduces exactly | Verified |
|---|---|---|
| Historical v1 benchmark (published) | Reference Mac identity only (STRICT) | Stage 5M, explicit v1 run on the reference Mac: 0 differences in 9,093 values |
| Canonical v2 benchmark (Tier 1) | Canonical image, profile `-2` | Stage 5M: run 48624199565, slots a, b, c (profile `-2`), and the A2 run (pinned `-2`): 160,445 values, 0 differences |
| Stage 5J Linux v1 benchmark | Canonical image with v1 | Stage 5L, and both Stage 5M runs: slots d and e identical on all 210 rows |
| Mac v2 benchmark | Reference Mac | Stage 5M default run: 210/210 rows identical |
| v2 decisions | Canonical, native Linux x86_64 and arm64 | Stage 5L cross-platform workflow; re-run at Stage 5M checkpoint A (run 48624199593, success) |
| Other platforms | Report-only (Tier 3) | — |

## 8. Privacy findings
A scan of every tracked file on 2026-12-11 found no access token, key, credential or email address. In this public copy local account and host names
are replaced in the archived records (`ABOUT_THIS_COPY.md`).

## 9. Repository size and storage
| Measure | Value |
|---|---|
| Packed repository (`git count-objects -vH`, at A2) | 58.5 MiB packed, plus 0.4 MiB loose |
| Tracked files (at A2) | 1,334 (165.7 MiB uncompressed) |
| Of which `evidence/` | 979 files, 158.9 MiB (96%); the Stage 5M archive adds 34 files, 0.3 MiB |
| Largest blobs | Archived benchmark JSONs, about 4.5 MiB each |
| Git LFS | Not used; no `.gitattributes` |

**Recommendation (no migration performed):**
- The repository is comfortably within normal Git limits.
- Growth comes almost entirely from evidence archives, about 3–25 MiB each (one at 98 MiB uncompressed, the Stage 5K
  divergence traces).
- For future stages:
  - keep archives selective: one benchmark JSON per archive, traces compressed, as Stage 5K/5L already do;
  - consider a release asset or external artefact store, with its SHA-256 recorded in a committed manifest, for any
    archive above about 50 MiB;
  - do not move existing archives: their paths are cited by reports and tests.
- Moving to LFS would rewrite history or change paths, so it is not recommended.
- Observation only: `git count-objects` warns of stray metadata under the main checkout's `.git/worktrees/…/refs`. It was
  left untouched, because the main checkout is out of scope.

## 10. Outstanding limitations
- **Everything is simulated.** There is no device control, real household, real transformer data in the lab, or live
  phone use (handoff §C, §D).
- **Physical safety is unproven:**
  - EP-2/EP-3 are possibly unsafe;
  - EP-4's interface is unverified;
  - there are no hardware interlocks;
  - reserve breaches occur in simulation (handoff §F).
- **Economics:** resource value is negative in all 200 called-home seeds.
- **Forecast-model selection is statistically weak,** and the pipeline's forecast intervals under-cover.
- **Reproducibility limits:**
  - historical v1 values are STRICT only on the reference Mac identity;
  - GitHub macOS runners differ numerically;
  - other platforms are report-only.
- **Evidence is exploratory:**
  - burned seeds;
  - no pre-registered confirmatory study.
- **Security:** the server has no authentication and is for 127.0.0.1 only.
- **Ranked list of open issues:** handoff §J.
- **Open product decisions:** discovery brief §12.

## 11. Worktree and `main`
- **No new worktree.** This branch's checkout is the one existing worktree,
  `UrjaSetu-ws01-ws02`; `git worktree list` shows only it and the main checkout. The temporary `/tmp` clone used to
  write the A2 archive was a plain clone and was deleted.
- **Main checkout untouched.** `UrjaSetu`, on `release/hackathon-submission` at `b662179`, has no local changes.
- **`main` untouched.**
  - Remote `main` is `87cd0a6`, an ancestor of this branch: the branch is 0 commits behind it.
  - Local `main` (`a0e34fd`) is 20 commits behind `origin/main`, as it was before Stage 5M.
  - Nothing was merged into, pushed to or rebased onto `main`.
- **Nothing outward-facing.** No deployment, visibility or permission change, external submission or contact, force-push
  or history rewrite.
- **Clean worktree.** The checkpoint-D commit was made from a worktree whose only changes were this report and the
  README links. At the start of Stage 5M, `docs/product/` was the only untracked path; it is now committed. Caches,
  `runs/` and other generated outputs are git-ignored and were not committed. After the push, `git status` is clean and
  `HEAD` equals `origin/feature/ws01-ws02-measurement-provenance`; this is checked at closeout.
