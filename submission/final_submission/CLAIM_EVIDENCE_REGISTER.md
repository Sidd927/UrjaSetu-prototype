# Claim and evidence register of the submission

Every number and every strong statement in the README. The deck has [its own register](../final_pitch_deck/final_candidate/CLAIM_EVIDENCE_REGISTER.md), with the same figures.
`results/` means `docs/vpp/results/`.

**Status.** *Public*: a published source. *Simulated*: our software on synthetic homes. *Derived*: arithmetic on another row. *Assumed*, *Estimated*, *Proposed*: as it says. **No row was measured in a real home.**

## The problem

| Claim | Evidence | Status | Limit |
|---|---|---|---|
| 36 of 61 days short outside solar hours, 6 in solar hours | P1 in `SOURCE_REGISTER.md` | Public | National peaks, April and May 2026 |
| 36 to 74 GW evening climb, doubled | P1 | Public | Net of solar only |
| More than half of the electricity cut in Maharashtra was cut between 18:30 and midnight | P2: 60% by Table 3.5, 53% by the report's text | Public | The report contradicts itself; both support "more than half". One state, one month |
| 31% and under 5% of homes own an inverter | P3 | Public | 2019, semi-urban and rural |
| Outage hours in homes are not measured by us | No such data exists here | Fact about us | |

## What is built

| Claim | Evidence | Status | Limit |
|---|---|---|---|
| Working software prototype v1.1, runs offline on a laptop | Tag `urjasetu-vpp-prototype-2026-12-27`; `docs/vpp/FINAL_RELEASE.md` | Tested code | No login, one local user |
| Five forecast methods compete, the most accurate is used; the linear model won on the typical evening | `src/urjasetu/vpp/forecast.py`; screenshot 04 | Tested code | The likely range held 74.9% of the time, not 80% |
| 38 safety rules in a separate program | `src/urjasetu/vpp/safety.py`, `N_RULES` | Tested code | Our own limits, no outside review |
| At least half the charge and two hours of backup in every plan | `docs/vpp/BATTERY_AND_SAFETY_MODEL.md` | Rule of the plan | In the registered test 6 of 5,722 starts went below the reserve |
| Homes with medical equipment are never asked | `src/urjasetu/vpp/eligibility.py:68`, `safety.py:79` | Tested code | Depends on what a family tells the programme |
| The grid check tests each refill on its phase | `docs/vpp/PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md` | Tested code | 40 homes only; phases assumed |
| Nothing is exported | `docs/vpp/BATTERY_AND_SAFETY_MODEL.md` | By design, simulated | |
| No outside service is called while it runs; no API key is needed | `docs/vpp/ARCHITECTURE.md`, section 5; `.env.example` | Checked | The set-up downloads libraries |
| A record that shows any later change | `docs/vpp/ARCHITECTURE.md`; screenshot 15 | Tested code | Shows a change, does not prevent it |

## Results

| Claim | Evidence | Status | Limit |
|---|---|---|---|
| **7.9% less evening shortage: 387.8 to 357.2 kWh, 30.6 less, 200 evenings** | `results/demo_evenings_missed.json` (`share_of_all_shortage_cut` 0.0789) with `results/demo_evenings.json` | Simulated, exploratory; 357.2 derived | Energy, not outage hours. 40 homes |
| Of the 93 evenings with a planned event, shortage fell on 77, did not change on 15, grew on 1 | Counted from the rows of `results/demo_evenings.json` | Simulated, counted by us | Only evenings with a planned event. **Not a success rate** |
| 72 of 160 short evenings without an event, 88 with one | Same file, `summary` | Simulated | Short means above 0.1 kWh |
| Typical: 1.37 to 1.14, 17% less, 1 of 3 homes | `results/demo_manifest_vpp-1.1.json` | Simulated | One home gave more than planned; part of it is luck |
| Favourable: 6.00 to 5.09, 15% less | Same | Simulated | A separate demo evening, not one of the 200 |
| Adverse: 0.086 to 0.104, 20% more | Same | Simulated | A very small amount, 0.017 kWh |
| Given 0.29, taken back 0.54 kWh | Same | Simulated | It moves demand, it does not save energy |
| Overload caused by our own events 2,970 to 180 minutes, 94% less, 93 evenings | `results/demo_evenings.json`: 330 + 2,640 and 45 + 135 | Simulated, exploratory; sums derived | Added over three phases; against our own earlier version; no relief for a full transformer |
| A third less energy, 71.8 to 47.1 kWh | Same | Simulated | The price of the check |
| Registered test: 6 of 14 claims held | `results/benchmark_confirmatory.json`; `docs/vpp/EXPERIMENT_REGISTER.md` | Simulated, registered, run once | Before the grid check. Not comparable with 7.9% |
| 1,781 Python and 87 browser tests passed on a Mac. On Linux one Python test fails, on GitHub (Intel) and in our own run (ARM). One browser test fails in our own run; GitHub did not start the browser tests | `docs/vpp/FINAL_VERIFICATION.md`; `docs/vpp/KNOWN_LIMITATIONS.md`, point 51 | Checked | Both failures have one known cause: 10 of 200 evenings differ there, the totals do not |

## Money

| Claim | Evidence | Status | Limit |
|---|---|---|---|
| Losses of ₹13.40, ₹23.94 and ₹21.15 for each evening | Manifest, `net_inr.combined` | Simulated | Example prices, no tariff agreed. Equipment and staff left out |
| Measuring 20 homes: about ₹1.3 lakh, range 0.7 to 2.6 | 20 × (₹6,399 + ₹150) = ₹1,30,980; 20 × 3,429 = ₹68,580; 20 × 12,975 = ₹2,59,500, from `docs/vpp/SETTLEMENT_AND_ECONOMICS.md`, section 4 | Derived, estimated | Equipment, fitting and survey only |
| ₹6,800 or ₹620 to set up a home | Same, 6,818 and 619 | Partly assumed | No maker has agreed |
| Modelled programme cost per kW-year: ₹7,000 to ₹10,000 through a maker's app, ₹29,000 to ₹43,000 with plug and monitor | Same, section 5: 7,036 and 28,913 before the grid check; roughly 10,000 and 43,000 with an allowance for it | Estimated; the upper figures are derived and rough | 40 events a year. A kW is the average simulated contribution of about 13 fitted homes, **not proven capacity**. Household credits, central staff and profit left out. No quotations |
| A maker's app is about four times cheaper | 28,913 ÷ 7,036 = 4.1 | Derived from the model | Depends on an assumed fee; no maker was asked |
| ₹0.20 crore for each MW goes to the licensee | P4 | Public | Not our income |

## Two remarks on the deck

The deck is approved and is not changed. Two of its source lines are shorter than the facts here:

- **Slide 13** says "On Linux one Python test differs, on one evening". That is right for the Python tests. Our own run on ARM Linux also found one failing browser test, on the same evening, and 10 of the 200
  published evenings come out different on Linux. The totals do not change.
- **Slide 9** lists scikit-learn. That is right: it is a required dependency. Earlier prototypes in the repository use it for a forecast. The virtual power plant needs it to be installed, because two of
  its fairness formulas sit in an older module that loads it, but no forecast, plan, safety check or result of the plant is calculated with it. The README names only what the plant calculates with.

## What we do not claim

A field pilot, a real inverter controlled, live battery data, installed hardware, real families, a link to an electricity company, real payments, export to the grid, proven profit, "7.9% fewer power
cuts", "one dependable kW", "83% success", carbon saved, an endorsement by Schneider Electric or anybody else.
