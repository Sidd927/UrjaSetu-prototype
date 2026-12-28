# Demo runbook

A demonstration of about four minutes. It runs offline and gives the same numbers every time. Everything on screen is
**simulated on synthetic homes**; say so first.

*Rewritten on 27 December 2026. The demonstration used to open on seed 2026, a lucky evening, in twelve steps. It now opens on an
ordinary one, in fifteen. Why: [`SCENARIO_REPRESENTATIVENESS.md`](SCENARIO_REPRESENTATIVENESS.md).*

## Before

1. `make build` once, then `make serve`. Open <http://127.0.0.1:8000>.
2. Open `/operator` once, so that the neighbourhood is ready. The first load of each size takes one to four seconds.
3. Choose **Typical** beside "Evening" and press **Reset demo**. The clock goes back to 16:00.
4. Window at least 1,280 pixels wide. Zoom 100%. Notifications off.
5. Offline check: turn Wi-Fi off and reload. Nothing changes.
6. `.venv/bin/python scripts/vpp_demo_manifest.py --product` says `The demonstration matches its manifest.`

**Fixed setup:** scenario `n40` (40 homes, one 63 kVA transformer), seed `987071`, product `vpp-1.1`: engine `vpp-1.0`, safety rules
`vpp-safety-2`, grid check `vpp-grid-1`, accounts `vpp-accounts-1`. Expected numbers:
[`results/demo_manifest_vpp-1.1.json`](results/demo_manifest_vpp-1.1.json). The file `demo_manifest.json` belongs to the frozen engine of seed 2026 and is
kept as history.

**The point to make:** this is an ordinary evening, and on an ordinary evening the idea does little. One home helps. What we show is a
system that checks itself, says no when it should, and does not hide the result.

## The fifteen steps

Press **Run the demo evening** on the front page. The guide bar leads through the steps. In steps 6, 8, 9 and 14 its button
first does the action, and a second press goes on. Starting the guide always resets to a clean evening.

| Step | Page | Say |
|---|---|---|
| 1 Meet the street and its transformer | `/operator` | "40 homes on one transformer, on a hot afternoon with weak wind. The street will be short from 18:45 to 20:15. This is an ordinary evening, not our best one." |
| 2 Read the forecast | `/forecast` | "Every quarter hour, with a range. Five methods competed. A simple one won, so we use it." |
| 3 Check the batteries | `/fleet` | "Charge, the reserve as a black mark, and the age of each reading. Missing data means no." |
| 4 Count the homes that can help | `/fleet` | "23 homes are in the programme. 5 pass every check tonight. Most drop out, and each has a reason." |
| 5 See what the grid allows | `/operator` | "A transformer has three phases. Phase C is already forecast over its rating. A battery that refills there would make it worse, so two homes are held back." |
| 6 Create the event | `/operator/event` | "The planner picks from what is left. Three homes, 0.7 units, against 2.5 requested. Most of the rest is missing because few homes pass the checks, some of it because the grid check held two back." |
| 7 Check safety, independently | `/operator/event` | "A second program, written separately, tests each home again. It can only say no." |
| 8 Ask the homes | `/dispatch` | "Simulated messages. One yes, one no, one does not answer. Nothing leaves this laptop." |
| 9 Run the evening | `/dispatch` | "The same evening twice, with and without the event." |
| 10 Read what was delivered | `/dispatch` | "0.29 units from one home. The shortage falls from 1.37 to 1.14 units, 17%. The forecast had expected 2.5. And the home gave more than planned, because its circuit drew more than its survey says. Part of this is luck." |
| 11 Look at each phase | `/dispatch` | "Phase C is over its rating for 120 minutes, with or without us. We did not fix it. We made sure that we did not add to it." |
| 12 See what each battery did | `/dispatch` | "Each home is checked at planning and again at its start. Both decisions are shown, with the reading each one knew." |
| 13 Watch the refill | `/dispatch` | "0.29 units given, 0.54 taken back. The event moves demand. It does not save energy." |
| 14 Settle the money | `/settlement` | "The operator loses ₹16.80, the homes gain ₹3.40, together a loss of ₹13.40. It needs a payment for being available, and nobody has agreed one." |
| 15 Draw the conclusion | `/settlement` | "What worked, what did not, and what nobody has tested." |

## If there is time

- `/scenarios`: the typical, favourable and adverse evenings side by side. **On the adverse one the event makes things worse**, and the page
  says so: the shortage grows by 0.02 units, and phase A is over its rating for 15 minutes longer and heavier for another 15.
- **A protective stop:** choose 400 homes on the typical evening, plan, ask and run. Two homes pass at 16:00 and are stopped at their start
  (transformer 2 home 50, transformer 3 home 20). Open one: planning and start stand apart, each with its reading. At this size the
  page also says that phases were not checked.
- `/fleet`: open a home that was left out.
- `/dispatch`: before running, choose a time under "Use the emergency stop at", then run. Plug and maker homes return to the
  mains at once. Homes that switched by hand are asked.
- `/settlement`: choose no prices. Money becomes "awaiting input", not zero.
- `/research`: the registered test, 6 of 14 claims held, what failed, and what the grid check costs.

## Questions to expect

| Question | Honest answer |
|---|---|
| Is any of this real? | The software is. The homes, batteries, messages and money are not |
| How do you switch the inverter? | Today, we do not. Three ways are described: the family's own switch, a certified plug, or the maker's battery mode. None is connected |
| Can it feed the grid? | No, and it must not. Homes use less for a while |
| How big is it? | About 0.2 kWh per home and event. On half of our 93 test evenings the whole street of 40 homes gave about 0.4 kWh or less |
| Why would a DISCOM care? | As a pilot to run and measure, not as relief to buy. With faults as the only cuts, events covered 16% of the evening shortage in the registered test. With cuts in turn as well, 6%, which could be chance. The peak fell by 0.6%. That test ran before the grid check, which gives up about a third of the energy |
| Does it protect the transformer? | No. It avoids making it worse. On 84 of 93 evenings a phase was over its rating before we did anything. Balancing the phases would do more |
| How do you know which phase a home is on? | We do not. The model rotates homes through A, B and C. A DISCOM would have to supply the list. Without it the check says "not checked" |
| Is your forecast AI? | A linear model won. Boosted trees were tried and lost |
| Do you wear out the battery? | Yes, a little: about ₹21 for each unit served, in our estimate. The refill also adds ₹5 to ₹6 to the family's bill. Credits below about ₹27 a unit would leave the family worse off |
| A home passed your safety check and then was stopped. Is the check wrong? | No. The first check uses the reading at 16:00, the second a new one at the start. A battery reading can be off by 5%. When the second one is lower, the home does not start, and its battery gives nothing |
| What if the power fails right after? | The plan keeps two hours of the circuit. It is a plan, not a promise. When we placed a two-hour cut right after every event, families lost 12.75 hours of backup in 12,608 hours of cuts. With cuts at random times they lost 4 hours over 5,722 runs, in cuts of about four hours. We had set a limit for this in advance, so we report it as a failed claim |
| Is anybody else doing this? | Yes, a consumer VPP is being built in India, and one DISCOM has tried air conditioners. Ours starts from batteries people already own |

## The hardest questions

1. **"One home and 0.29 units. Why should anybody fund this?"** Not for the energy. The typical evening shows what is left when every
   check is on. A pilot would find out what we had to assume: who says yes, what a battery really gives, and which phase a home is on.
2. **"The street uses more energy between six and eleven with your event. What did you relieve?"** Yes, 0.16 kWh more. The event moves demand
   from the short hours to later ones and loses some on the way. It cuts the shortage and does nothing for total energy.
3. **"At what evening price does this pay?"** At none that we tried. At ₹6.5, ₹8 and ₹10 the typical evening loses ₹13.15, ₹13.40 and
   ₹13.73. It needs a payment for availability of about ₹28,900 per kW and year with a battery monitor, or ₹7,000 if a maker shares the
   charge; the public figures we found are ₹2,000 to ₹4,128. Those yearly figures come from the test without the grid check. The check costs about
   a third of the energy, so they are nearer ₹43,000 and ₹10,000 now, by rough arithmetic and not by a test.
4. **"What does your planning add over a fixed list of homes?"** Nothing we could prove. The fixed list was even a little fairer and cost
   less backup, but it drained batteries deeper. What helped is spreading the refill, and
   that needs a function in the inverter that no maker has agreed to. The planner's value is that every home gets a reason and
   an independent check.
5. **"Why would a DISCOM buy a 0.6% cut in the peak?"** It should not buy relief from this. It could run a pilot: a list of homes
   that can safely help, a tested procedure and an honest account of each event.
6. **"Where does the shortage come from? You chose the supply."** We did. Firm supply is assumed at 1.06 times the usual evening
   peak. Between 1.00 and 1.10 the share covered stays at 10 to 12%. The number of evenings changes a lot. Real supply data from
   one DISCOM would replace the assumption.
7. **"Did you pick this evening?"** By a rule written before the run: the one closest to the middle of 93. The rule, the seeds and
   every result are published. The evening we used to show was better than nine in ten, and it is still there as "favourable".

## Five more, from the last review

1. **"Your forecast said no shortage on 107 evenings, and 77 of them ran short. Why is that not on the page?"** It is now: on the front page, on
   `/scenarios`, on `/about` and on the page of a quiet evening, with the 72 that were short by more than 0.1 units. We plan on the middle forecast. Planning
   for high demand would have asked on 65 of the 72, and with next to nothing missing on 19 other evenings. The console offers that choice. We ran it on all 84: it covered
   18% of the shortage and made it larger on 3, which no forecast showed.
2. **"Your only home gave 67% more than planned. Is 0.29 a result or a survey error?"** Both. The battery really gave it in the simulation, because the
   circuit drew more than surveyed. The page says that part of it is luck. On all 93 evenings the middle is 0.40 units for the street.
3. **"You accepted a plan as safe at the high end, and the phase went to 107%. What is your high end worth?"** Less than its name. A phase passes it in
   19% of quarter hours, not 10%. The plan is safe only while demand stays inside the likely range, and it says so.
4. **"You do not know any home's phase. What does the check protect on a real street?"** Nothing yet. It shows what such a check needs and what it is
   worth: 45 minutes of new overload in place of 330, for a third of the energy. Without the list of phases it says "not checked".
5. **"What is the payment per kilowatt now, not before the check?"** Not measured. See question 3 above.

## If something goes wrong

| Problem | Do |
|---|---|
| A step looks stuck | Press **Reset demo**, then start the guide again |
| Page is blank | `make build`, then reload |
| Port in use | `make serve PORT=8010`, or see `RUNNING.md` |
| Numbers differ from the table | Check in the console header that the evening is Typical and the size is 40 homes |
