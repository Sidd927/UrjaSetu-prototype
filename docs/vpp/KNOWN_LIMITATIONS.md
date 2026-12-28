# Known limitations

Read this before quoting any number.

*Changed on 27 December 2026 for product vpp-1.1: points 4, 12, 13, 16, 17, 19, 29 to 31 and 36 to 48. Figures of the one-time test describe engine
vpp-1.0 without the grid check and were not changed.*

## Evidence

1. **Nothing is real.** Homes, demand, weather, supply, batteries, replies, messages and payments are synthetic or
   simulated. The street is not calibrated to a feeder.
2. **Most battery values are assumed**: efficiency, depth limits, cut-off, rate effect and health. No bench test was done.
3. **No response rate exists** for this request in India. The planner's rates are close to the simulated truth, which is
   kinder than reality.
4. **The demonstration evenings are scripted.** All are hot, with weak wind and no transformer fault after 15:00. The one that opens is
   the middle one of 93, by a rule written first. It is ordinary for this simulation, not for a real street
   ([`SCENARIO_REPRESENTATIVENESS.md`](SCENARIO_REPRESENTATIVENESS.md)). Until 27 December 2026 the demonstration opened on seed 2026 without a grid check, where 2.2 kWh
   were delivered. None of the 52 other evenings with an event in that comparison gave as much.
5. **The power available is assumed**, at 1.06 times the usual evening peak. It decides how many evenings are short.
6. The tests, experiments and reviews were done by the team with AI assistance. No outside engineer has checked them.

## Claims that failed the one-time test

6 of 14 held. These did not ([`EXPERIMENT_REGISTER.md`](EXPERIMENT_REGISTER.md)):

7. **Events do shorten backup, a little.** 4 home-hours in 5,722 battery runs, in cuts of about four hours. With a
   two-hour cut right after every event the loss was 12.75 home-hours in 12,608, and with a three-hour cut 193.5 in 19,043.
8. **The evening peak hardly falls**: 0.6% on event days.
9. **Choosing homes by the forecast score is no better than drawing them at random**, and the product is not shown to beat a
   fixed list. The fixed list was more even (Jain index 0.70 against 0.66) and cost less backup (2 against 4 home-hours). It
   passed the depth limit 248 times against 99.
10. **Energy does not pay for the event.**
11. **The 80% forecast range holds 74.9% of the time.**

## Size and value

12. A home gives about 0.2 kWh in an event. On the typical evening one home gives 0.29 kWh against a request of 2.48. The middle of 93
    evenings is 0.40 kWh for the whole street of 40 homes.
13. The event uses more energy than it saves: about 1.7 kWh comes back in for each kWh served. On the
    typical evening the street uses 0.16 kWh **more** between 18:00 and 23:00 than it would have without the event.
14. The base case needs ₹28,913 per kW and year with a battery monitor, or ₹7,036 if a maker shares the charge, before the grid check. The kW is a simulated average, not proven capacity. A
    request by phone alone would need ₹6,330, but our own safety rules refuse it. The public figures we found are ₹2,000 to ₹4,128. No one
    has offered a payment.
15. A programme that knows each battery's charge costs about ₹6,800 per fitted home to start in the base case, not ₹900 to
    ₹1,200.
16. **Events do not relieve an overloaded phase.** Without the grid check they made it worse: on seed 2026 the time over the rating
    rose from 180 to 195 minutes (first published as 135 to 150, with another power factor). With the check it stays at 180. On 93
    evenings the check still let through 45 minutes of new and 135 of heavier overload, against 330 and 2,640 without it.
17. **The refill can raise the evening's highest demand.** It did so on 6.2% of event days in the one-time test, and on 11.2%
    when the operator also cut lines in turn. With seed 2026 at 2,000 homes and
    without the grid check, the shortage got smaller but lasted 90 minutes, not 75. On the adverse evening the refill makes the shortage
    itself larger, 0.086 to 0.104 kWh.
18. With cuts in turn, events covered 6.1% of the shortage. The gain, 0.5 kWh in four weeks, has a range of −0.7 to 1.6.

## Safety and backup

19. The safety check trusts the circuit survey. If circuits draw 30% more than surveyed, about 1 start in 60 goes below its
    reserve. At 2,000 homes on the typical evening 2 of 217 starts did.
20. "Below its reserve" counts events and late returns. When a power cut overtakes an event, the family uses its battery as
    it always would, and that is not counted there. It is counted as lost backup if the battery then runs short.
21. Battery limits on depth and power bind the plan. A home that returns late, or draws more than the survey says, can pass
    them: 99 starts passed the depth limit and 49 the power limit, of 5,722. The deepest used 72% of the battery.
22. The emergency stop cannot end a home that switched by hand. It can only ask.
23. When the operator also sheds load, an event can move the time of a cut. Homes that took no part can lose backup by it.
24. The chance of a power cut comes from a model with an assumed warning. No outage feed is connected.

## Hardware and connection

25. No sensor, plug, monitor or inverter has been bought, built or connected.
26. Delaying the refill needs a function that no maker has agreed to provide.
27. Homes whose inverter is wired in, not plugged in, cannot use a plug at all.
28. No DISCOM, maker, regulator or competition organiser has reviewed or supported this.

## Network model

29. Conductors, distances, **the phase of each home** and transformer losses are assumed. Homes simply rotate through A, B and C. The power flow shows direction and size inside the
    model, not feasibility on a real feeder.
30. For 400 and 2,000 homes neither the drop along the street nor any phase is modelled. The grid check looks at transformer totals only, and
    the pages that show the check say that phases were not checked. `/forecast` and `/fleet` do not.
31. Removing load from one phase can lower the voltage of another slightly (about 0.15 V in the 40-home case).

## Software

32. No login, no roles, no database. A restart clears every session. Keep it on your own computer.
33. The audit trail shows a change but does not prevent one, and nothing is signed.
34. The Hindi and Marathi messages are drafts that no native speaker has checked. The website is in English only.
35. Older studies in this repository used whole-home limits and were not re-run (correction C-01).

## Grid check, stops and accounts (vpp-1.1)

36. **The planner does not know about phases.** The grid check holds homes back and the planner plans again from what is left, but it does not
    look for homes on phases with room. The check gives up about a third of the energy (47.1 against 71.8 kWh on 93 evenings).
37. **The one-time test ran without the grid check.** Its shares of the shortage, its peak figures and the yearly payment built on it would
    change with the check, probably for the worse. By how much is not known, because its seeds may not be run again.
38. The fourteen days before the demonstration evening are simulated without the grid check as well.
39. The check leaves out changes below 0.5% of a rating. Several such changes on one evening can still cross the line for a quarter hour, and
    the page then says so.
40. A home that ends early refills early. The grid check does not cover that.
41. **A battery monitor that always reads too high fools both safety checks.** Only a second measurement could find it.
42. The three accounts cover the DISCOM and the homes. Taxes, the makers and the value of an avoided shortage are left out
    ([`SETTLEMENT_ACCOUNTING_RECONCILIATION.md`](SETTLEMENT_ACCOUNTING_RECONCILIATION.md)).

## Found by the reviews of vpp-1.1

43. **The forecast misses many short evenings.** Over 200 simulated evenings it asked for nothing on 107, and 72 of those ran short by more than
    0.1 kWh, 126 kWh together. Counting every short evening, the middle result is no change, and events cut 7.9% of all shortage
    ([`SCENARIO_REPRESENTATIVENESS.md`](SCENARIO_REPRESENTATIVENESS.md), section 4).
44. **A phase passes the high end of its forecast in 19% of quarter hours**, where 10% is meant. The grid check rests on that high end, so an
    accepted plan can still meet a phase that is over its rating.
45. **The allowance for a circuit's load is thin.** 24% of completed runs used more energy than the surveyed load plus one standard error. The
    one home of the typical evening is an example: planned 0.18 kWh, gave 0.29. Part of that result is luck.
46. The grid check adds load in a straight line and can read up to 0.3 points below a full power flow.
47. The accounts value the evening saving by the meter's reading. With the energy really given, the typical evening would lose ₹13.52, not
    ₹13.40.
48. **Planning for high demand can make an evening worse, and the console cannot see which.** On 3 of the 84 evenings that offer it the shortage came after the event and met
    the refill. The page says so before approval, without a warning for the evening itself. Where a slot sits inside its window still follows the middle forecast ([`SCENARIO_REPRESENTATIVENESS.md`](SCENARIO_REPRESENTATIVENESS.md), section 4).
49. **With several transformers, the planner can ask homes that the forecast does not need.** When only one transformer is over its rating it first asks the homes there, then goes on until the
    whole request looks covered, with homes on other transformers that cannot relieve it. Of 56 plans at 400 homes (seeds 500001 to 500040, both forecasts) this happened on 3. On seed 500031
    it was 30 of 35 homes. The page says so before approval. The planner is part of the frozen engine and was not changed. With one transformer, as on the demonstration
    street, it cannot happen.
50. **Dozens of comparison requests at once can make the server wait.** The first comparison of the three sizes takes some 10 to 20 seconds after a start, and every further request for it waits and
    holds one of the server's threads. With 60 at once, another request took 10.5 seconds. All were then answered correctly. One user cannot cause this in normal use.
51. **Ten of the 200 published evenings do not come out exactly the same on Linux, so two tests fail there.** The first GitHub run showed one of them, seed 987142, because the test tries only a few
    evenings and stops at the first difference. All 200 were run on Linux on 27 December 2026. On eight of the ten, a plan for high demand, which the operator has to choose, comes out differently, sometimes
    clearly: on seed 987142 it cuts the shortage by 0.53 kWh there and by 1.02 on the Mac. On one, 987126, the ordinary event changes a little. **The totals are the same on both:** 387.8 kWh of
    shortage, 7.9% less, 72 of 160 short evenings missed, 2,970 and 180 minutes of overload. Planning the 84 quiet evenings for high demand covers 17.7% there, not 18.1%.
    **Cause, traced:** 16 of the 576 sine and cosine values that describe the time of day differ in their last digit between the two systems. Boosted trees can turn that into another split. With
    the Mac's values put in, all ten match. The typical, favourable and adverse evenings use the linear model, and they and both demonstration manifests match on Linux. The tests that fail are
    `test_the_evenings_left_out_can_be_run_again` and the browser test "a quiet forecast does not promise a quiet evening". Both were left strict.

## Outside the product

The older reliability workbench at `/workbench` has three known faults that can mislead when readings are missing: [`EARLIER_WORK.md`](../EARLIER_WORK.md#known-faults-in-the-reliability-workbench).
