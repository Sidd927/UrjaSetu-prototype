# 06 — Data dictionary and provenance

> **Phase 2 v2 (2026-12-22):** [Part II](#part-ii--flex-v2-advisory-first-protocol-v2-added-2026-12-22) covers the
> current advisory-first engine (`src/urjasetu/flex2/`). Part I (sections 1–5) covers the frozen v1 lab and is
> unchanged.

_What every input is, where it came from, and how a result can be traced back to code and seeds. No real household,
device or utility data is used anywhere in the flex lab._

## 1. External sources actually used

| ID | Source | What is used | How | Licence / status | Verified |
|---|---|---|---|---|---|
| SRC-01 | MSLDC *System Overview Report, September 2026* (PDF, SHA-256 `34b6cd6848839d221de84db333a485b01d42ed47d206d15c7edec9550b885f8b`) | Summary statistics only: Tables 1.1, 2.2, 2.5, 3.5, 3.7, 3.8 and Fig 2.2 (hourly demand shape, digitised by eye ±0.5 GW) | Calibration targets (`context.CALIBRATION_TARGETS`) and demand shape (`config.MH_SEP26_DEMAND_SHAPE`) | Public report; the PDF itself is **not** committed | 2026-12-22 (`00` §6) |
| SRC-02 | MERC Demand Flexibility / DSM Regulations 2024 (R-R-001) | DFPO ±₹0.20 cr/MW → ₹2,000/kW-yr planning value | Economics assumption | Public regulation | Research pack `06` |
| SRC-03 | MSEDCL residential ToD rebate (R-E-003) | ₹0.80–1.00/kWh, 09:00–17:00 | Economics assumption (low end) | Public tariff order | Research pack `06` |
| SRC-04 | Stage-5 lab synthetic household model (`lab/synth.py`, synth-1.0) | Load shapes, battery sizes, charger ratings, efficiencies | Copied into `flex/world.py` for comparability | Repository | Code |

The contested MSLDC narrative figure (53/29/18%) is **not** used: Table 3.5's "Share" column is the share of event
*counts*; the energy column (26.20 / 17.10 / 0.10 MU) is what the calibration uses (conflict SC-17, `00` §7).

## 2. Synthetic inputs (generated, never real)

| Array | Shape | Unit | Generator | Stream key |
|---|---|---|---|---|
| `ctx.demand`, `solar`, `wind`, `firm` | days × 96 | p.u. of DISCOM mean demand | `context.make_context` | `context` |
| `ctx.deficit`, `curtail`, `pool_shed`, `surplus` | days × 96 | fraction / p.u. | derived | — |
| `ctx.fc_margin`, `fc_solar_share`, `label`, `fc_gap_day` | days × 96 / days | fraction / label | forecast with error | `context-forecast` |
| `fleet.*` (segment, inverter, enrolled, medical, reachable, battery, SOH, charger, efficiencies, cut-off, backed share, critical kW) | H | mixed | `world.make_fleet` (uniform draws first, thresholds after → nesting) | `fleet` |
| `world.total_kw`, `backed_kw` | days × H × 96 | kW | `world._demand_day` on a stylised September climate | `demand`, `weather` |
| `world.ref_kw` | days × 96 | kW | group reference demand without charging (quota base) | derived |
| `world.backed_night_p90_kw` | H | kW | P90 over 14 history days of the 18:00–06:00 mean backed load | derived |
| `world.fault` | days × DT × 96 | bool | Poisson faults, night thinning | `faults` |
| `world.comm_ok`, `stale`, `override`, `z_soc`, `u_advisory`, `u_critical_first`, `u_stagger` | days × H (× 96) | bool / normal / uniform | behaviour and telemetry draws | `behaviour` |

Household identifiers are pseudonymous (`hh_` + 8 hex of SHA-256 of `flex:<seed>:<index>`); there are no names,
addresses, phone numbers or meter numbers anywhere.

## 3. Provenance chain of a result

1. **Code:** engine fingerprint = SHA-256 over `experiment.ENGINE_MODULES` (config, context, world, policy, engine,
   metrics, experiment, scenarios, economics, `__init__`), recorded in every result.
2. **Configuration:** `FlexScenario.config_hash()` (SHA-256 of the JSON configuration minus name/seed).
3. **World:** `World.fingerprint()` per seed, recorded per seed; checked unchanged after all arms ran.
4. **Run directory:** `runs/flex/<UTC>-<hex>/` written by the safe writer (staging + atomic rename, never overwrite),
   `MANIFEST.json` with git commit and dirty flag, environment (Python, packages, BLAS, CPU), SHA-256 of every file.
5. **Committed summary:** `docs/prototype/results/flex_holdout_summary.json` is a byte copy of the run directory's
   `summary_compact.json`; its SHA-256 matches the manifest entry (checked when copied; recorded in `08` §0: `caff93a1…31abe3`).

## 4. Seeds

Development 910001–910020 (tuning allowed); holdout 920001–920040 (S0) and 920001–920020 (other scenarios), run once
on frozen commit `898361c`; burned 20261121–30 and 20261201–30, refused by `experiment.check_seeds` and the API.
The context-parameter search also scored 910021–910030, which are now classed as development seeds (protocol
amendment A-7, recorded after the holdout run; `07` §2.1).

## 5. What would replace synthetic data in a pilot

| Synthetic input | Real replacement | Holder | Needed for |
|---|---|---|---|
| Context deficit and curtailment | SLDC block-wise schedule vs actual, curtailment instructions | MSLDC / MSEDCL | Labels, KPI window |
| Curtailment-pool allocation | Subdivision shedding logs (which feeders, when, why) | MSEDCL subdivision | Quota vs roster (decides the local benefit) |
| DT load | DT meter / AMI data | MSEDCL | Headroom, trips, losses |
| Household load and battery state | OEM cloud telemetry (with consent) | Inverter OEM | Readiness, deferral |
| Faults | Outage logs (ESMI-like) | MSEDCL / Prayas | KT-5 stress |

---

# Part II — flex v2 (advisory-first, protocol-v2), added 2026-12-22

_Part I above describes the frozen v1 lab and stays as written. Part II covers `src/urjasetu/flex2/`. As in v1, no real
household, device, message or utility data is used anywhere, and nothing in v2 contacts an external system._

## II.1 Sources v2 relies on

| ID | Source | Date / status | What v2 uses | Where in code | Evidence class | What it does not establish |
|---|---|---|---|---|---|---|
| SRC-01 | MSLDC *System Overview Report, September 2026* (as Part I) | Published monthly report | The same 11 summary statistics, as calibration targets for `flex2-calibration-1.0` | `flex2/calibration.py`, `flex2/context_v2.py` | Published state-level statistic (monthly aggregate) | Hourly behaviour, any DT's loading, household response, UrjaSetu's effect |
| SRC-05 | MERC (State Grid Code) Regulations 2020, Reg. 39 "Demand Management" (PDF SHA-256 `1050cc0f9fd5d39fb2f2eec85130cbc14a5aa3d3ec95beef4c17d4260b8025df`, not committed) | Notified regulation | 39.3.1, 39.3.4–39.3.6: SLDC directs rotational curtailment through licensees; demand-response schemes are formulated by SLDC with OCC and approved by GCC | Basis for treating shedding as exogenous (`fixed_roster` default) and quota credit as hypothetical | Regulation | That any DR scheme credits household kW against shedding today |
| SRC-06 | MSEDCL Load-Shedding Circular No. 56, ED(II)/LM/PLS/09490 (PDF SHA-256 `e690fedc26c684134f79e151042bb68f1dc20fd0517f13005ced796a3bb6c6d8`, not committed) | 18.04.2022, a "temporary revision" of the Circular 46 protocol; current status unknown | Item 1 (DCL bands A–G3 and their hours), Annexure-A clock slots (G1-A 02:30–04:30 + 18:45–21:00; G1-B 04:30–06:30 + 21:45–24:00), Item 11 (shedding "as per instructions of SLDC Kalwa / LM Cell … as per system requirement only") | `flex2/regimes.py::DCL_SLOTS` (`dcl_slots`, scenario V2) | Published operating rule (possibly historical) | That the 2022 slots apply today or at a given feeder; that a feeder's lower load earns fewer hours |
| SRC-07 | MSEDCL circulars portal, load-shedding guidelines listing | Read 2026-12-22 | Circular 56 is the latest published non-agricultural protocol revision | Evidence index only (`15` §2) | Index | That no unpublished instruction supersedes it |
| SRC-08 | Secondary press (The Live Nagpur, 16 Mar 2026; Nagpur Today, 22 Apr 2022) | Press | Loss-based selection is still how shedding is applied | Context only; no number is used | Secondary report | Present-day slots or allocation logic |
| SRC-02, SRC-03 | MERC DF/DSM Regulations 2024 (DFPO); MSEDCL residential ToD rebate (as Part I) | As Part I | Planning values in economics v1.1 | `flex2/economics.py` | Regulation / tariff, used as ASSUMPTION inputs | That a DFPO credit would be paid for voluntary advice |
| — | Household reach, delivery, understanding, engagement, action size, delay, persistence, rebound, fatigue, opt-out | None: no measured value exists | Central values and sweep ranges | `flex2/config.py::AdvisoryConfig`, `flex2/scenarios.py` | ASSUMPTION (swept) | Anything about real households |

The contested MSLDC narrative share ("53%") is not used, as in Part I.

## II.2 Local real data (re-verified 2026-12-22)

There is no `data/` directory and no prepared eMARC, ESMI or IEX dataset on the development machine. Only the
preparation scripts exist (`scripts/prepare_emarc.py`, `scripts/prepare_esmi.py`, `scripts/prepare_esmi_voltage.py`,
`scripts/validate_esmi_hours.py`). v2 therefore uses the MSLDC monthly summary as a calibration target and synthetic
generators for everything else. No real time series was used.

## II.3 Synthetic inputs added by v2

| Array | Unit | Generator | Stream key |
|---|---|---|---|
| Household channel (SMS / IVR / none), voice preference, language match, response propensity, critical-first habit | per home | `household.make_behaviour` | `advisory-v2` / `static` (keyed by seed) |
| Per-event uniforms: delivery, understanding, engagement, delay, persistence, action size, opt-out | homes × days | `household.make_behaviour` | `advisory-v2` / `event`; identical in every arm (common random numbers) |
| DT-loading forecast error | DT × day | `events.plan_events` (lognormal, sd 0.08) | `advisory-v2` / `dt-forecast` |
| Exogenous shedding schedule (`fixed_roster`, `dcl_slots`) | days × DT × 96 | `regimes.scheduled_shedding` (`fixed_roster_schedule`, `dcl_slot_schedule`), computed before any arm runs | derived from the context and faults |

The world (fleet, demand, faults, context) is the frozen v1 world (`flex/world.py`), unchanged.

## II.4 Seeds — complete history

| Purpose | Seeds | Used by | Status |
|---|---|---|---|
| v1 burned (pre-protocol exploration) | 20261121–20261130, 20261201–20261230 | v1 | Forbidden everywhere |
| v1 development and calibration search (A-7) | 910001–910030 | v1 | Forbidden in v2 |
| v1 holdout | 920001–920040 | v1 (run once on `898361c`) | Forbidden in v2 |
| v2 calibration | 941001–941030 | `flex2-calibration-1.0` | Refused for interactive and development runs |
| v2 calibration check | 942001–942020 | out-of-sample check | Refused for interactive and development runs |
| v2 development | 943001–943040 | dev suite, demo, API, tests | Allowed for exploration |
| v2 holdout | 949001–949060 (V0), 949001–949030 (other scenarios) | protocol-v2 holdout, run once | Refused for everything but `--seeds holdout --confirm-holdout` |
| Bootstrap generator | 20261223 | 10,000 resamples | Fixed in the protocol |

`experiment.check_seeds` enforces the table, and the API returns 422 for reserved seeds. The audit behind it is in
`15` §0.

## II.5 Provenance chain of a v2 result

1. **Code.** Engine fingerprint `b7b2498206a6416b`: SHA-256 over the 14 flex2 engine modules
   (`experiment.ENGINE_MODULES`) plus the four v1 modules they import read-only (`V1_MODULES_USED`), recorded in every
   result. The freeze is the whole commit `743a035`, which also fixes the CLI's economics aggregation and publication.
2. **Configuration.** `Flex2Scenario.config_hash()` per scenario, listed in the manifest index.
3. **World and schedule.** The v1 world fingerprint per seed. The integrity checks confirm an identical world and,
   under exogenous regimes, an identical shedding schedule in every arm.
4. **Run directory.** `runs/flex2/<UTC>-<hex>/`, written by the safe writer, with `MANIFEST.json` (git commit and
   dirty flag, environment, versions, SHA-256 of every file). The holdout refuses to start from a dirty tree.
5. **Committed summary.** `python -m urjasetu.flex2.cli publish <run_dir> --purpose <dev|holdout>` verifies the
   manifest, refuses a holdout run from a dirty tree, and prints the slim summary committed under
   `docs/prototype/results/`. Its `source` block names the run directory and the SHA-256 of that run's manifest.
