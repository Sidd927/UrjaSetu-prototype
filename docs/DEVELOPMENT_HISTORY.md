# How UrjaSetu was developed

UrjaSetu was built between 21 October and 28 December 2026 by Siddhant Patil ([Sidd927](https://github.com/Sidd927)) and Abhishek Gore
([ABHISHEKGORE2305](https://github.com/ABHISHEKGORE2305)), with AI coding assistance as the [README](../README.md#licence-and-acknowledgements) says.

This repository starts with one clean commit. The step-by-step history, 142 commits up to 27 December, stays in the team's private working repository, because it
holds contact details and internal notes. The dates below come from those commits. Visitors cannot check them here.

All results are simulated or synthetic. Figures of earlier prototypes do not belong to the product.

## Timeline

| 2026 | What was built or tested | How it ended |
|---|---|---|
| 21 October | Engineering plan. First scenario lab with forecast, safety rules, a measure of reliability, a benchmark and a website (Siddhant) | Became the scenario lab at `/app` |
| 29 October to 1 November | Fleet simulator and safe dispatch, load forecast, outage risk, price signal, API, operator console, settlement, a year-long reliability study and a transformer model (Abhishek) | Became the pipeline for public Pune data at `/console/`. The data files are not included here |
| 2 to 3 November | Both lines joined. An independent safety gate, browser and accessibility tests, automatic checks and a container | First complete release |
| 22 to 28 November | Taking part by phone: messages, consent and key-press replies, then fixes from a code review (Abhishek) | Built, switched off by default. No household was contacted |
| 2 to 11 December | Measurement, run records, and why two computers can give slightly different results (Siddhant) | [Reports](provenance/), including limits that remain |
| 16 December | Research on the problem, the market and the sources | [Claims and sources](research/06_CLAIM_SOURCE_AND_ASSUMPTION_LEDGER.md) |
| 22 December | Charging coordination, then voluntary advice to save power | Charging coordination **failed** its test of not harming a family's backup. For the advice, **5 of 8 claims failed** and one was inconclusive ([results](prototype/08_RESULTS.md)) |
| 22 to 23 December | Targeted advice and operator support | **Every arm failed** ([results](phase3/03_RESULTS.md)) |
| 23 December | Which transformer to inspect first | **Not supported.** A simple list by event history was better ([results](phase4/06_RESULTS.md)) |
| 23 to 24 December | Which supply problem to look into first, and a reliability workbench | **Not shown** ([results](phase5/07_RESULTS_AND_DECISION_VALUE.md)). The workbench has [known faults](EARLIER_WORK.md#known-faults-in-the-reliability-workbench) |
| 27 December | The present product: the neighbourhood battery programme `vpp-1.1`, with its registered test, 200 further evenings, grid check and settlement | **6 of 14 registered claims held** ([register](vpp/EXPERIMENT_REGISTER.md)). Later exploratory run: 7.9% less shortage ([results](vpp/SCENARIO_REPRESENTATIVENESS.md)) |
| 28 December | Final pitch deck, and this public repository | [Release record](vpp/FINAL_RELEASE.md) |

## What the failed tests changed

- **Rules before results.** From 22 December the team wrote down each test's rules before its one-time run, and published the outcome also when it failed.
- **The family's backup comes first.** The product keeps a reserve in every plan, and a separate program checks the safety rules.
- **Refilling is part of the result.** The product counts the refill and checks it on each transformer phase.
- **Losses are shown.** The evenings on show lose money at the example prices, and the settlement page says so.

More on the earlier prototypes: [`EARLIER_WORK.md`](EARLIER_WORK.md). What this copy leaves out: [`ABOUT_THIS_COPY.md`](../ABOUT_THIS_COPY.md).
