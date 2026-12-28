# 01 — Why the v2 advisory succeeds or fails on weak transformers (Phase B diagnosis)

_SIMULATED, synthetic inputs. These figures come from the **frozen v2 engine, re-run unchanged** on the Phase 3
diagnostic seeds 951001–951040, which no earlier phase used. They come from `python -m urjasetu.flex3.cli diagnose`,
output `runs/flex3/20261222T195929Z-15c2974a` (git-ignored, regenerable). The v1 and v2 fingerprints were unchanged
in the run manifest. No v3 policy existed when this was written. Units are critical-load household-hours of
interruption in renewable-gap blocks per 1,000 homes per 30 days (CLHI-RG). The arm is v2 arm A, broad voluntary
curtailment advice at 30% compliance among homes that understand the message._

## 1. What the weak-DT scenario (V8) physically is

V8 puts 100 homes on each of four 63 kVA DTs, which is 56.7 kW at 0.9 power factor. Protection trips above 125% of
rating for four 15-minute blocks, or above 150% at once. A tripped DT stays out for 1 h.

| Baseline fact (V8, 40 seeds) | Value |
|---|---|
| Overload trips per DT per day | **0.97**: almost every DT trips every evening |
| Trips that were instantaneous (> 150%) | 54% |
| Trips within 1 h of a restoration (cold-load pickup plus inverter recharge) | 60% |
| Trip hour | 19:00–21:00 for 92% (18 h: 86; 19 h: 2,038; 20 h: 2,231; 21 h: 308 of 4,663) |
| Baseline CLHI-RG | 16,725, of which utility shedding 8,404, **overload trips 7,922**, faults 398 |

At 100 kVA (V0) there are no trips at all, and CLHI-RG is 8,987 (shedding 8,591, faults 396).

**Reading.** V8 describes a chronically overloaded DT: it is loaded well past 125% every evening. A DISCOM's fix for
such a DT is augmentation or load rebalancing. A voluntary message is not a fix.

## 2. Why the benefit exists, and why harm appears in about half the seeds

| V8, arm A | Value |
|---|---|
| Effect (baseline − arm) | +399.2 (2.4% of baseline) |
| Gross benefit / gross harm | 451.6 / 52.4, so **harm/benefit 0.116** (v2 holdout: 0.13) |
| Seeds with any gross harm | **50%** (v2 holdout: 47%) |
| Seeds with a net-harmed home | 5%; at most 1 home in a seed; largest single-home harm 1.0 h |
| Trips per seed-month | baseline 116.6 → arm 111.6: **15.6 avoided, 10.6 added** (net −5.0) |

**Every added trip was a moved trip.** All 425 added trips fell on a DT-day whose earlier trip the advice had
avoided. Advice cut the load just enough to reset the protection counter, so the DT stayed on, its load stayed above
125%, and it tripped later the same evening. The trips split as follows:
- 196 of the 425 fired while the arm's DT load was *higher* than the baseline's. That extra load is rebound, plus
  cold-load pickup arriving at a different time. These trips caused 45.3 of the 52.4 harm.
- 229 fired with the arm's load no higher. These are DTs kept on by the avoided trip, still above the limit. They
  caused 7.1 of the harm.

**Why the harm is lumpy.** A trip takes out the whole DT, so a moved trip shifts the outage for all ~100 homes on it.
The same homes gained from the avoided trip earlier that evening, so most are net better off. That is why net-harmed
homes are rare while gross harm appears in half the seeds. The H7 rule counts the new outage as harm, which is
correct, because those homes do lose supply at a time they otherwise would not.

## 3. Avoidability: how much reduction a trip needs, against what advice delivers

For each baseline trip we measured the smallest DT-load reduction that would have reset the protection at that
time: below 125% in one block of the four-block run, or below 150% for an instantaneous trip.

| Percentiles across 4,663 baseline trips (% of DT rating) | p10 | p25 | p50 | p75 | p90 | mean |
|---|---|---|---|---|---|---|
| Reduction needed | 0.5 | 1.4 | **3.8** | 9.7 | 16.3 | 6.4 |
| Reduction arm A delivered at that block | 0.0 | 0.0 | **0.0** | 0.8 | 2.5 | 1.6 |
| The DT's whole curtailable household load (ceiling) | 88.8 | 90.9 | 92.5 | 95.6 | 100.4 | 93.6 |

- Of the trips, 58% need ≤ 5% of rating and 76% need ≤ 10%. The household load is large enough to avoid every one.
- Advice delivered the needed reduction for **13%** of trips, and 13.4% were avoided.
- **The gap is in the response, not the physics.**

## 4. Why demand reduction is so small (1.27% in v2; 1.30% here at 100 kVA; 0.47% at 63 kVA)

| Funnel step (totals over 40 seeds) | V0, 100 kVA | V8, 63 kVA |
|---|---|---|
| Home-days with an advisory requested | 116,136 | 367,720 |
| No channel (no working mobile or IVR) | 20.8% | 20.7% |
| Already opted out | 4.3% | 8.6% |
| **Over the frequency cap** (3 per 7 days, 8 per 30 days) | 14.1% | **45.6%** |
| Sent | 60.8% | **25.1%** |
| Acted, as a share of those who understood | 27.8% | 26.7% |
| Acted, as a share of requested | 10.0% | **4.0%** |
| Window home-blocks with an acting home | 8.2% | 3.2% |
| Share of an acting home's load it cut | 15.3% | 15.1% |
| Window demand reduction | 1.30% | 0.47% |

The reduction is roughly (window home-blocks with an acting home) × (share of the actor's load cut):
0.082 × 0.153 ≈ 1.25% at 100 kVA. The actor's cut is small by assumption. An acting home cuts 5–35% of its
curtailable load, and curtailable load is 76% of its load. Rebound (30% of the cut) mostly lands after the window:
4.9% of the cut lands inside it.

**On weak DTs the caps bind.** The DT forecast flags almost every evening, but a home may receive only 3 messages a
week. So **three-quarters of the needed messages are never sent**, which is the opposite of what a weak DT needs.
Raising the caps would raise fatigue and opt-out. Even if every understanding home acted (compliance 100%), the window
reduction on weak DTs would be only 1.56%.

## 5. Is the trip model defensible? It is stylised, and the benefit depends on it

Frozen v2 arm A on V8 under alternative protection models (scenario overrides only):

| Trip model (ASSUMPTION) | Baseline trips / month | Effect | % of baseline | Harm/benefit | Seeds with gross harm |
|---|---|---|---|---|---|
| v2: 125% for 1 h or 150% at once; out 1 h | 116.6 | 399.2 | 2.39% | 0.116 | 50% |
| Fuse-like: 140% for 1 h or 160% at once | 14.3 | 101.4 | 0.97% | 0.141 | 15% |
| Slower: 125% for 2 h | 56.4 | 241.5 | 1.86% | 0.032 | 15% |
| Restoration takes 2 h | 74.2 | 391.3 | 2.18% | 0.158 | 48% |
| No cold-load pickup | 82.9 | 302.6 | 2.14% | 0.211 | 68% |
| Compliance 100% (v2 trip model) | 116.6 | 1,096.0 | 6.55% | 0.060 | 43% |

- **The benefit varies four-fold with an unmeasured protection setting.** Its harm ratio fails the 10% rule in four of
  the five trip-model variants.
- Real Indian DT protection is mixed: HRC or rewireable LT fuses, sometimes MCCBs, with settings that vary in practice.
  Restoration after an LT-side failure is not instant. The MERC Supply Code and Standards of Performance
  Regulations, 2021 allow 4 h for a 400 V line breakdown and 18 h for a DT and switchgear failure in urban areas
  (`04` §1). The 1 h in the model is therefore optimistic. _Corrected 2026-12-23: this sentence first cited a
  superseded 2010 draft (6 h and 24 h); see `02` B7._
- The model has **no thermal ageing**. A DT that is not tripped but stays overloaded ages faster. On a chronically
  overloaded DT, the reliability cost may come more from transformer failure (an 18 h urban standard) than from
  trips.

## 6. Where the physical channel exists at all: the rating sweep

Frozen v2 arm A on the V8 feeder, with only the DT rating changed:

| DT rating (100 homes) | Baseline trips per DT-day | Effect | % of baseline | Harm/benefit | Over the cap |
|---|---|---|---|---|---|
| 63 kVA (chronic) | 0.97 | +399.2 | 2.39% | 0.116 | 45% |
| 70 kVA (occasional: about 3 trips per DT a month) | 0.11 | +91.9 | **0.91%** | **0.133** | 32% |
| 80 kVA | 0.001 | +4.4 | 0.05% | 0 | 13% |
| 90 and 100 kVA | 0 | 0 | 0 | — | 11% |

The channel is narrow. A DT must be loaded to roughly 125–150% at the evening peak.
- **Below that band**, no trip exists to avoid, and advice has no reliability effect.
- **Inside the band** (70 kVA), broad advice misses the 1% practical minimum and fails the harm rule.
- **Above it** (63 kVA), the DT trips daily and needs augmentation.

## 7. What the model leaves out that a targeted design must face

| Missing constraint | Why it matters | Phase 3 handling |
|---|---|---|
| Message burden on daily-stressed homes | Caps block 46% of needed messages on weak DTs | Target only alerted DTs; report the burden per home |
| What a home can actually defer (pump, laundry, iron, AC set point) | The actor's cut is a generic 5–35% | Load-specific advice: model deferral and its restart time explicitly; the cut size is **not** raised |
| When deferred load comes back | Rebound causes most of the harm (45.3 of 52.4) | Restart guidance: advise a restart time after the DT's forecast peak, staggered across homes |
| Protection type and setting per DT | The benefit varies four-fold | Trip-model sensitivity is mandatory in every result |
| Restoration time after a trip | 1 h in the model; the 2021 standard allows 4 h for a 400 V line breakdown (corrected 2026-12-23; first cited as 6 h from a superseded draft) | Operator-support comparator with explicit restoration assumptions |
| Thermal ageing | Not modelled | Not claimed; listed as a pilot measurement |
| Shedding at 11 kV feeder level | Model sheds DT by DT on a fixed roster | Unchanged (exogenous); noted |
| Measured response | None exists | Compliance swept from 5% to 100% |

## 8. Consequences for the redesign (Phase C)

1. **A targeted policy must keep a DT below its limit for the whole risk period.** Resetting the counter only moves the
   trip later. That needs a larger and more persistent response than v2's.
2. **Targeting must reduce message volume.** Then the caps stop blocking the messages that matter.
3. **Rebound must be steered** after the DT's peak, or it re-creates the trip.
4. **The only plausible advisory niche is the occasional band** (about 70 kVA here). Chronic DTs need the DISCOM's
   capital fix.
5. **The gate must be strict and fixed before any v3 policy is run** (`02`). Section 5 shows how easily a favourable
   protection assumption could manufacture a benefit.
