# Final verification

*The release this led to: [`FINAL_RELEASE.md`](FINAL_RELEASE.md). Sections 1 to 7 describe the state before it, when nothing had been pushed.*

What was checked before the prototype was frozen, on 2026-12-27. Everything was run on one Mac, on the team's own computer.
No GitHub Actions run was used and nothing was pushed. This file says what passed, what did not at first, and what was not checked.

## 1. What was checked

| | |
|---|---|
| Branch | `release/final-round-vpp`, local only, no upstream |
| Base | `b3601cc6f771b5961e08a75baaf475feccc45eb8` |
| Commit checked | `2f6222a`. Later commits add this file and correct the screenshot script. One later change touches the product: section 7 |
| Engine | `vpp-1.0`, safety rules `vpp-safety-2`, code fingerprint `76019a8d91ed3c69…` |
| Machine | Apple silicon Mac, macOS 27.0.1, 10 processor cores |
| Versions | Python 3.12.13, Node 26.13.1, NumPy 2.4.6, SciPy 1.18.1, LightGBM 4.7.0, pandapower 3.5.6 |

## 2. A fresh clone, set up as `RUNNING.md` says

The branch was cloned into an empty folder and every step below ran there, not in the folder where the work was done.

| Step | Result |
|---|---|
| `make setup`, `make web-install`, `make build` | Passed. `npm ci` reported 0 known vulnerabilities |
| `make lint`, `make typecheck` | Passed. No type error in 154 files |
| `make web-lint` | Passed, with warnings about React effects. None is an error |
| `make web-test` | 60 tests of the web app and 36 of the older console passed |
| Python tests, default set of 1,617 | **1,615 passed, 2 skipped, 0 failed** |
| Python tests marked slow | 23 passed |
| Browser tests, real server and engine | **76 passed**, 30 of them accessibility checks |
| `scripts/vpp_demo_manifest.py` | "The demonstration matches its manifest." |
| `scripts/vpp_benchmark.py reproduce` | "Matches the published file". All 40 one-time neighbourhoods gave the same numbers |
| Files left changed by the tests | None |

The two skipped tests are skipped on purpose. One belongs to the exact Mac on which old reference values were recorded. The
other needs a programme that pays back, and the test data has none.

The Python and browser suites were run in parallel parts, not with the single commands `make test` and `make e2e`. The parts
together are the whole set.

## 3. What did not pass at first

- **One browser test of an old prototype failed once.** On an earlier clone (`b097de9`) the test "the main call to action opens
  the working simulator" got the answer "Busy". The server runs two simulations at once and no more, and several test
  groups were running at the same time. The same file passed 18 of 18 when run alone, and the whole set passed on the
  final clone. The limit is intended and was not changed. The demonstration does not use that page.
- **Seven accessibility tests first ran against the wrong site.** Playwright uses a server that already answers on its port. An
  older copy of the project was running on port 8793, so one part of the browser suite tested that copy. We found it at
  the end. All 30 accessibility tests were then run again on free ports against commit `aa566fa`, and all passed. The seven
  cover pages of earlier prototypes, not the product.
- **An existing test caught our new scripts**, because they saved into `docs/` directly. They now write into a new folder under
  `runs/`, as every script here must.
- **The final red-team check found two false statements and eight larger weaknesses in the text.** All are fixed
  ([`RED_TEAM_REVIEW.md`](RED_TEAM_REVIEW.md), section 6). It also confirmed the energy and money by its own calculation.

## 4. The demonstration

| | |
|---|---|
| Scenario and seed | `n40`, seed 2026, evening of 2026-05-21 (SIMULATED) |
| Manifest | [`results/demo_manifest.json`](results/demo_manifest.json) |
| Configuration hash | `26afb0a59286d92b…` |
| Result | 10 homes asked, 9 took part, 2.20 of 2.75 kWh delivered, shortage 6.0 to 4.4 kWh, loss of ₹73, 8 entries in the record, chain intact |
| Script | [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md) |
| Pictures | `make vpp-screenshots` writes them to `deliverables/vpp/`, with the commit they came from |

## 5. The whole change, inspected

Between the base and the checked commit: 98 files added, 16 changed, none deleted.

| Looked for | Found |
|---|---|
| Keys, passwords, tokens | None |
| Personal data, telephone numbers, paths of this computer | None |
| Datasets, built files, pictures, archives | None. The largest file is source code of 55 kB |
| Changes to earlier results, protocols, engines or evidence | None. Correction C-01 changes `src/urjasetu/pipeline.py`, and its old and new results are both published |
| Broken links in the documents of this branch | None |

The 42 branches and tags recorded before the work began still point to the same commits, and all 7,408 files in the
preservation backup are identical to the files on disk.

## 6. What was not checked

- **No real battery, inverter, meter, plug, message, payment or feeder.** Nothing here shows that the idea works in a home.
- **No other computer.** Linux, Windows and Python 3.11 were not tried on this branch before the release. The last digits of a result can differ on
  another processor. (Linux was tried after it: see the end of this file.)
- **No hosted run.** The single GitHub Actions run needs the owner's decision.
- **No person outside the team** has reviewed the engineering, the safety limits or the Hindi and Marathi messages. The reviews
  were made by AI agents.
- **Security** was checked only for a tool used on one computer: no login exists, and it must not be put on the internet.
- Prices and sources were read once, on 2026-12-27, and will change.

## 7. One change after the freeze

On 2026-12-27, during a walk through the demonstration, the settlement page showed ₹21 − ₹30 − ₹20 − ₹43 with a total of −₹73. The
total was right (−₹73.14), but the rounded lines add to −₹72. The money boxes and the home table now show paise, and each total
adds the lines as shown. The headline still says ₹73.

| Check after the change | Result |
|---|---|
| Web unit tests | 61 passed, one of them new |
| Browser tests, in three parts on free ports | **77 passed**, one of them new: it adds up every money column at three price sets |
| Lint, type check and build of the web app | Passed, with the same kind of warnings as before |
| Python | No Python file changed, and the engine fingerprint is the same. Four test files that cover the API, the settlement, the experiment code and the published results were run again: 60 passed |

## 8. Hardening after the demonstration (product vpp-1.1)

*Added on 27 December 2026.* Sections 1 to 7 describe the frozen commit `c40a64b` and one change after it. This section describes the hardening on top of it, released as
prototype v1.1. The findings behind it, each with its cause: [phases](PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md), [stops](BATTERY_RUNTIME_SAFETY_VALIDATION.md),
[evenings](SCENARIO_REPRESENTATIVENESS.md), [accounts](SETTLEMENT_ACCOUNTING_RECONCILIATION.md).

### What was run on the final files

| Check | Result |
|---|---|
| Python tests, one process for each file | **1,781 passed, 1 skipped**, 23 slow ones left out here and run below. The skipped one is meant to skip: its price does not exist in that fixture |
| Slow scenario suite | 23 passed |
| Lint, type check | Passed, 160 source files |
| Web unit tests, console unit tests | 81 passed, 36 passed |
| Browser tests, four parts on free ports | **87 passed**, 30 of them accessibility checks |
| Web lint | No error. 29 warnings, 24 at the frozen commit. Two are of a new kind, components made while drawing: both are small functions handed to a table. None was silenced |
| Install and build from nothing in a temporary clone with the uncommitted files laid on top | Passed. All 95 built files are identical to the project's |
| Pictures | 24, taken last, from this working tree. Copy in the repository: [`screenshots/`](screenshots/README.md). Their index names the commit before the release and the fingerprint of the files that were not yet committed. The older set is kept |
| Links in 278 places of the documents | None broken |
| The demonstration: four evenings, eleven views each, after a reset, in a new session and in the clone | The same 44 hashes every time |
| `demo_manifest.json` (engine vpp-1.0) and `demo_manifest_vpp-1.1.json` | Both match |
| Three evenings each of `demo_evenings.json`, `demo_evenings_missed.json` and `demo_evenings_high_demand.json`, run again | All match |

### What did not change

The engine's code fingerprint is still `76019a8d91ed…`. It covers forecast, planner, battery limits, safety, simulation, settlement and the experiment script. The published results of the one-time
test, the historical manifest and every earlier result file are byte for byte those of `c40a64b`. No seed of a one-time test was run.

### What did not pass at first

- One older test, `test_concurrent_simulations_are_capped`, failed once while five test processes shared the computer. It allows half a second for two runs to start. It passes alone
  and was not changed.
- Two attempts of the evening comparison crashed before any figure was saved ([`SCENARIO_REPRESENTATIVENESS.md`](SCENARIO_REPRESENTATIVENESS.md), section 6).
- One browser test failed in the last full round: it still expected a sentence that had just been reworded. The words were updated, not the figures, and that file was run again.
- Several of our own new tests first expected wrong amounts. We worked out the right amount before changing the test each time.
- The hostile review found six false statements on the pages or in the README. Its recheck found three more, on quiet evenings, in or near an option that was added the same day. Its closing
  check found a wrong piece of advice on evenings with a loaded transformer. **Our first correction of that was itself wrong** on evenings with missing power as well and with several
  transformers, and the second brought one false sentence at 400 and 2,000 homes. The third counts every home on its own transformer, in one place in the code, and
  two sentences that still used the old count followed
  ([`RED_TEAM_REVIEW.md`](RED_TEAM_REVIEW.md), section 7).
- The accounting recheck found a false alarm in our own repair ([`SETTLEMENT_ACCOUNTING_RECONCILIATION.md`](SETTLEMENT_ACCOUNTING_RECONCILIATION.md), section 7).
- One browser test failed while four browser test runs and the reviewer shared the computer: the console answered "Other simulations are running". The cause was real. Leaving the comparison page
  before its first result (about 13 seconds) and picking an evening started the same calculation twice, and the two took both working places of the server. A second request now
  waits for the first result without taking a place. Tested.
- The formatter was once run over the whole repository by mistake and rewrote 196 committed files, engine files among them. Each was proven to be its committed version plus
  formatting only, and was put back to its committed bytes. The engine fingerprint shows it.

### What was not checked

Everything in section 6 still holds: no real home, device, street or payment, one computer, no hosted run, no person outside the team. In addition, the registered one-time test was not repeated with the grid check, and the
yearly payment was not calculated again with it.

### After the release: the first run on Linux

The push of release v1.1 started one GitHub Actions run (in the team's private repository) on Linux. **It failed.**

| Job | Result |
|---|---|
| Python tests | 1,779 passed, 2 skipped, **1 failed**: `test_the_evenings_left_out_can_be_run_again` |
| Python lint and types; web lint, types, unit tests and builds | Passed |
| Slow scenario suite, browser tests | **Not run**, because the Python job failed |

The failure concerns one published evening outside the demonstration, seed 987142 ([limitation 51](KNOWN_LIMITATIONS.md)). The three demonstration evenings and both manifests matched. The owner chose
to document this and to leave the code and the test as they are, so later runs on this branch fail in the same way.

### The public copy on Linux, run in full

On 27 December 2026 the code of the public copy was installed from its own instructions and run on a fresh Ubuntu 24.04 (Python 3.12.3, Node 22.24, ARM) on the team's Mac.

| Check | Result |
|---|---|
| Set-up, production build, lint, types, web unit tests (81 and 36) | Passed |
| Python tests | 1,779 passed, 2 skipped, **1 failed**, the same test as on GitHub |
| Slow scenario suite | 23 passed |
| Browser tests | 86 passed, **1 failed**: "a quiet forecast does not promise a quiet evening" |
| Demonstration evenings and both manifests | Match |

On emulated Intel (QEMU) the Python tests gave the same totals, after two reruns: one of six parts crashed at first and passed file by file, apart from the known test, and one test
missed its 30-second limit on a single emulated processor and passed with more.

Both failures come from the same evening and the same cause. It affects 10 of the 200 published evenings and none of the totals ([limitation 51](KNOWN_LIMITATIONS.md)). No other failure appeared.

### The public repository, before publication

On 28 December 2026 the public repository was cloned into an empty folder on the reference Mac and set up with the commands of its `README.md`. After these runs only documents were edited.

| Check | Result |
|---|---|
| `make setup`, `make web-install`, `make build` | Passed. `npm` reported 0 known vulnerabilities |
| Python lint and types; web unit tests | Clean; 81 and 36 passed |
| Python tests, one process for each file, five at a time | 1,781 passed, 1 skipped |
| Slow scenario suite | 23 passed |
| Browser tests, three parts at the same time, each with its own server | 86 passed, 1 failed at first, see below. It passed when run alone, twice |
| Demo manifests, the three evenings and the count of missed evenings | Match |
| Docker image | Builds and becomes healthy. Every page answers, and the demo manifest matches inside it |
| Secrets, private details, links, headline figures, checksum of the deck | Gitleaks found nothing. The rest is checked by `scripts/check_documents.py` and by hand |

The browser test that failed at first, "the main call to action opens the working simulator", belongs to an earlier prototype. Its page showed "Busy. 2 simulations are already running", which is the
server's intended limit, met because three parts shared the computer. The same thing happened before (section 3). Run the browser tests alone.
