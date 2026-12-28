# Phase limits and the grid check

Code: `src/urjasetu/vpp/ops/grid.py` (version `vpp-grid-1`). Tests: `tests/vpp/test_vpp_grid.py`. Written 27 December 2026.
Maturity: **IMPLEMENTED AND TESTED on a simulated network whose phases are ASSUMED**. No feeder was measured.

**In one line: the planner of engine vpp-1.0 looked at the street's total and could overload a single phase with the refill. The
product now checks every phase before anyone is asked. It holds homes back, so it delivers about a third less energy.**

## 1. What was found

In a walk through the frozen demonstration (seed 2026) the total load fell, and yet the busiest phase was over its rating for
longer: 150 minutes instead of 135. The page said so in one sentence. Nothing in the plan had tried to prevent it.

| | |
|---|---|
| **How to repeat it** | `Demo("n40", 2026, grid_check=False)`: create, notify, dispatch, then `network_view()["busiest_phase"]`. Also `scripts/vpp_demo_manifest.py`, which still checks 135 and 150 |
| **Root cause** | While an event runs it only takes load off. Afterwards the batteries refill, on the same phase. The planner sees one total for the transformer, so it cannot see that the refill lands on a phase that is already full |
| **Is the effect real?** | Yes, inside the model. It is not a display fault or a fault of the power flow |
| **Classification** | Incomplete engineering model: a limit was missing. And one modelling inconsistency, below |

### The inconsistency

The kW rating of the transformer uses a power factor of 0.90 (63 kVA is 56.7 kW). The three-phase power flow used 0.95, which makes
every phase look about 5% lighter than the rating allows. The product now uses 0.90 throughout. The published figures of the
engine keep 0.95, and are marked so. The same evening with one power factor:

| Seed 2026, minutes over the rating | Without the event | Engine alone | Product with the grid check |
|---|---|---|---|
| At least one phase, power factor 0.95 as first published | 135 | 150 | not used |
| At least one phase, power factor 0.90 | 180 | **195** | 180 |
| Phase A | 75 | 45 | 45 |
| Phase B | 165 | **180** | 165 |
| Phase C | 165 | **180** | 165 |
| New overload, added over the phases | | **45** | 0 |
| Heavier while already over, added over the phases | | **105** | 0 |

So the first finding understated the problem.

## 2. What the check does

It runs after the planner and before approval. A home is held back when its refill

1. would push its phase, or its transformer, over the rating in any quarter hour from 17:00 to midnight, or
2. would add to an overload that is already there.

| Choice | Value | Why |
|---|---|---|
| Forecast used | High end (p90) | A limit that protects equipment should hold when demand runs high. It holds less often than its name suggests: see section 6 |
| Who is assumed to take part | Every asked home | A yes from everybody is the worst case for the refill |
| Credit for other homes' reductions | None | A home that says no would take the room away |
| Smallest change that counts | 0.5% of the rating | The model cannot resolve less |
| Order | The planner's order, fairness included | After a hold the planner plans again without that home and may choose another suitable one. The new plan goes through the safety check and the grid check again, until every home fits |
| Missing rating | Nobody passes | Unknown means no |
| Missing phase of one home | It has to fit on all three | Unknown means the worst case |
| Missing phases of a whole neighbourhood | Transformer totals only, and the page says that phases were not checked | Nothing is invented |

Results are one of three: **accepted** (every home fits), **restricted** (some held back) and **refused** (nobody left, so no
event can be sent). The safety check of the battery stays separate and unchanged.

Refill that can wait (homes whose inverter maker allows it) now also waits until every phase is below 95% of its rating in the
high forecast.

## 3. What the operator sees

| Question | Where |
|---|---|
| Which phases are close to or over the rating, before anything is planned? | `/operator`, "Phases" |
| Which homes hang on which phase, and who is asked? | `/operator/event`, `/fleet` |
| Who was held back, when, and by how much would it have overloaded? | `/operator/event`, one line per home |
| What did the event do to each phase? | `/dispatch`: minutes over before and after, new overload, heavier, lighter |
| What is not known? | Named on the page, with the reason. A phase is never green because it was not checked |

Six cases are kept apart: overloaded before and unchanged; new overload; heavier while over; lighter while over; total falls; one
phase falls. When the total falls and a phase gets worse, one sentence says both.

**Changes below 0.5% can still cross the line.** On the adverse evening the refill of Home 17 tips phase A over for 15 minutes in
the high forecast. The table showed it from the start. The plan now says it in words as well.

## 4. What it costs and what it prevents

Exploratory, on 93 simulated event evenings of the protocol in [`SCENARIO_PROTOCOL.md`](SCENARIO_PROTOCOL.md):

| Sum over 93 evenings | Engine alone | With the grid check |
|---|---|---|
| Homes asked | 544 | 359 |
| Energy given | 71.8 kWh | **47.1 kWh** (−34%) |
| Shortage cut | 39.6 kWh | **30.6 kWh** (−23%) |
| New minutes over the rating, added over phases | 330 | **45** |
| Minutes made heavier while over | 2,640 | **135** |
| Evenings with any new or heavier overload | 54 | 7 |
| Evenings with a phase over its rating for longer | 8 | 1 |
| Evenings on which no battery ran | 4 | 11 |
| Combined programme net | −₹2,928 | −₹1,879 |

Of the 93 plans, 14 were accepted, 75 restricted and 4 refused.

**The check prevents harm. It does not bring relief.** On 84 of the 93 evenings a phase was over its rating before any event, and
the event shortened that time on only 2. In this model, spreading the homes evenly over the phases would do more.

The rule was designed on seeds 1 to 120, which are not used for the table above. With the middle forecast in place of the high
one, new overload on those seeds was 45 minutes and heavier overload 225, against 30 and 60 with the high forecast. The high
forecast was chosen for the reason in section 2, not because it gives more energy. It gives less.

## 5. Tests

34 tests cover balanced phases, unequal phases, homes that fit alone but not
together, an overload that is there before, a new overload with its figures, a total that falls while a phase gets worse, a
missing phase, a missing rating, missing phase data at larger sizes, one power factor in rating and power flow, the finding above
as a regression test, the final plan passing both checks again, a refused plan that cannot be sent, the audit entry for each home
held back, and a refill too small for the check that still crosses the line.

## 6. What stays open

1. **Phases are assumed.** Homes rotate A, B, C. Nobody measured a street. A real operator would need the phase of every home, and
   most DISCOMs do not have such a list.
2. **At 400 and 2,000 homes no phase is modelled.** Only transformer totals are checked. A phase could be over its rating without
   showing. The pages that show the grid check say so (`/operator`, `/operator/event`, `/dispatch` after the run, `/scenarios`). `/forecast`
   and `/fleet` do not.
3. **The planner itself is still blind to phases.** When a home is held back it plans again from what is left, but it does
   not look for homes on phases with room. An optimiser that knew the phases might deliver more. That would change the frozen engine and need a new test.
4. **The high end of a phase is passed too often.** The forecast of a phase shares out the transformer's forecast by each home's part in the
   last fourteen days. On the 93 event evenings, 18:00 to 22:00, a phase stood above its high end in **18.9%** of quarter hours, and the whole
   street in 9.7%, where 10% is meant. Example: on seed 987196 the plan was accepted with a high end of 94.5% on phase C at 21:15. In the run phase C
   stood at 105.2% and the refill took it to 107.0%. The plan now says "as long as demand stays inside the forecast's likely range", and
   the event page gives the 19%. A better forecast for each phase was not built, because it would need measured phase currents.
5. A home that ends early, by a power cut or an emergency stop, refills earlier than planned. The check does not cover that.
6. **The registered one-time test and the fourteen days of history ran without this check.** Its 14 results describe engine vpp-1.0.
   The check would lower the energy given in it. By how much is not known, because the seeds of that test may not be run again.
7. **The check adds load in a straight line.** A full power flow gave up to 0.3 points more on the cases that a reviewer compared. On one,
   99.80% in the check was 100.06% in the power flow. This is inside the 0.5% that the check leaves out, but it can hide a crossing.
