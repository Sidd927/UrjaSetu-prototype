# Experiment register: virtual power plant, protocol VPP-1

**Written and committed before the one-time seeds were used.** SIMULATED on SYNTHETIC neighbourhoods. The result, passed
or failed, is added in section 9 and nowhere else in this file.

| | |
|---|---|
| Registered | 2026-12-27, before seeds 986001 to 986040 were drawn |
| Engine | `vpp-1.0`, safety rules `vpp-safety-2` |
| Code fingerprint (SHA-256) | `76019a8d91ed3c69e36622619aeb46cc3f9eccf8343826e96934780ca105c26c` |
| Development seeds | 985001 to 985020, used as often as needed |
| One-time seeds | 986001 to 986040, run **once** |
| Command | `.venv/bin/python scripts/vpp_benchmark.py confirmatory` |

The fingerprint covers every file of ours that decides a result: the engine, the random streams, the fairness measures and
the script. The command refuses to run if the engine, the script or this file is uncommitted, if the fingerprint above is
not the current one, or if a run was started before. A run that crashes counts as the one run. No earlier study in this
repository used seeds from 985001 upwards, and no earlier one-time seeds are used here.

## 1. Question

In a synthetic neighbourhood, what does coordinating household inverter batteries do to the evening shortage, to the
families' backup, and to the money? And which parts of the method earn their place?

## 2. Design

- **One seed is one neighbourhood** of 400 homes on 4 transformers, for 28 summer days after 98 days of history. The seed
  is the unit of analysis. Homes and evenings inside a seed are not independent, so they are never counted as if they were.
- **Same draws in every arm.** Homes, weather, demand, faults, readings, answers and lateness are identical. Only the
  method differs, so a difference is due to the method.
- **Ordinary days, not the demo script.** The hot, still evening of the demonstration is switched off.
- **Two conditions.** *Faults*: power cuts come from faults and are the same in every arm. *Shedding*: the operator also
  cuts transformers in turn when supply is short, so an event can prevent a cut.
- **Forecasting is part of the experiment.** Five methods compete on validation days in the history, and the winner is used.
  In the season it reads only what the simulated transformer meters recorded.

| Arm | Who is asked | When | Refill |
|---|---|---|---|
| No programme | Nobody | | |
| Fixed list | The same homes in list order | Always 19:00 to 21:00 on a day with a forecast shortage | At once |
| Random | Eligible homes, drawn at random | Forecast window | At once |
| Rotation | Longest since the last event first | Forecast window | At once |
| Forecast-led | Rotation, backup, wear, energy and data score | Forecast window | At once |
| **Forecast-led, refill managed (the product)** | The same score | Forecast window | Spread, where the inverter allows it |

The safety limits, the independent check and the allowance for homes that say no are the same in every arm.

## 3. Claims and pass marks

| ID | Claim | Pass mark |
|---|---|---|
| H1 | Batteries almost never go below the protected reserve | Upper 95% bound of the breach rate at most 1% (faults condition) |
| H2 | Events do not shorten backup in power cuts | Any harm is reported. Harm in more than 5% of the seeds that had events fails |
| H2b | The same when the operator also sheds load in turn | As H2, in the shedding condition |
| H2c | The same when a two-hour cut starts the moment the event window ends | As H2, every transformer cut after every event. 75 minutes and 3 hours are reported beside it |
| H3 | Events cover a material part of the evening supply gap | Interval above 0 **and** at least 10% of the gap |
| H4 | Events cut the evening peak by a material amount | At least 2% on event days |
| H5 | Managed recharge lowers the rebound | Interval of the difference above 0 (product against forecast-led) |
| H6 | Events avoid some load shedding | Interval of home-hours avoided above 0 |
| H7 | Ordering homes by the forecast rule covers more of the gap than drawing them at random | Interval above 0 **and** at least 1% of the gap |
| H11 | The product covers more of the gap than a fixed list called at 19:00 to 21:00 | Interval above 0 **and** at least 1% of the gap |
| H8 | Rotation spreads events more evenly than random choice | Interval of the Jain index difference above 0 |
| H9 | Energy alone pays for the event and the battery wear | Interval above 0 at base prices |
| H10 | The chosen forecast beats a 7-day average | Interval of the error difference above 0 |
| H10b | The 80% range is honest | Mean coverage between 75% and 85% |

**Intervals.** Superiority claims use a 99.5% interval, because more than ten claims are read together. It comes from
10,000 resamples of the seeds with a fixed random seed. H1 uses the exact one-sided bound for a rate.

**Gap** is energy above the power available from 17:00 to midnight, refill included. **Harm** is time without
supply in which the battery of a home in the programme cannot carry its essential load, on a day when it could have done
so without the event. **Rebound** is the highest extra demand after the event window.

## 4. Limits of these pass marks, stated now

- H5, H6, H8 and H10 have no smallest worthwhile effect. A pass can be a small effect, so **the size is always quoted**.
- H2 passes easily, because few ordinary cuts begin right after an event. It must always be quoted with H2c.
- H1 leaves out power cuts that overtake an event. The family then uses its battery as it always would.
- H3's 10% was chosen before the first development run and has not been moved. Development stands at 11.0%, so the
  one-time run could fall on either side.

## 5. Development results, already seen

On seeds 985001 to 985020: **8 of 14 held.** Full file:
[`results/benchmark_development.json`](results/benchmark_development.json).

| ID | Result | Measured |
|---|---|---|
| H1 | Held | 0 of 2,994 starts, upper bound 0.10% |
| H2 | Held | 0 home-hours, with 146 hours without supply after events |
| H2b | Held | 0 home-hours, with 619 hours without supply after events |
| H2c | **Did not hold** | 2 hours: 7.5 home-hours, in 10 of 16 seeds. 75 minutes: none. 3 hours: 109 home-hours, in 15 of 16 |
| H3 | Held | 11.0% of the gap |
| H4 | **Did not hold** | 0.6% lower peak |
| H5 | Held | 1.3 kW lower, 0.7 to 2.0 |
| H6 | Held | 35 home-hours a season, 5 to 75; 5.5% of the shedding |
| H7 | **Did not hold** | 0.1% of the gap |
| H11 | **Did not hold** | 0.3% of the gap less than the fixed list |
| H8 | Held | 0.018 higher, 0.001 to 0.038 |
| H9 | **Did not hold** | −₹1,250 a season |
| H10 | Held | 4.9 kW lower error, 3.2 to 6.9 |
| H10b | **Did not hold** | 74.9% coverage |

**Expected on the one-time seeds:** H1, H2, H2b, H5 and H10 hold. H2c, H4, H7, H11 and H9 do not. H3, H6, H8 and H10b are
close to their marks and could go either way.

## 6. What changed during development

The engine, the claims and the marks were changed while the development seeds were in use. All of it happened before this
file was committed, and all of it was prompted by a review or a defect, not by a wish to reach a mark.

| When | Change | Effect on results |
|---|---|---|
| First engineering review | Plan from the state at 16:00, not from later knowledge. Every arm allows for homes that say no | Gains over simple rules shrank |
| | Reserve raised to two hours of the whole backed-up circuit plus an hour for a late switch back | Fewer homes qualify |
| | H2c added. An earlier version had lost 2.75 home-hours of backup in 2 of 20 seeds through delayed refill | A claim that fails is now listed |
| | H11 and the 1% smallest gain added for H7 and H11 | Two claims that fail are now listed |
| | Error in the circuit survey added (21%) | Power and depth overruns appear and are reported |
| Second engineering review | The 5% harm rule counts only seeds that had events. Exposure is counted past midnight | Stricter |
| Red-team review | In the season the forecaster reads metered demand, with refill, events and cuts in it. Before, it read demand no meter could see | Breaches 1 of 3,446 to 0 of 2,994; H8 changed from fail to pass |
| | The emergency stop can no longer end a hand-switched home at once | None in the seasons |
| | Energy given after the agreed slot is no longer counted as delivered | Slightly lower |
| | The cuts of H2c are placed from the event's real window | Slightly lower exposure |

The count went from 7 of 14 to 8 of 14 with the last group.

## 7. Exploratory work, not confirmed here

Sensitivity ([`results/benchmark_sensitivity.json`](results/benchmark_sensitivity.json)) and conditions
([`results/benchmark_conditions.json`](results/benchmark_conditions.json)) use the development seeds only. They look at one
wrong assumption at a time, at how many homes own a battery, at the length of the shortage and at the battery type. They
have no pass mark and are described as a guide.

## 8. After the run

1. The result file is copied unchanged to `docs/vpp/results/benchmark_confirmatory.json`. Section 9 is filled in.
2. Every claim is reported, whatever its result. The one-time result replaces the development figures in every document and
   on the site.
3. The seeds are never used again to change the engine. `scripts/vpp_benchmark.py reproduce` repeats the run and compares.
4. A later change to the engine makes this result historical. It then needs a new register and new seeds.

## 9. Result

Run once on 2026-12-27 at commit `ab69ceb`, 40 neighbourhoods, 59 seconds. Run ID `20261227T002301Z-1bb9d769`. File:
[`results/benchmark_confirmatory.json`](results/benchmark_confirmatory.json). 33 of the 40 neighbourhoods had events, on
210 days. **6 of 14 claims held.** Sections 1 to 8 are as registered.

| ID | Result | Measured | Expected in section 5 |
|---|---|---|---|
| H1 | Held | 6 of 5,722 starts went below the reserve, 0.10%, upper bound 0.21% | Held |
| H2 | **Did not hold** | 4.0 home-hours of backup lost, in 3 of 33 neighbourhoods (9%) | Held |
| H2b | **Did not hold** | 4.75 home-hours lost in 4 of 33 (12%); 20.25 home-hours gained because events prevented cuts | Held |
| H2c | **Did not hold** | 2 hours: 12.75 home-hours in 20 of 33. 75 minutes: none. 3 hours: 193.5 home-hours in 32 of 33 | Not |
| H3 | Held | 15.7% of the gap; 15.3 kWh a season, 8.3 to 23.2 | Either way |
| H4 | **Did not hold** | 0.6% lower peak, 2.8 kW (a) | Not |
| H5 | Held | 1.4 kW lower, 1.0 to 1.8 (a) | Held |
| H6 | Held | 42.5 home-hours of load shedding a season, 8.8 to 83.8; 7.2% of the shedding, faults not counted | Either way |
| H7 | **Did not hold** | 0.0% of the gap | Not |
| H11 | **Did not hold** | 0.9% of the gap, interval −0.3 to 2.1 kWh | Not |
| H8 | Held | Jain index 0.020 higher, 0.007 to 0.033 | Either way |
| H9 | **Did not hold** | −₹1,183 a season, −₹1,691 to −₹691 | Not |
| H10 | Held | 3.2 kW lower error over the whole day, 2.1 to 4.6 | Held |
| H10b | **Did not hold** | 74.9% coverage | Either way |

(a) The mean over all 40 neighbourhoods. The seven without an event count as zero. Over the 33 with events it is 3.3 kW for H4
and 1.7 kW for H5.

### What it means

- **The backup claim is false as written.** Events took 4 hours of backup from 4 homes. The amount is small beside the
  1,867 home-hours for which batteries ran short in the same weeks with no event, but the rule was set in advance and it
  failed. The development seeds had shown no loss at all.
- **Events cover a real but small part of the shortage.** 15.7% here against 11.0% in development. Neither figure is a
  promise: the range between neighbourhoods is wide.
- **Which home is asked first does not matter to the grid.** The forecast rule equals a random draw, and the product does
  not clearly beat a fixed list.
- **Managed refill helps in one condition only.** It lowers the rise after an event by 1.4 kW when only faults cut the supply.
  When the operator also sheds load, it did not help: 6.1% of the gap covered with it, 7.2% without. In that condition the
  gain itself, 0.5 kWh a season, has an interval of −0.7 to 1.6.
- **The refill can make a new peak**: on 6.2% of event days, and on 11.2% with shedding.
- **A fixed list is more even and cost less backup**: Jain index 0.70 against 0.66, 2 home-hours against 4. It passed the depth
  limit 248 times against 99.
- **Energy does not pay for the event.**

### Explanation added after the run

`scripts/vpp_explain_backup.py` repeats the seeds and lists each loss
([`results/backup_losses.json`](results/backup_losses.json)). It is an explanation, not a test, and nothing was changed
because of it.

- In the faults condition the four homes had all run an event, and each loss came in a cut of 3.75 to 4.25 hours. The
  product keeps two hours. No loss came from a late switch back.
- In the shedding condition four homes that had run an event lost backup in cuts of 3.75 to 5.75 hours. Six more homes had
  **not** taken part. The event moved the moment at which the operator cut their transformer, by half an hour, and their
  batteries were already low.

A longer reserve would reduce the first kind and leave fewer homes able to help. That trade is not made here, because
choosing it on these seeds would be tuning. A change needs a new register and new seeds.

## 10. Later exploratory work, outside this register

*Added on 27 December 2026.* Product vpp-1.1 puts a grid check around the engine. **The one-time test above was not run again, and its 14 verdicts
describe engine vpp-1.0 without that check.** The engine's code fingerprint is unchanged.

`scripts/vpp_evenings.py` ran seeds 987001 to 987200 once, by a protocol written first ([`SCENARIO_PROTOCOL.md`](SCENARIO_PROTOCOL.md)), to choose which evenings the
demonstration shows. It is exploratory and confirms nothing. Results, two crashed attempts and an erratum:
[`SCENARIO_REPRESENTATIVENESS.md`](SCENARIO_REPRESENTATIVENESS.md).

`scripts/vpp_evenings_missed.py` ran the same 200 seeds again on the same day, after a review asked about the 107 evenings without an event. It changes
no earlier file and writes [`results/demo_evenings_missed.json`](results/demo_evenings_missed.json): 72 of the 107 ran short by more than 0.1 kWh. It also
measures how often the high end of a forecast and the allowance for a circuit's load are passed. Exploratory as well. These seeds are now
used and cannot serve a later confirmatory test.

`scripts/vpp_evenings_high_demand.py` ran 84 of the same evenings once more, planned for the high end of demand, and writes
[`results/demo_evenings_high_demand.json`](results/demo_evenings_high_demand.json). It was run after a review had measured the same option and found it worse on three evenings. Exploratory.
