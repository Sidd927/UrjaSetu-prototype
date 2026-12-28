# 05 — Protocol-v5: baselines, evaluation and decision rules (Phase 5)

## Part A — registered before any Phase 5 code was written or any Phase 5 seed was run (2026-12-23)

_Status when Part A was committed:_
- _`00`, `01` and `03` are written. `02` sets out the product direction that this protocol tests._
- _No Phase 5 code exists. No Phase 5 seed has been generated. No ESMI, IEX or other real data file has been read:
  none is on disk (`03` §5)._
- _No threshold below is inherited from Phases 2–4. Each is set and justified here, before any result exists._
- _Part A may not change after the first development run, except for errata recorded in Part B with their reason._

_Engine name: **di-5.0** (package `src/urjasetu/di/`). Two tracks, never mixed:_
- _**Track P**: REAL PUBLIC DATA. Labels are derived from ESMI measurements. It runs once, after the owner downloads
  the files._
- _**Track S**: SYNTHETIC. Known-truth method tests, run in this mission._

### A1. Question, hypotheses and allowed claims

> Can UrjaSetu provide an earlier, more useful and more defensible signal than a utility's existing event history
> and simple engineering methods — and can that signal improve a real operational decision relevant to
> renewable-gap reliability?

**The decision.**
- Every week, an O&M engineer can make a fixed number of extra preventive inspections of the LT supply serving
  customer premises.
- The question is which premises to choose, among those with no recent evening interruption. This is the "new
  problem" list.
- The inspection itself is PROPOSED. Phase 5 never issues, simulates as completed, or claims any field action.

| # | Hypothesis | Track | Tested by |
|---|---|---|---|
| HP | At the registered weekly budget, a ranking that adds consumer-end supply-quality signals (V) to interruption history (H) puts more locations that have an evening interruption next week on the new-problem list than the best event-history method (H*). It does so with calibrated probabilities | P | P-1, P-2, P-3 |
| HS1 | Where a precursor really exists, di-5.0 finds it (recovery) | S | S-1, S-4 |
| HS2 | Where no precursor exists, di-5.0 claims no gain, and its deployed policy does no worse than event history (no false value) | S | S-2 |
| HS3 | Gap context adds value only in worlds where the renewable gap drives interruptions | S | S-3 |
| HS4 | No leakage; abstention and exclusion are exact | S | S-5, S-6 |

**Claims allowed:**
- **Track P PASS:** "At the ESMI monitored locations, 2018–2019, consumer-end supply-quality signals added
  predictive value beyond interruption history at a fixed inspection budget." It permits no claim about DTs,
  feeders, causes, prevention, other periods or today's grid (`03` §3.1).
- **Track S:** "The method behaves as designed on synthetic known truth." It is never stated as accuracy.

### A2. Units, clock and availability

| Item | Registered value |
|---|---|
| Unit | Location ℓ: one ESMI monitor, keyed by `outage_risk.normalise_location` of its name. Synthetic: `SYN-<seed>-<nnn>`. Committed outputs aggregate across locations. ESMI names stay in git-ignored run directories |
| Clock | IST. ESMI dates and hours are taken as local time (ASSUMED; the dataset does not say) |
| Day d | 00:00–24:00 IST, minutes 0–1439 |
| Evening window E | 18:00–21:59 IST (minutes 1080–1319, 240 minutes). Solar output is nil after sunset, and the repository's MSLDC tables show MSEDCL short in 64% of 18:00–20:00 blocks (`flex/context.py`). The window runs to 22:00 to cover the residential evening peak (ASSUMED) |
| Week w and `as_of` | Monday 00:00 to the next Monday 00:00. `as_of(w)` is Monday 00:00 IST |
| Time fields | `event_time`: the minute or day a record describes. `available_time` = the end of day d plus latency L. `ingested_at`: when the pipeline read the file. `as_of`: the decision time |
| Latency L | 1 day (ASSUMED; a daily batch from a meter-data system). Day d may be used at `as_of` only if `available_time(d) ≤ as_of`, so the latest usable day is D = (the `as_of` day) − 1 − L, which is Saturday. Sensitivity: L = 3 |
| Windows | W7 = [D−6, D]; W28 = [D−27, D]; W84 = [D−83, D]; the reference window R = [D−83, D−7] |

### A3. Minutes, interruptions and the daily table

Minute classes follow the publisher's FAQ (`03` §3.1):

| Reading | Class |
|---|---|
| Blank or non-numeric | Unknown |
| Above 400 V | Implausible: unknown, and quality flag `IMPLAUSIBLE` |
| Below 131 V ("130 and less") | No supply |
| 131 V to below 205 V | Low voltage |
| 205 V and above | Supplied, not low |

**Definitions:**
- **Interruption.** A maximal run of consecutive no-supply minutes in a location's minute series. Runs may cross
  midnight within one file; a run at a file boundary is cut there.
- **Unknown minutes.** An unknown minute ends a run, and the run keeps its observed length.
- **Duration classes (FAQ):**
  - 1 minute is a *dropout*, used for quality checks only;
  - 2–15 minutes is *brief*;
  - 16 minutes or more is *sustained*.
- **Evening interruption.** A sustained interruption with at least one minute in E. It is assigned to the day of
  its first minute in E.

**The daily table, one row per location-day.** This is the contract between ingestion and modelling; the synthetic
generator writes the same table:

| Field | Meaning |
|---|---|
| `known_min`, `ev_known_min` | Known minutes in the day and in E |
| `n_sust`, `n_ev_sust` | Sustained interruptions starting that day; evening interruptions assigned to that day |
| `ev_sust_min` | No-supply minutes inside E belonging to sustained interruptions |
| `first_ev_start` | Minute of the day at which the first evening interruption enters E (blank if none) |
| `n_brief` | Brief interruptions starting that day |
| `ev_sup_min`, `ev_low_min` | Supplied minutes in E, and those that are low voltage |
| `ev_mean_v` | Mean voltage of supplied minutes in E (blank if fewer than 60) |
| `qc_flags` | Data-quality flags for the day |

Each row also carries `event_time`, `available_time` and `ingested_at` (A2).

**Coverage and quality rules:**
- A day is **observed** if `known_min ≥ 1152` (80%), and **evening-observed** if `ev_known_min ≥ 192` (80%).
- **Quality flags.** Each flag is set and counted; none silently repairs data.
  - `DUPLICATE`: identical repeated (location, date, hour) rows. One copy is kept.
  - `CONFLICT`: repeated rows that differ. That hour becomes unknown.
  - `BAD_HOUR`: an hour value outside 0–23. The row is dropped.
  - `BAD_DATE`: an unparseable date. The row is dropped.
  - `FLATLINE`: a run of at least 600 consecutive supplied minutes with exactly the same reading (a stuck sensor).
    The day counts as unobserved.
  - `IMPLAUSIBLE`.
  - `RENAMED`: an `[Offline]` or spacing variant was merged into the location.
- **The July–December 2019 file is left out**, because its Hour column is corrupted (`scripts/prepare_esmi.py`).

### A4. Labels

| Label | Definition |
|---|---|
| **Y(ℓ, w)** (primary) | 1 if location ℓ has at least one evening interruption on any day of week w, otherwise 0. The label is **known only if at least 5 of the week's 7 days are evening-observed**, whatever the outcome (a symmetric rule). Unknown labels are never scored |
| Y_all(ℓ, w) | The same with sustained interruptions at any hour, known if at least 5 days are observed |
| Severe(ℓ, w) | Y = 1 and the week's `ev_sust_min` adds up to at least 120 minutes |
| First event time | `first_ev_start` on the first day of week w with an evening interruption (for lead time) |

ESMI cannot tell planned from unplanned interruptions, and has no cause. A roster pattern (A5) is the only planned
proxy.

### A5. Decision-time sets: no future information

Every set below is computed at `as_of(w)` from days up to D only.

| Code | Rule | Effect |
|---|---|---|
| `STALE` | No known minute on any of the days D−2, D−1 or D | Excluded |
| `INCOMPLETE` | Fewer than 4 observed days in W7 | Excluded |
| `SHORT_HISTORY` | Fewer than 42 evening-observed days in W84 | Excluded |
| `MAPPING_UNCERTAIN` | Track S only: the location's mapping confidence is low. ESMI has no asset mapping at all, so every ESMI recommendation carries the note `MAPPING_UNKNOWN` instead | Excluded |
| `ROSTER_PATTERN` | At least 14 of the last 28 evening-observed days have an evening interruption that starts in the same clock hour. The likely remedy is supply planning, not inspection | Excluded from the full list |

- **Eligible set E_w.** Locations with at least one known minute in W7 and none of the codes above.
- **Quiet set Q_w (primary population).** Members of E_w with no evening interruption in W28 and at least 20
  evening-observed days in W28.
- **Budget.** K_w = ceil(0.05 × |E_w|), at least 1.
  - The primary new-problem list: each method's top min(K_w, |Q_w|) of Q_w.
  - The secondary full list: each method's top K_w of E_w.
  - The same E_w, Q_w and K_w apply to every method.
- **Why 5% (ASSUMED).** A subdivision with roughly 150–300 DTs and one or two maintenance teams could add 5–10
  targeted inspections a week. `12` lists this as a question for the mentor. Sensitivities: 2.5% and 10%.
- **Scoring:**
  - precision = true positives ÷ picks with a known label;
  - recall = true positives ÷ positives with a known label in the population.

### A6. Features (all are observed-history features; nothing is forecast or announced)

**Notation.** Rates are counted per 7 observed days, or per 7 evening-observed days for evening counts. A window
with no observed day gives a blank, which the model fills with the training median.

| Group | Feature | Definition |
|---|---|---|
| H (event history) | `h_ev7`, `h_ev28`, `h_ev84` | Evening interruption rate in W7, W28 and W84 |
| | `h_all7`, `h_all28`, `h_all84` | Sustained interruption rate, any hour |
| | `h_evmin84` | `ev_sust_min` per evening-observed day in W84 |
| | `h_rec` | Days from D back to the last day with an evening interruption, searched up to 364 days; 365 if none. Models use log(1 + `h_rec`) |
| V (supply quality) | `v_low7` | Σ `ev_low_min` ÷ Σ `ev_sup_min` over W7 |
| | `v_low_d` | `v_low7` minus the same share over R |
| | `v_drop` | Median of `ev_mean_v` over W7 minus its median over R, in volts. A negative value is a sag |
| | `v_brief7` | Brief interruption rate in W7 |
| | `v_brief_d` | `v_brief7` minus the brief rate over R |
| G (gap context) | `g_stress7` | Share of evening hours in W7 that are stressed. Track P: an IEX day-ahead price at or above the trailing 28-day 85th percentile (`grid_stress.stress_flags`, earlier days only). Track S: the synthetic stress share |
| | `g_expo84` | The location's evening interruption rate on stressed evenings (at least 2 of 4 hours stressed) minus the rate on other evenings, over R. 0 if either kind has fewer than 10 evening-observed days |
| | `g_int` | `g_stress7` × `g_expo84` |
| S (seasonal) | `s_ly` | Evening interruption rate in the 5-week window centred on the same week one year earlier ([D−378, D−343]). Blank if it has fewer than 14 evening-observed days |
| Q (quality) | `cov7`, `stale_days`, `ev_cov84` | Used for exclusion and display only, never as model inputs |

In Q_w, `h_ev7` and `h_ev28` are 0 by definition. The new-problem models therefore drop them.

### A7. Methods

**Fixed settings for every fitted method.**
- `sklearn.linear_model.LogisticRegression(penalty="l2", C=1.0, solver="lbfgs", max_iter=2000)`.
- Features are winsorised at the training 0.5th and 99.5th percentiles, filled with the training median and
  standardised with the training mean and standard deviation.
- No class weights and no tuning.
- **Separate fits per list.** The new-problem models are fitted on Q-population rows of the training period, and the
  full-list models on E rows. Training rows come from location group A only (A11).

| Method | Inputs or rule | Role |
|---|---|---|
| R | Prevalence (expected precision); a seeded permutation where a ranking is needed | No skill (mission baseline 8) |
| H7, H28, H84 | Rank by `h_ev7`, `h_ev28`, `h_ev84`. Ties are broken by `h_all28`, then by a hash of the location key | Rolling event counts (baseline 2). 7, 28 and 84 days are whole weeks close to 7, 30 and 90 |
| Hall28 | Rank by `h_all28`, ties by `h_ev84` | All-hours event history |
| Hrec | Rank by `h_rec` ascending, ties by `h_ev84` | Recency (baseline 1) |
| H-LR | Logistic model on the H group | Fitted event history |
| **H\*** | The best of the H candidates by precision on the inner-validation weeks (A11). New-problem list candidates: H84, Hall28, Hrec, H-LR. Full list candidates: H7, H28, H84, Hrec, H-LR. A tie goes to the earlier one in the list. The choice is frozen before evaluation | **The primary comparator** |
| S | Rank by `s_ly`, ties by `h_ev84`. Locations with a blank `s_ly` come last | Seasonal baseline (baseline 5) |
| Vrule | Rank by `v_low7`, ties by `v_drop` ascending | Simple electrical rule (baseline 4) |
| V-LR | Logistic model on the V group | "Supply-quality trend only". ESMI has no load data, so voltage sag stands in for local loading (PUBLIC-DATA PROXY) |
| G-LR | Logistic model on the G group | Gap context only |
| **M** | Logistic model on H + V | **UrjaSetu's method** (baseline 7: event history plus predictive features) |
| HS-LR | H + S | Event history plus the seasonal expectation. No local load forecast exists, so this stands in for "event history + forecast" |
| HG-LR | H + G | Event history plus gap context |
| MG | H + V + G | UrjaSetu's method plus gap context: the gap-value test (S-3) |
| Full | H + V + G + S | Full model |
| M-all | As M, fitted and evaluated on Y_all, with its own H\* chosen on Y_all | All-hours against gap-specific |
| Oracle | Known positives first | Upper bound, for method checks only (baseline 9) |

- **Not applicable to this data:** the periodic peak-load method (mission baseline 3), because ESMI and the
  synthetic table have no load measurements.
- **No Track P file for gap context.** The methods with G are skipped and reported as "not run: no IEX file".

### A8. Uncertainty, abstention and the ledger

**Per-location checks** (the location keeps its rank but is flagged):
- **Uncertainty band.** M is refitted 50 times on location-cluster bootstrap resamples of its training rows, with a
  fixed random generator. Its 10th and 90th percentile predictions form the band.
- **`WIDE_BAND`.** The band (90th minus 10th percentile) is wider than 0.25. Confidence is downgraded and shown.
- **`OUT_OF_RANGE`.** A model input lies outside its training 0.5th–99.5th percentile range. Confidence is
  downgraded and shown.

**Weekly checks:**
- **The trailing window.** The 13 most recent weeks whose labels are known at `as_of`. It is filled first from
  inner-validation predictions and then from evaluation weeks as their labels become known. For week w, labels up to
  week w−2 are known.
- **`CALIBRATION_DEGRADED`.** M's Brier score on Q rows in the trailing window exceeds that of the training
  prevalence. The week's probabilities are shown as uncalibrated; ranks are unchanged.
- **`DEFER_TO_HISTORY`.** M's new-problem list found no more true positives than H\*'s in the trailing window. The
  recommended list for week w is then H\*'s list, labelled as deferred.
- **System policy (reported separately).** The list that results from this deferral rule.

**The decision ledger.**
- Every location-week decision is appended to a hash-chained ledger, built on `lab/audit.py` and written through
  `lab/safe_io.py`.
- Each entry records:
  - `as_of` and D;
  - method, engine version and configuration hash;
  - score and band;
  - reason codes, plus any exclusion or downgrade codes;
  - rank and list membership.
- The outcome is appended as a new entry when its label becomes known. Nothing is overwritten.

**Reason codes (M).** These are the two largest positive terms of coefficient × standardised value:
- `EVENING_HISTORY` (`h_ev*`, `h_evmin84`, `h_rec`);
- `ALLHOURS_EVENTS` (`h_all*`);
- `LOW_VOLTAGE` (`v_low7`, `v_low_d`);
- `VOLTAGE_SAG` (`v_drop`);
- `BRIEF_INTERRUPTIONS` (`v_brief*`);
- `GAP_EXPOSURE` (G);
- `SEASONAL` (`s_ly`).

**Suggested inspection** (PROPOSED wording): check the LT supply serving the premises, including the DT loading,
LT fuses and joints, and voltage at the DT and the premises.

### A9. Metrics

Every method gets every metric, on the new-problem list (primary) and the full list (secondary).

| Metric | Definition |
|---|---|
| Precision@K (P@K) | Pooled: Σ true positives ÷ Σ picks with a known label |
| Recall@K | Σ true positives ÷ Σ positives with a known label |
| Prevalence | Positives ÷ location-weeks with a known label |
| AUPRC | Average precision over all population location-weeks with a known label (`sklearn.metrics.average_precision_score`), shown next to prevalence |
| Severe recall | Severe positives picked ÷ severe positives |
| False alerts | (Picks with a known label − true positives) ÷ location-weeks with a known label × 100 (per 100 location-weeks) |
| Brier and BSS | Brier score. BSS = 1 − Brier ÷ Brier of the training prevalence. Calibration slope and intercept come from a logistic recalibration on logit p |
| Lead time | For each true positive, the hours from `as_of` to its first evening interruption: median, 10th and 90th percentiles, and the share at 48 hours or more (enough time to inspect) |
| Earliness | Consecutive weeks on the method's list before the positive week |
| Decision value | Visits per confirmed finding = 1 ÷ P@K. Extra confirmed findings per 100 visits = 100 × ΔP@K. Visits per severe event found. These are in visits, so no rupee value is assumed |
| Subgroups | ESMI Category (rural, town, mega city), state (Maharashtra or other) and connection type. Track S: area type, region and coverage tercile. Each is reported only where the subgroup has at least 30 positives in the population |
| Abstention | Rates of every code in A5 and A8 |

### A10. Statistics

- **Track P.** A location-cluster bootstrap: locations are resampled with replacement and each method's true
  positives and scored picks are added up for the resampled set. B = 2000, with a 95% percentile interval.
- **Track S.** One statistic per seed, the mean over seeds, and a 95% seed-level percentile bootstrap (B = 2000).
- **Random generators.** `numpy.random.default_rng`, seeded from SHA-256 of a fixed text label for each use.
- **No interim looks.** The holdout runs once per track. There is no stopping rule because there is no repeated
  testing. The primary comparisons are fixed above; everything else is descriptive.

**Three-way verdict, for a difference Δ with interval [lo, hi] and threshold τ:**
- PASS if mean ≥ τ and lo > 0;
- FAIL if hi < τ;
- INCONCLUSIVE otherwise.

**The minimum practical effect for P@K is τ = 0.05** (5 more confirmed findings per 100 inspections):
- **Practice.** An engineer would not change how a list is made for a smaller gain. At the registered budget
  (about 10 visits a week for 200 eligible locations) it is about one extra true finding every two weeks.
- **Relative size (ASSUMED).** If event history finds positives at 0.2–0.4 precision among quiet locations,
  0.05 is a 12–25% relative gain.
- **Detectability (ASSUMED).** About 78 holdout weeks of about 10 picks each should give an interval half-width of
  roughly 0.02–0.04, so a real effect of this size is detectable.

### A11. Splits

**Track P (ESMI):**
- **Data:** from the first available day (the description says November 2014) to 2019-06-30. Early weeks without 84
  days of history are excluded by `SHORT_HISTORY`.
- **Development:** `as_of` dates from 2015-01-19 to 2017-12-18 (153 weeks).
  - The inner-validation weeks are the last 26 of these (2017-06-26 to 2017-12-18).
  - H\* is chosen on them, with H-LR fitted on the earlier development weeks.
  - All fitted methods are then refitted on the whole development period.
- **Unused:** the week from 2017-12-25.
- **Holdout:** `as_of` dates from 2018-01-01 to 2019-06-24 (78 weeks). Every holdout label lies after every
  training label.
- **Location groups.** Group B holds the locations whose SHA-256 (of the normalised name, UTF-8) begins with a byte
  below 77, about 30%.
  - B is never used for training.
  - The primary result covers all locations, and B alone is reported as an asset-group check.

**Track S (each world: 160 locations, 728 days, day 0 a Monday):**
- weeks 0–12: burn-in;
- training `as_of` weeks 13–55, of which inner validation is weeks 46–55;
- weeks 56–59: unused;
- evaluation weeks 60–103.

The location groups follow the same SHA-256 rule on the synthetic location key.

### A12. The Track P run, frozen now and run once later

1. **Owner action** (`12`): download ESMI version 2.0 from Harvard Dataverse into `dataverse_files/`, through the
   dataset page and its terms. Optionally, download the IEX file in a browser into `data/iex/raw/`.
2. **Audit step:**
   - check every file against the registered identity (`03` §5);
   - check the schema (A3 columns) and refuse unknown layouts;
   - write a SHA-256 manifest and a quality report through `lab.safe_io`.
3. **Confirmatory step** (one run):
   - it refuses if a published Track P summary exists, if the code fingerprint differs from the one registered in
     Part B, or if the working tree is dirty;
   - it builds the daily table, runs A5–A10 exactly, and writes a run directory with a manifest;
   - publishing its slim summary is a separate command.
4. **If ESMI turns out unusable** (for example, fewer than 30 positives in the holdout Q population, or files that
   cannot be parsed), the run reports that and makes no claim.

### A13. Track S worlds (SYNTHETIC; every parameter ASSUMED)

These apply to every world type:

| Item | Value |
|---|---|
| Attributes | Area: urban 0.6 or rural 0.4. Region: "MH" 0.4 or "other" 0.6. Connection: domestic 0.8 or non-domestic 0.2. Low mapping confidence with probability 0.1 |
| Base evening hazard | Probability of at least one evening interruption a day: lognormal with median 0.025 (urban) or 0.07 (rural) and σ = 0.9, capped at 0.5. Seasonal factor: ×1.6 in months 5–8 (monsoon-like), ×1.3 in months 3–4, otherwise ×1. A synthetic month is a twelfth of a 364-day year |
| Other hours | Sustained interruptions outside E: Poisson with mean 5 × the evening hazard × the seasonal factor (the same hourly rate over 20 hours) |
| Roster | 30% of rural locations. Each day, with probability 0.6, a 60–120 minute interruption starting at 19:00 |
| Brief interruptions | Poisson, 0.2 (urban) or 0.5 (rural) a day |
| Evening voltage | Location mean V0: N(228, 5) urban, N(214, 8) rural. Day mean = V0 − sag + N(0, 3). Minute spread 7 V. Low-voltage share = Φ((204.5 − day mean) ÷ 7) |
| Coverage | Offline spells start with probability 1/150 a day and last 1–15 days. Partial days (probability 0.04) have 40–95% coverage. 10% of locations retire on a uniform day in [365, 728) |
| Latency | 1 day; with probability 0.08, a further 1–4 days |
| Episodes | Start with rate 1/250 per location-day and do not overlap. Precursor phase 7–21 days, then fault phase 14–35 days. During the fault phase, the evening hazard is multiplied by m ~ U(4, 10) and other hours by m/2 |
| System stress | Daily evening stress share s = expit(z + μ(month)), where z is AR(1) with φ = 0.92 and innovation standard deviation 0.39. μ is higher in months 3–4 and 9 |

The world types differ in how precursors and stress behave:

| Type | Precursor | Gap effect |
|---|---|---|
| **I** (informative) | Sag ramps from 0 to Δ ~ U(8, 18) V over the precursor phase and holds through the fault phase. Brief interruption rate × (1 + 2 × progress) in the precursor phase, ×3 in the fault phase | None |
| **N** (null) | The same sag and brief-interruption shapes, from an independent decoy process with the same rates that is never followed by a fault. Real fault phases have no precursor | None |
| **G** (gap) | As I | 40% of locations exposed: evening hazard × (1 + 2.5 s) |
| **IW** (weak) | Δ ~ U(2, 6) V; brief rate × (1 + 0.5 × progress) | None |

**Calibration** (seeds 970001–970010, type I; descriptive targets set now):
- Q_w as a share of E_w: 0.35–0.70.
- Next-week prevalence in Q: 0.04–0.20.
- Next-week prevalence in E: 0.15–0.55.
- If a target is missed, only the two base-hazard medians may change, on calibration seeds only, before any
  development run. The change is recorded in Part B.

**Seeds** (970000–979999 is unused on every ref and in every run directory: `03`, Gate 2 search):

| Range | Purpose | World types |
|---|---|---|
| 970001–970010 | Calibration | I |
| 971001–971040 | Development | By seed order: I, N, G, IW repeating (10 of each) |
| 975001–975004 | Demonstration (the workbench) | I, N, G, IW |
| 979001–979060 | **Holdout: run once** | I, N, G, IW repeating (15 of each) |

### A14. Gates and verdicts

All gates use the new-problem list and the three-way rule of A10.

**Track S (holdout seeds 979001–979060):**

| Gate | World | Statistic | Rule |
|---|---|---|---|
| S-1 recovery | I | ΔP@K (M − H\*) | τ = 0.05 |
| S-2a no false gain | N | ΔP@K (M − H\*) | PASS if hi < 0.05. FAIL if mean ≥ 0.05 and lo > 0. INCONCLUSIVE otherwise |
| S-2b safe deployment | N | ΔP@K (system policy − H\*) | Non-inferiority, margin 0.02: PASS if lo > −0.02, FAIL if hi < −0.02, INCONCLUSIVE otherwise |
| S-3a gap value | G | ΔP@K (MG − M) | τ = 0.03 |
| S-3b no spurious gap value | I | ΔP@K (MG − M) | PASS if hi < 0.03, otherwise FAIL |
| S-4 calibration | I | BSS(M) and calibration slope | PASS if BSS lo > 0 and the mean slope is in [0.8, 1.25] |
| S-5 leakage control | All | ΔP@K (M fitted on labels permuted within weeks − R) | PASS if hi < 0.03. A deterministic future-perturbation unit test must also pass |
| S-6 exclusion integrity | All | Excluded location-weeks on any list; decisions without a code | Exact: both must be 0 |
| S-7 weak signal | IW | ΔP@K (M − H\*) | Descriptive only |

**Track S verdict.** "The method behaves as designed on synthetic known truth" only if S-1, S-2a, S-2b, S-3a,
S-3b, S-4, S-5 and S-6 all PASS. Any other result names the gate that failed.

**Track P (ESMI holdout, run once):**

| Gate | Statistic | Rule |
|---|---|---|
| **P-1 primary** | ΔP@K (M − H\*), new-problem list | τ = 0.05 |
| P-2 calibration | BSS(M) | PASS if lo > 0, FAIL if hi < 0, INCONCLUSIVE otherwise |
| P-3 severe events | Severe recall (M − H\*) | Non-inferiority, margin 0.05: PASS if lo > −0.05, FAIL if hi < −0.05, INCONCLUSIVE otherwise |

**Descriptive, with intervals:**
- the full list;
- evening against all-hours: the Δ for M against the Δ for M-all, and the difference between them;
- MG, Full, HG-LR and G-LR (only if the IEX file is given);
- V-LR, Vrule, S and HS-LR;
- subgroups, lead time and earliness;
- group B alone;
- sensitivities: L = 3, K at 2.5% and 10%, and no supply at 0 V only.

**Track P verdict:**
- **"Supported at the monitored locations"** if P-1 and P-2 PASS and P-3 does not FAIL.
- **"Not supported"** if P-1 FAILS.
- **"Not shown"** otherwise.

A gap-specific claim additionally needs the evening-minus-all-hours difference to have lo > 0. Without it, the
renewable-gap framing is reported as context only.

### A15. What each outcome means for the product

| Outcome | Meaning |
|---|---|
| Track S verdict holds and P-1 PASS | Consumer-end voltage data adds early-warning value beyond history at monitored premises. The next step is a utility shadow trial on real smart-meter voltage data (`09`) |
| Track S holds, P-1 FAIL | The method works when a signal exists, but ESMI shows no such signal beyond history. Recommend event history plus data-quality evidence (Task C) as the product, and stop predictive development |
| Track S holds, P-1 not run (no data) | The real-data answer is not yet known. Nothing beyond the synthetic method evidence may be claimed |
| S-2 fails | The method can invent value, so no real-data result could be trusted. Fix and re-register before any Track P run |

### A16. Fixed now, and what development may change

- **Fixed now:** every value in A2–A15.
- **What development may do** (Gate 7, seeds 971001–971040, plus calibration on 970001–970010):
  - fix bugs;
  - calibrate the base hazard to the A13 targets;
  - add tests.
- **Anything else needs an erratum.** It is recorded in Part B before the freeze, with its reason, and the Part A
  text is kept.
- **The holdout seeds** are generated only by the frozen holdout command, after the Part B registration is pushed.

## Part B — registered after calibration and development, before any holdout seed was generated (2026-12-23)

Part A above is unchanged. This part records what calibration and development did, what they found, every change
and clarification, and the frozen code. **No holdout seed (979001–979060) has been generated or run by anyone** when
this part is committed. The holdout runs once, from the commit that contains this part, after it is pushed.

Evidence classes: every number in this part is **SYNTHETIC** (Track S known-truth worlds, every parameter ASSUMED).
Track P (ESMI, REAL PUBLIC DATA) has not run; the owner has not downloaded the files (`12`).

### B1. Calibration (A13)

- **Seeds and data:** calibration seeds 970001–970010 (type I). Decision-time sets and labels only; no method ran.
- **Registered medians** (urban 0.025, rural 0.07) missed one target:

| Medians (urban, rural) | Multiplier | Q share of E (target 0.35–0.70) | Prevalence in Q (0.04–0.20) | Prevalence in E (0.15–0.55) | All targets |
|---|---|---|---|---|---|
| 0.025, 0.07 (registered) | ×1.0 | 0.280 | 0.170 | 0.383 | no |
| 0.0225, 0.063 | ×0.9 | 0.301 | 0.163 | 0.358 | no |
| 0.020, 0.056 | ×0.8 | 0.325 | 0.158 | 0.338 | no |
| **0.0175, 0.049** | **×0.7** | **0.357** | **0.146** | **0.309** | **yes** |

- **Chosen:** urban 0.0175, rural 0.049 (`BASE_HAZARD_MEDIAN` in `src/urjasetu/di/config.py`; the registered values
  stay in the code as `REGISTERED_BASE_HAZARD_MEDIAN`). Only the two medians changed, on calibration seeds only,
  before any development run, as A13 allows.
- **Runs** (git-ignored): `runs/di/20261223T174450Z-94af938d` (first run, earlier code); the re-run on the frozen
  code, `runs/di/20261223T181128Z-5bfd0324`, reproduces the identical search history. The published summary is
  `docs/phase5/results/di_calibration.json`.

### B2. Process notes (disclosed)

- **P1. One development seed was looked at before calibration.** While checking the world generator, a smoke run on
  development seed 971001 printed its decision-time statistics with the registered medians. No method ran and no
  P@K was seen. The figures (recomputed deterministically for this record): E 123.9 locations a week, Q 38.3, Q share
  0.309, next-week prevalence 0.169 in Q and 0.346 in E; exclusion-code rates per location-week STALE 0.070,
  INCOMPLETE 0.081, SHORT_HISTORY 0.026, MAPPING_UNCERTAIN 0.081, ROSTER_PATTERN 0.082. Calibration then used only
  970001–970010, as registered. Impact: none on the calibration decision; recorded because A13 reserves development
  seeds for development.
- **P2. Smoke tests on unregistered seeds.** Before calibration, the whole pipeline ran on seeds 101–104 (one world of
  each type; outside every Phase 5 range) with the registered medians, to test the code. P@K differences on the
  new-problem list:

| Seed (type) | M − H\* | MG − M | System − H\* | Q share |
|---|---|---|---|---|
| 101 (I) | 0.065 | 0.032 | 0.044 | 0.287 |
| 102 (N) | 0.001 | 0.005 | 0.004 | 0.282 |
| 103 (G) | 0.053 | −0.007 | 0.053 | 0.210 |
| 104 (IW) | 0.033 | −0.029 | 0.029 | 0.296 |

  Seed 101 in detail: H\* = H-LR on both lists; P@K M 0.360, H-LR 0.295, MG 0.391, R 0.137, Oracle 0.773; BSS(M)
  0.075, slope 0.858; 22.7% of weeks deferred. These runs led to erratum E1 and to the Oracle and RENAMED fixes (C12,
  C11). They changed no threshold.

### B3. Errata

**E1. S-5 permutes labels across all training rows (before calibration, from the smoke tests).**
- *Registered (A14):* "M fitted on labels permuted within weeks − R".
- *Problem:* permuting within each week keeps the between-week link. Weeks with many interruptions (the season) keep
  their many positive labels, and inputs that follow the season (for example `h_all28`) still predict them, so a
  model can show skill without any leakage.
- *Seen:* on smoke seed 101 the first within-week draw was +0.085 above R. After the two variants got separate random
  streams (`rng_for("di-5.0", "S-5", variant, name)`), seeds 101–104 gave within-week −0.006, +0.089, −0.002 and
  +0.022, and all-rows −0.055, −0.008, −0.008 and +0.014.
- *Change:* the gate statistic is M fitted on labels permuted across **all** training rows, minus R. The
  within-week version is still computed and reported, as descriptive only. The rule (PASS if hi < 0.03) and the
  required future-perturbation unit test are unchanged.

**E2. A descriptive no-label null for S-5 (from development; the gate is unchanged).**
- *Found:* in development the S-5 statistic is +0.023 [+0.004, +0.043], so S-5 FAILS.
- *Diagnosis* (run `runs/di/20261223T181016Z-b31e2ca8`, development seeds only, B6): a ranking fitted without label
  information still beats a random order on average. Mean P@K above the prevalence, over the 40 worlds:
  - the gate's own draw: +0.023 (from −0.083 to +0.177 across worlds);
  - the same draw with its coefficients negated: +0.052;
  - 20 further permutations per world: +0.028;
  - 100 random directions in M's standardised input space: +0.034 (standard deviation 0.07 within a world).
- *Explanation:* risk is skewed. A ranking along a direction that happens to follow risk picks up the high-risk tail,
  which gains a lot. One that runs against risk picks low-risk locations, which loses little, because most locations
  are already near the bottom. So the average over directions is above the prevalence, and the draw and its negation
  are both above it. This is not leakage. The future-perturbation test checks directly that nothing after the latest
  usable day reaches a decision input, and it passes.
- *Change (descriptive only):*
  - every world also reports the mean P@K of 20 further all-rows permutations, the **no-label null**;
  - `gate.json` reports, next to S-5, the seed bootstrap of the null and of (S-5 statistic − null).
  - S-5's rule and verdict are applied exactly as registered (with E1).
- *Interpretation declared now, before the holdout:*
  - If S-5 FAILS and the interval of (statistic − null) contains 0, the report gives the FAIL as registered and adds
    that it matches the no-label null, so it is not evidence of leakage. It never turns the FAIL into a PASS.
  - If (statistic − null) has lo > 0, that is treated as possible leakage, and no Track P run may follow until it is
    explained.
- *Development values* (`gate.json` of the B5 run; this null comes from its own random streams and is measured
  against R, so it differs slightly from the diagnostic +0.028): null +0.026 [+0.022, +0.030]; statistic − null
  −0.002 [−0.023, +0.019].

### B4. Clarifications (where Part A was silent; no registered value changes)

| # | Clarification |
|---|---|
| C1 | Hazard arithmetic: a registered daily probability h0 becomes a rate λ0 = −ln(1 − h0). The seasonal, fault and gap multipliers act on the rate, and the day's probability of at least one random evening interruption is 1 − exp(−λ), so it never exceeds 1 |
| C2 | μ(month) = 0 in months 3, 4 and 9, and −1 in every other month ("higher in months 3–4 and 9") |
| C3 | A stressed evening in Track S is s ≥ 0.5 (Track P: at least 2 of 4 hours, as registered) |
| C4 | A random evening interruption starts uniformly in 18:00–21:59 and lasts 16 minutes plus an exponential with mean 44 minutes, rounded. Minutes after 21:59 do not count in E |
| C5 | In the fault phase the brief-interruption rate holds the precursor ramp's final value: × 3 in I, N (decoys) and G, as registered, and × 1.5 in IW, for which A13 gave only the ramp |
| C6 | Partial-coverage days keep each event with probability equal to the day's coverage share, instead of placing the gap in time. Known minutes = coverage × 1,440; evening known minutes = coverage × 240 |
| C7 | A roster interruption and a random one on the same evening merge where they overlap: one interruption, the union of their minutes |
| C8 | ROSTER_PATTERN: the hour of the first evening interruption on each of the last 28 evening-observed days, searched within W84. Flagged if one hour (18, 19, 20 or 21) occurs on at least 14 of them |
| C9 | ESMI reader: a (location, day, hour) row repeated identically is DUPLICATE and kept once. Repeated with different minutes it is CONFLICT and the hour is unknown. Across files: an identical day is DUPLICATE; a different one is CONFLICT and the whole day is unknown |
| C10 | FLATLINE marks every day touched by a run of at least 600 identical supplied minutes. Those days are neither observed nor evening-observed |
| C11 | RENAMED marks rows whose raw name differs from that location's most common raw name (names that normalise to the same key) |
| C12 | Oracle order: known positives, then unknown labels (score 0.5), then known negatives, so it bounds P@K from above |
| C13 | A fitted method drops inputs with no training variation. With one class or no usable input it is the constant training prevalence, ordered by the hash tie-break |
| C14 | Earliness counts consecutive earlier evaluation weeks on the same list (inner weeks are not counted) |
| C15 | Coverage tercile: terciles of locations by their share of evening-observed days over the whole period |
| C16 | A listed location with no positive input contribution gets the reason code NO_DOMINANT_FACTOR |
| C17 | `stale_days` is capped at 84 when no minute is known in W84 |
| C18 | The P10–P90 band refits M on 50 location-cluster bootstrap resamples of the group-A training rows |
| C19 | Calibration search order: × 0.9, 0.8, 0.7, 0.6, 0.5, then 1.1, 1.25, 1.5 on both medians; the first that meets every target is chosen |

### B5. Development results (seeds 971001–971040, the frozen code)

Run `runs/di/20261223T181054Z-9170e6ec` (fingerprint `76b5d949c83a8e03`, config `412383071d966cf9`, 6.4 s on 8
workers; published as `docs/phase5/results/di_dev_summary.json`). Development verdicts, new-problem list, 95%
seed-level bootstrap intervals:

| Gate | Worlds | Statistic | Mean [95% interval] | Development verdict |
|---|---|---|---|---|
| S-1 recovery | 10 I | ΔP@K (M − H\*) | 0.039 [0.026, 0.051] | INCONCLUSIVE (mean below 0.05) |
| S-2a no false gain | 10 N | ΔP@K (M − H\*) | 0.018 [−0.002, 0.046] | PASS |
| S-2b safe deployment | 10 N | ΔP@K (system − H\*) | 0.010 [−0.005, 0.031] | PASS |
| S-3a gap value | 10 G | ΔP@K (MG − M) | −0.004 [−0.010, 0.001] | FAIL |
| S-3b no spurious gap value | 10 I | ΔP@K (MG − M) | −0.002 [−0.007, 0.002] | PASS |
| S-4 calibration | 10 I | BSS(M); mean slope | 0.078 [0.073, 0.082]; 1.025 | PASS |
| S-5 leakage control | 40 | ΔP@K (M on permuted labels − R) | 0.023 [0.004, 0.043] | FAIL (no-label null 0.026 [0.022, 0.030]) |
| S-6 exclusion integrity | 40 | Excluded on a list; decisions without a code | 0 and 0 | PASS |
| S-7 weak signal | 10 IW | ΔP@K (M − H\*) | 0.004 [−0.009, 0.020] | DESCRIPTIVE |

Development Track S verdict: **"Not shown on synthetic known truth: S-1 INCONCLUSIVE, S-3a FAIL, S-5 FAIL"**.

Mean P@K on the new-problem list (budget K = 5% of eligible locations). The values are the published summary's
4-decimal values, rounded half up to 3 decimals:

| World type | Prevalence in Q | R | H\* (event history) | M (UrjaSetu) | System policy | MG | Oracle | Weeks deferred |
|---|---|---|---|---|---|---|---|---|
| I | 0.153 | 0.157 | 0.313 | 0.352 | 0.338 | 0.349 | 0.924 | 27.5% |
| N | 0.153 | 0.140 | 0.289 | 0.307 | 0.299 | 0.294 | 0.913 | 60.0% |
| G | 0.169 | 0.164 | 0.299 | 0.344 | 0.334 | 0.340 | 0.874 | 26.6% |
| IW | 0.154 | 0.154 | 0.313 | 0.317 | 0.316 | 0.312 | 0.905 | 58.9% |

### B6. What development found, and what was not changed

Diagnostics: `python -m urjasetu.di.cli diagnose` (`src/urjasetu/di/diagnose.py`; development seeds only; it reads
the worlds' hidden truth, which no method sees; run `runs/di/20261223T181016Z-b31e2ca8`, 12.2 s).

- **S-1 is not a bug; it is the world's size of signal.** The voltage inputs follow the hidden state. On quiet-set
  rows of I worlds, `v_drop` averages +0.6 V with no episode, −3.9 V in the precursor phase and −11.1 V in the fault
  phase. `v_low7` averages 0.040, 0.086 and 0.206, and brief interruptions 1.8, 3.0 and 5.1 a week. The next-week
  interruption rate is 0.136, 0.291 and 0.394. But precursor and fault rows are only 8.5% of quiet-set rows (I;
  9.5% in G, 9.2% in IW). Most next-week events come from background hazard, which event history already ranks well.
  M's edge over H\* has a lower bound above 0, but its mean (0.039) is below the registered 0.05 and its interval
  reaches 0.051, so the verdict is INCONCLUSIVE.
- **S-3a fails because the registered world gives the gap little ranking value, not because of a code fault.** The
  G world matches A13 (40% exposed, hazard × (1 + 2.5 s)). MG's observable gap inputs are `g_stress7` (system-wide,
  the same for every location), `g_expo84` (a location's evening interruption rate on stressed evenings minus other
  evenings) and their product. Even the **true** exposure flag and its product with `g_stress7`, added to M, raise
  P@K by only +0.009 in G worlds. An exposed location's extra risk already shows in its own evening event history,
  which M uses, so no observable gap input can be expected to add the registered 0.03. This is a substantive
  finding: a system-wide evening stress signal says *when* risk is high, but little about *which* location to inspect.
- **S-5:** see E2.
- **Nothing was changed because of a development result:** not the method, not the inputs, not the worlds, not a
  threshold. The code changes after the first development run (`runs/di/20261223T180315Z-bb306667`, fingerprint
  `da38653b9eaa2850`) were:
  - E2's descriptive output;
  - lint and type-check fixes that only rename variables or add annotations;
  - the dev-only diagnostics command, the workbench label for H\*, and tests.
- **Evidence that results did not move:** the final development run (B5) reproduces every registered gate value of
  the first run exactly: each world's value, every mean, interval and verdict, and every headline P@K. Its
  decision ledger for 971001 has the same 14,080 records; only the recorded config hash, and so the hash chain,
  differs.
- **Expectation, written before the holdout:** with this frozen code the holdout's Track S verdict is likely to be
  "Not shown", naming S-3a and probably S-1 and S-5. That expectation changes no rule.

### B7. Robustness in development (descriptive; not gates)

Each development world re-read with every reading 2 days later (latency 3) and with 25% of location-days lost at
random (inputs and labels both lose them). Means over 10 worlds per type (same diagnostics run):

| Variant | Type | M − H\* | System − H\* | Eligible share | Weeks deferred | Severe recall M / H\* | False alerts per 100 location-weeks M / H\* |
|---|---|---|---|---|---|---|---|
| As generated | I | 0.039 | 0.025 | 0.730 | 27.5% | 0.455 / 0.411 | 9.7 / 10.3 |
| As generated | N | 0.018 | 0.010 | 0.713 | 60.0% | 0.390 / 0.373 | 10.6 / 10.8 |
| As generated | G | 0.045 | 0.035 | 0.722 | 26.6% | 0.587 / 0.426 | 12.2 / 13.0 |
| As generated | IW | 0.004 | 0.003 | 0.710 | 58.9% | 0.431 / 0.376 | 10.5 / 10.6 |
| Latency 3 | I | 0.051 | 0.037 | 0.730 | 21.1% | 0.472 / 0.351 | 9.7 / 10.5 |
| Latency 3 | N | −0.000 | −0.002 | 0.714 | 65.2% | 0.427 / 0.440 | 10.6 / 10.6 |
| Latency 3 | G | 0.043 | 0.034 | 0.722 | 24.6% | 0.559 / 0.396 | 12.2 / 13.0 |
| Latency 3 | IW | 0.027 | 0.021 | 0.711 | 35.5% | 0.455 / 0.361 | 10.3 / 10.7 |
| 25% missing | I | 0.034 | 0.023 | 0.629 | 39.8% | 0.510 / 0.489 | 15.0 / 15.8 |
| 25% missing | N | 0.010 | 0.005 | 0.617 | 60.2% | 0.427 / 0.361 | 16.3 / 16.2 |
| 25% missing | G | 0.025 | 0.015 | 0.623 | 49.1% | 0.495 / 0.461 | 18.2 / 18.9 |
| 25% missing | IW | −0.002 | 0.004 | 0.611 | 69.8% | 0.435 / 0.457 | 15.9 / 16.0 |

- **Urban against rural:** in every world type, as generated, M's edge over event history is larger at urban
  locations: I 0.054 against 0.013, N 0.023 against −0.000, G 0.060 against 0.020, IW 0.019 against −0.017.
- **By coverage tercile:** the edge is larger in the high tercile than the low one in I (0.061 against 0.024), N and
  IW, but not in G (0.039 against 0.044).
- **25% of location-days lost:** the eligible share falls from about 0.72 to about 0.62, and the policy defers more
  often in I, G and IW worlds.
- **No variant or type** puts the system policy more than 0.002 below event history.

### B8. The freeze

- **Fingerprinted code:** the di-5.0 engine modules (`src/urjasetu/di/` `__init__.py`, `config.py`, `seeds.py`,
  `minutes.py`, `esmi.py`, `synth.py`, `features.py`, `methods.py`, `evaluate.py`, `ledger.py`, `experiment.py`,
  `gate.py`) and the shared `src/urjasetu/outage_risk.py` and `src/urjasetu/grid_stress.py`.
- **Registered di-5.0 code fingerprint: `76b5d949c83a8e03`**
- **Config hash:** `412383071d966cf9` (every A2–A14 value, the calibrated medians and E2's permutation count).
- **Not fingerprinted** (may change after the freeze without changing any result): `cli.py`, `api.py`, `report.py`,
  `diagnose.py`, the web view, the Makefile and the docs.
- **The Track S holdout:** `make di-holdout` (`python -m urjasetu.di.cli holdout --confirm-holdout`):
  - seeds 979001–979060 (I, N, G and IW repeating, 15 of each), with ledgers for 979001–979004;
  - once, from the clean commit that contains this Part B, after that commit is pushed;
  - the command refuses on a dirty tree, on code that differs from the fingerprint above, if an earlier holdout run
    exists in `runs/`, or once `docs/phase5/results/di_holdout_summary.json` is published.
- **Track P** is unchanged (A12): `make di-esmi-audit`, then `make di-esmi-confirm` once, after the owner downloads
  ESMI v2.0, under the same fingerprint.

## Part C — registered before any ESMI file was opened, after the Track S holdout (2026-12-24)

Parts A and B above are unchanged, word for word. This part records one erratum (E3, owner action P5-16), one
amendment to A15 (A15b, owner action P5-17), one addition to A12 step 2 (the audit quality gate), the red-team
review of all three, and a new fingerprint for the Track P path. Both owner actions came from the independent red
team (`11` §5, findings 15 and 6) and were authorised by the owner's written mission for this work.

**State when this part is committed:**
- No ESMI file exists in this repository or its working environment, and none has been downloaded, opened or
  inspected for this work. The owner has not yet downloaded ESMI v2.0 (`12` §1).
- The Track S holdout ran once, in Part B's registered state. Its summary is unchanged
  (`results/di_holdout_summary.json`, SHA-256 `bbe511aa3cb02aa6f9df9e2bcf67519c5389f89a334911352dd08e47f420a182`).
- The di-5.0 engine modules are unchanged, byte for byte: `76b5d949c83a8e03` (B8) still reproduces the holdout. A
  test checks both.

Evidence classes: every test and example in this part is **SYNTHETIC** (minute series and files written in the
ESMI layout by `di/synth.py`). The thresholds in C3 are **ASSUMED**. The decision table in C2 is **PROPOSED**
interpretation, written before any result.

### C1. Erratum E3: the Track P minute path is not point-in-time (P5-16)

- *Registered (A2, A5):* "Day d may be used at `as_of` only if `available_time(d) ≤ as_of`". "Decision-time sets:
  no future information".
- *Problem:* the frozen `minutes.daily_from_minutes`, used by `esmi.read_data_file`, classifies a no-supply run by
  its **full** length and credits it to its start day. FLATLINE marks every day a stuck run touches. So the row of
  the latest usable day D could depend on minutes of D + 1, which are not available at `as_of`:
  - a run that starts in the last 15 minutes of D and continues after midnight is sustained or brief depending on
    D + 1;
  - a stuck reading that starts in the last 600 minutes of D is a FLATLINE or not depending on D + 1.
- *Not affected:*
  - the evening fields (a run inside E is classified by 22:15);
  - every day before D, whose next day is also available;
  - the labels (A4), which describe the week after `as_of` and are never decision inputs;
  - Track S, which builds its daily table directly (`synth.py`) and never calls the minute path.
- *Reproduced* (`tests/test_di_pit.py`, SYNTHETIC files; two futures that differ only after the end of D):
  - **a sustained run:** no supply from D 23:50, lasting 10 or 30 minutes. `h_all7`, `h_all28`, `h_all84`,
    `v_brief7` and `v_brief_d` changed at `as_of`;
  - **a stuck reading:** 233 V from D 16:00, lasting 8 or 12 hours. `v_drop`, `cov7` and `ev_cov84` changed.
- *The temporal contract (registered now):*
  - Day d is the half-open interval [d 00:00, d + 1 00:00) IST: minutes 1440 d to 1440 d + 1439.
  - At `as_of`, a location's minutes are usable only for its available days. Every other minute is treated exactly
    as A3 treats an unknown minute: it ends a run, and the run keeps its observed length.
  - So a run that crosses the end of D is **one right-censored event** at `as_of`. It is credited to its start day
    with the length observed up to the cut, and the cut never splits it into two events. Once D + 1 is available,
    the same event has its full length and is still credited to its start day.
  - One carve-out, unchanged from A3: runs are not joined across ESMI files. A run crossing the boundary between
    two files is two runs, in the full table, the cut table and the labels alike.
  - Time fields stay separate: `event_time` is the minute; `available_time` is modelled (the end of day d plus L,
    ASSUMED in A2); `ingested_at` is when the pipeline reads the file (the run manifest). ESMI carries no arrival
    time, so late or re-sent records cannot be identified. A record written late in a file is placed by its event
    time.
- *Change:* a new Track P engine, **di-5.0.1**, in two new modules. No di-5.0 module is edited.
  - `di/pit.py` computes, next to the frozen daily table, a **cut table**: row d is the A3 row computed as if every
    minute after day d were unknown. Only days crossed by a run can differ. For those, row d is recomputed by the
    frozen function on days d − 1 and d.
  - At `as_of(w)` the decision inputs use the **as-of view**: the frozen table for days before D, the cut row for D,
    and no later day. The frozen `features.week_frame` computes every input from that view.
  - Labels use the frozen `features.week_labels` on the full table, as registered in A4.
  - The frozen reader and evaluation are reused unchanged. For the duration of one call, `pit.py` substitutes the
    module-level names they look up (`esmi.daily_from_minutes`, `esmi.read_data_file`, `esmi.merge_files`,
    `evaluate.build_panel`). It refuses if a name is not the frozen function, and always restores it.
  - Only constant latency is supported: L = 1, and L = 3 as the registered sensitivity.
  - `esmi-confirm` now refuses unless the di-5.0.1 fingerprint below matches, and it runs only the di-5.0.1 path.
    The frozen di-5.0 Track P path stays in the code (it is part of the fingerprinted modules) but no command runs
    it.
- *Tests* (`tests/test_di_pit.py`):
  - the frozen path still leaks, on both reproductions, and the di-5.0.1 path does not;
  - boundary runs: before midnight; ending exactly at midnight (16 minutes sustained, 15 brief); crossing by one
    minute; starting at 23:59; starting just after midnight; a missing minute at 23:59;
  - FLATLINE crossing the cut;
  - one event, never two, when a run crosses the cut;
  - the half-open day boundary;
  - evening fields and minute counts never move (daily aggregation tested apart from event detection);
  - a brute-force reference: on random series with runs, flatlines and gaps at every midnight, every cut row d
    equals the frozen row of the series truncated at the end of d;
  - reader flags (DUPLICATE, CONFLICT) kept, and an out-of-order row placed by its event time;
  - L = 1 and L = 3 view boundaries, and refusal of variable latency;
  - a future-perturbation test: every row after D, and day D's full row, changed at random, changes no decision
    input;
  - equivalence: with no run crossing midnight, the di-5.0.1 dataset, panel and whole evaluation equal the frozen
    ones exactly;
  - the substitutions are restored after an error;
  - a sandboxed end-to-end run of `esmi-audit` then `esmi-confirm` on SYNTHETIC files, including the run-once
    refusal (slow test).

### C2. Amendment A15b: what every Track S × Track P outcome means (P5-17)

A15 is kept. It covered "Track S holds" with P-1 PASS, P-1 FAIL or no run, and "S-2 fails". The holdout gave a case
A15 did not cover: **Track S "Not shown" (S-1 INCONCLUSIVE, S-3a FAIL, S-5 FAIL) with S-2a and S-2b PASS**. A15b
registers one outcome for every combination (`src/urjasetu/di/interpret.py`, `decide`). A test enumerates all 273
combinations. Each has a unique code, and an invalid input (for example gate verdicts without a run) raises an
error.

**Track S states** (`track_s_state`, from the published holdout gates; the first rule that applies):

| State | Rule |
|---|---|
| `NOT_RUN` | no published holdout, or any of S-1, S-2a, S-2b, S-3a, S-3b, S-4, S-5, S-6 missing or not a verdict |
| `S2_FAIL` | S-2a or S-2b FAIL |
| `INTEGRITY_FAIL` | S-6 not PASS |
| `LEAKAGE_FLAG` | S-5 FAIL and (statistic − no-label null) lo > 0, or no null comparison (B3, E2) |
| `HOLDS` | S-1, S-2a, S-2b, S-3a, S-3b, S-4, S-5 and S-6 all PASS |
| `NOT_SHOWN_S2_PASS` | otherwise, with S-2a and S-2b PASS. **The published holdout is in this state** (a test checks it) |
| `NOT_SHOWN_S2_INCONCLUSIVE` | otherwise |

**Track P states** (`track_p_state`):
- before a run:
  - `NOT_OBTAINED` (today);
  - `ACCESS_FAILED` (the official route did not give the files);
  - `IDENTITY_MISMATCH`;
  - `SCHEMA_MISMATCH`;
  - the five quality-gate states of C3: `INVALID_TIME`, `EVENTS_UNIDENTIFIABLE`, `QUALITY_FAILED`,
    `INSUFFICIENT_COVERAGE`, `GEOGRAPHY_UNRESOLVED`;
  - `AUDITED` (ready, not run);
- after the run:
  - `RUN_INTEGRITY_FAILED` (an exact integrity counter is not 0);
  - `RUN_UNUSABLE` (fewer than 30 holdout Q positives, A12);
  - `RUN_COMPLETE` with P-1, P-2 and P-3, each PASS, FAIL or INCONCLUSIVE.

**Rules:**
- The A14 Track P verdict is unchanged and is always reported as computed. A15b adds what it means for the
  product and what may be claimed. It never turns a FAIL or INCONCLUSIVE into a PASS.
- A15's first row ("Track S holds and P-1 PASS") is read as "Track S holds and the A14 verdict is Supported", that is
  P-1 and P-2 PASS and P-3 not FAIL. This is stricter than the row's wording, never looser. With P-1 PASS but no
  "Supported" verdict, the outcome is "Not shown".
- Track S `S2_FAIL`, `INTEGRITY_FAIL`, `LEAKAGE_FLAG` or `NOT_RUN`: no Track P result can be trusted. `esmi-confirm`
  refuses, and a result that exists anyway is not reported as evidence (A15, B3 E2).
- Every Track P state before a usable run: **no claim**. Nothing beyond the synthetic method evidence may be
  claimed, and the product stays the event-history and data-quality workbench.
- Only a "Supported" verdict allows a claim, and only the A1 Track P PASS claim, word for word, with Track S
  `HOLDS` or `NOT_SHOWN_S2_PASS`. With `NOT_SHOWN_S2_PASS` it adds: "The synthetic method test did not show every
  property (Track S: not shown)." With `NOT_SHOWN_S2_INCONCLUSIVE` no claim is allowed.
- Product codes: `VOLTAGE_SHADOW_TRIAL` (Track S holds: A15's utility shadow trial), `VOLTAGE_REPLICATION`
  (Track S not shown, S-2 PASS: replicate on independent real data first), `EVENT_HISTORY_WORKBENCH` and `HOLD`. Both
  voltage codes are PROPOSED research directions only.
- **Never claimed under any outcome:** distribution transformers, feeders, causes, prevented outages, other
  periods, other geographies, today's grid, any field or operational benefit. Consumer-premise voltage results are
  never described as DT prediction. `claim_scope` allows only "ESMI monitored locations, 2018-2019"; every other
  target is `NOT_COMPARABLE`.

**The case A15 missed: Track S `NOT_SHOWN_S2_PASS`, after a complete run:**

| P-1 | P-2 | P-3 | A14 verdict | Meaning | Product | Next step |
|---|---|---|---|---|---|---|
| PASS | PASS | PASS or INCONCLUSIVE | Supported at the monitored locations | Real-data evidence of value beyond history at the ESMI premises. Synthetic S-2 showed the method did not invent value where none exists; synthetic recovery at the registered size was not shown, so the evidence rests on the real data | `VOLTAGE_REPLICATION`: voltage-augmented ranking beside event history, **shadow research only** (PROPOSED) | Replicate on an independent real dataset under a new registration before any operational use. A utility shadow trial needs written permission (`09`) |
| PASS | FAIL or INCONCLUSIVE | not FAIL | Not shown | The ranking edge passed, but its probabilities are not shown to be calibrated. No probability or risk score may be shown as validated | Event-history and data-quality workbench | No new claim; any further test is a new registration on new real data, never a re-run |
| PASS | any | FAIL | Not shown | More next-week evening interruptions found, but severe events that history catches were missed: not safe to put ahead of history | Event-history and data-quality workbench | As above |
| FAIL | any | any | Not supported | No practical gain (≥ 0.05 P@K) over the best event-history method at the ESMI premises. Because synthetic recovery was not shown, this does not prove that no voltage signal exists; it shows this method gives no practical gain there | Event-history and data-quality workbench; voltage stays descriptive | Stop predictive development of this method |
| INCONCLUSIVE | any | any | Not shown | Unresolved at this sample size | Event-history and data-quality workbench | As in row 2 |

- With Track S `NOT_SHOWN_S2_INCONCLUSIVE`, a "Supported" verdict is reported as computed. No claim is allowed and no
  product decision rests on it until S-2 is resolved under a new registration.
- **Caveats** (`track_s_caveats`) attach to every outcome:
  - S-1 not PASS: a Track P FAIL or INCONCLUSIVE cannot separate "no signal at the ESMI locations" from "a signal
    this method does not recover";
  - S-3 not PASS: no gap-specific claim (MG, evening against all hours) from either track;
  - S-5 FAIL: it matches the no-label null (E2), so it is not evidence of leakage, but the leakage check is the C1
    future-perturbation tests.
- **The whole table**, every combination with its code, meaning, claim, product and next step, is
  `results/p5_17_decision_table.json` (SHA-256 `4b8e9eb7325e31da0685e769e6695de3a9fe7762ed540a1e79ffe6a96ac42852`). A test checks that it equals the code's output.

### C3. Addition to A12 step 2: the audit quality gate

`esmi-audit` now also runs a quality gate (`interpret.quality_gate`, on `pit.audit_counts`). A failed check means
**no claim and no run**. A check can only refuse a run; it can never create a claim. The checks use only label-free
counts, except Q-E, which reads development-period days only (before 2017-12-25). An IEX file that does not match
its registered SHA-256 makes the state `IDENTITY_MISMATCH`. Thresholds are ASSUMED, fixed
before any ESMI file was available here. The first failing check names the state:

| Check | State if it fails | PASS if |
|---|---|---|
| Q-T time | `INVALID_TIME` | BAD_DATE + BAD_HOUR rows ≤ 1% of named rows, and conflicting hours ≤ 1% of named rows. Files with no row inside the registered window (the July–December 2019 file, whose Hour column is corrupted) are not counted |
| Q-E events | `EVENTS_UNIDENTIFIABLE` | among monitors with 28 or more observed development days, at least 25% have one or more sustained interruptions on those days |
| Q-F quality | `QUALITY_FAILED` | FLATLINE location-days ≤ 10% of location-days with data. IMPLAUSIBLE location-days (one reading above 400 V flags the day) are reported, not gated |
| Q-C coverage | `INSUFFICIENT_COVERAGE` | at least 50 monitors have 84 or more observed days from 2018-01-01 |
| Q-G geography | `GEOGRAPHY_UNRESOLVED` | at least 90% of monitors are in the location file |

The A12 minimum of 30 holdout Q positives is unchanged and is still checked by the run.

### C4. Red-team review of C1–C3 (before the freeze)

Found and fixed before this freeze:
- **Q-T would have failed on a file the protocol already leaves out.** The frozen reader counts bad hours before it
  drops rows by date, so the corrupted July–December 2019 file alone could have tripped Q-T. Q-T now counts only
  files with rows inside the window (a test).
- **`esmi-confirm` could have stopped after the run, without writing it.** With an integrity failure and gate
  verdicts present, `decide` raises. The command now passes the verdicts only for a complete run. Nothing would have
  been written, so the run-once rule would have survived, but the fix would then have needed a new fingerprint.

Checked and kept, with the reason:
- **The coverage tercile** (a descriptive subgroup, `evaluate._subgroup_attrs`) uses the whole period's coverage, as
  in di-5.0. It is never a decision input or a gate.
- **Runs are not joined across files** (A3, frozen; the carve-out in C1). Merging with the frozen C9 rule is done on
  each table separately, so a day present in two files can be CONFLICT in one table and not in the other, in either
  direction. The cut table is the correct as-of value either way; it is not a leak.
- **Substitution is process-global for one call.** It is not thread-safe, and nothing runs Track P concurrently.
  The substituted name is checked before and restored after, including after an error (a test).
- **Speed is measured only on SYNTHETIC files:** 24 monitors over 2015–2019, audit and run in about 45 s. ESMI has
  more monitors, so the real run will take longer; the time is not measured.
- **The decision ledger still says `"engine": "di-5.0"`** in each record, because the record is written by the
  frozen `evaluate.py`. The di-5.0.1 engine and fingerprint are in `run.json`, the manifest's versions and
  `interpretation.json`.

**Independent red-team review** (a separate reviewer, read-only, before the freeze). No leakage found:
- 1,200 adversarial minute series, at both the 131 V and the 0 V threshold: the cut table matched the brute-force
  definition on every one;
- a multi-file fuzz of ESMI-layout files (overlapping and adjacent files, L = 1 and L = 3, CONFLICT hours after D,
  a location appearing only after D): every decision input at `as_of` was identical.

Its findings, all fixed before this freeze:
1. *MAJOR:* `esmi-confirm` read the **oldest** audit, so one failed audit blocked the run for good. It now reads the
   newest (`cli.latest_run`; a test).
2. *MAJOR:* `esmi-confirm` trusted the audit's quality-gate verdict without checking the code that made it. It now
   requires the audit's di-5.0.1 fingerprint to match. It also recomputes the quality counts on the data it builds,
   and refuses unless they pass and equal the audit's.
3. *MINOR:* the C4 sentence on cut-table CONFLICTs was wrong; corrected above.
4. *MINOR:* the "never split" contract needed the file-boundary carve-out; added to C1.
5. *MINOR:* a "Supported" verdict allowed the claim with S-2 INCONCLUSIVE, and a gate file missing S-2 read as
   INCONCLUSIVE. Now no claim is allowed in that state, and a missing gate reads as `NOT_RUN` (blocking).
6. *MINOR:* A15's first row is now read explicitly as A14 "Supported" (C2). The two voltage outcomes have distinct
   product codes.
7. *MINOR:* Q-E's denominator counted monitors with no development data, and Q-F gated on a single implausible
   reading. Both changed (C3).
8. *MINOR:*
   - an IEX mismatch read as a schema problem;
   - `esmi-confirm` did not re-check the IEX file against the audited one;
   - the `QUALITY_FAILED` text mentioned conflicts that Q-F does not count;
   - a test name said "minute level" for a daily-level test.

   All four are fixed. The ledger's engine label is disclosed above.

### C5. The freeze for Track P

- **Fingerprinted (di-5.0.1):** every di-5.0 module of B8, the shared `outage_risk.py` and `grid_stress.py`, then
  `src/urjasetu/di/pit.py` and `src/urjasetu/di/interpret.py`, in that order (`pit.code_fingerprint501`).
- **Registered di-5.0 code fingerprint (unchanged):** `76b5d949c83a8e03`.
- **Registered di-5.0.1 code fingerprint: `03bc056b804f2414`**
- **Not fingerprinted:** `cli.py` (which enforces both fingerprints), `api.py`, `report.py`, `diagnose.py`, the web
  view, the Makefile, the docs and `results/p5_17_decision_table.json` (tested equal to the code).
- **Order of steps:**
  1. this part is committed and pushed to `research/phase5-track-p-validation`, and the remote commit is checked;
  2. only then may the owner's ESMI files be audited (`make di-esmi-audit`);
  3. then `make di-esmi-confirm`, once, from a clean commit that contains this part, under both fingerprints;
  4. publishing the summary is a separate command.
- **Refusals:** `esmi-confirm` refuses:
  - on a dirty tree, or on either fingerprint mismatch;
  - on a blocking Track S state;
  - unless the newest audit was made by this di-5.0.1 code and is in state `AUDITED`;
  - on ESMI or IEX files that differ from the audited files;
  - if the quality counts it recomputes do not pass or differ from the audit's;
  - if a Track P run exists, or once a Track P summary is published.
