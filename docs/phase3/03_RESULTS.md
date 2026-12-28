# 03 — Phase 3 results: development, holdout and verdict

_Every result here is SIMULATED: synthetic households and transformers, and simulated messages. No household, SMS or
IVR channel, utility or device was contacted. Effects are CLHI-RG household-hours per 1,000 homes per 30 days, paired
against the baseline on the same seed, with 95% seed-level bootstrap intervals (`02` A4, A10). Each figure comes from a
committed summary in `docs/phase3/results/`, named in §10._

## 1. Verdict

- **The holdout was run once, as registered.** Run `20261222T211052Z-28d1597c`, from clean commit `b68696a` with
  fingerprint `aadfbfd85092ec8a` (`02` B1). Seeds 959001–959060 for P63 and P70; 959001–959030 for everything else.
- **Every household-advisory arm FAILS gate-v3, and so does operator support.** A9 step 4 applies: **make no
  household-advisory reliability claim**, and recommend the strongest alternative (§6).
- **The holdout matched every expectation stated in `02` B6.** Its effects are smaller than in development (§5).
- **Answer to the Phase 3 question (`02` A1):**
  - Advice aimed only at the DTs forecast to approach their limits **reaches the right homes**. 100% of targeted
    messages in M70 went to the weak DT (G-8).
  - It does **not** deliver a practical, measurable reliability gain:
    - the demand response is too small for a DT meter to verify (0.48–0.94% against 2%);
    - the energy it defers creates harm above 10% of the benefit;
    - on a DT that overloads only occasionally (P70), the effect is below the minimum practical effect;
    - the benefit largely disappears under protection closer to MSEDCL's specification;
    - it costs more than the ₹50 regulatory anchor.
  - The causes are physical and behavioural, not a matter of tuning. No registered policy value moves the result
    (`02` B4).

## 2. Holdout results, by criterion

Thresholds are those of `02` A5. G-1 thresholds are 1% of the baseline: 171.7 in P63 and 105.1 in P70. G-3 thresholds
are 0.5%: 86.4 and 51.6.

| Criterion | `broad` | `broad_specific` | `targeted` | `targeted_specific` | `operator_support` |
|---|---|---|---|---|---|
| G-1, P63 | PASS 332.8 [282.2, 385.6] (1.94%) | PASS 335.2 [284.3, 388.5] (1.95%) | PASS 308.9 [257.8, 365.2] (1.80%) | PASS 313.6 [261.7, 370.7] (1.83%) | PASS 733.8 [616.3, 851.6] (4.27%) |
| G-1, P70 | **FAIL** 69.5 [43.2, 98.4] (0.66%) | **FAIL** 69.5 [43.2, 98.4] (0.66%) | **FAIL** 66.1 [41.8, 92.8] (0.63%) | **FAIL** 66.1 [41.8, 92.8] (0.63%) | PASS 195.2 [151.3, 240.8] (1.86%) |
| G-2 harm | **FAIL**: harm ÷ benefit 0.111 (P63), 0.161 (P70) | **FAIL**: 0.110, 0.161 | **FAIL**: 0.109, 0.219 | **FAIL**: 0.105, 0.219 | **FAIL**: trips +75.5 (P63), +4.6 (P70) |
| G-3, compliance 0.10 | P63 PASS 121.4; P70 INCONCLUSIVE 30.6 | P63 PASS 121.4; P70 INCONCLUSIVE 30.6 | P63 PASS 118.5; P70 **FAIL** 22.6 | P63 PASS 118.5; P70 **FAIL** 22.6 | 3-block restoration: P63 312.2, P70 100.3; trips still rise, so G-2 fails |
| G-4 no false benefit | pass | pass | pass | pass | pass |
| G-5(a) energy bridge | pass | pass | pass | pass | — |
| G-5(b) window demand ≥ 2% | **FAIL**: 0.48% (P63), 0.76% (P70) | **FAIL**: 0.49%, 0.78% | **FAIL**: 0.51%, 0.92% | **FAIL**: 0.52%, 0.94% | does not apply |
| G-6 fairness and caps | pass | pass | pass | pass | pass |
| G-7 ≤ ₹50 per avoided h | **FAIL**: ₹64.8 (P63), ₹308.8 (P70) | **FAIL**: ₹64.3, ₹308.8 | **FAIL**: ₹69.4, ₹299.3 | **FAIL**: ₹68.3, ₹299.3 | not evaluable (no sourced crew cost) |
| G-8 targeting | does not apply | does not apply | pass: 100% to the 70 kVA DT; 0 messages in N100 | pass: as `targeted` | does not apply |
| G-9 protection variants (reported) | fails: under fuse-like protection, harm ÷ benefit 0.137 (P63) and effect 0 (P70) | fails: 0.133; 0 | fails: 0.136; 0 | fails: 0.132; 0 | reported only |
| **Status** | **FAIL** | **FAIL** | **FAIL** | **FAIL** | **FAIL** |

Notes:
- **G-2 fails only on harm against benefit.** In every household arm, trips fall and net-harmed homes stay within the
  limit: 0.31% in P63 and 0 in P70. Battery-side harm appears in at most 1.7% of seeds.
- **G-5(b) intervals are narrow.** In P63 they lie between 0.46% and 0.54%, and in P70 between 0.73% and 1.00%. None
  comes near 2%.
- **G-6 holds everywhere.** No home loses more than 0.25 h per 30 days. Every segment's mean effect is positive. No
  curtailment request went to a medical home, and the frequency caps were never exceeded.

## 3. Why each option fails: the causal chain, link by link (holdout)

**1. Forecast and targeting: works, with one caveat.**
- **P63 (chronic overload):** alerts on 85 of 120 DT-days per season. Probability of detection 0.86; false-alarm
  ratio 0.35.
- **P70 (occasional overload):** alerts on 37 of 120 DT-days. Probability of detection 0.67; false-alarm ratio
  0.79, so four alerts in five precede no trip.
- **M70 (one weak DT):**
  - Every targeted message went to the 70 kVA DT.
  - That DT carries the feeder's lightest load and tripped 0.07 times per season. Over 30 seeds, 89 of its 90
    alerted DT-days were false alarms.
  - **Targeting picks the right transformer. It does not make the alerts accurate.**
- **N100 (adequate DTs):** targeted advice sends nothing. Broad advice still sends 4.6 messages per home-month, because
  its statewide trigger fires, and delivers no benefit.

**2. Reach: most requests never become an action.** P63 `broad`, means per season:
- 9,152 curtailment requests;
- 46% are blocked by the consent caps (3 per 7 days, 8 per 30 days);
- 20% reach homes with no usable channel;
- 8% go to homes that have opted out;
- 25% are sent. Of those sent, 90% are delivered, 60% understood and **16% acted on**;
- in all, **4.0% of requests lead to an action**. In P70 `targeted` the figure is 7.6%.

**3. Response: each action is small.**
- An acting home cuts 5–35% of its curtailable load, never critical or fridge load.
- 30% of acting homes keep the cut for only the first half of the window. Half start one or two blocks late.
- The result is a window demand reduction of 0.48–0.52% in P63 and 0.76–0.94% in P70. A DT meter cannot
  distinguish this from day-to-day variation (sd about 1.5%; `02` A5 G-5).

**4. Electrical change: a few trips are avoided.**
- P63: trips fall by 4.6–4.9 per season, from a baseline of 116.7 (−4%).
- P70: trips fall by 0.9–1.0, from 14.7 (−6 to −7%).

**5. Harm: deferred energy comes back.**
- The returned load (rebound for generic advice; deferred load for load-specific advice) pushes other blocks over the
  limits.
- Gross harm is 10.5–11.1% of gross benefit in P63 and 16–22% in P70, above the 10% limit.
- Load-specific content with a staggered restart lowers the ratio a little in P63 (0.105 against 0.109), but not
  below 10%.

**6. Reliability outcome: the result depends on how often the DT trips.**
- P63 baseline: about one trip per DT-day. The arms avoid 1.8–1.95% of CLHI-RG, which passes G-1.
- P70 baseline: about one trip per eight DT-days. The arms avoid only 0.63–0.66%, which fails G-1.

**7. Protection model: the benefit comes from the model's sensitive trip rule.**
- The model trips the whole DT above 1.25 × rating for one hour. MSEDCL's specified HRC fuses and outgoing MCCBs act
  per circuit and later (`04` §2).
- Under the fuse-like variant (1.40 / 1.60), on seeds 959001–959030 at central compliance:
  - baseline trips fall from 123.3 to 19.3 per season (P63) and from 17.1 to 0.23 (P70);
  - household effects fall by 73–75% in P63 and by 100% in P70 (§4).

**8. Cost: an assumed platform fee dominates.**
- Cost per avoided household-hour is ₹64–69 in P63 and ₹299–309 in P70, against ₹50.
- The assumed platform fee (₹100 per programme home-year) is 90–93% of the cost. Without it, the cost would be ₹6–7
  in P63 and ₹23–28 in P70.
- G-7 therefore depends on an unsourced assumption. G-2 and G-5(b) fail regardless.

**9. Operator support: faster restoration re-energises the overloaded DT.**
- Restoring after 2 blocks instead of 4 brings the DT back, with 15% cold-load pickup, into the same evening overload.
- Trips rise by 75.5 per season in P63 (baseline 116.7) and by 4.6 in P70 (baseline 14.7).
- Sensitivities (30 seeds) do not remove the problem:
  - restoring after 3 blocks still adds 28.1 and 1.4 trips;
  - with no cold-load pickup, 14.4 and 1.1;
  - with 2 h restoration, 119.7 and 7.8.
- Its large G-1 effect is real in the model, but it comes from shorter outages, paid for with more trips.

## 4. Where each option stops working (holdout, seeds 959001–959030)

**Compliance sweep.** Compliance is the share of homes that understand a message and then act; the central value is
0.30. Each cell gives effect / harm ÷ benefit / window demand reduction. "G-1" is the verdict against 1% of this
seed set's baseline.

| Compliance | `broad` P63 | `targeted` P63 | `broad` P70 | `targeted` P70 |
|---|---|---|---|---|
| 0.05 | 66.6 / 0.044 / 0.08% (G-1 FAIL) | 63.7 / 0.046 / 0.08% (FAIL) | 6.0 / 0 / 0.12% (FAIL) | 5.0 / 0 / 0.14% (FAIL) |
| 0.10 | 121.4 / 0.081 / 0.16% (FAIL) | 118.5 / 0.084 / 0.17% (FAIL) | 30.6 / 0 / 0.25% (FAIL) | 22.6 / 0 / 0.30% (FAIL) |
| 0.20 | 240.9 / **0.109** / 0.31% (PASS) | 243.4 / **0.123** / 0.33% (PASS) | 48.9 / **0.181** / 0.48% (FAIL) | 55.2 / **0.199** / 0.60% (FAIL) |
| 0.30 | 361.8 / **0.129** / 0.46% (PASS) | 350.9 / **0.125** / 0.50% (PASS) | 69.1 / **0.232** / 0.73% (INCONCLUSIVE) | 69.2 / **0.289** / 0.90% (INCONCLUSIVE) |
| 0.50 | 545.8 / 0.084 / 0.78% (PASS) | 556.2 / 0.077 / 0.84% (PASS) | 131.2 / **0.200** / 1.23% (PASS) | 116.5 / **0.203** / 1.49% (PASS) |
| 0.70 | 761.0 / 0.067 / 1.10% (PASS) | 751.9 / 0.064 / 1.19% (PASS) | 172.6 / **0.160** / 1.74% (PASS) | 151.9 / **0.141** / 2.12% (PASS) |
| 1.00 | 1009.2 / 0.049 / 1.59% (PASS) | 994.6 / 0.047 / 1.71% (PASS) | 230.2 / **0.142** / 2.48% (PASS) | 183.8 / **0.173** / 3.05% (PASS) |

Bold harm ratios break the 10% limit of G-2. The load-specific arms follow their generic counterparts closely; every
value is in the summary file.

- **P63:**
  - at compliance 0.10 or below, the effect is too small for G-1;
  - at 0.20–0.30, harm exceeds 10% of benefit;
  - from 0.50, G-1 and G-2 both hold, but window demand never reaches 2%. The largest value, at full compliance, is
    1.59–1.75%.
- **P70:**
  - harm exceeds 10% of benefit at every compliance level from 0.20;
  - window demand reaches 2% only at 0.70 for the targeted arms and at 1.00 for the broad arms.
- **No compliance level, up to 100%, lets any household arm pass G-1, G-2 and G-5(b) together in either scenario.**
  The decomposition in `02` B4 shows why. Caps, channels, cut size and persistence all bind together. Only lifting
  all of them at once gives about 3.7–3.9%.

**Protection variants (G-9; central compliance; same 30 seeds).**

| Protection model | P63 baseline trips | P63 effect: `broad` / `targeted` (harm ÷ benefit) | P70 baseline trips | P70 effect: `broad` / `targeted` (harm ÷ benefit) |
|---|---|---|---|---|
| Registered: > 1.25 × for 1 h, or > 1.50 × at once | 123.3 | 361.8 (0.129) / 350.9 (0.125) | 17.1 | 69.1 (0.232) / 69.2 (0.289) |
| Slower: > 1.25 × for 2 h | 63.4 | 168.6 (0.083) / 153.8 (0.090) | 5.9 | 38.0 (0) / 50.2 (0) |
| Fuse-like: > 1.40 × for 1 h, or > 1.60 × at once | 19.3 | 91.4 (0.137) / 92.4 (0.136) | 0.23 | 0 / 0 |

## 5. Development against holdout

| Arm | Scenario | Development effect (40 seeds) | Holdout effect (60 seeds) | Change | Development verdict → holdout verdict |
|---|---|---|---|---|---|
| `broad` | P63 | 446.9 [366.7, 529.8] | 332.8 [282.2, 385.6] | −26% | FAIL → FAIL; G-7 ₹48.5 passed in development, ₹64.8 fails |
| `broad` | P70 | 123.1 [76.6, 174.5] | 69.5 [43.2, 98.4] | −44% | FAIL → FAIL; G-1 PASS → FAIL |
| `broad_specific` | P63 | 459.9 [380.8, 540.8] | 335.2 [284.3, 388.5] | −27% | FAIL → FAIL; G-7 ₹47.2 → ₹64.3 |
| `broad_specific` | P70 | 129.7 [83.9, 179.9] | 69.5 [43.2, 98.4] | −46% | FAIL → FAIL; G-1 PASS → FAIL |
| `targeted` | P63 | 422.9 [347.4, 503.6] | 308.9 [257.8, 365.2] | −27% | FAIL → FAIL |
| `targeted` | P70 | 98.4 [55.8, 145.4] | 66.1 [41.8, 92.8] | −33% | FAIL → FAIL; G-1 INCONCLUSIVE → FAIL |
| `targeted_specific` | P63 | 435.9 [361.1, 514.6] | 313.6 [261.7, 370.7] | −28% | FAIL → FAIL; G-7 ₹49.4 → ₹68.3 |
| `targeted_specific` | P70 | 98.4 [55.8, 145.4] | 66.1 [41.8, 92.8] | −33% | FAIL → FAIL; G-1 INCONCLUSIVE → FAIL |
| `operator_support` | P63 | 681.1 [585.1, 778.0]; trips +74.1 | 733.8 [616.3, 851.6]; trips +75.5 | +8% | FAIL → FAIL |
| `operator_support` | P70 | 174.2 [129.4, 220.2]; trips +5.7 | 195.2 [151.3, 240.8]; trips +4.6 | +12% | FAIL → FAIL |

- **No policy was tuned in development (`02` B4).** The fall in household effects is therefore variation between
  seed sets, not overfitting. The development and holdout intervals overlap in every row.
- **Development flattered the household arms.** Three of them passed G-7 in P63 in development and failed it in the
  holdout. A development-only result would have overstated them. This is why the holdout was registered and run.

## 6. Recommended direction (A9 step 4, ranked on the gate evidence)

| Rank | Option | Gate evidence | Recommendation |
|---|---|---|---|
| 1 | **DT-stress prioritisation for the DISCOM's own capacity actions:** a forecast-only watch list feeding load diversion, phase balancing and augmentation decisions | The parts it needs passed: G-4 (no false benefit), G-8 (the forecast finds the stressed DT), and detection 0.86 / false alarms 0.35 on chronic overload. Trips are concentrated: one DT of four carries 47% of P63's trips and 71% of P70's. In the model, trips follow rating: on the same household load, 116.7 per season at 63 kVA, 14.7 at 70 kVA and none at 100 kVA. That follows from the trip rule; it shows the trips are a capacity problem, not that a product works. It matches MSEDCL's own instruction for an overloaded DT: "divert load or augment transformer" (`04` §2) | **Untested as a product.** Make it the Phase 4 mission (§7), pre-registered against the DISCOM's existing practice |
| 2 | Operator restoration support | G-1 passes strongly (4.27% in P63); G-2 fails because trips rise in every variant | Retest only as "restore after load relief": diversion or cold-load control first. Unpriced (G-7 not evaluable) |
| 3 | Targeted household advice | G-8 passes; G-1 passes in P63 only; G-2, G-5(b), G-7 and G-9 fail | No reliability claim. At most, information that helps a home prepare its critical loads, sent through the DISCOM's own channel |
| 4 | Broad or load-specific advice | As targeted, plus burden without benefit: 4.7 messages per home-month in M70 against 0.53 for targeted, and 4.6 in N100 against 0 | Remove from the product |
| 5 | No action | The baseline | The reference for every comparison |

## 7. Next implementation mission (Phase 4, proposed)

**Mission.** "Phase 4: DT-stress prioritisation and capacity-action decision support, simulated and pre-registered
against the DISCOM's existing practice."

**What to build (new package `src/urjasetu/flex4/`; v1, v2 and v3 stay frozen):**
1. **A synthetic DT population.** About 200 DTs of 63–200 kVA with heterogeneous household loads. Synthetic 15-minute
   DT-meter data, with registered gap and latency rates. Labelled SIMULATED.
2. **Per-circuit protection.** The HRC fuse and the outgoing MCCBs per phase and circuit, from the MSEDCL
   specification (`04` §2). The v2 whole-DT rule becomes a sensitivity.
3. **A ranking engine.** Ranks DTs by expected overload hours and trip risk over a planning horizon of weeks to a
   season. Attaches a candidate action to each DT: phase balancing, diversion to a neighbouring DT, or augmentation.
   Each action has a lead time and a sourced cost range, or is marked "unpriced".
4. **Comparators:**
   - the existing rule: quarterly peak-load measurement, and action if a DT is overloaded (MSEDCL circular,
     27.07.2016);
   - ranking by billed energy;
   - random order;
   - an oracle with perfect foresight, as the upper bound.
5. **A gate-v4 evaluator** and a watch-list view in `/flex`.

**Acceptance criteria (proposed).** They are registered, with these or stricter thresholds, in Phase 4 Part A before
any Phase 4 code exists:

| # | Criterion | Measure and threshold |
|---|---|---|
| AC-1 | Value over existing practice | At an equal budget of K capacity actions per season, CLHI-RG improvement over the existing-rule comparator PASSES (D2-8) against 1% of baseline CLHI-RG |
| AC-2 | Ranking skill | The share of the season's overload trips on the top-K DTs exceeds the existing rule's share, with the 95% CI lower bound of the difference > 0 |
| AC-3 | Data robustness | AC-1 still PASSES with 20% of DT-meter intervals missing and one day of latency |
| AC-4 | Protection robustness | AC-1's effect stays > 0 under per-circuit protection and under the fuse-like variant |
| AC-5 | No false benefit | On a population of adequately rated DTs: no action recommended, and \|effect\| ≤ 0.5 per 1,000 |
| AC-6 | No household burden | Zero household curtailment requests. Scheduled shedding identical in every arm |
| AC-7 | Cost | Information-product cost per avoided household-hour ≤ ₹50 (the MERC anchor, `04` §1). Augmentation capex is reported separately, from a sourced unit cost, or marked unpriced |
| AC-8 | Provenance | New seed ranges (proposed: 961001–961040 development, 969001–969060 holdout), refused for any other purpose; hash-verified manifests (`02` B8); a code fingerprint registered before the holdout |

**Pilot preconditions before any field claim:**
- DT-meter or smart-meter interval data that the DISCOM makes available;
- randomisation across DTs;
- a DISCOM-sanctioned route for any household message (TRAI TCCCPR, or the DISCOM's own outage SMS under MERC
  Regulation 18.3);
- a sponsor;
- a pre-registered M&V plan (`04` §5).

## 8. Retain, modify, remove, defer

| Decision | Item |
|---|---|
| **Retain** | The simulator and its exogenous, identical shedding roster. Pre-registration, holdout-once and code fingerprints. Forecast and targeting (G-8 passed). The energy-bridge accounting (G-5(a)). Consent caps, medical-home exclusion and fairness invariants (G-6). Evidence-class labels (DOCUMENTED, SIMULATED, ASSUMPTION, UNKNOWN). |
| **Modify** | The trip model: per-circuit protection from the MSEDCL specification, with the whole-DT rule as a sensitivity. Restoration times: MERC 2021 bands as sensitivities (`04` §1). The product claim: decision support for the DISCOM, not household reliability. The deck narrative (`06` §3). The run-manifest writer (fixed, `02` B8). |
| **Remove** | Every household-advisory reliability claim. The broad advisory. Any wording that advice "protects the transformer". The hypothetical quota scenario from the judge-facing deck. |
| **Defer** | Household curtailment pilots, until a DISCOM-sanctioned, randomised, metered pilot exists. OEM and inverter integration. WhatsApp and IVR channels. Incentives and payments. Any scaling beyond the modelled feeder. |

## 9. Prioritised backlog

| Priority | Item | Owner (`07` §4) | Depends on |
|---|---|---|---|
| P0 | Send the AI-use clarification request (`07` §3) | WS 9, team lead | Team agreement |
| Done | Push `feature/phase3-viability-rescue` to the private remote: pushed on 2026-12-23 at `4b39b13`, after the holdout, with no merge (`07` §8) | Owner | — |
| P0 | Mentor meeting, using the `07` §1 briefing and §2 questions | WS 1, WS 9 | — |
| P0 | Rebuild the deck to `06` §3, from the published JSON | WS 5, WS 9 | The AI-use answer |
| P0 | Record the demo video to `06` §4 | WS 5 | The AI-use answer |
| P0 | Fill the cost template (`07` §5) and the F16 answer | WS 8 | — |
| P0 | Repository visibility checklist (`07` §6) | WS 6, owner | — |
| P1 | Register Phase 4 Part A: question, comparators, AC-1 to AC-8, seeds | WS 7 | — |
| P1 | Synthetic DT population and DT-meter data generator | WS 2, WS 3 | Part A |
| P1 | Per-circuit protection model from the MSEDCL specification | WS 1, WS 2 | Part A; mentor question 1 |
| P1 | Ranking engine, comparators and gate-v4 evaluator | WS 2, WS 7 | The above |
| P1 | Watch-list view in `/flex` | WS 5 | The ranking engine |
| P2 | Thermal ageing and failure model, only from a sourced standard | WS 1 | Source access |
| P2 | Pilot design with randomisation and M&V, raised only through an approved DISCOM channel | WS 7, WS 9 | OA-11 |
| P2 | Data-protection review of DT-meter data and phone-number handling | WS 6 | — |

## 10. Record

| Run | Commit | Seeds | Summary file |
|---|---|---|---|
| `20261222T204105Z-388fff6c` (development suite) | `519ab22`, clean | 952001–952040 | `docs/phase3/results/flex3_dev_summary.json` |
| `20261222T205521Z-4e43eb59` (limiter decomposition) | `c17b932`, clean | 952001–952040 | `docs/phase3/results/flex3_dev_limiters_summary.json` |
| `20261222T211052Z-28d1597c` (**holdout**) | `b68696a`, clean | 959001–959060 / 959001–959030 | `docs/phase3/results/flex3_holdout_summary.json` |

- **Manifests.** The run manifests list file names but no hashes, because of a writer defect (`02` B8, now fixed).
  The summaries were published with `publish --pre-fix-manifest`. Each records the SHA-256 of every run file, computed
  at publication on 2026-12-22T21:21:33Z, and labelled as such.
- **Regenerating the summaries:**
  `python -m urjasetu.flex3.cli publish <run_dir> --purpose dev|holdout|limiters --pre-fix-manifest`.
- **The runs themselves** stay in `runs/flex3/`, which is git-ignored and not committed.
- **CI.** The repository's `ci` workflow (GitHub Actions, `ubuntu-latest`, Python 3.12) passed all three jobs on the
  pushed commit `90ada62` (run 51253513955, read 2026-12-23):
  - Python: ruff; mypy (92 source files); pytest (1127 passed, 2 skipped, 22 deselected); the scenario suite
    (22 passed); and the real-data pipeline demo on the synthetic fallback.
  - Front ends: lint, types and builds, plus unit tests (30 for the web app, 36 for the operator console).
  - Browser end-to-end and accessibility tests, against a server started on the runner: 29 passed.

  On the reference Mac, pytest gives 1128 passed and 1 skipped. CI prints no skip reasons. Only one skip can fire on
  the Linux runner and not on the Mac: the Stage 5L harmonics test, which runs only on the reference Mac
  (`RUNNING.md`). The six pytest warnings come from the legacy-projection tests. Off the reference Mac these record
  value differences without failing (DEC-12).

  `90ada62` differs from `4b39b13` only in three docs, so this run covers the Phase 3 code as committed. The run on
  `4b39b13` (51253154548) was cancelled by the workflow's concurrency rule when `90ada62` was pushed. The run warned
  that `actions/checkout@v4` and `actions/setup-python@v5` target Node.js 20, which GitHub has deprecated. The commit
  that records this result has its own CI run, which is not recorded here.
