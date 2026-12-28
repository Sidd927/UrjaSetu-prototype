# The ₹11.84 between two totals

Code: `src/urjasetu/vpp/ops/accounts.py` (version `vpp-accounts-1`), `settlement.py` (engine, unchanged). Tests:
`tests/vpp/test_vpp_accounts.py`. Written 27 December 2026. Energy is SIMULATED, prices are illustrative, nobody is paid.

**In one line: the total for everybody was right. The operator's total left out the money that families pay for the extra electricity,
so operator and households did not add up to it. The event still loses money, and the pages say so.**

## 1. What was found

On the frozen demonstration evening the settlement page showed three totals:

| Shown until 27 December 2026 | ₹ |
|---|---|
| Programme operator | −130.20 |
| Households that took part | +45.22 |
| **These two together** | **−84.98** |
| Everyone together, as shown | **−73.14** |
| **Unexplained** | **11.84** |

| | |
|---|---|
| **How to repeat it** | `Demo("n40", 2026, grid_check=False)` to the settlement, then `d.event.settlement["value"]` |
| **Root cause** | A refill needs more electricity than the battery gave. Families buy that extra electricity from the DISCOM. The households' account had it as a cost. The operator's account did not have it as income |
| **Classification** | Accounting-boundary issue. No energy was wrong and the combined total was right |
| **What it was not** | Not a rounding fault, and not a missing cost. It made the operator look **worse** than it was |

It is ₹11.84 from unrounded amounts. Rounded per home, as on a bill, it is ₹11.85.

## 2. Three accounts with one boundary each

| Account | Who | What counts |
|---|---|---|
| **Operator net** | The DISCOM that runs the programme | Electricity it does or does not buy, messages, credits it pays, bills it is paid |
| **Household net** | All homes asked, together | Credits, extra electricity on the bill, battery wear |
| **Combined programme net** | The two added | What is left when payments between them cancel: electricity, messages and wear |

Next to them stands **Resource impact** in kWh, which no price can hide: how much left the evening and how much came back.

The same evening, corrected:

| ₹ | Operator | Households | Combined |
|---|---|---|---|
| Evening electricity the DISCOM did not have to buy | 20.69 | | 20.69 |
| Electricity bought to refill the batteries | −30.40 | | −30.40 |
| Calls and texts | −20.00 | | −20.00 |
| Battery wear | | −43.42 | −43.42 |
| Credits to homes | −100.49 | 100.49 | cancels out |
| Extra electricity on household bills | 11.85 | −11.85 | cancels out |
| **Net** | **−118.35** | **45.22** | **−73.13** |

The operator's net without the bills, −130.20, stays on the page in a sentence, so both views can be compared.

The combined total is −73.13 and not −73.14 because each home's wear is now rounded once, per home, and then added.

## 3. The evenings that the product shows now

| ₹, base prices | Typical | Favourable | Adverse | Typical, 400 homes |
|---|---|---|---|---|
| Operator net | −16.80 | −38.40 | −51.12 | −458.68 |
| Household net | +3.40 | +14.46 | +29.97 | +160.84 |
| **Combined programme net** | **−13.40** | **−23.94** | **−21.15** | **−297.84** |
| More electricity used, kWh | 0.25 | 0.37 | 0.36 | 5.03 |

**The typical evening loses less only because it does less.** A smaller loss is not a better result. All 89 evenings that were settled
ended at zero or below, and zero means that nobody was asked. The other 4 of the 93 were refused by the grid check and have no accounts.

## 4. One rule for rounding

Every amount is rounded once to the paisa, in decimal arithmetic, halves away from zero. Household amounts are rounded per
home. Totals add rounded amounts and are never rounded again. The page, the API, the downloaded report, the CSV and the message to a
home all read the same published amounts. The engine's unrounded amounts are left out of downloads. **Until the accounting review one second
figure was left:** the audit entry of the settlement took the credits from the engine's unrounded sum, 42.22 where the accounts have 42.23 on the adverse
evening. It now takes them from the accounts and also records the combined net.

The page also adds the lines up again by itself and shows an alarm if they do not match the server's total, if operator and households do not
add up to the combined net, or if the server's own check failed. The first version tested only the columns and would have missed the original error. A missing price leaves
every total that needs it as "awaiting input". It never becomes zero.

## 5. Tests

36 cases: operator plus households equals combined; the audit entry equals the accounts; credits and bills cancel and no line is counted twice; all price sets at 40 and 400
homes; prices such as ₹0.005 and one third; each missing price; no prices; decimal halves; a total that is not rounded again;
the same amounts in site, report, CSV and message; resources that follow the energy. A browser test adds every column on three evenings with
three price sets, to the paisa.

## 6. Boundary choices to know about

1. **Combined is not society.** It covers the DISCOM and the homes. It leaves out taxes, the makers, lower losses in the street and the value
   of a shortage avoided. No price was found for that value, so none is added.
2. **Energy after the agreed slot** is not valued as a saving, though its refill is counted as a cost. That is against us. It was zero on
   the evenings above. It is not zero everywhere: 0.34 kWh (₹3.23) on seed 987108 and 1.04 kWh at 2,000 homes.
3. **Avoided electricity uses the meter's reading, the bill uses the energy really taken.** The two differ by the simulated error of
   the meter: 0.31 against 0.29 kWh on the typical evening. With the energy really given, that evening would lose ₹13.52, not ₹13.40. The page says
   which figure is the meter's.
4. **Network loss of 15%** raises both the avoided and the bought electricity. It is assumed.
5. **Equipment, enrolment and staff are not in one evening.** They are in the yearly calculation of
   [`SETTLEMENT_AND_ECONOMICS.md`](SETTLEMENT_AND_ECONOMICS.md), which counts resources and leaves out credits and bills. Money that only
   moves between operator and homes would not change that result.
6. A higher evening price helps only if less is refilled before 23:00 than was given. On each of the first three evenings above that can be read off the
   settlement page, which now says which case applies.

## 7. Independent accounting review

A reviewer that did not write the correction built the accounts again from the simulated energy flows and the prices, without using `accounts.py` or the arithmetic of
`settlement.py`. It was an AI agent started by the same tool, not an accountant.

**What it confirmed.** The cause and the sign: −73.1405 − (−130.2009 + 45.2157) = 11.8447, exactly the households' extra bill. Its own accounts matched ours to
the paisa on five cases and on all 89 settled evenings at three price sets. Nothing is counted twice. The yearly payment uses the same boundary, plus equipment.

**Its decision: APPROVED WITH CHANGES.** Every finding was checked and confirmed:

| # | Severity | Finding | What was done |
|---|---|---|---|
| F1 | Major | The audit entry could differ from the accounts by some paise, on 20 of 89 evenings | Fixed, tested on the adverse evening and at 400 homes |
| F2 | Major | The page called the combined figure "what the event is worth" and did not say what it leaves out | Fixed on the page, in the JSON and in the CSV. The prices of messages and batteries are listed |
| F3 | Major | The page's alarm would have missed the original error | Fixed. A test feeds it the old accounts |
| F4 | Major | The yearly payment did not say that it comes from the test before the grid check | Fixed under the table |
| F5 | Major | The README still described the old evening | Fixed |
| F6, F7 | Minor | Words that did not fit an evening on which nobody was asked, or nobody came | Fixed, tested on seeds 987116 and 987114 |
| F8 | Minor | The closing message kept the amount of the first settlement | Fixed. It is written again at every settlement |
| F9 | Minor | 0.31 and 0.29 kWh were both called "given" | Fixed. One is named as the meter's reading |
| F10 | Minor | The saving is valued by the meter's reading | Explained on the page and in section 6. The rule was kept: the meter is all that an operator can see. Bills and wear use the energy really given |
| F11 | Minor | The status said "illustrative" when a price was missing | Fixed |
| F12 | Minor | The money figures cover 89 evenings, not 93 | Said on the pages and here |
| F13 | Minor | ₹15,211 should be ₹15,210 | Fixed |
| F14 | Minor | "A smaller loss is not a better result" stood only in this document | Now under both comparison tables |
| F15 | Minor | The runbook's lowest fair credit left out the family's extra bill | Fixed, about ₹27 a unit |
| F16 | Minor | "A higher evening price would help" also showed at the highest price | Fixed |

**Recheck by the same reviewer, 27 December 2026.** It compared its own accounts again: 89 settled evenings, three price sets, 267 checks, no
difference, and the audit entry equals the accounts on all 89. It found F1 to F16 corrected, F3 and F10 each with a new fault of its own (N1 and N2), and five new points in all. We repeated each one:

| # | Severity | Finding | Verdict | What was done |
|---|---|---|---|---|
| N1 | Minor | Our repair of F3 raised a false alarm: with one price missing the page said "These amounts do not add up", because it compared an unknown sum with a known one | Confirmed. Only prices typed through the API could cause it | Fixed. The parties are compared when all three totals are known. Tested, also that a number in place of an unknown total still raises the alarm |
| N2 | Minor | "Money follows the meter, as a bill would" is not how the page counts | Confirmed | Now: the saving and the credits use the meter's reading, credits up to 120% of what each home planned; bills and wear use the energy really given |
| N3 | Minor | ₹44,000 a year scaled the whole amount, although ₹1,100 of it does not grow | Confirmed | ₹43,000, and ₹10,000 for the maker's case, with where the third comes from |
| N4 | Minor | "Cycles measured in a laboratory" is too strong: some points are assumed | Confirmed | Reworded in the price list, on the page and in the battery document |
| N5 | Minor | On seed 987116 "the checks left no home to ask" is not accurate. Three passed and had no usable slot | Confirmed | "No home could be asked" |

**Its decision at the recheck: APPROVED WITH CHANGES (N1 and N2).** Both were made, and it looked at all five once more, on its own server.
**Its final decision: APPROVED. Its verdict: FINANCIAL TRANSPARENCY READY WITH LIMITATIONS**, because every price is illustrative or
assumed and the yearly payment was not measured with the grid check. It also added up the two sums of `demo_evenings_high_demand.json` from the rows, and three of its evenings against the server.
