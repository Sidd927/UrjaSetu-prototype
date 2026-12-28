# Product thesis

Status: decided 2026-12-27 for the final-round prototype. Everything the prototype shows is SIMULATED on SYNTHETIC data
unless a line says otherwise.

## One paragraph

UrjaSetu is a neighbourhood virtual power plant for distribution companies (DISCOMs). It coordinates the inverter and UPS
batteries that homes already own, so that for a short window in the evening a home runs its fans, lights and router from
its own battery instead of from the grid. One home does this for an hour and little happens. A few hundred homes, chosen
in rotation and planned to stay above their own backup reserve, cover part of an evening supply gap. No home buys a new battery, and no home sends power to the grid.

## What "virtual power plant" means here

> Many homes' own batteries, coordinated to reduce demand behind the meter, with no export.

The words are used with that definition every time. The term is not settled in Indian law. The clearest text found is the
Odisha regulator's **draft** of 10 April 2026, which describes a VPP as distributed resources, storage and demand
response pooled through an aggregator that contracts with the distribution licensee (source S-02 in `SOURCES.md`). It is
a draft, and it is one state.

## The workflow

| Step | Question it answers | What the prototype does |
|---|---|---|
| SENSE | What can each battery safely spare right now? | Simulated telemetry with age, error and quality for each home |
| FORECAST | When will supply or a transformer be short? | Day-ahead demand and solar forecasts with a range, scored against simple baselines |
| DECIDE | Which homes, for how long, and why? | Safety limits first, then a fair, explained selection |
| ACT | Did the homes take part? | Simulated calls, texts, replies and battery discharge |
| SETTLE | What was delivered, and what is it worth? | Measured against a baseline, with losses, recharge and illustrative credits |

## Eight ideas that must not be mixed up

| Term | Meaning here | In scope |
|---|---|---|
| Behind-the-meter load substitution | The battery carries the home's own backed-up circuit, so the home imports less | **Yes. This is the only thing a dispatch does** |
| Grid export | Power flowing from the home to the street | **No.** Never modelled as a benefit, blocked by a rule and a test |
| Battery charging | Import from the grid to refill the battery | Yes, as a cost and as the cause of rebound |
| Battery discharge | Energy leaving the battery. More than the load served, because of losses | Yes, tracked apart from delivered energy |
| Demand response | A home changing its demand after a request | Yes. This is what the programme legally looks like |
| Aggregated flexibility | The sum over many homes, in kW for a stated time | Yes |
| Renewable intermittency management | Covering the hours when solar has stopped and demand has not | Yes, for the evening gap only |
| Transformer stress reduction | Lower loading on the transformer that serves those homes | Yes, inside the model |

## Default operating mode

**Behind-the-meter load substitution at the inverter's own input.** A standard home inverter already carries its backed-up
circuit from the battery whenever its input supply is absent. An event creates that same state on purpose, for a limited
time, by one of three routes:

| Route | Who acts | Interface status |
|---|---|---|
| Household action | The household switches off the socket that feeds the inverter, after a call | Ordinary use of an existing switch. **Simulated only** here |
| Certified plug | A BIS-marked 16 A plug-in smart plug with its own reclose timer opens the inverter's input | Products exist. **Proposed control concept**, not connected |
| Manufacturer mode | The inverter's own app or firmware switches to battery | Livguard, Microtek and V-Guard describe such a function in their own apps. **Manufacturer-supported but not connected** |

Consequences that the engine enforces:

- The whole backed-up circuit moves to the battery. The platform cannot ask for "half a home". Power is set by what is
  switched on, not by a command.
- Loads that are not on the backed-up circuit (air conditioner, geyser, pump) never move.
- When the input returns, the inverter starts recharging at once unless the manufacturer's firmware can delay it. That
  recharge is the rebound.
- No home-made relay, no wiring in the mains board, no export, no remote mains switching.

## Who it is for

The **primary user is the DISCOM control-room or area operator** who sees a stressed evening coming and has to decide
whether to ask for load shedding, buy costly power, or call flexibility.

| User | Sees | Decides |
|---|---|---|
| DISCOM operator | Forecast, stressed transformers, feasible reduction, who is excluded and why, results | Whether to run an event, its window and size, emergency stop |
| Household with an inverter | A call or text with time, length and credit; its own reserve; its history | Take part, decline, opt out, raise its reserve |
| Field technician | Homes with stale, doubtful or missing readings and why | What to check first |
| Programme operator | Participation, fairness, battery wear, safety refusals | Rotation rules, enrolment, reserve policy |
| Settlement staff | Requested, planned and delivered energy, baseline, losses, credits, audit trail | Whether to approve a credit |

## What every event must show

Upcoming event; forecast and confidence; total eligible flexibility; selected homes; reserve and battery limits;
requested against feasible; expected import reduction; actual simulated response; battery and reserve impact; rebound;
feeder impact; participant credits; flexibility not served; audit result.

## How it fits Challenge 03

The official brief asks for affordable, neighbourhood-scale tools that keep supply dependable when renewable output falls
below demand, run locally, support the DISCOM, need no hardware build, and show a measurable gain against a baseline, an
operating model and unit economics (S-01).

| Ask | Answer | Weak point stated plainly |
|---|---|---|
| Forecasting, load management, demand response | The five steps above | Forecasts are scored on synthetic data only |
| Local operation | Transformer-level view, per-home rules, runs on one laptop | No DISCOM system is connected |
| Affordable for low-income homes | No new battery. A family answers by phone, but the safety rules also need a battery reading, from a monitor or the maker | Homes without an inverter cannot take part. They gain only if the transformer stays up |
| Measured gain against a baseline | Paired simulation, same day with and without the event | The gain is small per home, about 0.1 to 0.3 kW |
| Operating model and unit economics | Role table above; `SETTLEMENT_AND_ECONOMICS.md` | Losses and wear cost more than the energy saved in every price case we tried |

## What the experiments did to this thesis

Added after the one-time test of 2026-12-27 ([`EXPERIMENT_REGISTER.md`](EXPERIMENT_REGISTER.md)).

- **Supported in the simulation:** events cover part of an evening shortage (15.7%, when only faults cut the
  supply), avoid some load shedding (7.2%, when the operator also cuts lines in turn), and
  keep batteries above their reserve in 99.9% of starts.
- **Not supported:** relief of a transformer's peak (0.6%); a gain from choosing homes by forecast; value from energy
  prices alone; and the claim that a family never loses backup.
- **So the honest product today is a pilot to run and measure, not relief to buy.** Its strongest use is an evening supply
  gap of up to two hours where many homes own a battery. Its value to a DISCOM would be a tested procedure, an honest
  account of each event and a list of homes that can safely help.

## What this product is not

It is not a battery seller, an energy trader, an inverter controller, a live DISCOM integration, or proof that any home
or utility will take part.
