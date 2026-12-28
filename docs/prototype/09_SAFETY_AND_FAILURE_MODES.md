# 09 — Safety, failure modes and fail-safe design

_Scope: the flex coordinator (`src/urjasetu/flex/`). Everything is SIMULATED: no household, inverter, transformer,
OEM cloud, SMS/IVR gateway or utility system is contacted. The "OEM adapter" is a function call inside the simulator._

## 1. Safety principles

1. **Software-only, manufacturer channel.** The only actuation path in the design is the inverter manufacturer's own
   cloud API, which the OEM already exposes to the household app (charge scheduling). No relay, smart plug, mains
   wiring, interruption of the inverter's input, or battery-side change is part of the design, and none should ever
   be attempted by participants or the team. Physical experiments need qualified electricians and the owner's
   explicit authorisation (out of scope).
2. **Backup first.** A home's battery is never deferred below the SOC needed for 3 hours of its own 90th-percentile
   night backed load with a 25% margin, computed on a deliberately low assumed state of health (0.65 vs a true mean
   of 0.80) and a lower-confidence SOC estimate.
3. **Fail-safe = normal charging.** Every failure (no consent, medical exemption, stale or missing telemetry,
   uncertain SOC, override, e-stop, programme comms loss, deferral limit) results in the inverter doing exactly what it
   would do with no programme. There is no failure mode in which the programme can *stop* a battery from charging
   when the rules are not all satisfied.
4. **Independent gate.** The planner's proposals pass a separately implemented `SafetyGate`; the gate's readiness
   function is a second implementation, and a test asserts the two agree. A faulty planner is caught (tested).
5. **Consent and dignity.** Only enrolled households; medical/critical dependency homes are never deferred; override
   any time; no personal data beyond what the OEM channel already holds; pseudonymous IDs in all outputs.

## 2. Gate rules

| Rule | Checks | On failure |
|---|---|---|
| G1_CONSENT | Home is enrolled | No command; normal charging |
| G2_MEDICAL_EXEMPT | Home not on the medical/critical list | No command |
| G3_PROGRAMME_ACTIVE | No e-stop; programme comms up; fleet SOC uncertainty ≤ 0.15 | No command to any home |
| G4_TELEMETRY_FRESH | Device online today and this block's reading fresh | No command |
| G5_HOUSEHOLD_OVERRIDE | No override today | No command |
| G6_READINESS | Lower-confidence SOC ≥ readiness SOC (stagger: ≥ 0.40) | No command |
| G7_MAX_DEFERRAL | Current deferral < 18 h | Deferral released |

The planner pre-filters on the same rules, so in normal operation the gate vetoes nothing (holdout: 0 vetoes in every
arm and scenario, `08`); its value is defence in depth, demonstrated by injected-fault tests.

## 3. Failure-mode and effects analysis (simulated mitigations)

| ID | Failure mode | Effect if unmitigated | Mitigation in the design | Evidence |
|---|---|---|---|---|
| FM-01 | Forecast says solar window, actual evening deficit arrives early | Deferred batteries meet an outage partly charged | Readiness floor; deferral only above it; gap-risk label margin | KT-5 metric; S4 cloudy scenario |
| FM-02 | Unforecast night fault after a deferral | Backup shortfall | Readiness floor sized on P90 night load; 18 h cap | S3 night-fault stress (`08` §5): measured non-zero residual risk |
| FM-03 | Reported SOC too high (telemetry bias) | Deferral below true readiness | Lower-confidence SOC (z = 1.645, σ = 0.06); fail safe above σ 0.15 | `test_failsafe_reverts_to_normal_charging[soc_sigma]`; `min_true_soc_minus_target_at_deferral` reported |
| FM-04 | Telemetry stale / device offline | Command on wrong state | G4 → normal charging | fail-safe tests (stale, comms) |
| FM-05 | OEM cloud or programme comms outage mid-evening | Deferrals stuck | Programme inactive → every home normal charging next block; inverter firmware default is normal charging | `test_comms_outage_window_reverts`; S6 |
| FM-06 | Operator error / runaway control | Mass deferral | E-stop reverts all from that block; deferral cap; headroom limit | `test_estop_mid_season_stops_new_control_from_that_block` |
| FM-07 | Synchronised restart after restoration (cold-load + charging surge) | DT overload trip, repeat outage | Stagger: random delay 1–6 blocks + 50% ramp | S5 weak-DT (`08` §4): trips cut (136.3 → 118.1 per seed) |
| FM-08 | Midday window charging overloads a weak DT | New midday peak | Window charging keeps DT ≤ 85% of rating, lowest SOC first | S5 midday blocks above rating fell by 4.1 (`08` §4) |
| FM-09 | Household overrides ignored | Loss of trust, harm | G5 always honoured | fail-safe test (override) |
| FM-10 | Medical home deferred | Life-safety risk | G2 + planner exclusion | fail-safe test (medical) |
| FM-11 | Rotation re-allocation: programme changes which DT is shed | Some homes worse off on some evenings | Reported as gross harm, never netted silently; fairness by segment reported | `08` §3 gross decomposition |
| FM-12 | Lead-acid kept at partial charge longer | Faster sulphation / wear | Reported as PSoC dwell; LFP-first enrolment and dwell cap are open design options | `08` §8 (adverse: ≈ 2× dwell) |
| FM-13 | Advisory messages ignored or resented | No benefit; fatigue | Compliance is an assumption with a 10% sensitivity; message cap per gap day | `08` §7 |
| FM-14 | Data misuse / privacy | Trust, legal | Pseudonymous IDs; no personal data in outputs; data minimisation; DPDP Act compliance is an open obligation for any pilot | `14` R-09 |
| FM-15 | Claim inflation (presenting simulation as field result) | Reputational, judging risk | `SIMULATION_LABEL` on every output; response pack wording checked against the claims list | `12`, `14` |

## 4. Residual risks the simulation cannot retire

- KT-5 backup shortfall is **not zero** even in the canonical scenario (7 of 40 holdout seeds; H2 failed) and much
  higher under night faults (50% of seeds) and on weak DTs (100%) (`08` §5). Automated deferral is gated until a
  redesigned readiness rule passes a fresh holdout and a supervised field pilot (`10` G-C).
- Real OEM API behaviour (latency, command acknowledgement, firmware defaults on loss of cloud) is assumed, not
  tested; the "normal charging on any failure" property must be verified with each OEM.
- The quota allocation assumption decides whether households near the coordinated homes benefit at all (S2 shows
  zero effect without it); the DISCOM's actual shedding practice must be confirmed.
