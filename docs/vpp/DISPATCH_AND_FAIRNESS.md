# Dispatch and fairness

Code: `src/urjasetu/vpp/dispatch.py`, `safety.py`, `twin.py`. Maturity: selection **IMPLEMENTED AND TESTED**, running the
event **SIMULATED ONLY**.

## 1. How homes are chosen

1. **Limits first.** Homes that fail any limit are out before a score exists. A high score cannot buy back a limit.
2. **Score, out of 100.** The operator sees the parts for every home.

| Part | Weight | Higher when |
|---|---|---|
| Rotation | 40 | It is longer since the last event, and the home has had fewer events than others |
| Backup | 20 | More charge is left above the protected level |
| Wear | 15 | The battery wears less per kWh served |
| Energy | 15 | The home can give more, so fewer families are disturbed |
| Data | 10 | Readings are better |

3. **Homes on overloaded transformers first**, then everyone, each in score order.
4. **Slots.** Each home gives its whole circuit for one unbroken slot, placed where the need is still largest. A slot that
   ends while the transformer is still busy costs a little, because the refill starts then.
5. **Stop** when the need is covered, after allowing for homes that will not answer.
6. **The independent check** removes any home that breaks a rule.

The weights are our choice. They were not fitted to anything.

## 2. What the operator sees before approving

Every home with a status and a sentence: chosen, eligible but not needed, left out, or refused by the check. The same
evening planned by the other rules, side by side. Energy requested, energy the homes could give, planned, and expected
after the likely answers. Those four numbers are never merged.

## 3. Doing it once

`planned → notified → dispatched → settled`, or cancelled. Each step can be taken once and only in order. A second
dispatch changes nothing and says so. Emergency stop blocks new events. A reply can be changed from yes to no, never from
no or no answer to yes. Before anyone is asked, the plan shows what the refill is expected to take back, and warns when the
event would make the evening worse.

## 4. Does the choice of rule matter?

This was tested and the answer is **no, not for the grid**. In the one-time test every rule covers 14 to 16% of the
shortage, because on most evenings nearly every eligible home is needed anyway.

| Way of running the same evenings | Shortage covered | Rise after the event | Evenness of events (Jain) |
|---|---|---|---|
| Fixed list, always 19:00 to 21:00 | 14.7% | 7.1 kW | 0.70 |
| Drawn at random | 14.3% | 5.7 kW | 0.64 |
| Rotation | 14.4% | 5.7 kW | 0.67 |
| Forecast-led | 14.3% | 5.7 kW | 0.66 |
| **Forecast-led, refill managed (the product)** | **15.7%** | **3.9 kW** | 0.66 |

- **Choosing by the forecast score gains nothing** over a random draw (0.0% of the shortage).
- **The product is not shown to beat a fixed list.** It covers 0.9% more of the shortage, with a range that includes zero.
  The fixed list gets there with 18% more requests and 39% more energy from the batteries.
- **The fixed list was also more even** (0.70 against 0.66) and cost less backup, 2 home-hours against 4. It passed the depth
  limit 248 times against 99.
- **Managed refill** lowers the rise after an event by 1.4 kW, with neighbourhoods without events counted as zero. That held. When the operator also cuts transformers in turn
  it did not help: 6.1% of the shortage covered with it and 7.2% without.
- **Rotation is slightly more even** than a random draw: 0.020 on the Jain index, range 0.007 to 0.033. The size is small.
  Eligibility decides who can take part far more than the order does.

Rotation is kept because it can be explained to a family. It costs the grid nothing.

## 5. Fairness beyond the score

- Homes without an inverter cannot take part. In the demo that is 4 of 40; in many places it is most homes. They gain
  only when the transformer stays up. This is a limit of the idea, and no scoring rule can change it.
- Homes with medical equipment are never asked and lose nothing.
- Saying no has no cost later: a decline is not in the score.
- Better-equipped homes (lithium, small circuits, maker's app) pass the limits more often, so credits lean towards them.
  The fleet page shows who is left out and why.

## 6. The rise afterwards

A battery that gave 1 kWh needs about 1.7 to 1.8 kWh to refill. If every home starts at once, the street sees a second
hump. Two things lower it: slots that end at different times, and a delay or half-rate charge for homes whose maker's
firmware could do that. Only a fifth of homes are assumed to have it, no maker has agreed, and the delay is two hours at
most, because an empty battery is not a backup.
