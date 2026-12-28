# 11 — Red team and limitations (Phase 5)

_The mission's twenty red-team questions (§23), answered as bluntly as the evidence allows. Then the limitations,
the claims narrowed or rejected, and the coverage of the mission's test list (§22). Evidence classes: SYNTHETIC
(Track S), REAL PUBLIC DATA (none yet: Track P has not run), ASSUMED, PROPOSED, UNVERIFIED. Figures are from `07`
unless stated._

## 1. The twenty questions

**1. What precise problem does UrjaSetu solve for one utility user?**
- **The intended problem.** An O&M subdivision engineer has a fixed number of preventive LT inspections each week.
  The engineer must choose which supply points to inspect among those with no recent evening interruption, where
  event history gives no clue. UrjaSetu proposes a ranked list with its evidence, and abstains when history is as
  good.
- **Status.** The user and the decision are ASSUMED (`02` §1). No engineer has confirmed that the decision exists in
  this form.

**2. What does it do that event history and simple peak-load methods cannot?**
- **The intended difference.** It uses consumer-end supply-quality signals (undervoltage share, evening voltage sag,
  brief interruptions) to flag a location before its first evening interruption.
- **What was shown.** On synthetic known truth with a planted precursor, the gain over event history was +4.8 per
  100 inspections, below the registered 5. Against the best history-only model it was +4.1. On real data: unknown.
- **Peak-load methods** do not apply here: ESMI measures voltage, not load. Phase 4 tested load-based methods.
- **"Cannot"** is therefore unproven.

**3. Does the dataset contain the labels required to test that claim?**
- **For the registered claim, yes.** ESMI's minute voltage gives evening interruptions (no supply at 130 V or below)
  at the monitored premises (`03` §3.1).
- **For DT, feeder, cause or prevention claims, no.** ESMI has no DT link, no cause and no record of any action.
  Those claims are not made.

**4. Is the data representative of the target geography and assets?**
- **No.** ESMI is a volunteer sample: Prayas reports over 400 locations in 20 states, about 70 of them in
  Maharashtra (UNVERIFIED against the files). It covers 2014–2019, before Maharashtra's recent solar growth.
- **The synthetic worlds represent nothing real.** A Track P pass would support a claim only "at the monitored
  locations, 2018–2019" (`05` A1).

**5. Was each feature available at prediction time?**
- **In Track S, yes, by construction and by a narrow test.**
  - A per-day visibility mask (d + 1 + L ≤ as_of, L = 1) applies, with the latest usable day D = as_of − 2.
  - Models train only on weeks whose labels lie before every evaluation week.
  - The deterministic future-perturbation test changes everything after D and checks that no decision input
    moves (`04` §7). It covers one type-I world, one week and the daily table only.
- **In Track P, not yet.** The red team found that the frozen minute-level processing classifies a no-supply run
  by its full length and credits it to the day it starts. So day D's all-hours sustained and brief counts, and its
  quality flags, can use minutes of D + 1, which are not available at as_of. Evening counts are not affected. The fix
  is now registered (`05` Part C, erratum E3, 2026-12-24): a new Track P engine, di-5.0.1, with its own fingerprint
  and minute-level tests, before any ESMI file was opened (`07` §13, P5-16). It has run only on SYNTHETIC files.
- **S-5 fails as registered**, and it matches the no-label null declared before the holdout, so the FAIL is not
  evidence of leakage. But neither number can show that no input leaks: both run the same procedure (`07` §10).
- **Residual risk:** a real feed may arrive later than one day. Latency 3 is a registered Track P sensitivity. In
  Track S development it did not remove the edge in I worlds (`05` B7).

**6. Does the model beat event history on future holdout?**
- **Not by the registered margin.** On synthetic known truth with a precursor: +4.8 [3.7, 5.9] per 100 against
  τ = 5, so INCONCLUSIVE.
- **On real data: not run.** The answer is "not shown".

**7. Does it warn materially earlier, not just score slightly better?**
- **No.** For every method, random included, the mean of the per-world median lead times, from the Monday list to
  the first evening interruption, is 77–94 hours. Lead time is set by the weekly cadence (`07` §5.4).
- **Earliness is no better.** M's finds had been on its list for fewer earlier weeks than event history's finds in
  three of four world types (`07` §5.4).

**8. Are false alerts within realistic crew capacity?**
- **The list size is fixed**, so false alerts can never exceed the budget: about 6 inspections a week from about
  115 eligible premises in the synthetic worlds.
- **66–72% of inspections** would find no evening interruption the next week, for M, the deployed policy and event
  history alike (random: 84–85%). UrjaSetu's false alerts are 9.7 per 100 population location-weeks, against 10.4
  for event history (I worlds; `07` §5.3).
- **Whether 5% of eligible premises a week is a realistic budget is unknown.** It is the first mentor question
  (`12` §7).

**9. How many serious events are missed?**
- **Most of them.** In I worlds, UrjaSetu's list found 165 of the 354 severe weeks among the premises eligible for
  the new list (event history found 126). So it missed 189.
- **Of the 3,852 next-week evening interruptions among those premises**, it missed 2,520 (event history missed
  2,707).
- **A list like this can only be one input to O&M.** It is never a reliability guarantee.

**10. Is the benefit caused by leakage, pseudo-labels, imputation or synthetic assumptions?**
- **Leakage:** not found by the narrow future-perturbation test. S-5 and its no-label null cannot detect it, and
  Track P's minute path has a known point-in-time defect to fix first (question 5; `07` §10, §13).
- **Pseudo-labels:** none. Labels are the world's interruptions or, in Track P, interruptions derived from ESMI
  voltage.
- **Imputation:** median fill uses training medians only. Coverage and staleness are never model inputs (`06`).
- **Synthetic assumptions: yes, entirely.**
  - The edge over the history-only model follows the planted precursor: +0.041 in I, +0.045 in G, +0.010 in IW
    (weak precursor) and +0.002 in N (none). M's +0.020 over H\* in N comes from how the rule picks H\* (`07` §6).
  - Its size follows the ASSUMED precursor strength (`05` A13).
  - Until Track P runs, the edge is a property of the assumptions, not of any network.

**11. Does renewable-gap context add value over all-hours?**
- **No.** In gap-driven worlds the gap inputs changed precision by +0.0003 [−0.0064, +0.0072], against a registered
  0.03 (S-3a FAIL).
- **Evening against all-hours.** The evening-minus-all-hours difference is positive in I and G worlds only because
  of how the worlds were built (`07` §7).
- **On real data** the gap proxy needs the IEX file, which is optional and not yet saved.

**12. Does better forecasting change the decision or outcome?**
- **The decision, yes.** Phase 5 forecasts no demand. A different ranking changes which of about six premises are
  inspected.
- **The outcome: unknown.** It depends on whether an inspection finds and fixes a cause before the interruption
  (p_fix, `09` §4). Nothing measures that.

**13. Is a feasible action available after an alert?**
- **A preventive LT inspection is a routine O&M activity** (ASSUMED feasible): DT loading, LT fuses and joints,
  and voltage at the DT and the premises. It is the only action ever suggested.
- **But it can be wasted.** If the coming interruption is rationing or an upstream fault, the inspection finds
  nothing (`08` §1 items 18 and 19).
- **Mapping is a precondition.** A real deployment needs consumer-to-DT mapping before an inspection can be
  directed.

**14. Has any claimed reliability effect been measured causally or merely hypothesised?**
- **Neither.** No reliability effect is claimed, measured or quantified.
- A causal measurement needs the randomised inspection stage (`09` §7).

**15. Are costs and payer credible?**
- **Credible only in that nothing is invented.** No rupee figure is given and the payer is unknown (`09`).
- There is no business case yet.

**16. Does the product still fit Challenge 03 rather than generic asset management?**
- **Partly, and weakly.**
  - Challenge 03 asks for a measurable reliability gain in intermittency windows. Phase 5 targets evening
    (18:00–21:59) interruptions, but the gap input added nothing, and the list is closer to O&M analytics than to
    local flexibility.
- **The strongest remaining fit** is an evening-reliability evidence workbench: it separates gap-driven curtailment
  and under-frequency trips from equipment faults, and keeps event history honest (`07` §14). That is PROPOSED and
  untested.
- A judge could fairly call the current product generic asset management.

**17. What would an MSEDCL engineer reject?** From public sources (`08` §1), not from any engineer:
- "We already replace DTs by age and repeat failures" (Nirantar Vij Yojana).
- "Our problem is restoration and crew logistics": in one quarter 677 of the 876 resolved DT or switchgear failure
  complaints (77%) were resolved late.
- "Most evening interruptions are load-shedding orders, not faults."
- "We do not have consumer-end voltage at scale, and our consumer-to-DT mapping has errors."
- "An extra weekly inspection list on top of complaint work is not realistic."

**18. What would a Schneider distribution-systems expert challenge?**
- ADMS and OMS already locate outages from calls and last-gasp messages, and automatic fault isolation handles MV
  faults.
- Any tool must integrate with ADMS, MDMS and GIS and pass cyber-security review.
- The evening gap is a supply-adequacy issue for the SLDC and power purchase.
- Sensor-based transformer monitoring exists.
- Show the result on real smart-meter data, not synthetic worlds.

**19. What would a judge consider superficial or unsupported?**
- **Results on synthetic worlds the team designed.** The precursor exists because it was planted.
- **No real-data run**, no user interview and no cost figure.
- **A gap link that failed its test.**
- **A list where 66–72% of inspections find nothing.**
- **A large volume of process documentation**, relative to a product that has not shown value.

**20. What result would force us to abandon this direction?** Declared before the data (`05` A15, `02` §6,
`09` §7):
- **Track P P-1 FAIL:** stop predictive development of this method. How every Track P result is read after the
  Track S "Not shown" is now registered (`05` Part C, A15b; P5-17).
- **Track D**, where the utility's own history model is as good: stop.
- **Engineers say** weekly targeted inspection is not a real decision: re-examine.
- **A randomised stage** with no effect: stop.
- **Already:** gap-aware *targeting* is abandoned on the strength of S-3a. Gap context survives only as a PROPOSED
  attribution aid.

## 2. Limitations

| Area | Limitation | Consequence |
|---|---|---|
| Evidence | Every result is SYNTHETIC. Every world parameter is ASSUMED, including the precursor's strength | No accuracy, field or reliability claim. The edge reflects the assumptions |
| Real data | Track P has not run: there is no download yet. The minute path's point-in-time fix and the reading of a Track P result are registered (`05` Part C; P5-16, P5-17) | The real-data answer is unknown |
| ESMI | Volunteer premises; 2014–2019; voltage at a socket; no cause, DT or feeder link | Even a pass supports only the monitored locations in that period |
| Label | An interruption is not a defect. Rationing and upstream faults cannot be separated | "Finds per 100 inspections" is an upper bound on decision value (`07` §5.5) |
| Comparator | H\* is rule-chosen and slightly weaker than the history-only model. The utility's actual practice (age plus repeat failures) is not modelled | The comparator overstates M's edge by about 0.007 (I worlds), and real practice is untested |
| Budget | K = 5% of eligible premises a week is ASSUMED | The edge is larger at 2.5% and smaller at 10% (`07` §9) |
| Cadence | A weekly list issued Monday 00:00 | Lead time is structural; no hour-scale warning is possible |
| Calibration | Brier skill about 0.07 | Fine for ranking a short list; not for statements about one premises |
| Fairness | The edge is smaller at rural premises in every world type | An equity check is a precondition for any trial |
| Abstention | Deferral is noisy: the policy still used M in 55% of null-world weeks | Safe here (S-2b), but not a guarantee on real data |
| S-5 design | The registered control fits M on permuted labels and compares it with the new list's prevalence. The same procedure with no label information scores about 0.028 above it, close to the 0.03 bound. E2's no-label null runs that same procedure, so statistic minus null is centred on 0 whether or not an input leaks | S-5 was mis-specified, and E2 cannot detect leakage either. Future protocols need a positive control (plant a known leak in a development world and show the check catches it) and minute-level point-in-time tests on the real data path |
| Model | One registered model class (L2 logistic) and no tuning | A different model might do better or worse. That was deliberately not explored after the freeze |
| Users | No interview, survey or utility contact | The workflow (`08` §2) is PROPOSED |
| Security | The local server has no login | Never deploy it; a utility deployment needs the controls in `08` §4 V5 |
| Scope | No DT-level, feeder-level, statewide, emissions or cost claim | By design |

## 3. Claims narrowed or rejected

| Claim | Decision | Why |
|---|---|---|
| "Earlier warning than event history" | **Rejected** | Lead time is the same for every method, and earliness is not better (`07` §5.4) |
| "Beats event history" | **Not shown** | S-1 INCONCLUSIVE (synthetic); Track P not run |
| "Renewable-gap-aware targeting" | **Rejected** | S-3a FAIL. The gap says when, not which (`07` §7) |
| "Gap context for attributing interruptions" | **Narrowed to PROPOSED** | Untested. It needs SLDC event logs |
| "Calibrated risk" | **Kept, narrowed** | S-4 PASS on synthetic data; the skill is modest |
| "Safe to deploy alongside history" | **Kept, narrowed** | S-2b PASS on synthetic null worlds only |
| "Reduces interruptions" or "improves reliability" | **Never claimed** | No action and no measurement |
| "Works at DT level" | **Never claimed** | No DT labels anywhere (`03` §6) |
| "No leakage" | **Narrowed** | Not found by the narrow perturbation test. S-5 and E2 cannot detect leakage, and Track P's minute path has a known defect to fix first (`07` §10, §13) |
| "Exclusion and abstention work exactly" (S-6) | **Narrowed** | S-6 checks code invariants that hold by construction. It does not test whether an abstention was right (`07` §3, §8) |

## 4. Coverage of the mission's test list (§22)

Tests are in `tests/test_di.py` and `tests/test_di_api.py` (54 tests), plus the web unit tests in
`web/src/earlywarning/EarlyWarningView.test.tsx` and the E2E specs `web/e2e/earlywarning.spec.ts` and
`web/e2e/a11y.spec.ts`. Exact counts and exit statuses are in `RUNNING.md`.

| §22 item | Covered by | Note |
|---|---|---|
| Point-in-time `as_of` correctness | `test_available_time_and_latency`, `test_future_perturbation_leaves_decision_inputs_unchanged`, `test_sets_budget_and_list_size` | |
| Event time against available and ingested time | `test_available_time_and_latency` | `ingested_at` is recorded in each run manifest (`04` §3) |
| Future leakage | `test_future_perturbation_leaves_decision_inputs_unchanged`; the S-5 control with its no-label null (`test_s5_no_label_null_is_descriptive_and_deterministic`) | |
| Timestamp, time zone, units | `test_evening_assignment_and_midnight`, `test_esmi_date_formats_tabs_and_window`, `test_no_supply_threshold_and_zero_volt_sensitivity` | ESMI is local time (IST); `as_of` is Monday 00:00 IST; volts throughout |
| Duplicate and conflicting events | `test_merge_across_files` (a duplicate day is kept once; a conflicting day becomes unknown), `test_esmi_quality_flags` | |
| Outage-censored demand | Not applicable: no demand is modelled. The analogue, voltage measured during an outage, is handled: the evening mean needs at least 60 supplied minutes (`test_ev_mean_needs_sixty_supplied_minutes`) | |
| CT/PT ratio and range | Not applicable: ESMI is a plug-in socket monitor with no CT or PT. Voltage range and flat-line checks apply (`test_minute_classes_runs_and_daily_fields`, `test_flatline_rule`, `test_esmi_quality_flags`) | |
| Missing and delayed records | `test_unknown_minute_ends_an_interruption`, `test_labels_symmetric_known_rule`, `test_available_time_and_latency`; the latency-3 and 25%-loss variants (`test_diagnostics_variants_and_dev_only_guard`) | |
| Deterministic feature creation | `test_evaluation_is_deterministic`, `test_s5_no_label_null_is_descriptive_and_deterministic` | |
| Chronological and asset-group split integrity | `test_split_integrity`, `test_group_b_rule`, `test_seed_registry` | |
| Prevalence, PR-AUC, P@K, recall, lead time, false alerts | `test_pooled_metric_definitions`, `test_three_way_and_non_inferiority_rules` | |
| Event-history baseline reproduction | `test_rule_ties_blanks_and_event_history_reproduction` | |
| Calibration and uncertainty | `test_lr_fixed_settings_and_robustness`, `test_evaluation_integrity_policy_and_choices`; S-4 | |
| Abstention | `test_evaluation_integrity_policy_and_choices`, `test_roster_pattern_code`, `test_sets_budget_and_list_size` | |
| Data-quality confidence | `test_esmi_quality_flags`, `test_report_has_every_workbench_element` | |
| No-event and no-skill controls | `test_no_skill_control_near_prevalence`; the N worlds (S-2a, S-2b) | |
| Synthetic known-truth recovery | `test_world_types_are_known_truth`, `test_esmi_reader_recovers_injected_truth`; S-1 | |
| Ablation and incremental value | Every run evaluates R, Hrec, H84, Hall28, H-LR, H\*, Vrule, V-LR, HS-LR, M, MG, M-all and Oracle; `test_evaluation_integrity_policy_and_choices` | Results in `06` §6 and `07` §4, §6 |
| Manifest SHA-256 completeness | `test_demo_report_writes_a_verified_manifest_with_section_14`, `test_publish_refuses_a_tampered_run`, `test_holdout_refuses_when_published_or_unregistered` | |
| Ledger append-only semantics | `test_ledger_is_chained_append_only_and_tamper_evident` | |
| API, UI and report consistency, and accessibility | `test_report_agrees_with_the_experiment`, `test_report_has_every_workbench_element`, `test_meta_is_labelled_and_lists_no_live_integration`, the five web unit tests (one checks that erratum E2's reading of S-5 never turns the FAIL into a PASS), the two `/earlywarning` E2E tests, and the axe scan of `/earlywarning` in `a11y.spec.ts` | |
| The frozen code | `test_engine_matches_the_registered_fingerprint`, `test_fingerprint_covers_engine_and_shared_modules` | |

## 5. Independent red team (Gate 11)

A separate reviewer agent, briefed to attack the work rather than defend it and given read-only access, reviewed the
branch at `0a67826` and the then-uncommitted edits to `11` and `12` on 2026-12-24. It ran no tests and changed no
repository file. It reported 25 findings: 4 BLOCKER, 12 MAJOR and 9 MINOR. Each one was checked against the code,
the run directory and the documents before anything was changed. All 25 held; a few needed a narrower fix than the
one proposed.

### 5.1 Findings and dispositions

| # | Severity | Finding | Checked against | Disposition |
|---|---|---|---|---|
| 1 | BLOCKER | `07` described the outcome as an evening interruption "of 5 minutes or more" | `05` A3 and `config.py`: the outcome is a sustained run (16 minutes or more) with at least one minute in 18:00–21:59 | Fixed in `07` |
| 2 | BLOCKER | `07` §14 said event-history methods beat every method without history in all world types | `07` §4: in I and G, V-LR beats H84 and Hrec, and Vrule beats Hrec | Fixed: "the better history methods (H-LR, Hall28, H\*)" |
| 3 | BLOCKER | `02` quoted a Phase 4 figure with no engine, protocol, seeds, unit or evidence class | `docs/phase4/06` §11 | Fixed: flex-4.0, protocol-v4 holdout, seeds 969001–969060, SYNTHETIC, the original unit |
| 4 | BLOCKER | "No paid service … everything ran locally" (`09`, `10` F16, `12` §9) did not mention the hosted AI coding assistant that wrote the work | `12` §4 drafts the AI-use question; the repository cannot show whether the assistant's account is paid | Fixed: the code and runs bought nothing; the assistant is named; the owner states any spend (P5-11, P5-03) |
| 5 | MAJOR | S-5 and erratum E2 were presented as evidence against leakage (`07`, `10`, `11`, `12`, README) | `evaluate.py`: the statistic and the null run the same procedure with different random streams, so their difference is centred on 0 whether or not an input leaks. The only direct check is a narrow unit test | Fixed in every document and in the workbench's S-5 note. A positive control is recommended for any future protocol (`07` §10) |
| 6 | MAJOR | `07` said a Track P result can be read under `05` A15 | `05` A15 covers only "Track S verdict holds" and "S-2 fails". The verdict is "Not shown" and S-2 passed | Fixed in `07` §13. Owner action **P5-17**: register the reading before any Track P run. The workbench's Track P status now names P5-16 and P5-17. **Registered 2026-12-24: `05` Part C, A15b** |
| 7 | MAJOR | "In null worlds about 0", "nowhere else (N)", "where none exists, it claimed nothing" | S-2a (M − H\*) is +0.020 [0.007, 0.035], from how the rule picks H\*; only M − H-LR is about 0 (+0.002) | Fixed in `09`, `11` and `12` |
| 8 | MAJOR | `07` said exclusion and abstention "work exactly" (S-6) | `evaluate.py` and `methods.py`: every S-6 counter is zero by construction. Separately, `gate.py`'s rule text says "exact: both 0" but checks three counters | Fixed in `07`: S-6 is a code-invariant check. The rule text is in frozen code, so it stays and is noted in `07` §3 |
| 9 | MAJOR | The within-week permutation figures in `07` §10 used a different reference from the run's own field | The run records 0.044, 0.033, 0.010 and 0.050 above the new-list prevalence | Fixed in `07` §10 |
| 10 | MAJOR | HS-LR was labelled "history and static attributes" | `methods.py`: event history plus last year's season | Fixed in `06` and `07` |
| 11 | MAJOR | "Problems" and "confirmed findings" for what are next-week evening interruptions | `07` §5.5: a find is an interruption; the synthetic world draws no defect | Fixed in the documents, README and the workbench. The registered protocol `05` keeps its own words ("confirmed findings"), read as `07` §5.5 defines a find |
| 12 | MAJOR | "Early-warning" naming, when the answer to "earlier?" is no | `07` §1; `10`'s own claims checklist | Fixed: "inspection-priority list" in the documents, RUNNING, the workbench title, the API title and the screenshot index. `/earlywarning` remains only as a route name. The docstring of `src/urjasetu/di/__init__.py` keeps the old wording, because that module is frozen |
| 13 | MAJOR | "Never adds inspections", "zero incremental field cost" | `05` A1 registers K extra preventive inspections a week | Fixed in `09` and `10`: the same field cost as an event-history list at the same K, and K extra a week against current practice |
| 14 | MAJOR | `04` gave the consumer-to-DT mapping error as "about a fifth of customers" | The source (`08` §1 item 15) is transformer-level: about 20% of transformers linked to at least one wrong customer address | Fixed in `04` |
| 15 | MAJOR | A point-in-time defect in Track P's minute path | `minutes.py` and `esmi.py`: a run is classified by its full length and credited to its start day, and FLATLINE marks every day it touches. Day D's all-hours counts and flags can use minutes of D + 1. Evening counts and Track S are unaffected | Documented in `04` and `07` §13. The fix changes frozen code, so it is owner action **P5-16** (erratum, new fingerprint, minute-level test) before any Track P run **Registered 2026-12-24: `05` Part C, E3 (di-5.0.1)** |
| 16 | MAJOR | The descriptive figures in `06` and `07` could not be traced from the repository | `runs/` is git-ignored; the committed summary holds only the gates and per-type P@K | Fixed: `scripts/di_describe_holdout.py` writes `docs/phase5/results/di_holdout_descriptive.json`, which records the run's manifest hash and the script's own hash |
| 17 | MINOR | Lead time and earliness in `07` §1 | The figure is a mean of per-world medians: 77–94 hours across every non-oracle method. M's finds were not on its list for fewer weeks in N | Fixed in `07` and `11` |
| 18 | MINOR | "Two of every three inspections find nothing, for every method" | M, the deployed policy and H\* 66–72%; random 84–85% | Fixed in `07` and `11` |
| 19 | MINOR | Double rounding (`07` §10, §9; `06` §6), two wrong cross-references in `06`, and this document's numbering | The descriptive JSON | Fixed |
| 20 | MINOR | `07` §8 said the calibration slopes lie in [0.8, 1.25] | Those are means per world type; per-world slopes run 0.60–1.28 | Fixed in `07` §8 |
| 21 | MINOR | The Track S gap inputs are the hidden hazard driver itself, without noise | `synth.py` | Disclosed in `06` and `07` §7. It makes the S-3a FAIL conservative: even noise-free gap inputs added nothing |
| 22 | MINOR | `04` said the unused gap is longer than the label horizon | Track P's gap is one week, equal to the horizon | Fixed in `04`: "at least as long as" |
| 23 | MINOR | "77% of DT complaints" and "consistent with" (`08`, `10`, `11`) | The source is "DT or switchgear" failure complaints, 677 of 876 resolved | Fixed: quoted exactly, and the synthetic result is kept apart from field evidence |
| 24 | MINOR | "No action at any premises", while an inspection may read voltage at the premises | `08` §2 | Fixed in `08` and `10`: no control or flexibility action at any premises |
| 25 | MINOR | `00` contained absolute local paths with the operating-system user name | `00` lines 40 and 42 | Replaced with placeholders. The earlier commit `cf9c01e` still holds them, because history is never rewritten. Earlier phases' records (`docs/research/00`, `docs/prototype/00` and the Stage 5 provenance reports) hold the same kind of path and are left unchanged as records of those phases |

Found by the lead while applying the fixes: the invitation's 7 December 2026 date (P5-02) has passed. `12` §3 now says
so plainly.

### 5.2 What the reviewer checked and found sound
- Every gate mean, interval and verdict in `07` §3 matches `di_holdout_summary.json` and follows the three-way rules.
- E2 is applied as registered in `07` §10 and in the workbench, which never shows a FAIL as a PASS.
- The development figures in `07` §11 match `di_dev_summary.json`, and the dirty-tree development run is disclosed.
- Recomputed from the holdout run, every figure in `07` §4–§9 and in `06` matched, except those in findings 9 and
  17–20.
- Run integrity: the manifest and file hashes match, and the holdout started from a clean tree 23 seconds after the
  engine was pushed.
- The Track S point-in-time design is sound.
- Labels: SYNTHETIC, ASSUMED and PROPOSED are used throughout. Retired figures appear only in the do-not-use list.
  No approval, export, statewide scaling or external contact is claimed.

### 5.3 What each reviewer would most likely reject
The reviewer's view, not anyone consulted:

- **An MSEDCL distribution engineer:**
  - The bottleneck is restoration.
  - K extra inspections a week, most of which find nothing even on synthetic data, will not get crews.
  - Many evening interruptions are load-shedding or upstream trips, so a find is not a fixable defect.
  - There is no consumer-end voltage at DT scale, and consumer-to-DT mapping is unreliable.
- **A Schneider distribution-systems expert:**
  - ADMS and OMS with meter last-gasp messages already detect outages.
  - The gain over a good history model is +0.041, on self-built worlds, below the registered margin.
  - S-5 and E2 are non-diagnostic, S-6 is tautological, and the gap input is noise-free and still adds nothing.
  - Integration, cyber-security and governance are only PROPOSED.
- **A hackathon judge:**
  - The verdict is "Not shown", on worlds the team built, with no real-data result.
  - "Early-warning" and "problems" overstated it (now fixed).
  - There is a lot of process documentation around a small, inconclusive gain.

These are fair, and none is answered by more synthetic work. They are answered, if at all, by Track P (after P5-16
and P5-17), by Track D, and by the mentor questions in `12` §7.

## 6. Final verification (Gate 11)

Local checks, run on 2026-12-24 on macOS 27.0.1 (arm64) with Python 3.12.13, Node 26.13.1 and Playwright 1.64.1,
against the final Gate 11 tree: `0a67826` plus the red-team corrections of §5 (documents, the workbench wording and
its unit test, the API title, the Track P status text that now names P5-16 and P5-17, and the new descriptive script
and JSON). This text and the record in `12` §10 were written after the runs; the protected-path guard forbids editing
documents while the suite runs. No command was skipped or timed out.

| Check | Command | Result | Exit |
|---|---|---|---|
| Python lint | `make lint` (`ruff check src tests scripts`) | All checks passed | 0 |
| Python types | `make typecheck` (`mypy`) | No issues in 123 source files | 0 |
| Phase 5 tests | `pytest tests/test_di.py tests/test_di_api.py` | 54 passed (5.7 s) | 0 |
| Default suite | `pytest` (addopts `-m 'not slow'`) | 1,247 passed, 1 skipped by design, 22 deselected (180.3 s); no warnings | 0 |
| Scenario suite | `pytest -m slow` | 22 passed, 1,248 deselected (25.8 s) | 0 |
| Front-end unit tests | `make web-test` | Web 39 passed (13 files); console 36 passed | 0 |
| Front-end lint | `make web-lint` (oxlint) | No errors; 12 web and 2 console warnings, all present before Phase 5 | 0 |
| Web types | `cd web && npm run typecheck` | No errors (the console has no type-check script, in CI too) | 0 |
| Builds | `make build` | Web and console built | 0 |
| End-to-end and accessibility | `make e2e` (Playwright, real server and engine) | 35 passed (1.3 min), including the axe WCAG 2.1 A/AA scan of `/earlywarning` | 0 |
| Manifest integrity | `verify_manifest` on all six `runs/di/` directories; `publish` re-run for each published summary | Every manifest verifies; the calibration, development and holdout summaries are byte-identical to a fresh `publish` of their recorded runs | 0 |
| Descriptive figures | `scripts/di_describe_holdout.py` on the holdout run, compared with the committed JSON; then on the development run | Byte-identical (0.1 s). The development run is refused, exit 2, as designed | 0, then 2 |
| Workbench, in a browser | `/earlywarning` on the local server after `make build` | The new wording shows (subtitle, finds, the S-5 note with its limit, the Track P status); none of the old wording remains; no console errors; no horizontal overflow | — |
| Frozen code | `test_engine_matches_the_registered_fingerprint` (in the default suite) | The engine still matches `76b5d949c83a8e03` | 0 |
| Clean clone (Gate 10 tree) | `git clone --branch feature/phase5-demand-intelligence-validation` into an empty directory at `0a67826` (no untracked or ignored files), then `make setup`, `make web-install` (npm offline), `make build`, `pytest`, `make di-demo`, `make e2e` | Setup took 37 s, with all 124 Python packages from the local pip cache and none downloaded. Install and build exit 0. The suite gives 1,247 passed, 1 skipped, 22 deselected. The offline demo report for seed 975001, week 82 is identical to the main checkout's, apart from its random run ID, timestamp, timing and cache flag. E2E: 35 passed (1.4 min) | 0 |
| Clean clone (final) | The same commands at `d0a2d60`, the pushed head | The clone had no untracked or ignored files. Setup took 39 s, with all 124 Python packages from the local pip cache and none downloaded; the npm install (offline) and the build exit 0. The suite gives 1,247 passed, 1 skipped, 22 deselected (184.7 s). `make di-demo` writes a run whose manifest verifies, and its report for seed 975001, week 82 is identical to the main checkout's, apart from the random run ID, timestamp and timing. E2E: 35 passed (1.4 min) | 0 |

**Linux CI** (GitHub Actions workflow `ci`: Python, front ends, and browser end-to-end tests; a new push to the branch
cancels a run still in progress):
- `cf9c01e` (run 51392661402): **failed**. One Python test failed,
  `tests/test_api.py::test_a_burst_of_replies_shares_one_rerun` (`assert 4 == 3`), with 1,191 passed and 2 skipped;
  the browser job was skipped. That commit changed only documentation. The test predates Phase 5 and orders its
  threads with fixed 0.5 s sleeps, so on a slow runner a late reply can start a second rerun. It passed on every later
  completed run and in every local run. It is left unchanged here; making it deterministic is a separate fix.
- `31b21e6` (run 51443203151) and `1646b0b` (run 51460282420): cancelled by the next push.
- `06eb1ee` (run 51443553815) and `0a67826` (run 51451091530): passed.
- `d0a2d60` (run 51461277096), the pushed head: **passed**, all three jobs, in about 11 minutes. Linux pytest gives
  1,246 passed, 2 skipped and 22 deselected (249.1 s), with 6 warnings, all the designed REPORT-ONLY legacy-projection
  warnings off the reference Mac. The scenario suite gives 22 passed; web 39 and console 36 unit tests pass; E2E gives
  35 passed (3.1 min). GitHub notes that the workflow's actions target Node.js 20, which is deprecated, and ran them
  on Node.js 24.

`ruff check .` over the whole tree, which is wider than the project's lint target, reports 80 findings. None is in
Phase 5 code:
- 78 are in archived Stage 4 scripts under `evidence/`, kept byte-for-byte as recorded evidence;
- 2 are style suggestions (RUF015) in an earlier research script, `docs/research/calc/urjasetu_research_calcs.py`.
