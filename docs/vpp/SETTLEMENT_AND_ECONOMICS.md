# Settlement and economics

Code: `src/urjasetu/vpp/settlement.py`, `economics.py`. Maturity: **IMPLEMENTED AND TESTED on simulated energy**. Prices are
public figures or assumptions. **No tariff, credit or contract has been agreed with anyone, and nobody is paid.**

**In one line: at every price we tried, the energy moved does not pay for the refill, the messages and the battery wear. The
programme would need a yearly payment for being available, larger than the public figures we found.**

> **Corrected on 27 December 2026 (product vpp-1.1).** Sections 1 to 3 and 6 describe seed 2026 by engine vpp-1.0 alone. They are kept because the
> published test and manifest belong to that engine. Three things changed since: the site opens on another evening
> ([`SCENARIO_REPRESENTATIVENESS.md`](SCENARIO_REPRESENTATIVENESS.md)), a grid check holds homes back
> ([`PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md`](PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md)), and the operator's account now includes what families pay for extra
> electricity ([`SETTLEMENT_ACCOUNTING_RECONCILIATION.md`](SETTLEMENT_ACCOUNTING_RECONCILIATION.md)). The evenings shown now lose ₹13.40, ₹23.94 and ₹21.15.

## 1. The energy account of one event

Requested, possible, planned, started and delivered are five numbers in the same unit. They are never merged. Demonstration
evening, 40 homes, seed 2026, SIMULATED:

| | kWh | Meaning |
|---|---|---|
| Requested | 2.75 | What the forecast says is short |
| Possible | 2.42 | The most that homes passing every check could give |
| Planned | 2.42 | If every chosen home says yes |
| Started | 2.15 | Planned by the homes that did start |
| **Delivered** | **2.20** | Served at the sockets from batteries, inside the agreed slots |
| Taken out of batteries | 2.80 | Delivered plus inverter and battery loss |
| Needed to refill | 3.68 | Of which 2.87 before 23:00 |
| Lost | 1.48 | Refill minus delivered |
| Exported | 0.00 | Checked at every simulated meter |

Energy given after a home's agreed slot, because it switched back late, is listed apart and earns nothing.

## 2. How a delivery is measured

| Method | Demonstration evening | Use |
|---|---|---|
| Reading of the backed-up circuit during the slot | 2.20 kWh | Credits, capped at 120% of the plan. Needs a meter on that circuit |
| Smart meter against the home's earlier days | 1.30 kWh | What a DISCOM could do with its own meters. One home's change is smaller than its daily variation |
| The simulation's own truth, same day without the event | 2.20 kWh | Only a simulation can know this |

The gap between 1.30 and 2.20 is the reason that a smart meter alone cannot settle one home and one event.

## 3. The money of one event

| ₹, demonstration evening | Low, ₹6.5 | Base, ₹8 | High, ₹10 |
|---|---|---|---|
| Evening energy avoided | 16.81 | 20.69 | 25.86 |
| Energy bought to refill | −25.34 | −30.40 | −37.15 |
| Calls and texts | −20.00 | −20.00 | −20.00 |
| Battery wear | −43.43 | −43.43 | −43.43 |
| **Everyone together** | **−71.96** | **−73.14** | **−74.72** |
| Programme operator, after ₹100.49 of credits, **without the bills** | −129.02 | −130.20 | −131.78 |
| Programme operator, **with** ₹11.85 of extra bills *(corrected)* | −117.17 | −118.35 | −119.93 |
| Households that took part, together | +45.22 | +45.22 | +45.22 |

Each line is rounded to the paisa and the totals add the rounded lines, as on a bill. The settlement page does the same, so a
total can differ from the downloaded report by a paisa or two. *(No longer: since vpp-1.1 every amount is rounded once, on the server, and the
base total is −73.13 everywhere.)* The paise are there so that the columns add up. The prices are not
that exact.

- **A higher evening price makes it slightly worse here**, because 78% of the refill happens before 23:00 at the same high price. In general it helps only
  if less is refilled before 23:00 than was given.
- The operator's net first left out the bills, so operator and households added to −84.98 and not to −73.14. The total for everyone was right.
- Credits (₹10 an event and ₹5 per kWh) are a proposed scenario. They move money from the operator to families and do not
  change the first total.
- Refill after 23:00 is priced at the November 2026 night average, ₹3.56 (S-44). Evening prices are assumed inside the
  range reported for late 2026 (S-45). Network loss is 15%, assumed.
- With no price supplied, every rupee field says "awaiting input". It is never zero.

Over the one-time test a neighbourhood of 400 homes lost **₹1,183 in four weeks**, range ₹691 to ₹1,691.

## 4. What the hardware costs: the "₹900 to ₹1,200 sensor"

The Round 1 deck priced a sensor at ₹900 to ₹1,200 a home. **That buys a metering plug. It does not buy the charge of the
battery**, which every safety rule needs. All prices with tax where known, access date 2026-12-27.

| Part, one per home | Low | Base | High | Basis |
|---|---|---|---|---|
| 16 A energy-metering smart plug | 800 | 950 | 1,700 | SOURCED, S-40 |
| Visit to fit it | 150 | 300 | 500 | ASSUMED |
| Spares and returns | 60 | 100 | 200 | ASSUMED |
| **Plug, fitted** | **1,010** | **1,350** | **2,400** | |
| DC meter with 100 A shunt | 909 | 2,399 | 5,545 | SOURCED, S-41. The ₹909 unit was out of stock |
| Wireless controller board | 350 | 500 | 700 | ASSUMED |
| Isolated supply from the battery | 120 | 250 | 450 | ASSUMED |
| Fuse, holder, lugs, cable | 150 | 300 | 500 | ASSUMED |
| Temperature probe | 60 | 100 | 180 | ASSUMED |
| Enclosure and assembly | 200 | 400 | 800 | ASSUMED |
| Qualified installer visit | 400 | 700 | 1,200 | ASSUMED |
| Spares and returns | 150 | 400 | 900 | ASSUMED |
| **Battery monitor, fitted** | **2,339** | **5,049** | **10,275** | |
| **Plug and monitor** | **3,349** | **6,399** | **12,675** | |

Enrolment, consent and a circuit survey add ₹80, ₹150 or ₹300 for each home that joins. Yearly costs (messages, computing,
helpline, settlement) are ₹110, ₹280 or ₹930 a home. Nothing here has been bought, built or quoted to us.

## 5. What a whole programme would need to earn

This section counts resources only: equipment, messages, wear and electricity. Credits and bills move between operator and homes and are
left out. It uses the one-time test, which had no grid check. With the check a home helps on fewer evenings, so the payment needed
is probably higher than shown, and the settlement page says so. **Rough arithmetic, not a measurement:** if each fitted home gave
a third less power on average, as the energy on the 93 evenings suggests, the base case with plug and monitor would rise from ₹28,913 to about
₹43,000 per kW and year, and the case of a maker's app from ₹7,036 to about ₹10,000. Fixed costs are ₹27,800 and ₹5,900 of those figures and spread over a third less
power; the other ₹1,100, energy and wear, stay the same per kW. The third was measured in streets of 40 homes with phases. The yearly figures
come from neighbourhoods of 400 homes, for which no phase is modelled. *(An earlier version said ₹44,000, because it scaled the whole amount.)*

What a home gives comes from the one-time test, not from the demonstration evening. SIMULATED averages:

| Average | Value |
|---|---|
| Power of a home while it runs | 0.186 kW |
| Energy a home gives in an event | 0.203 kWh |
| Enrolled homes that ever pass every check | 35.8% |
| Of those, ready on an event evening | 62.5% |
| Of homes asked, those that run | 64.3% |
| **Average simulated contribution of a fitted home** | **0.075 kW** |
| Fitted homes for one kW of that average, which is not proven capacity | **13.4**, found among 37.4 enrolled |

Equipment is spread over 5 years at 10%. 40 events a year, so about 16 runs a home. Each fitted home also carries the
enrolment cost of the homes that turned out not to qualify.

| Way of taking part | Set-up a home (base) | Payment needed, ₹ per kW and year: low / **base** / high | Enough data for the safety rules? |
|---|---|---|---|
| Phone request only | ₹419 | 3,391 / **6,330** / 16,486 | **No.** The charge is a guess, so the home is refused |
| Smart plug | ₹1,769 | 6,956 / **11,095** / 24,956 | **No** |
| Smart plug and battery monitor | ₹6,818 | 15,210 / **28,913** / 61,218 | Yes, if such a monitor is built and tested |
| Maker's app or firmware | ₹619 | 3,391 / **7,036** / 18,956 | Only if a maker agrees and reports the charge |

What is paid today for something similar:

| Reference | ₹ per kW and year | Note |
|---|---|---|
| Demand-flexibility incentive in Rajasthan's rules and Maharashtra's draft | 2,000 | Goes to the distribution licensee, only above its target (S-03, S-04) |
| Two-hour grid battery, tender awards 2026 | 2,784 to 4,128 | Available every day of the year, not 40 evenings (S-46) |

**Every base case is above both.** The only low cases near them have no equipment, and one of those cannot be used safely.

### Break-even use

There is none in energy. Each event loses money, so more events make the payment larger:

| Events a year | Phone | Plug | Plug and monitor | Maker |
|---|---|---|---|---|
| 10 | 5,501 | 10,265 | 28,084 | 6,207 |
| 40 | 6,330 | 11,095 | 28,913 | 7,036 |
| 80 | 7,436 | 12,201 | 30,019 | 8,142 |
| 150 | 9,372 | 14,136 | 31,954 | 10,077 |

*(Base case, ₹ per kW and year.)*

### What would change this

1. A maker that reports the charge and accepts a request through its existing app, which removes the hardware.
2. A larger backed-up circuit, or lithium batteries, in the homes that take part.
3. A payment for something other than energy: an avoided transformer replacement or avoided shedding. Nobody has agreed one,
   and the simulated relief for a transformer is too small to claim (section 6).

## 6. Size: 40, 400 and 2,000 homes

The scripted hot evening, seed 2026, at three sizes, by engine vpp-1.0 without the grid check. SIMULATED. With the check 7 of 10, 5 of 73 and 14 of
357 suitable homes are held back.

| | 40 homes | 400 homes | 2,000 homes |
|---|---|---|---|
| Transformers | 1 × 63 kVA | 4 × 160 kVA | 20 × 160 kVA |
| Enrolled, passing every check, took part | 31, 10, 9 | 258, 73, 50 | 1,292, 357, 224 |
| Requested | 2.75 kWh | 31.5 kWh | 139.2 kWh |
| **Delivered** | **2.20 kWh (80%)** | **11.5 kWh (36%)** | **50.8 kWh (36%)** |
| Evening shortage | 6.0 to 4.4 kWh | 38.8 to 29.5 kWh | 187 to 147 kWh |
| Highest demand | 60.3 to 59.5 kW | 538.7 to 533.3 kW | 2,637 to 2,617 kW (−0.7%) |
| Minutes short by more than 2% | 135 to 75 | 105 to 75 | 75 to **90** |
| Minutes over a transformer's total rating | 75 to 30 | 75 to 45 | 90 to 90 |
| Starts below the reserve | 0 | 0 | 1 |
| Everyone together | −₹73 | −₹428 | −₹1,996 |

Four questions that must not be mixed up:

| Question | 40 | 400 | 2,000 | Label |
|---|---|---|---|---|
| **Computing:** does it run fast enough? | Forecast 0.3 s, plan and run 0.01 s | 0.8 s, 0.02 s | 3.2 s, 0.07 s | IMPLEMENTED AND TESTED, on one laptop |
| **Electrical, inside the model:** do voltages and loading behave? | Three-phase low-voltage power flow. Busiest phase 115% to 113%, but above 100% for longer | Balanced 11 kV line. 107% to 106% | Balanced 11 kV line. 112% to 111% | SIMULATED ONLY, on an assumed network |
| **Field data:** do the homes and loads match a real street? | No data | No data | No data | UNKNOWN |
| **Physical proof:** would a real feeder respond like this? | Not tested | Not tested | Not tested | UNKNOWN |

The larger sizes repeat the same kind of synthetic street. They test the software and the arithmetic, not a network. For 400
and 2,000 homes the voltage drop along the low-voltage lines is not modelled.
