# 06 — Model and features (Phase 5)

_Status: written at Gate 10, after the Track S holdout ran once. The methods are those registered in `05` A6–A8
before any Phase 5 code existed. The code is `src/urjasetu/di/` at the registered fingerprint `76b5d949c83a8e03`.
Every number in this document is **SYNTHETIC**: Track S holdout seeds 979001–979060, run
`runs/di/20261223T213342Z-dcad7b09` (summary `results/di_holdout_summary.json`). No method has seen real data,
because Track P has not run._

## 1. What the model is for

| Item | Value |
|---|---|
| Intended use | Rank monitored premises that have had no recent evening interruption, once a week, so that a fixed number of preventive LT inspections goes where next week's evening interruption is most likely |
| Intended user | The engineer in charge of an O&M subdivision (`02` §1) |
| Output | A PROPOSED inspection list, with each premise's probability, P10–P90 band, confidence, reason codes and event-history rank |
| Out of scope | DT or feeder failure prediction; causes; any grid action, switching, load transfer or customer contact; any claim that an inspection prevented an interruption |
| Comparator | H\*: the best event-history rule, chosen on inner-validation weeks before evaluation (`05` A7) |

## 2. Inputs

All inputs are observed-history features computed from days available at `as_of` (`04` §3). Nothing is forecast or
announced.

| Group | Inputs | What they capture |
|---|---|---|
| H, event history | `h_ev84`, `h_all7`, `h_all28`, `h_all84`, `h_evmin84`, log(1 + `h_rec`) | How often, how long and how recently the premise lost supply. On the new-problem list `h_ev7` and `h_ev28` are 0 by definition, so the models drop them |
| V, supply quality | `v_low7`, `v_low_d`, `v_drop`, `v_brief7`, `v_brief_d` | Undervoltage share, evening voltage sag and brief interruptions, each also as a change from the 84-day reference. On ESMI voltage sag is a PUBLIC-DATA PROXY for local loading |
| G, gap context | `g_stress7`, `g_expo84`, `g_int` | System evening stress over the last week, and how much more often this premise loses supply on stressed evenings. In Track S the stress share is the world's own hazard driver, without noise; only which premises are exposed is hidden (`07` §7) |
| S, seasonal | `s_ly` | The same weeks one year earlier |
| Q, quality | `cov7`, `stale_days`, `ev_cov84` | Exclusion and display only, never model inputs |

## 3. Methods

**Fixed settings** for every fitted method (`05` A7):
- L2 logistic regression, C = 1, `lbfgs`, at most 2,000 iterations;
- inputs winsorised at the training P0.5–P99.5, median-filled and standardised;
- no class weights and no tuning;
- separate fits for the new-problem and full lists, on location group A only.

Inputs with no training variation are dropped. A fit with one class or no usable input becomes the training
prevalence (C13).

| Method | Inputs or rule | Role |
|---|---|---|
| R | Random order; prevalence as its expected precision | No skill |
| H7, H28, H84, Hall28, Hrec | Rank by one history count or by recency, with fixed tie-breaks | Transparent event history |
| H-LR | Logistic on H | Fitted event history |
| **H\*** | The best of H84, Hall28, Hrec and H-LR on the inner-validation weeks (new-problem list) | **The comparator** |
| S, HS-LR | Last year's rate; H + S | Seasonal baselines |
| Vrule, V-LR | Rank by undervoltage share; logistic on V | Supply quality alone |
| G-LR, HG-LR | G; H + G | Gap context alone and with history |
| **M** | Logistic on H + V | **UrjaSetu's method** |
| MG, Full | H + V + G; H + V + G + S | Gap-value test (S-3); everything |
| M-all | M on interruptions at any hour, with its own H\* | Evening against all-hours |
| Oracle | Known positives first | Upper bound, a method check only |

**Why a logistic model and not gradient boosting.** The teammate plan proposed LightGBM quantile models (`01` §4.9).
Phase 5 uses one fixed, untuned logistic model, for four reasons:
- the question is incremental value over event history, which needs a transparent comparison, not the strongest
  learner;
- there are about 1,200 training rows per world and fewer positives, which suits a regularised linear model;
- coefficients give direct reason codes;
- nothing is tuned, so there is nothing to over-fit to development seeds.

A stronger learner is a later question, after a real signal exists.

## 4. Uncertainty, abstention and the system policy

| Mechanism | Rule (`05` A8) | Holdout behaviour (mean over 15 worlds per type) |
|---|---|---|
| P10–P90 band | 50 location-cluster bootstrap refits of M | Shown on every list entry |
| `WIDE_BAND` | Band wider than 0.25 | 27% of I-world picks (20–25% in the other types) |
| `OUT_OF_RANGE` | An input outside its training P0.5–P99.5 | 22% of I-world picks (15–18% elsewhere) |
| `CALIBRATION_DEGRADED` | M's Brier score worse than the base rate over the trailing 13 known weeks | 2.9% of weeks in I, 8.0% in N, 4.1% in G, 2.9% in IW |
| `DEFER_TO_HISTORY` | M found no more true positives than H\* over the trailing window | 12% of weeks in I, 27% in G, 45% in N and IW |
| System policy | M's list, or H\*'s list in deferred weeks | Reported separately; it is what a deployment would show |

Deferral does what it was registered to do. Where the precursor is absent (N) or weak (IW), the policy falls back to
event history in almost half the weeks. Where it is strong (I), it rarely does.

**Reason codes** are the two largest positive terms of coefficient × standardised value: `EVENING_HISTORY`,
`ALLHOURS_EVENTS`, `LOW_VOLTAGE`, `VOLTAGE_SAG`, `BRIEF_INTERRUPTIONS`, `GAP_EXPOSURE`, `SEASONAL`, or
`NO_DOMINANT_FACTOR` when no term is positive (C16). A reason code explains the ranking. It is not evidence of a
fault.

## 5. What the fitted model learned

Mean standardised coefficients of M on the new-problem list, over the 15 holdout worlds of each type (SYNTHETIC;
`results/di_holdout_descriptive.json`). A negative
`v_drop` raises risk, because `v_drop` is negative when voltage sags:

| Input | I (informative) | N (null) | IW (weak) |
|---|---|---|---|
| `h_all84` | +0.42 | +0.43 | +0.42 |
| `v_drop` | **−0.38** | +0.03 | −0.25 |
| `h_all28` | +0.20 | +0.16 | +0.17 |
| log(1 + `h_rec`) | −0.19 | −0.12 | −0.15 |
| `h_ev84` | −0.05 | −0.20 | −0.11 |
| `v_brief7`, `v_brief_d` | +0.04, +0.04 | −0.04, +0.07 | +0.06, +0.01 |
| `v_low7`, `v_low_d` | +0.04, −0.01 | +0.03, +0.02 | +0.02, +0.08 |
| `h_all7`, `h_evmin84` | +0.01, +0.01 | +0.11, +0.07 | +0.03, −0.02 |

Voltage sag is the second-strongest input where a precursor was planted (I), weaker where it is weak (IW), and
about zero where it is absent (N). All-hours history carries most of the weight in every world type.

## 6. Ablations: every method at the same budget

Mean precision at the budget on the new-problem list (Track S holdout, SYNTHETIC, 15 worlds per type, K = 5% of
eligible locations; `results/di_holdout_descriptive.json`):

| Method | I | N | G | IW |
|---|---|---|---|---|
| R (no skill) | 0.147 | 0.155 | 0.161 | 0.161 |
| H7, H28 (0 on this list; tie-broken by `h_all28`) | 0.287 | 0.287 | 0.293 | 0.302 |
| H84 | 0.246 | 0.252 | 0.265 | 0.255 |
| Hall28 | 0.288 | 0.287 | 0.296 | 0.302 |
| Hrec | 0.205 | 0.214 | 0.228 | 0.222 |
| H-LR | 0.300 | 0.298 | 0.294 | 0.312 |
| **H\*** (comparator) | 0.293 | 0.279 | 0.288 | 0.306 |
| S | 0.236 | 0.246 | 0.255 | 0.247 |
| HS-LR | 0.286 | 0.289 | 0.282 | 0.309 |
| Vrule | 0.220 | 0.186 | 0.247 | 0.214 |
| V-LR | 0.266 | 0.193 | 0.280 | 0.254 |
| G-LR | 0.171 | 0.178 | 0.190 | 0.185 |
| HG-LR | 0.295 | 0.298 | 0.296 | 0.302 |
| **M** (UrjaSetu) | **0.341** | 0.300 | **0.339** | 0.322 |
| MG | 0.338 | 0.298 | 0.339 | 0.320 |
| Full | 0.332 | 0.286 | 0.333 | 0.318 |
| Oracle (upper bound) | 0.920 | 0.911 | 0.888 | 0.911 |

What the ablations show (all SYNTHETIC, by construction of the worlds):
- **History is most of the skill.** The better history rules roughly double random precision (H-LR and Hall28:
  0.29–0.31 against 0.15–0.16). The fitted history model (H-LR) is the best history method in three of four world
  types; in G, Hall28 is ahead by 0.002.
- **Supply quality adds value only where a precursor exists.** M beats H-LR by +0.041 in I, +0.045 in G and +0.010
  in IW, but only +0.002 in N (`07` §6).
- **Supply quality alone is weaker than history** (V-LR and Vrule are below H-LR in every type).
- **Gap context adds nothing.** G-LR is close to random. HG-LR and MG are within 0.003 of H-LR and M in G worlds,
  where a gap effect was planted, and no better elsewhere.
- **More inputs are not better.** Full (with the seasonal input) is below M in every type.
- **The Oracle's 0.89–0.92** shows how far every method is from knowing the outcome. Most next-week interruptions
  come from background hazard that no input can see (`05` B6).

## 7. Calibration

| World type | BSS(M) (mean) | Calibration slope (mean) | AUPRC M / H\* |
|---|---|---|---|
| I | 0.074 [0.065, 0.084] | 0.87 | 0.315 / 0.271 |
| N | 0.043 | 0.85 | 0.280 / 0.262 |
| G | 0.071 | 0.86 | 0.337 / 0.278 |
| IW | 0.065 | 0.93 | 0.307 / 0.289 |

M's probabilities beat the training base rate in every world type, and S-4 passes (interval for I only, as
registered). A slope below 1 means the probabilities are a little too spread out. The list uses ranks, so this
does not change which premises are listed.

## 8. Model card: limits

- **Trained on synthetic worlds only.** On ESMI the same code would be refitted on ESMI's development period. No
  coefficient here transfers to real data.
- **Unit.** The premise, not the DT. Mapping a premise to its DT is the utility's data, and it is often wrong
  (`08` §1).
- **Label.** An evening interruption measured at the premise. It cannot tell a fault from load-shedding or a planned
  outage. The roster code removes only the most regular planned pattern.
- **Fairness.** Subgroup results are in `07` §9. The edge is larger at urban premises in every world type, and in
  the weak world it is negative for rural premises (−0.005). A deployment would have to watch that rural premises,
  whose supply is worse (in these worlds by assumption), are not crowded off the list. The deferral rule protects the list as a whole, not each
  subgroup.
- **Not a safety system.** A missed premise is not a safety failure, and a listed premise is not an instruction.
  Every action stays with the utility's engineers.
