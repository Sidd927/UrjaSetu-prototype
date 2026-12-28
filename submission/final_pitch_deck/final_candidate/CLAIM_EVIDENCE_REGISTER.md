# Claim and evidence register, final candidate

Every number and strong statement, slide by slide. Paths start at the repository root; `results/` means `docs/vpp/results/`. Public sources P1 to P4 are in [SOURCE_REGISTER.md](SOURCE_REGISTER.md).

**Kind.** *Public*: observed and published by others. *Simulated*: our software on synthetic homes. *Assumed*: our choice or price. *Proposed*: not built or not agreed. **Nothing in the deck was measured in a real home.**

**Two populations are never mixed.** The *200 evenings* are seeds 987001 to 987200: release v1.1, one street of 40 homes, exploratory. The *registered test* is engine vpp-1.0 without the grid check, 40 neighbourhoods of 400 homes, 28 days, run once. Only the line "6 of 14" on slide 13 comes from it, and the averages behind the cost model on slide 10.

## Slide 1, cover

| Claim | Source and calculation | Unit, period, population | Kind | Limitation |
|---|---|---|---|---|
| Working software prototype, tested in simulation | Tag `urjasetu-vpp-prototype-2026-12-27`; `docs/vpp/FINAL_VERIFICATION.md` | Release v1.1 | Simulated | No device or electricity company connected |
| Each battery powers only its own home | `docs/vpp/BATTERY_AND_SAFETY_MODEL.md`; exported energy is 0 in `results/demo_manifest_vpp-1.1.json` | All demo evenings | Simulated | A design rule; real wiring must be checked |

## Slide 2, the problem

| Claim | Source and calculation | Unit, period, population | Kind | Limitation |
|---|---|---|---|---|
| Short on 36 of 61 days outside solar hours, 6 in solar hours | P1, as published | Days, April and May 2026, India, at each period's peak | Public | A working paper with its authors' views. National, not one street. Shows when, not why |
| 36 → 74 GW, doubled | P1; 74 ÷ 36 = 2.06 | GW, average May climb of demand left after **solar**, 13:00 to 20:00, 2023 and 2026 | Public, ratio derived | National |
| More than half of the electricity cut in Maharashtra was cut between 18:30 and midnight | P2, Table 3.5: 26.20 ÷ 43.368 = 60%. The report's own text says 53% | MU, September 2026, state | Public | **The report contradicts itself.** Both figures support "more than half", so only that is said. One month |
| Curves of demand and solar | Drawn by us | None | Illustration | Labelled on the slide as a pattern, not data |

## Slide 3, one home

| Claim | Source and calculation | Unit, period, population | Kind | Limitation |
|---|---|---|---|---|
| The home runs its backed-up circuit from its own battery and takes less from the grid | `docs/vpp/BATTERY_AND_SAFETY_MODEL.md` | One home | Concept, simulated | A real changeover needs a certified switch or a maker's battery mode |
| Order 1, 2, 3: grid input pauses, battery takes over, less grid power | Same file | One home, during an event | Concept, simulated | "Pauses" is the input of the inverter only. The rest of the home stays on the grid |
| 30 to 120 minutes | `docs/vpp/BATTERY_AND_SAFETY_MODEL.md`, time a home can give | Minutes, per home and event | Assumed limit, tested code | Our own limit |
| Half or more stays in reserve | `docs/vpp/BATTERY_AND_SAFETY_MODEL.md` | Share of charge, in every plan | Assumed limit, tested code | A rule for the plan. In the registered test 6 of 5,722 starts (0.10%) went below the reserve |
| 31 in 100 (Uttar Pradesh), under 5 in 100 (Maharashtra) | P3 | Share of households, February to March 2019; 3,000 semi-urban and rural households in both states | Public, survey | Old. The Maharashtra figure also counts stabilisers. Says nothing about cities, energy, capacity or willingness |

## Slide 4, five steps

| Claim | Source and calculation | Unit, period, population | Kind | Limitation |
|---|---|---|---|---|
| Five steps; operator approves; a family's no is final | `docs/vpp/ARCHITECTURE.md`; `src/urjasetu/vpp/service.py` | Release v1.1 | Tested code | Messages, replies and battery actions are simulated |

## Slide 5, one evening

Source: `results/demo_manifest_vpp-1.1.json`, evening `typical`, seed 987071. One simulated evening, 40 homes.

| Claim | Value and calculation | Unit | Limitation |
|---|---|---|---|
| 40 → 23 → 5 → 3 → 1 homes | 17 not in the programme; 18 not fit; 2 held back; 3 asked: one yes, one no, one no answer | Homes | Answers are simulated |
| 0.29 kWh given | 0.2936 | kWh | Energy the battery supplied. **Not** the cut in shortage |
| 17% less shortage, 1.37 to 1.14 kWh | (1.3718 − 1.1380) ÷ 1.3718 = 17.0%; the cut is 0.234 kWh | kWh, whole street and evening, refill included | Smaller than 0.29 because part was given before anything was short, and part beyond what was short |
| 0.54 kWh to refill | 0.5432 | kWh, bought later | Includes losses |
| The middle one of 93 | Rule written before the run: `docs/vpp/SCENARIO_PROTOCOL.md` | 93 evenings with an event | Middle by cut in shortage. Counting every short evening, the middle result is no change |

## Slide 6, the prototype

| Claim | Source | Kind | Limitation |
|---|---|---|---|
| Real screens of release v1.1 | Six pictures in `source/assets/`, taken 27 December 2026 by `source/capture_screens.mjs`; cropped, not edited | Real software, simulated content | The first screen shows a *forecast* of 2.5 kWh; the evening then ran short by 1.37 kWh |
| Guided demo of 15 steps, one laptop, no internet | `docs/vpp/DEMO_RUNBOOK.md` | Tested code | |

## Slide 7, evenings with a planned event

**How slides 7 and 11 relate.** Both come from the same exploratory run of 200 evenings. Slide 7 counts evenings; slide 11 adds up energy.

| Group | Evenings | Short by more than 0.1 kWh | Shortage without UrjaSetu | Removed |
|---|---|---|---|---|
| With a planned event (slide 7) | 93 | 88 | 261.74 kWh | 30.60 kWh (11.7%) |
| No event planned | 107 | 72 | 126.07 kWh | 0 |
| **All (slide 11)** | **200** | **160** | **387.81 kWh** | **30.60 kWh (7.9%)** |

Sources: `results/demo_evenings.json` (rows) and `results/demo_evenings_missed.json` (`summary`).

| Claim | Source and calculation | Unit, period, population | Kind | Limitation |
|---|---|---|---|---|
| **Shortage fell on 77 of 93, no change on 15, grew on 1** | Counted from the rows: cut above 0, equal to 0, below 0 | **Only evenings with a planned event**, seeds 987001 to 987200, 40 homes | Simulated, exploratory, counted by us | **Not a success rate for all evenings**; the slide says so. "Fell" says nothing about how much. On 11 of the 15, no home completed |
| ≈ 7.9% over all 200 | As slide 11 | All 200 evenings | Simulated | Shown here only to keep the two apart |
| Typical −17%: 1.37 to 1.14; 0.29 given; 0.54 refill; 1 of 3 | Manifest, `typical`, seed 987071 | kWh, one evening | Simulated | As slide 5 |
| Favourable −15%: 6.00 to 5.09; 0.91; 1.28; 3 of 3 | Manifest, `favourable`, seed 2026: (6.0008 − 5.0893) ÷ 6.0008 = 15.2% | kWh, one evening | Simulated | A separate demo evening, **not one of the 93 or the 200**; labelled so |
| Adverse +20%: 0.09 to 0.10; 0.45; 0.80; 4 of 5 | Manifest, `adverse`, seed 987002: 0.0864 to 0.1039, +0.0174 kWh, +20.2% | kWh, one evening | Simulated | The lowest of the 93. A large share of a very small amount |

## Slide 8, safety and the grid

| Claim | Source and calculation | Unit, period, population | Kind | Limitation |
|---|---|---|---|---|
| Event-caused overload about 94% lower, 2,970 to 180 | `results/demo_evenings.json`: new 330 + heavier 2,640 = 2,970; new 45 + heavier 135 = 180; 1 − 180 ÷ 2,970 = 93.9%. Definition: `src/urjasetu/vpp/ops/grid.py` | Minutes, 15-minute steps added over three phases and 93 evenings, 40 homes | Simulated, exploratory; sum derived | Against our own version without the check. **Not** 94% of all transformer overload. Phases are assumed |
| A third less energy, 71.8 to 47.1 kWh | Same file: 71.82 and 47.08; −34% | kWh, 93 evenings | Simulated | The price of the check |
| Phases at 94.5%, 97.2% and 110.3%; homes 6, 35, 38, 7 and 34 | Grid-check screen of the console, seed 987071, middle forecast | Share of the phase's rating, highest value of the evening | Simulated forecast | High forecast: 99.1, 102.0 and 115.5%. Phase of each home assumed |
| 38 rules, run twice | `src/urjasetu/vpp/safety.py`, `N_RULES` | Release v1.1 | Tested code | Our limits; no outside engineer has reviewed them |
| Load curve | Drawn by us | None | Illustration | Labelled on the slide |

## Slide 9, architecture

| Claim | Source | Kind | Limitation |
|---|---|---|---|
| Forecast, plan, check, run, settle; a refusal leads to a new plan | `docs/vpp/ARCHITECTURE.md`; `src/urjasetu/vpp/service.py` | Tested code | Inputs and street are simulated |
| A person approves or stops every event | Same | Tested code | |
| 38 rules, then the refill | `src/urjasetu/vpp/safety.py`, `src/urjasetu/vpp/ops/grid.py` | Tested code | Our limits; phases assumed |
| Account and household credit | `docs/vpp/SETTLEMENT_AND_ECONOMICS.md` | Calculated only, proposed | Nothing is paid |
| Live readings, certified switch, utility data | None | Proposed | Not connected |

**Direction of every arrow, checked:** grid energy runs grid → transformer → home, never back. Battery energy stays inside the home. Readings go up to the engine; start and stop come down. Credit runs from the account to the home.

## Slide 10, the service

**The figure.** *Illustrative modelled programme cost per kW-year.* It is the yearly cost of a programme divided by the average power its homes gave during events **in simulation**. That average is 0.0747 kW for each fitted home, so one kW needs about 13.4 fitted homes, out of 37.4 enrolled. It is **not** proven, dependable or contracted capacity.

Source: `docs/vpp/SETTLEMENT_AND_ECONOMICS.md`, sections 4 and 5, and `src/urjasetu/vpp/economics.py`. We ran the module again, read only, and it gave the same values. Base case, 40 events a year.

| ₹ per kW-year | Through a maker's app | Plug and battery monitor | On the slide |
|---|---|---|---|
| Equipment and integration, over 5 years at 10% | 706 | 22,583 | Black |
| Enrolment | 1,479 | 1,479 | Dark green |
| Messages, computing, support, settlement | 3,746 | 3,746 | Dark green |
| Battery wear | 926 | 926 | Dark green |
| Refill electricity, net | 180 | 180 | Dark green |
| **Before the grid check** | **7,036** | **28,913** | Lower figure |
| Allowance for the grid check | 2,965 | 13,904 | Light green |
| **With the allowance** | **≈ 10,000** | **≈ 43,000** (42,817) | Upper figure |
| Low to high prices, before the grid check | 3,391 to 18,956 | 15,210 to 61,218 | In the notes |

| Topic | Fact |
|---|---|
| Maker's app | The maker opens its own app or interface. We assume a fee of ₹200 a home. No maker was asked |
| Plug and battery monitor | A smart plug and a monitor are bought and fitted in each home |
| Why it is not a market price | Plug and meter prices are from shop pages, December 2026. All other prices are our assumptions. There is no quotation, tender or contract |
| Left out | Household credits and bills (they move money between parties), central staff, software development, taxes and profit, the value of a smaller shortage |
| Mixed basis | The averages come from the registered vpp-1.0 test, without a grid check. The allowance uses the loss of a third of the energy measured on 40-home streets. It is rough |
| The two ends are not a confidence range | They are the same base case before and after the allowance |

| Claim | Source and calculation | Kind | Limitation |
|---|---|---|---|
| About four times cheaper through a maker's app | 28,913 ÷ 7,036 = 4.1; 42,817 ÷ 10,001 = 4.3 | Derived from the model | Depends on the assumed fee of the maker |
| May reduce the need for new storage | None | Possible value, not measured | Worded as "may" |
| Roles, payment, household credit | None | Proposed | Nobody has agreed. **No profit or income is claimed** |
| A pilot must establish output for each home, cost, payer and credit | `docs/vpp/OPEN_ENGINEERING_QUESTIONS.md` | Proposed | |
| In the notes only: Maharashtra's incentive goes to the distributor | P4, Gazette of 19 November 2024 | Public | Whether UrjaSetu counts is unconfirmed |

## Slide 11, all 200 evenings

| Claim | Source and calculation | Unit, period, population | Kind | Limitation |
|---|---|---|---|---|
| **≈ 7.9% less shortage** | `results/demo_evenings.json` and `results/demo_evenings_missed.json`: 30.60 ÷ 387.81 = 7.89%; left 357.2 | kWh, all 200 evenings, with or without an event; 40 homes; refill included | Simulated, exploratory | Not a registered test, not a field trial. Energy not supplied, **not outage hours** |
| 93 with a planned event, 107 without | `demo_evenings_missed.json`, `summary` | Evenings | Simulated | |
| 88 and 72 ran short | Same | Evenings short by more than 0.1 kWh, without UrjaSetu | Simulated | The footer gives the limit |
| All of the 30.6 kWh was removed on the 93 | Sum over the rows; without an event the cut is 0 | kWh | Simulated | |

### Removed from the slide: "65 of 72"

Version 1 said that a cautious mode "would have planned for 65 of those 72 evenings". That is true, but planning is not a smaller shortage. **It is no longer on a slide.** The traced facts:

| Question | Answer |
|---|---|
| Which mode? | Console option "Plan for the high end of the range". It plans for the 90% forecast instead of the middle one. `web/src/vpp/pages/EventPlan.tsx` |
| In the current release? | Yes, in v1.1, tested, off by default. `docs/vpp/IMPLEMENTATION_STATUS.md` |
| Which experiment? | `results/demo_evenings_high_demand.json`, made by `scripts/vpp_evenings_high_demand.py`; `docs/vpp/SCENARIO_REPRESENTATIVENESS.md`, section 4. Exploratory, 40 homes, on evenings already used (seeds 987001 to 987200). Not registered |
| How many evenings? | 84 of the 107 without an event: 65 of the 72 short ones, and 19 that hardly ran short |
| Did the shortage fall? | On the 84: fell on 60, same on 21, grew on 3. On the 65 short ones: fell on 57, same on 5, grew on 3. Removed 22.10 of 122.17 kWh (18%) |
| What went wrong? | Grew on seeds 987069, 987173 and 987195, by 0.040, 0.082 and 0.002 kWh, without a warning. One start ended below the reserve (987143). 60 minutes of new phase overload and 90 of heavier overload |
| What did it cost? | 395 requests for 266 starts. 99 requests on the 19 evenings that hardly ran short. Net −₹2,136 in all, of which −₹540 on those 19 |

**Decision.** The option helps in this simulation, but the evidence is exploratory, on evenings already used, and has side effects. The result is **not** added to the 7.9%. The speaker notes, which are not in this copy, give the same answer.

## Slides 12 and 15, the next steps

| Claim | Source | Kind | Limitation |
|---|---|---|---|
| About 20 homes, one transformer, one feeder | `docs/vpp/OPEN_ENGINEERING_QUESTIONS.md` | Proposed | Our own counts |
| Go on if circuits draw 0.1 kW or more in most homes | Same file, Q1 and the stop rule | Proposed | Needs an engineer's review |
| Stage 1 completed | Release v1.1 | Simulated | Completed as software and simulation only |

## Slide 13, what is built

| Claim | Source | Kind | Limitation |
|---|---|---|---|
| 14 working parts: 7 built and tested, 7 working on simulated data | `docs/vpp/IMPLEMENTATION_STATUS.md`, grouped and counted by us | Tested code | The count depends on the grouping |
| Partly built: range of the solar forecast, phase check above 40 homes | Same; `docs/vpp/KNOWN_LIMITATIONS.md` | Tested code, incomplete | At 400 and 2,000 homes only transformer totals are checked |
| For physical validation: four items | Same | Not built | |
| 1,781 Python and 87 browser tests passed on a Mac; one Python test differs on Linux | `docs/vpp/FINAL_VERIFICATION.md`, `docs/vpp/KNOWN_LIMITATIONS.md` point 51 | Project records | Not run again for this deck. Mac: 1 skipped. Linux: 1,779 passed, 2 skipped, 1 failed (seed 987142) |
| Registered test: 6 of 14 claims held | `docs/vpp/EXPERIMENT_REGISTER.md`, section 9 | Simulated, registered | Engine vpp-1.0, without the grid check. Not to be compared with 7.9% |

## Slide 14, the account

Source: `results/demo_manifest_vpp-1.1.json`, `typical`, `net_inr` and account lines. One simulated evening, example prices, nothing paid.

| Column | Calculation, ₹ |
|---|---|
| Operator | 2.88 − 4.63 − 6.00 − 11.05 + 2.00 = **−16.80** |
| Household | −5.65 + 11.05 − 2.00 = **+3.40** |
| Together | 2.88 − 4.63 − 6.00 − 5.65 = **−13.40** |

Limitations: battery wear is an estimate; equipment, staff, taxes and the value of a smaller shortage are left out. The five ways to improve are proposals with no promised result.

## Left out on purpose

| Not in the deck | Why |
|---|---|
| 1,286 kWh, 99.2% | From an earlier prototype whose files were never found. Retired |
| MSEDCL storage award, and MERC's ₹2,000 per kW | Different services and different recipients; they looked like a price for ours |
| "65 of 72" as a slide claim | Planning is not a smaller shortage. See slide 11 above |
| "83% success" | 77 of 93 covers only evenings with a planned event |
| "One dependable kW" | The kW is a simulated average, not proven capacity |
| Better than a fixed list of homes | The registered test did not show it |
| Carbon saved, real savings, profit | Not measured, or not true today |
| 26% at 400 homes | One evening, phases not checked at that size |
