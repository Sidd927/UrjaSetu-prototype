# Running UrjaSetu

_Last updated 28 December 2026, for product `vpp-1.1`. Everything is a **simulation**: no part contacts a household, a device or the grid._

This guide covers the product: the virtual power plant at `/`. The older engines and studies in this repository have their own guide,
[`docs/EARLIER_PROTOTYPES_GUIDE.md`](docs/EARLIER_PROTOTYPES_GUIDE.md).

## Requirements
- **Python 3.12** (3.12 is used in CI and in all documented runs; the package metadata allows 3.11, which was not tried for this release)
- **Node 22.22.2+ (22.x), 24.15+ (24.x) or 26+.** The limit comes from jsdom in the unit tests of `web/`. Node 20, 23 and 25 are not supported
- `make` and `git`, on **macOS or Linux**. On macOS, LightGBM needs the OpenMP runtime: `brew install libomp`
- Internet for the set-up only. Tests, server and demo run offline afterwards; fonts are bundled
- **No dataset, API key or account**

## Setup
```bash
git clone https://github.com/Sidd927/UrjaSetu-prototype.git
```
```bash
cd UrjaSetu-prototype && make setup && make web-install && make build
```
`make setup` creates `.venv`, installs the pinned dependencies (`requirements-dev.txt`, `constraints.txt`) and checks LightGBM and pandapower. `make web-install`
runs `npm ci` in `web/` and `console/`. `make build` builds both front ends.

Without `make`: `python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt -c constraints.txt && .venv/bin/pip install -e . --no-deps`,
then `npm ci && npm run build` in `web/` and in `console/`. `requirements.txt` holds the runtime pins only, and the Docker image installs just that.

## Start
```bash
make serve
```
Open <http://127.0.0.1:8000>. One server provides the API and the web pages. If the port is taken: `PORT=8010 make serve`.

| Address | What |
| --- | --- |
| `/` | What it is, one evening replayed, what is real |
| `/platform`, `/about` | How each part works and where its limits come from; what stands between this and a real street |
| `/operator`, `/forecast`, `/fleet`, `/operator/event`, `/dispatch`, `/settlement`, `/scenarios` | The operator console: the whole event, from forecast to report |
| `/research` | Experiment results, failures included, and every earlier prototype |
| `/api/vpp/docs`, `/api/vpp/openapi.json` | The API of the product |
| `/health`, `/api/ready` | Liveness; readiness (503 for a few seconds after the start) |
| `/research/workbench`, `/app`, `/console/`, `/watchlist`, `/flex`, `/earlywarning`, `/stage5m`, `/docs` | Earlier prototypes and their API, all SYNTHETIC or SIMULATED |

The server binds to 127.0.0.1 and has **no login**, so do not expose it ([`docs/SECURITY.md`](docs/SECURITY.md)). It refuses request bodies over 64 kB (413) and runs at most
two simulations at once (a third gets 429). No environment variable is needed. `.env.example` lists the optional overrides.

## Container
```bash
docker build -t urjasetu .
```
```bash
docker run --rm -p 127.0.0.1:8000:8000 urjasetu
```
Then open <http://127.0.0.1:8000>. Give Docker about 4 GB of memory. There is no public deployment ([`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)).

## The demo and the experiments
Open `/` after `make serve` and press "Run the demo evening". It needs no data download, credentials or network access.
The demo opens on 40 homes, one transformer, the **typical** evening (seed 987071). **Reset demo** in the console starts the open evening again and
gives the same numbers. The menus in the console open 400 or 2,000 homes, and the favourable (seed 2026) or adverse (seed 987002) evening. Each browser tab has its own demo session, held in
the server's memory; a server restart clears them all. Messages, dispatch and payments are simulated: nothing is sent,
switched or paid, and no environment variable changes that.

```bash
.venv/bin/python scripts/vpp_compare_circuit_limit.py      # C-01: old against corrected per-home limit, about 5 s
.venv/bin/python scripts/vpp_benchmark.py development      # six methods, 20 development neighbourhoods, about 35 s
.venv/bin/python scripts/vpp_benchmark.py sensitivity      # the same seeds, one assumption made worse at a time, about 50 s
.venv/bin/python scripts/vpp_benchmark.py conditions       # the same seeds: battery ownership, shortage length, battery type, about 20 s
.venv/bin/python scripts/vpp_explain_backup.py             # after the one-time run: which cuts cost a family backup, about 15 s
.venv/bin/python scripts/vpp_demo_manifest.py --product    # do the evenings on the site still show the recorded numbers? about 10 s
.venv/bin/python scripts/vpp_demo_manifest.py              # the same for the frozen engine vpp-1.0 (seed 2026, no grid check), about 5 s
.venv/bin/python scripts/vpp_evenings.py --check           # the typical, favourable and adverse evening against their published figures, about 10 s
.venv/bin/python scripts/vpp_evenings.py                   # 200 evenings with and without the grid check, six processes, about 4 min
.venv/bin/python scripts/vpp_evenings_missed.py --check    # three evenings of the count that includes evenings without an event, about 10 s
.venv/bin/python scripts/vpp_evenings_high_demand.py --check  # three quiet evenings planned for high demand, about 10 s; without --check all 84, about 1 min
.venv/bin/python scripts/vpp_supply_check.py               # the assumed power available, varied, about 25 s
.venv/bin/python scripts/vpp_demo_context.py               # the demo evening against 120 other random seeds, about 30 s
.venv/bin/python scripts/vpp_verify_report.py report.json  # checks a downloaded event report: content digest and audit chain
.venv/bin/python scripts/vpp_benchmark.py reproduce        # repeats the published one-time run and compares, about 70 s
.venv/bin/pytest tests/vpp tests/test_circuit_limit.py     # the tests of the virtual power plant, about 4 min
```
The one-time experiment (`scripts/vpp_benchmark.py confirmatory`, seeds 986001 to 986040) **was run on 2026-12-27** and is
published. The command now refuses to run. `reproduce` repeats those seeds, compares every number with the published file and
ends with `Matches the published file`.

| Command | Writes (git-ignored, never overwritten) | Published copy |
| --- | --- | --- |
| `vpp_compare_circuit_limit.py` | `runs/vpp-circuit-limit/<stamp>/comparison.json`, manifest | `docs/vpp/results/circuit_limit_comparison.json` |
| `vpp_benchmark.py` | `runs/vpp-benchmark/<stamp>/results.json`, `per_seed.json`, SHA-256 manifest | `docs/vpp/results/benchmark_*.json` |
| `vpp_demo_context.py` | `runs/vpp-demo-context/<stamp>/`, manifest | `docs/vpp/results/demo_context.json` |
| `vpp_explain_backup.py` | `runs/vpp-backup-losses/<stamp>/`, manifest | `docs/vpp/results/backup_losses.json` |
| `vpp_supply_check.py` | `runs/vpp-supply-check/<stamp>/`, manifest | `docs/vpp/results/supply_ratio.json` |
| `vpp_demo_manifest.py --write` | `runs/vpp-demo-manifest/<stamp>/`, manifest | `docs/vpp/results/demo_manifest.json` (history, never replaced) |
| `vpp_demo_manifest.py --product --write` | the same folder | `docs/vpp/results/demo_manifest_vpp-1.1.json` |
| `vpp_evenings.py` | `runs/vpp-evenings/<stamp>/`, manifest | `docs/vpp/results/demo_evenings.json` |
| `vpp_evenings_missed.py` | `runs/vpp-evenings-missed/<stamp>/`, manifest | `docs/vpp/results/demo_evenings_missed.json` |
| `vpp_evenings_high_demand.py` | `runs/vpp-evenings-high-demand/<stamp>/`, manifest | `docs/vpp/results/demo_evenings_high_demand.json` |

The `/research` page reads the published copies. A missing file is shown as not published.

```bash
make serve                        # in one terminal
make vpp-screenshots              # in another; PORT=8010 if the server uses another port; about 40 s
```
This runs the typical evening from forecast to report, the adverse evening, a refused event and the 400-home neighbourhood in its own demo
session. Every run writes a **new** folder `deliverables/vpp/<product>_<time>/` (git-ignored) and never touches an older one: 24 pictures at 1440 pixels and
on a phone, a `README.md` index (homes, evening, seed and evidence class of each picture, and the code they came from), `index.json` with the SHA-256
of each picture, and `UrjaSetu_VPP_Screenshots.zip`. `deliverables/vpp/INDEX.md` lists all sets. If files are not committed, the index says so and gives
a fingerprint of the changed files. The run stops if the code changes meanwhile. The older set of vpp-1.0 stays in `deliverables/vpp/screenshots/`.
The set of the v1.1 release is also in the repository, in `docs/vpp/screenshots/` (24 pictures, without the ZIP).
It refuses a server that is not on this machine.

**The submission files** are in `submission/final_submission/`. Two small scripts in its `source/` folder build the diagram and the pictures:
```bash
cd submission/final_submission
node source/build_architecture.mjs                                              # architecture diagram: SVG, PNG, PDF
node source/capture_screenshots.mjs http://127.0.0.1:8000 "$PWD/screenshots"    # 17 pictures; needs `make serve`
```
The pictures of the `README.md` are cropped, compressed copies of these, in `docs/assets/readme/`.

## Tests
```bash
make check                                              # ruff, mypy and the default Python suite, 10 to 20 minutes
```
```bash
.venv/bin/pytest -m slow                                # the slow scenario suite
```
```bash
make web-test                                           # unit tests of web/ and console/
```
```bash
make web-lint                                           # oxlint: no error, 29 known warnings in web/
```
```bash
cd web && npx playwright install chromium && cd ..      # once; on Linux: --with-deps chromium
```
```bash
make e2e                                                # browser and accessibility tests; needs `make build`, starts its own server
```
```bash
python3 scripts/check_documents.py                      # links, headline figures, deck checksum and file manifest
```

Run the suites **one after another**. The server allows two simulations at once, so suites that share the computer can get the answer "Busy".

| Suite | macOS, Apple silicon | Linux |
| --- | --- | --- |
| Default Python suite, 1,782 tests | 1,781 passed, 1 skipped | 1,779 passed, 2 skipped, **1 failed** |
| Slow scenario suite, 23 tests | 23 passed | 23 passed |
| Browser tests, 87 of which 30 for accessibility | 87 passed | 86 passed, **1 failed** |
| Unit tests, `web/` and `console/` | 81 and 36 passed | 81 and 36 passed |

- **Skipped by design:** one test needs a programme that pays back, and its fixture has none. A second one compares values recorded on the team's reference Mac, so
  every other machine skips it.
- **The two Linux failures are known** and have one cause ([limitation 51](docs/vpp/KNOWN_LIMITATIONS.md)): `test_the_evenings_left_out_can_be_run_again` and the browser test
  "a quiet forecast does not promise a quiet evening". Both were left strict.
- Before the browser tests, check that nothing else answers on port 8765, because Playwright reuses a running server. `E2E_PORT=8811 make e2e` uses another port.
- A session guard fails the Python run if a protected file (`docs/`, `submission/`, `scenarios/`, `evidence/`, top-level documents) changes during the tests.

What each group of tests covers, with its history: [test inventory](docs/EARLIER_PROTOTYPES_GUIDE.md#test-inventory-and-history).

**On GitHub**, `.github/workflows/ci.yml` runs on every push to `main`: the documents check, the front ends, the complete Python and browser suites on macOS, and on Linux
the installation, lint, types, slow scenarios, the demonstration figures and the container. The complete Linux suite, with its two known failures, is
`.github/workflows/linux-full-suite.yml`, started by hand.

## Front-end development
```bash
make serve
```
```bash
cd web && npm run dev
```
The second command, in another terminal, serves the web app with hot reload on port 5173 and passes `/api` to port 8000.

## Earlier prototypes, real calls and public data
All of it is in [`docs/EARLIER_PROTOTYPES_GUIDE.md`](docs/EARLIER_PROTOTYPES_GUIDE.md): the reliability workbench, the real-data pipeline and its console, the scenario lab, flex v1 and v2,
Phases 3, 4 and 5, "Notifications", "Real data" and the layout file by file. Where a page says "see RUNNING.md" for one of these, look there.

## Layout
| Path | Purpose |
| --- | --- |
| `src/urjasetu/server.py` | The server: every API and both web apps on one address |
| `src/urjasetu/vpp/` | The engine: homes and supply (`world.py`), readings (`telemetry.py`), `forecast.py`, `battery.py`, `eligibility.py`, planner (`dispatch.py`), independent safety check (`safety.py`), simulation (`twin.py`, `season.py`), `settlement.py`, `economics.py`, power flow (`network.py`), simulated messages (`notifications.py`), audit chain (`events.py`), experiments (`benchmark.py`), demo state (`service.py`), API (`api.py`) |
| `src/urjasetu/vpp/ops/` | Added in vpp-1.1: grid check by phase (`grid.py`), each home from planning to its end (`lifecycle.py`), three accounts (`accounts.py`), three evenings (`evenings.py`), closing lists (`lessons.py`) |
| `web/src/vpp/` | Website, operator console, charts and typed API client |
| `scripts/vpp_*.py` | Experiments and checks (table above) |
| `docs/vpp/` | Architecture, models, experiments, reviews, limits, demo script; published results in `results/` |
| `tests/vpp/`, `web/e2e/` | Python tests and browser tests of the product |
| `submission/` | Approved deck, architecture diagram, screenshots, registers |
| Everything else | Earlier prototypes: [layout file by file](docs/EARLIER_PROTOTYPES_GUIDE.md#layout-of-the-whole-repository-file-by-file) |

## Troubleshooting
- `No module named ...` or `scikit-learn is required for lightgbm.sklearn`: run `make setup` again.
- `make doctor` fails, or macOS reports a LightGBM `libomp` error: `brew install libomp`.
- The page says "The web app is not built": run `make build`.
- "Cannot reach the local API": start the server with `make serve`, then reload.
- Port in use: `PORT=8010 make serve`.
- pandapower needs NumPy below 2.5, which is why NumPy is pinned at 2.4.6.

## Maintaining this file
Update it in the same change whenever a dependency, command, script, environment variable, service, output file or test count changes.
