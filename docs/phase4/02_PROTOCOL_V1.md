# 02 — Protocol-v4 (Phase 4) and the Phase 4 decision gate

## Part A — registered before any Phase 4 engine code was written or any Phase 4 seed was run (2026-12-23)

_Status when Part A was committed:_
- _`00_RECONNAISSANCE.md` and `01_PRODUCT_VIABILITY_AND_CHALLENGE_ALIGNMENT.md` are written._
- _No `flex4` code exists. No calibration, development or holdout seed has been run._
- _The only Phase 4 computation so far is the system-context profile in `01` §3.1: scratch seeds 1–5 of the frozen
  generator, with no DT and no ranking._

_No threshold below is inherited from Phase 2 or Phase 3. Each one is derived here. None may be changed after a
development run. **Every result is SIMULATED.** The world is synthetic and is not claimed to match the MSEDCL fleet._

### A1. Question and hypotheses

> Can UrjaSetu help a distribution utility identify and act on the transformers most vulnerable during
> renewable-gap windows, better than simple transparent methods, and show that those actions improve reliability at
> an affordable and operationally credible cost?

| # | Hypothesis | Tested by |
|---|---|---|
| H1 | Identification: UrjaSetu's risk list puts more DTs that will have a gap-window protection event into the top 12 than every transparent comparator | G-R1…G-R5 |
| H2 | Outcome: under the same visits, budget and field rule, UrjaSetu's visit plan avoids more gap-window customer-interruption hours | G-O1…G-O3 |
| H3 | Gap specificity: the gain comes from conditioning on gap windows and roster restoration, not from generic DT stress | Classification only (A13) |
| H4 | Affordability: the platform beats spending its own cost on more of today's method | G-E1 |
| H5 | Safety and fairness: no overload is transferred, harm stays within limits, and low-income DTs are not neglected | G-O2, G-F |

### A2. Synthetic world (SIMULATED; every value an assumption unless a source is named)

#### A2.1 Network (one seed = one urban subdivision)

| Item | Registered value |
|---|---|
| Feeders | 6 × 11 kV feeders with 20 DTs each (120 DTs). DTs sit in a chain along their feeder |
| Area types | Each feeder has a dominant type: 2 dense low-income (`dense_li`), 1 `mixed`, 2 middle-income with rooftop PV (`mi_pv`), 1 `commercial`. Each DT takes its feeder's type with probability 0.7, otherwise one of the other three at random. Expected shares: 0.30 / 0.20 / 0.30 / 0.20 |
| Ratings | `dense_li` 63/100/200 kVA with probabilities 0.35/0.45/0.20; `mixed` 0.20/0.50/0.30; `mi_pv` 0.10/0.45/0.45; `commercial` 0.10/0.40/0.50 |
| Archetype | Urban LT distribution box only (MMC:MSC/DB/01/2018). 63 and 100 kVA have 2 outgoing circuits, 200 kVA has 3. One single-pole MCCB per circuit per phase, fixed setting 60/90/120 A. Incoming gG fuse 100/160/315 A. Full-load current 84/133/270 A per phase, at 433 V |
| Customers | Rating × customers per kVA (`dense_li` 2.0, `mixed` 1.3, `mi_pv` 0.9, `commercial` 0.6) × lognormal(0, 0.25), rounded. They are split over circuit-phases in proportion to load share. The expected mean is **22.2 customers per circuit-phase** |
| Neighbours | The adjacent DTs on the same feeder. Spacing U(0.15, 0.45) km. An existing normally-open LT tie with probability 0.3 per adjacent pair. Otherwise a new LT link can be built, of length 0.5 × spacing, clipped to 0.10–0.40 km |
| DT meters | A random 80% of DTs (primary). 35% in a sensitivity: the national installed share under RDSS, 18.5 of 52.53 lakh, research branch |

#### A2.2 Loads

- **Per-phase current**, phase p, circuit c, 15-minute block t:
  `I_cp(t) = c_cp · 3w_p · ρ · (1+g)^((day−90)/365) · shape_area(t) · f_d · exp(0.05·e_cpt) · I_FL − PV_cp(t)`
- **Loading.** ρ is the DT's typical-day peak loading, lognormal with median ρ_med and σ = 0.20, truncated to
  0.35–1.45. ρ_med is calibrated (A2.4).
- **Growth.** g ~ U(0.02, 0.08) per year.
- **Phase shares w.** Dirichlet(α·1). α is 25 for `dense_li`, 40 for `mixed`, 50 for `mi_pv` and 35 for
  `commercial`. A random 12% of DTs are badly unbalanced, with α = 6.
- **Circuit shares c.** The DT's base split is Dirichlet(5·1). Each phase is Dirichlet(60 × base).
- **Day factor.** `f_d = exp(0.04·z_d + 0.05·a_d)`.
  - z_d is the standardised daily mean demand of the system context.
  - a_d is AR(1), with φ = 0.6 and unit variance.
- **Daily shapes** (hourly, peak 1.0, interpolated to 15 minutes; illustrative assumptions):

| Hour | 0 | 2 | 4 | 5 | 6 | 8 | 10 | 12 | 14 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `dense_li` | .45 | .37 | .38 | .48 | .62 | .60 | .48 | .48 | .46 | .55 | .70 | .88 | 1.0 | .97 | .86 | .70 | .55 |
| `mixed` | .42 | .35 | .36 | .44 | .56 | .66 | .70 | .70 | .67 | .72 | .80 | .92 | 1.0 | .96 | .85 | .68 | .52 |
| `mi_pv` (gross) | .62 | .50 | .46 | .52 | .62 | .62 | .52 | .58 | .60 | .62 | .70 | .82 | .92 | .98 | 1.0 | .92 | .76 |
| `commercial` | .25 | .21 | .22 | .24 | .30 | .60 | .92 | 1.0 | .99 | .93 | .88 | .82 | .75 | .62 | .45 | .33 | .28 |

  Unlisted hours are in `flex4/config.py`. They are frozen in Part B with this table, and every listed value equals
  this table. `commercial` peaks in solar hours, outside the gap windows (§13 of the mission). `mi_pv` peaks at 21:00.

- **Rooftop PV.**
  - Capacity: `mi_pv` U(0.15, 0.35) kWp per kVA; `commercial` U(0, 0.10); others 0.
  - Output: capacity × the frozen clear-sky shape × the context's daily clearness. Rooftop and system solar
    therefore share the weather.
  - The current is the magnitude of the net load. PV is spread across phases and circuits like the load.

#### A2.3 System context and roster

- **Context.** `make_context(V2_CONTEXT, seed, 120)`: the frozen v1 generator with the v2 calibration.
  - Days 0–89 are history. The decision is taken at 00:00 IST on day 90. The horizon is days 90–119 (30 days).
  - Time zone IST; 15-minute blocks.
- **Gap window W.** The context's `gap_window` (deficit > 0).
- **Roster** (synthetic; not MSEDCL policy):
  - One random feeder is exempt (essential services). The other five rotate in a random cyclic order.
  - At each SLDC curtailment event (a run of blocks with curtailment > 0), the next n feeders are shed for the
    whole event, where n = max(1, round(5 × the event's peak shed fraction)).
  - The roster is identical in every method and variant.

#### A2.4 World calibration (one knob, registered before it is run)

- **Knob.** ρ_med is set by bisection on calibration seeds **960001–960010**.
- **Target.** Under no action and the primary truth (A3), the mean share of DTs with a gap-window event (A7) in the
  horizon is 0.15 ± 0.01.
- **Why 0.15.** About 18 at-risk DTs per subdivision, so a perfect top-12 is 12/12 and a random one about 2/12.
  That leaves room for every metric. It is a design choice, not a fleet statistic.
- **Constraints.** No ranking method is run during calibration. The value is recorded in Part B, and a low-stress
  world (0.9 × ρ_med) is a registered sensitivity.

### A3. Protection, restoration and surge (the simulated "truth")

**MCCB, per circuit and phase** (clause 7.2 of MMC:MSC/DB/01/2018; m = current ÷ fixed setting; times in minutes):

| m | Clause 7.2 | Conservative (fastest permitted) | Lenient (slowest permitted) |
|---|---|---|---|
| 1.05 | > 2.5 h | 150 | 1,440 |
| 1.2 | > 10 min and < 2 h | 10 | 120 |
| 1.3 | < 30 min | 6.9 (interpolated) | 30 |
| 1.4 | < 10 min | 4.8 (interpolated) | 10 |
| 2.5 | < 1 min | 0.31 (interpolated) | 1 |
| 4.0 | ≥ 2 s | 0.033 | 0.16 (extrapolated) |

- **Curves.**
  - Interpolation is log-log between the defined points.
  - Conservative is defined by (1.05, 150), (1.2, 10) and (4.0, 2 s). Its interpolated values satisfy every upper
    bound in the clause.
  - Nominal is the log-time midpoint of the two curves (u = 0.5).
  - **Banded** is the primary truth: each device draws u ~ U(0, 1) and uses
    `ln t = (1−u) ln t_cons + u ln t_len`.
- **Accumulator D.**
  - D += 15/t(m) per block with m ≥ 1.05.
  - D is unchanged when 1.0 ≤ m < 1.05, and reset to 0 when m < 1.0.
  - It trips when D ≥ 1, and supply is lost from the next block.
  - The spec gives no cooling characteristic, so the reset is a stated rule, not a time constant.
  - The instantaneous region cannot be reached by 15-minute loads and is not modelled.
- **Incoming fuse, per phase** (IS 13703 (Part 1):1993 Table II, gG).
  - Conventional time T_c is 2 h for 100 and 160 A, and 3 h for 315 A.
  - F += 15/T_c per block with current ≥ x·In, and 15/(T_c/4) at ≥ 2·In (assumption). F resets below In, and the
    fuse operates at F ≥ 1.
  - x is 1.25 (conservative), 1.6 (lenient) or 1.425 (nominal). Banded draws x ~ U(1.25, 1.6) per fuse.
  - An operation takes the whole phase of the DT off.
- **Transformer.** No thermal or ageing model, and no time constant is invented. Hours above 100% and 120% of rating
  are reported only.
- **Restoration after a local operation** (assumption, anchored below the MERC SoP 2021 urban fuse-off standard of
  3 h):
  - MCCB reset: triangular(0.5, 1.5, 4.0) h, mean 2.0 h.
  - Fuse replacement: triangular(1.0, 2.5, 6.0) h, mean 3.17 h.
  - Draws are pre-assigned per device and event index, so every method sees the same random numbers.
- **Restoration surge (cold-load pickup; assumption, no Indian measurement).**
  - After any restoration that follows an outage of T_out ≥ 15 min (roster or local):
    `M(t) = 1 + (k−1) · min(1, T_out/60 min) · exp(−Δt/45 min)`.
  - Primary k per DT ~ triangular(1.05, 1.20, 1.35).
  - Variants: **none** (k = 1) and **high** (k ~ triangular(1.2, 1.4, 1.6)).
- **Truth variants.**
  - Primary: banded protection and primary surge.
  - Sensitivities: all-conservative, all-nominal, all-lenient; surge none; surge high.

### A4. Decision-time data (cut-off 00:00 IST on day 90; nothing later is visible)

| Data | Registered model |
|---|---|
| DT meter (metered DTs) | 15-min per-phase current (sum of in-service circuits) for days 0–89, ±1% noise. Blocks with the DT's supply off (roster shed, fuse operated) are flagged as supply-off. A tripped MCCB is not flagged: the phase current just drops |
| Quality variants (metered DTs) | **D0** complete; **D1** 20% MCAR; **D2** 20% MNAR; **D3** 1-day lag (day 89 unavailable); **D4** 20% MCAR + lag; **D5** 20% MNAR + lag; **D6** 45% MNAR + lag (stress). MNAR: a block (all phases) is missing with probability 3p at the DT's own top-20% load blocks and p otherwise, so the mean is the stated share |
| Quarterly reading (circular) | Per circuit-phase clamp reading (±2%) at one random block in the DT's peak period (`dense_li` and `mixed` 19:00–21:45, `mi_pv` 20:00–22:45, `commercial` 11:00–15:45), on a random day in days 0–89 for 85% of DTs, otherwise 91–180 days before day 90 (back-cast with growth and a random day factor) |
| Billed energy | Σ over days 60–89 of the net load in kWh × billing efficiency (`dense_li` 0.80, `mixed` 0.92, `mi_pv` 0.97, `commercial` 0.95). This models unbilled use and net metering (assumption) |
| Complaints | Each local protection operation in days 0–89 is recorded with probability 0.75, with DT, circuit and time |
| Roster log | Exact |
| System history | The context's deficit and curtailment for days 0–89 |

### A5. Methods (each gets exactly K visits, the same field rule, budget, costs, world and roster)

| Code | Method | Ranking score (higher first) |
|---|---|---|
| Q | Quarterly peak-load review, inspired by the 2016 circular (not claimed to be MSEDCL's procedure) | max over phases of the sum of circuit readings ÷ full-load current, from the latest quarterly reading. Ties: higher imbalance |
| B | Billed energy (weak baseline) | Billed kWh ÷ rated kVA |
| R | Random | Seeded permutation |
| S | Simple physics rule, all hours | Metered with ≥ 50% valid blocks in days 62–89: 99th percentile of the highest phase's current ÷ full-load current. Otherwise Q's score |
| G | Simple physics rule, gap windows only | As S, over the historical gap-window and post-restoration blocks only (W_ext, A7). Otherwise Q's score |
| H | Event history (common reliability practice; not claimed to be MSEDCL's) | Recorded complaints in days 0–89. Ties: S's score |
| **U** | **UrjaSetu** | **Risk list:** P(event), ties by expected consequence. **Visit plan:** expected avoided gap-window customer-interruption hours from the action the field rule is predicted to take, ties by P(event) |
| O-stress | Oracle, ranking upper bound only, not deployable | Realised no-action gap-window customer-interruption hours |
| O-benefit | Oracle, outcome upper bound only, not deployable | Realised avoided gap-window customer-interruption hours of each DT's field-rule action, in isolation |
| U-allhours | Ablation | U, with W_ext replaced by all hours and the surge switched off |
| U-risk | Ablation | U's risk list used as the visit plan |

**UrjaSetu's model** (its structure is registered here; its internal parameters may be tuned in development, A12):

- **Twin.** For each DT, the model builds replays of the horizon and runs them through its own protection model.
  - Each replay draws 30 days, with replacement, from the last 56 history days. A drawn day carries:
    - the DT's observed per-phase profile;
    - that day's system gap mask;
    - the roster mask of the DT's feeder.
  - Missing blocks are imputed from the DT's own block-of-day median, and are never treated as measured.
  - Circuit shares come from the latest quarterly reading. Each replay perturbs them with
    Dirichlet(κ × shares), where κ falls with the reading's age.
  - Protection uses the **nominal** curve and fuse threshold, a surge of k = 1.2 and τ = 45 min, and the mean
    restoration times.
  - The model never sees the device bands, the surge factors or the restoration draws.
- **Unmetered DTs.** The profile is the mean shape of metered DTs of the same area type in the subdivision, scaled to
  the quarterly reading at its time of day.
- **Outputs per DT:**
  - P(event): the share of replays with a gap-window event;
  - consequence: the mean gap-window customer-interruption hours;
  - confidence (High / Medium / Low), from coverage, valid share and reading age;
  - reason codes;
  - the predicted action, with its feasibility and cost;
  - priority: the twin's avoided customer-interruption hours under that action, with its lead time.

### A6. Actions, field rule, budget and costs

The field rule, thresholds, costs and lead times are in `01` §6.1–§6.2. They are registered here unchanged:
- rebalance at ≥ 90% when an even split gives ≤ 85%;
- transfer at ≥ 95% (or ≥ 90% when balanced), with the receiver ≤ 85% and the donor brought to 80%;
- augmentation proposed at ≥ 95%;
- rebalancing moves shares 70% of the way to equal.

| Item | Registered value |
|---|---|
| Visits | K = 12 per cycle. Visit r (0-based, in the method's order) happens on day 90 + ⌊r/2⌋. The visit measures every circuit-phase at one random block of the DT's peak period (A4), ±2% |
| Corrective budget | B = ₹3,00,000 per cycle, spent in visit order. Work that does not fit is deferred and has no effect |
| Costs (central) | Visit ₹2,500 (A). Rebalance ₹8,000 (A). Tie transfer ₹5,000 (A). Link transfer: Cost Data 2024-25 item 1401 tender ₹3.332 lakh/km × length + ₹10,000 (A). Augmentation, proposed only: items 1301 ₹2.345 lakh, 1302 ₹4.196 lakh, 1203 ₹3.445 lakh (tender). DPR rates are a sensitivity |
| Lead times | Rebalance U{3…7} days; tie U{2…5}; link U{14…28}; augmentation U{60…180}, so it never completes in the horizon. Draws are per DT and action, common to every method |
| Planned outages | Rebalance: 1 h for all the DT's customers. Tie: 1 h, and link: 2 h, for the moved customers. All at 11:00 on the completion day. The change takes effect at 12:00 |
| Transfer | Moves a share of the donor's most loaded circuit (all phases, its customers, its own load shape) to the receiver's least loaded circuit. The share is the smallest that brings the donor to 80%, capped by the receiver check and by 0.6 |
| Receiver check | The receiver's 99th-percentile phase current from its DT meter (else its quarterly reading), plus the moved current, must stay ≤ 85% of its full-load current and ≤ 85% of the receiving circuit's MCCB setting. If both neighbours fail, there is no transfer |

### A7. Endpoints and formulas (sign: avoided = no action − method; positive is better)

- **Extended gap window of feeder f:** `W_ext(f) = W ∪ R_f`, where R_f is the 3 h after every end of a rostered
  shed of f.
- **Local interruption.**
  - A circuit-phase is out because of an MCCB trip or a fuse operation on its phase.
  - Blocks when its feeder is shed by the roster are excluded, because supply is off anyway.
  - Planned works are counted separately.
- **Customer-interruption hours (CIH):** `Σ_blocks Σ_cp n_cp · 0.25 h · out_local(cp, block)`.
  - `gap CIH` restricts this to blocks in W_ext(f).
  - `all-hours CIH` counts every block and adds planned-works CIH.
- **Event label `y_i`.** DT i has at least one local operation whose outage overlaps W_ext in days 90–119, with no
  action.
- **Critical DT.** Gap CIH ≥ 88 (twice δ_O, A8).
- **Ranking metrics (K = 12):** P@K, R@K, NDCG@K (gain = no-action gap CIH), average precision, FPR@K,
  missed-critical (critical DTs outside the top K), Brier score, and Brier skill score against π. π is the
  development mean prevalence, fixed in Part B.
- **Outcome metrics:**
  - avoided gap CIH and avoided all-hours CIH;
  - unserved energy;
  - harmed DTs: unplanned local CIH higher than with no action;
  - receivers with more operations than with no action;
  - money spent, deferred works and capex proposed;
  - the action mix.
- **By group:** area type, rating and critical status.

### A8. Gate criteria (each must PASS for the Phase 4 claim)

| # | Criterion | Rule (A10) |
|---|---|---|
| **G-R1** | ΔP@12 = P@12(U risk list) − P@12(X), for **each** X in {Q, B, R, S, G, H}, primary world, D0 | D2-8, δ_R = 1/12 |
| **G-R2** | G-R1 against each X also passes under **D4** (20% MCAR + lag) and **D5** (20% MNAR + lag) | D2-8, δ_R = 1/12 |
| **G-R3** | missed-critical(U) − missed-critical(X), for each X | Non-inferiority, margin 0.5 |
| **G-R4** | P@12 of U's risk list (false alerts manageable: at most half the visits find no event) | Level, θ = 0.5 |
| **G-R5** | Brier skill score of U's P(event) against π. Every top-12 DT has ≥ 1 reason code | D2-8, δ = 0; the reason check is deterministic |
| **G-O1** | Δ avoided gap CIH = U visit plan − X, for each X, primary world, D0 | D2-8, δ_O = 44 |
| **G-O2** | (a) U's avoided all-hours CIH, planned works included; (b) mean harmed DTs per subdivision; (c) pooled share of U's executed transfers whose receiver gains an operation | (a) D2-8, δ = 0; (b) ≤ 1.2 (1% of DTs); (c) ≤ 0.10 |
| **G-O3** | Negative controls N1–N8 (A9) | Deterministic |
| **G-E1** | Avoided gap CIH of U (K = 12, B) minus each X with the platform's cost spent on more of X: (i) K = 12 + ΔK, B; (ii) K = 12, B + ΔB | D2-8, δ = 0, both |
| **G-F** | Recall of `dense_li` at-risk DTs in U's top 12 ÷ overall recall (pooled over seeds) | Level, θ = 0.8 |

**Derivations** (none comes from a result):

- **δ_R = 1/12.** One more truly at-risk DT among the 12 visits of a cycle. It is the smallest change an engineer
  would notice in a month.
- **δ_O = 44 customer-hours per subdivision per 30 days.** One typical MCCB interruption: 22.2 customers per
  circuit-phase (A2.1) × the 2.0 h mean reset time (A3). The Phase 3 values (1%, ₹50) are not used.
- **Critical = 88.** Two typical interruptions in 30 days.
- **Non-inferiority margin 0.5.** UrjaSetu may not miss, on average, half a critical DT per subdivision more than
  any baseline.
- **θ = 0.5 for false alerts.** A judgement. With 12 slots, a list where most visits find nothing would not keep an
  engineer's trust. It is stated as a judgement, not a sourced figure.
- **Harm ≤ 1% of DTs**, and transfers that hurt the receiver in **≤ 10%** of cases. The headroom check uses the
  engineer's imperfect data, so some error is expected. More than one in ten would make transfers unsafe to
  recommend.
- **ΔK = 2 and ΔB = ₹5,000.** The platform's assumed running cost of ₹5,000 per subdivision per month (A),
  converted at ₹2,500 per visit (A).
  - The platform passes G-E1 only if it beats both alternative uses of the same money.
  - Sensitivity ₹15,000 gives ΔK = 6 (reported).
- **θ = 0.8 for fairness.** UrjaSetu may not find low-income at-risk DTs at less than four-fifths of its overall
  rate. Billing-based targeting is expected to fail this (A4, unbilled use).

### A9. Negative controls (run on development seeds, and in the holdout on seeds 969001–969010)

| # | Control | Configuration | Required result |
|---|---|---|---|
| N1 | Adequately rated, no event | ρ_med × 0.55, balanced (α = β = 200) | No-action CIH = 0. Avoided CIH = 0 for every method. U's mean P(event) < 0.05 |
| N2 | No gap and no local stress | N1, and the context's deficit and curtailment set to 0 | Gap CIH = 0 for every method. U's P(event) = 0 for every DT |
| N3 | No intervention available | No ties, no links, no imbalance (α = β = 200) | No executed corrective work. Avoided CIH = 0 for every method |
| N4 | Data too poor for confidence | Coverage 0%, and every quarterly reading 91–180 days old | No DT has High confidence. Results reported |
| N5 | Receiver headroom infeasible | Every DT's ρ ≥ 0.90 | Executed transfers = 0. Receiver harm = 0 |
| N6 | Cost exceeds budget | B = ₹0 | No executed corrective work. Avoided CIH = 0. Deferred works reported |
| N7 | Random ranking | Primary world | The CI of mean P@12(R) − mean prevalence covers 0 |
| N8 | Fixed protection | (a) Protection never operates; (b) corrective works disabled (inspection only) | (a) CIH = 0 everywhere; (b) avoided CIH = 0 for every method |

### A10. Statistics and verdict rules

- **Unit.** The seed (one subdivision). Comparisons are paired on the same seed.
- **Bootstrap.**
  - Percentile, with 10,000 resamples of seeds with replacement.
  - `numpy.random.default_rng(4004)`, 95% intervals.
- **D2-8 (effects).**
  - **PASS** if mean ≥ threshold and CI lower bound > 0.
  - **FAIL** if the CI upper bound < threshold, or mean ≤ 0.
  - Otherwise **INCONCLUSIVE**.
- **Level** (θ):
  - **PASS** if CI lower bound ≥ θ.
  - **FAIL** if CI upper bound < θ.
  - Otherwise **INCONCLUSIVE**.
- **Non-inferiority** (margin M):
  - **PASS** if mean ≤ 0 and CI upper bound < M.
  - **FAIL** if CI lower bound > 0.
  - Otherwise **INCONCLUSIVE**.
- **Limits.** G-O2(b) and (c) are compared as point estimates: the seed mean, and the pooled share.
- **Aggregation.** Every criterion must PASS (an intersection-union test, so there is no multiplicity
  correction).
  - Any FAIL makes the Phase 4 claim **not supported**.
  - Otherwise any INCONCLUSIVE makes it **not demonstrated**.

### A11. Seeds (enforced in `flex4/seeds.py`)

| Purpose | Seeds |
|---|---|
| World calibration (no-action outcomes only) | 960001–960010 |
| Development (tuning allowed) | 961001–961040 |
| Demonstration and user interface (never a gate) | 965001–965010 |
| **Holdout (run once, from the clean registered commit)** | **969001–969060** |
| Forbidden | Every earlier range: 20261121–130, 20261201–230, 910001–030, 920001–040, 930001–040, 941001–030, 942001–020, 943001–040, 949001–060, 951001–040, 952001–040, 959001–060 |

### A12. What development may and may not change

- **May change** (on calibration and development seeds only, every change recorded in Part B):
  - UrjaSetu's internal parameters: replays, day pool, share uncertainty κ, imputation, confidence rules, reason codes
    and tie-breaks;
  - bug fixes in any module;
  - ρ_med, through the A2.4 procedure only.
- **May not change:**
  - any gate threshold, endpoint or verdict rule;
  - the comparators' definitions (bug fixes excepted);
  - the field rule and its thresholds;
  - costs, lead times, K and B;
  - the truth assumptions (A3), the world's distributions (A2) and the data variants (A4);
  - the seeds.

### A13. Decision procedure and product classification

1. Calibrate (A2.4). Develop on 961001–961040. Record the development verdict of every criterion **before** Part B.
2. Register Part B: frozen fingerprint, every tuned parameter, π and ρ_med. **Commit and push it before any holdout
   seed is run.**
3. Run the holdout **once**, whatever the development outcome. Never rerun it, and never move a threshold.
4. **Classification:**
   - **Supported:** every criterion PASSES.
     - It is **gap-specific** if U also beats U-allhours on avoided gap CIH (D2-8, δ = 0).
     - Otherwise it is **generic DT-stress prioritisation that reports gap windows**.
   - **Inspection-prioritisation aid only:** the G-R criteria pass but G-O1 does not. There is no reliability claim.
   - **Not supported:** any G-R criterion fails. The best transparent method is the honest recommendation.
   - **Conditional:** the claim is also reported as conditional on the surge if U's gain over the best baseline
     disappears (mean ≤ 0) with surge none.
   - **Augmentation reliance:** reported as the share of recommended rupees that is capital. It is flagged if
     above 50%.

### A14. Run matrix (holdout; development uses the same matrix on its own seeds)

| Block | Worlds and variants | Use |
|---|---|---|
| Primary | Primary truth, 80% coverage, D0…D6, K = 12, B = ₹3 lakh | Every gate (D4 and D5 for G-R2) |
| Truth sensitivity | Conservative / nominal / lenient protection; surge none / high; D0 | Reported. Surge none feeds the "conditional" flag |
| Data sensitivity | 35% coverage with D0 and D5; low-stress world (0.9 × ρ_med) with D0 | Reported |
| Economics sensitivity | K = 6 and 24; B = ₹1 lakh and ₹6 lakh; DPR rates; visit ₹1,500 / ₹4,000; platform ₹2,000 / ₹15,000 (G-E1 recomputed); D0 | Reported |
| Controls | N1–N8 on 969001–969010 | G-O3 |

If the full matrix cannot run on all 60 holdout seeds, Part B may register fewer seeds for the **sensitivity** blocks
only, before the holdout. The primary block always uses all 60.

---

## Part B — registered after development and before any holdout seed was run (2026-12-23)

_Status when Part B was committed:_
- _The calibration ran once, on 960001–960010 (B2)._
- _Development ran six times, on 961001–961040 only (B6, and `05` §3.2)._
- _Demonstration seeds 965001–965010 were used only by the watch-list report, its API and their tests._
- _**No holdout seed (969001–969060) has been run.** `cli holdout` refuses to start without this registration, and
  no run directory carries the holdout tag._
- _Every result is SIMULATED._

### B1. Frozen code

Registered flex-4.0 code fingerprint: `6a87f84da1d88523`

- **What it covers.** The SHA-256 of the engine modules `__init__`, `config`, `seeds`, `world`, `protection`,
  `data`, `ranking`, `actions`, `metrics`, `experiment` and `gate` (`flex4/`). It also covers the frozen v1 and v2
  fingerprints (`1a7692718da31eec`, `b7b2498206a6416b`), which include the context generator and calibration that
  flex-4.0 imports.
- **What it excludes.** Presentation code, which changes no result: `cli`, `scenarios` (the §13 suite), `report` (the
  watch-list report) and `api`.
- **What the holdout command checks.** `make flex4-holdout` (`cli holdout --confirm-holdout`) refuses unless:
  - the tree is clean and committed;
  - the current fingerprint equals the line above;
  - π is registered;
  - no earlier protocol-v4 holdout exists.
- **Configuration digests** (`config.py`): UrjaSetu's model `922c74995d8d798e`; the primary registry (world, truth,
  D0, actions, UrjaSetu) `5226cb31a6533971`.

### B2. World calibration (A2.4): ρ_med = 0.6438

The run is `runs/flex4/20261223T082334Z-64944471`. It ran from the clean commit `c2e53e1`, at fingerprint
`1543c413b51a5266`, on 960001–960010. It took 13.6 s and computed no-action outcomes only. The bisection over
[0.40, 1.00] stopped at the target, 0.15 ± 0.01:

| ρ_med | 0.40 | 1.00 | 0.70 | 0.55 | 0.625 | 0.6625 | **0.6438** |
|---|---|---|---|---|---|---|---|
| Mean gap-window event share | 0.004 | 0.708 | 0.238 | 0.057 | 0.123 | 0.175 | **0.150** |

On the 40 development seeds the same value gives a prevalence of 0.152 [0.143, 0.161]. The value is
`config.RHO_MED_CALIBRATED`.
Published as `results/flex4_calibration.json` (SHA-256 `113c512346d7cb8f…`), from the run's verified manifest.

### B3. π = 731 / 4,800 = 0.1523

This is the development mean prevalence (A7). On primary/D0 with no action, 731 of the 4,800 DT-cycles
(40 seeds × 120 DTs) had a gap-window event. The value is `gate.PI_REGISTERED`, and G-R5's Brier skill score uses it.

### B4. UrjaSetu's registered parameters (A12)

Values from Part A's model (`c2e53e1`) carry over unless a development change is named. The runs and their effects
are in `05` §3.2.

| Parameter | Registered value | Change |
|---|---|---|
| Replays per DT | **64** | D-4 (was 32) |
| Day pool | last 56 history days | — |
| Circuit-share uncertainty | Dirichlet(κ × shares), κ = 150 for a fresh reading, halving every 60 days of age | — |
| Twin protection | the nominal curve and fuse threshold; surge k = 1.20, τ = 45 min; mean restoration times | — |
| Minimum valid share | 0.20 (below this a metered DT is modelled like an unmetered one) | — |
| Censoring masks | 16 blocks after each recorded complaint where no step was found (was 8); blocks below 0.75 × the 90th-percentile block-of-day reference where that reference is ≥ ½ the MCCB setting | D-1 |
| Step reconstruction | **on**: minimum circuit share 0.25; the circuit's estimated current before the step ≥ 0.90 × its setting; ratio tolerance 0.12; restoration step ≥ 0.50 × the expected jump; at most 16 blocks | D-2 |
| Imputation | the DT's block-of-day median, then the 90th-percentile reference, then the overall median; never shown as measured | D-1 |
| Risk-list ties | recorded complaints, then consequence | D-3 |
| Confidence | High: metered, ≥ 70% valid, reading ≤ 90 days old. Low: (unmetered or < 30% valid) and reading > 90 days old. Otherwise Medium | — |
| Predicted-action start | 3 days after the decision | — |

### B5. Implementation decisions where Part A was silent (none moves a threshold)

| Topic | Registered implementation |
|---|---|
| Smallest transfer | A transfer of less than 10% of the circuit (`MIN_TRANSFER_SHARE`) is not issued. The next neighbour is tried, then augmentation (if the DT is at ≥ 95%), then watch |
| Transfer clause (A6) | Literal reading. Transfer when the DT is at ≥ 95% of its full-load current, **or** a circuit-phase is at ≥ 90% of its setting while the even split is also ≥ 90%. Under the specification the second clause implies the first, but it is kept as registered |
| Method G | It uses the DT meter only when ≥ 50% of the window is valid **and** ≥ 20 valid W_ext blocks remain in the 28-day window. Otherwise it uses Q's score (S needs ≥ 1 valid block) |
| Quarterly reading | The crew reads an energised DT. If the supply is off at the drawn block, the reading is taken at the first energised block up to 3 h later. The clamp reads each circuit's demand, so a reading is never censored by a tripped MCCB. Readings 91–180 days old are back-cast with the DT's growth |
| Random streams | Every group of draws (network, loads, devices, restorations, data, visits, lead times, the random ranking) has its own stream, `SeedSequence(seed, keys)`. A sensitivity or control switch therefore leaves every other draw unchanged |
| G-O2(c) denominator | U's **executed** transfers (A8), pooled over seeds. The share of effective transfers (those completed in the horizon) is also reported |
| N7 | It runs on the seeds that run the controls (961001–961010; holdout 969001–969010), primary/D0 |
| N8a | "CIH = 0 everywhere" is checked on unplanned CIH (gap and all-hours) for no action and every method. Planned works still cause outages when protection never operates, so their CIH is reported, not required to be 0 |
| Designed scenarios | `build_world(..., pop_hook=...)` can edit one DT before its loads are drawn. It exists for the §13 scenario suite (`flex4/scenarios.py`) and for tests. No registered run uses it |

### B6. Development verdicts (A13 step 1)

The run is dev5, `runs/flex4/20261223T090040Z-dcd8e918`:
- the full A14 matrix on all 40 development seeds, with controls on 961001–961010, in 1,274.8 s on 8 workers;
- fingerprint `29f18ff9b68b465a`;
- the only engine change since dev5 is the `PI_REGISTERED` line, set to the π that dev5 computed;
- re-running the frozen `gate` on dev5's `results.json` reproduces its `gate.json` exactly.
- published as `results/flex4_dev_summary.json` (SHA-256 `d613c1e637a46da7…`), from the run's verified manifest.

Values are means with 95% bootstrap intervals over seeds. Positive means UrjaSetu (U) is better.

| # | Development verdict | Evidence (primary world, D0, K = 12, B = ₹3 lakh unless stated) |
|---|---|---|
| G-R1 | **FAIL** | ΔP@12 against H (event history) is −0.040 [−0.060, −0.019]. It PASSES against Q +0.31, B +0.38, R +0.78, S +0.32 and G +0.34, all with lower bounds > 0.27. P@12: U 0.925, H 0.965 |
| G-R2 | **FAIL** | Against H: D4 −0.048 [−0.073, −0.023], D5 −0.054 [−0.079, −0.029]. Every other comparator PASSES in both |
| G-R3 | INCONCLUSIVE | Missed-critical, U minus H: +0.25 [−0.05, 0.55] against the 0.5 margin. It PASSES against every other comparator, where U misses 3.8–8.8 fewer critical DTs |
| G-R4 | PASS | P@12 0.925 [0.894, 0.952] ≥ 0.5 |
| G-R5 | PASS | Brier skill score 0.602 [0.569, 0.634]. Every top-12 DT has a reason code |
| G-O1 | INCONCLUSIVE | Avoided gap CIH, U minus H: +39.7 [−213, +311], against δ_O = 44. U 13,549, H 13,510. It PASSES against Q, B, R, S and G by 6,246–11,746 |
| G-O2 | PASS | (a) avoided all-hours CIH 41,562 [36,249, 47,117] (H avoids 43,767); (b) 0 harmed DTs; (c) 0 of 12 executed transfers (10 effective) harmed the receiver |
| G-O3 | **FAIL** | N3 and N5 fail; N1, N2, N4, N6, N7, N8a and N8b pass. The failures are in how the controls were specified, not in the engine (B8) |
| G-E1 | **FAIL** | (i) H with K = 14: U minus H = −291.5 [−602, +13], FAIL. (ii) H with B + ₹5,000: +39.7, INCONCLUSIVE (the extra ₹5,000 changes no work in H's plan) |
| G-F | PASS | `dense_li` recall ratio 0.999 [0.919, 1.080] ≥ 0.8 |

**Development classification:**
- **Not supported.** The best transparent method, H, is the honest recommendation for ranking and for outcome.
- **Reported flags:**
  - Gap-specificity test (U − U-allhours, avoided gap CIH): +119.6 [−147, +390], INCONCLUSIVE.
  - With surge none, U's gain over H is +143.5, so the claim would not be conditional on the surge.
  - Capital is 18.0% of the rupees U recommends, so augmentation reliance is not flagged.

### B7. What the development result implies for the holdout (stated before it runs)

- **G-R1 against H cannot pass on any plausible holdout.**
  - It needs P@12(U) − P@12(H) ≥ 1/12 = 0.083 with a positive lower bound.
  - H scored 0.965, and the oracle ceiling is 0.996, so the largest possible margin is about 0.031.
  - The threshold is unchanged: it was derived in Part A from what an engineer would notice, before any result.
  - The registered claim is therefore expected to be **not supported**, with H as the recommendation.
- **G-O3 is expected to fail again.** The N3 and N5 specifications are unchanged (B8).
- **The holdout still runs once** (A13.3). It is the only confirmatory test of:
  - U against H on outcome (G-O1), which development left inconclusive;
  - U against Q, B, R, S and G, which development passed;
  - the harm, fairness and calibration criteria.
  
  No threshold, parameter or method will change after it.

### B8. The two controls that failed in development (kept exactly as registered)

**N3, "no intervention available".**
- The registered configuration (no ties or links, α = β = 200) does not remove imbalance. It draws three
  Dirichlet(200) splits, so a DT's highest circuit-phase sits a median 16% above an even split (90th percentile 27%).
- The registered rebalance trigger needs only about 6% above even: a circuit-phase at ≥ 90% of its setting with an
  even split ≤ 85%. 98% of N3's DTs exceed that.
- All 122 corrective works executed across 10 seeds and 11 methods were rebalances. From 3 to 15 per method took
  effect (U: 15).
- **Gap-window relief is the model's physics, not a credited benefit.**
  - Avoided gap CIH is positive only on the six seeds with an at-risk DT (up to 157.5) and is 0 on the other four.
  - Each executed rebalance also adds a 1-hour planned outage for all the DT's customers. Avoided all-hours CIH
    therefore falls to −611 customer-hours (seed 961005). The gate's "611" is that harm.
  - N6 and N8b, which stop the works, give exactly 0.
- The control's label ("no imbalance") and its configuration disagree, and the engine implements the configuration.
  It also shows a real property of the registered field rule: crews are sent to rebalance DTs that are not at risk,
  at the cost of a planned outage.

**N5, "receiver headroom infeasible".**
- One transfer was executed, by method G (not U), on seed 961002.
- The receiver, SYN-F5-DT02 (200 kVA, ρ = 0.90), is unmetered. Its quarterly reading is 154 days old, back-cast,
  and shows 144–205 A per phase against a true 99th percentile of 206–307 A.
- It therefore passed the registered receiver check (≤ 229.5 A), which uses the engineer's data by design (A6).
- No receiver was harmed. Even so, this is a real weakness of the field rule. A transfer should require a fresh
  reading of the receiver. That is a field-rule change, which A12 forbids here, so it is recorded for a future
  protocol (`11`).

Neither control is altered. G-O3's verdict rule (A9) is part of the gate, and changing a control after seeing it
fail would be the post-hoc tuning A12 forbids. Both failures and their causes are reported in `06` and `11`.

### B9. Holdout run matrix

- The full A14 matrix runs on all 60 holdout seeds 969001–969060, with controls N1–N8 on 969001–969010.
- No block is reduced: development ran the same matrix on 40 seeds in 21 minutes.
- **Command:** `make flex4-holdout`, run once from the commit that contains this Part B, after it is pushed.
- **Publication:** `cli publish` prints a slim summary of the verified run; it goes to `docs/phase4/results/`.

### B10. Order of events (from the repository and the run manifests; all self-recorded)

| When (UTC, 2026-12-23) | Event |
|---|---|
| 07:35 | Part A committed (`0bfe7f6`), before any flex-4.0 code |
| 07:38 | Part A pushed to the private remote (the remote-tracking ref's push entry) |
| 08:23 | flex-4.0 engine, gate and scenario suite committed (`c2e53e1`), not pushed |
| 08:23 | Calibration at `c2e53e1`, clean tree |
| 08:24–09:00 | Development dev0–dev5 from the working tree, development seeds only |
| this commit | Part B, the frozen engine (D-1…D-4, ρ_med, π), the watch-list report, API and UI. Pushed before the holdout |
