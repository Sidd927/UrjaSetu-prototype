# 07 — Results and decision value (Phase 5)

_Every result in this document is **SYNTHETIC**: the protocol-v5 Track S holdout of the di-5.0 engine on 60
known-truth worlds (world-v5.0, every parameter ASSUMED; `05` A13). It is a test of whether the method behaves as
designed. It is not an accuracy figure, and no ESMI or utility data is in it. **No REAL PUBLIC DATA result exists**:
Track P (ESMI) has not run because the owner has not yet downloaded the files (§13). No inspection was proposed to
anyone, and none happened. No figure from Phase 2, 3 or 4, or from Stage 5M, appears here or is compared with these._

**Identity of every figure below** unless a row says otherwise:

| Item | Value |
|---|---|
| Engine, protocol, world | di-5.0, protocol-v5, world-v5.0; code fingerprint `76b5d949c83a8e03`, config hash `412383071d966cf9` |
| Run | `runs/di/20261223T213342Z-dcad7b09` (git-ignored), `make di-holdout`, once, 9.0 s, from the clean registered commit `31b21e6` |
| Manifest SHA-256 | `1b7240006e989c40fbfe633e283f72007410450f8276dae0da77ef44e42c59ad` (verified before publication) |
| Published summary | `docs/phase5/results/di_holdout_summary.json` |
| Seeds | 979001–979060: 15 worlds each of I (informative precursor), N (null), G (gap-driven) and IW (weak precursor), 160 locations, 44 evaluation weeks (60–103) |
| Decision | Each Monday 00:00, rank the **new-problem list**: eligible locations with no recent evening interruption. Pick K = ceil(5% of eligible) locations for a PROPOSED preventive inspection |
| Outcome | An evening interruption at the location in the 7 days after as_of: a sustained no-supply run (16 minutes or more) with at least one minute in 18:00–21:59 (`05` A3). Severe means at least 120 sustained evening minutes in the week |
| Unit | Precision at the budget (P@K), the share of picks with a known label that had the outcome. "Per 100 inspections" is 100 × P@K |
| Statistics | Means over worlds, with 95% seed-level bootstrap intervals (B = 2000). Gate rows use the gate's own interval; rows marked *descriptive* use their own random streams, computed after the holdout from `results.json` only (`results/di_holdout_descriptive.json`), and are never gates |

Method names follow `05` A7.
- **H\*** is the event-history method that a fixed rule picks per world, on the inner weeks.
- **H-LR** is the history-only logistic model.
- **M** is UrjaSetu: history (H) plus consumer-end supply-quality signals (V).
- **MG** is M plus the evening-gap inputs (G).
- **system** is the deployed policy: M, unless it defers to history.
- **R** is a random order. **Oracle** knows the outcome; it is a check on the method only.

## 1. The answer

> **Can UrjaSetu provide an earlier, more useful and more defensible signal than a utility's existing event history
> and simple engineering methods — and can that signal improve a real operational decision relevant to
> renewable-gap reliability?**
>
> **Not shown.** The registered test on synthetic known truth did not pass. There is no real-data result, no
> measured decision and no gap-specific value.

| Part of the question | What the evidence says | Class |
|---|---|---|
| Earlier | **No.** Lead time is set by the weekly cadence, not by the method. For every method except the Oracle, random order included, the mean of the per-world median lead times is 77–94 hours from the Monday list to the first evening interruption, and about two-thirds of finds come at 48 hours or more (§5.4). M's finds had been on its list for fewer earlier weeks than H\*'s in I, G and IW, though not in N (§5.4) | SYNTHETIC |
| More useful | **Not shown.** In worlds with a planted precursor, M found 4.8 more next-week evening interruptions per 100 inspections than H\* [3.7, 5.9], against a registered threshold of 5: INCONCLUSIVE (S-1). Against the history-only model H-LR the edge is 4.1 [3.1, 5.1] (descriptive, §6) | SYNTHETIC |
| No false value | **Shown.** In null worlds M did not claim a material gain (S-2a PASS), and the deployed policy did no worse than event history (S-2b PASS) | SYNTHETIC |
| More defensible | **The process is; the claim is not.** The protocol was registered, the code frozen and the holdout run once. The ledger is append-only, the exclusion and list-size invariants hold in code (S-6 PASS, a code check) and the policy abstains. But S-5 FAILS as registered. It matches the no-label null declared before the holdout, so the FAIL is not evidence of leakage, but S-5 cannot show that no input leaks either. The direct check is a narrow unit test (§10) | SYNTHETIC |
| A real operational decision | **Not tested.** No utility data, no inspection and no outcome measurement. Precision at a budget is a decision metric only under the assumption that each "finding" has an inspectable cause (§5.5) | — |
| Relevant to the renewable gap | **No value shown.** Adding the evening-gap inputs changed precision by +0.03 per 100 [−0.6, +0.7] in gap-driven worlds, against a registered 3 (S-3a FAIL). The gap says *when* risk is high, not *which* location to inspect (§7) | SYNTHETIC |

**Recommended direction** (PROPOSED; §14): an evening-reliability evidence workbench built on event history. It
attributes interruptions, separating evening-gap curtailment and under-frequency trips from equipment faults. It
checks data quality and consumer-to-DT mapping, and it abstains openly. The consumer-end predictive layer stays
behind the Track P gate. Before that gate can run, a point-in-time fix to the ESMI minute processing and the
reading of a Track P result must be registered (§13). Then it needs the owner's ESMI download and two commands
(`12` §1).

## 2. What was run

All are SYNTHETIC; every run directory is git-ignored and has a `MANIFEST.json`. "Manifest" is the first 16 hex
digits of the SHA-256 of that file.

| Run | Purpose | Seeds | Directory | Manifest | Code | Used for |
|---|---|---|---|---|---|---|
| First calibration | Base-hazard search | 970001–970010 | `runs/di/20261223T174450Z-94af938d` | `e3adf38c8b9445ff` | Fingerprint `6981d2311e22667b` (working tree on `cf9c01e`) | Superseded by the re-run below (`05` B1) |
| First development | Track S, development | 971001–971040 | `runs/di/20261223T180315Z-bb306667` | `eccdbc6a58fa1f9b` | Fingerprint `da38653b9eaa2850` (working tree on `cf9c01e`) | Shows that later changes moved no result (`05` B6) |
| Diagnostics | Hidden-truth diagnostics, development only | 971001–971040 | `runs/di/20261223T181016Z-b31e2ca8` | `6da7a7463f090c5b` | `76b5d949c83a8e03` (working tree on `cf9c01e`) | `05` B6, B7; never a gate |
| Final development | Track S, development | 971001–971040 | `runs/di/20261223T181054Z-9170e6ec` | `b884e59cbc261d62` | `76b5d949c83a8e03` (working tree on `cf9c01e`) | `05` B5; `results/di_dev_summary.json` |
| Calibration re-run | Base-hazard search | 970001–970010 | `runs/di/20261223T181128Z-5bfd0324` | `f0017113e25c8afc` | `76b5d949c83a8e03` (working tree on `cf9c01e`) | `05` B1; `results/di_calibration.json` |
| **Holdout** | **Track S, once** | **979001–979060** | **`runs/di/20261223T213342Z-dcad7b09`** | **`1b7240006e989c40`** | **`76b5d949c83a8e03`, clean `31b21e6`** | **This document; `results/di_holdout_summary.json`** |
| Track P | ESMI, once | — | — | — | — | Not run (§13) |

The Part B registration (`05` Part B, the frozen fingerprint and the holdout command) was committed and pushed as
`31b21e6` before any holdout seed was generated. The holdout summary was published in `06eb1ee`.

## 3. The registered gates, applied once

The rules are `05` A14, with erratum E1 for S-5 (`05` B3). Three-way rule (A10): PASS if the mean is at least τ and
the interval's lower end is above 0; FAIL if the upper end is below τ; INCONCLUSIVE otherwise.

| Gate | Worlds | Statistic | Rule | Mean | 95% interval | n | Verdict |
|---|---|---|---|---|---|---|---|
| S-1 recovery | I | ΔP@K, M − H\* | τ = 0.05 | 0.0479 | [0.0369, 0.0590] | 15 | **INCONCLUSIVE** |
| S-2a no false gain | N | ΔP@K, M − H\* | PASS if hi < 0.05 | 0.0203 | [0.0068, 0.0354] | 15 | PASS |
| S-2b safe deployment | N | ΔP@K, system − H\* | Non-inferiority, margin 0.02 | 0.0090 | [−0.0012, 0.0203] | 15 | PASS |
| S-3a gap value | G | ΔP@K, MG − M | τ = 0.03 | 0.0003 | [−0.0064, 0.0072] | 15 | **FAIL** |
| S-3b no spurious gap value | I | ΔP@K, MG − M | PASS if hi < 0.03 | −0.0030 | [−0.0072, 0.0008] | 15 | PASS |
| S-4 calibration | I | BSS(M); mean calibration slope | BSS lo > 0 and slope in [0.8, 1.25] | BSS 0.0742; slope 0.874 | BSS [0.0654, 0.0842] | 15 | PASS |
| S-5 leakage control | All | ΔP@K, M fitted on labels permuted across all training rows − R | PASS if hi < 0.03 | 0.0320 | [0.0197, 0.0438] | 60 | **FAIL** |
| S-6 exclusion integrity | All | Excluded location-weeks on a list; decisions without a code; list-size errors | Exact: all 0 | 0; 0; 0 | — | 60 | PASS |
| S-7 weak signal | IW | ΔP@K, M − H\* | Descriptive only | 0.0162 | [0.0024, 0.0305] | 15 | DESCRIPTIVE |

**Track S verdict, as computed by the frozen code:** "Not shown on synthetic known truth: S-1 INCONCLUSIVE, S-3a
FAIL, S-5 FAIL". `05` B6 recorded this as the likely outcome before the holdout, naming S-3a and probably S-1 and
S-5. That expectation changed no rule.

Two of the rows need a caveat (found by the independent red team, `11` §5):
- **S-5** subtracts the new-list prevalence, the expected P@K of a random order, where `05` A14 writes "− R". Against
  the realised random order the mean is about 0.031, so the verdict is the same. What S-5 can and cannot show is in
  §10.
- **S-6's counters are zero by construction of the code.** Picks come only from the eligible population, the size
  check reuses the list-size formula, and every decision carries at least the `NO_DOMINANT_FACTOR` code. So S-6 is
  a code-invariant check. It does not test whether an exclusion or abstention was right. The frozen rule text in
  `gate.json` reads "exact: both 0" although three counters are checked.

## 4. Precision at the budget, new-problem list

Mean P@K over 15 holdout worlds per type. The budget averages 6.1–6.2 picks a week from 113–116 eligible locations,
of which 36–42 are on the new-problem list (`results.json` sizes).

| Method | I | N | G | IW |
|---|---|---|---|---|
| R (random order) | 0.147 | 0.155 | 0.161 | 0.161 |
| Hrec (most recent interruption) | 0.205 | 0.214 | 0.228 | 0.222 |
| H84 (84-day evening count) | 0.246 | 0.252 | 0.265 | 0.255 |
| Hall28 (28-day all-hours count) | 0.288 | 0.287 | 0.296 | 0.302 |
| H-LR (history-only model) | 0.300 | 0.298 | 0.294 | 0.312 |
| **H\*** (event history, rule-chosen) | **0.293** | **0.279** | **0.288** | **0.306** |
| Vrule (voltage rule alone) | 0.220 | 0.186 | 0.247 | 0.214 |
| V-LR (voltage signals alone) | 0.266 | 0.193 | 0.280 | 0.254 |
| HS-LR (history + last year's season) | 0.286 | 0.289 | 0.282 | 0.309 |
| **M** (UrjaSetu: history + supply quality) | **0.341** | **0.300** | **0.339** | **0.322** |
| MG (M + evening-gap inputs) | 0.338 | 0.298 | 0.339 | 0.320 |
| **system** (deployed policy) | **0.332** | **0.288** | **0.327** | **0.312** |
| Oracle (knows the outcome) | 0.920 | 0.911 | 0.888 | 0.911 |
| Prevalence on the new-problem list | 0.146 | 0.153 | 0.168 | 0.154 |
| Weeks the policy deferred to history | 12.3% | 45.0% | 26.7% | 45.5% |
| H\* rule's choice (worlds) | H-LR 7, Hall28 8 | Hall28 6, H-LR 5, H84 3, Hrec 1 | Hall28 6, H-LR 5, H84 3, Hrec 1 | Hall28 8, H-LR 7 |

What the table shows:
- **Event history is strong.** The better history methods roughly double a random order in every type. That holds
  in N worlds too, where voltage carries no information about interruptions.
- **Voltage alone loses to the better history methods** everywhere (V-LR below H\*, H-LR and Hall28 in all four
  types), though it beats the weaker rules Hrec and H84 in I and G. The signal is only useful added to history.
- **The edge appears where the world planted a precursor.** M leads H\* by 0.048 in I and 0.051 in G. It leads by
  0.016 in IW, where the precursor is weak, and by 0.020 in N, where none exists (that one comes from the history
  model; §6).
- **Gap inputs add nothing**: MG equals M within 0.003 in every type, including G.
- **Large headroom remains** (Oracle about 0.9): no observable input explains most next-week interruptions,
  because most of them come from background hazard (`05` B6).

## 5. Decision value at the fixed budget

### 5.1 Inspections, finds and misses (pooled counts)

Counts are summed over the 15 holdout worlds of each type. "Inspections" are picks with a known label (`05` A4).
A "find" is a pick that had a next-week evening interruption. A "miss" is such a location on the new-problem list
that was not picked.

| Type | Inspections, H\* / M | Interruptions on the new-problem list | Found: H\* / H-LR / M / system | Missed: H\* / M | Extra finds, M − H\* | M − H\* per 100 inspections, mean [95%] | system − H\* per 100 inspections, mean [95%] |
|---|---|---|---|---|---|---|---|
| I | 3,900 / 3,900 | 3,852 | 1,145 / 1,170 / 1,332 / 1,297 | 2,707 / 2,520 | +187 | +4.8 [3.7, 5.9] (S-1) | +3.9 [2.6, 5.1] (descriptive) |
| N | 3,835 / 3,850 | 3,812 | 1,073 / 1,146 / 1,155 / 1,110 | 2,739 / 2,657 | +82 | +2.0 [0.7, 3.5] (S-2a) | +0.9 [−0.1, +2.0] (S-2b) |
| G | 3,883 / 3,900 | 3,724 | 1,114 / 1,147 / 1,319 / 1,271 | 2,610 / 2,405 | +205 | +5.1 [3.6, 6.8] (descriptive) | +3.9 [2.4, 5.6] (descriptive) |
| IW | 3,845 / 3,850 | 3,863 | 1,177 / 1,200 / 1,244 / 1,208 | 2,686 / 2,619 | +67 | +1.6 [0.2, 3.1] (S-7) | +0.6 [−0.4, +1.9] (descriptive) |

- **Visits per find**, pooled: in I worlds, H\* 3.41, M 2.93 and system 3.01. In G worlds, 3.49, 2.96 and 3.06.
- **Recall is low for every method.** At this budget even M finds about a third of the interruptions on the
  new-problem list: mean recall in I is M 0.346 against H\* 0.297. The Oracle reaches 0.866, because K is about the
  number of positives.
- **Most interruptions are missed** by every method, so a list like this can only ever be one input to O&M, never
  a reliability guarantee.

### 5.2 Severe weeks

Mean of per-world severe recall: the share of severe weeks (at least 120 sustained evening minutes) on the
new-problem list that were picked. Descriptive.

| Type | H\* | H-LR | M | M − H\*, mean [95%] | Severe weeks found, pooled: H\* / M (of) |
|---|---|---|---|---|---|
| I | 0.360 | 0.377 | 0.483 | +0.123 [0.078, 0.170] | 126 / 165 (354) |
| N | 0.343 | 0.388 | 0.404 | +0.061 [0.015, 0.113] | 119 / 142 (351) |
| G | 0.422 | 0.490 | 0.521 | +0.099 [0.041, 0.156] | 142 / 179 (345) |
| IW | 0.401 | 0.430 | 0.456 | +0.055 [0.012, 0.100] | 132 / 150 (333) |

- **Pooled visits per severe find:** in I worlds, H\* 31.0, M 23.6 and system 24.8.
- **The N row is not voltage value.** In N worlds the gain over H\* is mostly the history model's: H-LR is already
  at 0.388 (§6).
- **Why severe recall moves more than P@K in I and G** (a likely reason, not separately diagnosed): a severe week
  needs several or long evening interruptions. In the world design those are more likely in the fault phase, which
  the precursor's voltage signal anticipates (`05` A13).

### 5.3 False alerts

Mean false alerts (picks with a known label that had no interruption) per 100 new-problem location-weeks:

| Type | H\* | M | M − H\*, mean [95%] (descriptive) |
|---|---|---|---|
| I | 10.44 | 9.74 | −0.70 [−0.87, −0.51] |
| N | 11.12 | 10.84 | −0.27 [−0.57, −0.02] |
| G | 12.46 | 11.62 | −0.84 [−1.13, −0.55] |
| IW | 10.66 | 10.44 | −0.23 [−0.47, −0.02] |

At a fixed budget, false alerts and finds are complements: every extra find is one fewer false alert. This is the
same result as §5.1, not an independent benefit. Between 66% and 72% of the PROPOSED inspections
of M, the deployed policy and H\* would still find no interruption the next week (1 − P@K, §4). For a random order
it is 84–85%.

### 5.4 Lead time and earliness

| Type | Median hours from the Monday list to the first evening interruption: R / H\* / M | Share at ≥ 48 h: R / H\* / M | Mean earlier weeks already listed, true positives: H\* / M |
|---|---|---|---|
| I | 90.4 / 82.2 / 83.0 | 0.67 / 0.65 / 0.66 | 0.98 / 0.83 |
| N | 87.5 / 80.7 / 78.3 | 0.69 / 0.66 / 0.65 | 0.85 / 0.93 |
| G | 81.8 / 84.2 / 79.7 | 0.69 / 0.67 / 0.65 | 0.81 / 0.73 |
| IW | 94.0 / 77.8 / 81.8 | 0.72 / 0.66 / 0.65 | 0.90 / 0.76 |

- **Lead time is a property of the weekly cadence.** A list issued at Monday 00:00 covers events from Monday
  18:00 to Sunday 21:59, so any method's finds land, on average, mid-week. A random order has the same lead time. No
  method gives an earlier warning in hours.
- **Earliness** counts the consecutive earlier weeks a true positive was already on the same method's list. M's
  finds had been listed for fewer earlier weeks than H\*'s in I, G and IW (not in N). So M's gain is not a longer
  warning. It comes from locations that join the list shortly before the event, which fits the world's 7–21-day
  precursor phase (`05` A13).

### 5.5 What a "find" is, and is not

- **What it is:** a find is a location whose synthetic world produced a next-week evening interruption.
- **No cause to confirm.** The world draws no defect that an inspection would find or fix.
- **The scoring assumption.** The decision metric assumes that every interruption would have had an inspectable,
  fixable cause. ESMI could not confirm that either: it records voltage at a socket, not causes (`03` §3.1).
  A 2026 working paper reports that distribution companies cut supply when wholesale power is expensive, so some
  interruptions are rationing, not equipment faults (`08` §1, Jha, Preonas and Burlig; desk research, not
  re-verified).
- **So "4.8 more finds per 100 inspections" is an upper bound** on decision value, before cause, crew time and
  repair effect are known.

## 6. Where the edge comes from: supply-quality signals or a better history model

M differs from H\* in two ways. It adds the V signals, and it fits a model instead of using the rule-chosen history
method. H-LR (the same model without V) separates the two. Descriptive, mean [95%]:

| Type | M − H-LR (the V signals) | H-LR − H\* (model against the rule's choice) | Sum, M − H\* |
|---|---|---|---|
| I | +0.041 [0.031, 0.051] | +0.007 [−0.001, 0.015] | 0.048 |
| N | +0.002 [−0.005, 0.010] | +0.018 [0.007, 0.032] | 0.020 |
| G | +0.045 [0.030, 0.059] | +0.006 [−0.003, 0.018] | 0.051 |
| IW | +0.010 [−0.001, 0.022] | +0.006 [−0.002, 0.014] | 0.016 |

- **In N worlds V adds nothing** (+0.002), as it should. S-2a's +0.020 is the H\* rule's selection effect. The rule
  picks among four history methods on 10 inner weeks (46–55). In N worlds it picked a method other than H-LR (Hall28,
  H84 or Hrec) in 10 of 15 worlds, and those methods are weaker on average (§4). S-2a still passes, because the
  registered bound is 0.05.
- **In I and G worlds most of M's edge is V**: 0.041 of 0.048 in I, and 0.045 of 0.051 in G.
- **The registered comparator H\* is therefore slightly weaker than the best simple history model.** Against H-LR,
  M's edge in I worlds would be 0.041, further below the registered 0.05. A utility comparing UrjaSetu with its own
  event history should use the best history model it can fit, not a fixed rule.

## 7. Gap-specific value

- **S-3a FAILS.** In G worlds the interruption hazard of 40% of locations rises with system evening stress, by
  (1 + 2.5 s) (`05` A13). Even there, adding the observable gap inputs to M changed P@K by +0.0003
  [−0.0064, +0.0072], against τ = 0.03.
- **S-3b PASSES.** In I worlds the gap inputs add no spurious value: −0.0030 [−0.0072, +0.0008].
- **The gap inputs saw the system driver without noise.** In Track S the evening stress share given to the model is
  the world's own hazard driver (`synth.py`); only which locations are exposed is hidden. So G had the best
  system-level information it could have, and it still added nothing to *which* location to inspect. That makes the
  S-3a FAIL conservative: a noisy real proxy is unlikely to do better.
- **Why** (`05` B6, development diagnostics; confirmed in direction by the holdout):
  - `g_stress7` is system-wide: the same for every location in a week.
  - An exposed location's extra risk already shows in its own evening event history, which M uses.
  - Even the hidden true exposure flag, added to M, raised development P@K by only +0.009.
  - A statewide evening-stress signal says *when* interruption risk is high. It says almost nothing about *which*
    location to inspect.
- **Evening against all-hours** (descriptive, `05` A14): M's edge over H\* on evening labels minus its edge on
  all-hours labels (M-all against H\*all):

  | Type | I | N | G | IW |
  |---|---|---|---|---|
  | Evening minus all-hours, mean [95%] | +0.032 [0.017, 0.045] | +0.010 [−0.007, 0.027] | +0.036 [0.012, 0.057] | +0.013 [−0.001, 0.025] |

  The positive values in I and G hold **by construction**. In the worlds the fault multiplier is halved outside
  the evening, the gap multiplier applies only in the evening, and other-hours interruptions occur at 5 times the
  evening base rate (`src/urjasetu/di/synth.py`, `config.py`). So evening labels carry more of the precursor
  signal. This confirms that the evening-specific inputs are wired correctly. It is not evidence that the renewable
  gap matters on a real network. A gap-specific claim on real data needs Track P's evening-minus-all-hours interval
  with lo > 0 (`05` A14).
- **Consequence for the product.** Gap context belongs in *attributing* interruptions, for example marking evenings
  of SLDC load curtailment or under-frequency trips so that rationing is not chased as an equipment fault. It does
  not belong in *targeting* inspections (§14). That attribution use is PROPOSED and untested.

## 8. Calibration, abstention and data quality

**Calibration** (M on the new-problem list; S-4 gates the I row; the others are descriptive):

| Type | BSS, mean [95%] | Mean calibration slope |
|---|---|---|
| I | 0.074 [0.065, 0.084] (S-4) | 0.874 |
| N | 0.043 [0.034, 0.052] | 0.850 |
| G | 0.071 [0.060, 0.083] | 0.859 |
| IW | 0.065 [0.056, 0.073] | 0.929 |

- The mean calibration slopes lie inside [0.8, 1.25]. Per world, slopes range from 0.60 to 1.28, and the mean
  intercepts are −0.24 to −0.12. But a Brier skill of about 0.07 means they are
  only modestly better than the base rate. They support ranking a short list. They do not support confident
  statements about one location.
- Slopes below 1 mean the spread of predicted risk is slightly too wide.

**Abstention and flags** (share of picks or weeks, mean over 15 worlds):

| Type | WIDE_BAND (band width > 0.25), share of picks | OUT_OF_RANGE, share of picks | CALIBRATION_DEGRADED, share of weeks | DEFER_TO_HISTORY, share of weeks |
|---|---|---|---|---|
| I | 27.0% | 21.8% | 2.9% | 12.3% |
| N | 19.7% | 15.3% | 8.0% | 45.0% |
| G | 24.6% | 18.0% | 4.1% | 26.7% |
| IW | 20.6% | 18.0% | 2.9% | 45.5% |

- The policy defers to event history in about half the weeks where V carries little or no information (N, IW). It
  defers in about one week in eight where V carries a precursor (I). That is the intended direction.
- The deferral is not perfect. In N worlds the policy still uses M in 55% of weeks. That does no harm, because M is
  close to the history model there (S-2b PASS), but it shows that the trailing 13-week check is noisy.
- Deferral costs some of M's gain where the signal is real. In I worlds the system is 0.009 below M.

**Exclusion and data quality.** In I worlds 72% of location-weeks are eligible, and 26% are on the new-problem
list. Exclusion rates as a share of location-weeks are:
- INCOMPLETE 10.5%;
- MAPPING_UNCERTAIN 10.0%;
- ROSTER_PATTERN 9.6%;
- STALE 9.3%;
- SHORT_HISTORY 4.6%.

Other types are within about one point. These are the world's ASSUMED defect rates passing through the registered
rules. They show that the rules fire. They are not an estimate of real data quality. Across all 60 worlds no
excluded location-week reached a list, every decision carried a code, and no list had the wrong size (S-6). Those
counters are zero by construction of the code (§3), so S-6 shows the invariants hold, not that an exclusion or
abstention was right.

## 9. Subgroups and budget sensitivity

**Subgroups** (mean over worlds of the per-world subgroup ΔP@K, M − H\*; descriptive, no intervals, because the
per-world subgroup lists are small). These are synthetic attributes modelled on ESMI's metadata fields.

| Subgroup | I | N | G | IW |
|---|---|---|---|---|
| Urban / rural | 0.065 / 0.027 | 0.020 / 0.011 | 0.063 / 0.022 | 0.026 / −0.005 |
| Maharashtra / other states | 0.032 / 0.061 | 0.024 / 0.018 | 0.059 / 0.046 | 0.003 / 0.025 |
| Domestic / non-domestic | 0.047 / 0.046 | 0.021 / 0.012 | 0.049 / 0.061 | 0.019 / −0.008 |
| Coverage tercile high / mid / low | 0.050 / 0.037 / 0.056 | 0.024 / 0.022 / 0.011 | 0.057 / 0.054 / 0.040 | 0.009 / 0.029 / 0.005 |

Every cell averages 15 worlds, except non-domestic in N and IW (14 worlds). A world reports a subgroup only if it has at
least 30 positives in the population (`05` A9).

- **The edge is smaller at rural locations in every type.** It is the only subgroup difference that holds in every
  type, and it matches development (`05` B7).
- **In the worlds, rural locations have the higher base hazard.** The calibrated medians of the daily probability
  of an evening interruption are 0.049 rural and 0.0175 urban (`05` A13, B1). So they have more event history for H\* to use. If real data behaved the same way, the method
  would help least where interruptions are most frequent.
- **An equity check is a precondition for any trial** (`11`). A utility must not let a ranking shift inspection
  effort away from rural areas without checking that on its own data.

**Budget sensitivity** (descriptive, M − H\* on the new-problem list, mean [95%]):

| Budget | I | N | G | IW |
|---|---|---|---|---|
| K = 2.5% of eligible | +0.062 [0.049, 0.073] | +0.029 [0.006, 0.053] | +0.079 [0.058, 0.102] | +0.011 [−0.004, 0.026] |
| K = 5% (registered) | +0.048 (S-1) | +0.020 (S-2a) | +0.051 | +0.016 (S-7) |
| K = 10% | +0.026 [0.019, 0.033] | +0.007 [−0.002, 0.016] | +0.023 [0.015, 0.031] | +0.010 [0.005, 0.016] |

- In I, N and G worlds the edge is largest at the smallest budget and shrinks as more locations are inspected. In IW
  it is small at every budget.
- The N row at 2.5% is again mostly the H\* selection effect (§6).
- Whether 5% a week is a realistic budget is a mentor question (`12`).

**The full list** (all eligible locations, including those with recent evening interruptions; descriptive):
- In I worlds, H\* reaches 0.887 and M 0.909 (+0.023 [0.015, 0.032]). R reaches 0.291.
- On the full list both methods mostly pick chronic locations the utility already knows. That is why the registered
  decision uses the new-problem list.

## 10. Leakage control (S-5)

- **The gate FAILS as registered.** M fitted on labels permuted across all training rows scores 0.032 above random
  [0.020, 0.044], and the rule needs hi < 0.03.
- **What was declared before the holdout** (`05` B3, E2):
  - If S-5 FAILS and the interval of (statistic − no-label null) contains 0, the FAIL stands, and the report adds
    that it matches the no-label null.
  - If that difference has lo > 0, it is treated as possible leakage, and no Track P run may follow until it is
    explained.
- **The holdout:**
  - no-label null: 0.028 [0.025, 0.031];
  - statistic − null: +0.004 [−0.009, +0.016].
  - The interval contains 0. So the FAIL stands, as registered, and matches the no-label null: the FAIL **is not
    evidence of leakage**, and E2's rule does not block Track P.
- **What S-5 and E2 cannot show** (found by the independent red team, `11` §5):
  - The statistic and the null run the same procedure: M refitted on labels permuted across all training rows,
    with different random streams (`evaluate.py`). So (statistic − null) is centred on 0 whether or not an input
    leaks, and E2's "lo > 0" trigger can fire only by chance. Neither number can show that no input leaks.
  - S-5 subtracts the new-list prevalence, where `05` A14 writes "− R" (§3). Against the realised random order the
    mean is about 0.031, so the verdict is the same.
- **Why a label-free ranking beats random** (E2): risk is skewed. A ranking along a direction that happens to
  follow risk gains a lot, and one that runs against it loses little.
- **The direct test** is the deterministic future-perturbation unit test (`04` §7). It passes, but its scope is
  narrow: one type-I world, one week, and changes to the daily table after the latest usable day. It does not cover
  Track P's minute-level processing, which has a known point-in-time defect (§13).
- **What a future protocol needs:** a positive control. Plant a known leak in a development world and show that the
  check catches it.
- **Within-week permutation** (descriptive, not the gate, E1): 0.044, 0.033, 0.010 and 0.050 above the new-list
  prevalence in I, N, G and IW (the run's own field). As E1 explains, it keeps the season's link between weeks and
  labels.

## 11. Development against holdout

The same frozen rules on different seeds. Development: 40 worlds, seeds 971001–971040, run `9170e6ec`. Holdout: 60
worlds, run `dcad7b09`.

| Gate | Development mean [95%] | Holdout mean [95%] | Verdict, both |
|---|---|---|---|
| S-1 | 0.039 [0.026, 0.051] | 0.048 [0.037, 0.059] | INCONCLUSIVE |
| S-2a | 0.018 [−0.002, 0.046] | 0.020 [0.007, 0.035] | PASS |
| S-2b | 0.010 [−0.005, 0.031] | 0.009 [−0.001, 0.020] | PASS |
| S-3a | −0.004 [−0.010, 0.001] | 0.000 [−0.006, 0.007] | FAIL |
| S-3b | −0.002 [−0.007, 0.002] | −0.003 [−0.007, 0.001] | PASS |
| S-4 | BSS 0.078 [0.073, 0.082], slope 1.025 | BSS 0.074 [0.065, 0.084], slope 0.874 | PASS |
| S-5 | 0.023 [0.004, 0.043] | 0.032 [0.020, 0.044] | FAIL |
| S-6 | 0 / 0 / 0 | 0 / 0 / 0 | PASS |
| S-7 | 0.004 [−0.009, 0.020] | 0.016 [0.002, 0.031] | DESCRIPTIVE |

- **The verdict reproduced exactly.** S-1 moved closer to the threshold, but its interval still straddles 0.05.
- **S-7 is higher in the holdout**, and the IW policy deferred less (45.5% of weeks against 58.9%). This is seed
  variation; the IW world's precursor is weak by design.

## 12. Proof levels

| Level | Question | Phase 5 evidence | Class | Status |
|---|---|---|---|---|
| Prediction | Does the ranking predict next-week evening interruptions better than event history? | Track S: the method recovers a planted precursor, but not by the registered margin (S-1 INCONCLUSIVE). Track P not run | SYNTHETIC only | **Not shown** on real data |
| Decision | Do the same inspections find more developing problems? | Retrospective precision at a fixed budget on synthetic worlds. A find is an interruption, not a confirmed defect (§5.5) | SYNTHETIC only | **Not shown** |
| Reliability | Does acting on the list prevent or shorten interruptions? | None. No inspection was proposed to a utility or carried out, and nothing was measured | — | **Not tested; no claim** |

No alert in Phase 5 prevented, shortened or predicted any real interruption.

## 13. Track P (REAL PUBLIC DATA): not run

- **Status.** There is no `dataverse_files/` directory and no ESMI file in either checkout (`00`).
  - The ESMI v2.0 deposit (`doi:10.7910/DVN/CLLZZM`) is downloaded through Harvard Dataverse.
  - The download was earlier recorded as needing a guestbook form filled in by hand in a browser. Whether it
    still does is UNVERIFIED, because Dataverse was unavailable when it was checked on 2026-12-23 (`03` §2, §3.1).
  - Phase 5 may not fill in forms or accept terms, so the download is the owner's step.
- **Built, but not ready to run.**
  - `make di-esmi-audit` checks identity, layout and quality, and computes no result.
  - `make di-esmi-confirm` runs once, from a clean tree, after an audit of the same files.
  - The gates are P-1 (M − H\*, τ = 0.05), P-2 (BSS lo > 0) and P-3 (severe recall, non-inferiority with margin
    0.05), with the verdicts of `05` A14.
  - Two things had to be registered first (`12` §1, P5-16 and P5-17), both found by the independent red team
    (`11` §5). Both are now registered in `05` Part C (2026-12-24), before any ESMI file was opened: erratum E3 and
    amendment A15b, with the audit quality gate and the di-5.0.1 fingerprint.
- **A point-in-time defect in the ESMI minute path.**
  - `daily_from_minutes` classifies each no-supply run by its full length and credits it to the day it starts, and
    FLATLINE marks every day a 600-minute run touches.
  - So a run that crosses midnight at the end of the latest usable day D can change D's all-hours sustained and
    brief counts, and its observed flag, using minutes of D + 1, which are not available at as_of.
  - The evening counts are not affected: any run with an evening minute is classified by 22:15 the same day. Track S
    builds its daily table directly and is not affected.
  - The fix (cut runs at the end of D for each as_of) is registered as `05` Part C, erratum E3: a new Track P
    engine, di-5.0.1 (`di/pit.py`), with its own fingerprint and minute-level tests (`tests/test_di_pit.py`). No
    di-5.0 module was edited, so `76b5d949c83a8e03` still reproduces the Track S holdout above.
  - How each Track P outcome is read when Track S is "Not shown" and S-2 passed is registered as `05` Part C,
    amendment A15b (`di/interpret.py`, every combination tested).
- **How to read a Track P result is not registered for this case.** `05` A15 reads Track P only when the Track S
  verdict holds or S-2 fails. The Track S verdict is "Not shown" and S-2 passed, which A15 does not cover. The
  reading must be registered before the run.
- **What Track S says about Track P** (an interpretation, not a rule):
  - S-2 passed: in null worlds the method did not invent material value. S-5 cannot show that no input leaks (§10).
  - S-1 showed that even a planted precursor of the assumed size gave about 0.048 against τ = 0.05. The P-1
    threshold is demanding.
  - A P-1 FAIL (hi < 0.05) would mean consumer-end signals did not add 5 finds per 100 inspections at ESMI's sites.
    It would not mean they add nothing.
  - A P-1 PASS would support only the `05` A1 claim at the monitored locations, 2018–2019, and only under a reading
    registered before the run.
- **Until Track P runs, nothing beyond the synthetic method evidence may be claimed.**

## 14. The strongest remaining Challenge 03 direction

The mission asks for a recommendation if the answer is no. Everything in this section is **PROPOSED**. None of it
has been tested on real data.

**Recommendation: an evening-reliability evidence workbench built on event history.** The predictive layer stays
behind the Track P gate.

| Part | What it does | Why it is the strongest remaining option | Status |
|---|---|---|---|
| 1. A history-first weekly list | Rank supply points by the best history model the utility can fit (H-LR-type), at a fixed budget, with the evidence and abstention shown | The better history methods (H-LR, Hall28 and the rule-chosen H\*) beat every method without history in all four world types; the weaker rules (Hrec, H84) do not (§4). Phase 4 reached the same conclusion on its own synthetic test (see `docs/phase4/06`; not compared here). The workbench, ledger and abstention are built and tested (`06`, `08`) | Built for SYNTHETIC data; real data needs Track P or Track D |
| 2. Interruption attribution | Mark interruptions that coincide with SLDC curtailment or under-frequency trip evenings, or with planned outages, so that rationing is not chased as an equipment fault | Gap context says *when*, not *which* (§7). Public sources report evening frequency lows and load curtailment in Maharashtra, and that many Indian outages are rationing (`08` §1) | PROPOSED; needs SLDC event records and an attribution rule; untested |
| 3. Data quality and mapping checks | Coverage, freshness and missing-versus-zero per supply point. Consumer-to-DT mapping and meter-health checks before any DT-level signal is trusted | The exclusion codes fire as registered on known truth, and S-6's code invariants hold (§8). Desk research found about 20% of transformers linked to at least one wrong customer address in one North American study, and 1,682,444 faulty consumer meters pending in an MSEDCL return (`08` §1; desk research, not re-verified) | Flags built (`04`); mapping checks PROPOSED |
| 4. Repeat-failure record | One record per DT or LT section joining complaints, fuse-off calls, trips and meter power-off/on events, so that repeat failures are visible | Public reliability indices are feeder-based, and the desk research found no MSEDCL DT failure rate after FY2020-21 (`08` §1; UNVERIFIED) | PROPOSED; needs Track D data |
| 5. The predictive add-on, gated | Consumer-end supply-quality signals added only if Track P passes, then a shadow trial | It is the cheapest decisive test left: a registered fix to the minute processing and to the reading of the result (§13), then a free download of about 2.2 GB (archival size, `03` §3.1) and two commands (`12` §1) | Frozen; needs the registered fix, then the owner's download |

**What this recommendation does not claim:**
- that history-based lists beat MSEDCL's current practice (age plus repeat failures), which is not measured;
- that attribution would reduce interruptions;
- that any part is wanted by an O&M office. The mentor and utility questions are in `12`;
- any DT-level result, any reliability effect, or any statewide figure.

**Go/no-go for the next stages** (`09` §4):
- Track P first.
- Then a retrospective on utility records (Track D), only with written permission.
- Then a shadow trial, then a randomised inspection order.
- Each stage has its own registered threshold, and the first failure stops predictive work.

## 15. Evidence index

| Evidence | Where |
|---|---|
| Registered protocol, errata, clarifications and freeze | `docs/phase5/05` Part A (`cf9c01e`), Part B (`31b21e6`) |
| Holdout summary (gates, per-type P@K, sources, versions) | `docs/phase5/results/di_holdout_summary.json` (`06eb1ee`) |
| Development and calibration summaries | `docs/phase5/results/di_dev_summary.json`, `di_calibration.json` (`31b21e6`) |
| Full holdout results, per world and method | `runs/di/20261223T213342Z-dcad7b09/results.json`, `gate.json`, `headline.json`, `run.json`, four ledgers (git-ignored; manifest above) |
| Descriptive figures in §4–§10 and in `06` | `docs/phase5/results/di_holdout_descriptive.json`, printed by `scripts/di_describe_holdout.py` from the verified run directory (`results.json` only, with the frozen `gate.seed_boot` and labels of its own; never a gate). It records the run's manifest SHA-256 and its own SHA-256 |
| Model and feature details | `06` |
| Point-in-time rules and their tests | `04` |
| Red team and limitations | `11` |
