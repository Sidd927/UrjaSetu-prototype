# 10 — Economics, operations and rollout

> All money figures are **ASSUMPTION-driven** calculations on **SIMULATED** results (`08`). None is a quotation, tariff,
> offer or measured saving. Assumptions and their sources are in `flex/economics.py::EconAssumptions` and `07` §3.
> **Part II (economics v1.1 on the protocol-v2 holdout) is the current version**; Part I is the v1 record.

## 1. Cost to build the prototype (form field F16, part 1)

| Item | Cost |
|---|---|
| Software stack | Open-source only (Python, numpy, pydantic, FastAPI, React, Vite, Recharts) — ₹0 licences |
| Data | Published PDFs and tables (MSLDC monthly report, MERC/MSEDCL orders, research pack) — ₹0 |
| Compute | Developer laptops; the full holdout (26 configurations) runs locally — ₹0 cloud |
| External services | None called by the flex lab; the repo's Exotel client has never run against a real account |
| Team time and any actual spending | **Not itemised here — owner action** (traceability matrix F16). The form answer must use the team's own records, or say "not itemised" |

## 2. Value streams per participating home per year (S0, from the committed summary)

Annualised over 4 stressed months a year. Streams are attributed to who receives them and never added across parties
except in the societal total (where the ToD rebate cancels as a transfer).

| Stream (₹/participant/yr) | coordinated | advisory | hybrid | substitution |
|---|---|---|---|---|
| DISCOM: DFPO credit *if counted* (KT-4) | 61.7 | 26.6 | 32.1 | 28.3 |
| DISCOM: avoided evening purchase | 66.8 | 5.5 | 11.7 | 0.0 |
| DISCOM: technical-loss change | 2.6 | 3.7 | 3.9 | 6.2 |
| DISCOM: ToD rebate paid | −9.4 | 0.0 | −0.9 | 0.0 |
| Household: ToD rebate received | +9.4 | 0.0 | +0.9 | 0.0 |
| Society: reliability (critical kWh × VoLL ₹60) | 64.9 | 20.0 | 25.8 | 25.2 |
| Verified flexibility (kW/participant) | 0.031 | 0.013 | 0.016 | 0.014 |

Coordinated has the highest value per participant because each enrolled device shifts ≈ 9.6 kWh/yr out of gap blocks;
advisory's value per reached home is small (0.8 kWh/yr) but it reaches eight times as many homes.

## 3. Per feeder group per year (400 homes, 4 DTs; S0 unless stated)

Costs (assumed): platform ₹100 per participant-year, OEM fee ₹60 per **enrolled device**-year, SMS/IVR ₹0.20 per
message × 2 per forecast gap day (≈ 20.8 gap days a month) per reached home.

| Arm | Participants | DISCOM gain (with DFPO / without) | Cost | DISCOM net (with / without DFPO) | Societal total (VoLL ₹60 / ₹130) |
|---|---|---|---|---|---|
| coordinated | 40 devices | ₹4,886 / ₹2,407 | ₹6,424 | **−₹1,538** / −₹4,017 | **+₹1,446** / +₹4,487 |
| advisory | 341 reached | ₹12,200 / ₹3,120 | ₹45,432 | −₹33,231 / −₹42,311 | −₹26,425 / −₹18,485 |
| hybrid | 40 devices + 307 reached | ₹16,192 / ₹5,079 | ₹47,274 | −₹31,082 / −₹42,195 | −₹21,841 / −₹11,418 |
| substitution | 40 devices | ₹1,385 / ₹248 | ₹6,424 | −₹5,039 / −₹6,176 | −₹4,029 / −₹2,850 |
| coordinated, S1 (5% enrolled) | 5 devices | ₹696 / ₹342 | ₹808 | −₹112 / −₹466 | +₹446 / +₹1,042 |
| advisory, S5 (weak DTs) | 342 reached | ₹14,504 / ₹2,211 | ₹45,635 | −₹31,131 / −₹43,424 | **+₹35,670 / +₹113,605** |
| coordinated, S5 (weak DTs) | 42 devices | ₹6,382 / ₹962 | ₹6,672 | −₹290 / −₹5,710 | **+₹41,935 / +₹90,047** |
| hybrid, S5 (weak DTs) | 42 devices + 306 reached | ₹19,949 / ₹2,958 | ₹47,496 | −₹27,547 / −₹44,538 | **+₹80,263 / +₹205,156** |

VoLL ₹130 is inside the external range ₹124–140 quoted in the research pack (A-08); ₹60 is the conservative lab default.

**Known defect, documented and not patched after the freeze.** `economics.py` (flex-econ-1.0, part of the fingerprinted
engine) charges the OEM fee to every hybrid participant, including SMS-only homes. The committed summary therefore shows
hybrid costs of ₹193.3 per participant; the table above applies the fee to enrolled devices only (₹136.4 per participant).
The fix belongs in flex-1.1 with a new fingerprint; changing the frozen engine after the holdout would break the link
between code and results.

## 4. What the economics say

1. **No arm is cash-positive for the DISCOM at the assumed costs.** Coordinated comes closest; it would break even at a
   platform cost of ≈ ₹62 per device-year (DFPO counted).
2. **Advisory cannot carry a per-home platform fee or paid SMS.** Its DISCOM value is ≈ ₹36 per reached home a year
   (with DFPO), below the SMS cost alone (₹33) plus any platform cost. It works only on the DISCOM's existing channels
   (bill SMS, app notifications, IVR it already runs) at near-zero marginal cost, with the software priced per feeder
   group or per circle, not per home. With a ₹0 marginal channel, the break-even software cost is ≈ ₹12,200 per
   400-home group a year if DFPO counts, ≈ ₹3,100 if not.
3. **Value concentrates on weak, heavily shed feeders.** In S5 every arm except substitution has a large positive
   societal value (₹35,670–₹80,263 per feeder group a year at VoLL ₹60), against ₹1,446 at best in S0. Targeting is the commercial strategy — but those feeders are also where readiness harm is highest (`08` §4),
   so they are the last place to deploy device deferral and the first place to deploy advisory.
4. **DFPO is the swing factor for device coordination** (≈ half the DISCOM gain). It counts only if MSEDCL accepts
   charge shifting as demand flexibility under the MERC DF/DSM Regulations 2024 (KT-4). Without it, no device arm pays.
5. **Substitution (discharging batteries into the evening) loses on every line** and adds gap-block recharge.

## 5. Cost to scale (form field F16, part 2) — indicative, per assumption

| Scale | Coordinated (devices) | Advisory (reached homes, existing channel) |
|---|---|---|
| Pilot: 1 feeder group | ≈ ₹6,400/yr for 40 devices + one-time integration (OEM API, consent flow) — owner to estimate | Software + analyst time only if the DISCOM channel is used; SMS at ₹0.20 would be ≈ ₹11,400/yr for 341 homes |
| 1 lakh participants | ≈ ₹1.6 crore/yr (platform ₹1.0 cr + OEM ₹0.6 cr) for ≈ 3.1 MW of evening flexibility (≈ ₹52 lakh per MW-yr, 2.6× the ₹20 lakh/MW-yr DFPO credit) | ≈ 1.3 MW per lakh reached homes; viable only at near-zero marginal messaging cost |

These are per-assumption arithmetic, not quotes. The OEM fee, platform cost and message cost are the three numbers a
pilot must replace with real prices first.

## 6. Operations (daily cycle, as designed)

| When | Step | Owner role |
|---|---|---|
| D−1 by 16:00 | Pull the state day-ahead outlook; compute block labels (gap-risk / neutral / solar window) | Programme analyst |
| D−1 by 18:00 | Rank feeder groups by curtailment exposure and DT stress; choose targets | Programme analyst + DISCOM sub-division |
| D−1 18:00–20:00 | Advisory: one message per reached, consenting home (allowed hours only); critical-load-first advice | DISCOM channel |
| Day D | Devices (gated research only): deferral/window/stagger commands through the OEM cloud; gate logs every veto; e-stop on any anomaly | OEM + programme |
| D+1 | M&V: feeder-meter and AMI comparison against matched control groups; complaints and overrides | Analyst |
| Monthly | Report: CLHI-RG proxy, re-allocation share, readiness incidents, consent withdrawals, cost per group | Programme lead → DISCOM |

Runbook items (all fail to "normal charging, no message"): programme e-stop; comms or telemetry loss; household
override or consent withdrawal (immediate, no penalty); medical/critical dependency list (never deferred, opt-in only);
complaint handling within 24 h; data minimisation (pseudonymous IDs, no device data beyond what the OEM already holds).

## 7. Rollout gates

| Gate | What happens | Entry condition | Exit evidence | Stop conditions |
|---|---|---|---|---|
| **G-0** Simulation (done) | This prototype | — | `08` holdout with manifest | — |
| **G-A** Desk validation (≈ 2 months) | MSEDCL load-relief allocation practice (quota vs roster, KT-2); feeder/DT fault data; OEM API capability (KT-1); DPDP Act 2023 consent design; DLT template registration | Owner authorises outreach; mentor route agreed | Written allocation rule; at least one OEM answer; consent text approved | Allocation is a fixed roster with no credit (K-2/S2: no local benefit) |
| **G-B** Advisory shadow pilot (≈ 3 months, 1–2 feeder groups) | Forecast-driven advisory through the DISCOM's channel to consenting homes; **no device commands**; matched control groups | G-A passed; DISCOM sponsor; complaint route | Measured compliance and feeder-level drawal change vs control; re-allocation share; cost per group | Any safety incident; complaints above an agreed rate; measured effect indistinguishable from zero after the planned sample |
| **G-C** Device research pilot (only if KT-1 passes) | 20–50 consenting inverter homes on a low-fault feeder; deferral with the redesigned readiness rule | Readiness redesign passes H2 on a **fresh** simulated holdout (e.g. 930001–930040); OEM agreement; e-stop tested | Inverter-log backup shortfalls = 0; measured shift kWh; household acceptance | **Any** backup shortfall attributable to deferral (KT-5); any firmware-safety concern from the OEM |
| **G-D** Scale | Per circle, priced per feeder group; advisory first, devices only where G-C passed | Positive DISCOM business case with real prices; DFPO treatment confirmed (KT-4) | — | Economics kill E-1 below |

## 8. Kill criteria

From `02` §6 (unchanged): K-1 OEM control impossible · K-2 recharge on target DTs too small · K-3 achievable enrolment
below the material share · K-4 KT-5 fails in simulation (**triggered on the holdout; device deferral is gated**) ·
K-5 primary KPI CI includes zero (not triggered). Added for rollout:

| ID | Criterion |
|---|---|
| E-1 | After G-B, measured DISCOM value per feeder group (without DFPO) is below the real cost per group with no credible path to the break-even in §4 |
| F-1 | Re-allocated shedding to non-participants is not accepted by the DISCOM as part of its allocation rule |
| S-1 | Any participant reports harm from the programme that the runbook did not prevent |

## 9. Dependencies and who resolves them

| Dependency | Resolves it | Status |
|---|---|---|
| KT-1 OEM charge-scheduling API | OEM partner (through the Schneider/mentor route, only with owner approval) | Open |
| KT-2 allocation rule (quota with credit vs roster) | MSEDCL/MSLDC | Open — decides whether any local benefit exists |
| KT-3 connected inverter share in target areas | OEM installed base, field survey | Open — material from ≈ 20% (simulated) |
| KT-4 DFPO treatment of charge shifting | MERC/MSEDCL | Open |
| KT-5 readiness without harm | Team: redesign + fresh holdout, then G-C | Failed on holdout (H2) |
| Advisory compliance | G-B measurement | Assumed 30%; 10% sensitivity still positive in simulation |

---

# Part II — economics v1.1, operations and rollout after protocol-v2 (added 2026-12-22)

> **ASSUMPTION-driven** economics on **SIMULATED** v2 holdout results (`08` Part II). Nothing here is a quotation,
> tariff, offer or measured saving. No DISCOM, OEM or payer has been contacted. Part I above (v1, flex-econ-1.0) is
> kept as written. Code: `src/urjasetu/flex2/economics.py` (`flex-econ-1.1`).

## II.1 What changed in flex-econ-1.1

| Change | Why | Where checked |
|---|---|---|
| **OEM fee only for device-enrolled homes.** SMS/IVR-only homes never pay it. | Fixes the v1 defect described in Part I §3. The v1 module is frozen, so the defect stays there and is documented. | `test_oem_fee_only_for_device_enrolled_homes`, `test_legacy_v1_economics_bug_is_preserved_and_documented` |
| **Three separate perspectives.** DISCOM: avoided purchase, lost retail revenue, and a DFPO credit only if counted. Household: bill saving, with comfort cost not valued. Society: resource saving plus reliability at VoLL, minus programme cost. | A bill saving is a transfer, not a gain. Adding it to the DISCOM view would double-count. | `test_no_double_counting_in_economics` |
| **Fee units are distinct populations.** Programme homes are the homes messaged at least once in the month. Device-enrolled homes exist only in arm F. | Costs follow the people actually served | `economics.population_counts` |
| **Three cost tiers, kept apart.** Prototype actual spend, pilot estimate and scale estimate. | Form field F16 asks for build and scale costs. Estimates must not look like spend. | `test_cost_tiers_are_separate_and_labelled` |

## II.2 Planning values (ASSUMPTION unless a source is named)

| Item | Central | Range used for tiers | Source |
|---|---|---|---|
| SMS per message | ₹0.20 | ₹0.12–0.30 | ASSUMPTION (bulk transactional SMS order of magnitude; no quote) |
| IVR per call | ₹1.00 | ₹0.60–1.50 | ASSUMPTION |
| Platform per programme home-year | ₹100 | ₹50–200 | ASSUMPTION |
| OEM fee per device-year (arm F only) | ₹60 | — | ASSUMPTION |
| Evening purchase price avoided | ₹10/kWh | — | Planning value A-10 |
| Price of rebound energy | ₹4/kWh | — | ASSUMPTION. This is optimistic, because much of the rebound falls in the late evening. |
| Residential energy charge (bill saving = lost retail) | ₹7/kWh | — | ASSUMPTION (range ₹4–12) |
| DFPO credit if counted | ₹2,000 per kW-yr | — | MERC DF/DSM Regulations 2024 (SRC-02) planning value. Whether voluntary advice would qualify is unknown. |
| VoLL | ₹60/kWh | ₹130 shown as a check | Lab default (A-08). The external range is ₹124–140. |
| Stressed months a year like the simulated month | 4 | — | ASSUMPTION |

## II.3 Results per 400-home group per year (holdout means, central values)

| Scenario / arm | Programme homes | Programme cost | Avoided purchase | DFPO if counted | Lost retail revenue | **DISCOM net** with / without DFPO | Reliability at VoLL | **Societal net** |
|---|---|---|---|---|---|---|---|---|
| V0 fixed roster, A (primary) | 312.4 | ₹33,877 | ₹3,420 | ₹5,810 | −₹1,906 | **−₹26,553 / −₹32,363** | ₹0 | **−₹30,457** |
| V0, B critical-load-first | 318.9 | ₹34,582 | ₹0 | ₹0 | ₹0 | −₹34,582 / −₹34,582 | ₹1 | −₹34,581 |
| V0, C combined | 318.9 | ₹34,582 | ₹3,420 | ₹5,810 | −₹1,906 | −₹27,258 / −₹33,068 | ₹1 | −₹31,161 |
| V2 DCL slots, B | 318.3 | ₹34,625 | ₹0 | ₹0 | ₹0 | −₹34,625 / −₹34,625 | ₹13 | −₹34,612 |
| V6 local overload, A | 290.8 | ₹31,489 | ₹3,396 | ₹4,568 | −₹1,891 | −₹25,416 / −₹29,984 | ₹1,048 | −₹27,045 |
| V8 weak DTs, A | 311.9 | ₹34,490 | ₹4,692 | ₹2,375 | −₹2,613 | −₹30,037 / −₹32,411 | ₹11,741 | **−₹18,057** |
| V8 weak DTs, C | 318.3 | ₹35,207 | ₹4,692 | ₹2,375 | −₹2,613 | −₹30,754 / −₹33,128 | ₹12,594 | −₹17,921 |
| V1 quota (**HYPOTHETICAL**), A | 311.9 | ₹33,925 | ₹3,534 | ₹5,514 | −₹1,969 | −₹26,845 / −₹32,360 | ₹1,017 | −₹29,374 |
| V8, F coordinated (**gated, research only**) | 40.2 devices | ₹6,437 | not modelled | — | — | −₹6,437 | ₹29,222 | +₹22,785 |

Cost-effectiveness for V0 A:
- ₹11,662 per kW-yr of window demand reduction (2.9 kW per group), 5.8 times the ₹2,000 DFPO planning value;
- ₹108 per programme home a year;
- ₹1,086 per advisory day for the group (7.8 days a month × 4 months).

## II.4 What the economics say

1. **No advisory arm is cash-positive for a DISCOM in any published scenario**, with or without a DFPO credit
   (H8 FAIL).
   - With DFPO, A's DISCOM value is ₹7,324 a group-year (₹23 per programme home). After messaging, that leaves about
     ₹15 per programme home-year for software, operations and staff.
   - Without DFPO, the value (₹1,514) does not even cover the messages (₹2,635).
2. **Reliability has a value only where the physical mechanism works.** On weak DTs (V8) A is worth ₹11,741 at VoLL
   ₹60, and the societal net is still −₹18,057. At VoLL ₹130 it is about −₹4,400. Everywhere else the reliability
   value is close to zero, because a fixed roster does not respond to advice.
3. **B is a household-resilience service with no DISCOM value stream.** In V2 it costs about ₹109 per programme home
   a year for a 4.7% (inconclusive) cut in unserved critical energy at inverter homes, on a very small base.
4. **F's positive societal number is not an offer.** It comes with battery-side harm in 33% of V8 seeds, a hypothetical
   OEM interface and an assumed fee. F stays gated (K2-5). v1.1 does not model its purchase-timing value either.
5. **What would change the picture**:
   - near-zero marginal messaging through the DISCOM's own bill-SMS or IVR channel;
   - pricing per feeder group rather than per home;
   - targeting trip-prone DTs only.
   These are hypotheses for the funded research pilot, not results.

## II.5 Cost tiers (form field F16)

| Tier | What it covers | Figure | Status |
|---|---|---|---|
| **Prototype actual spend** | This build | **Not itemised.** No receipts or spend records were provided. The build used local compute and open-source tools, and bought no SMS, IVR, cloud, API or hardware service. | Owner confirms (OA-05) |
| **Pilot estimate** (funded research pilot) | 312 programme homes, 4 DTs, 4 months | **Central ₹2.64 lakh**: field staff ₹1.60 lakh, DT metering ₹60,000, household survey ₹31,242, platform ₹10,414, messaging ₹2,635, device hardware ₹0. **Low ₹1.22 lakh. High ₹4.87 lakh.** | ASSUMPTION ranges, not quotations |
| **Scale estimate** | Per programme home a year | **Central ₹132** (platform ₹100, operations ₹24, messaging ₹8); low ₹67, high ₹261. That is ₹1.32 crore per 1 lakh programme homes a year (₹0.67–2.61 crore). | ASSUMPTION. Cost only: **no statewide benefit is implied or computed.** |

Pilot ranges per unit:
- field staff ₹25,000–60,000 a month;
- DT metering ₹0–40,000 per DT (₹0 if the DISCOM already meters the DTs);
- survey ₹50–200 per home;
- platform ₹50–200 per home-year;
- SMS ₹0.12–0.30;
- IVR ₹0.60–1.50.

Scale operations: ₹12–48 per home-year.

## II.6 Operations for an advisory research pilot (as designed; nothing has been run)

| When | Step | Owner role |
|---|---|---|
| Day D by 09:30 | Day-ahead deficit outlook and DT-load forecast. Choose the advisory day and window. Check caps, consent, the opt-out list and the medical list. | Programme analyst (DISCOM side) |
| Day D 10:00 | One voluntary message through the DISCOM's own channel (SMS or IVR, DLT-registered template), with STOP opt-out. No device command exists. | DISCOM channel |
| Window | Watch DT loading where metered. Never instruct switching or wiring. | Sub-division |
| D+1 | M&V on DT meters against matched control DTs. Record complaints and opt-outs. | Analyst |
| Monthly | Report window demand change, trips, harm proxy, opt-outs, cost per group and data deletions | Programme lead → DISCOM |

Fail-safe rules (as in the engine):
- a missing forecast sends nothing;
- a gateway outage sends nothing;
- a STOP reply is honoured at once;
- medical homes are never asked to curtail.

## II.7 Rollout gates after protocol-v2 (replace §7 for Phase 2 material)

| Gate | What happens | Entry condition | Exit evidence | Stop conditions |
|---|---|---|---|---|
| **G-0** Simulation (done) | v1 and v2 holdouts | — | `08` Parts I–II with manifests | — |
| **G-A** Desk validation | Confirm the shedding rule in force (Circular 56 status, LM-cell practice). Obtain DT loading data to find trip-prone DTs. DLT templates; consent and DPDP design; channel access. | Owner authorises outreach (OA-11) | Written rule; a list of trip-prone DTs; approved consent text | No DT data → no targeting → no reliability case (E-3) |
| **G-B** Funded advisory research pilot | Voluntary advice to consenting homes on trip-prone DTs, with matched control DTs and the K2-3 mitigations (staggered window ends, a rebound guard). No device commands. | G-A passed; DISCOM sponsor; funding (K2-4); complaint route | Measured reach, compliance, DT kW change, trips against controls, harm proxy | Any safety incident. Trips rise against controls. Measured reduction indistinguishable from zero after the planned sample. Complaints or opt-outs above the agreed rate. |
| **G-C** Device research | Unchanged from §7 and still closed | v1 H2 passed on fresh seeds and an OEM interface exists (K2-5) | — | — |
| **G-D** Scale | Only with a confirmed payer, a measured effect and a validated scaling model | — | — | No statewide figure before a validated scaling model |

**Added rollout kill criteria.**
- **E-2.** Measured window demand reduction in G-B below 2% at the observed compliance. Advice is then not a demand
  resource, and only the information service remains.
- **E-3.** No trip-prone DT in the target area. Drop all reliability framing.
- **E-4.** Any monitored home with more interruption attributable to advice, beyond the agreed threshold. Stop and
  redesign.
