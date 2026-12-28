# Why Home 1 passed at planning and was stopped at its start

Code: `src/urjasetu/vpp/ops/lifecycle.py` (reads the checks, changes neither), `safety.py` (rules `vpp-safety-2`, unchanged). Tests:
`tests/vpp/test_vpp_lifecycle.py`, `test_vpp_safety.py`. Written 27 December 2026. Everything here is SIMULATED.

**In one line: both decisions were right for what was known at the time. The stop did its job, no energy left the battery, and no
rule was changed. What was wrong was the page, which mixed the two decisions.**

## 1. What was found

In the frozen demonstration (seed 2026, no grid check) Home 1 was among the ten homes that passed the safety check. At its start the
same check stopped it: it could have ended at 53%, below its protected 59%.

| | At planning, 16:00 | At its start |
|---|---|---|
| Battery reading | 99.8% | 89.0% |
| Allowance for the reading's error (5%, one-sided 95%) | −8.2 | −8.2 |
| Lowest likely charge | 91.6% | 80.8% |
| What the slot could take, at the surveyed load plus one standard error, with a late return | −28.1 | −28.1 |
| Could end at | **63.5%** | **52.7%** |
| Protected charge | 58.7% | 58.7% |
| Decision | Pass | **Stop** |

| | |
|---|---|
| **How to repeat it** | `Demo("n40", 2026, grid_check=False)`, run to the results, read Home 1. Test: `test_home_1_passes_at_planning_and_is_stopped_at_its_start` |
| **Root cause** | The battery was full both times. The monitor is allowed to be wrong by 5%, and the two readings erred in different directions |
| **Classification** | Legitimate runtime safety event, and presentation ambiguity on our page |
| **Was the formula wrong?** | No. Planning and start use the same rule, the same load and the same floor. 400 random homes confirm that the figures shown are the figures of the rule |
| **Did energy leave the battery?** | No. "Could have ended at 53%" is a projection. The page now says that the event did not start in this home |

**Nothing was loosened.** No threshold moved and no home was left out to avoid the stop. In the product Home 1 is no longer asked on this
evening, for another reason: its refill would load phase A while that is full
([`PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md`](PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md)). Such stops still happen. On 93 simulated evenings
there were 26 with the grid check and 38 without.

## 2. The two decisions, kept apart

Every home on `/dispatch` and `/fleet` now shows its steps in order, with the time and the reading that each step knew:

`ELIGIBILITY_APPROVED` → `SAFETY_PRECHECK_PASSED` → `GRID_CHECK_PASSED` → `DISPATCH_REQUESTED` → `RUNTIME_RECHECK` → one end.

| End | Meaning |
|---|---|
| `COMPLETED` | Ran its slot |
| `PROTECTIVE_STOP` | A rule about the battery or the backup failed at the start, or the reserve was reached during the slot |
| `INSUFFICIENT_TELEMETRY` | The reading was missing, old or too uncertain. Known to be unknown, not known to be bad |
| `FAILED` | The switch did not work |
| `ENDED_BY_HOUSEHOLD` | The family returned to the mains early |
| `POWER_CUT` | A cut took over and the battery serves the home as always |
| `EMERGENCY_STOP`, `DECLINED`, `NO_ANSWER` | As they say |

Homes that pass narrowly are marked before approval: "Little room: it may be stopped when its turn comes". It is a mark and not a
percentage. We first showed a chance and removed it, because on the development evenings it foresaw 36 stops and 20 happened
in 241 starts. All 20 were in homes with the mark.

**To see one in the demonstration:** open 400 homes on the typical evening. Homes 50 on transformer 2 and 20 on transformer 3 pass at 16:00
and are stopped at their start.

| Home | Reading at planning, at start | Could have ended at | Protected |
|---|---|---|---|
| Transformer 2, home 50 | 100%, 89% | 42% | 50% |
| Transformer 3, home 20 | 100%, 92% | 47% | 53% |

## 3. The backup rule, reviewed

The protected charge is the highest of three figures: 50%, the reserve the family chose, and the cut-off plus two hours of the
**whole** backed-up circuit at the surveyed load plus one standard error. So it follows the size of the battery, its health and the circuit, and
it is different in each home. Two hours is a planning choice, not a promise. Cuts that last longer can use the battery up
([`EXPERIMENT_REGISTER.md`](EXPERIMENT_REGISTER.md), claim H2).

| Case | What happens | Tested |
|---|---|---|
| Charge falls between planning and start | Stopped at the start | Yes |
| Load on the circuit rises between planning and start | The check at the start uses the survey, so it does not see it. During the slot the home returns to the mains when its reading reaches the reserve | Yes |
| The reading disappears before the start | Stopped, as `INSUFFICIENT_TELEMETRY` | Yes |
| A power cut starts before the slot | The event does not start in that home | Yes |
| Emergency stop | No new start. Plug and maker homes return at once, families that switch by hand are asked | Yes |
| The monitor always reads too high | **Both checks are fooled.** The home can end below its reserve, and the result page shows it | Yes, as a known weakness |

## 4. What stays open

1. **A constant error of the monitor cannot be seen by either check.** Only a second measurement could find it.
2. **Both checks trust the circuit survey, and its margin is thin.** They allow for one standard error, which is not a worst case. Of 233
   homes that finished their slot in our 40-home runs, **24% used more energy than that**
   ([`results/demo_evenings_missed.json`](results/demo_evenings_missed.json)). A reviewer counted 7 of 31 at 400 homes and 41 of 214 at 2,000. The margin on
   the reading, 1.645 standard errors, covers part of it, so few homes end below the reserve. A wider margin on the load would leave fewer
   homes able to help. We did not choose one to fit a result: it needs measured circuits (question Q16). At 2,000 homes on the typical evening 2 of 217 starts ended below the reserve (transformer 11 home 98,
   transformer 7 home 62). Their circuits drew 24% and 43% more than surveyed. The frozen engine gives the same two.
   They stay on the page. On the 84 evenings planned for high demand 1 of 266 starts did (seed 987143, home 6), with a circuit that drew 57% more than planned.
   On the typical evening Home 35 gave 0.29 kWh where 0.18 was planned, because its circuit drew more than surveyed. The dispatch page says
   that part of this result is luck.
3. A reading that disappears **during** a slot is not modelled.
4. The size of the reading error (3% or 5%) is assumed. No monitor was bought or tested.
5. The engine rounds two figures in one refusal text, so it could say "0.36 kW, above the limit of 0.36 kW". The decision was right. The
   engine was left alone, and the product now shows a third digit when two figures would look equal (0.364 above 0.360).
