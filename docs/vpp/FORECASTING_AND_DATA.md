# Forecasting and data

Code: `src/urjasetu/vpp/forecast.py`, `world.py`, `telemetry.py`. Maturity: **IMPLEMENTED BUT NOT FIELD-VALIDATED**.
All demand, weather, solar and supply in this product is **SYNTHETIC**.

## 1. What is forecast

At 16:00 on the event day the engine gives, for each quarter hour: neighbourhood demand and its likely range, demand on
each transformer, local solar, wind and firm supply. From these it works out the need:

```
supply gap         = demand − (firm supply + wind + solar)
transformer excess = demand on the transformer − its rating
need               = max(supply gap, sum of transformer excess), between 17:30 and 23:00
```

The event runs from the first to the last quarter hour of need. If that is more than four hours, it covers the four hours
with the largest need. An operator can type a different window and size.

"16:00" is when the plan is made. The forecast itself uses demand only up to the end of the day before, plus the weather
forecast issued then. That is a day-ahead forecast, used on the day.

## 2. Methods

Five methods compete on equal terms: same time yesterday, same time last week, average of the last seven days, a linear
model (ridge) and boosted trees. **The one with the lowest error on validation days is used, even if it is the simple
one.** On the demo seed and on 39 of 40 neighbourhoods of the one-time test the linear model won. Boosted trees, the most complex
method, never did. The first version of the project assumed that a more complex model would be better; it is not, here.

## 3. Time order

| Part | Days | Used for |
|---|---|---|
| Warm-up | 14 | Only as past values |
| Training | 49 | Fitting |
| Validation | 21 | Choosing the method, setting the range |
| Test | 14 | Reporting the error, nothing else |

After scoring, the chosen method is fitted again on the whole history, as an operator would do. A test changes the future
and checks that the forecast does not move.

In the season that follows, the forecaster reads only what the simulated transformer meters recorded: refill and earlier
events included. A power cut counts as a missing reading, not as low demand. The history before the season has no events
and no cuts in it, which is kinder than a real record would be.

## 4. The likely range

The range is split-conformal: the size of errors on the validation days at the same time of day, smoothed over about two
hours, at the finite-sample level for 21 days. It should hold four actual values in five.

| | One-time test (40 neighbourhoods) | Demo seed |
|---|---|---|
| Average error on the test days, whole day | 8.6 kW | 0.98 kW |
| Average error in the evening, linear model | **15.1 kW** on a mean evening of 382 kW; 21.7 kW for "last seven days" | see `/forecast` |
| Average error in the season, against the meters | 8.8 kW | |
| Average error of "last seven days" | 11.8 kW | 1.16 kW |
| Average error of "same time last week" | 16.8 kW | 1.57 kW |
| Error of the evening peak | 14.8 kW | 2.0 kW |
| Share of actual values inside the range | **74.9%, not 80%** | 93% |

**The range is too narrow on average.** The reason is that the last weeks of the history are hotter than the weeks before
them, and the conformal argument needs the two to be alike. The pass mark for this was missed and is shown as missed.

The forecast error at the peak, about 15 kW, is larger than what an event of 50 homes can remove, about 5 to 10 kW. A plan can
therefore ask for the right homes at the wrong moment. The product shows the range and offers a plan for the high end of
it.

## 5. Missing data

About 1.3% of transformer readings are missing in the demo. A gap takes the value of the same quarter hour on an earlier
day, never zero, and is never scored. Battery readings that are missing stay missing, and the home is left out.

## 6. Where the data come from

| Data | Class | Note |
|---|---|---|
| Homes, appliances, batteries | SYNTHETIC | `world.py`, from assumed counts and hours |
| Weather | SYNTHETIC | Hot-season temperature with day-to-day memory. Not a real city |
| Demand | SYNTHETIC | Sum of the homes. **Not calibrated to a feeder** |
| Supply, wind, solar | SYNTHETIC | The supply plan is set from the four weeks before |
| Battery telemetry | SIMULATED | True state plus error, age and gaps |
| Prices | Public or assumed | [`SOURCES.md`](SOURCES.md) |

The project has used real public data before: household voltage and supply readings from Prayas, exchange prices and
historical weather, in the earlier pipeline and research (`docs/EARLIER_WORK.md`). **None of it is used here.** Those
files hold single homes or national prices. None has a street of 40 homes on one transformer with inverter batteries, and
joining them would have looked real without being real.

## 7. The power available is an assumption, and it matters

No real supply plan was available. The engine takes the street's usual evening peak times 1.06 and adds wind and solar. This
one number decides how many evenings are short. `scripts/vpp_supply_check.py` tries others on the 20 development
neighbourhoods ([`results/supply_ratio.json`](results/supply_ratio.json)):

| Firm supply, times the usual evening peak | Event evenings | Shortage covered |
|---|---|---|
| 1.00 | 241 | 10.2% |
| 1.03 | 168 | 10.9% |
| **1.06, used** | 110 | 11.0% |
| 1.10 | 58 | 11.7% |
| 1.15 | 34 | 6.5% |

The share covered hardly moves between 1.00 and 1.10. The number of evenings, and so the value of a programme, moves a lot.

## 8. What a DISCOM would have to supply

1. Fifteen-minute load of each transformer for at least a few months, one hot season included.
2. The day-ahead supply position for the area, or a price or signal that stands for it.
3. Planned outages and the fault history of each transformer.

With these, the same code can be scored on real data before a single home is asked.
