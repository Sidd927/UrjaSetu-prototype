# 15 — Advisory v2: causal model and shedding-mode decision (Gate 1)

**Status:** decision record written *before* any v2 code (Gate 1 of the advisory-first validation mission).
Everything here describes a **SIMULATION on SYNTHETIC inputs**. No real household, message, utility or device was
contacted, and nothing has been field-tested.
**Versions introduced:** engine `flex-2.0`, advisory model `advisory-v2`, shedding model `shedding-regimes-v2`,
economics `flex-econ-1.1`, protocol `protocol-v2`. The frozen v1 lab (`flex-1.0`, fingerprint `1a7692718da31eec`,
holdout run 2026-12-21) is legacy reference only. Its code, protocol and result files are not edited.

---

## 0. Gate 0 baseline (2026-12-22)

| Item | Finding |
|---|---|
| Branch / start commit | `feature/phase2-advisory-causal-validation`, created from `ff835ab`, which is the verified Phase 2 head (`898361c` → `ce5ac80` → `ff835ab`). |
| Worktree | Clean apart from the untracked review ZIP, which is now ignored through `.git/info/exclude`. |
| Baseline tests | Full `pytest`: 1,058 passed, 1 skipped, 0 failed (exit 0). |
| v1 fingerprint | `1a7692718da31eec`, recomputed from source; it matches the holdout manifest. |
| Local real data | No prepared eMARC, ESMI or IEX dataset exists on the machine. Only the preparation scripts `scripts/prepare_emarc.py` and `scripts/prepare_esmi*.py` are present, and there is no `data/` directory. The flex labs therefore use only the published MSLDC monthly summary (a calibration target) plus synthetic generators. |
| Seed history audit | The seeds recorded in every `runs/` and `evidence/` manifest are 4242, 910001, 920001–920040, 20261121–20261130 and 20261222 (the bootstrap seed). Code-declared sets add 910001–910020 (dev), 910001–910030 (the v1 calibration search, A-7) and the burned ranges 20261121–20261130 and 20261201–20261230. A byte scan of the repository found 11 hits in 940000–949999; all 11 are substrings of SHA-256 digests or run IDs, not seeds. `git log --all -G` found no commit that ever touched a standalone number in 941000–941099, 942000–942099, 943000–943099 or 949000–949099. |

## 1. Why the v1 advisory result cannot be the headline

1. **The 5.4% comes from the quota rule.** In the v1 holdout, the advisory arm improved CLHI-RG by 606.5 household-hours per 1,000 homes (95% CI 504.9–712.9) on a baseline of 11,206.2. Almost all of that came from `engine.py` step 6. In `quota` allocation, the group's own lower prospective load reduces the number of whole-DT shed blocks it is assigned. Under fixed roster (S2) the same advisory improved CLHI-RG by only 0.8 (95% CI 0.0–1.9).
2. **Critical-load-first was not causal.** v1 draws `crit_first` from its own uniform, independently of whether the household complied with, or even received, the message. Arm B therefore has to be rebuilt as a consequence of message receipt.
3. **Exposure is concentrated.** In S0, critical-load interruption falls almost entirely on homes without an inverter: 14,863 vs 9.8 household-hours per 1,000 homes. Backup guidance can act only on inverter homes, so its scope is small by construction.
4. **Curtailment was described loosely.** v1 trims discretionary load during 18:00–23:00. It does not move energy elsewhere, so it must be called curtailment, not shifting.

## 2. What MSEDCL's published rules say (evidence, §10.3)

| Source | Date / status | Relevant clause | Kind of rule | What it supports | What it does **not** prove |
|---|---|---|---|---|---|
| MERC (State Grid Code) Regulations 2020, Reg. 39 "Demand Management" (PDF SHA-256 `1050cc0f9fd5d39fb2f2eec85130cbc14a5aa3d3ec95beef4c17d4260b8025df`) | Notified regulation, in force | 39.3.1: licensees restrict drawal to schedule, using manual load curtailment against overdrawal. 39.3.4: SLDC, through licensees, may formulate rotational load curtailment and **demand response** schemes, coordinated with OCC and approved by GCC. 39.3.5: four non-overlapping groups (scheduled, unscheduled/emergency, UFR/df-dt, SPS). 39.3.6: UFR feeder details published. | Framework: SLDC directs; licensee executes by feeder groups | A demand-response scheme is a recognised instrument. Its formulation runs through SLDC/OCC/GCC. | That any DR scheme credits household kW against shedding today. That a DT's own load changes its shed hours. |
| MSEDCL Load-Shedding Circular No. 56, Ref. ED(II)/LM/PLS/09490 (PDF SHA-256 `e690fedc26c684134f79e151042bb68f1dc20fd0517f13005ced796a3bb6c6d8`) | 18.04.2022, **"temporary revision"** of the Circular 46 protocol, effective 20.04.2022. Its current status is unknown. | Item 1 table: feeder groups A–G3 by **distribution + commercial loss (DCL) band**. For non-Ag feeders: A 0–18% → 1 h 30 m, B >18–26% → 2 h, C >26–34% → 2 h 30 m, D >34–42% → 3 h, E >42–50% → 3 h 30 m, F >50–58% → 4 h, G1 >58–66% → 4 h 15 m, G2 >66–74% → 4 h 30 m, G3 >74% → 5 h. **Annexure-A** fixes clock-time slots per sub-group: for example G1-A 02:30–04:30 and 18:45–21:00, G1-B 04:30–06:30 and 21:45–24:00, G2-B 00:15–02:30 and 19:15–21:30, G3-B 04:30–07:00 and 21:30–24:00. Groups A–F are shed mostly in daytime or early morning. Item 4: no shedding on industrial feeders. Item 5: none on express feeders. Item 7: Naxal-area feeders, none 18:00–06:00. Item 8: daily group-wise shedding recorded in NDM / MDAS. Item 10: the feeder/time chart is displayed at offices. Item 11: shedding is "as per instructions of SLDC Kalwa / LM Cell … as per system requirement only". | **Fixed slots by loss group**, invoked by SLDC/LM cell when the system requires it | (a) A feeder's shedding hours depend on its *loss group*, not its real-time demand. (b) Slots are fixed clock times published in advance. (c) Whether shedding happens on a given day is decided centrally. | That the 2022 schedule is in force today, in every circle, or at the target feeder. Whether real-time operator discretion overrides the slots. Whether a feeder's lower load could ever earn fewer hours (it is not in the rule). |
| MSEDCL circulars portal (load-shedding guidelines page) | Listing read 2026-12-22 | Guidelines 14.08.2012. Circ. 46 (14.01.2013, protocol). Circ. 47 (19.06.2014, single-phasing / Ag-separated). Circ. 48 (02.07.2014, Naxal-area loss calculation). Circ. 51 (04.10.2017). Circ. 56 (18.04.2022, temporary revision). Later entries (to #44, 30.10.2026) are agricultural-load-management schedules only. | Index | Circ. 56 is the latest *published* non-Ag protocol revision. | That no unpublished instruction supersedes it. |
| Secondary press (The Live Nagpur, 16 Mar 2026; Nagpur Today, 22 Apr 2022) | 2026 / 2022 | Load shedding returned in March 2026 with a shortfall of more than 1,000 MW at 20:00 on 14 March. High-loss villages were cut 3–4 h a day. The 2022 article reproduces the group table. | Reporting | Loss-based selection is still how it is applied in practice. | Exact present-day slots or allocation logic. |

**Conclusion for the model.** The protocol-consistent baseline is a **fixed, exogenous roster**. Which feeder is shed, and when, follows its loss group and a published clock-time slot, triggered centrally by system need. A household's lower kW does not appear anywhere in that rule. "Quota credit", where the group's own demand reduction lowers its shed hours, is therefore a **hypothetical** operating rule. It could exist only as a new DR scheme under SGC Reg. 39.3.4 (formulated by SLDC, approved by GCC), probably with a MERC-consulted protocol change. Section 10 lists the DISCOM questions that would settle this.

## 3. Operating layers and causal pathways (§5.1)

| Pathway | Layer | Chain | Modelled in v2? | Claim status |
|---|---|---|---|---|
| P1 Local demand reduction | household → DT | message → receipt → understanding → action → lower household kW → lower DT kW | Yes | Measurable *in simulation* under stated reach/compliance. Not a measured behaviour. |
| P2 DT constraint relief | distribution | lower DT kW at a DT that is physically overloaded → fewer protection trips → fewer interruptions | Yes, physically. Trips need >150% instantly or >125% for 1 h. | Real only where a DT is actually constrained. Needs local loading data. |
| P3 System shortfall relief | system | aggregate programme kW → smaller SLDC shortfall → fewer groups invoked | **No.** It cannot be shown at 400-home scale, and the brief forbids scaling to Maharashtra. | No claim. Needs programme scale plus an SLDC/DISCOM operating decision. |
| P4 Allocation credit | operating rule | lower group load → fewer assigned shed blocks | Only in the `quota_credit` regime | **Hypothetical**. Not supported by Circular 56. |
| P5 Household backup conservation | household | message → inverter owner runs only critical loads during a cut → battery lasts longer | Yes (arm B) | Household resilience only. It **does not** reduce grid interruption. |

A statewide renewable-gap signal never implies that a particular DT is overloaded. v2 therefore has two separate triggers: a **system trigger** (day-ahead gap risk) and a **local trigger** (day-ahead DT-loading forecast).

**Event planning (`advisory-v2`, forecast data only).** Messages go out at 10:00 (block 40) for the evening.
- *System day.* The day-ahead forecast deficit after 17:00 exceeds 3.8 × the SLDC curtailment trigger (1.15% of demand). The ratio 3.8 is derived, not tuned. `calibration.trigger_for_budget` picks it on the calibration seeds so that about 8 advisory days a month are issued, the same as the 8-per-30-days message cap. That way the cap is not exhausted on mild days. The derivation uses forecasts only and no arm outcome.
- *System window.* Blocks whose forecast deficit exceeds 1.0 × the trigger, padded by one block and capped at 20 blocks (5 h).
- *Local alert.* A DT-day is selected when its forecast peak loading exceeds 120% of rating. The window is where forecast loading exceeds 100%. The DT forecast is exogenous household demand × a lognormal error (sd 0.08, ASSUMPTION). It excludes battery charging.
- *Fail safe.* A day or DT with a missing or invalid forecast gets no advice.

Each of these values was fixed on development or calibration seeds from forecast and baseline information only. They are listed in protocol-v2 (03 Part II §B2).

## 4. Shedding regimes (`shedding-regimes-v2`, §5.2)

| Regime | Rule | Role |
|---|---|---|
| `fixed_roster` (**default**) | The rotation of whole-DT shedding is computed **before any arm runs**, from the system curtailment signal and exogenous faults only. It uses the v1 pool share, least-recently-shed first, with at least 1 h per slot. All arms share the identical schedule. | Conservative baseline for every outage-duration claim. |
| `dcl_slots` | Circular 56 Annexure-A slots for one loss group. The canonical choice is G1: DTs 0–1 in G1-A, DTs 2–3 in G1-B. Slots are invoked on any day with SLDC curtailment. They are exogenous and identical across arms. | A protocol-shaped fixed roster with evening slots. |
| `quota_credit` | The v1 rule: shed DT-blocks accrue as `max(0, 1 − (1 − pool_share)·reference_kW / prospective_kW)` × energised DTs. | **Hypothetical** conditional comparator (arm D). |
| `none` | No utility shedding. Faults and physical trips still apply. | No-event / local-constraint controls. |

DT protection is modelled physically in every regime. The DT rating comes from the scenario, and overload trips arise only from simulated loading.

## 5. Arms (§5.3)

| Arm | Message | Household behaviour | Notes |
|---|---|---|---|
| `baseline` | none | Pre-existing habits only. A labelled share of inverter homes already practise critical-load-first. | No programme. |
| G `forecast_only` | none, though stress windows are still computed | identical to baseline | Negative control: it must equal baseline bit for bit. |
| A `curtail` | "reduce non-essential use during HH:MM–HH:MM" | only receivers who understand and engage cut a share of *curtailable* load (excluding critical, refrigeration and medical load) | No battery-specific instruction. |
| B `backup` | "if you have an inverter, during any cut today run only essentials on it" | only receivers who understand, engage and own an inverter limit battery load to critical load | Cannot change grid interruption. |
| C `combined` | both instructions in one message | the same engagement draw drives both actions | Interaction is reported. |
| D | A (and C) under `quota_credit` | — | Conditional, hypothetical. |
| E | A/B/C under `fixed_roster` | — | Conservative primary. |
| F `coordinated` | none: simulated OEM charge control (v1 policy, gated) | enrolled devices only | Research only. v1 H2 failed. Never deployable. |

## 6. Household action model (`advisory-v2`, §5.5)

Each household has static draws: channel (SMS / IVR / none, by segment), voice preference (low literacy or visual impairment), language match, a persistent response propensity (Gaussian copula, ρ = 0.5), a pre-existing critical-first habit, medical exemption and inverter ownership (from the v1 fleet).
For each household and event, exogenous uniforms decide delivery, understanding/acknowledgement, engagement, response delay (0–2 blocks), persistence, action size and opt-out. They come from their own keyed stream, so every arm sees identical draws (common random numbers) and every compliance level nests inside the higher ones.

```
eligible (not opted out, under frequency caps; medical homes get no curtailment request)
  → has channel (SMS | IVR)            P_sms/ivr by segment          [ASSUMPTION, swept]
  → delivered / answered               SMS 0.95, IVR 0.70             [ASSUMPTION]
  → understood / acknowledged          SMS 0.70 (×0.5 voice-preferring, ×0.5 language mismatch), IVR 0.85
  → engaged                            Φ(√ρ z_i + √(1−ρ) e_ie) < compliance × fatigue^n_recent(7 d)
       → A: cut  f ~ U(0.05, 0.35) of curtailable load, from start+delay, for the whole window (p 0.7) or half
       → B: inverter owner limits battery load to critical load for the rest of the day
  → after the event: opt-out with p = 0.01 + 0.01·n_recent
```

Frequency caps: 3 messages per rolling 7 days and 8 per 30 days. Rebound: 30% of each household's curtailed energy returns through an explicit per-household queue over the 2 h after its action ends. It is reported as *rebound*, never as shifting.
No load-shifting arm is built. The mission marks it optional, and the rebound queue already covers energy recovery honestly.
Every probability is an ASSUMPTION with a sweep range. The compliance sweep covers 0, 10, 20, 30, 50, 70 and 100%.

## 7. Accounting bridge and mechanism attribution (§5.6)

For each arm and seed, v2 reports the following, in gap-window and advisory-window totals:
- baseline window demand;
- advised curtailable demand;
- curtailed kWh, rebound kWh and net kWh;
- battery discharge change;
- grid-import change;
- DT peak and blocks over rating;
- shed and trip DT-blocks;
- unserved critical kWh;
- CLHI-RG.

Every household-block where the critical-load flag differs from baseline is attributed to exactly one cause:
- **grid-side, allocation**: the baseline outage was a shed block that the arm avoided;
- **grid-side, physical**: the baseline outage was a trip that the arm avoided;
- **battery-side**: both runs were out, and the battery served critical load in only one of them;
- **harm**, split by cause in the same way.

The attribution therefore always adds up to the net effect. An effect that shows up only as "grid-side, allocation" is quota-conditional by definition.

## 8. What the product can influence (expectation to be tested, not a result)

| Regime | A curtail | B backup | C combined |
|---|---|---|---|
| fixed_roster / dcl_slots | kW reduction. CLHI only through trips avoided at constrained DTs, which is ≈ 0 at the canonical 100 kVA rating. | Small: critical service at inverter homes whose battery would otherwise deplete. | ≈ A + B. |
| quota_credit | Allocation credit (P4): hypothetical | as fixed roster | as A + B |
| local constraint (weak DT, no shedding) | Trips avoided (P2) when the overload is physical | small | ≈ A + B |
| none / no event | Exactly 0 effect on interruption | 0 when there are no outages | 0 |

## 9. Decision

1. **Conservative default: `fixed_roster`.** Every outage-duration statement is made under it first.
2. **Claims are limited** to:
   - P1, simulated kW reduction under stated assumptions;
   - P2, conditional on a physically constrained DT;
   - P5, household resilience, never described as outage prevention.
   Quota-mode results are shown only as a labelled hypothetical comparator.
3. **Coordinated charging stays research-only.** v1 H2 failed, and v2 re-reports it under the same gate.
4. **No tuning for positivity.** Thresholds, minimum practical effects and kill criteria are frozen in protocol-v2 (`03_EXPERIMENT_PROTOCOL.md`, Part II) before any v2 holdout seed is opened.

## 10. Questions only MSEDCL / SLDC can answer (owner action; no contact made)

1. Is Circular 56 (18.04.2022) still the operative protocol for non-Ag feeders? If not, what replaced it?
2. On an emergency day, do LM-cell instructions follow the Annexure-A slots, or do operators choose feeders in real time?
3. Is any feeder- or DT-level DR credit possible under SGC 39.3.4? What OCC/GCC/MERC steps would it need?
4. Is DT-level loading (AMI/DTMU) available for a pilot area, so that P2 could be targeted at genuinely constrained DTs?
5. Which customer-contact channels (registered mobile SMS, IVR) can the DISCOM use for voluntary advisories? Under what consent and DPDP-Act terms?
