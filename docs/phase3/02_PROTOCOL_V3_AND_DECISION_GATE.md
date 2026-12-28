# 02 — Protocol-v3 and the Phase 3 decision gate (gate-v3)

## Part A — Decision gate, registered before any v3 policy was written or run (2026-12-23)

_Status when Part A was committed:_
- _The Phase B diagnosis of the **frozen v2** engine (`01`) is done. It used seeds 951001–951040 and only v2 arm A._
- _No flex-3.0 policy code exists yet._
- _No Phase 3 development or holdout seed has been run._

_Every threshold below is inherited from protocol-v2 (`docs/prototype/03` Part II B6) or taken from a cited public
document. None was chosen after seeing a v3 result, and none may be changed afterwards. Results remain SIMULATED._

### A1. Question

Can a household advisory aimed only at the DTs forecast to approach their protection limits deliver a practical,
measurable reliability gain on weak DTs? It must do so under a fixed shedding roster, without the household harm,
false benefit or cost that disqualified the broad v2 advisory. If no advisory can, which alternative is strongest?

The causal chain each arm must show is: forecast → targeted DT → household advice → simulated demand response →
change in DT load → change in critical-load interruptions.

### A2. Scenarios (4 DTs × 100 homes; utility shedding exogenous and identical in every arm)

| ID | Definition | Role |
|---|---|---|
| **P63** | v2 V8: 63 kVA DTs, fixed roster | Qualifying: chronic overload (0.97 trips per DT-day, `01` §1) |
| **P70** | V8 with 70 kVA DTs | Qualifying: occasional overload (0.11 trips per DT-day, `01` §6) |
| **M70** | v2 V0 world with DT ratings 70, 100, 100, 100 kVA | Targeting precision: one weak DT among adequate ones |
| **N100** | v2 V0: 100 kVA, fixed roster | No false benefit |
| **N100-DCL** | v2 V2: 100 kVA, MSEDCL Circular 56 G1 clock slots | No false benefit |

No quota or allocation-credit rule exists in flex-3.0. No MSEDCL schedule changes because a household acts.

### A3. Arms

| Arm | What happens |
|---|---|
| `baseline` | No UrjaSetu action |
| `forecast_only` | Alerts computed, nothing sent, nothing done (negative control; must equal baseline exactly) |
| `broad` | v2 arm A rules: system ∪ local trigger, generic curtailment advice |
| `broad_specific` | `broad` triggers with load-specific content: named deferrable loads plus a staggered restart time |
| `targeted` | Local DT trigger only, generic advice, only homes on the alerted DT |
| `targeted_specific` | Local DT trigger only, load-specific content with a staggered restart time |
| `operator_support` | No household message. On an alerted DT-day the DISCOM pre-positions a crew, so a trip on that DT is restored faster (explicit operational ASSUMPTION) |

The behavioural assumptions for reach, delivery, understanding, compliance, fatigue, cut size and persistence stay at
v2 central values in every arm. Load-specific content changes **only** when the deferred energy returns and how much
of it returns. It does not raise anyone's response or cut size.

### A4. Endpoints

- **Primary:** CLHI-RG improvement (baseline − arm) per 1,000 homes per 30 days, on paired seeds. The 95% interval is a
  seed-level percentile bootstrap: 10,000 resamples, bootstrap seed 20261223.
- **Gross benefit and gross harm:** home-blocks in W better or worse than the baseline.
- **Net harmed homes**, and the largest single-home harm.
- **DT load:** change in DT load on alerted DT-days, trips, and over-rating blocks while both arms are energised.
- **Energy bridge:**
  - curtailed = returned + forgone + still pending;
  - returned energy is labelled rebound (generic advice) or deferred, i.e. shifted (load-specific advice);
  - shifting is never reported as curtailment.
- **Burden:** messages per home-month; share of messages reaching homes on the weak DT (M70).
- **Cost:** programme operating cost per avoided CLHI-RG household-hour (formula in A6).

### A5. Gate criteria (an arm must meet every one)

The D2-8 verdict rule is used throughout:
- **PASS:** the mean reaches the threshold and the 95% CI lower bound is > 0.
- **FAIL:** the whole CI is below the threshold, or the mean is ≤ 0.
- **INCONCLUSIVE:** anything else.

| # | Criterion | Rule | Source of the threshold |
|---|---|---|---|
| G-1 | Minimum practical reliability improvement | PASS against 1% of baseline CLHI-RG in a qualifying scenario (P63 or P70) | Protocol-v2 H3 MPE |
| G-2 | Gross household harm | In **every** gate scenario, as means over seeds: trip change ≤ 0; over-rating blocks while both arms are energised ≤ 0; net-harmed homes ≤ 1%; gross harm ≤ 10% of gross benefit (≤ 0.5 per 1,000 if there is no benefit); battery-side harm in ≤ 5% of seeds | Protocol-v2 H7, operationalised as in its evaluator |
| G-3 | 10% compliance robustness | In the same qualifying scenario at compliance 0.10: PASS against 0.5% of baseline CLHI-RG, and G-2 holds | Protocol-v2 H4 logic: half the primary MPE |
| G-4 | No false benefit | In N100 and N100-DCL: \|mean effect\| ≤ 0.5 per 1,000 and gross harm ≤ 0.5 per 1,000. Scheduled shedding identical in every arm and seed. `forecast_only` identical to baseline in every scenario and seed | Protocol-v2 H7 no-benefit bound |
| G-5 | Demand reduction and energy accounting | (a) The bridge closes within 1e-6 kWh in every seed. (b) In the qualifying scenario, window demand reduction **on the alerted DTs and days** PASSES against 2.0% (the smallest reduction a DT meter can verify). It is the v2 measure: household demand inside each arm's own alert windows, baseline minus arm, as % of the baseline | Protocol-v2 H1 MPE and its rationale (day-to-day sd 1.5%) |
| G-6 | Household fairness | In every gate scenario: no income segment's mean effect is below −0.5 per 1,000; no single home's net loss (its CLHI-RG hours, arm minus baseline) exceeds 1.0 h per 30 days in any seed; zero curtailment requests to medical homes; frequency caps never exceeded | Protocol-v2 safety invariants; the 1.0 h bound is the largest v2 single-home harm (`01` §2) |
| G-7 | Realistic operating cost | Programme cost per avoided CLHI-RG household-hour ≤ **₹50** in the qualifying scenario | MERC draft Standards of Performance: compensation for a delayed fuse-off restoration, "Rs 50 per hour or part" (`04` §1). A regulatory anchor, not a value of lost load |
| G-8 | Targeting precision (targeted arms) | In M70, ≥ 90% of the curtailment messages sent go to homes on the 70 kVA DT. In N100, ≤ 0.5 messages per home-month | Design requirement, fixed now |
| G-9 | Trip-model robustness (reported) | In the qualifying scenario, effect > 0 and harm/benefit ≤ 0.10 under both the "slower: 125% for 2 h" and "fuse-like: 140%/160%" protection variants (`01` §5). An arm that meets G-1…G-8 but not G-9 is reported as **PASS conditional on the v2 trip model** | `01` §5 |

**Operator support.**
- The G-3 analogue tests the pessimistic assumption that restoration is only 25% faster (4 → 3 blocks), against the
  central 50% (4 → 2 blocks).
- G-5(b) does not apply.
- G-7 is **not evaluable**: no sourced crew-standby cost exists.
- Operator support can therefore reach at most "conditional on the restoration assumption and unpriced". It cannot be
  selected as a household-advisory mechanism.

### A6. Cost formula (flex-econ-1.1 unit prices, unchanged)

Annual cost of a 400-home group:
- platform: ₹100 per programme home-year, where a programme home is any home messaged in the month;
- messages: (SMS sent × ₹0.20 + IVR calls × ₹1.00) × 4 stressed months.

The annual avoided household-hours are the group's monthly CLHI-RG improvement (unnormalised) × 4. The criterion
is the ratio of the two.

### A7. Seeds

| Purpose | Seeds |
|---|---|
| Diagnosis of frozen v2 (done) | 951001–951040 |
| Development of v3 policies (tuning allowed) | 952001–952040 |
| **Holdout** (run once on the registered commit) | **959001–959060** for P63 and P70; 959001–959030 for M70, N100, N100-DCL, the compliance sweep and the sensitivities |
| Forbidden | Every v1/v2 range, the burned ranges, and 930001–930040 (reserved for the arm F redesign) |

`src/urjasetu/flex3/seeds.py` enforces this.

### A8. What development may and may not change

**May change, on development seeds only:** v3 POLICY parameters.
- Local trigger loading and window loading.
- Restart loading threshold and stagger.
- Message timing.

**May not change:**
- Any gate threshold.
- The behavioural ASSUMPTIONS (v2 central values), except in labelled sensitivities.
- The trip model, except in the G-9 variants.
- The scenarios.
- The seeds.

### A9. Decision procedure

1. Develop the v3 arms on development seeds and record the development verdicts **before** registration.
2. Register protocol-v3 in Part B (frozen code fingerprint, every parameter) and commit it before any holdout seed is run.
3. Run the holdout **once**, whatever the development outcome. A pre-registered negative result is stronger than a
   development-only one.
4. Selected mechanism:
   - If at least one household-advisory arm passes G-1…G-8, select the one with the largest G-1 effect in its
     qualifying scenario.
   - If none passes, make no household-advisory reliability claim, and recommend the strongest alternative product
     direction, ranked on the gate evidence.
5. Never force a failing arm to pass. Never move a threshold.

### A10. How each criterion is computed (addendum, registered 2026-12-23 before any v3 arm was run)

_Written after Part A was committed (`e1f9bfb`) and before any flex-3.0 arm had been run on any seed. It fixes the
computation only; no threshold changes._

| # | Computation |
|---|---|
| All | Statistics are over the seeds of one scenario. "Mean" is the seed mean. A CI is the seed-level percentile bootstrap of A4. Per 1,000 values are per 1,000 homes per 30 days |
| G-1, G-3 | D2-8 on the per-seed `effect_k`, against the stated share of that scenario's mean baseline CLHI-RG |
| G-2 | Seed means: `trip_change` ≤ 0, `over_rating_common_change` ≤ 0 (both computed with each DT's own rating), `households_harmed` / homes ≤ 0.01, and `gross_harm_k` ≤ 0.10 × `benefit_k` (or ≤ 0.5 when the mean benefit is 0). Battery-side harm: the share of seeds with any harm to inverter homes while both arms are off mains ≤ 0.05 |
| G-4 | \|mean `effect_k`\| ≤ 0.5 and mean `gross_harm_k` ≤ 0.5. In every scenario, arm and seed, the scheduled shedding equals the baseline's. `forecast_only` equals the baseline block for block (critical-load flags, DT causes, state of charge, demand, DT load) |
| G-5(a) | In every arm and seed: curtailed − returned − forgone − still pending, \|·\| ≤ 1e-6 kWh |
| G-5(b) | D2-8 on the per-seed window demand reduction (%), against 2.0 |
| G-6 | Seed means of each income segment's effect ≥ −0.5. In every seed, the largest single-home net loss ≤ 1.0 h. Medical curtailment requests: total 0. Caps: no home is sent more than 3 messages in any 7 consecutive days or 8 in any 30, checked on the sent-message record |
| G-7 | Ratio of seed means: mean annual cost ÷ mean annual avoided household-hours (A6). It fails if the mean effect is ≤ 0. Its bootstrap interval is reported, not used |
| G-8 | Pooled over seeds: curtailment messages sent to homes on the lowest-rated DT ÷ all sent, in M70. Seed mean of messages per home per 30 days, in N100 |
| G-9 | Seed means of the effect and of gross harm ÷ gross benefit, under each protection variant |
| Qualifying | An arm qualifies in a scenario (P63 or P70) only if G-1, G-3, G-5(b) and G-7 all hold **in that same scenario**. G-2, G-4, G-6 and, for targeted arms, G-8 must hold as stated. If an arm qualifies in both, both are reported |
| Selection | Among household arms that pass, the largest relative G-1 effect (effect ÷ baseline CLHI-RG) in a scenario where the arm qualifies |

The household-advisory arms are `broad`, `broad_specific`, `targeted` and `targeted_specific`. `forecast_only` is a
control. `operator_support` is evaluated against its own criteria above and cannot be selected.

## Part B — Protocol-v3 registration (2026-12-23, committed before any holdout seed was run)

_Written after development and committed before the holdout. When this part was committed, no holdout seed
(959001–959060) had been run, and `runs/flex3/` held no run tagged `protocol-v3-holdout`. Part A is unchanged,
including every threshold. The one correction (B7) concerns a citation only._

### B1. Registered code

Registered flex-3.0 code fingerprint: `aadfbfd85092ec8a`

- This is `code_fingerprint3()`. It hashes the flex-3.0 modules that decide every holdout number (`__init__`,
  `config`, `planning`, `engine`, `experiment`, `gate`, `seeds`, `suite`) together with the frozen v2 fingerprint
  `b7b2498206a6416b`. The frozen v1 engine is `1a7692718da31eec`.
- Versions: `flex-3.0`, `protocol-v3`, `gate-v3`, `flex-world-1.0`.
- Both development runs in B3 used this fingerprint.
- `make flex3-holdout` refuses to run in three cases: the tree is dirty, the current fingerprint differs from the line
  above, or an earlier holdout run exists.
- `diagnose.py`, `limiters.py` and `cli.py` are outside the fingerprint. They compute nothing that the holdout's gate
  evaluation uses.

### B2. Registered parameters

Every value below is the code's value at the registered fingerprint. None changed during development. Each scenario's
config hash pins every other inherited v2 value (`flex2/config.py` at `b7b2498206a6416b`):

| Scenario | P63 | P70 | M70 | N100 | N100-DCL |
|---|---|---|---|---|---|
| Config hash | `a049d1db82bb1c95` | `7ff477ff916677a5` | `870ee3c06cc5e8c9` | `551a8c925fee0f2b` | `89be55f2df0e3232` |

| Group | Value | Kind |
|---|---|---|
| Targeted trigger and window (`Phase3Policy`) | Alert a DT-day if forecast loading exceeds 1.20 × rating after 17:00. The window spans the blocks above 1.00 × | POLICY |
| Restart guidance (`Phase3Policy`) | Advised restart: the first block at or after the window end with forecast loading below 0.95 × (midnight if none), plus a random stagger of 0–3 blocks (`restart_stagger_blocks` = 4) | POLICY |
| Load-specific response (`Phase3Assumptions`) | 60% of the cut energy returns (generic advice: 30%). 70% of acting homes wait for their advised restart | ASSUMPTION |
| Operator support (`Phase3Assumptions`) | On an alerted DT-day, from the send block onwards, a trip is restored in 2 blocks instead of 4 | ASSUMPTION |
| Reach | SMS 0.55 / 0.70 / 0.80; IVR only 0.20 / 0.12 / 0.08 (LOW / MIDDLE / HIGHER); the rest have no channel | ASSUMPTION |
| Delivery and understanding | SMS delivered 0.95, understood 0.70; IVR answered 0.70, understood 0.85. ×0.5 for voice-preferring homes sent an SMS (0.25 / 0.10 / 0.05 of homes) and for a language mismatch (0.05 of homes) | ASSUMPTION |
| Response | Compliance 0.30 × 0.92 per message received in the previous 7 days (propensity correlation 0.5). Cut uniform on 5–35% of curtailable load. Held for the whole window with p = 0.70, otherwise for its first half. Delay 0 / 1 / 2 blocks with p = 0.5 / 0.3 / 0.2. Generic rebound: 30% of the cut, over 8 blocks. 15% of inverter homes already run only essentials on battery | ASSUMPTION |
| Opt-out | 0.01 + 0.01 per message received in the previous 7 days | ASSUMPTION |
| Caps and timing | At most 3 messages per 7 days and 8 per 30 days. Sent at block 40 (10:00) | POLICY, kept as a consent constraint |
| Broad triggers (v2 arm A) | System trigger 3.8 × the curtailment trigger; window ratio 1.0; earliest start 17:00, 1-block lead, at most 20 blocks; local trigger 1.20 ×, window 1.00 × | POLICY |
| Forecast | Day-ahead DT-load log-error sd 0.08; the forecast omits battery charging | ASSUMPTION |
| Protection and restoration | Trip at > 1.50 × rating at once, or > 1.25 × for 4 consecutive blocks. Restored after 4 blocks. Cold-load factor 1.15 for 4 blocks | ASSUMPTION (`01` §5) |
| Feeder | 4 DTs × 100 homes; power factor 0.9; non-residential load 4 kW per DT; random faults 0.1 per DT-day, mean 4 blocks | Scenario |
| Sweep and variants | Compliance 0.05, 0.10, 0.20, 0.30, 0.50, 0.70, 1.00. G-9: "slower" (8 blocks) and "fuse-like" (1.40 sustained, 1.60 instant). Sensitivities: return share 0.3 / 1.0, restart follow 0.4 / 1.0, operator restoration 3 blocks, restoration 2 h, no cold load | As Part A |
| Statistics | Seed-level percentile bootstrap, 10,000 resamples, seed 20261223; D2-8 verdicts | As Part A |
| Thresholds | Exactly §A5, as `THRESHOLDS3` in `gate.py` (a test checks they match) | As Part A |

### B3. Development record (development seeds 952001–952040 only)

Every development run is listed. The two full runs came from clean commits and are kept in `runs/flex3/`, which is
not committed, with manifests that verify:

| Run | Commit | Content |
|---|---|---|
| `20261222T204105Z-388fff6c` | `519ab22` | The protocol-v3 suite (`make flex3-dev`): the five gate scenarios, the compliance sweep, the G-9 variants, the pessimistic operator restoration and the sensitivities |
| `20261222T205521Z-4e43eb59` | `c17b932` | The limiter decomposition (`make flex3-limiters`, B4) |

Earlier checks, not committed: equivalence and smoke checks on seeds 952001–952002 while the engine was written; and
two scratch versions of the decomposition on 952001–952010. The 40-seed run above supersedes those scratch versions.

**Development verdicts (gate-v3 evaluator, run `…388fff6c`).** Effects are per 1,000 homes per 30 days.

| Arm | Scenario | G-1 effect [95% CI] | Relative | G-3 at 10% compliance | G-5(b) window reduction | G-7 ₹ per avoided h | G-2 harm ÷ benefit |
|---|---|---|---|---|---|---|---|
| `broad` | P63 | 446.9 [366.7, 529.8] PASS | 2.62% | 139.7 PASS; G-2 fails | 0.49% FAIL | 48.5 | 0.136 FAIL |
| `broad` | P70 | 123.1 [76.6, 174.5] PASS | 1.20% | 61.1 PASS | 0.79% FAIL | 175.4 FAIL | 0.131 FAIL |
| `broad_specific` | P63 | 459.9 [380.8, 540.8] PASS | 2.69% | 145.7 PASS; G-2 fails | 0.50% FAIL | 47.2 | 0.128 FAIL |
| `broad_specific` | P70 | 129.7 [83.9, 179.9] PASS | 1.26% | 65.6 PASS | 0.81% FAIL | 166.4 FAIL | 0.125 FAIL |
| `targeted` | P63 | 422.9 [347.4, 503.6] PASS | 2.48% | 124.1 PASS; G-2 fails | 0.54% FAIL | 50.9 FAIL | 0.111 FAIL |
| `targeted` | P70 | 98.4 [55.8, 145.4] INCONCLUSIVE | 0.96% | 47.8 INCONCLUSIVE | 0.97% FAIL | 202.3 FAIL | 0.151 FAIL |
| `targeted_specific` | P63 | 435.9 [361.1, 514.6] PASS | 2.55% | 130.1 PASS; G-2 fails | 0.55% FAIL | 49.4 | 0.104 FAIL |
| `targeted_specific` | P70 | 98.4 [55.8, 145.4] INCONCLUSIVE | 0.96% | 47.8 INCONCLUSIVE | 0.98% FAIL | 202.3 FAIL | 0.151 FAIL |

- **Every household arm FAILS.** None qualifies in either scenario: G-5(b) fails everywhere, and G-2 fails on harm
  against benefit in both P63 and P70.
- **The common criteria hold.**
  - G-4: both no-benefit scenarios show zero effect and zero harm. The shedding schedules are identical, and
    `forecast_only` equals the baseline.
  - G-5(a): every bridge closes.
  - G-6: fairness and caps hold.
  - G-8, targeted arms: 100% of M70 messages reached the 70 kVA DT, and 0 messages per home-month went out in N100.
- **Operator support FAILS.**
  - G-1 PASSES: 681.1 [585.1, 778.0] in P63 and 174.2 [129.4, 220.2] in P70.
  - G-2 fails because trips rise. Per seed-month, they rise by 74.05 in P63 (baseline 118.2) and by 5.72 in P70
    (baseline 15.0): restoring sooner re-energises a DT that is still overloaded.
  - The pessimistic restoration (3 blocks) also adds trips: 26.1 in P63 and 2.02 in P70.
- **Compliance sweep.** G-1 and G-2 hold together only at compliance 0.50 or above, in every household arm and both
  scenarios. The G-5(b) mean stays below 2% at every level in P63; the largest is 1.79%, at full compliance. In P70
  it reaches 2% only at compliance 0.70 or above for the targeted arms (2.24–3.25%), and only at 1.00 for the broad
  arms (2.61–2.66%).
- **G-9 (reported).** Under the fuse-like protection variant, baseline trips fall from 118.2 to 16.2 per seed-month in
  P63, and from 15.0 to 0.85 in P70. The household effects fall by 69–72% in P63 and by 86–90% in P70.

### B4. Why the registered POLICY is unchanged

A8 allows development to tune the POLICY. The decomposition's policy rows tested the targeted trigger at 1.10 and 1.30,
the window at 0.90 and 1.10, and restart 0.85 with a stagger of 8:
- **No policy row lifts the window demand reduction above 0.85% in P63 or 1.47% in P70.** Both maxima come from the
  1.30 trigger, which also cuts the P70 relative effect to 0.54%, below G-1's 1%. No policy value can therefore pass
  G-5(b) at the registered compliance.
- **The restart rows change no trip and no CLHI-RG.** The advised restart only moves returned load among blocks that
  are already below the trip settings.
- **The holdout therefore runs the POLICY registered before development** (B2). Tuning could not change a verdict; it
  would only add researcher degrees of freedom.

The other rows change a consent constraint or an unmeasured ASSUMPTION. They are reported and never used to choose a
policy. Window demand reduction in P63 / P70, for the four household arms:

| Row | P63 | P70 |
|---|---|---|
| Caps relaxed to 7 per week and 30 per month | 0.82–0.88% | 1.12–1.26% |
| No fatigue, no opt-out | 0.59–0.65% | 0.93–1.12% |
| Every acting home cuts 35% | 0.86–0.96% | 1.38–1.73% |
| Full persistence, no delay | 0.64–0.70% | 1.03–1.26% |
| **All of these at once** | **3.71–3.74%** | **3.89–3.92%** |

No single lever reaches 2%. Only the combination of every most-favourable response assumption does, with harm ÷ benefit
between 0.048 and 0.070. The household verdict therefore turns on behaviour that nobody has measured, not on a design
choice the protocol allows.

### B5. Holdout procedure

1. From the clean commit that contains this Part B, run `make flex3-holdout`
   (`python -m urjasetu.flex3.cli holdout --confirm-holdout`). Seeds:
   - 959001–959060 for P63 and P70 in the gate group;
   - 959001–959030 for M70, N100 and N100-DCL, the compliance sweep, the G-9 variants, the pessimistic operator run and
     the sensitivities.
2. The command refuses a dirty tree, a fingerprint other than B1, or an existing holdout run.
3. It runs once. A run that has written its outputs is final, and its result is reported in `03` beside the
   development result. Only a run that stops before writing any output may be repeated, unchanged.
4. Publication: `python -m urjasetu.flex3.cli publish <run_dir> --purpose holdout >
   docs/phase3/results/flex3_holdout_summary.json`. It works only from a verified manifest written from a clean tree.

### B6. Expectations stated before the holdout (not criteria)

Development predicts the following:
- every household arm fails G-5(b) and G-2 in P63 and P70;
- operator support fails G-2 because trips rise;
- the A9 step-4 outcome is "no household-advisory reliability claim".

These expectations change no criterion. If the holdout differs, both results are reported.

### B7. Erratum, 2026-12-23: the source of the G-7 threshold (citation only; the threshold is unchanged)

- **What Part A said.** §A5 G-7 cites the "MERC draft Standards of Performance" (`04` §1). That document is a draft of
  the MERC SoP Regulations, 2010, hosted on the MERC website. It is not the rule in force.
- **The rule in force.** The MERC (Electricity Supply Code and Standards of Performance of Distribution Licensees
  including Power Quality) Regulations, 2021, notified 24.02.2021. The text checked is the copy MSEDCL attaches to
  Commercial Circular No. 336 (16.03.2022).
- **What it says.** Its Annexure II sets the standard for restoring a fuse-off call at 3 h urban and 18 h rural, with
  compensation of "Rs 50 per hour or part thereof of delay" for an LT consumer.
- **Consequence.** The ₹50 anchor is identical, so G-7 is unchanged. The comment in `gate.py` still says "draft". It is
  left as it is so that the registered fingerprint does not change.
- **Where corrected.** `01` §5 and `04` §1 are corrected to cite the 2021 regulation.

### B8. Erratum, 2026-12-23, after the holdout: run manifests recorded file names but no hashes

- **What happened.** `write_outputs` in `src/urjasetu/flex3/cli.py` passed `"files": [names]` to
  `SafeDir.write_manifest`. That key replaced the per-file size and SHA-256 record that SafeDir writes under the same
  name. Every flex3 run therefore has a manifest that is complete and records its commit, but holds no hashes:
  the two diagnostic runs, the development run, the limiter decomposition and the holdout.
- **How it was found.** `verify_manifest` rejects such a manifest ("manifest lists no files"), so the `publish` step in
  B5 step 4 refused the holdout run.
- **What B3 got wrong.** B3 says the two development runs have "manifests that verify". They do not.
- **What it does not affect.**
  - The results: `cli.py` is outside the registered fingerprint (B1).
  - The holdout itself: it ran from the clean registered commit `b68696a`, fingerprint `aadfbfd85092ec8a`, and was
    not rerun.
- **The fix.** `write_outputs` no longer passes that key, so new runs hash-verify. A test now checks this.
- **How the existing runs were published.** `publish --pre-fix-manifest` accepts a names-only manifest only when asked
  and only if every check below holds. It then computes each file's SHA-256 and records them in the published summary,
  labelled as computed at publication.
  - The manifest is complete and lists every required file.
  - `gate_evaluation.json` and `headline.json` agree exactly with `suite.json`.
  - A holdout summary also needs a clean tree.
- **Evidence on the holdout files.**
  - The files were written at 2026-12-22T21:10:52Z. Their modification times equal the manifest's creation time.
  - They were published at 21:21:33Z.
  - SHA-256 at publication:
    - `suite.json`: `09797f51066c99825c9e9d99df7b9d396c37e9544379ad5018750d092b36f1f9`;
    - `gate_evaluation.json`: `d89809ea89e9ff46c4f6abe706457ff48dd9642ce67dcc9771ebefeb466a2412`;
    - `headline.json`: `574d58c8363180191680f6dd3e9183d00f97e02f2ad8c33a7349ca657af6f34e`.
- **What a reader can rely on.** The committed summaries match the run files as they were at publication. Hashes
  computed then cannot prove that nothing changed in the 11 minutes between writing and publication. Every command run
  in that interval only read `runs/flex3/`; none wrote to it.
