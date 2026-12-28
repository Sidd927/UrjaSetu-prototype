# 03 — Experiment protocol (pre-registered before any result was generated)

_Registered 2026-12-22, before the `flex` engine existed. Changes after this point are recorded in §9 with a reason
and date; the holdout seeds are run once, on a frozen commit, after development is complete. Everything here is a
SIMULATION on SYNTHETIC inputs calibrated to published summary statistics; nothing is a field measurement._

## 1. Hypotheses

| ID | Hypothesis | Test | Falsified if |
|---|---|---|---|
| H1 (primary) | Coordinated charging (stagger + solar-window deferral, readiness-protected) reduces critical-load household-hours of interruption inside renewable-gap windows (CLHI-RG) versus uncoordinated charging, in the canonical scenario | Paired mean difference over holdout seeds; 95% paired-bootstrap CI | CI lower bound ≤ 0 |
| H2 (safety, KT-5) | Coordinated charging causes no household backup shortfall that the baseline would not have had | Readiness-harm household-hours (§3.4) on holdout seeds | Any value > 0 is reported and investigated; > 0 in more than 5% of seeds fails H2 |
| H3 (mechanism) | Coordinated charging moves battery-charging energy out of renewable-gap blocks into solar-window blocks | Charging kWh in RG blocks and in solar-window blocks, paired | No reduction in RG-block charging energy |
| H4 (fallback) | Advisory DR (no device control) reduces CLHI-RG | Same as H1 for the advisory arm | CI lower bound ≤ 0 |
| H5 (ablation) | Stagger and solar-window deferral each contribute | Stagger-only and window-only arms vs baseline | Reported as measured; no pass/fail |
| H6 (comparator) | Evening battery substitution delivers less net benefit per enrolled home than coordinated charging once readiness and recharge rebound are counted | Substitution arm vs coordinated arm | Reported as measured |

## 2. Arms (policies), identical world draws in every arm

| Arm | Description | Device control? |
|---|---|---|
| `baseline` | Uncoordinated: every inverter recharges at its charger rate whenever mains is present and the battery is not full (standard inverter behaviour). No programme. Not deliberately weakened | No |
| `stagger` | After a DT is re-energised, enrolled devices above their readiness floor start charging after a randomised delay and at a reduced rate for a limited time | OEM (simulated) |
| `solar_window` | Enrolled devices above their readiness floor do not charge in forecast renewable-gap blocks; remaining charge is scheduled in the forecast solar window within DT headroom; deadline fallback to normal charging | OEM (simulated) |
| `coordinated` | `stagger` + `solar_window` (**primary**) | OEM (simulated) |
| `advisory` | No device control. Day-ahead SMS/IVR request on forecast deficit days to reduce discretionary load in the evening window, plus "critical loads only on battery" advice during supply cuts. Compliance is an assumption | No |
| `hybrid` | `coordinated` for enrolled connected devices + `advisory` for every reachable home | Partly |
| `substitution` | Comparator only: enrolled devices above a high SOC floor serve their own backed load from battery for ≤ 1 h at the forecast evening deficit peak; uncoordinated recharge afterwards. Mechanism unverified | OEM (simulated) |

Every device-control arm keeps the same hard rules (consent, medical exemption, fresh telemetry, readiness floor,
maximum deferral, household override, e-stop, fail-safe to normal charging on any missing or stale input) and the same
independent gate.

## 3. Metric definitions

Notation: H homes, blocks t of Δ = 0.25 h over a 30-day season. `c_h(t)` = critical-load energy of home h unserved in
block t (kWh). `W` = renewable-gap window = {t : actual DISCOM deficit fraction δ(t) > 0} taken from the exogenous
system context (identical in every arm).

### 3.1 Primary KPI — CLHI-RG
`CLHI-RG(arm) = Σ_h Σ_{t ∈ W} 1[c_h(t) > 1e-9] · Δ` (household-hours), reported per 1,000 homes per 30-day season.
Effect `E = CLHI-RG(baseline) − CLHI-RG(arm)` per seed (positive = fewer interruptions). Reported: baseline mean,
arm mean, mean E, relative change `ΣE / Σbaseline`, 95% paired-bootstrap CI of mean E (10,000 resamples of seeds,
generator seed 20261222), number of seeds, homes and blocks, and the per-seed verdict distribution.

Per-seed verdict: NET BENEFIT if E ≥ m, NET HARM if E ≤ −m, otherwise NO MATERIAL CHANGE, where
m = max(0.25 h, 1% of the seed's baseline CLHI-RG).

### 3.2 Gross decomposition
`benefit = Σ_h Σ_{t∈W} max(0, 1[c^base] − 1[c^arm]) Δ`, `gross harm = Σ_h Σ_{t∈W} max(0, 1[c^arm] − 1[c^base]) Δ`.
Gross harm includes re-allocation (a different DT shed in rotation); it is reported, never netted away silently.

### 3.3 Secondary metrics
- CLHI over all hours (non-inferiority check outside W).
- CLHI-RG for homes **without** an inverter and by income segment (inclusion).
- Shed household-hours (all load) in W; DT shed blocks; overload trips.
- Charging energy in W, in the forecast solar window and in actual surplus blocks (kWh); solar-aligned charging share.
- Feeder-group drawal in W (kWh) and mean reduction (kW); post-restoration 1-h peak per restoration (kW).
- Maximum DT loading (% of rating) and blocks above 100% of rating, by time of day (checks midday charging peaks).
- Technical-loss proxy (kWh; DT load loss + LT line loss, quadratic in loading; §07 model document).
- Readiness: share of enrolled home-blocks below readiness target; partial-state-of-charge dwell hours (SOC < 0.8,
  lead-acid wear proxy); minimum SOC.
- Programme operations: deferral commands, gate vetoes by rule, fail-safe reversions, overrides.
- System-scale translation: mean W-block demand reduction per enrolled home (kW) × 1 lakh homes (MW), compared with
  MSEDCL's Sep 2026 average evening shortfall (554 MW). A translation, not a simulated system result.

### 3.4 Safety endpoint (KT-5) — readiness harm
`B_h(t) = 1[h's DT de-energised ∧ h owns an inverter ∧ c_h(t) > 1e-9]` (backup ran out or could not cover).
`readiness harm = Σ_{h enrolled} Σ_t max(0, B_h^arm(t) − B_h^base(t)) · Δ`, over all hours.

## 4. Scenarios

| ID | Name | What changes from canonical | Why |
|---|---|---|---|
| S0 | `canonical` | Context calibrated to MSLDC Sep 2026 targets; curtailment-exposed pool share 0.15; quota allocation (DR credited); inverter ownership 10/30/60% by income segment; **40% of inverter homes enrolled with a commandable inverter** (programme-maturity assumption, conditional on KT-1/KT-3) | Representative of the target problem; not tuned to the result |
| S1 | `today_fleet` | 5% of inverter homes enrolled | Today's connected share (research estimate 2–10%) |
| S2 | `roster_no_credit` | Fixed-roster shedding: the group's own demand does not change how long it is shed | The local reliability channel may not exist |
| S3 | `night_fault_stress` | Night-time fault outages ×3, longer | Readiness stress (KT-5) |
| S4 | `cloudy_monsoon` | Low, erratic solar; larger context forecast error | Solar window fails or is mis-forecast |
| S5 | `weak_dt_midday` | Smaller DT ratings and 1.5× charger current | Can solar-window charging overload a DT? |
| S6 | `comms_degraded` | 30% stale telemetry, comms outages | Fail-safe behaviour |
| Dose | `enrolled_share` sweep | 5, 10, 20, 40, 60, 80, 100% of inverter homes | KT-3 threshold |
| Sens | one-at-a-time | exposure share 0.05/0.30; ownership low/high; readiness hours 2/6; charger ×1.5; curtailment tolerance | Assumption sensitivity |

## 5. Seeds

- **Burned, never used for claims:** 20261121–20261130 (Stage 5 benchmark), 20261201–20261230 (external playbook).
- **Development (tuning allowed):** 910001–910020.
  - *Added by A-7 (§9.1, recorded after the holdout run):* 910021–910030 were also used, for the context-parameter
    search only. They are classed as development seeds from now on and must never be used for a confirmatory run.
- **Holdout (confirmatory, run once on the frozen commit):** 920001–920040 for S0; 920001–920020 for S1–S6, dose
  and sensitivity runs (secondary; same seeds, different scenarios).
- No policy parameter is tuned on holdout seeds.

## 6. Inclusion and exclusion

All homes, all blocks, all seeds are included. No seed is dropped. A run that fails an invariant (energy balance,
SOC bounds, identical exogenous inputs across arms) is a failed run and is reported, not replaced.

## 7. Invariants checked on every run

Energy balance per home (start + stored − discharged = end, within 1e-6 kWh); 0 ≤ SOC ≤ 1 and no discharge below
cut-off; identical world hash across arms; baseline arm equals the no-programme run; no deferral below the readiness
target at decision time; no command to a non-consenting, medical-exempt, stale-telemetry or opted-out home.

## 8. Reporting

Results are written by the safe writer to `runs/flex/<UTC>-<hex>/` with a manifest (commit, code fingerprint, config
hash, seeds, context calibration report, metric definitions, environment, output SHA-256). Positive, neutral and
adverse results are all reported in `08_RESULTS.md`.

## 9. Amendments

All amendments below were made on development seeds 910001–910020 only, **before any holdout seed was run**. None
changes a hypothesis, the primary KPI, the verdict margin, the arms or the holdout seeds.

*Correction (A-7, §9.1, recorded after the holdout run):* the sentence above is not exact for A-2. The search that
chose the A-2 context parameters scored seeds 910001–910030, ten more than the declared development set. Everything
else in A-1…A-6 is as stated.

| ID | Date | Change | Reason |
|---|---|---|---|
| A-1 | 2026-12-22 | Three sensitivities added: advisory compliance 10% (critical-first 15%); no cold-load pickup; no deferral in neutral blocks | The dev runs showed the advisory arm's effect rests on its assumed compliance, and that two modelling choices (cold-load pickup, neutral-block deferral) could drive results; each needs its own sensitivity |
| A-2 | 2026-12-22 | Context model: SLDC curtailment is instructed only outside 06:15–18:30; thermal unavailability fades with PV; a night firm-supply offset and a solar-hour market term were added; parameters fitted on dev seeds (values in `07` §2) — *seed set corrected by A-7* | The first context version put 38% of curtailed energy in solar hours against the report's 0.2% (Table 3.5) and could not reproduce the evening/night split |
| A-3 | 2026-12-22 | Cold-load pickup (×1.15 decaying over 1 h after a ≥ 30-min outage) added to the feeder model | Restoration rebound without it understates post-restoration load; tested by the A-1 sensitivity |
| A-4 | 2026-12-22 | System-scale translation divides by *participating* homes (enrolled devices for control arms, reached homes for advisory, both for hybrid) instead of enrolled homes for every arm | The advisory arm has no enrolled devices; dividing by them overstated it |
| A-5 | 2026-12-22 | KT-5 reported twice: the registered definition (§3.4, unchanged, used for H2) and a *battery-attributable* subset (blocks where the home is de-energised in **both** arms) | On dev seeds most §3.4 hours came from rotation re-allocation (a different DT shed), not from a lower battery; the subset separates the two. H2 is still judged on §3.4 |
| A-6 | 2026-12-22 | Code fingerprint covers the engine modules only (`experiment.ENGINE_MODULES`), not the API/CLI/demo packaging | Presentation changes after the holdout must not alter the fingerprint recorded with the confirmatory results |

### 9.1 Amendment recorded after the holdout run

A-7 was written on 2026-12-22, **after** the holdout run, while the independent-review package was being assembled.
It records how A-2 was actually done. It changes no hypothesis, KPI, verdict margin, arm, holdout seed, parameter
value, result or engine code; the fingerprint stays `1a7692718da31eec`.

| ID | Date | Change | Reason |
|---|---|---|---|
| A-7 | 2026-12-22 (recorded after the holdout run) | Disclosure and correction to A-2: the coordinate search that chose the context parameters scored seeds **910001–910030**, not the declared development set 910001–910020 (§5). Seeds 910021–910030 are classed as development seeds from now on. | The protocol must describe what was done. Found when the calibration scripts were packaged for independent review |

**What happened.** The search varied `firm_pu`, `night_firm_offset_pu`, `curtail_trigger_pu`, `curtail_fraction` and
`surplus_absorb_pu`. It used a weighted squared relative error against the MSLDC targets and ran in at least two
weightings. An hourly diagnostic used alongside it also scored seeds 910001–910030. After the search, `solar_clear_mean`
and `surplus_absorb_pu` were swept by hand on 910001–910020 only. The final values (`07` §2) were then set by hand from
these outputs, so the exact last fitting step cannot be rerun from saved artefacts. The search scripts were never
committed. They are preserved in the review package (`analysis_scratch/tmp_flexcal/search.py`, `diag.py`).

**Why the confirmatory results are unaffected.**
- 910021–910030 do not overlap the holdout seeds (920001–920040) or the burned seeds (20261121–20261130,
  20261201–20261230).
- Only the system-context model (`make_context`, `calibration_stats`) was run on 910021–910030. No arm, policy,
  household simulation or KPI was. The session record and the preserved scripts both show this.
- The fitted values are in `config.py`, which is inside the engine fingerprint. `config.py` already held them at the
  freeze commit `898361c`, before any holdout seed was run.
- The reported calibration table (`07` §2), `make flex-calibrate` and the calibration test all use 910001–910020, as
  stated. The holdout context check (`08`) is unchanged.

**Size of the effect at the frozen parameters.** `07` §2.1 compares the calibration statistics on the 20 declared
development seeds, the 10 extra seeds and all 30. All 11 statistics are within ±12.2% of target on all 30 seeds. The
extra seeds were the next ten consecutive seeds, not picked for their outcomes. On them alone the fit is similar except
for solar-curtailment days (+22.5% against 0.0% on the 20 development seeds).

---

# Part II — protocol-v2: advisory-first causal validation (registered before any v2 holdout seed was run)

_Registered 2026-12-22. Part I above (protocol-v1, engine `flex-1.0`, fingerprint `1a7692718da31eec`) and its
holdout results are frozen and unchanged; nothing in Part II re-interprets them. Part II covers the new engine
`flex-2.0` (`src/urjasetu/flex2/`): `advisory-v2`, `shedding-regimes-v2`, `flex-metrics-2.0`, `flex-econ-1.1` and
calibration `flex2-calibration-1.0`. The engine fingerprint at registration is **`b7b2498206a6416b`**. It is computed
over the flex2 engine modules plus the four v1 modules they import read-only (`experiment.ENGINE_MODULES`,
`V1_MODULES_USED`). The holdout is run once, with `--confirm-holdout`, from the clean commit that adds this Part. That
commit and its fingerprint are recorded in `08_RESULTS.md` Part II and in the holdout manifest. The fingerprint is a
quick check of the engine modules only. The freeze itself is the whole commit, including the CLI's economics
aggregation (`cli.economics_for`) and the `cli publish` step that prints the slim summary committed under
`docs/prototype/results/` (it refuses a run whose manifest does not verify, and a holdout run from a dirty tree).
Everything is a SIMULATION on SYNTHETIC inputs. No household has received a message and no behaviour has been
measured._

## B1. Question

Can advisory messages deliver a measurable, explainable and safe reliability benefit under a realistic (exogenous,
fixed-roster) utility operating model? Or does the benefit appear only under a quota-credit allocation assumption?
The mechanism argument is in `15_ADVISORY_V2_CAUSAL_MODEL.md`.

## B2. Arms, regimes and event planning

| Arm | Code | Role |
|---|---|---|
| Baseline | `baseline` | No programme. Pre-existing habits only. |
| G, forecast only | `forecast_only` | Negative control: windows are computed but nothing is sent. It must equal baseline exactly. |
| A, **primary**: voluntary advisory demand curtailment | `curtail` | Message → delivery → understanding → engagement → cut of curtailable load, with rebound. |
| B, household resilience comparator: critical-load-first guidance | `backup` | An engaged inverter owner runs only critical load on the battery for the rest of the day. |
| C, combined | `combined` | A + B in one message, driven by one engagement draw. |
| F, research only / gated: coordinated charging | `coordinated` | v1 policy, unchanged. Reported for comparison only. Never a selectable policy. |

D (quota-responsive) and E (fixed roster) are the same advice under different **shedding regimes**:
- `fixed_roster` is the default and conservative.
- `dcl_slots` uses the Circular 56 Annexure-A clock-slot shape, G1 by default.
- `quota_credit` is HYPOTHETICAL.
- `none` has faults and protection only.

The roster and the slots are computed before any arm runs and are identical in every arm.

Event planning (forecast data only, `15` §3):
- send at 10:00 (block 40);
- system day if the forecast deficit after 17:00 exceeds 3.8 × the curtailment trigger;
- window where the forecast deficit exceeds 1.0 × the trigger, padded by one block, at most 20 blocks;
- local DT alert above 120% forecast loading, window above 100%;
- DT forecast error lognormal, sd 0.08;
- an invalid forecast gives no advice.

## B3. KPIs (formulas in `metrics.py`; all paired, baseline − arm, positive = better)

*Primary reliability KPI:* **CLHI-RG**, as in Part I §3.1. It counts critical-load household-hours of interruption
inside renewable-gap blocks W (actual deficit > 0), per 1,000 homes per 30 days.

*Primary mechanism KPI (A):* **window demand reduction**. It is baseline household demand inside each DT's advisory
window minus arm demand there, as % of baseline window demand. Rebound is counted against it if it falls inside the
window.

*Companions:*
- CLHI over all hours;
- unserved critical kWh (W and all hours; inverter homes separately);
- households with a critical-load interruption;
- interruption events by cause;
- overload trips;
- **new over-rating DT-blocks**, compared only on DT-blocks energised in both arms (D2-7);
- DT peak and loading change;
- curtailed, rebound and shifted kWh (shifted is always 0);
- kW per acting home-event;
- the message funnel (requested, no channel, opted out, capped, gateway down, sent, delivered, understood, engaged,
  acted);
- homes messaged and delivered;
- device-control users and charge-control commands (must be 0 outside F);
- medical curtailment requests (must be 0).

*Gross effects:* gross benefit and gross harm (household-hours), reported separately and never netted silently;
households helped, harmed and unchanged; maximum household harm; the share of harm in the worst 10% of homes.

*Fairness:* effect by income segment and by inverter ownership.

*Mechanism attribution:* every changed household-block is classed as grid-allocation, grid-physical, grid-other or
battery, as benefit or as harm. The attribution must add up to the net effect exactly.

## B4. Distributions and parameters

Every household behaviour value is an ASSUMPTION; none has been measured. Values are in `config.AdvisoryConfig`, with
descriptions, and the sweeps are in `scenarios.py`.
- *Channel by segment (LOW/MIDDLE/HIGHER):*
  - SMS 0.55/0.70/0.80; IVR-only 0.20/0.12/0.08; the rest have none.
  - Voice-preferring 0.25/0.10/0.05; language mismatch 0.05.
- *Funnel probabilities:*
  - Delivered: SMS 0.95, IVR answered 0.70.
  - Understood: SMS 0.70, IVR 0.85, × 0.5 for SMS to a voice-preferring home, × 0.5 for a language mismatch.
- *Engagement:* Φ(√ρ·z_i + √(1−ρ)·e) < compliance × 0.92^(messages in the last 7 days), with compliance 0.30 and
  ρ = 0.5.
- *Action:* f ~ U(0.05, 0.35) of curtailable load (load above critical load and refrigeration); delay 0/1/2 blocks
  with p 0.5/0.3/0.2; kept for the whole window with p 0.7, otherwise for half.
- *Rebound:* 30% of curtailed energy, returned over 8 blocks.
- *Opt-out:* 0.01 + 0.01 per recent message.
- *Policy rules:* caps of 3 per 7 days and 8 per 30 days. Medical homes are never asked to curtail.
- *Critical-first habit:* 15% of inverter homes.
- *Fleet, feeder and faults:* the v1 world, unchanged (`07` §3–4).
- *System context:* `flex2-calibration-1.0` (`context_v2.py`, B10).

## B5. Scenario suite (`scenarios.py`; mission §7.5)

| Scenarios | What they cover |
|---|---|
| V0 | Canonical: fixed roster, 100 kVA, central assumptions |
| V1 | Quota credit (hypothetical) |
| V2 | DCL slots G1 |
| V3 | No-event control |
| V4 | Midday surplus |
| V5 | Steep evening ramp |
| V6 | Local overload without deficit, 70 kVA |
| V7 | Deficit without local overload, 160 kVA |
| V8 | Weak 63 kVA DTs under the fixed roster |
| V9, V10 | Low and high inverter penetration |
| V11 | Low compliance |
| V12 | Failed delivery |
| V13 | Delayed response |
| V14 | High opt-out |
| V15 | Medical-heavy |
| V16 | Night faults |
| V17 | Poor battery health |
| V18 | Low SOC, slow recharge |
| V19 | Fatigue |
| V20 | Solar-window peak |
| V21 | Forecast miss |
| V22 | Comms outage |
| V23 | Combined stress |
| V24 | Severe adverse |

There are also two compliance sweeps at 0, 10, 20, 30, 50, 70 and 100%: `comp_*` (on V0) and `comp_local_*` (on V6).
Finally there are 13 one-at-a-time sensitivities (`sens_*`) covering reach, action size, rebound, propensity
correlation, critical-first habit, exposure share and the local trigger.

## B6. Hypotheses and decision rules (thresholds in `hypotheses.THRESHOLDS`, frozen)

Effect-size tests are judged against the minimum practically meaningful effect (MPE), not against zero (D2-8):
- **PASS:** the mean reaches the MPE and the 95% CI excludes 0.
- **FAIL:** the whole CI is below the MPE, or the mean is not positive.
- **INCONCLUSIVE:** the CI straddles the MPE.

Each verdict carries a stated confidence.

| ID | Hypothesis | Scenario(s) | Rule |
|---|---|---|---|
| H1 | A reduces household demand in the targeted windows | V0 | MPE 2.0% window demand reduction |
| H2 | B improves critical-load service at inverter homes during fixed interruptions without changing the schedule | V2 (primary; D2-9); V0, V17, V18 reported | MPE 5% relative reduction of inverter-home unserved critical kWh in W. FAIL if the schedule changes. INCONCLUSIVE if there is no baseline scope. |
| H3 | A reliability gain survives the fixed roster, or claims are limited to a conditional mode | V0 primary (A). Rows for V0, V2, V8 and V1 (hypothetical) show where a gain survives and through which mechanism. | MPE 1% of baseline CLHI-RG |
| H4 | The effect is robust at low participation | `comp_0.10` | MPE 1.0% window demand reduction |
| H5 | The forecast finds stress days with lead time | V0, pooled | POD ≥ 0.70, FAR ≤ 0.50, median lead ≥ 6 h. A synthetic forecast gives model-internal skill only. |
| H6 | The combined effect is attributable | V0, V2, V8 (D2-10) | Attribution closes everywhere, and the interaction (C − A − B) CI spans 0 or is ≤ 10% of C, in every scenario with a non-zero combined effect. INCONCLUSIVE if none has one. |
| H7 | No new overload, no material household or readiness harm | V0, V6, V8 × A, B, C | Every row needs: trip change ≤ 0; new over-rating blocks (commonly energised) change ≤ 0; harmed homes ≤ 1%; gross harm ≤ 10% of gross benefit (≤ 0.5 per 1,000 if no benefit); battery-side harm in ≤ 5% of seeds |
| H8 | A credible operator and payer pathway exists | V0 economics (A) | FAIL if the DISCOM is worse off even with a DFPO credit. PASS needs a confirmed payer. Otherwise INCONCLUSIVE. |

**MPE rationale.**
- *2% for H1.* Below about 2%, a reduction is smaller than the day-to-day demand variation in the calibrated context
  (sd 1.5%). A pilot's DT metering could not verify it.
- *1% for H4.* Half of H1, as the floor for a low-participation programme.
- *1% CLHI-RG for H3.* The v1 margin, kept for continuity.
- *5% for H2.* The smallest backup gain a household would notice over a month.

## B7. Statistics

- **Paired design.** All arms of a seed share one world, one schedule and the same household draws (common random
  numbers).
- **Unit of analysis.** The seed (one simulated 30-day month, 400 homes, 4 DTs).
- **Intervals.** Seed-level percentile bootstrap: 10,000 resamples, seed 20261223, 95% intervals.
- **Multiplicity.** No correction is applied. H1–H8 are pre-specified and every one is reported. Secondary scenarios
  are descriptive.
- **Exclusions.** No home, block or seed is excluded. Medical homes are excluded from *curtailment requests* by policy,
  not from the analysis.

## B8. Safety threshold, adverse outcomes and kill criteria

**Invariants.** `metrics.invariants2` checks these on every arm-run, and any failure is listed in
`invariant_failures`:
- energy balance per home;
- 0 ≤ SOC ≤ 1;
- the demand identity: exogenous minus curtailed plus rebound;
- rebound ≤ curtailed, and no rebound before the first cut.

**Integrity checks.** Every scenario summary reports these; `08` Part II reads them:
- an identical world across arms (`world_mutated_seeds`);
- `forecast_only` identical to baseline (`identical_to_baseline_all`);
- an exogenous schedule identical across arms (`scheduled_shedding_identical_all`);
- zero medical curtailment requests;
- zero charge-control commands outside F.

The advice texts are checked against the forbidden-phrase list by the tests, and in every demo bundle. A breach of
any invariant or integrity check invalidates that scenario's holdout result. It is reported, not replaced.

**Kill criteria.**
- **K2-1.** If H3 FAILS, no deck, UI or document may say that advice reduces interruption hours under the fixed roster.
  Reliability claims are limited to the conditions in the H3/H7 rows (a physically overloaded DT) and to the quota
  mode, labelled HYPOTHETICAL.
- **K2-2.** If H1 or H4 FAILS, the demand reduction is reported only as a simulated estimate below the practical
  minimum. It is never called a "meaningful" or "programme-scale" effect.
- **K2-3.** If H7 FAILS for A or C, the failing mechanism (for example rebound-shifted trips) is named in the deck and
  limitations. Any field pilot must include its mitigation before a message is sent. Any invariant breach of the
  safety rules withdraws the arm.
- **K2-4.** If H8 FAILS, there is no claim of DISCOM-positive economics. A pilot is proposed only as a funded research
  pilot.
- **K2-5.** F stays research-only whatever its v2 numbers. Re-opening it needs a new protocol, a battery-harm seed
  share ≤ 5% on fresh holdout seeds and a real OEM interface. None exists.

## B9. Seeds (audited 2026-12-22 against the repository, `runs/`, manifests and git history)

| Purpose | Seeds |
|---|---|
| Calibration | 941001–941030 |
| Calibration validation | 942001–942020 |
| Development | 943001–943040 |
| **Holdout** | **949001–949060** for V0; **949001–949030** for every other scenario, sweep and sensitivity (secondary, the same seeds in different scenarios) |
| Forbidden: v1 burned | 20261121–20261130, 20261201–20261230 |
| Forbidden: v1 used | 910001–910030, 920001–920040 |

`experiment.check_seeds` refuses forbidden seeds for every purpose. It also refuses holdout and calibration seeds for
development or interactive runs, and the API refuses them too.

## B10. Calibration (`flex2-calibration-1.0`; deterministic and logged; `python -m urjasetu.flex2.cli calibrate`)

- **Search.** Coordinate descent over nine context parameters (`calibration.SEARCH_SPACE`). Two step halvings; relative
  tolerance 20% per statistic, with no absolute floor.
- **Seeds.** Fitted on 941001–941030 and validated out of sample on 942001–942020.
- **Targets.** The 11 MSLDC September-2026 summary statistics (`07` §2).
- **Result.** The objective falls from 0.0331 to 0.0029. 11/11 statistics are within tolerance on both seed sets.
- **Selected values.** `firm_pu` 1.119, `unavail_sd_pu` 0.010625, `demand_day_sd` 0.015, `night_firm_offset_pu`
  −0.03375, `curtail_trigger_pu` 0.0115, `curtail_fraction` 1.0, `surplus_absorb_pu` 0.028, `solar_clear_mean` 0.8,
  `wind_day_sd` 0.3375.
- **Message-budget trigger.** Derived on the calibration seeds: ratio 3.8 for 8 advisory days per month.
- **Limits.** The context is a calibrated *scenario generator* matched to monthly aggregates. It is not an hourly
  reconstruction of September 2026.

## B11. Development-phase decisions (all made on calibration or development seeds before registration)

| ID | Decision | Basis | Did a dev result for an arm influence it? |
|---|---|---|---|
| D2-1 | `curtail_fraction` bounded at 1.0 | The unbounded search reached 1.13, curtailing more than the deficit (unphysical) | No |
| D2-2 | System trigger ratio 3.8 (message budget) | At 0.75 the 8-per-30-days cap ran out on mild days (23 advisory days a month). Derived from forecasts only. | No |
| D2-3 | Window ratio 1.0, separate from day selection | Windows at 3.8 were 2–4 blocks, shorter than the stress period | Yes: the A window reduction rose from 0.67% to 1.11% on one dev seed. The change follows the stress period, not the result. |
| D2-4 | Local trigger 120%, window 100% | Alert share about 36%, POD 0.74, FAR 0.87 against *baseline* trips at 70 kVA | No |
| D2-5 | V6 DTs at 70 kVA | At 50 kVA the baseline had about 480 trips a month (implausible). At 70 kVA, about 8 trips a month across 4 DTs. Baseline physics only. | No |
| D2-6 | All-hours companion metrics | CLHI-RG is empty when there is no deficit (V6) | No |
| D2-7 | New over-rating blocks compared on commonly energised DT-blocks | In dev V8 the raw count rose *because trips were avoided*: an energised DT can be loaded above rating, a tripped one cannot. The raw count is still reported. | Yes: the defect was seen in a dev result for A. The fix removes an artefact; it does not loosen a threshold. |
| D2-8 | MPE decision rule (FAIL when the CI is wholly below the MPE) | In dev, "INCONCLUSIVE" would have described an effect that is confidently below the practical minimum (H1 1.32% [1.24, 1.42] against 2%) | Yes. The rule is stricter, not more lenient. |
| D2-9 | H2 judged in V2 | Baseline scope: the inverter-home critical shortfall in W is 0.66 kWh a month in V2 against 0.02 in V0 (V0 has no scope) | Dev results for B were visible when this was chosen. The criterion is baseline scope only. |
| D2-10 | H6 judged over V0, V2 and V8 | The combined arm has no effect in V0, so H6 was vacuous there | Dev results were visible. The rule makes the test non-vacuous; it does not change its threshold. |
| D2-11 | H3 rows extended to V8 and V1 | Transparency about where a gain survives. The verdict stays on V0 alone. | No change to the verdict rule |
| D2-12 | Labels changed to the mission §11.2 wording | Presentation only | No |
| D2-13 | Summary publication moved from a one-off script into `cli publish` | Reproducibility: it re-creates the committed dev summary byte for byte and verifies the run's manifest first | No |

No threshold in B6 was changed after the dev suite except through D2-7, D2-8 and D2-10. Each of those makes a test
stricter or non-vacuous. The dev results are in `docs/prototype/results/flex2_dev_summary.json` (development seeds;
exploratory).
