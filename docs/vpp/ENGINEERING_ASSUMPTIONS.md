# Engineering assumptions and corrections

What the engine takes to be true about homes, batteries and the network, why, and what was wrong before. Single values
with their units are in [`TECHNICAL_ASSUMPTIONS.md`](TECHNICAL_ASSUMPTIONS.md). Nothing here was measured on a home.

## 1. What an event does physically

A home inverter in India passes mains through and charges its battery. It supplies its circuit from the battery only when
it sees no mains at its input. So an event can do one thing: make the input go away for a while, by the household's own
switch, by a certified plug, or by a battery mode in the maker's firmware. The circuit wired to the inverter then runs
from the battery. Import falls by that circuit's load, and by nothing else.

| Follows from this | How the engine treats it |
|---|---|
| Power is what is switched on, not what is asked for | `power = min(backed-up load, circuit, inverter, battery limit)`; no set point exists |
| The whole circuit moves, or nothing | If the surveyed load plus one standard error passes any rating, the home is refused. It is never trimmed to fit. A real load can still be higher |
| Air conditioner, geyser, pump and kitchen stay on the grid | They are in the home's import with and without the event |
| Nothing can leave the home | Import is never below the load that is not backed up. `metrics.compare` measures this; it does not assume it |
| When mains returns, charging starts at once | The refill lands in the evening unless the maker's firmware can delay it. Only `MAKER_MODE` homes are given that ability |
| A power cut during an event is invisible to the family | The home stays on its battery; the event ends in the record and no credit is lost |

Source of the physics: [`../planning/PHYSICAL_FEASIBILITY_AND_SAFETY.md`](../planning/PHYSICAL_FEASIBILITY_AND_SAFETY.md),
sections 1 to 5.

## 2. Corrections to earlier work

### C-01: a battery cannot offset the whole home

The Round 1 deck and the first pipeline let each home give up to its average load, 0.8 to 1.1 kW, or 40% of its battery
over two hours. Only the backed-up circuit can move, usually 0.1 to 0.4 kW. On three synthetic days and 40 homes the old
limit claimed 15.16 kWh where the same calls could physically give 5.66 kWh, **2.7 times too much**. 28 of 29 events were
above the load that was there to serve.

Fixed in `src/urjasetu/pipeline.py`. The old limit is kept as a named option so that the error can be reproduced:
`scripts/vpp_compare_circuit_limit.py`, result in [`results/circuit_limit_comparison.json`](results/circuit_limit_comparison.json).
Older published studies that used whole-home limits, including the reliability study in `src/urjasetu/reliability.py`,
were **not** re-run. Their numbers should not be quoted for this product.

### Claims from Round 1 that are no longer made

| Round 1 | Now |
|---|---|
| 40% of the battery in every home | A limit by chemistry (20, 30 or 40%) and a protected charge of at least 50%, usually more |
| A sensor for ₹900 to ₹1,200 per home | That buys a metering plug. Knowing the charge needs a battery monitor as well: see [`SETTLEMENT_AND_ECONOMICS.md`](SETTLEMENT_AND_ECONOMICS.md) |
| A current clamp gives the state of charge | A clamp measures current in one wire. It does not know the charge, the health or the backup left |
| A relay board switches the mains | Rejected. Home-made mains switching is not certified and not safe |
| Homes feed the grid | They never do. They use less from it for a while |

## 3. Modelling choices that matter

- **Same day twice.** Each day is simulated with and without the event, from the same start and the same random draws. The
  difference is the effect. No real DISCOM could do this; the settlement document says what it could do instead.
- **Two loss steps.** Battery to socket (inverter, wiring, lead-acid rate effect) and socket to battery (charger and
  charge acceptance). Round trip is 58% for tubular, 53% for flat plate and 81% for lithium, before the rate effect. Both
  are assumed. They are the largest single reason that energy value is negative.
- **Charging.** Constant power up to 80% charge, then falling in a straight line to 12% of the rate. Real chargers have
  stages; the shape decides how long the refill lasts, not how much energy it needs.
- **What the planner knows.** Readings with error, age and gaps, a survey of the circuit with error, and the weather
  forecast. It never sees the true charge, the true load or the outcome. `telemetry.py` is the only door between the two.
- **Power cuts.** Faults per transformer, cuts per home, and disturbed days on which faults are eight times as likely.
  The warning available to the planner catches 60% of disturbed days and raises false alarms on 8% of others.
- **Network.** 40 homes: three-phase unbalanced low-voltage power flow for every quarter hour from 17:00 to midnight. 400 and 2,000 homes: a balanced 11 kV line where
  each transformer is one lump, so voltage along the street is missing at those sizes.

## 4. Known simplifications that favour the product

These are listed so that nobody has to find them.

1. The response rates used for planning are almost the same as the rates used to simulate homes. A real programme would
   have to learn them. One sensitivity run halves the yes answers.
2. The event day in the demo is scripted: 41 °C or hotter and wind at 15% of normal, with no transformer fault after
   15:00. The experiments do not use the script.
3. Homes return late for at most four hours, and a late return stops at midnight.
4. The supply plan is generous enough that shortage is an evening event, not an all-day one.
5. The history on which the forecaster first trains has no events, cuts or refill in it. In the season it reads the
   simulated meters, with all three.
6. The supply available is our assumption. See the table in
   [`FORECASTING_AND_DATA.md`](FORECASTING_AND_DATA.md), section 7.

## 5. What the power flow does and does not say

One 63 kVA transformer, three lines of homes 25 m apart, 50 mm² conductor, homes spread in turn over three phases, power
factor 0.95. All of it is assumed. For the demonstration evening:

| | Without the event | With the event |
|---|---|---|
| Worst quarter hour, busiest phase | 115% of its share of the rating | 113% |
| Time with the busiest phase above 100% | 135 minutes | **150 minutes** |
| Total load above 56.7 kW (three phases as one) | 75 minutes | 30 minutes |
| Lowest voltage at the peak | 236.5 V | 236.5 V |
| Losses at the peak | 2.19 kW | 2.13 kW |

The total looks better than the busiest phase. The event lowers the worst moment and then the refill holds one phase just
above its share for longer. **The honest summary is that the event does not relieve this transformer.** Spreading homes
evenly over the phases would do more, and costs no battery. The 11 kV cases (4 and 20 transformers) change by about one
percentage point.

> **Added on 27 December 2026.** The table uses a power factor of 0.95 for the power flow and 0.90 for the rating in kW. That is
> inconsistent and makes each phase look about 5% too light. With 0.90 for both, the time over the rating goes from 180 to 195 minutes
> on this evening. The product now uses 0.90 throughout and holds back homes whose refill would add to an overload, after which the time stays
> at 180 ([`PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md`](PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md)). The table is kept as the record of engine vpp-1.0.

## 6. Known simplifications that count against it

1. Every home uses the error margins of a one-sided 95% limit on charge, one standard error on load and the highest load
   for the whole slot, all together.
2. Homes without a good reading are left out and never estimated.
3. All refill before 23:00 is priced as evening power.
4. A home gives one slot a day.
