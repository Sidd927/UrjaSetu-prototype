# Documents

Start with the first table. Everything below it is supporting detail. All results are simulated on synthetic homes.

## The product

| Read this | For |
| --- | --- |
| [Pitch deck, 15 slides](../submission/final_pitch_deck/final_candidate/UrjaSetu_Final_Round_Pitch_Deck_Final_Candidate.pdf) | The idea, the prototype and the results in ten minutes |
| [Demo runbook](vpp/DEMO_RUNBOOK.md) | The 15 steps of the guided demo |
| [Architecture](vpp/ARCHITECTURE.md) | Modules, API, data flow |
| [Implementation status](vpp/IMPLEMENTATION_STATUS.md) | What is built, simulated, partly built or proposed, with the proof for each |
| [Known limitations](vpp/KNOWN_LIMITATIONS.md) | All 51, before you quote a number |

## How it works

| Topic | Document |
| --- | --- |
| Thesis and requirements | [Thesis](vpp/PRODUCT_THESIS.md), [requirements](vpp/PRODUCT_REQUIREMENTS.md) |
| Forecast | [Forecasting and data](vpp/FORECASTING_AND_DATA.md) |
| Batteries and safety | [Model and rules](vpp/BATTERY_AND_SAFETY_MODEL.md), [stops while it runs](vpp/BATTERY_RUNTIME_SAFETY_VALIDATION.md) |
| Choice of homes | [Dispatch and fairness](vpp/DISPATCH_AND_FAIRNESS.md) |
| Transformer phases | [Phases and the grid check](vpp/PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md) |
| Money | [Settlement and economics](vpp/SETTLEMENT_AND_ECONOMICS.md), [how the accounts add up](vpp/SETTLEMENT_ACCOUNTING_RECONCILIATION.md) |
| Assumptions and sources | [Technical](vpp/TECHNICAL_ASSUMPTIONS.md), [engineering](vpp/ENGINEERING_ASSUMPTIONS.md), [sources](vpp/SOURCES.md) |
| Security and running it elsewhere | [Security](SECURITY.md), [deployment](DEPLOYMENT.md) |

## Evidence

| Topic | Document |
| --- | --- |
| 200 evenings, and the grid check on 93 of them | [Protocol](vpp/SCENARIO_PROTOCOL.md), [results](vpp/SCENARIO_REPRESENTATIVENESS.md), [files](vpp/results/) |
| The registered one-time test, 6 of 14 claims held | [Experiment register](vpp/EXPERIMENT_REGISTER.md) |
| What was checked for the release | [Release record](vpp/FINAL_RELEASE.md), [final verification](vpp/FINAL_VERIFICATION.md) |
| Critical reviews, by AI agents | [Red team](vpp/RED_TEAM_REVIEW.md), [strongest true case](vpp/GREEN_TEAM_REVIEW.md) |
| Which file proves which claim | [README claims](../submission/final_submission/CLAIM_EVIDENCE_REGISTER.md), [deck claims](../submission/final_pitch_deck/final_candidate/CLAIM_EVIDENCE_REGISTER.md) |
| Open questions for a pilot | [Open engineering questions](vpp/OPEN_ENGINEERING_QUESTIONS.md) |

## Earlier prototypes

[`DEVELOPMENT_HISTORY.md`](DEVELOPMENT_HISTORY.md) tells the story by date. The team tested other ideas for the same problem first. [`EARLIER_WORK.md`](EARLIER_WORK.md) sums up each one and how its test ended, and
[`EARLIER_PROTOTYPES_GUIDE.md`](EARLIER_PROTOTYPES_GUIDE.md) says how to run them. Their protocols and results are in `prototype/`, `phase3/`, `phase4/`, `phase5/`,
`provenance/`, `results/` and `workbench/`. None of their figures belongs to the product.
