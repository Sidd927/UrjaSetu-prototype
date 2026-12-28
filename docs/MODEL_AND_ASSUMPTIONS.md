# Model and Assumptions

This document describes what the code in `src/urjasetu/` actually computes. All data is **synthetic**, all results are **simulated**, and every price and cost is an **assumption**. Parameter defaults live in `src/urjasetu/lab/config.py`. Each field's description names its assumption ID in the [Phase 0 ledger](planning/CLAIM_SOURCE_ASSUMPTION_LEDGER.md) (EA-, FA-) or its safety invariant (SI-).

## 1. Time, units, signs
- 15-minute blocks (`DT_H = 0.25 h`), 96 per day, IST. Day 0 is the first simulated season day; history days are negative.
- Power in kW, energy in kWh, money in ₹. Field names carry units (`_kw`, `_kwh`, `_inr`).
- "Avoided" means `baseline − urjasetu`, so positive favours UrjaSetu.

## 2. Synthetic world (`synth.py`)
Generated separately from the engine. Every random quantity comes from a named, seeded stream:
`stream(seed, name) = default_rng(SeedSequence(seed, spawn_key=sha256(name)))`.

### 2.1 Population (per home)
| Attribute | Model | Assumption |
|---|---|---|
| Transformer (DT) | 4 DTs × 100 homes (default) | EA-18 |
| Income segment | Mix 50/35/15 (low/middle/higher), tilted per DT (DT0 lower-income heavy … DT3 higher-income heavy) | EA-14 |
| Inverter ownership | 35% / 65% / 80% by segment | C-038 (no representative source) |
| Consent | 60% of inverter owners | S-2 needed |
| Mechanism (participants) | EP-1 45%, EP-2 35%, EP-3 10%, EP-4 10%. EP-2/EP-3 need a plug-connected inverter input (60% of inverters); otherwise the home falls back to EP-1 | PHYSICAL §4, EA-11 |
| Battery | Lead-acid 12 V 100/150/200 Ah or 24 V 2×150/2×200 Ah by segment; LFP 2.0/2.5 kWh (60% of EP-4, 3% of others) | EA-01, EA-20 |
| State of health (truth) | Normal(0.80, 0.12), clipped to [0.45, 1.0]; LFP +0.1 | EA-03 |
| Efficiencies | Lead-acid: inverter 0.80, charge 0.72; LFP: 0.88, 0.92 | EA-05, EA-06 |
| Low-voltage cut-off | 20% (lead-acid), 8% (LFP) of capacity | assumption |
| Charger AC draw at bulk | 0.20 kW (12 V), 0.35 kW (24 V), 0.30 kW (LFP) | EA-09, C-031 |
| Backed-load share | Uniform 28–50% of non-AC load; capped by inverter rating (0.65 / 1.0 kW) | EA-10 (calibrated: mean evening backed load ≈ 0.28 kW) |
| Critical load | 35% of evening non-AC load, clipped to 0.04–0.12 kW | assumption |
| Critical/medical flag | 2% of homes; never dispatched | HZ-10 |

### 2.2 Demand (per home, per block)
```
nonAC = shape_seg(b) · scale_h · weekend · e^{N(0,0.10)}_day · e^{N(0,0.10)}_block + fan_seg · max(T − 28 °C, 0)
AC    = 1.3 kW · units_h · clip((T − 31)/9, 0, 1) · hour_factor(b) · e^{N(0,0.15)}
total = nonAC + AC + fridge_seg ;   backed = min(nonAC · backed_share_h, inverter_kW_h)   (0 without inverter)
```
Stylised hourly shapes peak at about 20:00–21:00. **The model is not calibrated to any real feeder.**

### 2.3 Weather, renewable availability, outages, behaviour draws
- **Temperature:** a hot semi-arid (Jaipur-like) seasonal cycle plus a monsoon dip, an AR(1) daily anomaly (ρ = 0.72, σ = 1.6 °C) and a diurnal shape. The day-ahead forecast is actual plus a daily error N(bias, σ_f), default σ_f 1.5 °C.
- **Evening renewable-availability index:** AR(1), mean 0.55. A shortfall day occurs when the index is below 0.32, with depth up to 18% of the feeder evening allocation. The shortfall is announced day-ahead with probability 0.8.
- **Fault outages:** Poisson, 0.12 per DT per day, with exponential duration (mean 6 blocks), identical in both runs.
- **Behaviour draws:** compliance, forgetting, device failure, opt-out, communication reachability and estimate errors are pre-drawn uniforms or normals, identical in both runs (common random numbers).

## 3. Engine (`engine.py`): physical contract
A standard home inverter discharges **only** when its AC input sees no mains: during an outage, or during an event that interrupts the input (EP-1 by the household, EP-2/EP-3 by a plug). It then supplies **only the backed circuit**, never exports, and recharges as soon as it reconnects (EP-4 may limit or defer recharge).

Per home, per block, with `E` the stored energy (kWh), `E_max = nominal·SOH·scale` and `E_min = cutoff·E_max`:
```
serve_from_battery = inverter ∧ (¬mains ∨ input_open)
need_dc  = P_backed · Δt / η_inv
frac     = min(1, (E − E_min) / need_dc)
E       -= need_dc · frac
charging (mains ∧ input closed ∧ not deferred):  p_ac = P_chg · taper(SOC) · rate_limit · rebound_mult
E       += p_ac · η_chg · Δt   (capped at E_max)
import   = mains ? P_unbacked + (input_open ? 0 : P_backed) + p_ac + p_float : 0
unserved = mains ? P_backed·Δt·(1−frac)·[input_open]  :  P_unbacked·Δt + P_backed·Δt·(1−frac)
critical_unserved = min(critical_kW, P_total)·Δt·(1−frac) when on battery; full critical demand without mains and inverter
taper(SOC) = 1 below 0.8, falling linearly to 0.15 at full
```
Invariants checked by tests: `E_end − E_start = Σstored − Σdischarged` (≤ 1e-9 kWh); `demand = served_grid + served_battery + unserved`; import ≥ 0 (no export); SOC ∈ [cut-off, 1].

### 3.1 Transformer and feeder
- DT rating 100 kVA × pf 0.9 = 90 kW.
- **Trip** if loading exceeds 150% in a block, or 125% for 4 consecutive blocks. A tripped DT is out for 4 blocks. These thresholds are an ASSUMPTION (Decision D1-06).
- **Shortfall shedding** applies 18:30–23:00 on shortfall days. Feeder cap = `0.92 × Σ ratings × (1 − depth)`. Whole DTs are shed in an hourly rotation until demand is at or below the cap.
- **Restoration:** after a DT has been out for ≥ 2 blocks, UrjaSetu (with restoration stagger on) holds EP-3 inputs open for 1–8 blocks while battery-side SOC stays above reserve, and ramps EP-4 charging to 50% for 3 h. EP-2 is not held after outages, because it cannot measure SOC.

### 3.2 Event execution and failure paths (per selected home)
| Order | Outcome | Delivered counted? |
|---|---|---|
| e-stop already active | no command, not counted as called | n/a |
| comms outage / unreachable | `COMMAND_NOT_DELIVERED` | 0 |
| EP-1 household does not act | `NO_RESPONSE` | 0 |
| EP-2/3/4 device fails | `DEVICE_FAILED` | 0 |
| DT out at start | `OUTAGE_AT_START` | 0 |
| outage since decision, or telemetry shows battery not full/above reserve | `CANCELLED_PRESTART` (pre-start re-validation) | 0 |
| during event: outage | `OUTAGE_SUPERSEDED` (battery returns to backup duty) | up to then |
| during event: household override | `OPT_OUT` | up to then |
| during event: EP-3/EP-4 battery-side SOC reaches the planned reserve | `RESERVE_REACHED` (device-local) | up to then |
| during event: e-stop | `ESTOP` | up to then |
| planned end | `COMPLETED`; EP-1 forgets to reconnect with p = 0.10, staying open 8 more blocks | up to planned end |

**Delivered** = battery-served backed load while mains was available and the input was interrupted by an event. This is grid import displaced; "avoided charging" is not added (conservative).

## 4. Forecast (`forecast.py`)
- **Target:** DT underlying load for each block of day D, issued D−1 18:00.
- **Features:** load at D−2, D−7 and the 4-week same-block mean; temperature forecast; temperature × evening; daily max forecast; weekend; 3 diurnal harmonics (sin and cos: since Stage 5M a fixed, platform-independent table, `tod-harmonics-canonical-v2`, by default; the historical run-time `tod-harmonics-libm-v1` on request; see `RUNNING.md`); evening flag; DT one-hot. Loads from D−1 are never used (leakage test).
- **Models:** persistence (D−2), seasonal naive (D−7), 4-week same-block mean, ridge (closed form, standardisation fitted on training rows only), and `HistGradientBoostingRegressor` (150 iterations, deterministic).
- **Split:** chronological. Train = all history except the last 60 days; validation = the 30 days before that; test = the last 30 days before the season.
- **Selection** = minimum validation evening MAE (17:00–23:30). The selected model is refit on train + validation for the season.
- **Interval:** validation evening residual 10th/90th percentiles added to P50.
- **Metrics:** MAE, RMSE, MAPE (load strictly positive), bias, and stress-evening precision/recall (evening peak above target loading).

## 5. Dispatch (`dispatch.py`, `eligibility.py`, `safety.py`)
1. **Day-of decision at 16:00.** Use the forecast quantile (P50 default) for each DT.
2. **Trigger:** forecast above 115% of rating in 17:00–23:30, or an announced shortfall. Otherwise no event.
3. **Requirement:** `req[k,b] = max(fc − 1.05·rating, shortfall share)`. The window is the ≤ 2 h span with the most requirement; on shortfall days it is aligned to end with the shortfall (rebound guard).
4. **Hard eligibility (all reasons recorded):** consent; medical; ≤ 1/day, ≤ 3/week, ≤ 60/year; fresh telemetry; mains on and not recovering (16 blocks after an outage); SOC σ ≤ 0.20; SOH ≥ 0.60; useful load ≥ 0.03 kW; and the energy budget for a ≥ 30 min slot.
5. **Energy budget (lower-confidence):**
   - `SOC_lb = SOC_est − 1.645·σ`
   - `draw = kW·h/η_inv`
   - post-event `SOC_lb ≥ 0.30`
   - `DoD = draw/E_max_est ≤ 0.30` (lead-acid) or `0.50` (LFP)
   - post-event backup for critical load ≥ 2 h
   - Unknown SOH (EP-1/EP-2) is assumed to be 0.65.
6. **Feasible slot length** = the longest duration (≤ window) meeting step 5.
7. **Ordering:** rotation by (events in last 7 days, events in season, days since last, hash), or largest contribution first.
8. **Slot assignment:** each home in order is assigned the offset that covers the most unmet `target = req × 1.2`, until the target is covered.
9. **SafetyGate:** an independent re-implementation of every hard rule. Violations are vetoed and recorded.

**Operator knowledge (snapshot):**
- EP-1 has no telemetry. The prior is SOC 0.95 (σ 0.18), raised to σ 0.30 after a recent outage.
- EP-2 σ 0.12 (plug metering); EP-3 σ 0.07; EP-4 σ 0.05.
- Backed-load estimate error: 40% for EP-1 (segment averages); 8–10% for the others.

## 6. Reliability ledger (`ledger.py`)
- **Headline:** critical-load household-hours of interruption = Σ over homes and blocks with unserved critical demand × 0.25 h, feeder-wide, including homes without inverters.
- **Verdict:** NET BENEFIT if more than +0.25 h is avoided; NET HARM if worse than −0.25 h; otherwise NO MATERIAL CHANGE.
- **Also reported:**
  - unserved energy (total and critical), trips, trip and shed DT-hours;
  - energy above rating, overload hours, feeder peak;
  - the flexibility funnel (requested, expected, delivered, failed, curtailed, cancelled);
  - paired import reduction during events, rebound extra import outside events, rebound peak, recharge energy and net import change;
  - risk (reserve breaches, event-caused unserved, participants worse off);
  - benefit and harm by group.

## 7. Key limitations
1. Synthetic, uncalibrated demand and topology. One feeder archetype.
2. Mechanism behaviour (compliance, plug interruption, OEM API) is hypothetical. EP-2/EP-3 physics needs the S-1 bench test.
3. Protection, shedding and restoration rules are stylised.
4. Lead-acid physics is simplified (no Peukert term, no temperature model in the battery, no voltage model).
5. Forecast lags use underlying (outage-free) load. In reality, metered load is distorted by outages and events.
6. Annualisation assumes 120 stress days per year at the simulated season's event rate.
