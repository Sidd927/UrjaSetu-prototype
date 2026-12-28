# 09 — Operator UI and demo guide (Phase 4)

_The UI shows a **SIMULATED** synthetic subdivision. Nothing in it is a real asset, a real outcome or an issued work
order. It is a local prototype. No public deployment was made, and the existing server is unauthenticated, so it must
not be exposed (`12_OWNER_ACTIONS.md`)._

## 1. Run it locally

```bash
make build
```

```bash
make serve
```

Open `http://127.0.0.1:8000/watchlist`. Without a build, the same report is available from the command line:

```bash
.venv/bin/python -m urjasetu.flex4.cli demo --seed 965001
```

That writes `runs/flex4/<UTC>-<hex>/watchlist.json` with a SHA-256 `MANIFEST.json`, and prints the watch-list and the
equal-budget comparison. Exact commands, ports and outputs are in `RUNNING.md` (Phase 4).

**API** (`/api/flex4`, FastAPI, mounted by `urjasetu.server`):

| Endpoint | Returns |
|---|---|
| `GET /meta` | Versions, method labels and kinds, the action catalogue, metric definitions, data variants, seed ranges, "live integrations: none" |
| `POST /runs` `{seed, k, budget, data_variant}` | The 13-step bundle for one subdivision (`report.py`), cached in-process (8 entries) |
| `GET /results`, `/dev-results`, `/calibration` | The published summaries in `docs/phase4/results/`, or an RFC 9457 404 |

- Every response carries `X-UrjaSetu-Mode: SIMULATION`.
- Calibration and holdout seeds are refused (422 `reserved_seed`), as is every earlier phase's seed.
- Unknown fields are refused (422 `invalid_request`). A work-order field cannot be smuggled in.

## 2. The 13 steps (mission §16) and where each one is

| # | Step | On the page | Data |
|---|---|---|---|
| 1 | Select area and horizon | Subdivision (demonstration seed), the fixed 30-day horizon, K, budget, data quality | Inputs |
| 2 | Renewable-gap and system context | Gap tiles, gap share by hour (28 days), roster by feeder, the "how the gap reaches a DT" caveat | History only |
| 3 | Feeder / DT population and data completeness | Metered share, usable meter blocks, lag, stale readings, confidence counts, feeders table | Decision-time |
| 4 | Top-K watch-list | Ranked table; each row says NOT ISSUED; select a row to open its card | Decision-time |
| 5 | Risk, consequence, confidence, freshness | The asset card (§3) | Decision-time |
| 6 | Reasons | Reason codes with their measured values | Decision-time |
| 7 | Feasible actions and prerequisites | The card's likely action, cost, lead time, receiver; the action catalogue with prerequisites, time, cost, electrical change and failure conditions | Decision-time |
| 8 | Allocate the budget | UrjaSetu's visit plan: day, predicted action, predicted cost, within budget, cumulative spend | Decision-time |
| 9 | Compare methods under the same budget | All 11 methods; the oracles are labelled "not deployable"; a one-line reading that says one subdivision proves nothing | Hindsight |
| 10 | Simulate interventions | What the field rule decided on each visit, executed or deferred, lead time, whether it took effect in the horizon | Hindsight |
| 11 | Reliability, electrical, cost outcomes | Avoided gap and all-hours CIH, avoided operations and unserved energy, spend, deferred and capital; per-DT before and after | Hindsight |
| 12 | False positives, missed critical, adverse | False alerts with their reasons, critical DTs outside the top K, harmed DTs, harmed receivers. Below it: the registered result (holdout, then development), with every FAIL shown and a headline that names the best transparent method and says it, not UrjaSetu, is the recommendation | Hindsight |
| 13 | Reproducible report | Run ID, seed, commit, engine, protocol, fingerprint, time zone, interval, archetype; "Download this report (JSON)"; the exact API request | Provenance |

**Two views, never mixed:**
- Steps 1–9 use only what the engineer could know at 00:00 IST on day 90. Step 9's hit rates are hindsight and are
  labelled so.
- A dashed banner introduces steps 10–12 as **SIMULATED OUTCOME**: hindsight from the synthetic truth, which no
  method saw.

## 3. The asset card (mission §16)

| Required field | Shown as |
|---|---|
| Synthetic asset ID | `SYN-F<feeder>-DT<nn>` |
| Rating / archetype | e.g. "100 kVA · dense_li", plus the archetype line: "Urban LT distribution box (MMC:MSC/DB/01/2018): 2 outgoing circuits, single-pole MCCB 90 A per circuit-phase, incoming gG fuse 160 A, full-load current 133 A per phase" |
| Forecast risk horizon | "30 days: days 90–119 from 00:00 IST on day 90" |
| Loading / headroom evidence | Highest circuit-phase vs its MCCB setting, with headroom in A; highest phase vs full-load current |
| Renewable-gap exposure | Share of its top-decile load in gap or post-restoration windows; rostered restorations in 30 days |
| Data confidence / missingness / lag | High / Medium / Low; DT meter and usable share; lag; reading age; recorded complaints |
| Reason codes | Step 6 |
| Recommended investigation / action | Step 7 |
| Feasibility and cost estimate | Step 7: cost, capital, lead time, receiver and share moved |
| "Not integrated / not issued" status | A red NOT ISSUED chip on the card and on every watch-list row; the full text in the API |

## 4. Tests that cover the UI and API

- `web/src/watchlist/WatchlistView.test.tsx` (4 tests), a component test with hand-built data. It covers:
  - the 13 steps, the SIMULATED and NOT ISSUED labels and card selection;
  - the oracle label and the outcome banner;
  - the registered FAIL, with the claim stated once;
  - the headline: it names the transparent method that won, says it is the recommendation, names a different
    outcome winner separately, and makes no recommendation for a supported claim or a summary without a headline;
  - a re-run on a budget change;
  - an unreachable API;
  - the wording of the comparison.
- `web/e2e/watchlist.spec.ts` (2 tests) runs against the real server and engine. It covers:
  - the default request, the `SIMULATION` header and the 13 steps;
  - 12 rows, each NOT ISSUED;
  - opening a card, and K = 6 re-running to 6 rows;
  - the published holdout block and its headline ("not UrjaSetu");
  - no console errors;
  - refusal of holdout and calibration seeds.
- `web/e2e/a11y.spec.ts` now includes `/watchlist`: axe, WCAG 2.1 A/AA, with no serious or critical violations.
- `tests/test_flex4_api.py` covers:
  - the API labels and refusals;
  - the card fields;
  - equal visits and budget;
  - **report = experiment**: the report's H, U and O-benefit numbers equal `experiment.evaluate` for the same seed;
  - provenance and the cache;
  - the CLI refusal.

## 5. Demo storyboard (3–5 minutes; for the team to record; not recorded)

The team records the local app.

| Time | Screen | Say (plain, no claims beyond the screen) |
|---|---|---|
| 0:00–0:25 | Top of `/watchlist`, SIMULATED chip | "A subdivision engineer has 12 crew visits and ₹3 lakh this month. Which transformers will trip in the evening renewable-gap window, and what can the crew do? Everything here is simulated." |
| 0:25–0:55 | Step 2 | "The state's gap is in the evening. It reaches a transformer through rostered shedding and the surge at restoration, not by itself." |
| 0:55–1:30 | Steps 3–5, open card #1 | "This DT's heaviest circuit runs above its 90 A MCCB setting at the evening peak. That, not the transformer's nameplate, is what trips (`04` §2.1). Confidence is high: metered, fresh reading." |
| 1:30–2:05 | Steps 6–8 | "Reasons, the likely action and its prerequisites. The visit plan fits the budget. Nothing is issued: an engineer decides." |
| 2:05–2:50 | Step 9 (seed 965001) | "The same visits and budget for every method. Here event history, the simplest method, finds more at-risk DTs: 10 of 12 against UrjaSetu's 7. UrjaSetu's plan avoids slightly more hours, 3,063 against 2,978. One subdivision proves nothing; the registered result decides." |
| 2:50–3:30 | Steps 10–12, the banner | "Hindsight from the simulation: what was done, what it avoided, the false alerts and the critical DTs we missed." |
| 3:30–4:15 | Registered result panel | "The registered test ran once, on 60 new synthetic subdivisions. The claim is not supported: six of ten criteria fail. Event history finds an at-risk DT on 96.7% of visits against UrjaSetu's 91.5%, and avoids as many gap-window hours: 13,546 against 13,519. Two negative controls also failed, because of how they were specified (`06` §8). The honest recommendation is event history." |
| 4:15–4:45 | Step 13 | "Every run has an ID, a commit and a fingerprint, and can be re-created." |

## 6. Screenshots

- `make flex4-screenshots` runs `web/scripts/render-watchlist.mjs`. It needs `make serve` running.
- It captures 11 images of the 13 steps and the registered-result panel from the local app with Playwright. It
  writes them, an index (`README.md`, with the run ID, commit and tree state) and `UrjaSetu_Phase4_Screenshots.zip`
  into `deliverables/phase4/`, which git ignores.
- It refuses a non-local base URL.
- ZIP files are not committed.
