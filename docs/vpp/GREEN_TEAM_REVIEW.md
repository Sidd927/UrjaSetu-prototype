# Green-team review

The green team looked for the strongest true case, and for good findings that the product hid. Same conditions as in
[`RED_TEAM_REVIEW.md`](RED_TEAM_REVIEW.md): an AI agent with its own brief, at commit `33e17f5`, read-only. It is not an
opinion of a judge.

## 1. What it confirmed

| Strength | How it was checked |
|---|---|
| The safety check is independent | It imports only the policy and the record types. In the demonstration it stops Home 1 at the start |
| Refusals hold | A declined home did not run. An opted-out home was left out with a reason. The emergency stop blocked planning |
| The same input gives the same output | Two resets gave identical numbers. The reviewer's own program reproduced the published totals |
| Tampering shows | Changing one number in an exported trail broke it at that entry |
| Missing stays missing | With no prices every net value is empty, not zero |
| It runs offline | All twelve steps ran with no outside request |

## 2. What it asked for, and what was done

| # | Request | Result |
|---|---|---|
| G1 | Tell the operator what to do next, and what is still short | Done on the neighbourhood, event and dispatch pages |
| G2 | Say why tonight: weak wind | Done, with the shortage that average wind would have left |
| G3 | Put the demonstration beside the average | Done on the front page |
| G4 | Say when the idea works and when it does not | Done as an exploratory table: length of the shortage, homes with a battery, battery type |
| G5 | Explain what each table on the research page means | Done, in words built from the published numbers |
| G6 | Let a user check a saved report | `scripts/vpp_verify_report.py` |
| G7 | Fold or remove what repeats | Four equal plans collapse to a sentence, the parts list folds away, three archive rows became one |
| G8 | Range and solar for each transformer (FO-1) | **Partly.** Demand has a range for each transformer. Solar is for the neighbourhood only. Marked PARTIALLY IMPLEMENTED |

## 3. The strongest honest case

What may be said on the evidence we have, all of it simulated:

1. **It respects the battery.** Only the circuit wired to the inverter moves. In 5,722 simulated starts, 6 went below the
   protected reserve.
2. **It covers part of an evening gap.** 15.7% on average over 40 neighbourhoods where only faults cut the supply, in
   a test registered before it was run. With cuts in turn as well it was 6.1%, and that gain could be chance.
3. **It avoids some load shedding.** 7.2% less of it when the operator cuts transformers in turn. Cuts from faults are not
   counted.
4. **Spreading the refill matters**, and is the one part of the method shown to help the street, where faults are the only cuts.
5. **Every home gets a reason**, for and against, and an independent program can only say no.
6. **It says what failed.** 8 of 14 claims, on the front of the research page.

## 4. Where it works best

From the development neighbourhoods, exploratory
([`results/benchmark_conditions.json`](results/benchmark_conditions.json)):

| Condition | Share of the shortage covered |
|---|---|
| Shortage up to one hour | 12% |
| One to two hours | 16% |
| Over two hours | 8% |
| 80% of homes have an inverter battery | 11.0% |
| 40% | 6.2% |
| 20% | 3.2% |

Lithium batteries take back 1.3 kWh for each kWh given, tubular 1.8, flat plate 2.0. These follow from assumed efficiencies.

So a first pilot belongs on a street where most homes own a battery, with shortages of one to two hours, and with one inverter
maker willing to delay the refill.

## 5. Operator's view of product vpp-1.1

*Added on 27 December 2026.* A new AI reviewer used the uncommitted hardening as an operator would, at 1,280 and 390 pixels and at all three sizes. Each finding was
repeated by us before it was changed.

| # | Finding | Verdict | What was done |
|---|---|---|---|
| F1 | The event page gave a false reason for the missing energy (the same as R2 in [`RED_TEAM_REVIEW.md`](RED_TEAM_REVIEW.md)) | Confirmed | Fixed |
| F2 | After "Stop everything now" the console blamed the grid check | Confirmed | Fixed. The stop has its own notice and the button to clear it |
| F3 | Harm on a phase was noted and relief was not: on the favourable evening phase A is over for 30 minutes less | Confirmed | Relief is named beside harm, on the pages and in "What worked" |
| F4 | The best evidence for the grid check was buried | Confirmed | On the front page and in step 5, with its cost |
| F5 | Forecast, real shortage and two percentages were never brought together | Confirmed | A paragraph and a chart "requested, planned and given" on the dispatch page |
| F6 | "What to do" did not follow the evening | Confirmed | It changes with the state of the event |
| F7, F8 | When the check holds homes back, pages disagreed | Confirmed | Fixed on the header, the homes, the event and the settlement pages |
| F9 | "Homes asked" was used before anybody was asked | Confirmed | "In the plan" |
| F10 | "0.36 kW, above the limit of 0.36 kW" | Confirmed | A digit is added when two figures would look equal |
| F11 | Bad news stood in the same green box as good news | Confirmed | A neutral box for what is unsolved |
| F12 | **The name was misspelt in Hindi in the header** | Confirmed | ऊर्जासेतु |
| F13 | The English text was not a translation of the Hindi | Confirmed | Every message has its own English line |
| F14 | With no yes left the operator was stuck | Confirmed | "Close this event and plan another" |
| F15 | The main chart hardly shows the effect | Confirmed | See F5. The scale was not stretched |
| F16 | Two homes below their reserve at 2,000 homes, without a word | Confirmed | Explained in the row |
| F17 | The comparison was easy to misread | Confirmed | A first row in words, and why a smaller loss is not better |
| F18 | The peak cut was overstated (R10) | Confirmed | Fixed |

Smaller points were fixed as well: the first step now shows the street, the black mark on the charge bar is explained, Escape closes a home and gives the keyboard its place back,
"both homes" and "1 minute ago".

**Not done, by choice:** the sentence that names the old operator's figure stays, because an old copy of the number may still be in use. The choice of evening
exists at 40 homes only. On a phone, wide tables scroll inside their frame without a visible hint. Some technical words remain (depth limit, Jain index), each explained
where it stands.

**Its verdict at the time:** READY WITH LIMITATIONS, with F1, F2, F10 and F12 to be fixed before anybody else sees it. They are.
