# Battery and safety model

Code: `src/urjasetu/vpp/battery.py`, `eligibility.py`, `safety.py`, `twin.py`. Maturity: **IMPLEMENTED BUT NOT
FIELD-VALIDATED**. The rules run and are tested. The battery values are assumed.

## 1. What one home can give

```
power  = min(load on the backed-up circuit, circuit rating, inverter rating, battery discharge limit)      kW at the sockets
energy = min(charge above the protected level, depth limit, what is left of the daily limit) / drain       kWh at the sockets
time   = energy / highest likely load, rounded down to 15 minutes, 30 to 120 minutes
drain  = battery kWh used for each kWh served = rate effect / discharge efficiency
```

The highest likely load is the surveyed load plus one standard error. **It is a cautious estimate, not a worst case.** In 233 completed
runs at 40 homes, 24% used more energy than it allows for. The protected level is the highest of:

1. 50% of usable capacity;
2. the reserve the household chose;
3. the inverter's cut-off plus **two hours of the whole backed-up circuit** at its highest likely load.

The charge used is the reading minus 1.645 standard errors. Homes that switch back by hand keep one more hour, because
people are sometimes late.

### Worked example

A tubular battery of 1.8 kWh at 85% health holds 1.53 kWh. The circuit draws 0.20 kW on average and up to 0.25 kW with
the error margin. The monitor says 100% with a 5-point error.

| Step | Value |
|---|---|
| Drain at 0.25 kW: rate 1.74 times the 10-hour rate, rate effect 1.117, divided by 0.80 | 1.40 kWh from the battery per kWh served |
| Two hours of the circuit: 2 × 0.25 × 1.40 | 0.70 kWh, 46% of capacity |
| Protected level: 20% cut-off + 46% | **66%** |
| Lowest likely charge: 100% − 8% | 92% |
| Charge to spare: 26% of 1.53 kWh | 0.40 kWh in the battery |
| Depth limit: 30% of 1.53 kWh | 0.46 kWh |
| Energy at the sockets: 0.40 / 1.40 | 0.28 kWh |
| Time at 0.25 kW | 68 minutes, so **60 minutes** |

At its average load this home gives **0.20 kWh**, from a battery labelled 1.8 kWh. A phone home would lose another hour of
reserve and could give nothing. That is the honest size of the resource.

## 2. Who may be asked

A home is left out, with a sentence that says why, when any of these holds: not enrolled, opted out, medical equipment,
not available, any missing fact (circuit, inverter, battery, health, essential load, charge, temperature, chance of a
cut), old or patchy or uncertain readings, a fault, a cut now or in the last four hours, a cut too likely, worn battery,
temperature outside limits, a frequency limit reached, a circuit too large, or less than 30 minutes to spare. **A missing
value is a no.** It is never filled in.

## 3. The independent check

`safety.py` tests every chosen home again and can only say no. It shares the records and the policy with the planner, and
no code: a test fails if it imports the battery, eligibility or dispatch modules. Its arithmetic is written out a second
time, so a mistake in the planner cannot hide in the check.

- 38 rules. An empty list of violations is the only approval.
- Every comparison is written so that a missing or impossible number is a violation. An error inside the check refuses
  the home.
- It runs twice: when the plan is made, and again when each slot starts, on a fresh reading. In the demo, one home passes
  at 16:00 and is refused at the start because its new reading is lower.
- An approval lapses after 60 minutes. Approvals are issued again at the start.
- `tests/vpp/test_vpp_safety.py` breaks the planner on purpose and shows that the check still holds.

What it does **not** do: it cannot know that a record is wrong if the record is plausible. A survey that says 0.2 kW when
the circuit draws 0.3 kW passes every rule. See the sensitivity result below.

## 4. Stopping

| Way to stop | What happens |
|---|---|
| Emergency stop | Nothing further starts and new events are blocked until it is cleared. Plug and maker homes go back to the mains at once. **Homes that switched by hand can only be asked**, and go back when somebody acts |
| Household says no, ends early, or opts out | The home is out of this event, or of all later ones |
| A monitored battery reads its protected level | Plug and maker homes end on their own. A phone home cannot be ended remotely |
| Power cut | The home is already on its battery and stays there. The event ends in the record |

A stop for a phone home is a call. The simulation lets such a home end one quarter hour later at best, and later still if
that household is one that switches back late. The log says how many homes returned at once and how many were asked.

## 5. Does an event cost the family its backup?

**Sometimes, a little.** This decides whether the product is acceptable, so it is measured and not argued. Results of the
one-time test on 40 neighbourhoods, 28 days, 5,722 battery runs
([`results/benchmark_confirmatory.json`](results/benchmark_confirmatory.json)):

| Case | Hours without supply after events | Backup lost because of the event | Neighbourhoods with a loss |
|---|---|---|---|
| Ordinary simulated faults | 440 home-hours | **4.0 home-hours** | 3 of 33 |
| The operator also cuts transformers in turn | 1,475 home-hours | **4.75 home-hours**; 20.25 gained, because events prevented cuts | 4 of 33 |
| Stress: a 75-minute cut starts the moment every event ends | 7,983 home-hours | none | 0 of 33 |
| Stress: a two-hour cut | 12,608 home-hours | **12.75 home-hours** | 20 of 33 |
| Stress: a three-hour cut | 19,043 home-hours | **193.5 home-hours** | 32 of 33 |

The rule set in advance allowed a loss in 5% of the neighbourhoods. **The claim that events do not shorten backup failed.**
On the development neighbourhoods it had held, with no loss at all.

For scale, batteries ran short for 1,867 home-hours in the same weeks with no event. In the ordinary case the loss fell on
four homes, in cuts of 3.75 to 4.25 hours that overtook an event or came soon after it
([`results/backup_losses.json`](results/backup_losses.json)). The product keeps two hours, so these cuts were longer than
the promise.

The two-hour promise itself is also not perfect. In the two-hour stress case 12.75 of 12,608 home-hours were lost, about
one in a thousand, because some circuits draw more than the survey says.

What may be said: *two hours of backup are planned for, and were there in about 999 of 1,000 stressed home-hours. In
longer cuts some families lose part of their backup.* What may not be said: that events never cost anybody backup.

## 6. Battery wear

Each discharge uses up part of the replacement price: `price / (cycles at that depth × 0.6)`, in proportion below 20%
depth. The cycle figures are laboratory values from sellers for tubular batteries and one lithium point; the rest are assumed. At 14% average depth the model gives about **₹21 of wear
per kWh served**, more than the energy is worth. It is a proxy, not a prediction of battery life, and nothing in the
product says that battery life is unaffected.

## 7. Hardware boundary

No hardware exists. The product may only act on interfaces marked "Simulated only" in `evidence.py`.

| Way to reach the battery | Status |
|---|---|
| Household's own switch, asked by phone | Simulated only |
| Certified 16 A plug on the inverter's input | Proposed. Works only if the inverter plugs into a socket |
| Battery mode in the maker's app or firmware | The makers describe one. Not connected, not tested, no agreement |
| Battery monitor with a shunt | Proposed. Needs a fuse and a qualified person at the battery terminal |
| Home-made relay in the mains wiring | **Rejected** |
| Export to the street | **Rejected** |

This document is not an installation guide. Any work at a battery terminal or on household wiring needs a qualified
person and certified equipment.
