# Which evening the demonstration shows, and why

Protocol, written before the run: [`SCENARIO_PROTOCOL.md`](SCENARIO_PROTOCOL.md). Result:
[`results/demo_evenings.json`](results/demo_evenings.json). Code: `scripts/vpp_evenings.py`, `src/urjasetu/vpp/ops/evenings.py`. Tests:
`tests/vpp/test_vpp_evenings.py`. **EXPLORATORY SYNTHETIC. 27 December 2026, corrected the same day after a review (section 6).**

**In one line: the old demonstration evening was better than nine in ten. The site now opens with an ordinary one, in which one home
helps and 12% of the request is met, and shows a good and a bad one beside it.**

## 1. What was found

| | |
|---|---|
| **Finding** | Seed 2026 looked too good: ten homes asked, nine took part, 80% of the request delivered |
| **How to repeat it** | `scripts/vpp_demo_context.py` runs 120 other seeds. Its result, `results/demo_context.json`, was already published |
| **Root cause** | The seed was chosen while building and never replaced. The front page did say that it was lucky, but the demonstration still opened with it |
| **Classification** | Product-design limitation. The numbers were true |

**A fair reading of the old file.** We wrote "none of 120 other random starts gave as much". On 68 of the 120 the forecast asked for no
event, so nothing could be given. The fair sentence is **none of the 52 that had an event**. Those 68 were not all quiet: 49 of them ran short
by more than 0.1 kWh.

## 2. How the new evenings were chosen

The rule was fixed in writing first, and its SHA-256 is stored in the result. Seeds 987001 to 987200 had never been used. 93 of
them are evenings **on which the forecast asked for an event**. They make up the comparison. The other 107 are in section 4. One measure decides: **shortage cut over the evening, in kWh, refill included**.

| Evening | Rule | Seed | Shortage cut | Better than |
|---|---|---|---|---|
| **Typical**, opens the demonstration | Closest to the middle | 987071 | 0.23 kWh | 50% |
| **Favourable** | Seed 2026, if at or above the 75th percentile | 2026 | 0.91 kWh | 92% |
| **Adverse** | Lowest, among those where a battery ran | 987002 | **−0.02 kWh** | 0.5% |

No seed was dropped, replaced or run again for a better picture.

## 3. The three evenings side by side

| | Typical | Favourable | Adverse | Middle of 93, and the range that holds 8 in 10 |
|---|---|---|---|---|
| Enrolled, of 40 homes | 23 | 31 | 27 | 26 (22 to 30) |
| Pass every home check | 5 | 10 | 9 | 7 (4 to 10) |
| Held back by the grid check | 2 | 7 | 4 | 2 (0 to 5) |
| Asked, and took part | 3, 1 | 3, 3 | 5, 4 | 3 (1 to 7), 2 (0 to 5) |
| Requested, kWh | 2.48 | 2.75 | 0.96 | 1.51 (0.25 to 5.28) |
| Homes could give, kWh | 1.13 | 2.42 | 0.93 | 1.05 (0.57 to 1.90) |
| **Given, kWh** | **0.29 (12%)** | **0.91 (33%)** | **0.45 (46%)** | 0.40 (0.00 to 1.22) |
| **Shortage, kWh** | **1.37 to 1.14** | **6.00 to 5.09** | **0.09 to 0.10** | cut by 0.23 (0.00 to 0.77) |
| Minutes with a phase over its rating | 120 to 120 | 180 to 180, with 30 fewer on phase A | 255 to 255, with 30 new or heavier on phase A (15 of each) | 150 (0 to 270) |
| Taken back by the refill, kWh | 0.54 | 1.28 | 0.80 | |
| Backup lost, starts below the reserve | 0, 0 | 0, 0 | 0, 0 | 0 on all 93 |
| Stopped at the start for safety | 0 | 0 | 0 | 26 over all 93 |
| Combined programme net | −₹13.40 | −₹23.94 | −₹21.15 | −₹17.95 (−₹41.62 to −₹5.90) |

The same table is on `/scenarios`, a short one on the front page, and `/operator` names the evening that is open.

The middle figures for phases, refill and money cover the 89 evenings that were settled. The grid check refused the other 4, so they have none.
Counted as zero, the middle of the money would be −₹16.95. More energy moved means a larger loss at these prices, so **a smaller loss is not
a better evening**.

## 4. What the comparison leaves out

The 93 were picked by the forecast, not by what really happened. `scripts/vpp_evenings_missed.py` runs all 200 evenings and counts
([`results/demo_evenings_missed.json`](results/demo_evenings_missed.json)):

| | The forecast asked for an event | It asked for nothing |
|---|---|---|
| Evenings | 93 | **107** |
| Really short by more than 0.1 kWh, without any event | 88 | **72** |
| Shortage on them, kWh | 261.7 | 126.1 |
| Largest, kWh | 13.4 | 10.8 (seed 987142) |

- **The demonstration plans on the middle forecast, and that misses many short evenings.** 72 of the 160 short ones, 45%, got no event.
- Over all 160 short evenings the middle shortage cut is **0.00 kWh**, not 0.23. All events together cut 7.9% of all shortage.
- Planning for the high end of demand would have asked for an event on 65 of the 72. It would also have asked on 19 of the 35 evenings that were not
  short by more than 0.1 kWh. It is not the default, because every needless request costs messages, goodwill and one of a family's three events in a week.
- **The operator can choose it.** On a quiet evening the console says how much would be missing if demand runs high, and how often such evenings ran short,
  and it offers to plan for that case. On seed 987142, the largest miss, such an event would have cut the shortage from 10.77 to 9.74 kWh.
- The 107 are two kinds of evening. Where the high end of the forecast is short, 65 of 84 ran short. Where it is not, 7 of 23 did. The console
  quotes the figure that fits, at 40 homes only.

### What planning for high demand gives

`scripts/vpp_evenings_high_demand.py` runs all 84 evenings on which the console offers that choice, with the box ticked
([`results/demo_evenings_high_demand.json`](results/demo_evenings_high_demand.json)). Exploratory, on seeds that were already used:

| | 84 evenings |
|---|---|
| Really short by more than 0.1 kWh | 65 |
| Shortage cut, of all shortage on them | 22.1 of 122.2 kWh, **18%** |
| Middle cut on the 65 short evenings | 0.20 kWh |
| **Evenings on which the shortage grew** | **3** (987069, 987173, 987195), none of them with a warning |
| Homes asked, started | 395, 266 |
| Evenings with 0.1 kWh missing at most: how many, requests made, combined net | 19, 99, −₹539.63 |
| Phase overload: new, heavier | 60, 90 minutes |
| Starts that ended below the reserve | 1 (987143, home 6: its circuit drew 57% more than planned) |
| Combined net, on the 83 evenings that were settled. The grid check refused the other (987170) | −₹2,135.53 |

- On the three worse evenings part of the shortage came **after** the event and met the refill. The largest rise, 0.21 to 0.29 kWh, is larger than on the adverse evening
  that the site shows. The forecast did not show it, so the page cannot warn of that evening. It says before approval that such an event can make things worse.
- **A fault was corrected here.** Until the recheck of 27 December a plan for high demand was judged on the middle forecast, and its refill was timed by it. Both now use the high end. That moved the cut
  from 21.8 to 22.1 kWh: five evenings better, none worse, the same three grew.

## 5. What "typical" does and does not mean

- It is typical in **one** measure, the one that the event is for. In others it is not in the middle: it has fewer enrolled
  homes than 8 in 10 evenings and fewer that took part than most.
- It is typical of **our simulation**, on a scripted hot day with weak wind and no transformer fault after 15:00. It says nothing about a real
  street.
- On 11 of the 93 evenings no battery ran. On one the shortage grew. Both kinds can be opened by seed through the API.
- None of the three has a safety stop. We did not swap an evening to get one. The 400-home neighbourhood on the typical evening has two
  ([`BATTERY_RUNTIME_SAFETY_VALIDATION.md`](BATTERY_RUNTIME_SAFETY_VALIDATION.md)).

## 6. Record of the run, with its faults

1. **Two attempts crashed before any figure was shown or saved.** The first asked the engine-only runs for a key that only the grid
   check has. The second met an old fault: the power-flow page failed on an evening where nobody took part. Both were repaired, the second with a regression
   test. The third attempt ran to the end. The protocol file was not touched in between.
2. **Erratum in the published file.** `refused_by_grid_check` says 5. That counts evenings on which nobody was asked. The check refused **4**
   (987065, 987091, 987098, 987181). On the fifth, 987116, three homes passed the checks but none had a usable slot. The file was not
   edited. The script and the site now count the two apart, and a test fixes both numbers.
3. The favourable evening is not the best. 7 of the 93 did better.
4. `scripts/vpp_evenings.py --check` runs the three evenings again and compares every figure. `scripts/vpp_evenings_missed.py --check`
   and `scripts/vpp_evenings_high_demand.py --check` run three evenings of their files again.
5. **Corrected after a hostile review on the same day.** This page and the site said that the 93 "had a shortage" and gave no figure for the other
   107. The site gave the adverse evening's extra overload as 15 minutes, because it took the larger of two numbers that have to be added.
   The choice of the three evenings did not change: the rule was followed, its description was wrong.
6. **Corrected after the recheck of the same day.** The page of a quiet evening quoted 72 of 107 for both kinds, called the whole request missing power although part of it was load above the
   transformer's rating (seed 987111: 1.1 against 0.06 kWh), and said that the middle forecast "stays under the power available", which is not so on 11 of the 107.

If a later change to the product moves these figures, the new run is published next to this one.
