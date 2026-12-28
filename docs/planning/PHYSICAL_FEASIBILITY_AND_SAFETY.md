# Physical Feasibility and Safety

> **Status: PROPOSAL — awaiting human approval.** Phase 0, 2026-10-21. This is engineering analysis for planning. **It is not an installation guide.** Nothing here authorises work on live mains wiring, inverter internals or battery terminals. Any physical work beyond plugging certified consumer devices into existing sockets requires a qualified, licensed electrician or electrical engineer and certified equipment (§9).

## 1. Verdict

1. **A standard Indian home inverter/UPS cannot export to the grid and cannot be "dispatched" as built.** While mains is present it passes mains straight through to the backed loads and charges the battery. Whether the battery discharges depends only on whether the unit sees mains at its input. There is no grid-tie stage, no anti-islanding and no export path (C-030).
2. **One physically credible path to discharge during normal grid operation exists:** make the inverter *see* an outage by interrupting its **AC input**. The inverter does what it was designed to do: it transfers to battery and supplies only the **inverter-backed circuit**. The result is **behind-the-meter load substitution**. Household grid import falls by roughly the backed-circuit load plus any charging current that would otherwise have flowed. Nothing is exported.
3. That path has three hard consequences the current concept ignores:
   - (a) the achievable reduction per home is capped by the **backed-circuit load** (≈ 0.1–0.45 kW, EA-10), not by battery size;
   - (b) on reconnection the charger immediately draws **~150–320 W per home for several hours** (EA-09). This creates a **rebound peak** and pushes recharge into night hours, when 2026 exchange prices are often just as high (C-003, C-008);
   - (c) each event lowers the battery's **backup reserve** for several hours, which directly conflicts with the reason the household bought it.
4. The only physical mechanism that captures the full value (recharge in solar hours, reserve floor enforced by the battery management system, ramped recharge, trustworthy SOC) is **firmware-level control in a connected inverter (EP-4)**. That requires an OEM partnership; it cannot be done with a retrofit.
5. **The ESP32 + SCT-013 + relay concept is not a credible sensing or control design as stated.** The CT measures AC current only, not SOC. A relay in the mains input path is mains rewiring. And ₹900–1,200 is a bare component cost, not a safe installed system (§6).

**Recommendation:** for the prototype, *model* EP-1 (behavioural request), EP-2 (certified plug-level input interruption) and EP-4 (OEM flex-ready inverter) as distinct "actuation profiles" with honest capability limits. Do not build mains-connected hardware. Validate EP-2's physics with one supervised, plug-in-only bench test (S-1, §10).

## 2. How a typical home inverter/UPS works

```mermaid
flowchart LR
  subgraph Home
    M[Utility meter] --> DB[Distribution board]
    DB -->|non-backed circuits: AC, geyser, pump, fridge*| L1[Unbacked loads]
    DB -->|wall socket or wired input| IN[Inverter AC input]
    subgraph UPS[Home inverter/UPS]
      IN --> RLY{Transfer relay}
      IN --> CHG[Charger]
      CHG --> BAT[(12/24 V lead-acid battery)]
      BAT --> INV[Inverter stage]
      INV --> RLY
    end
    RLY --> L2[Inverter-backed circuit: lights, fans, TV, router]
  end
```

\* Which loads are backed varies by installation. Heavy loads are usually not backed.

| State | Transfer relay | Battery | Grid import of the backed circuit |
|---|---|---|---|
| Mains present (normal) | Mains → loads (bypass) | Charging (bulk/absorb) or float | Backed-circuit load + charger power |
| Mains absent (outage) | Inverter → loads (~10–20 ms transfer) | Discharging | 0 (supply is absent anyway) |
| Mains restored | Back to bypass | **Recharging immediately at bulk current** | Load + up to ~300 W charging, for hours |
| Battery at low-voltage cut-off (~10.5 V/12 V) | Output off | Protected only against over-discharge | — |

Key point: the **only** control input of a standard unit is "is mains present at my input?". There is no API for "discharge X kW now", "charge later" or "keep 60% reserve" (C-030, C-032).

## 3. The four functions people conflate

| Function | What physically happens | Possible with a standard home UPS? | Grid-visible effect | Measurable how |
|---|---|---|---|---|
| **F1 Reduce household grid import by supplying household loads from the battery** | Input interrupted; battery supplies the backed circuit | **Yes**, via EP-1/EP-2 (or EP-4) | Lower import at the meter during the event, **higher import afterwards** (recharge + losses) | Smart-meter interval data against a baseline; or input-side plug metering |
| **F2 Discharge through a dedicated controlled load** | Battery energy dissipated in or used by a specific load | Only as a special case of F1. Discharging into a dummy load has no value | None useful | — |
| **F3 Export power to the grid** | Power flows from home to grid | **No.** Needs a grid-tie inverter with certified anti-islanding, a utility interconnection agreement and net/gross metering | Reverse flow | Bidirectional meter |
| **F4 Provide a demand-response / flexibility service under a programme** | F1 delivered on request, measured against a baseline, settled under rules | **Only if** a DISCOM programme or registered-aggregator contract exists (RERC Reg. 3.4.1) **and** the resource qualifies (Q-01) | MW of DF counted towards the DISCOM's DFPO | IPMVP-style EMV by an independent IVA (C-013) |

UrjaSetu's prototype can **simulate F1** and **estimate** what F4 would be worth under stated rules. It must never claim F3. It must not claim F4 exists until a programme does.

## 4. Candidate energy paths (EP-)

| EP | Mechanism | Hardware | Achieves | Does not achieve | Key risks | Qualified work required? | Indicative cost per home (component) |
|---|---|---|---|---|---|---|---|
| EP-0 | Status quo | none | Backup only | Any flexibility | — | — | 0 |
| **EP-1** | **Behavioural request**: SMS/IVR asks the household to switch off the socket feeding the inverter input for a window, then switch it back on | none | F1 at zero capex; consent is explicit on every event | Guaranteed response; telemetry; reserve protection | Forgetting to switch back → battery drains to cut-off and backup is lost; low compliance; M&V needs smart meters | No (the household operates its own existing switch) | 0 + communications |
| **EP-2** | **Certified plug-in smart socket** (BIS-marked, 16 A, energy-monitoring) between the wall socket and the inverter's input plug. It opens on command with a **local auto-reclose timer** | Off-the-shelf certified smart plug | F1 automatically; **input-side metering gives baseline, event and rebound** for the backed circuit; local fail-safe timer | Reserve protection based on measured SOC; recharge deferral; works only where the inverter input is plug-connected and within the plug's rating | Cloud/Wi-Fi dependency; vendor-cloud security; plug fails open → battery drains; current rating must exceed bypass load + charging | **Applicability check** by a qualified person (rating, plug type, wiring condition). No wiring changes | ₹600–1,600 (C-033) |
| EP-3 | EP-2 **plus a battery-side monitor** (DC voltage, optionally current and temperature) using a certified product or a properly engineered, fused, enclosed design | Smart plug + battery monitor | Adds SOC/reserve estimation and battery health; supports **closed-loop event termination** | Recharge deferral | Battery terminals carry very high short-circuit current: needs fusing at the terminal, insulation, enclosure, hydrogen-safe placement | **Yes**, for any battery-terminal connection | ₹2,000–5,000 (FA-02) |
| **EP-4** | **OEM "flex-ready" connected inverter**: firmware modes for scheduled battery-supply window, reserve floor, charge deferral to solar hours, ramped/randomised recharge, telemetry over the OEM cloud | New or upgraded inverter (replacement cycle) | Full value: reserve enforced by firmware, **recharge in solar hours**, no rebound spike, trustworthy telemetry | Retrofit of the existing base | Needs an OEM partnership, firmware security, certification | OEM engineering plus certification | Incremental BOM unknown (Q-04) |
| EP-5 | **Charge deferral only** (no extra discharge): after an outage, delay recharging out of the evening peak into solar hours | Needs EP-4 | Shifts recharge load without extra cycling or wear | Reduction when the battery is already full | Lower reserve for longer after an outage: needs a household-set floor | OEM | — |
| EP-6 | **Non-battery flexible loads** in the same homes: water pumps (overhead tank = storage), storage geysers, laundry | Timer or smart plug on the pump/geyser socket, or behavioural | Peak shift with **zero battery wear** and no backup impact | Applies only to homes with such loads (pump ownership is a minority; BEE/CLASP 2026) | Water-supply schedules; motor inrush; pump-socket ratings | Check the rating; pumps are often hardwired, which makes qualified work necessary | ₹600–1,600 |
| EP-7 | **Grid export / grid-tie retrofit** | Grid-tie inverter + interconnection | F3 | — | Islanding, protection, approvals, cost | **Yes**, plus a utility agreement | High; out of scope |
| EP-X | **Custom relay + ESP32 in the inverter mains input or output** (the original concept) | DIY electronics on mains | F1 | — | Uncertified mains switching; shock and fire; insurance and warranty voidance; liability | **Yes**. **Rejected for the prototype** | n/a |

**EP-2 caveat.** Interrupting the input with a smart plug interrupts **both** pass-through supply and charging. EP-2 cannot defer recharging without also leaving the loads on battery. Only EP-4/EP-5 can do "discharge now, recharge at noon".

## 5. Event physics, outage interaction and battery factors

### 5.1 Per-home energy and power during an event (EP-1/EP-2)

- Grid-import reduction while the event runs: ΔP_import(t) = P_backed_load(t) + P_charge_baseline(t). P_charge_baseline is ~0 if the battery was already floating.
- Battery energy drawn: E_dc = ∫ P_backed_load / η_inv dt, bounded by the reserve constraint (SI-02, SI-03).
- **Effective per-home reduction is ~0.1–0.45 kW**, not "battery kWh / window". A 1.8 kWh battery cannot deliver 0.72 kWh in 2 h if the backed load is only 0.15 kW: it delivers 0.30 kWh AC.
- Post-event: ΔP_import(t) is about +P_charge(t) for 3–6 h, plus extra energy E_dc/η_chg. **Net household energy rises** by ≈ E_ac × (1/RTE − 1) ≈ +0.3 to +0.7 kWh per event at RTE 0.45–0.65 (CURRENT_STATE_AUDIT §4; ECONOMIC_MODEL §3).

### 5.2 Rebound

If N homes reconnect together, the fleet's charging step can approach N × 0.25 kW, which is **comparable to or larger than** the reduction it delivered. Mitigations available by path:

| Mitigation | EP-1 | EP-2 | EP-4 |
|---|---|---|---|
| Randomised staggered reconnection over 30–90 min | Weak (people act on their own schedule) | **Yes** (per-plug jitter) | Yes |
| End events at a time when the network is less constrained | Yes | Yes | Yes |
| Ramped or limited charge current | No | No | **Yes** |
| Defer recharge to solar hours | No | No | **Yes** |

The simulator **must** model rebound (FR-IMP-03). The dashboard must show net, not gross, effect.

### 5.3 Outage during or after an event

| Case | Physical behaviour | Required system behaviour |
|---|---|---|
| Outage begins **during** an event | The inverter is already on battery, so supply continues seamlessly. Backup duration is lower by the energy already used | Event auto-terminates for that home (SI-09). Mark the event "superseded by outage". No credit penalty. Reconnect the input (EP-2) so charging resumes when mains returns |
| Outage begins **after** the event, before recharge completes | Backup hours are reduced until recharge finishes (~4–6 h for 40% DoD) | Dispatch must ensure post-event backup ≥ the household's declared minimum backup hours (SI-03). Model the outage probability in the post-event window (EA-13) |
| Area under rostered load-shedding at the event hour | Battery likely in use already or depleted | Exclude the home (SI-08). Note that high-outage areas have the most inverters but the least spare battery |

### 5.4 Factors affecting dispatchable energy

| Factor | Effect | Model treatment |
|---|---|---|
| Chemistry (flooded tubular, flat plate, SMF/VRLA, LFP) | Cycle life, efficiency, OCV-SOC curve, maintenance (water top-up), gassing | Per-home chemistry parameter; LFP has different curves (EA-20) |
| Age / SOH | Less capacity; higher internal resistance; unknown for most homes | SOH distribution plus an "unknown" class with conservative derating (SI-06) |
| Temperature | Hot rooms (35–45 °C) accelerate ageing; cold reduces capacity | Temperature input (city weather) with derating; optional sensor in EP-3 |
| Discharge rate | Effective capacity falls at higher rates | Rate derate (EA-02) |
| Inverter efficiency at part load | Small loads on large inverters are inefficient | Efficiency curve vs load fraction (EA-05) |
| Charging pattern / partial state of charge | Incomplete recharges after outages leave batteries chronically undercharged, causing sulphation | Recharge model + outage process; skip events when the battery has not reached float |
| Measurement uncertainty | SOC unknown within ±7–20% | Dispatch on a **lower confidence bound** of usable energy (SI-05) |

### 5.5 Can the benefit be achieved without unacceptable degradation, inconvenience or risk?

- **Degradation:** for **rare, shallow events** (e.g. ≤ 60/year at ≤ 30% DoD), extra cycle consumption is small next to calendar ageing (≈ 1–2% of rated cycle life per year under EA-07). For **daily** 40% cycling it is material and uncertain. The prototype should therefore support an **annual event budget per home** (SI-12), and the economics must charge a wear cost (ECONOMIC_MODEL §4).
- **Inconvenience:** a 10–20 ms transfer at event start and end (designed behaviour, EA-17); reduced backup for several hours; for EP-1, the household has to act. Consent and opt-out must be per event (SI-10).
- **Electrical risk:** EP-1 adds none beyond normal switch use. EP-2 adds a certified plug in series, subject to a rating check. EP-3 and above add battery-side work and need qualified installation. EP-X is unacceptable without certification.

**Answer: yes, conditionally,** for EP-1/EP-2 with an event budget, a backup-hours floor, staggered reconnection and wear-aware dispatch. Full value needs EP-4.

## 6. Sensing and control audit

### 6.1 What each proposed component can and cannot do

| Component | Directly measures / controls | Cannot do | Notes |
|---|---|---|---|
| **SCT-013-000** split-core CT (100 A : 50 mA) | AC RMS current in **one** conductor (needs a burden resistor, bias and ADC sampling) | DC battery current; voltage; real power (without voltage sensing); SOC | Must clamp a single conductor, not the whole cable. Accuracy at the 0.5–2 A currents typical of backed circuits is poor on a 100 A CT: a 5–30 A CT would suit better |
| **ESP32** ADC | Sampled analogue voltages (0–3.3 V) | Accurate metering: the ADC is known for non-linearity and noise; needs calibration or an external ADC/metering IC | Wi-Fi/BLE connectivity; low-income homes may lack Wi-Fi (EA-15) |
| **Relay module** | Switching a circuit | Safe mains switching unless the whole assembly is certified (creepage, enclosure, fusing, rating) | Hobby relay boards are not suitable for unattended mains switching in homes |
| Certified energy-monitoring smart plug | Mains V, I, P, kWh at the plug; on/off; local timers | DC side; SOC | Vendor cloud; some support local APIs (Matter or vendor LAN). Choose for local control |
| DC monitor (shunt + voltage; e.g. INA226-class ±36 V) | Battery voltage, current (→ coulomb counting), with a temperature probe | SOC directly (estimated only) | Must be fused at the battery terminal; the shunt must be rated for inverter currents (≥ 100 A at 12 V for an 850 VA unit) |
| AC voltage-presence detection | Whether mains is present | — | Only with certified isolated modules |

### 6.2 Measured vs derived variables

| Variable | Measured by | Derived estimate | Error bound (planning) |
|---|---|---|---|
| Input power / energy of the backed circuit (EP-2) | Smart-plug meter | Baseline, event reduction, rebound | ±2–5% (device class; verify) |
| Battery voltage (EP-3) | DC monitor | SOC via OCV curve **at rest only** | ±10% at rest; ±20% under load (EA-16) |
| Battery current (EP-3) | Shunt | SOC via coulomb counting; needs periodic OCV/full-charge resets | ±5–10% accumulating drift |
| SOH | — | Capacity test from a full discharge or partial-discharge fit | ±10–15% (validation needed) |
| Outage occurrence | Plug sees input voltage = 0 | Outage log | Good |
| Backed-load power during an event | Not measurable at the input (the plug reads 0) | Estimated from pre-event input power or from the DC monitor × η_inv | ±20–30% without EP-3 |
| Household total import | DISCOM smart meter (if present; 15/30-min) | Event M&V | Meter-class accuracy; data access needs consent and a DISCOM agreement |

### 6.3 Calibration, failure detection and isolation requirements

- **Calibration:** two-point or more calibration for any custom sensing; OCV-SOC curve per chemistry; periodic recalibration at full charge (float detection).
- **Sensor plausibility checks** (software, SI-07): range checks (e.g. a 12 V battery must read 10.0–15.5 V); rate-of-change limits; stuck-value detection; timestamp monotonicity; clock-skew bounds; cross-checks (input power must be ≈ 0 when "on battery").
- **Isolation and protection** (hardware; qualified design): mains-side devices must be certified. DC connections need a fuse within ~10–20 cm of the positive terminal, insulated lugs, a strain-relieved enclosure, and placement away from battery vents (hydrogen).
- **Local fail-safe:** the device must return to "input connected" (normal UPS operation) on any of these: watchdog expiry, loss of the command channel, event maximum duration reached, a local low-voltage threshold (EP-3), or a power cycle. This is SI-14. It **must be implemented in device-local logic** (smart-plug timer or firmware), not only in the cloud.

### 6.4 Remote control vs supervisory-only

| Design | Description | Recommendation |
|---|---|---|
| Supervisory-only | Platform computes eligibility and sends recommendations; the household acts (EP-1) or confirms | **Default for any first field trial** |
| Constrained remote control | Platform sends signed, time-bounded commands; the device enforces local limits and auto-reverts | Only after S-1, with certified devices, per-home applicability checks and explicit opt-in to automation |
| Unconstrained remote control | Cloud switches loads freely | **Never** |

### 6.5 Is ₹900–1,200 realistic?

| Tier | Contents | Component cost (indicative, Oct 2026 listings) | Installed cost (assumption) |
|---|---|---|---|
| T0 (EP-1) | Nothing | ₹0 | ₹0 + onboarding call |
| T1 (EP-2) | BIS 16 A energy-monitoring smart plug | ₹600–1,600 | ₹900–2,200 incl. applicability check, onboarding, ~10% spares |
| T2 (EP-3) | T1 + certified or engineered DC battery monitor with fuse, enclosure, temperature probe | ₹2,000–5,000 | ₹3,000–7,000 incl. qualified installation |
| T3 (custom) | ESP32 + CT + DC sensing + certified switching + PSU + enclosure + GSM modem (if no Wi-Fi) | ₹2,500–6,000 BOM at small volume, **plus certification cost** | Not viable for the prototype |

**Conclusion:** ₹900–1,200 is realistic **only for T1** (a certified smart plug, not a custom device), and only where the inverter input is plug-connected. A device that also senses the battery (the original "SENSE" step) costs roughly 3–6× that figure installed. The deck's "no rewiring" holds only for T0/T1.

## 7. Dispatch safety policy: invariants (SI-)

These invariants are **authoritative** here. They are implemented in a dedicated `SafetyGate` that independently validates every proposed dispatch (SYSTEM_ARCHITECTURE §4). They are tested in T-SAF-* (TEST_STRATEGY §3). Default parameter values are proposals awaiting D-14.

| ID | Invariant | Default parameter | Enforcement layer | Negative test |
|---|---|---|---|---|
| SI-01 | **Consent:** a home is dispatched only with a valid, unexpired, non-withdrawn consent record covering the mechanism and event type | — | Software (platform) | T-SAF-01 |
| SI-02 | **Depth cap:** grid-service discharge per event ≤ `max_event_dod` of *estimated usable capacity*, measured from a defined pre-event SOC baseline (SOC_start, lower confidence bound) | 0.30 lead-acid; 0.50 LFP (40% only with OEM confirmation) | Software; device-local termination for EP-3/EP-4 | T-SAF-02 |
| SI-03 | **Backup-first floor:** after the event, the estimated remaining backup at the household's essential load ≥ `min_backup_hours` (household-set, never below the system floor) | System floor 2.0 h; household may raise it | Software; firmware for EP-4 | T-SAF-03 |
| SI-04 | **Daily cap:** ≤ 1 grid-service event per home per calendar day (IST) | 1 | Software (idempotent ledger) | T-SAF-04 |
| SI-05 | **Uncertainty-aware energy:** use the lower bound (mean − k·σ) of usable energy; homes with σ above a threshold are excluded | k = 1.645; σ_max = 20% SOC | Software | T-SAF-05 |
| SI-06 | **Unknown or degraded battery:** SOH unknown → conservative derate; SOH < 0.6, or flagged failing → excluded | — | Software | T-SAF-06 |
| SI-07 | **Telemetry quality:** stale data (age > `max_age`), invalid (range/plausibility failure) or low confidence → excluded, with a reason code | max_age 30 min | Software | T-SAF-07 |
| SI-08 | **Outage priority:** a home currently on battery due to an outage, or in a declared outage/load-shed zone, or recovering (not yet at float after an outage) → excluded | recovery window until float or 6 h | Software | T-SAF-08 |
| SI-09 | **Outage supersedes event:** if mains is lost during an event, the event ends for that home and the platform issues no further commands until recharge | — | Software + device (EP-2 recloses input) | T-SAF-09 |
| SI-10 | **Opt-out precedence:** a household opt-out or override (any channel) takes effect immediately and beats any command; no penalty | ≤ 1 command cycle | Software + device local button (EP-2) | T-SAF-10 |
| SI-11 | **Fairness rotation:** among eligible homes, no consecutive-day dispatch while an eligible home with fewer recent dispatches exists; contributions normalised by capacity | rolling 7-day window | Software | T-FAIR-01..03 |
| SI-12 | **Event budget:** ≤ `max_events_per_year` and ≤ `max_events_per_week` per home | 60/yr; 3/week | Software | T-SAF-12 |
| SI-13 | **Command integrity:** every command has a unique ID, monotonic sequence, `not_before`/`expires_at` window and authentication tag; duplicates are idempotent; stale, replayed or out-of-sequence commands are rejected; conflicting commands resolve to the **safest** state (input connected) | expiry ≤ event end + 5 min | Software (platform + device) | T-SEC-01..04 |
| SI-14 | **Local fail-safe:** devices auto-revert to normal UPS operation on watchdog expiry, max-duration timer, command-channel loss, power cycle or local low-voltage threshold | max duration = event + 10 min | **Device-local** (plug timer / firmware). Software can only verify configuration | T-SAF-14 (simulated) + S-1 (physical) |
| SI-15 | **Emergency stop:** an operator e-stop cancels all active and pending events fleet-wide and issues "restore" with staggered reclose; it is logged | — | Software | T-SAF-15 |
| SI-16 | **Safe fallback:** if the forecast or optimiser fails or times out, the system issues **no dispatch** (fail-closed) or a pre-approved conservative static plan. It never "best guesses" a full dispatch | — | Software | T-SAF-16 |
| SI-17 | **Mechanism capability:** a home is assigned only actions its actuation profile supports (EP-1 → request only; EP-2 → input interrupt; EP-4 → charge deferral and so on) | — | Software | T-SAF-17 |
| SI-18 | **Restart safety:** after a controller restart, state is rebuilt from the durable event ledger before any new command; in-flight events are reconciled; nothing is re-sent blindly | — | Software | T-SAF-18 |
| SI-19 | **Rebound limit:** the planned reconnection schedule keeps the fleet's projected post-event import step ≤ `max_rebound_kw` per DT | 50% of event reduction | Software (planning) | T-IMP-03 |
| SI-20 | **Never export / never bypass protection:** no actuation profile may represent export, or disable inverter protections or low-voltage cut-off | — | Design rule + code review + schema (no such action type exists) | T-SAF-20 (schema test) |

**Can be enforced in software:** SI-01..13, 15..19. **Need device-local or hardware enforcement:** SI-14, plus the physical half of SI-02, SI-09 and SI-10. **Need physical testing to validate:** SI-02/03 parameter values (battery behaviour), SI-14 (fail-safe actually works), EA-17 (transfer harmlessness), rebound magnitude (SI-19).

## 8. Safety hazard register (HZ-)

| ID | Hazard | Cause | Consequence | Severity | Likelihood (pre-control) | Controls | Residual / owner |
|---|---|---|---|---|---|---|---|
| HZ-01 | Electric shock / fire from DIY mains switching | EP-X custom relay | Injury, fire, liability | Catastrophic | Medium if built | **Rejected design**; certified devices only; qualified electrician for anything beyond plug-in | Low (by exclusion) |
| HZ-02 | Battery short-circuit at the terminal | Sensor leads, tools | Arc flash, burns, fire | Critical | Medium | No battery-terminal work in the prototype; EP-3 only by qualified installers with a fuse at the terminal | Low |
| HZ-03 | Hydrogen accumulation | More frequent charging of flooded batteries in enclosed spaces | Explosion risk near sparks | Critical | Low-medium | Ventilation guidance; no electronics above vents; event budget limits extra charging | Low-medium |
| HZ-04 | Loss of backup during a real outage | Event drained the reserve; outage follows | Health, safety, livelihood impact (the core harm) | Major | Medium | SI-02/03/05/08/09; event budget; household floor | Medium; needs field data |
| HZ-05 | Battery left disconnected / draining to cut-off | EP-1 forgetfulness; plug fails open | Backup lost; deep discharge damages the battery | Major | Medium (EP-1) | EP-1 end-of-event reminder call; EP-2 local reclose timer; deep-discharge alerts (EP-3) | Medium (EP-1), Low (EP-2) |
| HZ-06 | Smart-plug overload | Bypass load + charging exceeds the plug rating | Overheating, fire | Critical | Low-medium | Applicability check (rating ≥ 1.25 × max input current); 16 A rated only; exclude hardwired or high-load inverters | Low |
| HZ-07 | Accelerated battery degradation | Daily or deep cycling, heat, partial state of charge | Early replacement cost, lost trust | Moderate | Medium-high | Event budget; DoD cap; temperature derate; wear cost in economics | Medium |
| HZ-08 | Rebound overload of a DT | Simultaneous reconnection | DT fuse/overload trip → outage for everyone on the DT | Major | Medium at scale | SI-19; staggered reconnection; DT-level constraint | Low-medium |
| HZ-09 | Malicious mass switching | Compromised platform or vendor cloud | Coordinated load step; household backup loss | Major | Low (prototype) / Medium (deployed) | THREAT MODEL TM-01..06; local limits; rate limits; e-stop | Medium |
| HZ-10 | Medical / critical loads on the backed circuit | Household with a critical dependency | Harm | Catastrophic | Low | Onboarding question; "critical-load" flag → permanently exempt (SI-01 consent scope) | Low |
| HZ-11 | Warranty voidance | OEM terms forbid cycling or third-party devices | Financial harm to the household | Moderate | Unknown | Review OEM warranty terms (Q-05) before any field trial | Unknown |
| HZ-12 | Misleading users about safety | Over-claiming in UI/communications | Unsafe reliance | Major | Medium | Honest labels (NFR-HON-01); review of message scripts | Low |

## 9. Where qualified expertise is mandatory

| Activity | Required |
|---|---|
| Any change to fixed wiring, distribution boards, inverter input/output wiring, or hardwired inverters/pumps | Licensed electrician (state licensing); compliance with the CEA (Measures relating to Safety and Electric Supply) Regulations and applicable IS codes. *Exact applicable clauses to be confirmed by a qualified engineer (Q-07)* |
| Any connection to battery terminals | Qualified installer; fusing; insulation |
| Selecting certified devices (BIS marks, current ratings) | Electrical engineer review |
| Bench test S-1 | Supervision by a qualified person; ventilated space; plug-in devices only |
| Firmware-level control (EP-4) | OEM engineering, certification, security assessment |
| Programme participation (F4) | DISCOM agreement; aggregator registration under DISCOM guidelines (RERC Reg. 3.4.1(f)) |

## 10. First experiments

**S-1 Bench characterisation (the single most important experiment).** One plug-connected home inverter (e.g. 850–1100 VA) with a 150 Ah tubular battery and a representative backed load (lights, fan, TV; ≈ 100–300 W). Use **only certified plug-in instruments**: an energy-monitoring smart plug on the inverter input, plus a plug-in energy meter on the inverter output socket if the unit has one. A qualified person may add a DC clamp meter. Procedure: baseline at float for 1 h; open the input for 60–120 min; reconnect; log until float. **Outputs:** (1) input power while charging and floating; (2) transfer behaviour; (3) output energy delivered vs time; (4) recharge power profile and duration (rebound); (5) RTE (AC in vs AC out); (6) battery-voltage trajectory, to calibrate SOC estimation (if a qualified person can read it). Repeat at two loads. **Decides:** EP-2 viability, EA-02/05/06/08/09/16/17, and whether the economic case survives. **Without S-1, every per-home number in the prototype stays an ASSUMPTION** and must be labelled so.

**S-2 Household survey (15–30 homes, run in parallel).** Inverter make/model/VA, battery Ah/age/type, **input plug vs hardwired**, which circuits are backed, evening backed loads, outage frequency and timing, Wi-Fi/phone access, language, willingness and the minimum acceptable backup hours. Requires an informed-consent script and pseudonymised records. No addresses or phone numbers are stored in the repo (DP-08).
