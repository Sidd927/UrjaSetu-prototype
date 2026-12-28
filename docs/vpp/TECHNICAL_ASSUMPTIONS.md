# Technical assumptions: values

Every value the engine uses, with its unit and where it comes from. **SOURCED** cites [`SOURCES.md`](SOURCES.md),
**DERIVED** is calculated from sourced values, **ASSUMED** has no source we could find. The values live in
`src/urjasetu/vpp/config.py`, `world.py`, `telemetry.py`, `economics.py` and `settlement.py`. If this page and the code
differ, the code is right and this page is a mistake.

## Batteries

| Value | Tubular | Flat plate | Lithium (LFP) | Basis |
|---|---|---|---|---|
| Largest share one event may use | 30% | 20% | 40% | ASSUMED |
| Inverter cut-off, share of usable capacity | 20% | 25% | 10% | ASSUMED |
| Highest discharge, kW per nominal kWh | 0.25 | 0.20 | 0.50 | ASSUMED |
| Charging from the grid, kW per nominal kWh | 0.13 | 0.12 | 0.25 | Tubular DERIVED from 17 A on a 150 Ah battery (S-21, S-22); others ASSUMED |
| Battery to socket efficiency | 0.80 | 0.78 | 0.88 | ASSUMED |
| Socket to battery efficiency | 0.72 | 0.68 | 0.92 | ASSUMED |
| Extra drain at high rate (Peukert) | 1.20 | 1.25 | 1.00 | ASSUMED |
| Cycles at 20 / 50 / 80% depth | 5,000 / 3,000 / 1,200 | 1,500 / 700 / 400 | 9,000 / 5,000 / 3,000 | Tubular S-26 (reseller copies); LFP at 80% S-27; others ASSUMED |
| Cycle life in the field | 60% of the laboratory figure | same | same | ASSUMED |
| Replacement, ₹ per nominal kWh | 8,000 | 6,500 | 15,600 | LFP S-27; others ASSUMED |

## Homes

| Value | Used | Basis |
|---|---|---|
| Homes with an inverter or UPS | 80% | ASSUMED, set for a demonstration street. Real shares differ widely: about 31% of Uttar Pradesh homes in 2019, under 5% in semi-urban and rural Maharashtra |
| Inverter homes that enrol | 80% | ASSUMED |
| Chemistry | 70% tubular, 15% flat, 15% lithium | ASSUMED |
| Nominal battery | 1.28 to 2.64 kWh | Product sizes, S-20 to S-27 |
| Health | mean 82%, spread 11% | ASSUMED |
| Inverter rating | 0.52 to 1.20 kW | S-20 to S-22 and smaller models |
| Backed-up circuit | fans, lights, television, router, sometimes a fridge | ASSUMED appliance counts and hours |
| Essential load | 42% of the evening circuit, 50 to 160 W | ASSUMED |
| How homes take part | 50% phone, 30% plug, 20% maker's firmware | ASSUMED. No home does today |
| Homes with medical equipment | 3% of enrolled | ASSUMED; never asked |

## What readings look like

| Value | Used | Basis |
|---|---|---|
| Charge error, one standard error | 5 points (monitor), 3 points (maker's app) | ASSUMED |
| Error of the surveyed circuit load | 21% | DERIVED: 12% survey, 12% day to day, 12% within the day |
| Enrolled homes without a monitor | 10% of phone and plug homes | ASSUMED |
| Missing charge reading | 3% of days | ASSUMED |
| Transformer readings missing | 0.4% single, 3% of days with a longer gap | ASSUMED |

## Behaviour

| Value | Phone | Plug | Maker | Basis |
|---|---|---|---|---|
| Says yes | 45% | 88% | 90% | ASSUMED |
| Says no | 20% | 8% | 7% | ASSUMED |
| A yes that works | 96% | 97% | 98% | ASSUMED |
| Share the planner counts on | 45% | 85% | 88% | ASSUMED |
| Switches back an hour late | 8% | never | never | ASSUMED |
| Forgets for four hours | 0.5% | never | never | ASSUMED |

No published response rate was found for asking a home to run from its inverter. These are the numbers a pilot would
measure first.

## Safety limits

| Limit | Value | Basis |
|---|---|---|
| Lowest protected charge | 50% of usable capacity | ASSUMED, stricter than the 60% daily use in Round 1 |
| Backup kept after an event | 2 hours of the whole circuit at its highest likely load | ASSUMED |
| Error margin on charge | 1.645 standard errors | One-sided 95% |
| Error margin on load | 1 standard error | ASSUMED. A cautious estimate, not a worst case: 24% of 233 completed runs at 40 homes used more |
| Extra battery time for homes that switch back by hand | 60 minutes | ASSUMED |
| Newest reading | 30 minutes | ASSUMED |
| Battery temperature | 5 to 45 °C | ASSUMED |
| Lowest health | 60% | ASSUMED |
| Event length | 30 to 120 minutes | ASSUMED |
| How often | once a day, 3 a week, 2 days running, 60 a year | ASSUMED |
| Battery use in a day, power cuts included | 40% of a full cycle | ASSUMED |
| Wait after a power cut | 4 hours | ASSUMED |
| Highest chance of a fault in the next 4 hours | 5% | ASSUMED |
| Approval lapses | after 60 minutes | ASSUMED |

## Neighbourhood and network

| Value | 40 homes | 400 homes | 2,000 homes | Basis |
|---|---|---|---|---|
| Transformers | 1 × 63 kVA | 4 × 160 kVA | 20 × 160 kVA | Standard ratings, S-28 |
| Homes per transformer | 40 | 100 | 100 | ASSUMED |
| Power factor for the rating | 0.90 | 0.90 | 0.90 | ASSUMED |
| Local solar | 12 kWp | 120 kWp | 600 kWp | ASSUMED |
| Firm supply | 1.06 × usual evening peak | same | same | ASSUMED |
| Wind on an average evening | 7% of the same base | same | same | ASSUMED |
| Low voltage | three lines, 25 m between homes, 50 mm² | not modelled | not modelled | ASSUMED |
| 11 kV line | not modelled | 350 m between transformers, 100 mm² class | same | ASSUMED |

## Prices

| Value | Low | Base | High | Basis |
|---|---|---|---|---|
| Evening power, ₹ per kWh | 6.5 | 8.0 | 10.0 | S-45 |
| Night refill, ₹ per kWh | 3.56 | 3.56 | 3.56 | S-44, November 2026 |
| Network loss | 15% | 15% | 15% | ASSUMED |
| Household tariff, ₹ per kWh | 8 | 8 | 8 | ASSUMED |
| Credit | ₹10 an event and ₹5 per kWh | same | same | PROPOSED, not an offer |
| Call and two texts, ₹ per home and event | 2 | 2 | 2 | ASSUMED from S-43 |

Programme costs per home are in [`SETTLEMENT_AND_ECONOMICS.md`](SETTLEMENT_AND_ECONOMICS.md).

## Which assumption matters most

From [`results/benchmark_sensitivity.json`](results/benchmark_sensitivity.json), 20 development neighbourhoods, 28 days:

| If in truth | Share of the evening shortage covered | Starts that went below the reserve | Backup lost in cuts |
|---|---|---|---|
| everything is as labelled | 11.0% | 0 of 2,994 | none |
| the charge error is twice as large | 9.8% | 0 of 2,693 | none |
| the monitor reads 10 points too high | 12.1% | 5 of 3,283 | none |
| **circuits draw 30% more than surveyed** | 17.8% | **66 of 3,952** | **0.75 home-hours** |
| half as many homes say yes | 6.4% | 0 of 1,619 | none |
| three in ten phone homes return late | 11.5% | 8 of 2,991 | none |

These are the development neighbourhoods; compare the rows with the first one. The one-time test on 40 others gave 15.7%, 6 of
5,722 and 4 home-hours. The power assumed to be available is varied in [`results/supply_ratio.json`](results/supply_ratio.json).

So the circuit survey is the measurement that protects families. Getting it wrong hurts more than a poor battery
reading.
