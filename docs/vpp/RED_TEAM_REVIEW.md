# Red-team review

Five reviews tried to break the product, the last one on the committed tree just before the freeze. Each had its own written brief, read the code, ran the software
and could not change it. **The reviewers were AI agents, started by the same tool that built the product.** They are a check
on mistakes. They are not judges, not engineers of record and not a prediction of any result.

| Review | Brief | Looked at | Found |
|---|---|---|---|
| Engineering, round 1 | Find errors in the physics, the experiment and the safety check | `0320eb5` | 11 defects, all fixed in `09ddf63` |
| Engineering, round 2 | Check the fixes and look for a tilt towards passing | `09ddf63` | 1 major, 3 minor, all fixed in `64f25ea` |
| Hostile judge | Find what is wrong, hidden or overstated | `33e17f5` | 3 critical, 8 major, 5 minor |
| Product | Break the demonstration as a user | `33e17f5` | 15 findings and 12 polish items |
| Final check | Everything, on the committed tree with the one-time result | `b097de9` | 2 critical, 8 major, 8 minor |

Severity: **critical** means that a claim on screen was false. **Major** means a wrong number, a hidden weakness or a broken
promise. **Minor** is wording or a small inconsistency.

## 1. Hostile judge

| # | Severity | Finding | What was done |
|---|---|---|---|
| R1 | Critical | The research page said the final test had been run. It had not | Fixed. The sentence and the "set in advance" column appear only when the one-time file exists. It now does |
| R2 | Critical | "Minutes above the rating, 75 to 30" is contradicted by the phase-by-phase power flow, where the busiest phase goes from 135 to 150 minutes | Fixed. The page leads with the busiest phase. Total load is labelled as three phases together. The README and runbook no longer claim relief |
| R3 | Critical | The emergency stop ended homes that switch by hand. Elsewhere we say nobody can do that | Fixed in the simulation, the text and the record. Those homes are asked and end later |
| R4 | Major | The demonstration evening gives more energy than any of 120 other random starts, and its script was only partly told | Disclosed on the front page and in the runbook, beside the average. `scripts/vpp_demo_context.py` reproduces the comparison. The seed was kept |
| R5 | Major | The payment needed per kW was about three times too low, because every home was assumed to help every time | Fixed. Averages come from whole seasons, with refusals and homes that never qualify |
| R6 | Major | Starts beyond the depth and power limits were in the file and on no page | Both rows are in the comparison of methods |
| R7 | Major | The README left out three failed claims | Fixed. Every failed claim is listed |
| R8 | Major | "Chain intact" could not fail, because the chain was built when it was checked | Fixed. Entries are hashed when written. Four kinds of tampering are tested, and a saved report can be checked offline |
| R9 | Major | An operator's own window could make the evening worse with no warning | Fixed. The refill is estimated at planning time and the page warns before anyone is asked |
| R10 | Major | A no could be turned into a yes, and the record blamed the household | Fixed. A yes can become a no. Nothing else is allowed |
| R11 | Major | The forecaster learned from demand that no meter could see | Fixed for the season. The history before it still has no cuts, events or refill, and that is written down |
| R12 | Minor | Two pages disagreed on energy delivered | Fixed. Late energy is listed apart and never counted |
| R13 | Minor | Custom prices stayed in force under the name "base" | Fixed |
| R14 | Minor | "Nothing to buy" for hand switching, although the rules need a battery reading | Reworded |
| R15 | Minor | "No standard covers this use" had no source | Now "we found no standard" |
| R16 | Minor | "Simplest method that wins": the code takes the lowest error | Reworded |

The five questions this reviewer called hardest are answered in [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md).

The reviewer also recomputed the money, the losses and the zero export and found them right, and could not get an unsafe
home past the independent check through the interface.

## 2. Engineering

**Round 1**, all fixed before any seed was registered:

1. The plan read last midnight's battery state. It now simulates the day up to 16:00 first.
2. Only the forecast rule allowed for homes that do not answer. Now every rule does.
3. The reserve covered essential loads only. It now covers the whole inverter circuit for two hours.
4. Power cuts stopped at midnight and could start in homes only at some hours. No cut was placed right after an event.
5. Refill before 23:00 was priced as night power.
6. Real loads above the battery's limits were not counted, and the stated error of the survey was smaller than the real one.
7. The safety check accepted some impossible values, and one unreadable record could stop the check for all.
8. The lock of the one-time run was written after the run.
9. The fingerprint left out the random streams and the script.
10. Export was assumed to be zero, not measured.
11. Energy from a late return was counted twice, and the smart-meter method used true loads on earlier days.

**Round 2:** `reproduce` could show the one-time seeds before their run (major); the 5% rule counted neighbourhoods without
events; one claim was worded more widely than its test; exposure stopped at midnight. All fixed.

This reviewer also tried 30,000 random homes against the safety check, and changed everything after 16:00 in the simulated
world to look for hidden knowledge in 12 plans. No plan moved.

## 3. Product

| # | Finding | What was done |
|---|---|---|
| P1 | A second guided run started with a finished event | The guide always starts from a clean evening |
| P2 | On tablets and phones the guide covered what it talked about | Every step scrolls to its section; the bar is one row on a tablet |
| P3 | No reasons visible on a phone | The reason stands under the home's name |
| P4 | Errors appeared off screen | The page scrolls to the message, which states the limit |
| P5 | An opted-out home could be set to yes | Refused (see R10) |
| P6 | "No event" shown while loading or offline | A loading state |
| P7 | The clock stayed at 16:00 after the evening | "End of the evening" |
| P8 | "156% reserve" | Now says that even a full battery is too small |
| P9 | The guide always described 40 homes | Text comes from the open scenario |
| P10 | Counts did not add up at 2,000 homes | The group outside the programme is named |
| P11 | Keyboard focus was lost after each action | Focus stays on the step |
| P12 | A forecast note referred to nothing | Rewritten |
| P13 | A higher price gives a bigger loss, unexplained | One sentence says why |
| P14 | "Simulation" scrolled out of view | A fixed bar, and the word in the guide |
| P15 | A stale tab got stuck | It reloads after a refused step |

The polish items (unknown address, singulars, a run with nobody taking part, slopes in the refill chart, contrast of the skip
link, spacing, jargon) were fixed as well.

## 4. Our own finding after the reviews

The one-time test of 2026-12-27 failed two claims that every reviewer had seen hold on the development seeds: events **do**
shorten backup in some long cuts. The stress test H2c had pointed at the risk. No reviewer said that the plain claim would fail.
It is reported in
[`EXPERIMENT_REGISTER.md`](EXPERIMENT_REGISTER.md), on the front page, the research page and the About page. The engine was not changed.

## 5. What stays open

These are not defects of the software. They limit what may be claimed.

- The demonstration evening stays scripted and lucky. It is disclosed, not replaced. *(27 December 2026: replaced in vpp-1.1 by an ordinary one,
  see section 7.)*
- The depth limit binds the plan, not a family that forgets to switch back.
- The training history is cleaner than a real one.
- Supply, response rates, battery values and the network are assumed.
- No human expert has reviewed any of this.

## 6. Final check on the frozen tree

A fifth reviewer read the committed tree `b097de9`, ran full events at 40, 400 and 2,000 homes through the API, walked the guide
at 1440 and 360 pixels and recomputed the energy and the money from raw output. All 14 published verdicts, the code
fingerprint and the arithmetic were right. The words around them were not always. No fix touched the engine.

| # | Severity | Finding | What was done |
|---|---|---|---|
| F1 | Critical | "The sun has set" at 18:45. The simulated sun sets at 19:06, and a little solar is still forecast | Now "nearly gone" on both pages |
| F2 | Critical | "7.2% fewer home-hours without power". The figure is a share of load shedding only. Cuts from faults are not in it | Reworded everywhere |
| F3 | Major | "Two hours are kept" was stated as fact although claim H2c failed | "Planned for", with the H2c result beside it on the front, About and research pages and in the runbook |
| F4 | Major | The message to families promised that their backup stays | It now says what we plan to leave, and that a long cut can use it up |
| F5 | Major | The thesis still promised "never below" and relief for a transformer | Both removed |
| F6 | Major | 15.7% and 7.2% come from two different conditions and were quoted together | The condition stands beside each figure. With cuts in turn the gain in the shortage could be chance, and that is now said |
| F7 | Major | The refill sets a new, higher peak on 6.2% of event days (11.2% with shedding). It was in the file and on no page | A row and a sentence on the research page, the README and the limitations |
| F8 | Major | The fixed list was more even and cost less backup. Only the table showed it | Said in words, with what the fixed list does worse |
| F9 | Major | The quoted cost, ₹6,300, belongs to a way of taking part that our own safety rules refuse | Now ₹28,900 with a battery monitor, or ₹7,000 if a maker shares the charge |
| F10 | Major | A whole-day forecast error was set against evening demand | The evening error, 15.1 kW, stands beside it |
| F11 | Minor | Two kW figures count neighbourhoods without events as zero | Said in the register, with the figures for the other 33 |
| F12 | Minor | The forecast page showed 93% inside the range and not the 74.9% of the test | Added |
| F13 | Minor | At 2,000 homes the shortage gets smaller but longer, 75 to 90 minutes | A row on the scale page and in the settlement document |
| F14 | Minor | "Stored in batteries" was their size, not their charge | Relabelled |
| F15 | Minor | "No shared code": planner and check share the limits | Said |
| F16 | Minor | After an emergency stop the record is not in clock order | "In the order it was recorded" |
| F17 | Minor | A price typed through the API kept the source text of ours | It now says that the operator typed it. Tested |
| F18 | Minor | This section was empty | Filled in |

While taking the final pictures we found one more: the load in a home's reason and the load in the table beside it are averages
over different times. The page now says so.

## 7. Hostile judge on product vpp-1.1

*Added on 27 December 2026.* A new reviewer, again an AI agent with its own brief and no part in the work, read the uncommitted hardening, ran it on its own server
and wrote its own measuring scripts. It could not change anything. Two more reviews ran beside it: accounting
([`SETTLEMENT_ACCOUNTING_RECONCILIATION.md`](SETTLEMENT_ACCOUNTING_RECONCILIATION.md), section 7) and an operator's view
([`GREEN_TEAM_REVIEW.md`](GREEN_TEAM_REVIEW.md), section 5). We repeated each finding ourselves before changing anything. "Confirmed" means that our own run or reading
of the code gave the same.

| # | Severity | Finding | Verdict | What was done |
|---|---|---|---|---|
| R1 | Critical | The README described the old demonstration: twelve steps, nine homes, −₹73 | Confirmed | Rewritten from `demo_manifest_vpp-1.1.json`. The old evening is one labelled paragraph |
| R2 | Critical | The event page blamed the whole missing 1.8 kWh on the grid check. It costs 0.5 kWh. Too few homes pass, and that costs 1.3 | Confirmed | Fixed. The two causes are given apart, from a plan made with and without the check. Tested |
| R3 | Critical | "The 93 evenings that had a shortage" is false. They are those on which the forecast asked for an event. Of the other 107, 77 were short, 72 of them by more than 0.1 kWh | Confirmed. Our own script gives the same figures | Fixed on every page and in every document. The missed evenings are published (`scripts/vpp_evenings_missed.py`), shown on four pages and listed as limitation 43. The console now offers a plan for high demand on a quiet evening |
| R4 | Critical | The adverse evening's extra phase overload was shown as 15 minutes and is 30 | Confirmed: 15 new and 15 heavier, which have to be added | Fixed and tested |
| R5 | Critical | "Fourteen earlier days were simulated with the same rules". They ran without the grid check | Confirmed | Fixed: "with the same engine, before the grid check was added" |
| R6 | Critical | When a plan was refused, homes were said to be held by the grid check, or not needed, that were neither | Confirmed on seed 987065 | Fixed. They have their own reason: they could cover too little of what is still missing |
| R7 | Major | "Worst case" and "highest likely load" are passed often. The one home of the typical evening gave 167% of its plan | Confirmed: 24% of 233 completed runs | Reworded as a cautious estimate. The dispatch page compares plan and result and says that part of this one is luck. The margin was not changed (question Q16) |
| R8 | Major | "Even if demand is at the high end" promises too much. A phase passes that high end in 18.9% of quarter hours | Confirmed. Our run gives 18.9% and, for the street, 9.7% | The sentence is weaker, the event page gives the 19%, limitation 44 is new |
| R9 | Major | The yearly payment lacked its warning on the page | Confirmed | Fixed. A rough figure with the check, about ₹43,000, is in the settlement document |
| R10 | Major | The About page said that the peak falls by "about one percent" | Confirmed: 0.4% to 0.6% | "About half a percent. On some evenings it rises" |
| R11 | Minor | Nine points of wording and record keeping | Eight confirmed. One partly: the check reads up to 0.3 points below a full power flow on the reviewer's cases, which is inside the tolerance that the check states | Fixed or written down: twelve steps in `RUNNING.md`, 93 against 89 evenings, what the fingerprint covers, which pages say that phases are unknown, the straight-line approximation |

**What it tried and could not break:** the choice of the evenings (it recomputed the rule and found no sign of picking), every total with and without the check, the
safety rules (unchanged since the freeze), 150 further plans against the grid check, the accounts, and both manifests. It also measured what we had only
claimed: over 16 evenings the phases were over their rating for 1,980 minutes without the event, 1,995 with it and 615 if the phases were balanced. *(Corrected at the recheck. The
reviewer had counted seed 987002 twice and first gave 2,235, 2,250 and 765 for 17 runs.)*

**Its verdict at the time:** engineering READY WITH LIMITATIONS, money READY WITH LIMITATIONS, demonstration **NOT READY until R1 to R6 are corrected**.

Its five questions for the stage are answered in [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md).

**Three more that we found while checking the corrected pages:** a refused plan still spoke of "every chosen home says yes"; the adverse evening did not say why more was
requested than was forecast short (the request also covers load above the transformer's rating); and the server could plan for high demand on a quiet evening while the page
did not offer it. All three are fixed.

### Recheck by the same reviewer

*27 December 2026.* It checked R1 to R11 on the pages and in the code and found them corrected, three with a remark: the new sentence of R3 misused its figure (N1), the ₹44,000 of R9 stood
only in the documents, and a comment of R11 was wrong (N5). It then went for what was new, the plan for high demand, and
ran it on all 84 evenings that offer it. Our own run gave the same figures.

| # | Severity | Finding | Verdict | What was done |
|---|---|---|---|---|
| N1 | Critical | "72 of 107 evenings like this one ran short" mixes two kinds of quiet evening, 65 of 84 and 7 of 23, and also stood at 400 homes | Confirmed | Each page quotes its own kind, at 40 homes only. Tested |
| N2 | Critical | "The middle forecast stays under the power available all evening" is false on 11 of 107 quiet evenings | Confirmed | "Shows no shortage large enough to plan for". The forecast page says when supply is passed slightly. Tested on 987088 |
| N3 | Critical | "X kWh would be missing" also counted load above the transformer's rating. On 987111 it said 1.1 where 0.06 is missing | Confirmed. We found the same fault in the forecast page, and in the title "Short from" on three evenings with a loaded transformer and no missing power (987052, 987135, 987179) | Missing power and transformer load are named apart on both pages. Tested |
| N4 | Major | A plan for high demand was judged on the middle forecast, and its refill timed by it. On 3 of 84 evenings the shortage grew without a warning | Confirmed: 987069, 987173, 987195 | Judged and timed by the high forecast now. That helped on five evenings and on none of the three. **The harm remains**, is published (limitation 48) and is said on the page before approval |
| N5 | Minor | The settlement page called the request "what the evening needed". A comment gave the wrong planning hours | Confirmed | "What the event asked for"; comment corrected |

**Its verdicts: ENGINEERING CORRECTNESS, FINANCIAL TRANSPARENCY and DEMONSTRATION READINESS, each READY WITH LIMITATIONS**, with the advice not to open a quiet evening on stage before
N1 to N3 are fixed.

**Closing check, the same day.** It looked at N1 to N5 once more and called all five closed, N4 "as disclosed". It found two more false sentences:

| # | Severity | Finding | Verdict | What was done |
|---|---|---|---|---|
| C1 | Major | On an evening where only the transformer is over its rating (987052, 987135) the console said "Arrange about 0.7 kWh from somewhere else". Power from elsewhere passes through the same transformer | Confirmed. An older sentence, on two pages by its count and on a third by ours. The adverse evening mixed the two kinds in one figure | A first correction gave the two apart. It was right only on evenings with nothing but a loaded transformer. See the next check |
| C2 | Minor | "On 19 nothing was short": on 4 of them 0.01 to 0.09 kWh was | Confirmed | "No more than 0.1 kWh was missing" |

It also noted that the place of a slot inside its window still follows the middle forecast. That is part of the frozen planner and was left (limitation 48).

**Its final verdicts: ENGINEERING CORRECTNESS, FINANCIAL TRANSPARENCY and DEMONSTRATION READINESS, each READY WITH LIMITATIONS. "The typical evening can be shown."** Its advice to avoid
evenings with only a loaded transformer was tied to C1, which we corrected afterwards.

### Check of the transformer advice

*27 December 2026.* The owner asked the same reviewer to check that last correction. **It was not good enough: C1 was still open, C2 closed.** We had counted the hidden cases ourselves
before its report came. Of 200 evenings with 40 homes, the middle forecast shows load above the rating on 14: the correction hid it on 4 and gave too little on 6. The high
forecast shows it on 50: hidden on 28, too little on 13.

| # | Severity | Finding | Verdict | What was done |
|---|---|---|---|---|
| F1 | Major | With power missing in the same quarter hour, the overload was understated or not mentioned. Seed 987194 spoke of 5.8 kWh to arrange and not of 4.8 kWh above the rating | Confirmed | Both are counted in full and named beside each other, with a warning not to add them when they overlap |
| F2 | Major | With several transformers, relief on one was counted for another (400 homes, seed 500031: 1.9 kWh hidden) | Confirmed | Each home counts on its own transformer only. The page names the transformer |
| F3 | Minor | A target typed by the operator was treated as missing power | Confirmed | It is called a target, beside what the forecast lacks |
| F4 | Minor | The plan page ignored the homes' answers | Confirmed | It follows them |
| F5 | Minor | Rounded parts did not add up to their total | Confirmed | Two digits where one is not enough |
| F6 | Minor | "Only less load helps" is too strong: power made below the transformer, such as rooftop solar, helps too | Confirmed | Reworded |

**Second look.** F1 to F6 closed. One figure of its own, 9.41 kWh at 2,000 homes, it corrected to our 9.28. It found three more, all but the last only at 400 and 2,000 homes:

| # | Severity | Finding | Verdict | What was done |
|---|---|---|---|---|
| G1 | Major | New with our correction: "A yes from every chosen home would have covered it", where 7.5 kWh would have stayed (2,000 homes, seed 600004) | Confirmed | What stays open is defined in one place now (`service._parts`), and the total, the causes, the cost of the grid check and the four alternatives all use it |
| G2 | Major | Older: "Expected to cover 100%" on seed 500031, where 15% is right. 30 of the 35 homes asked are on transformers that need no relief | Confirmed. The total was too low on 9 of 56 plans at 400 homes, by up to 5.5 kWh, and right at 40 homes | The figure is corrected. **The planner still asks those homes**, because it is part of the frozen engine. The page says how many the forecast does not need (limitation 49) |
| G3 | Minor | With a small typed target, the forecast's own shortage was no longer in the advice | Confirmed | Named beside the target |

Following seed 500031 to its end, we found three more ourselves: "The homes gave 189% of the energy requested" sounded like full cover, homes not asked were told that the request
was covered, and the plan page still said "Arrange" after the event had run. All three are corrected.

**Third look.** G1 and G3 closed. G2 closed on the console, the plan page and the dispatch page. It compared 327 planned and answered evenings at the three sizes with its own count and found no
mismatch. At 40 homes it found nothing wrong. Two more, only with several transformers:

| # | Severity | Finding | Verdict | What was done |
|---|---|---|---|---|
| H1 | Major | The event report on the settlement page still said "The homes gave 99% of the 9.82 kWh requested. The rest was not covered." where the plan page says 51% (400 homes, seed 500136) | Confirmed | It gives both amounts and says that they do not show how much was covered. Tested |
| H2 | Minor | Five homes on the overloaded transformer were said to help too little, though together they could (seed 500009). It took the reason to be that the planner counts all transformers together | Partly. We replayed the planner: it tried each of these homes for its own transformer, and each alone falls below its minimum of 0.05 kWh. The proposed reason is right only for the three other ways of choosing | The reason is worked out for each home and names the minimum, or the counting together where that is the cause. Tested |

**Last look.** H1 closed. H2 closed for the forecast-led rule, the default; it agreed with our reading of the planner and withdrew its own reason. The new sentence for the other three
ways of choosing said that the planner "took the request as covered", which was false for 117 of 207 homes, all at 400 or 2,000 homes. We took over the wording it proposed.

**Release review.** Before the release it read the two changes that it had not seen: that wording, and a lock in the server that stops two overlapping comparisons from calculating twice.
**Nothing blocks the release.** With the lock, one calculation runs and every waiting request gets the same answer. Errors, timeouts and clients that leave all free the lock again. The wording
was right for all 130 homes it checked, and the advice named the right transformer in all 28 cases. One minor finding: dozens of requests at once can fill the server's threads
(limitation 50).

**Its final verdicts: ENGINEERING CORRECTNESS and DEMONSTRATION READINESS, each READY WITH LIMITATIONS.** It judged these two only; its verdict on FINANCIAL TRANSPARENCY above was not asked for again. The
street of 40 homes may be shown, the adverse evening included, and so may 400 and 2,000 homes on evenings with an overloaded transformer.
