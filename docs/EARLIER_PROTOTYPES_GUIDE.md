# Running the earlier prototypes

The product is the virtual power plant, and [`RUNNING.md`](../RUNNING.md) is all you need to run it. This guide is for the older engines, studies and
pages that stay in the repository. What each one was and how its test ended: [`EARLIER_WORK.md`](EARLIER_WORK.md).

Everything here is SYNTHETIC or SIMULATED unless you prepare the public datasets yourself. All commands and all paths in this file start at the
**repository root**, after the set-up in `RUNNING.md`. Where a page of the application says "see RUNNING.md, Phase 4" or similar, the section is here.

**Do not run a registered test again.** Commands with `holdout` or `confirmatory` in the name refuse to run, because their result is published.

- [Reliability investigation workbench (the product before the virtual power plant; SYNTHETIC fixture)](#reliability-investigation-workbench-the-product-before-the-virtual-power-plant-synthetic-fixture)
- [Real-data pipeline](#real-data-pipeline)
- [Scenario lab](#scenario-lab)
- [Flex lab v1 (Phase 2 prototype, FROZEN: renewable-gap-aware charging coordination)](#flex-lab-v1-phase-2-prototype-frozen-renewable-gap-aware-charging-coordination)
- [Flex v2 (Phase 2 advisory-first validation: voluntary advisory curtailment under realistic shedding)](#flex-v2-phase-2-advisory-first-validation-voluntary-advisory-curtailment-under-realistic-shedding)
- [Phase 3 (viability rescue: diagnosis of the frozen v2 advisory, flex-3.0 and the protocol-v3 gate)](#phase-3-viability-rescue-diagnosis-of-the-frozen-v2-advisory-flex-30-and-the-protocol-v3-gate)
- [Phase 4 (transformer stress prioritisation: flex-4.0 and the protocol-v4 gate)](#phase-4-transformer-stress-prioritisation-flex-40-and-the-protocol-v4-gate)
- [Phase 5 (demand intelligence validation: di-5.0 and protocol-v5)](#phase-5-demand-intelligence-validation-di-50-and-protocol-v5)
- [Notifications](#notifications)
- [Real data (optional)](#real-data-optional)
- [Test inventory and history](#test-inventory-and-history)
- [Layout of the whole repository, file by file](#layout-of-the-whole-repository-file-by-file)

## Reliability investigation workbench (the product before the virtual power plant; SYNTHETIC fixture)
**Known faults:** its order and its "No recent interruption" can mislead when readings are missing ([details](EARLIER_WORK.md#known-faults-in-the-reliability-workbench)).

Open `/workbench` after `make serve`. It needs no data download, credentials or network access: the fixture is
generated in memory from seed 20261224 in the Prayas ESMI v2.0 minute-wise layout (16 SYNTHETIC premises, 35 days,
2025 dates on purpose). Real ESMI data is listed as `NOT_OBTAINED` and is refused with 409.

```bash
make inv-demo     # offline, deterministic: AS_OF=2025-06-30 LOOKBACK=28 BUDGET=3 by default
```
`make inv-demo` writes a new directory `runs/investigate/<UTC>-<hex>/` (git-ignored, never overwritten) with
`report.json`, `queue.csv` and `MANIFEST.json`. The manifest holds the label, parameters, `content_sha256`,
provenance, git and environment. It prints a JSON summary with the queue, the abstentions and the retrospective hits.
Two runs with the same parameters give the same `content_sha256`. It exits 2 on an invalid as-of, lookback or budget.
The as-of choices are the five Mondays from 2025-06-09 to 2025-07-07. The last has no following week in the data, so
it has no retrospective check. The lookback is 7, 14 or 28 days and must not reach before 2025-06-02. The budget is 1
to 8.

```bash
make serve                        # in one terminal
make inv-screenshots              # in another; PORT=8010 if the server uses another port
```
`make inv-screenshots` (Node and Playwright's Chromium; it refuses a non-local base URL) resets the demo before and
after. It writes 16 screenshots, a `README.md` index (commit, clean-tree flag, engine, fingerprint, seed, data hash)
and `UrjaSetu_Workbench_Screenshots.zip` to `deliverables/workbench/`, which is git-ignored. Set `PW_CHROMIUM` to a
Chromium binary when the installed Playwright browser does not match.

```bash
PYTHONPATH=src .venv/bin/python scripts/capture_workbench_fixture.py > web/src/test/workbench-fixture.json
```
This regenerates the web unit-test fixture after an API change. It prints to stdout only, because `web/src` is a
protected path for writers.

Operator reviews are kept in memory, at most 500, and cleared by **Reset demo** (`POST /api/investigate/reset`) or a
restart. Why it was built: `docs/workbench/00_PRODUCT_DECISION.md`.

## Real-data pipeline
```bash
make demo           # = python scripts/run_demo.py
```
Pipeline: load history -> quantile forecast (P10/P50/P90); day-ahead prices -> grid-stress hours; forecast + stress ->
daily target plan; outage history -> next-3h risk classifier; outage series -> battery energy balance ->
safety-constrained dispatch (high-risk households excluded) -> independent safety gate -> report.

The demo uses real data if it has been prepared (below) and otherwise falls back to synthetic data, so it works
from a clean checkout. The first line of the report states what was used. To force a source:
```bash
.venv/bin/python scripts/run_demo.py --load synthetic --outages synthetic --prices none
```
Each demo run writes into a NEW directory `out/demo/<UTC>-<hex>/` (git-ignored): `dispatch_run.csv`,
`dispatch_run.json` (every household decision with its reason) and `run_report.txt`, each with a SHA-256 sidecar
`<name>.MANIFEST.json`. Nothing is ever overwritten. The fleet, its batteries and dispatch are always SIMULATED,
whatever the data source.

The demo also writes `notifications.jsonl` into the same directory: every call and text the run would send, each
marked "not sent". It never holds a phone number. Other scripts and the API add these, none of them with a phone number:
- `out/replies.jsonl` — every keypress the API received, marked `simulated` (console) or `real` (live call); append-only
- `out/notifications_live.jsonl` — every live send attempt from `scripts/notify_send.py`; append-only
- `out/notify/<UTC>-<hex>/notification_send_dry_run.jsonl` — what `scripts/notify_send.py` would have sent, when not live
- `out/dlt_templates/<UTC>-<hex>/dlt_templates.csv` — SMS templates for the DLT portal, from `scripts/export_dlt_templates.py`

### Pipeline API (same server)
Every response includes `sources`, which says what is real and what is simulated.

| Endpoint | Returns |
| --- | --- |
| `GET /api/overview` | Period, totals, exclusion counts, model metrics, safety settings, safety-gate summary |
| `GET /api/safety` | Every veto by the independent gate, and every call that ended below reserve on true (simulated) charge |
| `GET /api/forecast` | Hourly P10/P50/P90 and actual load, threshold, metrics |
| `GET /api/grid-stress` | Hourly price, threshold and stress flag |
| `GET /api/timeline` | Every hour with every home's status, used by the console |
| `GET /api/measurement` | Savings measurement for this run and the method test (null without per-home meters) |
| `GET /api/reliability` | Year-long reliability study (null until the study script has been run) |
| `GET /api/feeder-twin` | Year-long power flow on an assumed feeder (null until the twin script has been run) |
| `GET /api/targeting` | Real ESMI locations ranked by poor evening supply (null until the voltage script has been run) |
| `GET /api/value-streams` | What might pay for backup-first, per outage record, on planning values (null without the study and prices) |
| `GET /api/settlement` | Indicative credits, per-event ledger and unit economics (null without prices) |
| `GET /api/fleet`, `GET /api/fleet/state/{timestep}` | Households and zones; SOC, telemetry, outage flag and risk (timestep 0-71) |
| `GET /api/dispatch/rounds`, `GET /api/dispatch/rounds/{timestep}` | Each round: target, delivered, drivers, selected households, the reason for every household |
| `GET /api/notifications` | What each home would hear and read, in English, Hindi and Marathi, with any reply (`?household_id=`). Sends nothing |
| `GET /api/notify/replies` | Every reply so far, and `run_version`, which changes each time dispatch reruns |
| `POST /api/notify/replies` | A SIMULATED keypress, e.g. `{"household_id": "hh_006", "event_at": "2019-06-28T21:00:00", "choice": "skip"}`. Reruns dispatch (about 12 s on real data); a burst of replies shares one rerun |
| `GET /api/notify/exotel/prompt` | What the Exotel flow's Gather step reads out (`?key=&CallSid=`). Only for calls placed here |
| `GET /api/notify/exotel/keypress` | The flow's Passthru step: a real keypress (`?key=&CallSid=&digits=`). 200 recorded, 302 not. 503 until `URJASETU_WEBHOOK_SECRET` is set |
| `POST /api/runs` | Rerun on chosen sources, e.g. `{"load": "synthetic", "outages": "synthetic", "prices": "none"}` |

No endpoint places a call, sends a text or switches a device. Replies are kept in memory and cleared when the API restarts.
Settlement figures are indicative, and no money moves.

Safety-gate demonstration (fault injection: the engine is broken on purpose and the real gate vetoes every unsafe call):
```bash
.venv/bin/python scripts/demo_safety_gate.py
```

## Scenario lab
```bash
make lab-run PRESET=weak_transformers     # one paired run -> a NEW dir runs/<run_id>/<UTC>-<hex>/ (bundle.json, CSVs, report.html, MANIFEST.json)
make benchmark                            # 10 seeds x 21 presets -> a NEW dir runs/benchmarks/<UTC>-<hex>/benchmark.json (a few minutes)
.venv/bin/urjasetu suite                  # every preset once, expected behaviour + invariants -> runs/suites/<UTC>-<hex>/scenario_suite.{json,md}
                                          # (all three run the canonical v2 features by default since Stage 5M; each prints a `features` line)
.venv/bin/urjasetu benchmark --seeds 10 --harmonic-features tod-harmonics-libm-v1   # the historical v1 features
                                          # (explicit legacy mode: reproduces docs/results/benchmark.json on the reference Mac)
.venv/bin/urjasetu list                   # presets
.venv/bin/urjasetu validate runs/<run_id>/<UTC>-<hex>/bundle.json
.venv/bin/python scripts/check_legacy_regression.py runs/benchmarks/<UTC>-<hex>/benchmark.json   # two-tier legacy regression (structure + values)
.venv/bin/python scripts/validate_measurement_derivation.py [--harmonic-features V]   # post-hoc derivation vs engine +
                                          # R0 null control (burned seeds); default: each preset's own version (v2)
                                          # -> runs/derivation_validation/<UTC>-<hex>/{derivation_validation.json, paired_checkpoint_records.jsonl.gz}
.venv/bin/python scripts/summarise_paired_attribution.py --records R.jsonl.gz --derivation D.json --benchmark B.json
                                          # re-derives the N-01 paired summary from the records alone -> runs/paired_attribution_summary/<UTC>-<hex>/
.venv/bin/python scripts/archive_evidence.py --series S --label L --notes notes.md SRC...   # durable evidence archive
.venv/bin/python scripts/stage5k_platform_trace.py {fingerprint|kernels|trace|compare} ...  # Stage 5K cross-platform diagnostics
                                          # (non-production) -> runs/stage5k_diagnostics/<UTC>-<hex>/
.venv/bin/python scripts/stage5k_divergence_analysis.py {reconcile|replay-ops|sensitivity} ...  # Stage 5K analysis
                                          # -> runs/stage5k_analysis/<UTC>-<hex>/
.venv/bin/python scripts/stage5l_features.py {derive|fixture|compare} ...   # Stage 5L feature derivation and
                                          # cross-platform feature fixture (non-production) -> runs/stage5l_features/<UTC>-<hex>/
.venv/bin/python scripts/stage5l_ab.py trace --harmonic-features V [Stage 5K trace options]   # the 5K tracer with one
                                          # feature version -> runs/stage5k_diagnostics/<UTC>-<hex>/
.venv/bin/python scripts/stage5l_ab.py ab --pairs all       # v1 vs v2 in one process, one World per pair: forecasts,
                                          # selection robustness, decisions (about 8 min) -> runs/stage5l_ab/<UTC>-<hex>/
.venv/bin/python scripts/stage5l_ab.py summary --dirs D ... # aggregates ab outputs
.venv/bin/python scripts/stage5l_canonical_env.py manifest [--require-canonical]   # environment manifest + profile check
.venv/bin/python scripts/stage5l_canonical_env.py compare --benchmarks L=B.json ... [--reference L=R.json ...]
                                          # platform compatibility report -> runs/stage5l_canonical_env/<UTC>-<hex>/
.venv/bin/python scripts/check_canonical_regression.py B.json   # Tier-1 STRICT check of a canonical v2 benchmark
                                          # against the archived, pinned canonical reference
                                          # -> runs/regression_canonical/<UTC>-<hex>/
```
**Time-of-day feature versions (Stage 5L; default changed in Stage 5M).** The forecast's six sin/cos time-of-day
features (`forecast.feature_rows` columns 7..12) come from `src/urjasetu/lab/time_features.py`, chosen by
`forecast.harmonic_features` (also `--harmonic-features` on `urjasetu run`, `benchmark` and `suite`, or the lab API's
`overrides`):
- `tod-harmonics-canonical-v2` (**the default for every new run since Stage 5M**: presets, `--config` files without the
  key, the CLI, the suite, the lab API and the derivation script): a fixed 96 x 6 table of binary64 constants. The quarter wave sin(k*pi/48), k = 0..24,
  is written as correctly rounded hexadecimal literals and every other value follows by exact symmetry, so the table is
  bit-identical on every platform (SHA-256 `fd59beeb...cb3b`, checked when the module is imported) and each column has
  exactly its mathematical 49, 25 or 17 distinct values. The values are deterministic floating-point approximations,
  not exact irrational numbers. A v2 configuration always carries the key, so it has its own `config_hash` and
  `run_id`.
- `tod-harmonics-libm-v1` (**explicit legacy mode** since Stage 5M; it runs only when requested): the historical
  `np.sin`/`np.cos` evaluation, verbatim; its last bits follow the platform's libm (Stage 5K). It is omitted when a
  configuration is serialised, so every historical configuration and its `config_hash` are unchanged. A SERIALISED
  configuration (a bundle's `config`, a `config.json` written next to a bundle) without the key is therefore v1:
  `ScenarioConfig.from_record` restores it as v1 (the lab API uses it), never as the new default. A scenario
  SPECIFICATION without the key (a preset, a YAML given to `--config`) runs v2; to re-run a historical configuration,
  add `--harmonic-features tod-harmonics-libm-v1`. Run identities of new runs changed once in Stage 5M (the physics
  fingerprint covers `config.py`, `forecast.py` and `time_features.py`); historical run ids are not reproduced by the
  current code, and no historical record is relabelled.
Every command that runs the engine prints the version it ran (`features ... (default for new runs)` or
`(historical v1, explicit legacy mode)`); the lab API returns it with each run (`forecast_harmonic_features`), reports
the default in `/api/lab/health` (`forecast_harmonic_features_default`) and labels the served historical benchmark
(`served_benchmark_identity`: benchmark-v1). `urjasetu benchmark` refuses presets that resolve to more than one version.
`feature_rows` and `ForecastResult` take the version as a required argument, so nothing below the configuration can pick
one silently. The real-data pipeline's LightGBM forecast (`src/urjasetu/forecast.py`) has its own hour-of-day sin/cos
features, outside this versioning, and is unchanged.
Bundles record `meta.versions.forecast_harmonic_features` and its table SHA-256. Benchmarks record
`provenance.forecast_harmonic_features`, its SHA-256 and `benchmark_version` (`benchmark-v1-libm-harmonics` or
`benchmark-v2-canonical-harmonics`); a benchmark without these keys predates Stage 5L and is v1. The suite output records
`forecast_harmonic_features`. `scripts/stage5l_features.py derive` re-derives the table independently (two
high-precision methods, stdlib `decimal`); `fixture` records this platform's tables, hashes, counts, symmetry checks,
fresh-process stability and the feature matrix; `compare` checks fixtures from several platforms bit for bit.
`check_legacy_regression.py` checks a candidate in two tiers (Stage 5J, N-03). STRUCTURE fails with exit 1 on every
platform: malformed JSON (NaN/Infinity tokens, duplicate keys, a non-object top level) or an unreadable file; a changed
experimental design (`base_seed`, `seeds_per_preset`, the preset set, a preset's `seeds` or `description`, the row seed
order); a missing historical metric (any of the 21 legacy row keys, `seed`, `verdict`, a legacy statistic or statistic
field); a changed JSON type (an integer count must stay an integer, `ci95_mean` a two-element list); a verdict outside
`NET BENEFIT`/`NET HARM`/`NO MATERIAL CHANGE` or verdict counts that do not add up to the rows; a note that no longer says
SIMULATED; and any new key that is not an approved extension (`APPROVED_ROW_EXTENSIONS`, `safety_uncertainty`), or an
approved extension whose value is not a finite number or null. VALUES (every legacy row value and verdict, every legacy
statistic and the verdict counts; zero tolerance, compared as parsed numbers, so formatting cannot matter) are STRICT
(exit 1 on any difference) only on the pinned reference identity (`provenance.REFERENCE_IDENTITY`, scheme
`reference-identity-2` since Stage 5M, three tiers: PLATFORM macOS arm64 and Python 3.12; NUMERICAL ENVIRONMENT numpy
2.4.6, scipy 1.18.1, scikit-learn 1.7.2, the SHA-256 of the installed numerical packages' compiled code, the math library
(`libsystem_m.dylib` and its image UUID) and no numeric runtime variable set (`OMP_*`, `OPENBLAS_*`, `MKL_*`, `VECLIB_*`,
`NPY_*`, `GOMP_*`, `BLIS_*`); OS BUILD macOS 27.0.1, build 26A434, kernel 27.0.0). The interpreter must match every field;
the candidate's own record is re-classified under the same policy (`provenance.classify_identity`): a recorded field
that differs rules STRICT out, a field an older record does not carry is "not recorded", never assumed to match. Under
this policy GitHub's macOS arm64 runners (identical wheels, different OS builds, numerically different in Stage 5K) are no
longer the reference. Verified in Stage 5M (2026-12-10 UTC) on the reference Mac: a full `--harmonic-features tod-harmonics-libm-v1`
benchmark is STRICT-exact against `docs/results/benchmark.json` (0 differences in 9093 values). Elsewhere they are
REPORT-ONLY: every difference is still counted,
summarised per key (count, max absolute and relative difference) and saved, and the report says so. `provenance` and the
text of `note` are the only keys not compared, and the report names them. The same platform policy applies to the
legacy-projection tests; the pytest header line `legacy regression platform:` states which mode ran.
Stage 5L: the reference is a benchmark-v1 file. A candidate whose `provenance.forecast_harmonic_features` is not
`tod-harmonics-libm-v1` is refused (exit 2, nothing written) unless `--cross-version` is given, which compares it
REPORT-ONLY on every platform (mode `CROSS-VERSION REPORT-ONLY`). `validate_measurement_derivation.py
--harmonic-features V` runs every preset with that version and records it; `summarise_paired_attribution.py` checks that
the benchmark and the derivation used the same version and checks the historical observed figures only for a v1
benchmark (for another version it reports them with a note).

**Canonical benchmark environment and validation tiers (Stage 5L; profile `-2` since Stage 5M).** The execution profile
`urjasetu-canonical-linux-amd64-2` (`src/urjasetu/lab/canonical_env.py`) is the Stage 5L profile `-1` plus the math
library: the process resolves `sin`, `cos`, `exp` and `log` at run time (`dladdr` on the address the dynamic linker
bound) and the manifest records the real file behind them (base name only), its SHA-256 and size, its glibc release, each
function's implementation offset, whether the file is mapped into the process, every libm-like object mapped, which
numerical binaries import or define these functions (ELF dynamic symbols), and whether numpy and Python's `math` agree
with the library bit for bit on a fixed probe set. A missing, unreadable, unattributable or relocated library (outside
the system directories, e.g. through `LD_LIBRARY_PATH`) is a named mismatch. Since Stage 5M checkpoint A2 the profile
pins what every canonical process of GitHub run 48624199565 measured, identically on AMD EPYC 7763, 9V45 and 9V74 and
Intel Xeon 6973P-C (archived in `evidence/stage4-ws01-ws02/stage5m-math-library/`): `libm.so.6` of glibc 2.41, SHA-256
`6d567d53e895273ca14a1f9dc164fc6c8d39aed2f60aa46a733c2784228915f3`, the same implementation offset for each function, no
pinned numerical binary defining the functions itself (all import them), and numpy and Python's `math` agreeing with the
library on all four. A value the profile leaves as `None` would be recorded, not enforced; none is left. `-1` stays defined
(`canonical_env.PROFILES`): a Stage 5L manifest is re-derived under `-1`, the profile it recorded, never relabelled `-2`,
and `check_canonical_regression.py` re-derives its reference that way (the reference must be canonical under its own
profile, and that profile must be the current one or the one it refines). Profile `-1` is: `python:3.12-slim` pinned by its
linux/amd64 manifest digest (Debian trixie, glibc 2.41, CPython 3.12.16); the lab's whole runtime closure as wheels
pinned by version and PyPI SHA-256 (`docker/canonical-requirements.txt`, `pip --require-hashes --only-binary=:all:`);
`NPY_DISABLE_CPU_FEATURES="X86_V4 AVX512_ICL AVX512_SPR"` (numpy's `X86_V3` AVX2/FMA kernels on every x86_64 CPU),
`OPENBLAS_CORETYPE=Haswell`, one OpenBLAS and one OpenMP thread, `PYTHONHASHSEED=0`; and a CPU with the x86-64-v3
instructions. A Docker image or a `linux/amd64` label alone is not the pin: `profile_status` checks every property in the
RUNNING process (libc, Python, packages, numpy dispatch in use, CPU flags, OpenBLAS kernel and threads, OpenMP threads,
environment, image digest, and the SHA-256 of the wheels' compiled numerical code, pinned at checkpoint C) and names
every mismatch; the CPU model is recorded, not pinned. Every `urjasetu benchmark`
records `provenance.numerical_environment` (the manifest: OS and kernel, CPU model and flags, Python, packages, numpy
build and SIMD dispatch, thread pools, numerical environment variables, SHA-256 of the compiled numerical code, the
feature tables, code fingerprints) and `provenance.numerical_profile` (the status). It is provenance of SIMULATED runs;
the deployment architecture is not decided by it. Profile `-1` was validated in GitHub run 48550246147: three canonical v2 benchmarks
(AMD EPYC 7763 twice, AMD EPYC 9V45) gave identical content, now the archived reference; two canonical v1 benchmarks
(EPYC 9V45, EPYC 7763) equal the archived Stage 5J Linux benchmark; the bare runner and a container with
`OMP_NUM_THREADS=4` are reported not canonical, by name.
```bash
docker build --platform linux/amd64 -f docker/canonical-benchmark.Dockerfile -t urjasetu-canonical:1 docker
docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" -v "$PWD:/work" urjasetu-canonical:1 \
  python scripts/stage5l_canonical_env.py manifest --require-canonical
docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" -v "$PWD:/work" urjasetu-canonical:1 \
  python -m urjasetu.lab.cli benchmark --seeds 10 --harmonic-features tod-harmonics-canonical-v2
```
The source tree is mounted at `/work`, not baked into the image. On an arm64 Mac the image runs under emulation and is
then NOT canonical (the profile check says so); use an x86_64 host or the workflow. Validation tiers: Tier 1
(canonical) - exact feature bits, a repeatable benchmark and `check_canonical_regression.py` STRICT, in the canonical
profile only, re-derived from the candidate's own manifest; Tier 2 (cross-platform) - exact canonical features,
structural compatibility, identical decisions given frozen forecasts; Tier 3 (native) - residual differences reported,
never hidden. The historical reference-Mac benchmark (`docs/results/benchmark.json`, benchmark-v1) stays its own
immutable reference with its own checker.

**Output safety (Stage 4 v1.3, REQ-PROV-04; Stage 5B).** Every file-writing call in `src/` and `scripts/` goes through
`src/urjasetu/lab/safe_io.py` (a test scans the repository for raw writes). Results are never overwritten:
- directories (`urjasetu run`/`benchmark`/`suite`, the lab API's saved runs, the demo, the performance, table,
  regression, validation and evidence scripts) are staged as hidden `.partial-*` directories, completed with a
  `MANIFEST.json` (`"complete": true`, SHA-256 of every file) and published with one rename; a failure removes the
  staging directory, and readers ignore any attempt whose manifest is missing, incomplete or does not match;
- single files (an explicit `--out`, `reporting.export_csv/json`, `prepare_*`, `validate_measurement`,
  `run_reliability_study`, `run_feeder_twin`) are published with an exclusive hard link plus a
  `<name>.MANIFEST.json` sidecar. **Derived data files in `data/` are never overwritten: move the old file aside to
  regenerate it.**
- runtime logs (`out/replies.jsonl`, `out/notifications_live.jsonl`) are append-only, and a log path with more than one
  hard link is refused (it could alias a protected file); the Exotel call registry (`data/notify/exotel_calls.json`) is
  runtime state, replaced atomically.
- a single file whose `.MANIFEST.json` sidecar cannot be written is removed again: no result without its manifest.
Every target inside a protected path is refused: `docs/`, `submission/`, `scenarios/`, `src/`, `tests/`, top-level docs
and build files, and everything in `protected_paths.txt` (including each evidence archive). The check compares
case-folded real paths AND filesystem identity (device, inode) of the target and every ancestor, and directories are
created relative to verified descriptors, so `..`, symlinks, case variants (`DOCS/`) and a component swapped after the
check are refused, and a refused request creates nothing. There is **no overwrite or force option and no environment
bypass**.
**Checkout boundary (Stage 5J, N-02).** One repository can have several checkouts (the main checkout and `git worktree`
checkouts). A write launched from one checkout may go into that checkout (outside its protected paths) or outside every
checkout of the repository; it is refused anywhere inside ANOTHER checkout (protected or not, e.g. the main checkout's
`docs/results/` or `runs/`) and inside the repository's git directory. The checkouts are read from git's own metadata
(`safe_io.checkout_boundary`: the `.git` file, `commondir`, `worktrees/*/gitdir`; no `git` process, no fixed paths); the
deepest checkout containing a target owns it (by real path and by filesystem identity), so nested worktrees, symlinks
(including a symlinked `runs/`), relative paths taken from another checkout's directory and case variants are handled. If
a `.git` exists but cannot be resolved, every write is refused (`RepositoryIdentityError`, fail closed); a tree with no
`.git` (an installed copy, the container image) is its own boundary. The published `docs/results/benchmark.json` is never regenerated in place; publishing a new result is a
separate, reviewed, manual step that adds a new file.

**Run identity and provenance.** `run_id` = `run_` + SHA-256(scheme | canonical config | synth version | gate version |
`physics_fp` | `orchestration_fp` | `measurement_fp`)[:32]; presentation-only changes (`harness_fp`) never change it.
Bundles carry all four fingerprints and the legacy 12-hex `code_fingerprint` in `meta.versions`, plus
`meta.artifact_id` = `art_` + SHA-256(scheme | run_id | `harness_fp` | bundle schema)[:32]: the identity of the
persisted ARTIFACT. The lab API caches and re-reads bundles by `artifact_id`, so a harness or schema change can never
serve a stale bundle (it recomputes instead). Benchmark files add an invocation record (`started_utc` captured at the
start, git commit and dirty state, package versions, platform and reference-platform status). Module classification and
the import graph: [`docs/provenance/FINGERPRINT_DEPENDENCY_REVIEW.md`](provenance/FINGERPRINT_DEPENDENCY_REVIEW.md).

**New measurement (SIMULATED).** Bundles gain `measurement` (by-group outcomes, participant burden and harm, battery
discharge split, backup deficit, import decomposition, post-event and post-restoration windows, derivation validation)
and `safety_measurement` (S01–S11: event-end and EP-1 overrun violations, restoration-ramp exposure, paired
programme-associated below-reserve exposure with HEURISTIC state labels, depth, duration, cut-off episodes, rates with
numerators and denominators by mechanism × chemistry). The PRIMARY safety rate `viol_per_1000_acted` counts DISTINCT
acted home-events that end below reserve at event end (S01) OR at the end of the EP-1 overrun that follows the same
event (S02); S01-only, S02-only and both are reported next to it. Events shortened by an outage (ended by mains
loss, or overrun cut short by an outage) are included as OBSERVED exposure and also counted separately. How each
violation relates to the programme is MEASURED (`safety_measurement.paired_checkpoints`, Stage 5F): at every S01/S02
checkpoint the UrjaSetu SOC is compared with the matched baseline SOC for the same home, block and reserve and classed
as paired programme-associated exposure (only UrjaSetu below reserve), shared exposure (both below), paired improvement
(only the baseline below), neither, or unclassifiable, with the continuous deficit difference and the grid state of both
runs. These are synthetic model comparisons, not real-world causal estimates. Each bundle's `paired_checkpoints` holds
`total` and `strata` (mechanism × chemistry: checkpoint counts by class, severity split of shared exposure, deficit
sums in SOC fraction and kWh, grid relation at the checkpoint block and the preceding block, outage-shortened
checkpoints, unclassifiable reasons; event totals counting each home-event once, with class signatures) and
`records` (one per checkpoint: both SOC values, the reserve, `capacity_kwh` = the kWh basis, both runs' grid state,
the class, deficits, margins and severity). Comparability is CHECKED, not assumed (Stage 5H): the baseline side's
household descriptors and reserve are derived from the baseline World alone and carry the baseline run's own
starting energy; any difference for a home makes its checkpoints UNCLASSIFIABLE with the reason. The post-event window (M-E09) starts at
the block immediately after the last event-delivery block. Definitions:
[`docs/provenance/SPEC_CLARIFICATIONS_STAGE5D.md`](provenance/SPEC_CLARIFICATIONS_STAGE5D.md). Benchmark rows gain `m_*` and `s0*`/`s1*` keys and
76 `pc_*` keys (paired checkpoint counts per pair: `pc_s01_*`/`pc_s02_*` eligible, valid, unclassifiable, the four
classes, shared severity split, deficit-difference sum in SOC fraction, outage-shortened checkpoints by class and grid
relations; `pc_events_*` event totals; `pc_<EPn>_<LA|LFP>_events_{ppa,shared,improved}`), and
each preset gains `safety_uncertainty` (S11: seed-cluster bootstrap, ICC design effect, zero-count bounds; each stratum
also carries `paired_programme_associated_events`: per-seed counts, the ratio-of-sums rate per 1,000 acted events,
its seed-cluster bootstrap CI and design effect, plus shared and improvement event counts); the 21 legacy
keys and their statistics are unchanged. Unserved energy is reported on two named bases: `household_*` (simulated
homes; reconciles with `unserved_kwh`) and `feeder_*_incl_nonres` (per-DT engine record, includes non-residential
load on a de-energised DT). A bundle or benchmark without S02/S04 exposure is refused before writing (INV-14); so is
one without the paired attribution (`safety_measurement.paired_checkpoints` with `total` and `records` in a bundle;
the `pc_*` row keys in a benchmark), and one whose bundle schema (`meta.bundle_schema`, or
`provenance.invocation.versions.bundle_schema` in a benchmark) is not the current `bundle-ws01-ws02-3`. An older
schema (`bundle-ws01-ws02-2`: G1/5B/5D, no paired attribution), an unknown one and a missing one are each rejected
with a distinct reason (`provenance.BUNDLE_SCHEMA_HISTORY`). The legacy `urjasetu validate` is unchanged.

**Paired records and their summary (Stage 5H).** `validate_measurement_derivation.py` also writes
`paired_checkpoint_records.jsonl.gz` (gzip with mtime 0 of JSON Lines, keys sorted; one line per S01/S02 checkpoint of
every pair, with `preset` and `seed`) and records its count and uncompressed SHA-256 in
`paired_checkpoints_all_pairs.records_file`. `summarise_paired_attribution.py` reads only that file, the derivation
JSON and a `benchmark.json` of the same code: it re-classifies every checkpoint from its raw values without importing
`paired_checkpoints`, re-aggregates all totals, checks them against the derivation totals (all pairs, per preset, per
stratum), every `pc_*` key and the observed S01/S02 counts of every benchmark row, the historical observed figures
(for the 21-preset burned-seed benchmark) and each preset's paired `safety_uncertainty`, then writes a deterministic
`paired_attribution_summary.json` (same inputs, same bytes) and `invocation.json`. Exit 1 on any failed check.

**Evidence.** This copy holds only the 30 archived records that the tests read (`evidence/PUBLIC_COPY.json`). The other archives named here are in the
team's working repository. Verification evidence that must survive `make clean` lives in `evidence/<series>/<label>/<UTC>-<hex>/`
(tracked, not git-ignored), each archive listed in `protected_paths.txt` once created. Stage 4 WS-01/WS-02:
`evidence/stage4-ws01-ws02/g1-baseline/` (the G1 runs), `evidence/stage4-ws01-ws02/stage5b-remediation/` and
`evidence/stage4-ws01-ws02/stage5d-p1-remediation/`, `evidence/stage4-ws01-ws02/n01-paired-attribution/` and
`evidence/stage4-ws01-ws02/stage5h-n01-fixes/` (the N-01 benchmark, derivation, per-checkpoint records and the
reproduced paired summary), and `evidence/stage4-ws01-ws02/stage5j-hardening/` (the Stage 5J reference-Mac benchmark,
two-tier regression report, derivation and paired summary) and `evidence/stage4-ws01-ws02/stage5k-mac-reference/`
(the Stage 5K reference-Mac diagnostic fixture: numerical-kernel probes and the stage-by-stage trace of all 210
burned-seed pairs with the exact season forecasts; it does not replace the accepted benchmark) and
`evidence/stage4-ws01-ws02/stage5k-platform-divergence/` (the Stage 5K cross-platform evidence: every diagnostic run's
reports from both CI rounds and the reference Mac, the key traces, World dumps and decision records, the Stage 5J
Linux benchmark outputs, and the one-off check scripts with their outputs; about 96 MB, see its NOTES.md) and
`evidence/stage4-ws01-ws02/stage5l-mac-reference/` (the Stage 5L reference-Mac v2 trace, the v1-reproduces-5K
comparison and the feature fixture) and `evidence/stage4-ws01-ws02/stage5l-canonical-benchmark/` (the canonical v2
REFERENCE benchmark with its derivation, paired summary and environment manifests, the provenance of the other
canonical runs, the canonical traces, the platform compatibility report, the canonical and reference-Mac A/Bs, the
reference Mac's native v2 benchmark, every platform's feature fixture and trace comparison, and the analysis scripts;
about 25 MB, see its NOTES.md).
`scripts/archive_evidence.py` accepts only plain lower-case names for
`--series` and `--label`, so an archive cannot be created outside `evidence/`.
Lab API, mounted at `/api/lab`: `GET /presets`, `GET /config/{preset}`, `POST /runs`, `GET /runs/{id}`,
`GET /runs/{id}/decisions?day=`, `GET /runs/{id}/outcomes?day=`, `GET /runs/{id}/households/{hh}`,
`GET /runs/{id}/audit`, `GET /runs/{id}/export/{json|html|csv}`, `GET /benchmark`. Errors are RFC 9457 problem+json.

## Flex lab v1 (Phase 2 prototype, FROZEN: renewable-gap-aware charging coordination)
Frozen at commit `898361c` (engine fingerprint `1a7692718da31eec`, checked by `tests/test_flex2.py`); its holdout ran
once and is kept as history. New work is in flex v2 (next section).
A separate engine (`src/urjasetu/flex/`, version `flex-1.0`) for the Phase 2 vertical slice: a system context
calibrated to MSLDC September 2026 summary statistics → a curtailment-pool feeder group of 4 DTs → 400 inverter homes,
with a coordinator (planner + independent safety gate) that defers, staggers or schedules battery charging through a
**simulated** OEM adapter, and a simulated SMS/IVR advisory channel. It does not touch the Stage-5 lab, its presets,
fingerprints or benchmarks. Everything is SIMULATED on SYNTHETIC inputs; no device, OEM, SMS gateway or utility system
is contacted, and no environment variable or credential is needed.
```bash
make flex-calibrate       # context statistics vs the MSLDC targets on dev seeds (JSON on stdout, ~2 s)
make flex-dev             # all scenarios on dev seeds 910001-910020 -> new dir runs/flex/<UTC>-<hex>/ (~3 min, 10 cores)
make flex-holdout         # the confirmatory suite on holdout seeds 920001- (run once, on a frozen commit)
make flex-demo            # one-seed paired bundle (the /flex page's data) as JSON; SEED=910001 by default
.venv/bin/python -m urjasetu.flex.cli experiment --seeds dev --scenario S2_roster_no_credit   # one scenario
.venv/bin/python -m urjasetu.flex.cli scenarios                                             # list scenario names
```
Arms: `baseline`, `stagger`, `solar_window`, `coordinated` (the device mechanism under test), `advisory`, `hybrid`,
`substitution` (comparator). After the holdout, advisory was preferred and device deferral is gated. Scenarios: `S0_canonical` … `S6_comms_degraded`, `dose_<share>`, `sens_<name>`
(`docs/prototype/03_EXPERIMENT_PROTOCOL.md` §4). Burned seeds (20261121–30, 20261201–30) are refused.

Outputs: every experiment writes a NEW directory `runs/flex/<UTC>-<hex>/` through the safe writer: one
`<scenario>.json` per scenario (summary, per-seed metrics, invariants, economics), `calibration.json`,
`summary_compact.json` (summary + per-seed effects; the file copied to
`docs/prototype/results/flex_holdout_summary.json` for the confirmatory run) and `MANIFEST.json` (git commit and
dirty flag, engine code fingerprint, config hashes, seeds, environment, SHA-256 of every file). The engine fingerprint
covers the engine modules only (`experiment.ENGINE_MODULES`), not the API/CLI/demo packaging.

API (same server, `make serve`), mounted at `/api/flex`:
| Route | Returns |
|---|---|
| `GET /api/flex/meta` | label, engine version and fingerprint, arms, scenario names, dev seed range |
| `GET /api/flex/calibration` | context statistics vs MSLDC targets (10 dev seeds, cached) |
| `POST /api/flex/runs` `{"scenario","seed","arm","day"}` | one-seed paired bundle (baseline vs arm) for the web view; counts against the server's 2-run cap |
| `GET /api/flex/results` | the committed holdout summary, or 404 if it has not been generated |

The `/flex` web view now runs flex v2 (next section). `/api/flex` stays mounted so that the v1 bundles and the v1 holdout
summary remain reproducible and the v2 page can show the v1 gated result. 
Results, data and limits: `docs/prototype/08_RESULTS.md`, `06_DATA_AND_PROVENANCE.md` and `09_SAFETY_AND_FAILURE_MODES.md`.

## Flex v2 (Phase 2 advisory-first validation: voluntary advisory curtailment under realistic shedding)
A second engine (`src/urjasetu/flex2/`; versions `flex-2.0`, `advisory-v2`, `shedding-regimes-v2`, `flex-econ-1.1`,
`flex-metrics-2.0`, `protocol-v2`) that asks whether voluntary advice gives a measurable, explainable and safe
reliability benefit when the utility does NOT credit household demand reduction. It reuses four frozen v1 modules
read-only (`config`, `context`, `world`, `policy`) and adds: four shedding regimes (`fixed_roster`, the conservative
default; `dcl_slots`, the clock-slot shape of MSEDCL Circular 56 Annexure-A; `quota_credit`, the HYPOTHETICAL v1
allocation rule; `none`), a reach → receipt → comprehension → compliance household funnel (delays, persistence,
rebound, fatigue, frequency caps, opt-out; medical homes are never asked to curtail) and the arms `baseline`,
`forecast_only` (G, negative control), `curtail` (A, primary), `backup` (B, critical-load-first guidance), `combined`
(C) and `coordinated` (F, research only, gated: v1 H2 failed). Everything is SIMULATED on SYNTHETIC inputs; no SMS,
IVR, OEM, inverter or utility system is contacted, and no environment variable or credential is needed.
```bash
make flex2-calibrate      # deterministic context calibration on seeds 941001-, checked on 942001- -> runs/flex2/<UTC>-<hex>/
make flex2-dev            # the 52-scenario development suite on dev seeds 943001- -> runs/flex2/<UTC>-<hex>/ (~6 min, 8 workers)
make flex2-holdout        # the protocol-v2 holdout on seeds 949001- (run ONCE, from the clean frozen commit)
make flex2-demo           # one-seed bundle (the /flex page's data) as JSON on stdout; SEED=943001 by default
.venv/bin/python -m urjasetu.flex2.cli suite --seeds dev --scenario V2_dcl_slots_G1          # one scenario
.venv/bin/python -m urjasetu.flex2.cli demo --regime quota_credit --compliance 0.5             # one-seed overrides
.venv/bin/python -m urjasetu.flex2.cli scenarios                                               # list scenario names
.venv/bin/python -m urjasetu.flex2.cli publish runs/flex2/<dir> --purpose holdout \
  > docs/prototype/results/flex2_holdout_summary.json                                          # owner's publication step
```
Scenarios: `V0_canonical_fixed_roster` … `V24_severe_adverse`, the compliance sweeps `comp_<share>` and
`comp_local_<share>` (0, 10, 20, 30, 50, 70, 100 %) and the sensitivities `sens_<name>`
(`docs/prototype/03_EXPERIMENT_PROTOCOL.md` Part II, B5). Seeds: calibration 941001–941030, calibration check
942001–942020, development 943001–943040, holdout 949001–949060 (V0) and 949001–949030 (other scenarios). Holdout and
calibration seeds are refused interactively, as are every v1 seed (burned 20261121–30 and 20261201–30; v1 calibration
and development 910001–910030; v1 holdout 920001–920040). `--seeds holdout` needs `--confirm-holdout` and refuses to
run from a dirty tree.

Outputs: `suite` writes a NEW directory `runs/flex2/<UTC>-<hex>/` through the safe writer: one `<scenario>.json` per
scenario (summary, per-seed metrics, invariants, economics), `summary_compact.json` (summary, per-seed effects and the
H1–H8 verdicts) and `MANIFEST.json` (git commit and dirty flag, engine fingerprint, config hashes, seeds, environment,
SHA-256 of every file); `calibrate` writes `calibration.json` and a manifest the same way. `publish` prints a slim
copy of `summary_compact.json` (scenario bodies dropped, economics kept for V0, V1, V2, V6, V8, a `source` block with
the run directory and manifest hash) only if the run's manifest verifies, and a holdout copy only from a clean tree. The
committed copies are `docs/prototype/results/flex2_dev_summary.json`, `flex2_calibration.json` and, once the holdout has
run, `flex2_holdout_summary.json`. The engine fingerprint (`experiment.code_fingerprint`, registered in the protocol)
covers the engine modules and the four v1 modules they import, not the API, CLI or demo packaging; the frozen commit
covers everything.

API (same server, `make serve`), mounted at `/api/flex2`:
| Route | Returns |
|---|---|
| `GET /api/flex2/meta` | label, versions and fingerprint, arm and regime labels (advisory curtailment and the fixed roster are the defaults), scenarios, dev seed range, which result files exist |
| `GET /api/flex2/calibration` | the committed calibration report, or 404 |
| `POST /api/flex2/runs` `{"scenario","seed","regime","compliance","day"}` | one-seed bundle (every arm against the baseline on the same seed) for the web view; reserved seeds get 422; counts against the server's 2-run cap |
| `GET /api/flex2/results` | the committed protocol-v2 holdout summary, or 404 before it has run |
| `GET /api/flex2/dev-results` | the committed development-suite summary, or 404 |

Web view: `make build && make serve`, then open `http://127.0.0.1:8000/flex` (code in `web/src/flex/`). The page
defaults to the primary demonstrator (voluntary advisory demand curtailment) on the fixed roster. It walks a 12-step
journey (scenario → system context → feeder constraint and shedding mode → household assumptions → advisory policy →
the advice and why → who was reached, understood and acted → safety exclusions → baseline comparison → reliability,
energy, harm and fairness outcomes → when advice has no effect → report and provenance), re-runs the simulation when the scenario, regime, compliance, seed or day changes
(switching the displayed arm does not re-run), shows the H1–H8 verdicts from the committed summaries, the gated
coordinated-charging result and an architecture diagram with the data, energy and money boundaries, and offers the
bundle as a JSON download. Assumptions and results: `docs/prototype/15_ADVISORY_V2_CAUSAL_MODEL.md`, `03` Part II and
`08`.

Submission deliverables (local; nothing is uploaded or published). With `make serve` running, `make submission` runs
`web/scripts/render-submission.mjs` against `http://127.0.0.1:$(PORT)` and rewrites `deliverables/phase2-v2/`
(git-ignored):
- `screenshots/01_…15_*.png`, 15 curated `/flex` screens at 1440 × 900, and `screenshots/README.md`, an index that records
  the commit, whether the tree was clean, the model versions, and the run ID and cache state of every run shown;
- `UrjaSetu_Phase2_Screenshots_v2.zip` (the screenshots and the index);
- `architecture_v2.svg`, `.png` and `.pdf` (the `/flex` architecture diagram as a standalone file);
- `UrjaSetu_Phase2_Deck_v2.pdf`, printed from `docs/prototype/deck/deck_v2.html` at 1280 × 720.

The script fails if the deck has more than 15 slides, a missing image, a slide whose content overflows, or a PDF page
count that differs from the slide count. It refuses a non-local `--base`. `make submission ARGS=--copy-to-docs` also
refreshes the committed copies (`docs/prototype/assets/v2/`, `docs/prototype/deck/UrjaSetu_Phase2_Deck_v2.pdf`) and
refuses unless the server reports a clean working tree: commit first, then restart `make serve`, which reads its git
state once. It needs Playwright's Chromium (`cd web && npx playwright install chromium`) and the system `zip`.

## Phase 3 (viability rescue: diagnosis of the frozen v2 advisory, flex-3.0 and the protocol-v3 gate)
A third package (`src/urjasetu/flex3/`; versions `flex-3.0`, `diagnostic-v3`, `gate-v3`, `protocol-v3`) for the
Phase 3 question: can advice aimed only at the transformers forecast to approach their protection limits give a
practical, safe reliability gain? It imports the frozen v1 and v2 engines read-only and never modifies them (both
fingerprints are checked by its tests). The flex-3.0 engine (`engine.py`) is a pruned copy of the v2 engine with
per-DT ratings and the arms `baseline`, `forecast_only` (negative control), `broad` (v2 arm A, reproduced exactly),
`broad_specific`, `targeted`, `targeted_specific` (load-specific content: named deferrable loads and a staggered
restart time; it never raises a response or a cut) and `operator_support` (no household message; faster restoration
of a trip on an alerted DT-day, an explicit ASSUMPTION). Its scenarios are P63, P70, M70, N100 and N100-DCL
(`config.py`). Everything is SIMULATED on SYNTHETIC inputs; nothing is sent anywhere, and no environment variable or
credential is needed.
```bash
make flex3-diagnose       # Phase B: frozen v2 arm A on weak DTs, diagnostic seeds 951001-951040 -> runs/flex3/<UTC>-<hex>/ (under a minute, 8 workers)
make flex3-dev            # protocol-v3 suite on development seeds 952001-952040 -> runs/flex3/<UTC>-<hex>/ (about 6 min, 8 workers)
make flex3-limiters       # why G-5(b) fails: one limiter lifted at a time, development seeds -> runs/flex3/<UTC>-<hex>/ (about 3 min)
make flex3-holdout        # protocol-v3 holdout on seeds 959001- (ONCE; refuses unless the tree is clean, the code matches
                          # the fingerprint registered in docs/phase3/02 Part B and no earlier holdout run exists)
.venv/bin/python -m urjasetu.flex3.cli diagnose --workers 4                                    # fewer worker processes
.venv/bin/python -m urjasetu.flex3.cli dev --policy restart_loading=0.9 --scenarios P63,P70   # a development variant
.venv/bin/python -m urjasetu.flex3.cli publish runs/flex3/<dir> --purpose dev \
  > docs/phase3/results/flex3_dev_summary.json                                                 # owner's publication step
# --purpose holdout or limiters likewise; add --pre-fix-manifest for a run written before the 02 B8 fix (names only)
```
Outputs: a NEW directory `runs/flex3/<UTC>-<hex>/` through the safe writer. `diagnose` writes `diagnostic_V8.json`
and `diagnostic_V0.json` (per-seed and aggregate trip, harm, avoidability and message-funnel decompositions),
`trip_sensitivity.json` (the same arm under five protection-model variants and full compliance) and
`rating_sweep.json` (63, 70, 80, 90 and 100 kVA). `dev` and `holdout` write `suite.json` (every scenario, the
compliance sweep 5–100%, the two protection variants, the pessimistic operator restoration and the labelled
sensitivities, with per-seed effects), `gate_evaluation.json` (the G-1…G-9 verdicts and the selected arm, if any) and
`headline.json`. `limiters` writes `limiters.json` (P63 and P70, every household arm: window demand reduction,
effect and harm/benefit with one limiter lifted at a time; only its `policy` rows may inform a policy, the
`consent`, `assumption` and `bound` rows change constraints or unmeasured assumptions the protocol forbids tuning).
Every run writes `MANIFEST.json` (git commit and dirty flag, versions and fingerprints, environment,
SHA-256 of every file). Runs written before the 2026-12-23 fix list file names only (`02` B8). `publish` prints a
slim copy only if the run's manifest verifies (a holdout copy only from a clean tree). A names-only manifest is
accepted only with `--pre-fix-manifest`, only if the derived files agree with `suite.json`, and the copy records the
SHA-256 of each file as computed at publication. The committed copies are `docs/phase3/results/flex3_dev_summary.json`,
`flex3_dev_limiters_summary.json` and `flex3_holdout_summary.json`. The write-ups are
`docs/phase3/01_VIABILITY_DIAGNOSIS.md` (diagnosis) and `docs/phase3/03_RESULTS.md` (holdout verdict). The gate,
registered before any v3 policy existed, is `docs/phase3/02_PROTOCOL_V3_AND_DECISION_GATE.md` Part A (computation in
§A10); Part B registers protocol-v3.

Seeds (`src/urjasetu/flex3/seeds.py`): diagnosis 951001–951040, development 952001–952040, holdout 959001–959060.
Every v1 and v2 range, the burned ranges and 930001–930040 (reserved for the arm F redesign) are refused for every
Phase 3 purpose.

## Phase 4 (transformer stress prioritisation: flex-4.0 and the protocol-v4 gate)
A fourth package (`src/urjasetu/flex4/`; versions `flex-4.0`, `world-v4.0`, `gate-v4`, `protocol-v4`) for the Phase 4
question: can a renewable-gap-aware watch-list help an O&M subdivision choose which distribution transformers (DTs)
to visit and what to do there, better than simple transparent methods, with the same visits, budget and field rule?
One seed is one synthetic urban subdivision: 120 DTs on six 11 kV feeders with MSEDCL urban LT distribution boxes
(a single-pole MCCB per circuit and phase, incoming gG fuses), a synthetic shedding roster, and the frozen v1
context generator with the v2 calibration, imported read-only. Everything is SIMULATED on SYNTHETIC inputs. Asset
IDs look like `SYN-F3-DT07`. Nothing is sent anywhere, no work order is issued, and no environment variable or
credential is needed. The frozen v1, v2 and flex-3.0 engines are unchanged; the tests check all three fingerprints.
```bash
make flex4-calibrate      # A2.4: rho_med by bisection, no-action outcomes only, seeds 960001-960010 -> runs/flex4/<UTC>-<hex>/ (under a minute)
make flex4-dev            # protocol-v4 matrix on development seeds 961001-961040 -> runs/flex4/<UTC>-<hex>/
make flex4-holdout        # protocol-v4 holdout on seeds 969001-969060 (ONCE; refuses unless the tree is clean, rho_med and pi
                          # are registered, the code matches the fingerprint in docs/phase4/02 Part B and no earlier holdout exists)
make flex4-demo           # the /watchlist report for one demonstration subdivision (SEED=965001-965010) -> runs/flex4/<UTC>-<hex>/watchlist.json
make flex4-screenshots    # with `make serve` running: /watchlist screenshots, index and ZIP -> deliverables/phase4/ (git-ignored)
.venv/bin/python -m urjasetu.flex4.cli dev --blocks primary-d0 --seeds 10 --no-controls --urja replays=48   # a development variant
.venv/bin/python -m urjasetu.flex4.cli publish runs/flex4/<dir> --purpose dev \
  > docs/phase4/results/flex4_dev_summary.json                                                 # owner's publication step
# --purpose calibration or holdout likewise
.venv/bin/python scripts/flex4_explore_recording.py          # EXPLORATORY, development seeds only, not a gate (about 5 min) -> runs/flex4/<UTC>-<hex>/recording.json
.venv/bin/python scripts/flex4_explore_recording.py --summary runs/flex4/<dir> \
  > docs/phase4/results/flex4_explore_recording.json                                           # slim copy after the manifest verifies
```
Outputs: a NEW directory `runs/flex4/<UTC>-<hex>/` through the safe writer. `calibrate` writes `calibration.json`
(every bisection step with per-seed no-action prevalence). `dev` and `holdout` write `results.json` (per seed and
context: no-action outcomes, ranking metrics at K = 6, 12 and 24 for every method, visit-plan outcomes for every
action variant, UrjaSetu's Brier score, confidence and reason checks, group and adverse-case detail on the primary
D0 context, rank stability across data variants), `gate.json` (G-R1…G-F verdicts, the negative controls N1–N8, the
A13 classification and the registered sensitivities), `headline.json` and `run.json`. Every run writes
`MANIFEST.json` (git commit and dirty flag, versions and fingerprints, environment, SHA-256 of every file).
`publish` prints a slim copy only if the manifest verifies (a holdout copy only from a clean tree). The protocol,
registered before any engine code existed, is `docs/phase4/02_PROTOCOL_V1.md` Part A. Part B registers the
calibrated ρ_med (0.6438), π (731 / 4,800), the development changes and verdicts, and the frozen engine fingerprint
`6a87f84da1d88523`. A dev run takes about 21 minutes on 8 workers for the full matrix (40 seeds with controls); a
`primary-d0` dev run about 1.5 minutes. `demo` writes `watchlist.json` (the 13-step report) with its manifest and
refuses calibration and holdout seeds.

**The holdout has run, once** (`make flex4-holdout`, exit 0, 1,914.7 s):
- run `runs/flex4/20261223T095119Z-d3ff8dcd`, from the registered commit `daf9c33` on a clean tree;
- manifest SHA-256 `f7459401…c88c77`;
- summary published as `docs/phase4/results/flex4_holdout_summary.json`.

The Phase 4 claim is **not supported**: six of ten criteria fail, and event history (recorded complaints) is the
honest recommendation (`docs/phase4/06_RESULTS.md`). `make flex4-holdout` now refuses to run again. Because the
summary is published, it refuses even in a fresh clone, whose `runs/` is empty.

`scripts/flex4_explore_recording.py` is an EXPLORATORY analysis, not registered and not a gate:
- it uses development seeds only and the frozen engine read-only;
- it varies only the share of trips recorded as complaints (0.10–0.75);
- it writes `recording.json` with a manifest;
- its slim summary is `docs/phase4/results/flex4_explore_recording.json` (`06` §5.1).

API (same server, `make serve`), mounted at `/api/flex4`; every response carries `X-UrjaSetu-Mode: SIMULATION`:
| Route | Returns |
|---|---|
| `GET /api/flex4/meta` | label, versions and fingerprint, method labels and kinds, the action catalogue, metric definitions, data variants, seed ranges, "live integrations: none", which summaries are published |
| `POST /api/flex4/runs` `{"seed","k","budget","data_variant"}` | the 13-step watch-list report for one demonstration (or development) subdivision; reserved seeds and unknown fields get 422; cached in-process (8 entries); counts against the server's 2-run cap |
| `GET /api/flex4/results` | the published protocol-v4 holdout summary, or 404 before it has run |
| `GET /api/flex4/dev-results`, `GET /api/flex4/calibration` | the published development and calibration summaries, or 404 |

Web view: `make build && make serve`, then open `http://127.0.0.1:8000/watchlist` (code in `web/src/watchlist/`). It
walks the 13 steps of `docs/phase4/09_UI_AND_DEMO_GUIDE.md` (area and horizon, gap context, population and data
completeness, the top-K watch-list, the asset card, reasons, feasible actions, the budget plan, the equal-budget
comparison, simulated interventions, outcomes, false alerts and misses, the reproducible report with a JSON download),
re-runs when the subdivision, K, budget or data quality changes, and shows the registered result, including every FAIL,
with a headline that names the best transparent method and says it, not UrjaSetu, is the recommendation.

Seeds (`src/urjasetu/flex4/seeds.py`): calibration 960001–960010, development 961001–961040, demonstration
965001–965010 (never a gate), holdout 969001–969060 (controls N1–N8 on 969001–969010). Every earlier range,
including all of Phase 3, is refused for every Phase 4 purpose.

## Phase 5 (demand intelligence validation: di-5.0 and protocol-v5)
A fifth package (`src/urjasetu/di/`; versions `di-5.0`, `world-v5.0`, `protocol-v5`) for the Phase 5 question: can a
weekly inspection-priority list do better than the utility's own event history at the same budget? The list says which
monitored locations a field team should inspect next week, for evening (18:00–21:59) interruption risk. It has two
tracks:
- **Track S** (SYNTHETIC): 160-location known-truth worlds of four types (I informative, N null, G gap, IW weak),
  every parameter ASSUMED.
- **Track P** (REAL PUBLIC DATA): Prayas ESMI minute-wise voltage, run once after the owner downloads it.

Nothing is sent anywhere, no inspection is issued, and no environment variable or credential is needed. The earlier
engines are unchanged. The protocol, registered before any Phase 5 code, is `docs/phase5/05` Part A. Part B
registers the calibration, the disclosed process notes, errata E1–E2, clarifications C1–C19, the development verdicts
and the frozen code fingerprint `76b5d949c83a8e03`.
```bash
make di-calibrate     # A13 base-hazard check, decision-time sets and labels only, seeds 970001-970010 -> runs/di/<UTC>-<hex>/calibration.json (a few seconds)
make di-dev           # protocol-v5 Track S on development seeds 971001-971040 -> runs/di/<UTC>-<hex>/ (about 7 s on 8 workers)
make di-holdout       # Track S holdout on seeds 979001-979060 (ONCE; refuses unless --confirm-holdout is given, the tree is clean,
                      # the code matches the fingerprint in docs/phase5/05 Part B, no earlier holdout run exists and none is published)
make di-demo          # the /earlywarning workbench report for one demonstration world (SEED=975001-975004) -> runs/di/<UTC>-<hex>/workbench.json
make di-screenshots   # with `make serve` running: /earlywarning screenshots, index and ZIP -> deliverables/phase5/ (git-ignored)
.venv/bin/python -m urjasetu.di.cli diagnose             # development diagnostics (reads the worlds' hidden truth; descriptive, never a gate) -> runs/di/<UTC>-<hex>/diagnostics.json (about 12 s)
.venv/bin/python -m urjasetu.di.cli demo --seed 975002 --week 70      # another world or week (weeks 60-103)
make di-esmi-audit    # Track P step 2: identity, layout and quality audit of the owner's ESMI v2.0 files in dataverse_files/ -> runs/di-esmi-audit/<UTC>-<hex>/audit.json
make di-esmi-confirm  # Track P step 3: the ONE confirmatory run (refuses without --confirm-track-p, on a dirty tree, on another fingerprint,
                      # without an audit of the same files, or if a run exists or is published) -> runs/di-track-p/<UTC>-<hex>/
.venv/bin/python -m urjasetu.di.cli publish runs/di/<dir> --purpose dev \
  > docs/phase5/results/di_dev_summary.json            # owner's publication step; --purpose calibration, holdout or track-p likewise
.venv/bin/python scripts/di_describe_holdout.py runs/di/20261223T213342Z-dcad7b09 \
  > docs/phase5/results/di_holdout_descriptive.json    # descriptive figures behind docs/phase5/06 and 07 (SYNTHETIC, never a gate; under a second)
```
Outputs: a NEW directory for every run, through the safe writer:
- `calibrate`: `calibration.json`, the multiplier search with its statistics at each step;
- `dev` and `holdout`: `results.json` (per world: sizes, every method's P@K, recall, false alerts, lead time,
  calibration, subgroups, abstention and the system policy), `gate.json` (S-1…S-7 verdicts with seed-bootstrap
  intervals, and E2's descriptive no-label null), `headline.json`, `run.json` and a hash-chained decision ledger
  (`ledger_971001.jsonl` for dev; `ledger_979001.jsonl`…`ledger_979004.jsonl` for the holdout);
- `diagnose`: `diagnostics.json`;
- `demo`: `workbench.json`, the 12-step report; calibration and holdout seeds are refused;
- `esmi-audit`: `audit.json`, which computes no label or result;
- `esmi-confirm`: `results.json`, `gate.json` (P-1…P-3), `sensitivity.json` (latency 3 days; 0 V only), `quality.json`,
  `run.json`, `ledger.jsonl` and `daily_table.csv.gz`;
- `scripts/di_describe_holdout.py` (not a run directory; writes nothing itself): prints canonical JSON to stdout, with
  per-type means, pooled counts, seed-bootstrap intervals, sensitivity, abstention, subgroups and mean standardised
  coefficients, plus the run's manifest SHA-256 and the script's own SHA-256. It verifies the manifest first and
  refuses (exit 2) anything but a clean-tree holdout run, so the development run is refused;
- `di-screenshots` (not a run directory; Node and the Playwright Chromium; refuses a non-local base URL):
  - `deliverables/phase5/screenshots/01_…10_*.png`, 10 screens of demonstration world 975001, week 82, at
    1440 × 900;
  - `screenshots/README.md`, an index that records the run, seed, week, commit and whether the tree was clean;
  - `UrjaSetu_Phase5_Screenshots.zip` (the screenshots and the index).

Every run writes `MANIFEST.json` (git commit and dirty flag, versions, fingerprint and config hash, environment,
SHA-256 of every file). `publish` prints a slim copy only if the manifest verifies (a holdout or Track P copy only
from a clean tree).

**The Track S holdout has run, once** (`make di-holdout`, exit 0, 9.0 s):
- run `runs/di/20261223T213342Z-dcad7b09`, from the registered commit `31b21e6` on a clean tree;
- manifest SHA-256 `1b7240006e989c40fbfe633e283f72007410450f8276dae0da77ef44e42c59ad`;
- summary published as `docs/phase5/results/di_holdout_summary.json`.

The verdict is "Not shown on synthetic known truth: S-1 INCONCLUSIVE, S-3a FAIL, S-5 FAIL" (SYNTHETIC;
`docs/phase5/07`). `make di-holdout` now refuses to run again. Because the summary is published, it refuses even in
a fresh clone, whose `runs/` is empty.

**Track P: two registrations are made; the owner's download comes next** (`docs/phase5/12` §1):
- Registered before any ESMI file was opened (P5-16, P5-17, both found by the independent red team,
  `docs/phase5/11` §5), in `docs/phase5/05` Part C (2026-12-24):
  - erratum E3: the frozen minute path credits a no-supply run to the day it starts, so day D's all-hours counts
    could use minutes of D + 1. Track P now runs on a new engine, **di-5.0.1** (`src/urjasetu/di/pit.py`): day D's
    row is computed as if every minute after D were unknown. No di-5.0 module was edited (`76b5d949c83a8e03`
    unchanged); the di-5.0.1 fingerprint is registered in Part C and checked by `make di-esmi-confirm`;
  - amendment A15b: what every Track S × Track P outcome means (`src/urjasetu/di/interpret.py`; the whole table is
    `docs/phase5/results/p5_17_decision_table.json`);
  - an audit quality gate (Q-T time, Q-E events, Q-F quality, Q-C coverage, Q-G geography; thresholds ASSUMED).
    A failed check means no claim and no run.
- `make di-esmi-audit` now also writes `quality_counts`, `quality_gate`, `cut_table_differences` and
  `track_p_state` into `audit.json`; `make di-esmi-confirm` refuses unless that audit is in state `AUDITED`, and
  writes `interpretation.json` (the A15b outcome) next to its other files.
- Current state (`docs/phase5/13`): no ESMI file has been obtained (`NOT_OBTAINED`), so Track P has not run. The
  owner's exact steps are in `docs/phase5/13` §2.
- ESMI v2.0 (`doi:10.7910/DVN/CLLZZM`) is downloaded through the Dataverse guestbook, in a browser, into
  `dataverse_files/`.
- The IEX workbook is optional. Its link is behind a bot check, so save it by hand into `data/iex/raw/` and pass
  it with `--iex`.
- Then run `make di-esmi-audit`, and then `make di-esmi-confirm` once (`docs/phase5/12`).
- Until then `/api/di/track-p` returns 404, and the workbench says Track P has not run.

API (same server, `make serve`), mounted at `/api/di`; every response carries `X-UrjaSetu-Mode: SIMULATION`:
| Route | Returns |
|---|---|
| `GET /api/di/meta` | label, versions, the list status ladder, method labels, metric definitions, exclusion codes, the suggested inspection, the budget share, seed ranges and weeks, "live integrations: none", Track P status, which summaries are published |
| `POST /api/di/runs` `{"seed","week"}` | the 12-step workbench report for one demonstration (or development) world and evaluation week; calibration, holdout, earlier-phase and unregistered seeds and unknown fields get 422; cached in-process (8 entries); counts against the server's 2-run cap |
| `GET /api/di/results` | the published Track S holdout summary, or 404 before it has run |
| `GET /api/di/dev-results`, `GET /api/di/calibration` | the published development and calibration summaries, or 404 |
| `GET /api/di/track-p` | the published Track P summary, or 404 until the owner's one run is published |

Web view: `make build && make serve`, then open `http://127.0.0.1:8000/earlywarning` (code in `web/src/earlywarning/`).
It walks 12 steps:
1. the dataset, week and horizon;
2. coverage, freshness and data quality this week;
3. the proposed inspection list at a fixed budget;
4. event history known at the time;
5. trend, risk and uncertainty;
6. why each location is on the list (reason codes);
7. the suggested inspection, and what has not happened;
8. event history's own list at the same budget;
9. a comparison of methods at the same budget;
10. the retrospective outcome for this week;
11. subgroups and abstention over the evaluation period;
12. the reproducible report and its provenance.

It also shows the published registered results (development and holdout) with every gate verdict, including every
FAIL, and the Track P status. Under S-5 it adds erratum E2's reading, declared before the holdout: the no-label null,
(statistic − null), what that interval means and that neither number can show that no input leaks. The FAIL stays
a FAIL. Every entry is labelled PROPOSED,
and the status ladder shows no simulated, authorised or completed action. Steps 8–11 use the world's hidden outcome
and follow a RETROSPECTIVE OUTCOME banner.

Seeds (`src/urjasetu/di/seeds.py`): calibration 970001–970010, development 971001–971040, demonstration
975001–975004 (never a gate), holdout 979001–979060. Every earlier range is refused for every Phase 5 purpose.

The rest of the record is in `docs/phase5/`:
- `07`: results and decision value;
- `08`: the operator workflow and architecture;
- `11`: the red team and limitations;
- `12`: the steps of the real-data test, and questions for a utility engineer.

## Notifications
The demo and the console send nothing. On the console's phone mock, "Press 1" and "Press 2" are **simulated** replies: a 2
takes that home out of the hour and dispatch reruns, calling the next ready home instead.

**Only a home that presses 1 is counted.** Silence is not consent: a called home that does not reply delivers nothing in
the plan and gets no credit text. Until a key is pressed, the pipeline gives each called home an *assumed* answer, drawn
deterministically at a planning join rate of 45% (the scenario lab's EP-1 compliance assumption, not a measured rate),
and calls about 1/0.45 as many homes as it needs so that the expected joins meet the target. The console labels these
answers "assumed".

**Timing.** Each event's call goes 30 minutes ahead and must fall inside 08:00–21:00, so events are planned only in the
hours 09:00–21:00. A credit text goes an hour after the event, held until 08:00 if that is later. Advice texts during a
cut go only between 06:00 and 23:00. The planner never books an hour it cannot announce.

A real call or text goes only from `scripts/notify_send.py`, one planned message at a time, and only if the gate in
`src/urjasetu/notify.py` allows it. The gate needs all of these:
- `URJASETU_NOTIFY_LIVE=1`;
- the home listed with a phone number and a recorded consent in `data/notify/contacts.json`, which is git-ignored.
  `language` is optional (`en`, `hi` or `mr`) and overrides the preview's assumed language:
  ```json
  {"hh_004": {"phone": "+91XXXXXXXXXX", "consent": "2026-11-05, written, demo only", "language": "hi"}}
  ```
- the local time in India between 08:00 and 21:00 (06:00 and 23:00 for advice during a cut), checked when it goes out,
  and at most 10 sends a run;
- for SMS to a +91 number, `URJASETU_SMS_ROUTE_CONFIRMED=1`, set only once DLT templates are approved;
  Exotel also needs `EXOTEL_DLT_ENTITY_ID` for these.

Live sending uses Exotel and reads these from the environment (keep them out of the repo; nothing loads `.env` for you):

| Variable | Needed for |
| --- | --- |
| `EXOTEL_API_KEY`, `EXOTEL_API_TOKEN`, `EXOTEL_ACCOUNT_SID` | Any live send (dashboard, API settings) |
| `EXOTEL_SUBDOMAIN` | Optional: `api.exotel.com` (Singapore, the default) or `api.in.exotel.com` (Mumbai), whichever the account is on |
| `EXOTEL_CALLER_ID` | Any live send: the ExoPhone calls come from, and texts too unless `EXOTEL_SMS_SENDER` is set |
| `EXOTEL_FLOW_ID` | Any live send: the app id of the call flow below |
| `EXOTEL_SMS_SENDER`, `EXOTEL_DLT_ENTITY_ID` | SMS: the DLT sender ID and entity ID. Approved template IDs go in `data/notify/dlt_template_ids.json` as `{"event_sms:hi": "1107..."}` |
| `URJASETU_WEBHOOK_SECRET` | The API, to answer the call flow. A long random string, also put in the flow's URLs |
| `URJASETU_NOTIFY_LIVE`, `URJASETU_SMS_ROUTE_CONFIRMED` | The gate, as above |

Set up the call flow once, in the Exotel dashboard under App Bazaar. Exotel's flows make plain GET requests and do not sign
them, so the URLs carry the secret, and a keypress only counts for a call SID that `scripts/notify_send.py` placed and wrote
to `data/notify/exotel_calls.json` (git-ignored, no phone numbers). Expose the API first, e.g. `ngrok http 8000`, then:
1. **Gather**, with a dynamic URL: `https://<public address>/api/notify/exotel/prompt?key=<secret>`.
2. **Passthru**, in sync mode (not async): `https://<public address>/api/notify/exotel/keypress?key=<secret>`. It answers
   200 when it recorded a 1 or 2, and 302 otherwise.
3. A **Greeting** on each Passthru branch, e.g. "Thank you" on 200 and "Sorry, no reply was recorded" on 302, then **Hangup**.

The flow's app id is `EXOTEL_FLOW_ID`. First live call, to one team member who has agreed in writing:
```bash
export EXOTEL_API_KEY=... EXOTEL_API_TOKEN=... EXOTEL_ACCOUNT_SID=... EXOTEL_CALLER_ID=0XXXXXXXXXX EXOTEL_FLOW_ID=...
export URJASETU_WEBHOOK_SECRET=...              # in the API's terminal too
make serve                                      # terminal 1
ngrok http 8000                                 # terminal 2: the public address in the flow's URLs
export URJASETU_NOTIFY_LIVE=1                   # terminal 3, with the exports above
.venv/bin/python scripts/notify_send.py --list            # homes with a planned call; * marks those with consent
.venv/bin/python scripts/notify_send.py --household hh_004 --kind event_call
```
The message is the one planned for that home, sent now; its wording names the planned hour. A trial account may reach only
numbers verified on it. A keypress reruns dispatch in the background and the console picks it up within a few seconds.
`ngrok` makes the whole API public, and it has no login, so stop `ngrok` after the test. Without `URJASETU_NOTIFY_LIVE=1`
the script is a dry run.

DLT registration is done by hand on an operator's portal and takes days. To prepare the text:
```bash
.venv/bin/python scripts/export_dlt_templates.py          # writes out/dlt_templates/<UTC>-<hex>/dlt_templates.csv
```
The Hindi and Marathi wording needs a native speaker's review before it is sent, recorded or registered. Whether Exotel's
text-to-speech reads Hindi and Marathi well is unchecked until the first call; recorded prompts are not built.

## Real data (optional)
All of it is git-ignored and licensed by its publishers; each user downloads it. Open-Meteo allows limited requests per
day: if a weather fetch reports a rate limit, rerun later. The cache in `data/weather/` keeps what was fetched.

### Load: Prayas eMARC (`doi:10.7910/DVN/YJ5SP1`)
Licence: CC0 per DataCite, plus Prayas's own terms: non-commercial, academic and research use, with the source
acknowledged (`docs/phase5/03` §3.3 and §4).
Save `eMARC load blocks.csv` as `data/emarc/raw/load_blocks.csv`, and `Household-Deployment basic info` (original
xlsx) as `data/emarc/raw/info.xlsx`. Then:
```bash
.venv/bin/python scripts/prepare_emarc.py   # writes data/emarc/feeder_hourly.csv and homes_hourly.csv, prints forecast metrics
.venv/bin/python scripts/validate_measurement.py   # optional, a few minutes: tests savings measurement on real meters
.venv/bin/python scripts/run_reliability_study.py  # optional, about 2 minutes: writes data/reliability/study.json, needs all three datasets
.venv/bin/python scripts/prepare_esmi_voltage.py   # optional, a few minutes: writes data/esmi/hourly_voltage.csv and data/reliability/targeting.json, needs the ESMI files
.venv/bin/python scripts/run_feeder_twin.py        # optional, roughly 2 to 3 hours on 10 cores if the machine stays awake: writes data/reliability/feeder_twin.json, needs all of the above
```
The feeder twin uses pandapower's unbalanced power flow on an **assumed** feeder, in two designs fixed in
`src/urjasetu/feeder_twin.py`. Its transformer, conductors and voltage limit are planning values, not a real network.
Supply voltage is real. A full run covers 10 fleets, 2 designs and both outage records. The one recorded run took 8.6 hours
from start to finish, with a long stall in its first half. Later jobs ran far faster, which gives the estimate above, so it
has not been timed end to end. Use `--seeds` to shorten it.
`--seeds 1 --hours 200` is a quick check; its output is never overwritten, so move it aside before the full run, and
rerun in full before quoting figures.

eMARC averages Pune city whole-home meters and scales to 40 homes. That is a pseudo-feeder: a real demand shape, not
one physical transformer. Weather inputs are archive values standing in for a forecast, so scores are somewhat optimistic.

### Grid prices: IEX day-ahead market (Mendeley `doi:10.17632/7t5jg4ms99.1`)
Licence: CC BY 4.0 from the uploader. IEX's own site terms allow personal, non-commercial use only. The Mendeley
download link is now behind a bot check, so save the file by hand in a browser (`docs/phase5/03` §3.4).
Save the workbook as `data/iex/raw/iex_dam.xlsx`. No preparation step: it is read directly, covers 2015-2022, and is
used only with real eMARC load, since the synthetic timeline has no matching dates. An hour counts as grid stress when
its price is at or above the 85% quantile of the previous 28 days. Prices are all-India and a proxy for scarcity.

### Outages: Prayas ESMI (`doi:10.7910/DVN/CLLZZM`)
Licence: CC0 per DataCite, with the same Prayas terms as eMARC (`docs/phase5/03` §3.1).
Downloads need a guestbook form filled in yourself in a browser. Put the files in `dataverse_files/` (~2.4 GB). Then:
```bash
.venv/bin/python scripts/prepare_esmi.py        # ~2 min with cached weather; writes data/esmi/hourly_outages.csv
.venv/bin/python scripts/validate_esmi_hours.py # optional: evidence for leaving out the 2019 Jul-Dec file
```
- 0 V means outage; missing means unavailable, not an outage (per the dataset's PDF).
- 2014-18 dates are `dd-mm-yyyy`, 2019 are `m/d/yyyy`. `[Offline]` suffixes are stripped so locations do not split.
- 2019 Jul-Dec is left out by default: its Hour column is corrupted, and the only days whose hours can be recovered
  are biased towards good supply. `--include-recovered-hours` opts back in.

## Test inventory and history
```bash
make check          # ruff + mypy + pytest (both engines; the slow scenario suite is skipped)
.venv/bin/pytest -m slow   # the scenario suite: all 21 presets through the engine (about 25 s)
make web-test       # vitest for web/ and console/
make web-lint       # oxlint for web/ and console/ (typescript-eslint does not support TypeScript 7)
make e2e            # Playwright browser + axe accessibility tests; needs `make build`, starts its own server.
                    # First time only: cd web && npx playwright install chromium (on Linux: --with-deps chromium)
```
Expected: 1782 tests run by default (1348 from before the virtual power plant, 434 new), 1781 pass and 1 is skipped by design (break-even capex does not exist when the
fixture programme is uneconomic at any capex). Off the reference Mac one more is skipped (the Stage 5L harmonics test
below), so any other machine skips 2. On Linux there were two separate checks on 2026-12-27. **GitHub Actions** (Intel, release commit `d6a3acf`): 1779 passed, 2 were skipped and 1 **failed**,
`test_the_evenings_left_out_can_be_run_again`; the browser tests and the scenario suite did not start because of that. **Our own run** (Ubuntu 24.04, ARM, in a virtual machine on the Mac): the same Python
result, 23 slow tests passed, and of the 87 browser tests 86 passed and 1 **failed**, "a quiet forecast does not promise a quiet evening". Both failures concern the same published evening and
have one known cause (limitation 51 in `docs/vpp/KNOWN_LIMITATIONS.md`).
The second skip also happens on the reference Mac when a thread variable such as `OMP_NUM_THREADS` is set. The earlier count of 1348 was measured locally on Linux on 2026-12-24 for the
reliability investigation workbench (branch `research/phase5-track-p-validation`, which triggers no CI workflow); CI
has not run it.
51 default tests were added for the workbench (`tests/test_investigate.py`, all SYNTHETIC). They cover:
- the fixture: deterministic, its pinned SHA-256, the ESMI header, and synthetic names only;
- the loader's quality counters;
- minute-class boundaries;
- every episode class, gap bridging, ambiguity and lower bounds;
- point-in-time invariance for every as-of and lookback, with a perturbed tail, and refusal after the cut;
- event-history ordering, where voltage never moves an item;
- the budget, filters, search and sort;
- every reason, caveat and abstention code (sites 06, 07, 08, 11 and 15);
- the baseline comparison and the published research reference;
- review limits and validation;
- the report's view parity, its hash determinism and the CSV;
- problem+json errors with no paths;
- the security and evidence headers on the main server;
- the offline demo command: two runs give one hash, it never overwrites, and it refuses an as-of whose window starts
  before the data.
The last recorded CI result is Phase 5's: run 51461277096 on `d0a2d60` passed all three jobs, with 1246 passed and
2 skipped (`docs/phase5/11_RED_TEAM_AND_LIMITATIONS.md` §6, which also records the earlier docs-only commit whose run
failed on a timing-dependent test).
49 default tests and 1 slow test were added for the Track P registration (`tests/test_di_pit.py`, `docs/phase5/05`
Part C, all SYNTHETIC). They cover the P5-16 reproduction (the frozen path leaks, di-5.0.1 does not), every midnight
boundary case, a brute-force reference for the cut table, reader flags, the L = 1 and L = 3 views, minute-level
future perturbation, exact equivalence with di-5.0 when no run crosses midnight, both fingerprints and the Track S
summary's SHA-256, all 273 Track S × Track P outcomes, the quality gate, and (slow) a sandboxed
`esmi-audit` → `esmi-confirm` run, and that `esmi-confirm` reads the newest audit.
54 were added in Phase 5 (`tests/test_di.py` and `tests/test_di_api.py`). They cover:
- the minute rules: minute classes, runs and daily fields; an unknown minute ends an interruption; evening
  assignment across midnight; the flatline rule; the no-supply threshold and its 0 V sensitivity; the evening mean
  needs 60 supplied minutes;
- the ESMI reader: it recovers injected truth, flags quality problems, reads both date formats and tab-separated
  files, refuses unknown layouts, merges across files and assembles the dataset;
- point in time: changing anything after the latest usable day leaves every decision input unchanged; available
  time and latency; the symmetric known-label rule;
- the decision sets: sets, budget and list size; the roster-pattern code; the group-B rule;
- the methods: rule ties, blanks and event-history reproduction; the fixed logistic settings and their robustness;
- evaluation: integrity, the policy and the H\* choices; determinism; a no-skill control near the prevalence; E2's
  no-label null; the diagnostics variants and their development-only guard; the pooled metric definitions;
- the ledger: chained, append-only and tamper-evident;
- the gates: the three-way and non-inferiority rules; the Track S gate logic; no Track P claim below 30 positives;
- seeds and splits: split integrity; the seed registry; the calibrated medians follow the registered search; the
  world types are known truth;
- the commands: holdout and Track P refuse without confirmation, once published, on another fingerprint or
  without an audit; the demo report writes a verified manifest with every section-14 element; publication refuses
  a tampered run; the fingerprint covers the engine and shared modules, and the engine matches the fingerprint
  registered in `05` Part B;
- the workbench API: labels and no live integration; reserved and unregistered seeds refused; problem+json errors;
  404 before publication; every workbench element; the same figures as the experiment for the same seed; the cache;
  the mount in the unified server.

65 were added in Phase 4 (`tests/test_flex4.py`, `tests/test_flex4_scenarios.py`
and `tests/test_flex4_api.py`: the frozen v1, v2 and flex-3.0 fingerprints are unchanged, every earlier seed range
is refused for every Phase 4 purpose and the four Phase 4 ranges are disjoint and enforced, the MCCB curves respect
every clause 7.2 bound, the accumulator trips at the curve time and resets below the setting, MCCB, fuse and
nameplate stay separate, roster blocks are excluded and gap hours need W_ext, the restoration surge follows the
registered formula, truth variants share their random draws, the world's structure and synthetic IDs, sensitivity
switches change only what they name, decision-time data never contain the horizon and mark missing blocks as
missing, no ranking changes when every horizon load changes, the simple rules fall back to the quarterly reading,
the field rule's four outcomes, transfers never overload a receiver, the registered costs, visits and deferred
work change nothing, augmentation never completes inside the horizon, rebalancing changes only the circuit-phase
split, every method gets the same visits, budget and rule, the oracle's single-DT benefits, the ranking metrics, the
verdict rules, the greedy budget plan, the registered gate thresholds, the gate passes only when every criterion
holds and never passes silently without its controls, the holdout command refuses without confirmation and once
its result is published, run
manifests hash-verify and publication refuses an altered file; and the six section-13 scenarios: gap-window stress
is flagged, a system gap alone never flags a DT, stress outside the gap windows stays mostly outside them, rooftop PV
masks midday but not the evening, roster restoration with surge counts in the gap window and is found only with
roster awareness, and high missingness lowers confidence and says why; the censoring reconstruction recovers a
tripped circuit and ignores ordinary load changes; the engine matches the fingerprint registered in `02` Part B; and
the watch-list API: SIMULATION labels and headers, refusal of calibration, holdout and earlier-phase seeds and of
unknown fields, absent or published summaries, every asset-card field, equal visits and budget for every method,
the report's figures equal the experiment's for the same seed, provenance and the cache, and the CLI demo's refusal
of holdout seeds).
29 were added in Phase 3 (`tests/test_flex3.py`: the frozen v1 and v2 engine fingerprints are unchanged, every earlier
seed range is refused for every Phase 3 purpose, the diagnostic,
development and holdout ranges are disjoint and enforced, the diagnosis classifies every trip and never attributes
more harm than the paired metrics measure, adequate 100 kVA transformers never trip, the protection variants
override only the physics they name, flex-3.0 reproduces the frozen v2 plan, baseline and arm A bit for bit, the
targeted plan ignores the statewide signal and messages only alerted DTs, forecast-only equals the baseline,
load-specific advice changes only how much cut energy returns and when, operator support changes only restoration
on alerted DT-days, quota rules and wrong rating lists are refused, the rolling cap check, the suite uses only
registered seeds, the holdout refuses without confirmation, the gate thresholds and the code fingerprint are the
registered ones, the gate evaluator passes an arm only when every criterion holds, and the limiter decomposition
refuses non-development seeds, changes only policy values in its policy rows and reproduces the direct run in its
registered row, and new run manifests hash-verify while a names-only run from before the fix publishes only with
`--pre-fix-manifest`, records hashes computed at publication and is refused if its derived files were altered).
41 were added in the Phase 2 advisory-first validation (`tests/test_flex2.py`: the v1 engine is untouched,
determinism, the forecast-only and no-event negative controls equal
the baseline, fixed shedding schedules are identical in every arm and advice cannot change them without a physical
constraint, the reach → receipt → comprehension → compliance funnel is causal (no delivery or zero compliance means no
action), medical homes are never asked to curtail, frequency caps, opt-out and a gateway outage, the energy and state-of-
charge invariants in every arm, curtailment never touches critical or refrigeration load and is not reported as
shifting, the rebound switch, KPI sign and attribution closure, quota credit changes allocation only, charge control
only in the gated comparator, safe voluntary message text, a missing forecast fails safe, no network or live-messaging
code, MSEDCL Circular 56 DCL slots, the seed registry, deterministic committed calibration, suite completeness, the
OEM fee only for device-enrolled homes and the preserved v1 economics behaviour, no double counting, the `/api/flex2`
routes, the minimum-practical-effect verdicts, the commonly-energised overload metric, separate cost tiers, the CLI
overrides, and a published summary that must trace to a verified run (a holdout one to a clean tree)). 49 were added in the Phase 2 prototype (`tests/test_flex.py`: context
calibration and determinism, curtailment only outside solar hours, enrolment and fault nesting, burned seeds, energy
balance and SOC bounds in all 7 arms, world not mutated, zero-enrolment and baseline-identity checks, six fail-safe
reversions, e-stop and comms outage, each gate rule, the gate's independent readiness, a faulty planner caught, the
solar-window mechanism, stagger holds, roster allocation, 1-hour shed slots, KPI formulas, bootstrap, the paired runner,
economics, scenarios, the `/api/flex` routes, the server's run cap, the engine fingerprint and the safe writer).
43 were added in Stage 5M: 6 feature-default tests
(`tests/lab/test_stage5m_feature_default.py`: every preset runs v2 unless v1 is requested, the CLI and API name the version
they ran, an API request naming v1 gets the historical configuration hash, a mixed-version benchmark is refused before any
compute, the served benchmark is labelled benchmark-v1); 17 reference-identity tests in `test_ws01_runner_split.py` (any
single identity field, in any tier, makes a run non-reference; an unrecorded field is never assumed to match; archived Mac
and Linux records classified under the old and the new policy; the default v2 run differs from the historical fixture by
its configuration hash); 17 math-library and profile-lineage tests in `test_stage5l_canonical_env.py` (every math-library
deviation named, pinned values enforced, the pins equal what every archived Stage 5M canonical process measured, `-2`
refines `-1` by the math library only, archived `-1` manifests re-derive their execution-profile hash exactly, a synthetic ELF parsed, this process's library resolved with base names only); one
record-loading test (`from_record`), one reference-lineage test of the Tier-1 checker, and the leakage test for both
feature versions. The three Stage 5L test files now hold 90 tests: 46 canonical-profile tests
(`tests/lab/test_stage5l_canonical_env.py`: a manifest meeting every pinned property is canonical, every single
deviation is detected and named, the execution-profile hash ignores the CPU model, the Dockerfile and the hash-pinned
wheels state exactly the profile, the wheel set is closed under its declared dependencies, the pinned compiled-code hash
is what every archived canonical run measured, no host name or home path in a manifest), 14 evidence-script tests
(`tests/lab/test_stage5l_version_scripts.py`: the legacy checker refuses a v2 candidate, the canonical checker is STRICT
only in the re-derived canonical profile, its pinned reference is the archived canonical run and passes against itself, the summary checks the historical figures only for v1, the compatibility
report, a one-bit change in the canonical table fails the fixture comparison, the A/B forecast analysis reproduces
production), 30 time-of-day feature tests, and one more case of the provenance module-classification test (`canonical_env.py`)
(`tests/lab/test_stage5l_time_features.py`: canonical bit patterns against an independent derivation and a committed
fixture, symmetry and distinct-value counts, invalid indices, v1 = the historical expression and configuration, the
forecast's model input, GBM binning, and frozen-forecast replay); one is skipped off the reference Mac (the archived
Stage 5K Mac kernels are that machine's own libm values), so elsewhere 1008 pass and 2 are skipped. A session guard (`tests/conftest.py`, logic in `tests/_protected_guard.py`,
proven to fail a session by a test) fails the run if any protected file (docs/, submission/, scenarios/, evidence/,
top-level docs) changes during the tests, or if the published `benchmark.json` hash moves. `pytest -m slow` adds 22
scenario-suite tests. Of the 1010, 521 are the Stage 4 WS-01/WS-02, Stage 5B, 5D, 5F, 5H and 5J tests (`tests/lab/test_ws01_*.py`,
`test_ws02_safety_metrics.py`, `test_stage5b_remediation.py`, `test_stage5d_p1.py`, `test_stage5f_n01_paired.py`,
`test_stage5h_n01_fixes.py`, `test_stage5j_*.py`, of which 164 are the N-03 regression-checker tests). The session header line `legacy regression platform:`
says whether the exact legacy-projection tests ran STRICT (reference Mac) or REPORT-ONLY (any other platform).
Console: 36. Web app (vitest): 81 (35 for the virtual power plant in `web/src/vpp/vpp.test.tsx`, 5 for the `/flex` view, 4 for `/watchlist`, 5 for `/earlywarning`, 7 for
`/workbench` against `web/src/test/workbench-fixture.json`, a trimmed capture of the real API made by
`scripts/capture_workbench_fixture.py`).
Before the browser tests, check that nothing else answers on port 8765 (or on `E2E_PORT`): Playwright reuses a server that is
already there, even one from another copy of the project. `E2E_PORT=8811 npx playwright test` uses another port.

E2E (Playwright, real server and engine, Chromium): 87, of which 30 are axe WCAG 2.1 A/AA checks (every virtual power
plant page before and after an event, and the earlier prototypes) that fail on any serious or critical violation. The two
tests of the earlier operator console need `console/` built too; `make build` does both.
`e2e/vpp.spec.ts` adds 25: the fifteen-step demo, a second guided run from a clean evening, the same evening after a reset,
no double dispatch, a refusal that stays a refusal and an opt-out honoured, the emergency stop, a warning when a window would
make the evening worse, an unknown address, tables equal to charts and charts read by keyboard, plain-language errors with the
server stopped, downloads and prices, every money column to the paisa on three evenings, the phases before and after with the server's figures, both
safety decisions of a stopped home, the comparison of the three evenings, a refused event, the causes of what is missing, evenings on which nobody was asked or nobody came,
closing an event without a yes, a quiet forecast and the plan for high demand, what each kind of quiet evening may say, Escape and keyboard focus, the larger neighbourhoods, the research page, and the front page's evening.
`e2e/responsive.spec.ts` checks on a phone that no virtual power plant page overflows, and that its menu and guided demo work.
`e2e/workbench.spec.ts` adds 5:
- the whole journey: scope, queue, evidence, day trace, review, export, budget and window, reset;
- the tabs and their keyboard use;
- an abstained item;
- API refusals: `esmi-v2` gives 409 `dataset_unavailable`, and a day after the cut gives 409 `after_cut`;
- the workbench's own home page at `/research/workbench`, and its links to the workbench and `/stage5m`.

`e2e/responsive.spec.ts` adds 2 phone checks: no horizontal overflow on any workbench tab or the home page, and a
chosen item's heading is focused and in view. `e2e/earlywarning.spec.ts`
adds 2. The first runs the 12-step workbench journey on demonstration world 975001, week 82. It checks:
- the SYNTHETIC label and the run line;
- all 12 steps, with every listed entry PROPOSED;
- a status ladder ending "Completed field action: none";
- the location card and the oracle labelled as a method check;
- the RETROSPECTIVE OUTCOME note and the Track P status;
- the published holdout result, with S-5 still a FAIL and erratum E2's reading under it;
- that a week change re-runs, with no console errors.

The second checks that the API refuses holdout and calibration seeds with problem+json. `e2e/watchlist.spec.ts` adds 2 (the 13-step
watch-list journey on a demonstration subdivision, every row NOT ISSUED, the published holdout block and its headline,
a smaller K re-runs, no console errors; holdout and calibration seeds refused by the API). `e2e/flex.spec.ts` adds 2 (the advisory-first journey on the fixed roster,
whose verdict must name the hypothetical quota mechanism; reserved seeds refused by both flex APIs), and
`e2e/landing.spec.ts` checks that the Stage 5M landing hero (now at `/stage5m`) scopes the page and links to `/flex`. First time only: `cd web && npx playwright install chromium`. 

_The rest of this paragraph describes the workflows of the team's working repository. Of these only `ci.yml` is in this public repository, in a new form
(see `RUNNING.md`, "Tests"). The other four belong to finished studies and read archived files that are not here._

CI (`.github/workflows/ci.yml`) ran all of the above on every push and pull request: Python gates and the scenario
suite, both front ends (lint, types, tests, builds), then Playwright and axe against a real server. It runs on
`ubuntu-latest` (x86_64, Python 3.12, the same pins) but never runs a benchmark or the evidence scripts.
`.github/workflows/linux-evidence.yml` (Stage 5J) does: on a push to `feature/**` that touches `src/urjasetu/lab/`, the
regression, derivation or summary scripts, the published `benchmark.json`, the dependency pins or the workflow itself
(or by `workflow_dispatch` once the file is on the default branch), it runs `urjasetu benchmark --seeds 10
--harmonic-features tod-harmonics-libm-v1`, `check_legacy_regression.py` (structure must pass; values REPORT-ONLY off the
reference Mac), `validate_measurement_derivation.py --harmonic-features tod-harmonics-libm-v1` and
`summarise_paired_attribution.py` on Linux (Stage 5M: it checks the historical v1 evidence, so it requests v1 explicitly), and uploads everything as the
`linux-evidence` artifact (kept 30 days). Every summary check must pass there except "historical observed figures
unchanged", which is reported: those figures are validated only on the reference Mac. What is and is not verified on
Linux is listed in `docs/provenance/STAGE5J_FOUNDATION_HARDENING_REPORT.md` §4.4.
`.github/workflows/stage5k-platform-diagnostics.yml` (Stage 5K, non-production diagnostics) runs only by
`workflow_dispatch` since Stage 5M (its rounds are complete and archived; a push no longer starts its five jobs). On
Linux x86_64, Linux arm64, macOS arm64 and macOS x86_64 runners it traces the burned-seed pipeline stage by stage and
compares every stage, inside the job, with the reference-Mac fixture in `evidence/stage4-ws01-ws02/stage5k-mac-reference/`
(round 2: native runs, `OMP_NUM_THREADS=1`, an AVX2 emulation on AVX-512 CPUs, the Mac's forecast harmonics injected,
World counterfactuals and the Mac's exact forecasts replayed; round 1 also ran a same-runner repeat). The findings are
in `docs/provenance/STAGE5K_CROSS_PLATFORM_NUMERICAL_REPRODUCIBILITY_REPORT.md`. It changes no production code,
threshold, seed or parameter; it uploads
`stage5k-<label>-reports` and `stage5k-<label>-data` artifacts (kept 30 days). Each job is `continue-on-error`: a
difference is a finding, not a failure. The matrix holds only the current round's jobs (the header comment lists
earlier rounds and their run ids). The macOS x86_64 job installs only the lab's numerical stack at the same pins,
because numba/llvmlite (used only by the pandapower feeder twin) publish no wheel for that platform. Trace outputs
(tool `stage5k-trace-3`) add `decisions.npz` (each run's discrete decisions: selected slots, event outcomes, trips);
`trace --world-counterfactual fused,seqblas` is a diagnostic World rebuild (fused location/scale draws, sequential
per-transformer load sums) that is an identity on the reference Mac.
No Stage 5K output records the host name or a home-directory path (the `safe_io` manifest's `directory` field is the
one exception, so the tools are run with `--root` outside the home directory for evidence).
`.github/workflows/stage5l-cross-platform-features.yml` (Stage 5L) runs on a push to `feature/**` that touches
`scripts/stage5l_features.py`, `scripts/stage5l_ab.py`, `src/urjasetu/lab/time_features.py` or the workflow: on Linux
x86_64, Linux arm64, macOS arm64 and macOS x86_64 it runs the Stage 5L feature tests, writes the feature fixture and
compares it with the reference Mac's (the canonical table must be bit-identical; the job fails otherwise), traces the
pipeline with the canonical features and compares it stage by stage with the reference Mac's v2 trace
(`evidence/stage4-ws01-ws02/stage5l-mac-reference/`), and replays the Mac's exact v2 forecasts through the local
engine; a final job compares every platform's fixture. `.github/workflows/stage5l-canonical-benchmark.yml` runs on a
push that touches the canonical Dockerfile, its requirements, `canonical_env.py`, `scripts/stage5l_canonical_env.py` or
the workflow: it builds the canonical image (profile `urjasetu-canonical-linux-amd64-2` since Stage 5M) and runs the
full benchmark in it on five x86_64 runners (three with the
canonical features, each checked Tier-1 STRICT against the archived canonical reference with `--require-canonical`, one
of which also runs the derivation, the paired summary and the cross-version legacy check; two
with the historical features, which validate the profile against the archived Stage 5J Linux benchmark), traces the
canonical-feature pipeline in the image against the reference Mac's v2 trace and replays the Mac's v2 forecasts through
it, runs the v1-vs-v2 A/B on all 210 pairs in the image, records the bare runner's environment, a deliberately
mis-set container and (Stage 5M) a container whose math library is a substituted, byte-altered `libm.so.6` copy first on
`LD_LIBRARY_PATH`, and (checkpoint A2) one whose system `libm.so.6` is altered in place (all must be reported not
canonical; the substituted copy must name the math library, and the altered-in-place file exactly one mismatch,
`math_library.sha256`), and writes the platform
compatibility report
(`stage5l-platform-compatibility` artifact).

## Layout of the whole repository, file by file
| Path | Purpose |
| --- | --- |
| `src/urjasetu/server.py` | The unified server: the pipeline, lab and flex APIs, the console and the web app on one address |
| `src/urjasetu/vpp/` | **The virtual power plant (vpp-1.0, SIMULATED)**: homes, demand and cuts (`world.py`), readings (`telemetry.py`), `forecast.py`, `battery.py`, `eligibility.py`, the planner (`dispatch.py`), the independent safety check (`safety.py`), the paired simulation (`twin.py`, `season.py`), `metrics.py`, `settlement.py`, `economics.py`, the power-flow check (`network.py`), simulated messages (`notifications.py`), the audit chain (`events.py`), experiments (`benchmark.py`), the demo state (`service.py`), `/api/vpp` (`api.py`). Product vpp-1.1 adds `ops/`: the grid check by phase (`grid.py`), each home from planning to its end (`lifecycle.py`), the three accounts (`accounts.py`), the three evenings (`evenings.py`) and the closing lists (`lessons.py`) |
| `web/src/vpp/` | The product's site and operator console, its charts and typed API client |
| `web/scripts/render-vpp.mjs` | `make vpp-screenshots`: captures the virtual power plant screenshots, index and ZIP from a running local server into a new folder |
| `scripts/vpp_*.py` | Experiments, checks and the demo manifest of the virtual power plant (table above) |
| `docs/vpp/` | Its record: thesis, architecture, models, safety, settlement, assumptions, experiment register, reviews, limits, runbook, final verification; published results in `results/` |
| `src/urjasetu/flex/` | Phase 2 flex lab v1 (FROZEN at `898361c`): calibrated system context, feeder group, households, coordinator + safety gate, metrics, experiments, economics, `/api/flex` |
| `src/urjasetu/flex2/` | Phase 2 flex v2 (advisory-first): shedding regimes, household response funnel, event planning, advice text, engine, metrics, protocol-v2 experiments and hypotheses, economics v1.1, calibration, `/api/flex2` |
| `src/urjasetu/flex3/` | Phase 3: seed registry, read-only diagnosis of the frozen v2 advisory (`diagnose.py`), flex-3.0 configuration, targeted planning, engine, experiments, run plan (`suite.py`), gate-v3 evaluator, CLI |
| `src/urjasetu/flex4/` | Phase 4: seed registry, flex-4.0 configuration, synthetic subdivision (`world.py`), protection and surge simulator, decision-time data, field rule and actions, comparators and UrjaSetu's twin (`ranking.py`), metrics, experiments, gate-v4 evaluator, section-13 scenarios, the watch-list report (`report.py`), `/api/flex4` (`api.py`), CLI |
| `docs/phase4/` | Phase 4: reconnaissance, challenge alignment, registered protocol, ranking model, results, demo guide; `results/` holds the published summaries |
| `scripts/flex4_explore_recording.py` | Phase 4 EXPLORATORY analysis (development seeds only, not a gate): event history against UrjaSetu as the complaint recording rate falls |
| `src/urjasetu/di/` | Phase 5 (di-5.0): seed registry, protocol-v5 configuration, minute rules and the daily table (`minutes.py`), the ESMI reader and identity checks (`esmi.py`), synthetic known-truth worlds (`synth.py`), point-in-time weekly inputs and exclusion codes (`features.py`), methods (`methods.py`), the evaluator and system policy (`evaluate.py`), the decision ledger, experiments, gates, development diagnostics (`diagnose.py`), the workbench report (`report.py`), `/api/di` (`api.py`), CLI |
| `docs/phase5/` | Phase 5: dataset audit, registered protocol, model, results, operator workflow, red team, owner actions, Track P status; `results/` holds the published summaries |
| `src/urjasetu/investigate/` | The reliability investigation workbench (inv-1.0): SYNTHETIC fixture (`fixture.py`), loader, minute classes and episodes (`engine.py`), point-in-time snapshot, reasons, caveats, abstentions, event-history queue and baselines (`prioritise.py`), datasets, clocks, reviews, report and provenance (`service.py`), `/api/investigate` (`api.py`), the offline demo (`cli.py`) |
| `web/src/workbench/` · `web/src/home/` | The `/workbench` view, its charts and typed API client; the `/` home page and the `/research` archive |
| `web/scripts/render-workbench.mjs` | `make inv-screenshots`: captures the workbench screenshots, index and ZIP from a running local server |
| `scripts/capture_workbench_fixture.py` | Prints a trimmed, clock-pinned capture of the workbench API for the web unit tests |
| `docs/workbench/` | The decision behind the workbench |
| `web/src/earlywarning/` | The Phase 5 `/earlywarning` workbench (12-step journey, location cards, status ladder, registered results with erratum E2's S-5 reading) and its API client |
| `web/src/watchlist/` | The Phase 4 `/watchlist` view (13-step operator journey, asset cards, registered result) and its API client |
| `web/scripts/render-watchlist.mjs` | `make flex4-screenshots`: captures the `/watchlist` screenshots, index and ZIP from a running local server |
| `web/scripts/render-earlywarning.mjs` | `make di-screenshots`: captures the `/earlywarning` screenshots, index and ZIP from a running local server |
| `scripts/di_describe_holdout.py` | Phase 5 DESCRIPTIVE figures from the clean-tree Track S holdout run (never a gate), written to `docs/phase5/results/di_holdout_descriptive.json` |
| `docs/phase3/` | Phase 3: viability diagnosis, protocol and gate, results; `results/` holds the published summaries |
| `web/src/flex/` | The advisory-first `/flex` web view (12-step journey on flex v2, H1–H8 results, the gated v1 result, the architecture diagram) and its API client |
| `web/scripts/render-submission.mjs` | `make submission`: renders the Phase 2 deck PDF, screenshots, ZIP and architecture files from a running local server |
| `docs/prototype/` | Phase 2: reconnaissance, registered protocols, data, results, safety, economics, v2 model note, deck source; `results/` holds the published summaries |
| `src/urjasetu/schemas.py` | Typed models and safety config (pipeline) |
| `src/urjasetu/fleet_simulator.py` | Seeded synthetic fleet, outage-driven battery model, telemetry |
| `src/urjasetu/forecast.py` | eMARC and synthetic load, LightGBM quantile forecast, dispatch targets |
| `src/urjasetu/grid_stress.py` | IEX prices, grid-stress flags, daily target planner |
| `src/urjasetu/pipeline.py` | The end-to-end run, shared by the demo and the API |
| `src/urjasetu/weather.py` | Open-Meteo geocoding and cached historical weather |
| `src/urjasetu/outage_risk.py` | Next-3h risk classifier, synthetic outages, ESMI converter and replay |
| `src/urjasetu/dispatch_engine.py` | Explainable, safety-constrained dispatch |
| `src/urjasetu/safety_gate.py` | Independent re-check of every selected household before it counts |
| `src/urjasetu/reliability.py` | Closed-loop battery model and scenario comparison |
| `src/urjasetu/feeder_twin.py` | Assumed feeder designs and unbalanced power flow |
| `src/urjasetu/targeting.py` | Ranks real ESMI locations by poor evening supply |
| `src/urjasetu/settlement.py` | Indicative credits, unit economics and value streams |
| `src/urjasetu/notify.py` | Message templates, the send gate, the dry-run sender and DLT rows |
| `src/urjasetu/telephony.py` | Exotel calls into the call flow, SMS with DLT IDs, the call registry, prompt and keypress helpers |
| `scripts/notify_send.py` | Sends one planned message to one consenting person, or a dry run (`--household`, `--kind`, `--list`) |
| `scripts/export_dlt_templates.py` | Writes the SMS templates for DLT registration |
| `src/urjasetu/api.py` | Pipeline API over one pipeline run |
| `src/urjasetu/reporting.py` | CSV / JSON / text report |
| `src/urjasetu/lab/` | Scenario lab. Physics: `config`, `synth`, `engine`, `dispatch`, `eligibility`, `safety`, `domain`, `forecast`. Orchestration: `orchestration`. Measurement: `ledger`, `fairness`, `economics`, `measure`, `summary_stats`, `metrics`, `safety_metrics`, `paired_checkpoints`. Harness: `runner`, `report`, `cli`, `suite`, `audit`, `messages`, `provenance`, `safe_io`, `study_report`, `canonical_env`, `api/`. Physics also holds `time_features` (Stage 5L) |
| `docker/canonical-benchmark.Dockerfile` | Stage 5L canonical benchmark environment (non-production; with `canonical-requirements.txt`) |
| `protected_paths.txt` | Paths no result writer may touch (in addition to a built-in minimum set) |
| `evidence/` | The 30 archived run records that the tests read. `PUBLIC_COPY.json` lists them with their hashes |
| `scripts/archive_evidence.py` | Copies existing artifacts into a new evidence archive through the safe writer |
| `scripts/summarise_paired_attribution.py` | Re-derives the N-01 paired attribution summary from the archived per-checkpoint records |
| `scenarios/` | The lab's 21 presets |
| `scripts/` | Demo, server, data preparation and studies |
| `web/` | Landing page and scenario simulator (React + TypeScript) |
| `console/` | Operator console for the pipeline (React) |
| `tests/` | Pipeline and server tests; `tests/lab/` holds the lab's tests |
