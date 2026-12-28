# 08 — Results (confirmatory holdout runs)

> **The current result is [Part II](#part-ii--protocol-v2-holdout-advisory-first-validation-flex-v2-run-once-on-2026-12-22)**
> (protocol-v2, flex v2, holdout run once on 2026-12-22 from commit `743a035`). Part I below is the v1 holdout
> (commit `898361c`, 2026-12-20). It is kept unchanged as history. Its advisory reliability gain depended on a
> hypothetical quota allocation rule, and it is no longer the headline.

> **SIMULATED.** Every number below comes from the flex lab (`src/urjasetu/flex/`) running on SYNTHETIC inputs
> calibrated to published summary statistics (MSLDC Sep 2026 report, MSEDCL tariff and research-pack ranges; see `06`
> and `07`). No household, inverter, transformer, OEM cloud or utility system was involved. These are model results,
> not field results, and they say nothing about real reliability until a pilot measures it.

## 0. Provenance

| Item | Value |
|---|---|
| Protocol | `03_EXPERIMENT_PROTOCOL.md` (hypotheses, KPI, margin, seeds frozen before any holdout seed; amendments A-1…A-6 on dev seeds, except that the A-2 context search also scored 910021–910030, neither holdout nor burned; disclosed after the holdout as A-7, `03` §9.1) |
| Frozen commit | `898361c4d8c9e3228574b47ba6f6b752199854ee` (working tree clean at run time: `git_dirty: false`) |
| Engine code fingerprint | `1a7692718da31eec` (engine `flex-1.0`, world `flex-world-1.0`, metrics `flex-metrics-1.0`) |
| Command | `python -m urjasetu.flex.cli experiment --seeds holdout --all --tag holdout-898361c` (once) |
| Run directory (local, not committed) | `runs/flex/20261221T202858Z-33c58deb/` — 26 scenario JSONs, `calibration.json`, `MANIFEST.json` |
| Committed summary | `docs/prototype/results/flex_holdout_summary.json` — byte copy of the run's `summary_compact.json`, SHA-256 `caff93a134e7a5bd5ffe960674b4c726211eb3994a6c106560e3b8ce7a31abe3` (matches the manifest) |
| Seeds | S0: 920001–920040 (40). S1–S6, dose, sensitivities: 920001–920020 (20). No burned seed, no dev seed |
| Bootstrap | Paired, 10,000 resamples of seeds, generator seed 20261222; 95% percentile CI |
| Invariants | 0 failures in 26 configurations × 7 arms × all seeds (energy balance ≤ 1e-6 kWh, SOC bounds, cut-off, identical world across arms, world not mutated) |
| Gate vetoes | 0 in every arm of every configuration (the planner never proposed a command the independent gate had to block; the gate's blocking is proven separately by tests with a faulty planner) |
| Unit of simulation | 400 homes on 4 distribution transformers (DTs), 30-day stressed season, 2,880 × 15-min blocks |
| Runtime | ≈ 0.03 s to build a world and ≈ 0.19–0.23 s per arm-season (Apple M-series, 10 cores; dev-seed measurement) |

**Context calibration on the 40 S0 holdout seeds** (a check, not a fit; targets from MSLDC Sep 2026 tables, see `07` §2):

| Statistic | Target | Simulated mean (P10–P90) | Gap |
|---|---|---|---|
| Evening (18–20 h) blocks short | 0.640 | 0.633 (0.478–0.801) | −1% |
| Mean evening deficit when short (pu) | 0.0246 | 0.0275 (0.0215–0.0347) | +12% |
| Worst evening deficit (pu) | 0.0730 | 0.0760 (0.0605–0.0949) | +4% |
| Days with load curtailment | 0.567 | 0.564 (0.367–0.733) | −0.4% |
| Curtailment events per month | 29 | 31.5 (19.8–43.4) | +9% |
| Curtailed energy share | 0.00267 | 0.00237 (0.00119–0.00407) | −11% |
| Curtailed energy outside solar hours | 0.998 | 1.000 | +0.2% |
| Curtailed energy in the evening | 0.604 | 0.587 (0.541–0.633) | −3% |
| Days with solar curtailment | 0.133 | 0.153 (0.063–0.267) | +15% |
| Solar mean (pu) | 0.0497 | 0.0508 | +2% |
| Wind mean (pu) | 0.0363 | 0.0358 | −1% |

KPI units: **CLHI-RG** = critical-load household-hours of interruption inside renewable-gap blocks (actual deficit > 0),
per 1,000 homes per 30 days. Effect E = baseline − arm (positive = fewer interruptions). Secondary energy metrics are
per simulated group (400 homes, 30 days) and are reported as arm − baseline.

## 1. Headline (canonical scenario S0, 40 holdout seeds)

Baseline (uncoordinated charging) CLHI-RG = **11,206.2** household-hours per 1,000 homes per 30 days.

| Arm | Effect E | 95% CI | Relative | Verdicts benefit / none / harm | KT-5 readiness harm (h), seeds > 0 | Battery-attributable KT-5 |
|---|---|---|---|---|---|---|
| **coordinated** (primary: stagger + solar-window deferral) | **235.5** | **[187.0, 286.8]** | **−2.10%** | 34 / 5 / 1 | 0.10 h, **17.5%** | 0.06 h, 12.5% |
| solar_window only | 179.1 | [139.1, 221.5] | −1.60% | 29 / 10 / 1 | 0.06 h, 10% | 0.05 h, 7.5% |
| stagger only | 135.8 | [105.7, 166.7] | −1.21% | 22 / 18 / 0 | 0.24 h, 15% | 0.08 h, 10% |
| advisory (fallback, no device control) | 606.5 | [504.9, 712.9] | −5.41% | 39 / 1 / 0 | 0 | 0 |
| hybrid (coordinated + advisory) | **800.4** | [653.8, 959.3] | **−7.14%** | 40 / 0 / 0 | 0.07 h, 5.0% | 0.01 h, 2.5% |
| substitution (comparator: evening battery discharge) | 88.2 | [54.4, 120.8] | −0.79% | 20 / 20 / 0 | 0.17 h, 15% | 0.09 h, 12.5% |

Enrolled devices: 40.15 per 400 homes (40% of 98.7 inverter homes). KT-5 is in household-hours per seed-season over
all ≈ 40 enrolled homes (not per 1,000 homes).

## 2. Hypotheses (judged exactly as pre-registered)

| H | Statement (short) | Result | Verdict |
|---|---|---|---|
| H1 | Coordinated charging reduces CLHI-RG in S0 | E = 235.5 [187.0, 286.8]; 34 of 40 seeds NET BENEFIT, 1 NET HARM | **Supported** (CI lower bound > 0) |
| H2 | No backup shortfall the baseline would not have had (fails if > 0 in more than 5% of seeds) | Readiness harm > 0 in **7 of 40 seeds (17.5%)**; total 4.0 household-hours across 40 seed-seasons (≈ 1,606 enrolled home-months); max 1.0 h in a seed | **Fails.** Reported, investigated (§5), not re-defined |
| H3 | Charging energy moves out of gap blocks into solar-window blocks | Gap-block charging −95.8 kWh [−112.3, −80.4] (340.8 → 244.9, −28%); solar-window charging +118.3 kWh [103.0, 134.2] (31.9 → 150.1); solar-aligned share 5.5% → 24.5% | **Supported** |
| H4 | Advisory DR (no device control) reduces CLHI-RG | E = 606.5 [504.9, 712.9] at the assumed compliance; 174.9 [123.8, 225.9] at 10% compliance (A-1 sensitivity) | **Supported**, conditional on compliance (unvalidated) |
| H5 | Stagger and window deferral each contribute | Stagger 135.8, window 179.1, combined 235.5 — both positive; they overlap (sum 314.9 > 235.5) | Reported as measured |
| H6 | Substitution delivers less net benefit per enrolled home than coordination | 88.2 vs 235.5 with the same 40.15 enrolled homes (0.37×); substitution *adds* 59.4 kWh of gap-block recharge [53.2, 65.8]; in S5 its CI includes 0 (5 of 20 seeds NET HARM) and its KT-5 is the worst of any arm (11.0 h) | Reported as measured: substitution is weaker and riskier |

## 3. Where the effect comes from — and who receives it

**Gross decomposition (S0, coordinated).** The net 235.5 is the difference of two large flows: 5,201 household-hours of
interruption avoided and 4,966 incurred. Under quota rotation, the DT whose homes draw less is shed less, and part of the
shed duty moves to another DT. This re-allocation is real and is not netted away: a pilot must show the households who
receive more shedding (including non-participants) and the DISCOM must agree the allocation rule. Every arm shows the
same pattern (advisory 6,259 / 5,652; hybrid 6,952 / 6,151).

**Who benefits.** Critical-load interruption falls almost entirely on homes **without** an inverter (baseline
14,863 h per 1,000 such homes vs 9.8 for inverter homes, which ride through on backup). Coordinating the inverter
owners' charging shortens their DT's shedding, and the gain lands on neighbours with no backup:

| Group (S0, coordinated) | Change in CLHI-RG per 1,000 homes of the group |
|---|---|
| Homes without an inverter | −311.6 [−378.1, −248.1] |
| Homes with an inverter | −2.2 [−8.7, 1.4] |
| Low-income segment | −268.6 |
| Middle-income segment | −222.9 |
| Higher-income segment | −157.6 |

**What it is not.** Charging in actual curtailment-surplus blocks rose by only 0.46 kWh per 400 homes per month: the
calibrated SLDC curtailment is almost entirely outside solar hours (07 §2), so the mechanism is *moving inverter charging
out of deficit blocks into solar hours when supply is adequate*. It is not "storing renewable energy", not export and
not a system resource.

## 4. Scenario results (20 holdout seeds each; S0 at 20 seeds = `dose_0.40`, baseline 11,146.9)

| Scenario | Baseline | coordinated E [95% CI] (verdicts) | advisory E | hybrid E | substitution E | coordinated KT-5 (seeds > 0) |
|---|---|---|---|---|---|---|
| S0 at 20 seeds | 11,146.9 | 255.2 [183.6, 331.3] (17/3/0) | 618.6 | 839.8 | — | 0.10 (15%) |
| S1 today's fleet (5% enrolled) | 11,146.9 | **44.9 [11.0, 79.3]** (5/14/1) | 618.6 | 666.8 | −1.3 [−17.9, 11.4] | 0 |
| S2 fixed roster, no DR credit | 9,724.6 | **−0.0 [−0.1, 0.0]** (0/20/0) | 0.8 [0.0, 1.9] | 0.8 | 0.0 | **0.14 (15%)** |
| S3 night-fault stress | 11,672.1 | 251.0 [183.5, 323.7] (19/1/0) | 625.3 | 835.4 | 96.9 | **1.25 (50%)** |
| S4 cloudy monsoon | 11,158.8 | 240.6 [172.7, 314.0] (17/3/0) | 582.9 | 781.6 | 77.2 | 0.07 (15%) |
| S5 weak DT, 1.5× chargers | 19,835.5 | 1,530.6 [978.5, 2,110.7] (18/1/1), −7.72% | 3,132.4 | **4,698.6 (−23.69%)** | 132.4 [−282.8, 516.5] (10/5/5) | **6.75 (100%)** |
| S6 comms degraded | 11,146.9 | 137.8 [98.4, 178.4] (14/6/0) | 618.6 | 733.4 | 1.7 [−54.2, 49.8] | 0.24 (10%) |

Reading:
- **S1 — today's fleet.** With 5% of inverter homes connected, device coordination alone is marginal (CI barely
  clears zero; 14 of 20 seeds show no material change). Early pilots need the advisory channel; device coordination
  becomes material from about 20% enrolment (§6).
- **S2 — the dependency that can zero everything.** If the DISCOM sheds on a fixed roster that does not credit a
  group's lower demand, the local reliability effect is nil for every arm — but coordinated deferral still causes
  0.14 h of readiness harm in 15% of seeds. Harm without benefit: in roster-only areas, deferral must not run (kill
  criterion K-2 in `10`). Group drawal in gap blocks still falls (2.49 MW per lakh participants) — a DISCOM-purchase
  benefit only.
- **S3 — night faults.** The reliability effect holds, but the readiness reserve (3 h of P90 night load) is not
  enough when faults are three times as frequent and longer: readiness harm in half of the seeds, up to 13.75 h in one.
- **S4 — cloudy monsoon.** Effect holds (240.6); less charging fits into the solar window (+57.9 kWh vs +118.3).
- **S5 — weak DTs.** The largest benefits *and* the largest harms. Coordinated cuts overload trips by 18.2 per seed
  (136.3 → 118.1) and hybrid by 48.9; but because fewer trips keep DTs energised, DT blocks above rating rise by 28.8
  (coordinated) and the loss proxy by 61 kWh; partial-state-of-charge dwell rises by 15.8 h per lead-acid home; readiness
  harm occurs in every seed (mean 6.75 h, max 19.75 h). Solar-window charging did **not** create new midday overloads:
  over-rating blocks in solar hours fell by 4.1 and the headroom guard deferred 569 home-blocks.
- **S6 — degraded comms.** 30% stale telemetry and a 6-hour outage halve the deferral volume (fail-safe: stale homes
  charge normally) and the effect falls 46% (255.2 → 137.8) without any invariant failure or gate veto.

## 5. Safety (KT-5) — what failed and why

The registered endpoint counts every block where an enrolled inverter home is de-energised with unserved critical load
in the coordinated arm but not in the baseline. On S0 holdout seeds it was positive in 7 of 40 seeds:

| Seed | Registered KT-5 (h) | Battery-attributable (h) |
|---|---|---|
| 920002 | 0.75 | 0.00 |
| 920007 | 0.75 | 0.75 |
| 920016 | 0.50 | 0.25 |
| 920021 | 0.25 | 0.00 |
| 920024 | 0.25 | 0.25 |
| 920031 | 0.50 | 0.50 |
| 920034 | 1.00 | 0.50 |

Two mechanisms (both seen on dev seeds and confirmed here):
1. **Re-allocation** (registered KT-5 > battery-attributable): the home's DT is shed in a block where it was not shed
   in the baseline, because rotation moved duty to it. The battery was at or above target; the outage is new.
2. **Post-decision events** (battery-attributable): a deferral was approved with the battery above the readiness target
   (no gate veto, no planner violation), and then an unforecast fault or a long shed outlasted the 3-hour reserve.

H2 fails as registered. The response is a design change for the next version, **not** a re-definition: (a) deferral is
suspended on feeders whose fault rate exceeds the S0 profile, (b) the readiness reserve becomes feeder-specific (fault
history), (c) the re-allocation share is reported to the DISCOM as an allocation-rule question. Any such change must be
developed on new development seeds and confirmed on a **fresh** holdout block (e.g. 930001–930040); the 920001–920040
results above stay as published. Until then the pilot gate G-B in `10` treats KT-5 > 0 as a stop condition.

**Consequence under the decision record.** `02` §6 pre-registered K-4: *KT-5 fails in simulation → the primary
mechanism reverts to D (advisory)*. H2 failed, so **K-4 is triggered**, and the team follows its own rule:

| Kill criterion (`02` §6) | Holdout evidence | Status |
|---|---|---|
| K-1 OEM cannot defer/cap recharge | Not testable in simulation | Open (owner/OEM) |
| K-2 recharge on target DTs too small | Not testable in simulation | Open (data pilot) |
| K-3 achievable enrolled share below the material share | Material from ≈ 20% enrolment (§6) vs today's 2–10% connected share (S1: 44.9, 14 of 20 seeds no material change) | **At risk** |
| K-4 KT-5 fails in simulation | 7 of 40 seeds > 0 (H2 fails) | **Triggered** |
| K-5 primary KPI CI includes zero | 235.5 [187.0, 286.8] | Not triggered |

Product shape stays E (hybrid). The **deployable default becomes D (advisory: forecast-driven SMS/IVR,
critical-load-first advice; no device control)**, which had no readiness harm in S0 (0 of 40 seeds) and needs no OEM.
Coordinated charging (B + C) is kept as a **gated research mechanism**: shown to work in simulation, held back by its own
safety endpoint until a redesigned readiness rule passes H2 on a fresh holdout. Two cautions apply to D as well: its
effect rests on an unvalidated compliance assumption (174.9 at 10% compliance vs 618.6 at 30%), and in the weak-DT
scenario its KT-5 is also positive (3.11 h; re-allocation and trip timing, since advisory never touches a battery).

## 6. Dose (enrolled share of inverter homes, coordinated, 20 seeds)

| Enrolled share | 5% | 10% | 20% | 40% | 60% | 80% | 100% |
|---|---|---|---|---|---|---|---|
| E | 44.9 | 66.6 | 146.4 | 255.2 | 362.4 | 508.3 | 608.2 |
| 95% CI | [11.0, 79.3] | [32.9, 106.4] | [96.8, 200.5] | [183.6, 331.3] | [242.5, 501.0] | [355.1, 685.0] | [432.6, 806.2] |
| Verdicts (benefit/none/harm) | 5/14/1 | 6/14/0 | 13/7/0 | 17/3/0 | 18/2/0 | 19/1/0 | 19/1/0 |
| KT-5 seeds > 0 | 0% | 5% | 5% | 15% | 15% | 20% | 10% |

The effect grows roughly linearly with enrolment (≈ 6 household-hours per 1,000 homes per percentage point). A majority
of seeds show a material benefit from 20% enrolment (KT-3 threshold estimate, simulated). Hybrid exceeds 660 at every
dose because the advisory channel does not depend on enrolment.

## 7. Sensitivities (coordinated unless stated, 20 seeds; reference S0 at 20 seeds = 255.2)

| Sensitivity | Baseline | E [95% CI] | Note |
|---|---|---|---|
| Exposure share 0.05 | 27,521.2 | 256.8 [177.0, 341.6] | KT-5 3.88 h, 85% of seeds — readiness harm rises when shedding is concentrated |
| Exposure share 0.30 | 7,408.6 | 160.9 [107.5, 216.7] | |
| Ownership low | 12,292.5 | 155.8 [94.5, 224.9] | Fewer devices to coordinate |
| Ownership high | 9,340.1 | 322.5 [190.6, 485.9] | |
| Readiness 2 h | 11,146.9 | 284.1 [199.7, 377.6] | More deferral, KT-5 20% of seeds |
| Readiness 6 h | 11,146.9 | 177.6 [129.0, 229.7] | Less deferral; KT-5 still 15% of seeds — a larger reserve alone does not remove KT-5 |
| Charger ×1.5 | 11,360.6 | 328.3 [225.7, 451.6] | 20/0/0 verdicts |
| Curtailment fraction 0.6 | 8,659.6 | 198.3 [114.7, 302.8] | |
| Curtailment fraction 1.0 | 12,166.6 | 277.4 [170.2, 404.7] | |
| **Advisory compliance 10%** (advisory arm) | 11,146.9 | **174.9 [123.8, 225.9]** (was 618.6) | Advisory's effect scales with an unvalidated compliance assumption; hybrid falls to 485.8 |
| No cold-load pickup | 10,369.9 | 206.3 [122.5, 312.3] | Result does not hinge on the A-3 model addition |
| No neutral-block deferral | 11,146.9 | 246.5 [176.4, 322.2] | Neutral-block deferral adds little |

## 8. Secondary metrics and adverse effects (S0, coordinated, 40 seeds; arm − baseline)

| Metric | Baseline | Change [95% CI] | Reading |
|---|---|---|---|
| CLHI outside gap windows (per 1,000 homes) | 2,091.5 | −0.48 [−1.41, 0.13] | Non-inferior outside W |
| Overload trips (per 400 homes) | 0 | 0 | No trips in S0 either way |
| DT blocks above rating | 12.1 | −5.85 [−7.6, −4.3] | |
| DT blocks above rating in solar hours | 0 | 0 | No midday overload from window charging |
| Maximum DT loading (%) | 104.5 | −2.47 [−2.79, −2.16] | |
| Post-restoration 1-h peak (kW) | — | −1.58 [−1.75, −1.40] | Stagger damps rebound |
| Group drawal in gap blocks (kWh) | 20,629 | −39.3 [−51.6, −27.8] (−0.19%) | Small at system level |
| Technical-loss proxy (kWh) | 3,710 | −4.28 [−4.80, −3.78] (−0.12%) | Negligible |
| Critical-load energy unserved (kWh) | 612.5 | −10.9 [−13.2, −8.6] | |
| **Partial-SOC dwell per lead-acid home (h)** | 4.33 | **+4.65 [3.55, 5.94]** (≈ 2×) | **Adverse:** lead-acid wear proxy doubles; wear impact unvalidated, needs OEM input |
| Enrolled blocks below readiness target (share) | — | +0.7 pp | Batteries fall below target after outages draw them down; no deferral is ever approved below target (invariant + gate) |
| System translation | — | 0.031 kW per participant → **3.09 MW per lakh participants** | ≈ 0.56% of MSEDCL's Sep 2026 554 MW average evening shortfall per lakh homes: a translation, not a system result |

## 9. Economics in one line (details: `10`)

At the assumed costs (₹100 platform + ₹60 OEM fee per participating home per year), **no arm is cash-positive for the
DISCOM** in S0: coordinated is the least negative (−₹38 per participant-year if DFPO credit is counted, −₹100 if not)
and the only arm with a positive societal total (+₹36 including reliability at ₹60/kWh VoLL). Weak-DT feeders (S5) are
where value concentrates (societal +₹1,006). These are assumption-driven figures on simulated results.

## 10. What these results do not show

- Nothing here is measured on a real feeder, household or device. Field effect sizes may be smaller or zero.
- The local reliability channel exists only under quota-style shedding that credits a group's lower demand (S2 = 0).
  Whether MSEDCL's load-relief practice behaves like this is unverified (KT-2).
- Device control assumes an OEM cloud API that can schedule charging for consenting homes (KT-1, unproven).
- Advisory compliance, override rates, battery state of health and night load are assumptions (07 §3).
- KT-5 (H2) failed; the coordinated policy is not ready for field use without the §5 changes and a fresh holdout.
- Re-allocation of shedding to other households is a fairness question the model can show but cannot settle.

## 11. Reproduce

```bash
make flex-calibrate      # context calibration report (dev seeds)
make flex-dev            # dev seeds, all scenarios (tuning allowed)
make flex-holdout        # holdout seeds — reproduces the numbers above on commit 898361c; not for tuning
```

Re-running the holdout writes a new `runs/flex/<UTC>-<hex>/` directory; on the frozen commit the numbers are identical
(deterministic named seed streams). The API's `GET /api/flex/results` serves the committed summary.

---

# Part II — protocol-v2 holdout: advisory-first validation (flex v2, run once on 2026-12-22)

> **SIMULATED.** Everything in Part II comes from flex v2 (`src/urjasetu/flex2/`) on SYNTHETIC households and
> transformers, with a system context calibrated to MSLDC September 2026 monthly statistics. No message was sent, no
> household behaviour was observed, and no utility, OEM or device was contacted. The household response values are
> ASSUMPTIONS (`03` B4). Part I above is the v1 holdout. It stays as published, but it is **no longer the headline**:
> its advisory gain came from the quota allocation rule (`15` §1).

## II.0 Provenance

| Item | Value |
|---|---|
| Protocol | `03_EXPERIMENT_PROTOCOL.md` Part II (protocol-v2), registered in commit `743a035` and pushed to `origin` before the run |
| Frozen commit | `743a0350eddfc9f5ca0b36360df555f40e716525`. The working tree was clean at run time (`git_dirty: false` in the manifest), and the run refuses to start otherwise. |
| Engine fingerprint | `b7b2498206a6416b`: flex-2.0, advisory-v2, shedding-regimes-v2, flex-metrics-2.0, flex-econ-1.1, protocol-v2, world flex-world-1.0. The v1 engine is unchanged (`1a7692718da31eec`). |
| Command (once) | `python -m urjasetu.flex2.cli suite --seeds holdout --confirm-holdout --tag holdout`, 02:16:25–02:25:16 UTC |
| Run directory (local, not committed) | `runs/flex2/20261222T022515Z-b923e039/`: 52 scenario files, `summary_compact.json` (SHA-256 `11fbe4f2…cfa06b`) and `MANIFEST.json` (SHA-256 `4b12d2d3…603b8bc2`) |
| Committed summary | `docs/prototype/results/flex2_holdout_summary.json` (SHA-256 `cd53a4ed…224ed95`), printed by `cli publish` after it verified the manifest. Committed unedited as `a358b68` before this write-up. |
| Seeds | V0: 949001–949060 (60). The other 51 scenarios, sweeps and sensitivities: 949001–949030 (30). No v1, calibration or development seed was used. |
| Statistics | Paired by seed (common random numbers): 10,000 bootstrap resamples of seeds, generator seed 20261223, 95% percentile intervals |
| Integrity | 0 invariant failures in 52 scenarios. `forecast_only` was identical to the baseline everywhere. Exogenous schedules were identical in every arm. No medical curtailment request was made. Charge-control commands occurred only in the gated arm F. Attribution closes in every arm. |
| Unit | One seed = 400 synthetic homes on 4 DTs for one 30-day stressed month (2,880 × 15-min blocks) |

**KPI conventions.**
- **CLHI-RG** counts critical-load household-hours of interruption inside renewable-gap blocks (actual deficit > 0),
  per 1,000 homes per 30 days.
- **Improvement** = baseline − arm, so positive means fewer interruptions.
- **Window demand reduction** = (baseline − arm) household demand inside each DT's advisory window, as % of baseline
  window demand. Rebound inside the window counts against it.
- **All-hours** variants drop the renewable-gap restriction. They matter where there is no system deficit (V6).

## II.1 Hypotheses, judged as registered

| H | Question | Holdout result | MPE / rule | Verdict (confidence) |
|---|---|---|---|---|
| H1 | Does A reduce household demand in the targeted windows? | V0: **1.27% [1.20, 1.34]** of baseline window demand. 0.097 kW per acting home-event. | ≥ 2.0% | **FAIL** (high: the whole CI is below the MPE) |
| H2 | Does B improve critical-load service at inverter homes during fixed interruptions, without changing the schedule? | V2 (DCL slots): inverter-home unserved critical kWh in W fell **4.7% [2.9, 6.7]**, from a baseline of only 0.77 kWh per 400 homes per month. The schedule was unchanged. V0 15% [0, 45] of 0.022 kWh; V17 0.2%; V18 3.3%. | ≥ 5% relative | **INCONCLUSIVE** (low: the CI straddles the MPE) |
| H3 | Does a reliability gain survive the fixed roster? | V0: A **0.0 [0.0, 0.0]** CLHI-RG on a baseline of 9,187.7. A gain survives an exogenous schedule only on weak 63 kVA DTs (V8): A +420.4 [327.0, 522.3], all of it physical (trips avoided). Quota mode (V1, HYPOTHETICAL): +90.6 [55.4, 122.9], which is allocation that moves shedding onto other homes. | ≥ 1% of baseline CLHI-RG | **FAIL** (high) on the registered V0 primary |
| H4 | Is the effect robust at low participation (10% compliance)? | `comp_0.10`: **0.41% [0.37, 0.44]** | ≥ 1.0% | **FAIL** (high) |
| H5 | Does the forecast find stress days with lead time? | POD 0.862, FAR 0.295, median lead 8.5 h (947 stress days pooled) | POD ≥ 0.70, FAR ≤ 0.50, lead ≥ 6 h | **PASS**, model-internal only (synthetic forecast against synthetic truth) |
| H6 | Is the combined effect attributable? | Attribution closes in V0, V2 and V8. V8 interaction (C − A − B) is −15.6 [−43.6, 12.4], so the CI spans 0. V0 and V2 interaction is 0. | Closes; interaction CI spans 0 or is ≤ 10% of C | **PASS** (moderate) |
| H7 | No new overload, no material household or readiness harm | V0 and V6 rows pass. **V8 fails** on gross harm against gross benefit: A 63.1 / 483.5 = 0.13, C 66.9 / 510.4 = 0.13, B 9.5 / 48.2 = 0.20, all above 0.10. Harm is grid-physical: an outage that moves when trips move. Harmed homes 0.69% (≤ 1%). Trips −5.87; commonly-energised over-rating blocks −11.0. | Every row passes every criterion | **FAIL** (moderate) |
| H8 | Is there a credible operator and payer pathway? | V0, A: DISCOM net **−₹26,553 a year with a DFPO credit** (−₹32,363 without), societal −₹30,457, per 400-home group. No payer is confirmed. | FAIL if the DISCOM is worse off even with DFPO | **FAIL** (high for this cost model) |

**Kill criteria triggered** (`03` B8):
- **K2-1 (H3 failed).** No material may say that advice reduces interruption hours under the fixed roster.
  Reliability statements are limited to physically overloaded DTs (V8-type) and to the quota mode, which is labelled
  HYPOTHETICAL.
- **K2-2 (H1 and H4 failed).** The demand reduction is a simulated estimate below the practical minimum, never a
  "meaningful" effect.
- **K2-3 (H7 failed for A and C).** Rebound and trip-timing harm on weak DTs is named in the deck and in the
  limitations, and any pilot must mitigate it first.
- **K2-4 (H8 failed).** A pilot is proposed only as a funded research pilot.
- **K2-5.** F stays research-only.

## II.2 The canonical scenario V0 (fixed roster, 100 kVA DTs, central assumptions; 60 seeds)

Baseline CLHI-RG is **9,187.7 [8,405.9, 9,983.0]**. Inverter homes account for 2.3 of it and homes without an
inverter for 12,173.9 (both per 1,000 homes of the group). Max DT loading is 105.3%, there are no overload trips, and
187.1 DT-blocks are shed in gap windows.

| Arm | CLHI-RG improvement [95% CI] | All-hours CLHI | Critical kWh (all hours) | Window demand reduction | kW per acting home-event | Helped / harmed homes |
|---|---|---|---|---|---|---|
| A, voluntary advisory demand curtailment (primary) | **0.0 [0.0, 0.0]** | 0.0 [0.0, 0.0] | 0.00 | **1.27% [1.20, 1.34]** | 0.097 | 0 / 0 |
| B, critical-load-first guidance | 0.07 [0.0, 0.22] | 0.1 [0.0, 0.3] | 0.00 [0.00, 0.01] | 0 (no demand change) | — | 0 / 0 |
| C, combined | 0.07 [0.0, 0.22] | 0.1 [0.0, 0.3] | 0.00 [0.00, 0.01] | 1.27% [1.20, 1.34] | 0.097 | 0 / 0 |
| G, forecast only (negative control) | 0.0 | 0.0 | 0.00 | 0.00% | — | 0 / 0 |
| F, coordinated charging (gated) | −0.0 [−0.07, 0.0] | −0.0 | −0.00 | 0.00% | — | 0 / 0.05 |

**Accounting bridge for A** (per seed: 400 homes, 30 days). There were 7.8 advisory days, with windows averaging
31.9 h per DT a month.
- Baseline window demand: 7,810 kWh, of which 3,248 kWh was advised curtailable load.
- Curtailed: **97.1 kWh**. Rebound: 29.1 kWh. Net: 68.1 kWh. **Shifted: 0.**
- Window demand reduction: 92.5 kWh.
- DT import in windows: −80.8 kWh. Grid import in gap blocks: −52.4 kWh. DT peak: −0.27 kW.
- Shed DT-blocks: 0 change. Trips: 0 change. Battery discharge: 0 change. CLHI-RG: 0.

**Why the reliability effect is exactly zero.** Under the fixed roster the whole-DT shedding schedule is computed
before any household acts, and it is identical in every arm (integrity check). At 100 kVA no DT trips. So lower
demand cannot shorten any interruption. B can only stretch a battery through an outage, and inverter homes already
ride through almost every V0 outage on backup (inverter-home unserved critical kWh in W is 0.022 per month).

**The causal funnel** (A, mean per seed-month, home-events):

| Requested | No channel | Opted out | Over cap | Sent | Delivered | Understood | Engaged = acted | New opt-outs |
|---|---|---|---|---|---|---|---|---|
| 3,058.3 | 617.0 | 129.7 | 451.8 | 1,859.8 | 1,676.7 | 1,106.2 | **310.4** | 32.0 |

Of the requested home-events, 10% led to an action. Every action needed a delivered and understood message. The
tests check this chain: no delivery or no understanding means no action (`tests/test_flex2.py`).

## II.3 What survives the fixed roster, and through which mechanism (H3 rows)

The attribution is in household-hours per seed (400 homes). Net per 1,000 homes = (benefit − harm) × 2.5.

| Scenario | Arm | Net CLHI-RG [95% CI] | Benefit: allocation / physical / battery | Harm: allocation / physical / battery | Trips change | Reading |
|---|---|---|---|---|---|---|
| V0 fixed roster, 100 kVA | A | 0.0 [0.0, 0.0] | 0 / 0 / 0 | 0 / 0 / 0 | 0 | No mechanism exists |
| V2 DCL slots G1 | A | 0.0 [0.0, 0.0] | 0 / 0 / 0 | 0 / 0 / 0 | 0 | Clock slots are exogenous |
| V2 DCL slots G1 | C | 1.1 [0.7, 1.6] | 0 / 0 / 0.45 | 0 / 0 / 0 | 0 | Battery only (B guidance) |
| **V8 weak 63 kVA DTs, fixed roster** | **A** | **420.4 [327.0, 522.3]** (2.3%) | 0 / **192.9** / 0.5 | 0 / **25.3** / 0 | **−5.87** | **Physical: fewer protection trips on overloaded DTs** |
| V8 | C | 443.5 [346.7, 547.8] (2.5%) | 0 / 203.0 / 1.1 | 0 / 26.8 / 0 | −6.27 | As A, plus a little battery |
| V6 local overload, no deficit, 70 kVA | A | 0 (no gap blocks). All-hours: **92.9 [36.7, 155.3]** | — | — | −0.53 | Physical, outside any renewable gap |
| V1 quota credit (**HYPOTHETICAL**) | A | 90.6 [55.4, 122.9] (0.85%) | **702.9** / 0 / 0 | **666.6** / 0 / 0 | 0 | **Allocation**: 126.5 homes helped and 73.6 harmed (max 11.5 h per home) |

- **Under an exogenous schedule** (fixed roster or DCL slots), advice changes interruptions only where a transformer
  is physically overloaded. It does so by keeping it below its protection limit. In V8 the benefit falls mostly on homes
  without an inverter (553.3 vs 9.3 per 1,000) and on low-income homes (LOW 483.3, MIDDLE 412.2, HIGHER 242.2). The
  same mechanism appears in V20 (63 kVA, 1.5× chargers): +467.8 [381.2, 558.7]. V23 (combined stress): +205.6
  [144.8, 272.2]. V24 (70 kVA, 80% rebound within 1 h): +97.8 [55.6, 147.1].
- **Under the hypothetical quota rule**, the net gain is the small difference of two large flows: shedding avoided by
  one DT is assigned to another. It exists only if a DISCOM adopted such a rule, and Circular 56 does not contain one
  (`15` §2).

## II.4 Participation: compliance sweeps (30 seeds each)

`comp_*` runs on V0 (fixed roster, 100 kVA). `comp_local_*` runs on V6 (70 kVA, no deficit, no shedding).

| Compliance (acts if understood) | 0% | 10% | 20% | 30% | 50% | 70% | 100% |
|---|---|---|---|---|---|---|---|
| V0 window demand reduction | 0.00% | 0.41% [0.37, 0.44] | 0.81% | 1.21% | 2.04% [1.87, 2.20] | 2.82% [2.59, 3.04] | 4.02% [3.70, 4.33] |
| V0 CLHI-RG improvement | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| V6 all-hours CLHI improvement | 0 | 39.5 [11.2, 79.1] | 81.2 | 92.9 | 139.4 | 151.2 | 163.8 [65.7, 277.6] |

The demand effect is close to proportional to compliance. Reaching the 2% MPE needs **about half** of the households
who understand a message to act (50%: 2.04% [1.87, 2.20], still straddling the MPE). No compliance level changes a
fixed-roster interruption.

## II.5 Scenario suite (A unless stated)

| Scenario | Regime | Baseline CLHI-RG | A CLHI-RG | A window reduction | A all-hours CLHI | C CLHI-RG |
|---|---|---|---|---|---|---|
| V0 canonical (60 seeds) | fixed roster | 9,187.7 | 0.0 | 1.27% | 0.0 | 0.07 |
| V1 quota credit | **HYPOTHETICAL** | 10,606.7 | 90.6 [55.4, 122.9] | 1.21% | 90.5 | 103.2 |
| V2 DCL slots G1 | DCL slots | 26,757.0 | 0.0 | 1.21% | 0.0 | 1.1 |
| V3 no-event control | none | 0.0 | 0.0 | 0.00% | 0.0 | 0.0 |
| V4 midday surplus | fixed roster | 9,595.5 | 0.0 | 1.20% | 0.0 | 0.0 |
| V5 steep evening ramp | fixed roster | 46,881.9 | 0.0 | 0.49% | 0.0 | 0.3 |
| V6 local overload, no deficit (70 kVA) | none | 0.0 | 0.0 | 0.91% | **92.9 [36.7, 155.3]** | 0.0 |
| V7 deficit, generous 160 kVA DTs | fixed roster | 9,605.0 | 0.0 | 1.21% | 0.0 | 0.0 |
| V8 weak 63 kVA DTs | fixed roster | 17,948.6 | **420.4 [327.0, 522.3]** | 0.48% | 1,047.9 | 443.5 |
| V9 / V10 low / high inverter share | fixed roster | 10,965.8 / 7,775.2 | 0.0 / 0.0 | 1.21% | 0.0 | 0.0 |
| V11 low compliance (10%) | fixed roster | 9,605.0 | 0.0 | 0.41% | 0.0 | 0.0 |
| V12 failed delivery | fixed roster | 9,605.0 | 0.0 | 0.68% | 0.0 | 0.0 |
| V13 delayed response | fixed roster | 9,605.0 | 0.0 | 0.96% | 0.0 | 0.0 |
| V14 high opt-out | fixed roster | 9,605.0 | 0.0 | 1.07% | 0.0 | 0.0 |
| V15 medical-heavy (10%) | fixed roster | 9,605.0 | 0.0 | 1.12% | 0.0 | 0.0 |
| V16 night faults ×3 | fixed roster | 10,361.1 | 0.0 | 1.21% | 0.0 | 0.0 |
| V17 poor battery health | fixed roster | 9,607.4 | 0.0 | 1.21% | 0.0 | 0.0 |
| V18 low SOC, slow recharge | fixed roster | 9,901.1 | 0.0 | 1.21% | 0.0 | 0.1 |
| V19 repeated events and fatigue | fixed roster | 9,605.0 | 0.0 | 0.64% | 0.0 | 0.0 |
| V20 63 kVA, 1.5× chargers | fixed roster | 19,176.9 | 467.8 [381.2, 558.7] | 0.48% | 1,436.8 | 556.9 |
| V21 forecast miss | fixed roster | 9,605.0 | 0.0 | 1.03% | 0.0 | 0.0 |
| V22 comms outage (5 days) | fixed roster | 9,605.0 | 0.0 | 1.12% | 0.0 | 0.0 |
| V23 combined stress | fixed roster | 19,155.4 | 205.6 [144.8, 272.2] | 0.24% | 578.1 | 218.0 |
| V24 severe adverse (70 kVA, heavy rebound) | fixed roster | 10,724.5 | 97.8 [55.6, 147.1] | 1.06% | 219.1 | 105.4 |

Reading the table:
- **V3 (no event) gives exactly 0** for every arm: no fictitious benefit.
- Delivery failure (V12), delays (V13), opt-out (V14), fatigue (V19) and forecast misses (V21) all shrink the demand
  effect, but none of them creates or removes a fixed-roster interruption.
- On weak DTs (V8, V20, V23) the local trigger fires on most days (V8: 29.9 advisory days a month, 106.9 window-hours
  per DT). The capped message volume therefore covers a smaller share of window demand (0.48%), yet it still avoids
  protection trips.

## II.6 Harm, fairness and safety

- **No harm where nothing changes.** In V0, V2, V3 and V6, A and C harm no household.
- **Weak transformers.**
  - In V8, A harms 2.8 homes per 400 on average (0.69%), by up to 0.75 h a month. Harm occurs in 47% of seeds, and
    the worst seed harms 82 homes. The cause is trip timing: a trip avoided at one time can occur at another, partly
    because rebound returns load later. Harm/benefit is 0.13, which fails the 0.10 criterion (H7).
  - **Avoided trips keep overloaded transformers energised.** In V8 A, the raw count of DT-blocks above nameplate
    *rises* by 11.6 [7.8, 15.7] a month: a DT that no longer trips stays on above its rating. On blocks energised in
    both runs, over-rating falls by 11.0 (3.3 new against 14.2 relieved), and H7 judges this comparison (`03` B6). The
    model has no thermal-ageing model, so whether more energised time above nameplate is acceptable is a utility
    engineering judgement (`18`).
  - In V23, A also shows battery-side harm in 2 of 30 seeds. The outage timing changed, so a battery ran out in the
    arm but not in the baseline. A gives no battery instruction.
- **Quota mode is a redistribution.** In V1, A helps 126.5 homes and harms 73.6, by up to 11.5 h a month. This is why
  quota credit can never be presented as a benefit without the DISCOM's own allocation rule and a fairness review.
- **Safety integrity.** Across all 52 scenarios:
  - zero medical curtailment requests;
  - zero charge-control commands outside F;
  - forecast-only identical to baseline;
  - fixed schedules identical across arms;
  - the advice text passes the unsafe-phrase check.
- **F (coordinated charging, gated)** is re-reported under the same gate:
  - battery-side harm in 5% of V0 seeds (3 of 60);
  - 20% in V2 (DCL slots);
  - 13% in V16 (night faults);
  - 33% in V8;
  - 83% in V23.
  It stays research-only (K2-5). Its V8 reliability gain (+876.0 [679.0, 1,091.4]) comes with that harm.

## II.7 Sensitivities (A, 30 seeds; V0-type world)

| Sensitivity | Window demand reduction |
|---|---|
| Reach low / high | 0.86% / 1.38% |
| Action size small / large | 0.51% / 1.96% |
| Rebound none / high (60%) | 1.26% / 1.15% |
| Propensity independent / persistent | 1.21% / 1.24% |
| Critical-first habit none / common; exposure share 0.05 / 0.30; no local trigger | 1.21% each |

CLHI-RG is 0.0 in every sensitivity. **No single household assumption brings A to the 2% MPE.** Even the large-action
sensitivity, in which acting homes cut 15–50% of curtailable load, reaches 1.96%.

## II.8 Economics in one paragraph (details: `10` Part II)

At assumed prices (SMS ₹0.20, IVR ₹1.00, platform ₹100 per programme home-year), A costs ₹33,877 a year per 400-home
group (312 programme homes). Against that, the DISCOM gains ₹3,420 of avoided purchase plus, only if counted, a
₹5,810 DFPO credit, and loses ₹1,906 of retail revenue. **DISCOM net is −₹26,553 a year with DFPO, −₹32,363 without.
Societal net is −₹30,457.** The cost per kW of window reduction is ₹11,662 a year. Even on weak DTs (V8), where
reliability is valued at VoLL ₹60/kWh (₹11,741), the societal net stays negative (−₹18,057). No payer has been
confirmed (H8).

## II.9 v1 against v2: why the headline changed

| | v1 holdout (Part I, quota allocation) | v2 holdout (fixed roster, causal funnel) |
|---|---|---|
| Advisory CLHI-RG effect | 606.5 [504.9, 712.9] (−5.4%) | **0.0 [0.0, 0.0]** in V0 |
| Where it came from | The group's lower load earned fewer shed blocks (quota rule) | No such rule under an exogenous roster |
| Under fixed roster | v1 S2: 0.8 [0.0, 1.9] | V0: 0.0, V2: 0.0 |
| Under quota | 606.5 | V1: 90.6 [55.4, 122.9]. Smaller: only homes that receive and understand a message can act (10% of requested home-events in V0), and the net is what remains after allocation moves shedding between homes (benefit 702.9 h, harm 666.6 h). |
| Weak DTs with 1.5× chargers | v1 S5: 3,132.4 (quota) | V20 (fixed roster): 467.8 [381.2, 558.7], physical only |

The two engines differ in their behaviour model and calibration, and they use different seeds. The numbers are shown
side by side to explain the change of claim, **not** as a benchmark comparison.

## II.10 What these results do not show

- Nothing is measured: no household received a message, and every reach and response value is an assumption.
- The fixed roster is the conservative reading of Circular 56 (2022). Whether it is in force at a given feeder is
  unverified (OA-11).
- The weak-DT benefit needs a DT that is genuinely overloaded and real DT loading data to find it. The model's
  protection is stylised (no thermal model, voltage or load flow).
- Forecast skill (H5) is model-internal.
- The 400-home group is not scaled to any city or state.
- Economics are assumption-driven. No price is a quotation.

## II.11 Reproduce

```bash
make flex2-holdout     # same commit -> identical numbers (deterministic named streams); never for tuning
python -m urjasetu.flex2.cli publish runs/flex2/<new dir> --purpose holdout | cmp - docs/prototype/results/flex2_holdout_summary.json
```

A re-run writes a new `runs/flex2/<UTC>-<hex>/`. Only the `source` block of the published file (run directory and
manifest hash) differs, because those name the new run. `GET /api/flex2/results` serves the committed summary, and
`/flex` shows its H1–H8 table.
