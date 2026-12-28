# 05 — Ranking and action model (flex-4.0)

_**SIMULATED.** Code: `src/urjasetu/flex4/ranking.py` (methods and UrjaSetu's twin), `actions.py` (field rule, budget,
execution), `metrics.py` and `gate.py`. Registered definitions: `02` Part A (A5–A8). Development changes and their
measured effects: §3 and `02` Part B._

## 1. What is predicted

- **Unit.** One DT over the 30-day horizon (days 90–119), decided at 00:00 IST on day 90.
- **Label y_i.** The DT has at least one local protection operation (an MCCB trip or a fuse operation) whose outage
  overlaps W_ext, with no action.
  - W_ext is the gap window plus the 3 h after each rostered restoration of the DT's feeder (`04` §6).
- **Consequence.** Gap-window customer-interruption hours (gap CIH).
- **Critical DT.** Gap CIH ≥ 88, i.e. two typical interruptions (02 A7).
- **Prevalence.** The calibrated world gives 15% at-risk DTs, about 18 per subdivision (`03` §3.1).

## 2. The methods (each gets exactly K visits, the same field rule, budget, costs, world and roster)

| Code | Method | Uses | Score (higher first) | Fallback |
|---|---|---|---|---|
| Q | Quarterly peak-load review. Inspired by the 2016 MSEDCL maintenance circular; not claimed to be MSEDCL's procedure | Latest quarterly clamp reading | Max over phases of (sum of circuit readings ÷ full-load current); ties by imbalance | — |
| B | Billed energy (weak baseline) | Billed kWh, days 60–89 | kWh ÷ rated kVA | — |
| R | Random | — | A seeded permutation | — |
| S | Simple physics rule, all hours | DT meter, days 62–89 | 99th percentile of the highest phase ÷ full-load current | Q's score if unmetered or < 50% valid |
| G | Simple physics rule, gap windows only | DT meter inside W_ext, days 62–89 | As S | Q's score if < 20 valid W_ext blocks (Part B) |
| H | Event history. Common reliability practice; not claimed to be MSEDCL's | Recorded complaints, days 0–89 | Complaint count; ties by S | — |
| **U** | **UrjaSetu** | Everything above plus its twin | **Risk list:** P(event), ties by recorded complaints (D-3), then consequence. **Visit plan:** §4 | Area shape for unmetered DTs |
| U-allhours | Ablation | As U | U with W_ext → all hours and the surge off | — |
| U-risk | Ablation | As U | U's risk list used as the visit plan | — |
| O-stress | Oracle: ranking upper bound, **not deployable** | The simulated truth | Realised no-action gap CIH | — |
| O-benefit | Oracle: outcome upper bound, **not deployable** | The simulated truth | Realised avoided gap CIH of each DT's field-rule action in isolation, greedy within the budget | — |

**Fairness of the comparison:**
- Every transparent method gets the same data UrjaSetu gets, where its definition uses that data.
- H gets the same complaint log.
- G gets the same W_ext history.
- The comparators were registered before any development run and were not changed (A12).
- `04` §2.1 explains why the nameplate-loading methods (Q, S, G) are at a physical disadvantage in this world. That
  was not designed in; it follows from the specification.

## 3. UrjaSetu's model

### 3.1 Registered structure (02 A5)

- **Replays.** For each DT, R replays of the 30-day horizon.
  - Each replay draws 30 days, with replacement, from the last 56 history days.
  - A drawn day carries the DT's per-phase profile, that day's gap mask and the roster mask of the DT's feeder.
- **Circuit shares** come from the latest quarterly reading. Each replay perturbs them with Dirichlet(κ × shares), and
  κ halves every 60 days of reading age (κ0 = 150).
- **Protection** uses the **nominal** curve and fuse threshold, an assumed surge k = 1.2 with τ = 45 min, and the mean
  restoration times.
  - **The twin never sees** the device bands, the surge factors or the restoration draws.
- **Unmetered DTs** get the mean shape of metered DTs of the same area type in the subdivision, scaled to the
  quarterly reading at its time of day.
- **Outputs per DT:**
  - P(event): the share of replays with a gap-window event;
  - consequence: the mean gap CIH;
  - P(any event, all hours);
  - confidence;
  - reason codes;
  - the predicted action (the field rule applied to the estimated peak-period snapshot), with its cost;
  - the twin's expected avoided gap CIH under that action, with its mean lead time.

### 3.2 Development changes (A12: imputation, replays, tie-breaks; development seeds 961001–961040 only)

Every run is in `runs/flex4/`. Each figure is the mean over the 40 development seeds, primary world, D0, K = 12,
B = ₹3 lakh. The transparent comparators did not change between runs: H was 0.965 / 13,509.5 throughout, the best
transparent method on both measures.

| Run | Change | U P@12 | U visit plan, avoided gap CIH | U-risk as plan | Why |
|---|---|---|---|---|---|
| dev0 `…082433Z-4e8af85e` | none (Part A model) | 0.856 | 9,211 | 11,440 | — |
| dev1 `…082601Z-995f0eb9` | **D-1 censoring masks** (imputation): mask 16 blocks after each recorded complaint; mask blocks below 0.75 × the 90th-percentile reference where that reference is ≥ half an MCCB setting; impute by the block-of-day median | 0.863 | 11,132 | 11,735 | The meter under-reads tripped circuits (`03` §4.1). The twin predicted "watch" for chronic trippers |
| dev2 `…083443Z-a21305b7` | **D-2 step reconstruction** (imputation): a step down matching the loss of one circuit (\|ratio − (1 − s)\| ≤ 0.12, share ≥ 0.25), from a circuit estimated at ≥ 0.9 × its setting, starts a censored run read as x / (1 − s). It ends at a matching step up, a gap, or 4 h. The complaint mask applies only where no step was found | 0.925 | 13,507 | 13,005 | On 4 development seeds it found 98–99% of censored blocks with no false detection, and cut the error on them from about 130 A to 10 A (scratch check against the truth, development only) |
| dev3 `…083722Z-09d4b5ca` | **D-3 tie-break** (tie-breaks): risk-list ties broken by recorded complaints, then consequence | 0.927 | 13,507 | 12,981 | 5–12 DTs per seed tie at P = 1 after D-2 |
| dev4 `…083854Z-ca7e2de6` | **D-4 replays 32 → 64** (replays) | 0.925 | 13,549 | 13,053 | Halves the Monte Carlo variance; costs about 50% more run time |
| dev5 `…090040Z-dcd8e918` | none: the frozen model on the full registered matrix, with controls | 0.925 | 13,549 | 13,053 | The development verdict of every criterion (`02` B6) |

**What development did not do:**
- It did not change the nominal curve or let the twin learn device positions from history. That would be a
  structural change outside A12.
- It did not use complaints in P(event), except as a tie-break.
- It did not touch any comparator, threshold, cost, world parameter or seed.

### 3.3 Confidence and reason codes

- **Confidence:**
  - **High** if metered, ≥ 70% valid blocks and a reading ≤ 90 days old;
  - **Low** if (unmetered or < 30% valid) **and** the reading is > 90 days old;
  - otherwise **Medium**.
  - Control N4 checks that no DT is High when nothing is metered and every reading is old.
- **Reason codes** (`_reasons`), each with its measured value:

  | Code | Condition |
  |---|---|
  | `CIRCUIT_NEAR_SETTING` | Estimated circuit-phase 95th percentile ≥ 90% of its MCCB setting |
  | `DT_NEAR_RATING` | Highest phase ≥ 95% of full-load current |
  | `PHASE_IMBALANCE` | Highest phase ≥ 1.2 × the mean |
  | `UNEVEN_CIRCUITS` | One circuit carries ≥ 60% of a phase (≥ 45% on a 3-circuit box) |
  | `GAP_COINCIDENT_PEAK` | ≥ 50% of the DT's top-decile load in W_ext |
  | `RESTORATION_SURGE_EXPOSURE` | ≥ 3 rostered restorations in 30 days and P > 0 |
  | `RECENT_COMPLAINTS` | Any recorded complaint in 90 days |
  | `DATA_GAPS` / `NO_DT_METER` | Low confidence or < 70% valid; or no meter |
  | `STALE_READING` | Reading > 90 days old |
  | `TWIN` | "x of R replays had a gap-window protection operation" |
  | `LIKELY_ACTION` | The predicted corrective action or augmentation proposal |

- G-R5 requires every top-12 DT to carry at least one driver code.

## 4. From ranking to action

### 4.1 The visit plan and the budget (identical rule for every method)

- **Visits.** K = 12 per 30-day cycle, 2 a day in the method's order from day 90. Each visit measures every
  circuit-phase at one random block of the DT's peak period (±2%).
- **The field rule** (`01` §6.2, registered, identical for every method) decides on the visit's own measurement:
  1. **Rebalance** if a circuit-phase is at ≥ 90% of its MCCB setting and an even split brings every circuit-phase to
     ≤ 85%.
  2. Otherwise **transfer** (tie, else link) if the DT is at ≥ 95% of full-load current (or a circuit-phase is still at
     ≥ 90% when balanced). The receiver must pass the check (`04` §7), and the transfer must move at least 10% of the
     circuit.
  3. Otherwise **propose augmentation** if the DT is at ≥ 95%.
  4. Otherwise **watch**.
- **Budget.** B = ₹3 lakh of corrective work per cycle, spent in visit order. Work that does not fit is deferred and
  has no effect. Visits cost ₹2,500 each and are counted separately.
- **UrjaSetu's visit plan.**
  - Greedy by the twin's expected avoided gap CIH, ties by P(event), taking only DTs whose predicted corrective cost
    fits the remaining budget, up to K.
  - The remaining visits are filled in risk order (`greedy_plan`, `urja_visit_order`).
  - The field rule, not UrjaSetu, decides what is done on each visit.
- **Transparent methods** visit in their ranking order. The oracle O-benefit uses the same greedy rule on the realised
  isolated benefits.
- `test_every_method_gets_the_same_visits_budget_and_rule` and `test_greedy_plan_respects_k_and_budget` check this.

### 4.2 Executing a plan in the simulated truth

- **Lead times.** Rebalance U{3…7} days, tie U{2…5}, link U{14…28}, augmentation U{60…180}. Draws are per DT and
  action and common to every method.
- **Planned outages.** Rebalance 1 h for the whole DT; tie 1 h and link 2 h for the moved customers. All start at
  11:00 on the completion day, and the change takes effect at 12:00.
- **Re-simulation.** Every DT whose currents an executed, effective work changes is re-simulated in one batch, with
  the same device draws, surge factors and restoration draws as the no-action run (`apply_many`).
- **Counting.**
  - Harm is counted: DTs with more unplanned CIH than with no action, and receivers that gain an operation.
  - Planned-works customer-hours count against the method in the all-hours endpoint.

### 4.3 No false benefits (enforced in code and tests)

- Visits alone, deferred work and inspection-only plans change nothing
  (`test_visits_alone_and_deferred_work_change_nothing`, control N8b).
- Augmentation never completes inside the horizon. The code asserts it (`test_augmentation_never_completes_inside_
  the_horizon`).
- Isolated benefits are realised single-DT changes, never assumed ones
  (`test_isolated_benefits_are_realised_single_dt_changes`).
- No-event and adequate-transformer controls must show zero benefit (N1, N2, N3, N6, N8).

## 5. Metrics and verdict rules

- **Ranking (K = 12):**
  - P@K, R@K, NDCG@K (gain = no-action gap CIH), average precision and FPR@K;
  - missed-critical (critical DTs outside the top K);
  - Brier score, and Brier skill against π, the development mean prevalence;
  - top-K Jaccard and Kendall τ stability against D0.
- **Outcome:**
  - avoided gap CIH and avoided all-hours CIH;
  - avoided operations and avoided unserved kWh;
  - harmed DTs and receiver harm;
  - money spent, deferred works, capex proposed and the action mix.
- **By group:** area type, rating, critical status, metered or unmetered.
- **Verdicts.** Seed-level percentile bootstrap, 10,000 resamples, `default_rng(4004)`. The rules are D2-8, level and
  non-inferiority (02 A10), checked by `test_verdict_rules` and `test_gate_passes_only_when_every_criterion_holds`.

## 6. Known weaknesses of UrjaSetu's model

1. **The nominal curve.** The twin uses one curve for every device, while the truth draws each device's position in
   the clause 7.2 band. A DT whose real MCCB is slow looks risky to the twin but rarely trips. Its history shows that;
   the twin does not use it.
2. **Event history is used only as a tie-break.** A product would combine it with the twin. Protocol-v4 registered a
   twin-only P(event), so this combination is a protocol-v5 question, with its own holdout (`11`).
3. **Imbalance is estimated from one quarterly reading.** A stale or unrepresentative reading misplaces the circuit
   shares, which decide who trips (`04` §2.1).
4. **Unmetered DTs get an area shape.** Their ranking rests on one clamp reading.
5. **The reconstruction (D-2) needs a step on the meter.** It misses trips whose previous block is missing, for
   example right after a roster restoration. The complaint mask is the fallback.
