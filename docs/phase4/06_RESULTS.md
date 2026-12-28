# 06 — Results: the protocol-v4 holdout (run once; SIMULATED)

> **SIMULATED.**
> - Every number here comes from a synthetic urban subdivision: 120 synthetic DTs on 6 feeders, synthetic loads and
>   a calibrated synthetic system context.
> - It is not MSEDCL data. No utility system is connected, no DT was visited and no work was done.
> - "Avoided" means avoided in the simulation, compared with taking no action.
> - All values are per subdivision per 30-day cycle: the mean over seeds, with a 95% bootstrap interval over seeds.

## 1. Verdict

- **The Phase 4 claim is not supported** (`02` A13).
  - Six of the ten registered criteria fail: G-R1, G-R2, G-R3, G-O1, G-O3 and G-E1.
  - Four pass: G-R4, G-R5, G-O2 and G-F.
- **Event history (H) is the honest recommendation**, for ranking and for outcome.
  - H ranks DTs by their count of recorded complaints of local trips, with ties broken by S.
  - P@12 is the share of the 12 visited DTs that are at risk. It is 0.967 for H and 0.915 for UrjaSetu (U).
  - Visits in H's order avoid 13,546 gap-window customer-interruption hours (CIH). UrjaSetu's visit plan avoids
    13,519.
  - The difference, −27 [−459, +346], cannot be told apart from zero.
- **UrjaSetu beats every nameplate-loading, billing and random comparator by wide margins.** These are Q, B, R, S and
  G.
  - P@12 is higher by 0.28 to 0.80.
  - Avoided gap CIH is higher by 4,598 to 12,204.
  - These differences are real in the simulation. But H is a transparent method that a utility can run from its own
    records.
- **Product classification** (mission §15.3):
  - UrjaSetu is not a demonstrated reliability solution.
  - It is not a better inspection-prioritisation aid than event history.
  - The watch-list remains a planning and inspection decision-support prototype. Its ranking must not be presented
    as better than the complaint register.
- **Development predicted this result before the holdout ran** (`02` B7).
  - G-R1 against H was arithmetically out of reach. H's development P@12 was 0.965 and the oracle's was 0.996, so the
    1/12 margin could not be met.
  - The holdout still ran, once, as registered. No threshold, parameter or method was changed after it.

## 2. Experiment record (mission §19)

| Item | Value |
|---|---|
| Run ID | `runs/flex4/20261223T095119Z-d3ff8dcd` (git-ignored), tag `protocol-v4-holdout`, purpose `holdout` |
| Command | `make flex4-holdout`, which runs `.venv/bin/python -m urjasetu.flex4.cli holdout --confirm-holdout` |
| Exit status and time | Exit 0, after 1,914.7 s |
| When | Manifest created 2026-12-23 09:51:20 UTC (15:21:20 IST). Part B (`daf9c33`) had been pushed at 14:49 IST |
| Commit | `daf9c336e86151bf61db7092ac7c1ee75c3e8a25`, clean tree (`git_dirty` false) |
| Code fingerprint | `6a87f84da1d88523`, equal to the registered value (`02` B1). It covers the frozen v1 (`1a7692718da31eec`) and v2 (`b7b2498206a6416b`) fingerprints |
| Configuration digests | UrjaSetu's model `922c74995d8d798e`; primary registry `5226cb31a6533971` (`02` B1) |
| Versions | Engine flex-4.0, gate gate-v4, protocol protocol-v4, world world-v4.0 |
| Calibrated values | ρ_med = 0.6438 (B2); π = 731 / 4,800 = 0.1523 (B3) |
| Seeds | 969001–969060 for the primary, truth and data blocks (all 60). Controls N1–N8 on 969001–969010 |
| Time zone and interval | IST, 15-minute blocks. History is days 0–89; the decision cut-off is 00:00 IST on day 90; the outcome horizon is days 90–119 |
| Protection archetype | MSEDCL urban LT distribution box with MCCBs (MMC:MSC/DB/01/2018). 63, 100 and 200 kVA DTs; MCCBs set at 60, 90 and 120 A per circuit-phase; gG incoming fuse (`04` §1). Primary truth: banded devices and the primary surge |
| Ranking and action version | flex-4.0 UrjaSetu model (B4). Field rule, costs and lead times as registered (A6) |
| Budget | K = 12 visits per cycle at ₹2,500 each. Corrective budget B = ₹3,00,000 per cycle |
| Data | D0 (80% of DTs metered, complete) for the gates. D4 and D5 for G-R2. D1–D6, 35% coverage and a low-stress world are sensitivities (A4, A14) |
| Metric definitions | `02` A7 (endpoints), A8 (criteria) and A10 (verdict rules). Bootstrap: 10,000 seed resamples, `default_rng(4004)` |
| Environment | CPython 3.12.13, numpy 2.4.6, scipy 1.18.1, pandas 2.3.3, scikit-learn 1.7.2. macOS (Darwin 27.0.0), arm64, 10 CPUs |
| Output SHA-256 | `gate.json` `4adab5a5e40f592513a31a52ac34965df68d77fc4d4736ac66e2cc3533946646`<br>`results.json` `52da24ae0052b213e68f15b9d16a8dc9fadedb9c1b56562963b77553d1438c2e`<br>`headline.json` `b007443fc7e92e1f909ab4de282b131443c66bde4e9a7658d7350707bbcf7b8f`<br>`run.json` `973cf76b1ed98878d326939688221d5792e7add51d6278734198f830391a12d3` |
| Manifest SHA-256 | `f7459401416867d998fbf092ad6667f4f60ed63b81a323d458250c7e7fd88c77` |
| Published summary | `results/flex4_holdout_summary.json`, SHA-256 `86586d49326b078892e9b07d5de0a34d7272afdb90c3aa64a5ba69fd6a84897e`, committed in `c379fdf` |

How the holdout was protected:
- The command refuses to start unless:
  - the tree is clean;
  - the fingerprint matches B1;
  - π is registered;
  - no earlier protocol-v4 holdout exists.
- It ran once.
- Running `cli publish … --purpose holdout` on the run directory again:
  - re-verifies the manifest (exit 0);
  - reproduces the published file byte for byte (`cmp`).
- No holdout seed has been simulated again. Every later number in this document is read from the finished run's
  files.
- Since publication, the command also refuses whenever `results/flex4_holdout_summary.json` exists. A fresh clone,
  whose git-ignored `runs/` is empty, therefore cannot run the holdout again by accident (`cli.py`; covered by a
  test).

## 3. Criterion verdicts: holdout and development

A positive difference means UrjaSetu (U) is better. Intervals are over the 60 holdout seeds (40 in development).

| # | Holdout | Holdout evidence (primary world, D0, K = 12, B = ₹3 lakh) | Development (`02` B6) |
|---|---|---|---|
| G-R1 | **FAIL** | ΔP@12 against H: −0.051 [−0.072, −0.033]. PASSES against Q +0.292 [+0.260, +0.324], B +0.317, R +0.803, S +0.279 and G +0.286 | FAIL (−0.040 against H) |
| G-R2 | **FAIL** | Against H: D4 −0.060 [−0.083, −0.039]; D5 −0.071 [−0.094, −0.050]. Every other comparator PASSES in both | FAIL |
| G-R3 | **FAIL** | Missed-critical, U − H: +0.55 [+0.28, +0.82]. U misses more critical DTs than H, and the lower bound is above 0. PASSES against Q −3.85, B −4.30, R −9.23, S −3.73 and G −3.57 | INCONCLUSIVE (+0.25 [−0.05, +0.55]) |
| G-R4 | PASS | P@12 0.915 [0.890, 0.938] ≥ 0.5 | PASS (0.925) |
| G-R5 | PASS | Brier skill score against π: 0.594 [0.563, 0.624]. Every top-12 DT has a reason code | PASS (0.602) |
| G-O1 | **FAIL** | Avoided gap CIH, U − H: −27.4 [−458.5, +346.3] (mean ≤ 0). PASSES against Q +5,593, B +7,226, R +12,204, S +5,451 and G +4,598 | INCONCLUSIVE (+39.7 [−213, +311]) |
| G-O2 | PASS | (a) Avoided all-hours CIH 41,490 [36,207, 46,991] (H avoids 45,326). (b) 0 harmed DTs. (c) 0 of 14 executed transfers (12 effective) harmed the receiver | PASS |
| G-O3 | **FAIL** | N3 and N5 fail, as in development (§8). The other seven controls pass | FAIL (N3, N5) |
| G-E1 | **FAIL** | (i) H with K = 14 beats U with K = 12: U − H −367.3 [−771.6, −28.9]. (ii) H with B + ₹5,000: −27.4, because the budget is not binding | FAIL |
| G-F | PASS | `dense_li` recall ratio 1.043 [0.965, 1.122] ≥ 0.8 | PASS (0.999) |

- **Aggregation** (A10): any FAIL makes the claim **not supported**.
- **Classification** (A13): **not supported.** The best transparent method, H, is the honest recommendation for
  ranking and for outcome.

## 4. Ranking quality (reported separately from outcomes)

**The holdout population**, per subdivision per cycle with no action:
- 120 DTs, of which:
  - 19.0 are at risk (prevalence 0.159): at least one local operation overlaps a gap window in days 90–119;
  - 15.5 are critical (≥ 88 gap CIH).
- 20,249 gap-window CIH and 67,027 all-hours CIH.
- 697 local protection operations.

There are 19 at-risk DTs and 12 visits, so R@12 cannot exceed about 0.66 (the oracle reaches 0.657).

### 4.1 Risk-list metrics (primary world, D0)

| Method | P@12 | R@12 | NDCG@12 | AP | FPR@12 | Missed critical | P@6 | P@24 |
|---|---|---|---|---|---|---|---|---|
| **H** event history | **0.967** | **0.631** | **0.838** | **0.943** | **0.0038** | **4.67** | **0.997** | **0.733** |
| **U** UrjaSetu | 0.915 | 0.594 | 0.835 | 0.904 | 0.0098 | 5.22 | 0.981 | 0.703 |
| U-allhours (ablation) | 0.932 | 0.607 | 0.817 | 0.916 | 0.0079 | 5.18 | 0.989 | 0.712 |
| S physics rule, all hours | 0.636 | 0.408 | 0.457 | 0.602 | 0.0430 | 8.95 | 0.731 | 0.506 |
| G physics rule, gap windows | 0.629 | 0.402 | 0.533 | 0.587 | 0.0438 | 8.78 | 0.728 | 0.481 |
| Q quarterly peak review | 0.624 | 0.400 | 0.502 | 0.602 | 0.0445 | 9.07 | 0.764 | 0.494 |
| B billed energy | 0.599 | 0.384 | 0.366 | 0.539 | 0.0475 | 9.52 | 0.692 | 0.447 |
| R random | 0.113 | 0.069 | 0.060 | 0.177 | 0.1055 | 14.45 | 0.122 | 0.146 |
| O-stress (oracle, not deployable) | 0.999 | 0.657 | 1.000 | 1.000 | 0.0002 | 3.80 | 1.000 | 0.786 |

- **H beats U at K = 6, 12 and 24.** U-risk ranks exactly as U does; it differs only in the visit plan.
- **The gap-specific modelling did not improve the ranking.**
  - The ablation without gap windows and without the surge (U-allhours) ranks slightly better than U (P@12 0.932
    against 0.915).
  - Its all-hours P(event) also has a lower Brier score against the gap-window label: 0.040, against U's 0.052.
- **Calibration.**
  - U's Brier score is 0.052.
  - Its skill score against the constant π is 0.594 [0.563, 0.624].
  - U's probabilities are therefore informative. They are still not more useful than the complaint count for choosing
    12 DTs.
- **Confidence.** U labels 81.85 DTs per subdivision High, 34.6 Medium and 3.55 Low (B4 rules).
- **Top-12 overlap** (Jaccard):
  - U with H, 0.641, so U and H agree on about two thirds of their lists;
  - U with U-allhours, 0.747;
  - U with S, 0.330.

### 4.2 Missing and delayed data (G-R2 and the data sensitivities)

| Data variant | U P@12 | H P@12 | U − H P@12 | U avoided gap CIH | H avoided gap CIH | U against D0: top-12 Jaccard / Kendall τ |
|---|---|---|---|---|---|---|
| D0 complete | 0.915 | 0.967 | −0.051 [−0.072, −0.033] | 13,519 | 13,546 | — |
| D1 20% MCAR | 0.899 | 0.967 | −0.068 [−0.092, −0.049] | 13,297 | 13,546 | 0.88 / 0.96 |
| D2 20% MNAR | 0.903 | 0.967 | −0.064 [−0.088, −0.043] | 13,471 | 13,546 | 0.82 / 0.92 |
| D3 1-day lag | 0.913 | 0.967 | −0.054 [−0.076, −0.035] | 13,587 | 13,546 | 0.88 / 0.96 |
| D4 20% MCAR + lag | 0.907 | 0.967 | −0.060 [−0.083, −0.039] | 13,458 | 13,546 | 0.85 / 0.93 |
| D5 20% MNAR + lag | 0.896 | 0.967 | −0.071 [−0.094, −0.050] | 13,267 | 13,536 | 0.80 / 0.91 |
| D6 45% MNAR + lag (stress) | 0.878 | 0.967 | −0.089 [−0.118, −0.063] | **7,733** | 13,604 | 0.59 / 0.75 |
| 35% of DTs metered, D0 | 0.910 | 0.967 | −0.057 [−0.079, −0.036] | 13,447 | 13,570 | — |
| 35% of DTs metered, D5 | 0.900 | 0.967 | −0.067 [−0.092, −0.043] | 13,317 | 13,570 | — |

- **UrjaSetu's ranking survives 20% missing data and a one-day lag** (P@12 ≥ 0.896). H does not move at all, because
  it uses only the complaint log.
- **Under D6, UrjaSetu's outcome collapses** to −5,871 [−7,056, −4,721] against H.
  - No DT keeps High confidence.
  - The twin's expected avoided CIH for its 12 best DTs falls from 15,134 to 5,078.
  - Its benefit-led visit plan then visits fewer at-risk DTs (visit P@12 0.826) than its own risk list does (0.878).
  - A product built on UrjaSetu's plan would therefore need a data-quality gate that falls back to event history.

### 4.3 Truth sensitivity (protection and surge assumptions)

| Truth variant | Prevalence | U P@12 | H P@12 | U − H P@12 | U − H avoided gap CIH |
|---|---|---|---|---|---|
| Primary (banded devices, primary surge) | 0.159 | 0.915 | 0.967 | −0.051 [−0.072, −0.033] | −27 [−459, +346] |
| All conservative | 0.201 | 0.971 | 0.993 | −0.022 [−0.038, −0.008] | +346 [−252, +904] |
| All nominal | 0.152 | 0.925 | 0.971 | −0.046 [−0.065, −0.028] | +75 [−292, +393] |
| All lenient | 0.112 | 0.799 | 0.887 | −0.089 [−0.111, −0.067] | −223 [−568, +41] |
| Surge high | 0.223 | 0.965 | 0.994 | −0.029 [−0.047, −0.013] | +116 [−394, +595] |
| Surge none | 0.131 | 0.899 | 0.918 | −0.019 [−0.037, −0.003] | +202 [−112, +503] |
| Low-stress world (0.9 × ρ_med) | 0.086 | 0.682 | 0.732 | −0.050 [−0.071, −0.029] | −280 [−536, −65] |

- **H ranks better in every variant.**
- **On outcome, no variant separates U from H in U's favour.** The low-stress world favours H.

## 5. Why event history is so strong in this world, and what that depends on

**The cause of a local trip persists.**
- A circuit-phase is loaded near or above its MCCB setting because the DT is imbalanced (`04` §2.1).
- A DT that tripped in days 0–89 therefore usually trips again in days 90–119, unless the load is changed.
- A count of past trips is close to a direct measurement of the outcome being predicted.

**H reads that count directly. UrjaSetu has to infer it.**
- H reads the count from the complaint log, which records local operations with the right DT and circuit (A4).
- UrjaSetu infers trips from a DT meter that under-reads exactly when a circuit has tripped (`03` §4.1).
- 20% of DTs have no meter.
- UrjaSetu reconstructs the missing demand (D-1, D-2), but not perfectly.

**H's advantage is largest where the meter-based twin is weakest** (§10):
- recall for commercial DTs is 0.43 for U against 0.79 for H;
- recall for unmetered DTs is 0.38 against 0.56.

**This is a finding about the simulation.**
- It is unknown whether a real complaint register records local trips, and whether it ties each trip to a DT and a
  circuit.
- The questions for an MSEDCL engineer are in `12` §2.

### 5.1 Exploratory: does H's lead depend on the 75% recording rate? (not registered, not a gate)

**What was varied.**
- Part A assumed, without a source, that 75% of local operations are recorded as complaints.
- After the holdout, `scripts/flex4_explore_recording.py` re-ran the primary world and D0 on the 40 development
  seeds (never on holdout seeds).
- It changed only `DataConfig.complaint_record_prob`, using the frozen engine read-only.

**Run record.**
- Run: `runs/flex4/20261223T100056Z-095f8e32`, from the clean commit `c379fdf`, fingerprint `6a87f84da1d88523`,
  300.9 s, exit 0.
- Manifest SHA-256: `281cd7dd875ffabba6e6613448d5e584b7edac01887701a1ccaaee2d99e2c0bd`.
- Published as `results/flex4_explore_recording.json` (SHA-256
  `f0f594ca662f1697c01892d3b5a00ac4e13bd38c9bc849110e5e12fe01d0fa48`).
- At 0.75, the run reproduces dev5's registered primary/D0 values exactly (U 13,549.3 and H 13,509.5 avoided gap
  CIH), which checks the set-up.

| Share of trips recorded | H P@12 | U P@12 | U − H P@12 | H avoided gap CIH | U avoided gap CIH | U − H avoided gap CIH | Missed critical, H / U |
|---|---|---|---|---|---|---|---|
| 10% | 0.948 | 0.923 | −0.025 [−0.048, −0.004] | 13,446 | 13,622 | +175 [−92, +480] | 4.25 / 4.40 |
| 25% | 0.971 | 0.923 | −0.048 [−0.073, −0.025] | 13,493 | 13,567 | +74 [−175, +336] | 4.15 / 4.40 |
| 50% | 0.963 | 0.923 | −0.040 [−0.063, −0.019] | 13,426 | 13,567 | +141 [−130, +424] | 4.18 / 4.43 |
| 75% (registered) | 0.965 | 0.925 | −0.040 [−0.060, −0.019] | 13,510 | 13,549 | +40 [−213, +311] | 4.18 / 4.43 |

**H's lead does not depend on the 75% assumption.**
- With only one trip in ten recorded, H still ranks better than U.
- In this world, local trips are repeated and concentrated. With no action, a subdivision has 697 local operations
  in a 30-day cycle, but only 19 at-risk DTs. In development, `SYN-F1-DT17` alone had 266 recorded complaints in
  90 days (`03` §4.1).
- So even a sparse register puts the at-risk DTs near the top.
- The analysis keeps every recorded complaint correctly located. It does not test a register that attributes
  complaints to the wrong DT, or to none. That is the realistic doubt about H, and it can only be settled with real
  records (`11` §3).

## 6. Intervention outcomes (visit plans at central costs)

Per subdivision per cycle, with K = 12 and B = ₹3 lakh.
- Augmentation can be proposed, but it never completes inside the horizon, so it contributes no benefit (`05` §4.3).
- Transfers are pooled over the 60 seeds.

| Method | Avoided gap CIH | Share of no-action gap CIH | Avoided all-hours CIH | Avoided operations | Avoided unserved kWh | Corrective spend ₹ | Capex proposed ₹ | Effective works | Planned-outage CIH | Transfers executed / effective (pooled) |
|---|---|---|---|---|---|---|---|---|---|---|
| O-benefit (oracle) | 14,280 | 70.5% | 45,131 | 462.9 | 31,215 | 88,366 | 16,643 | 10.72 | 2,068 | 9 / 8 |
| O-stress (oracle) | 14,229 | 70.3% | 44,375 | 448.0 | 30,270 | 84,356 | 39,028 | 10.12 | 2,010 | 9 / 8 |
| **H** | **13,546** | **66.9%** | **45,326** | **491.4** | **32,998** | 86,286 | 35,120 | 10.38 | 1,859 | 8 / 8 |
| **U** | 13,519 | 66.8% | 41,490 | 406.1 | 27,741 | 85,994 | 35,120 | 9.73 | 2,031 | 14 / 12 |
| U-allhours | 13,358 | 66.0% | 43,308 | 456.6 | 31,010 | 87,236 | 22,385 | 10.25 | 2,017 | 9 / 8 |
| U-risk | 13,227 | 65.3% | 42,540 | 445.3 | 30,041 | 85,125 | 43,947 | 10.12 | 1,888 | 8 / 8 |
| G | 8,921 | 44.1% | 27,589 | 261.5 | 17,221 | 98,272 | 109,785 | 8.00 | 1,313 | 72 / 66 |
| S | 8,068 | 39.8% | 28,355 | 300.1 | 20,169 | 113,223 | 99,125 | 8.62 | 1,287 | 78 / 69 |
| Q | 7,925 | 39.1% | 27,389 | 304.6 | 20,524 | 110,785 | 98,883 | 8.08 | 1,232 | 72 / 58 |
| B | 6,293 | 31.1% | 23,489 | 298.7 | 20,179 | 99,581 | 109,785 | 7.93 | 1,104 | 54 / 49 |
| R | 1,315 | 6.5% | 3,435 | 40.5 | 2,709 | 27,476 | 10,902 | 1.95 | 311 | 19 / 18 |

**Every method's benefit comes from the field rule's corrective works, mostly rebalancing.**

| Method | Visits | Rebalances | Transfers (tie + link) | Augmentation proposals | Watch |
|---|---|---|---|---|---|
| U | 720 | 572 | 14 (5 + 9) | 6 | 128 |
| H | 720 | 615 | 8 (4 + 4) | 6 | 91 |

**H's visits find more fixable DTs.** It makes more rebalances and fewer watches. So H avoids more:
- all-hours CIH (45,326 against 41,490);
- operations;
- unserved energy.

**U executes more transfers** (14 against 8) and causes more planned-outage hours (2,031 against 1,859).

**In the gap window the two are tied**, at 66.8% and 66.9% of the no-action gap CIH.
- The best possible plan (O-benefit) avoids 70.5%.
- So, at K = 12 and under this field rule, event history leaves only about 733 gap CIH per cycle (3.6% of the
  no-action total) for any planner to win.

**No method harmed a DT or a receiver** (0 everywhere).

**Capital is 29.0% of the rupees U recommends** (development: 18.0%).
- This is below the 50% flag.
- No augmentation completes in the horizon, so none of the simulated benefit relies on it. `07` checks mission
  §15.3.

## 7. Adverse outcomes: false alerts, missed critical DTs and harm

| Method | Visits finding no event (of 12) | Critical DTs missed (of 15.5) | Harmed DTs | Receivers harmed |
|---|---|---|---|---|
| H | 0.40 | 4.67 | 0 | 0 |
| U | 1.02 | 5.22 | 0 | 0 |
| G | 4.45 | 8.78 | 0 | 0 |
| S | 4.37 | 8.95 | 0 | 0 |
| Q | 4.52 | 9.07 | 0 | 0 |

- **False alerts are manageable for U**, but U has more than twice H's rate.
  - About 1 visit in 12 finds nothing, so G-R4 passes.
- **Missed critical DTs.**
  - With 15.5 critical DTs and 12 visits, every method misses some.
  - U misses 0.55 more per cycle than H, and the interval excludes 0, so G-R3 fails.
- **Harm.**
  - No DT and no receiver was harmed by any method.
  - The only adverse effect is planned-outage time, which counts against each method in the all-hours endpoint. For U
    it is 2,031 customer-hours per cycle.
- **Who is served** (§10): U finds fewer at-risk commercial, 200 kVA and unmetered DTs than H.

## 8. Negative controls (G-O3, holdout seeds 969001–969010)

| Control | Required | Holdout result | Verdict |
|---|---|---|---|
| N1, adequately rated | No-action CIH 0; avoided 0; U's mean P < 0.05 | CIH 0; avoided 0; U's mean P 0.000 | PASS |
| N2, no gap and no stress | Gap CIH 0 for every method; U's P = 0 | Both hold | PASS |
| N3, no intervention available | No executed corrective work; avoided 0 | 60 corrective works executed over 10 seeds and 11 methods. Largest \|avoided\| 2,269 CIH (U, seed 969002, all hours, a gain). Spend up to ₹24,000 | **FAIL** |
| N4, data too poor | No High-confidence DT | 0 High. U's P@12 0.608, equal to Q's; H 0.967 | PASS |
| N5, receiver headroom infeasible | Executed transfers 0; receiver harm 0 | 4 transfers executed (Q 2, G 1, B 1; U none), 2 of them effective. Receiver harm 0 | **FAIL** |
| N6, cost exceeds budget (B = 0) | No executed work; avoided 0; deferred works reported | 0 executed; 0 avoided; 1,002 deferred works reported | PASS |
| N7, random ranking | The CI of P@12(R) − prevalence covers 0 | −0.041 [−0.082, +0.002] | PASS |
| N8a, protection never operates | Unplanned CIH 0 everywhere | 0. Planned CIH up to 2,969 is reported | PASS |
| N8b, inspection only | Avoided 0 | 0 | PASS |

**N3 fails for the reason found in development** (B8).
- Its configuration (α = β = 200) does not remove imbalance. The registered rebalance trigger therefore still
  fires, and the rebalances relieve real overloads.
- The largest holdout effect is a gain: on 969002, U avoids 946 gap CIH and 2,269 all-hours CIH. In development, the
  largest effect was a loss (−611, from planned outages).
- The control's label and its configuration disagree. The engine implements the configuration.

**N5 fails for the reason found in development.**
- Every DT has ρ ≥ 0.90, yet four transfers by Q, G and B passed the receiver check. By design, that check uses the
  engineer's data (A6).
- No receiver was harmed, and U executed no transfer.
- The four receivers were not traced individually, because that would mean simulating holdout seeds again. The
  development case was a 154-day-old back-cast reading (B8).
- The fix is to require a fresh receiver reading before any transfer. That is a field-rule change, so it belongs to a
  future protocol (`11`).

**Neither control was changed.**

## 9. Economics: does the platform's cost buy more than extra crew time? (G-E1)

**The registered test.**
- The platform's assumed cost is ₹5,000 per subdivision per month (an assumption, `07`).
- That money buys ΔK = 2 more visits at ₹2,500, or ΔB = ₹5,000 more corrective budget.
- U passes only if it beats each comparator that is given that extra.

**Result: FAIL.**
- H with 14 visits avoids 367 more gap CIH than U with 12 (−367.3 [−771.6, −28.9]).
- H with ₹5,000 more budget changes no work (−27.4). Neither method's spend comes near the ₹3 lakh budget: U spends
  ₹85,994 per cycle and H ₹86,286.

**Registered cost sensitivities** (G-E1 recomputed; ΔK = platform cost ÷ visit cost, rounded up):

| Platform / visit cost | Extra visits for H | U − H, avoided gap CIH | Verdict |
|---|---|---|---|
| ₹5,000 / ₹2,500 (central) | 2 | −367.3 [−771.6, −28.9] | FAIL |
| ₹2,000 / ₹2,500 | 1 | −176.6 [−598.6, +185.5] | FAIL |
| ₹15,000 / ₹2,500 | 6 | −682.9 [−1,070.2, −358.5] | FAIL |
| ₹5,000 / ₹1,500 | 4 | −586.7 [−972.9, −266.2] | FAIL |
| ₹5,000 / ₹4,000 | 2 | −367.3 [−771.6, −28.9] | FAIL |

U trails H on the mean even when H gets only one extra visit (platform ₹2,000). So rounding ΔK up does not decide
the verdict.

**Crew and budget sensitivities** (A14; reported, not gated; D2-8 with δ_O = 44):

| Variant | U avoided gap CIH | H avoided gap CIH | U − H (holdout) | Holdout | Development |
|---|---|---|---|---|---|
| K = 6 visits | 11,236 | 10,690 | +545.7 [+10.5, +1,047.3] | PASS | +556.6 [+33.9, +1,112.5], PASS |
| K = 24 visits | 14,377 | 14,257 | +120.1 [−139.3, +366.1] | INCONCLUSIVE | −19.2 [−277.3, +245.2], FAIL |
| B = ₹1 lakh | 13,404 | 13,383 | +20.4 [−480.9, +542.2] | INCONCLUSIVE | +95.4 [−292.3, +491.9], INCONCLUSIVE |
| B = ₹6 lakh | 13,519 | 13,546 | −27.4 [−458.5, +346.3] | FAIL | as central |
| DPR cost rates | 13,519 | 13,546 | −27.4 [−458.5, +346.3] | FAIL | as central |

**The one consistent exception is K = 6.**
- With 6 visits a cycle for about 19 at-risk DTs, U's benefit-led plan avoids about 550 more gap CIH than H. This
  happened in development and again in the holdout.
- It is one of five reported sensitivities, and its lower bound (10.5) is barely above zero. It is a lead, not a
  result.
- §11 sets out what it suggests.

Cost per avoided hour, the cost layers and who pays are in `07`.

## 10. Fairness and groups (G-F)

G-F passes. U finds at-risk dense low-income (`dense_li`) DTs at 1.043 [0.965, 1.122] times its overall rate.

Recall of at-risk DTs in each method's top 12, pooled over 60 seeds (at-risk DT-cycles in brackets):

| Group | U | H | S | Q | B |
|---|---|---|---|---|---|
| `dense_li` (314) | **0.60** | 0.54 | 0.47 | 0.43 | 0.10 |
| `mixed` (197) | 0.58 | 0.59 | 0.38 | 0.36 | 0.60 |
| `mi_pv` (417) | **0.63** | 0.58 | 0.33 | 0.33 | 0.41 |
| `commercial` (214) | 0.43 | **0.79** | 0.46 | 0.48 | 0.51 |
| 63 kVA (124) | 0.54 | 0.52 | 0.56 | 0.51 | 0.38 |
| 100 kVA (356) | 0.59 | 0.54 | 0.50 | 0.45 | 0.41 |
| 200 kVA (662) | 0.58 | **0.66** | 0.32 | 0.34 | 0.36 |
| Metered (927) | 0.62 | 0.62 | 0.45 | 0.40 | 0.38 |
| Unmetered (215) | 0.38 | **0.56** | 0.20 | 0.38 | 0.38 |

- **U does better than H for `dense_li` and `mi_pv` DTs**, and worse for commercial, 200 kVA and unmetered DTs.
  - The commercial gap was not diagnosed. That would need new runs, and no seed was re-simulated for this document.
- **For metered DTs, U and H tie** (0.62).
  - The difference lies in unmetered DTs. For those, U has only the quarterly reading and the area's load shape.
- **Billing-based targeting (B) almost never finds `dense_li` DTs** (0.10). Part A expected this, from unbilled use
  (A4).

## 11. Gap specificity, the classification flags, and where U's plan helps

**Gap-specific test** (U − U-allhours, avoided gap CIH): +161.2 [−19.9, +356.7], INCONCLUSIVE.
- The renewable-gap modelling (W_ext and the restoration surge) did not demonstrably add gap-window benefit.
- The ablation without it ranks slightly better (§4.1).
- Had the claim been supported, it would have been classified as generic DT-stress prioritisation that reports gap
  windows.

**Conditional on the surge?** No.
- With surge none, U's mean gain over H is +201.9, which is above 0.
- So the comparison does not hinge on the surge assumption, though the gain is not significant.

**Augmentation reliance:** 29.0% of the recommended rupees. This is not flagged, and no augmentation completes in
the horizon.

**Where U's plan adds something (post hoc, not registered).**
- These figures were read from the finished dev5 and holdout runs; no seed was re-simulated.
- U's benefit-led plan gains over H only where at-risk DTs clearly outnumber visits:

| Context | At-risk DTs per subdivision (holdout) | Visits | U − H avoided gap CIH, holdout | U − H avoided gap CIH, development |
|---|---|---|---|---|
| Control N5 (every DT at ρ ≥ 0.90) | 71.9 | 12 | +8,935 [+5,258, +13,191] | +11,698 [+8,170, +15,090] |
| K = 6 (registered sensitivity) | 19.0 | 6 | +546 [+11, +1,047] | +557 [+34, +1,113] |
| All conservative | 24.2 | 12 | +346 [−252, +904] | +456 [−30, +928] |
| Primary | 19.0 | 12 | −27 [−459, +346] | +40 [−213, +311] |
| All lenient | 13.4 | 12 | −223 [−568, +41] | +123 [−41, +318] |
| Low-stress world | 10.3 | 12 | −280 [−536, −65] | +37 [−105, +179] |

- **The same plan applied to U's own risk list** (U − U-risk) adds +292 [−130, +657] in the primary holdout
  (development: +496 [+175, +880]).
- The oracle shows how much there is to win over H: +733 at K = 12, +1,541 at K = 6 and +11,586 in N5. U captures
  none of the first, about a third of the second, and about three quarters of the third.
- **This pattern is a hypothesis, not evidence.**
  - It was not registered, and the contexts were not chosen to test it. It was found after the holdout.
  - It is a hypothesis for a new protocol on new seeds (`11` §3), not evidence for the product.

## 12. Development against holdout

| Quantity (primary, D0) | Development (40 seeds) | Holdout (60 seeds) |
|---|---|---|
| Prevalence | 0.152 | 0.159 |
| P@12, U / H | 0.925 / 0.965 | 0.915 / 0.967 |
| Missed critical, U / H | 4.42 / 4.17 | 5.22 / 4.67 |
| Avoided gap CIH, U / H | 13,549 / 13,510 | 13,519 / 13,546 |
| Avoided all-hours CIH, U / H | 41,562 / 43,767 | 41,490 / 45,326 |
| Brier skill score | 0.602 | 0.594 |
| Capital share of U's recommended rupees | 18.0% | 29.0% |
| Gap-specific test | +119.6 [−147, +390] | +161.2 [−19.9, +356.7] |

- **The holdout reproduced development.**
  - Every criterion that passed in development passed again.
  - The two that moved (G-R3 and G-O1, from INCONCLUSIVE to FAIL) were near their boundaries in development.
- **There is no sign that development tuning overfitted the 40 development seeds.** In any case, no tuning could
  have closed the ranking gap to H (`02` B7).

## 13. What this means

**The decisive question** (mission §0) **is answered no, in this simulation.**
- UrjaSetu does not identify the DTs most vulnerable in gap windows better than event history does.
- Its actions do not improve gap-window reliability more than event history's, at the same budget.
- The holdout was the confirmatory test, and it is final.

**What is still true, in the simulation only.**
- Sending crews to the DTs with recorded local trips, and letting a simple field rule rebalance them, avoids about
  two thirds of gap-window interruption hours in a 30-day cycle. No DT is harmed.
- That is a property of event history and the field rule, not of UrjaSetu.
- Whether it holds in a real subdivision depends on whether real complaint records identify the DT and the circuit.
  That is unknown (§5.1).

**What could still make UrjaSetu useful is narrower than the registered claim.** It would need to:
- attribute trips to DTs where the register does not;
- choose which fix to make when at-risk DTs outnumber crew visits (§11).

Both are hypotheses for a new protocol (`11` §3). Neither is demonstrated.

**The watch-list (`09`) shows these verdicts.** The demonstration must present event history as the baseline to
beat, and must not present UrjaSetu's ranking as better.

## 14. Files, and how to check them

- **Published summaries:**
  - `results/flex4_holdout_summary.json`, the holdout's slim summary, committed;
  - `results/flex4_explore_recording.json`, the exploratory recording-rate summary (§5.1).
- **Run directories.** They are git-ignored. Each `MANIFEST.json` lists every file's SHA-256 (§2).
- **Re-verify the holdout summary:**
  ```bash
  .venv/bin/python -m urjasetu.flex4.cli publish runs/flex4/20261223T095119Z-d3ff8dcd --purpose holdout | cmp - docs/phase4/results/flex4_holdout_summary.json
  ```
- **Re-run the exploration** (development seeds only; about 5 minutes on 8 workers):
  ```bash
  .venv/bin/python scripts/flex4_explore_recording.py
  ```
- **Post-hoc tables (§4.2, §11).** They read the dev5 and holdout `results.json`. No seed was simulated again.
- **CI.** The repository's `ci` workflow (GitHub Actions, `ubuntu-latest`, Python 3.12) passed all three jobs on the
  pushed commit `e674edd` (run 51309772103, read 2026-12-23):
  - Python: ruff; mypy (107 source files); pytest (1192 passed, 2 skipped, 22 deselected); the scenario suite
    (22 passed); and the real-data pipeline demo on the synthetic fallback.
  - Front ends: lint, types and builds, plus unit tests (34 for the web app, 36 for the operator console).
  - Browser end-to-end and accessibility tests, against a server started on the runner: 32 passed.

  Notes on the run:
  - On the reference Mac, pytest gives 1193 passed and 1 skipped. The extra skip on Linux is the Stage 5L harmonics
    test, which runs only on the reference Mac (`RUNNING.md`).
  - The six pytest warnings come from the legacy-projection tests. Off the reference Mac these record value
    differences without failing (DEC-12).
  - `c379fdf` was pushed together with `e674edd`, so this run covers it. The two earlier Phase 4 pushes also passed
    all three jobs: `0bfe7f6` (run 51277982600) and `daf9c33`, the commit the holdout ran from (run 51296256707).
  - The run warned that `actions/checkout@v4`, `actions/setup-python@v5`, `actions/setup-node@v4` and
    `actions/upload-artifact@v4` target Node.js 20, which GitHub has deprecated. The workflows are untouched.
  - The commit that records this result has its own CI run, which is not recorded here.
