# Earlier work in this repository

The product is the virtual power plant in [`docs/vpp/`](vpp/). Before it the team built and tested other ideas for the same problem. Their code still runs, their tests still pass, and their
published results are here, **also where the idea failed**. All of it is simulated or synthetic. None of these figures belongs to the product, and none may be compared with its 7.9%.

| Earlier prototype | Code and page | Rules fixed before the test | Outcome |
|---|---|---|---|
| Scenario lab: inverter batteries on four transformers with 100 homes each | `src/urjasetu/lab/`, `/app` | [Model](MODEL_AND_ASSUMPTIONS.md), [safety](SAFETY_AND_FAILURE_MODES.md) | [Benchmark of 21 presets](FINAL_BENCHMARK_REPORT.md). Coordination helps in some presets, does nothing in others and harms in some |
| Charging coordination (flex v1) | `src/urjasetu/flex/` | [Protocol, part I](prototype/03_EXPERIMENT_PROTOCOL.md) | [Results](prototype/08_RESULTS.md). Fewer interruptions in the model, but **it failed its test of not harming a family's backup** |
| Voluntary advice to save power (flex v2) | `src/urjasetu/flex2/`, `/flex` | [Protocol, part II](prototype/03_EXPERIMENT_PROTOCOL.md) | [Results](prototype/08_RESULTS.md). **5 of 8 claims failed** and one was inconclusive |
| Targeted advice and operator support (phase 3) | `src/urjasetu/flex3/` | [Protocol and gate](phase3/02_PROTOCOL_V3_AND_DECISION_GATE.md) | [Results](phase3/03_RESULTS.md). **Every arm failed** |
| Which transformer to inspect first (phase 4) | `src/urjasetu/flex4/`, `/watchlist` | [Protocol](phase4/02_PROTOCOL_V1.md) | [Results](phase4/06_RESULTS.md). **Claim not supported**: a simple list by event history was the better choice |
| Which supply problem to look into first (phase 5) | `src/urjasetu/di/`, `/earlywarning` | [Protocol](phase5/05_BASELINES_AND_EVALUATION_PROTOCOL.md) | [Results](phase5/07_RESULTS_AND_DECISION_VALUE.md). **Not shown.** No real data was obtained |
| Reliability workbench | `src/urjasetu/investigate/`, `/workbench` | None | [Decision](workbench/00_PRODUCT_DECISION.md). It orders cases by event history, because no model did better. **It has [known faults](#known-faults-in-the-reliability-workbench)** |
| Pipeline for public Pune data | `src/urjasetu/*.py`, `/console/` | None | Runs on synthetic data unless you prepare the public files ([guide](EARLIER_PROTOTYPES_GUIDE.md#real-data-optional)) |

**Do not run a registered test again.** Its seeds were used once. The commands with `holdout` in the name exist so that the published files can be checked against the code.

## Known faults in the reliability workbench

The workbench at `/workbench` (version inv-1.0) is an earlier prototype on made-up data. **It is not part of the product, and no product result uses it.** A review on 26 December 2026
found three faults. We ran this copy again on 28 December and all three are in it:

1. **The order ignores days without readings.** Places are ranked by a plain count of long interruptions. In the default view, Site 14 has 5 in 18 days with enough readings and ranks below
   Site 10, which has 7 in 28. For each such day, Site 14 has more.
2. **A place with many interruptions can be told to wait.** Site 08 has 5 recorded, but too few complete days to be ranked. The first advice is "Wait for more observed days".
3. **Silence can look like good supply.** A meter that stops for the last 2.9 days, or gives nothing from 18:00 to 22:00 every evening, is shown as "No recent interruption" without a
   warning about the gap.

Do not use its order to plan visits. The team has a later version that changes these rules. It is not here, because it was not tested together with this release.

How to run them: [`EARLIER_PROTOTYPES_GUIDE.md`](EARLIER_PROTOTYPES_GUIDE.md).

The documents here are the ones that the code, the tests or that guide cite. They are records: they may name documents of the team's working repository that are not in this copy.
