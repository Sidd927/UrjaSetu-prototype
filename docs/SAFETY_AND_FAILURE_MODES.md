# Safety Policy and Failure Modes

> **Boundary.** Everything here is a **software policy enforced inside a simulation**. It is not certified electrical protection, and it has not been validated on hardware. The prototype never commands a real device. Any physical experiment (for example the S-1 bench test in [PHYSICAL_FEASIBILITY_AND_SAFETY §10](planning/PHYSICAL_FEASIBILITY_AND_SAFETY.md)) is a separately approved activity that needs certified plug-in equipment and qualified supervision.

_Updated for `release/hackathon-submission` (2026-11-03): this document now covers both engines. Sections 1–5 describe the
scenario lab (`urjasetu.lab`, module paths relative to `src/urjasetu/lab/`); section 6 covers the real-data pipeline._

## 1. Defence in depth in the scenario lab (as implemented)
| Layer | Code | What it does |
|---|---|---|
| Config ceilings | `config.SafetyPolicy` | Rejects `max_dod_lead_acid > 0.5`, `min_soc_floor < 0.2`, `max_events_per_day ≠ 1` (TM-15) |
| Hard eligibility | `eligibility.assess`, `max_feasible_blocks` | Every rule is evaluated and every failure recorded with observed value and threshold. Failures are excluded regardless of contribution |
| Independent gate | `safety.validate_plan` | Re-derives the rules with separate code (does not import eligibility or dispatch). Vetoes are dropped and recorded |
| Pre-start re-validation | `engine._prestart_cancel` | At the slot start, cancels a home if its DT had an outage since the decision, or its telemetry shows the battery is not full or would breach reserve |
| Device-local termination | engine (EP-3/EP-4) | Battery-side telemetry ends the event at the planned reserve without the cloud |
| Local timer | engine (EP-2/EP-3) | The interruption ends at the planned end even with no communications |
| Outage supersedes | engine | An outage ends the event; the battery returns to backup duty; no penalty |
| Emergency stop | engine + audit | Ends active events, blocks every later slot (no command, not counted as called), audit entry |
| Rebound guard | `dispatch.choose_window` | On shortfall days the event ends with the shortfall window |

## 2. Policy parameters (candidate defaults, ASSUMPTIONS pending S-1 and OEM data)
| Rule | Default | Note |
|---|---|---|
| Max event depth of discharge | 30% (lead-acid), 50% (LFP) | Of estimated capacity, from the lower-confidence SOC |
| Post-event SOC floor | 30% | Hard minimum 20% |
| Post-event backup for essential load | 2.0 h | Computed from estimated energy above cut-off, critical kW and inverter efficiency. **Not** a fixed SOC percentage |
| Events | 1/day, 3 per rolling 7 days, 60/year | |
| Max event length | 2 h; slots ≥ 30 min | |
| Telemetry age | ≤ 2 blocks | |
| SOC uncertainty | σ ≤ 0.20; decisions use mean − 1.645σ | |
| Battery health | ≥ 0.60; unknown → assumed 0.65 | **Open decision** (§4) |
| Recovery after outage | 16 blocks (4 h) | |
| Critical/medical load | always exempt | |

## 3. Failure modes exercised (automated tests, plus the dashboard "Faults" view)
| Failure | Expected behaviour | Verified by |
|---|---|---|
| No eligible households | Valid zero result; identical to baseline | `test_no_eligible_households_is_valid_zero_result`, API test |
| Communications loss after the decision | Commands not delivered; 0 kWh counted | `test_comms_outage_commands_not_delivered_and_not_counted` |
| Device or household fails to act | 0 kWh counted, never silently delivered | `test_failed_devices_never_counted_as_delivered` |
| Emergency stop mid-event | Active events end at the stop; no later starts; plans blocked for the rest of the season; audited | `test_emergency_stop_blocks_subsequent_dispatch` |
| Recovery after an emergency stop | Every input reconnects at once (no battery keeps serving load, no restoration hold continues); reconnected batteries recharge on mains; the stop **latches** for the rest of the run, and re-arming is a deliberate new run, never automatic. On the test feeder the coordinated run falls back exactly to the baseline's behaviour, so a stop cannot make things worse than not coordinating | `test_emergency_stop_recovery_is_defined` |
| Outage starting at the decision block | Pre-start cancellation; no reserve breach | `test_outage_during_decision_cancels_prestart` |
| Optimistic SOC telemetry (+15 points) | Device-local reserve limits hold; event-caused dark load < 1 kWh | `test_low_soc_bias_is_caught_by_telemetry_and_reserve` |
| Broken eligibility logic | Independent gate still vetoes unsafe homes | `test_mutation_gate_catches_a_broken_eligibility` |
| Random fleets and plans | No approved plan violates an independently written oracle | `test_property_gate_never_approves_unsafe`, `test_property_planner_output_always_safe` (hypothesis) |
| Unsafe configuration | Rejected at validation | `test_invalid_configs_rejected` |
| Tampered audit log or bundle | Detected at the exact entry; hash mismatch | `test_audit_chain_detects_tampering`, `test_exports_round_trip` |

## 4. Residual risks found by simulation (disclosed, not hidden)
1. **Degraded batteries without telemetry.** In the 10-seed benchmark of the default scenario, reserve breaches occurred at a mean of 0.2 per season. All were EP-1 homes whose true SOH (0.45, 0.59) was below the assumed 0.65. A 0.55 prior removes the breaches but excludes every home without battery telemetry and cuts the mean benefit by about 75% (`strict_safety` preset). **This is a policy decision for the owner/DISCOM, recorded as D-17.** The engineering conclusion is that battery-side telemetry (EP-3/EP-4) is what makes dispatch both safe and useful.
2. **Forgetful reconnection (EP-1).** Households that forget to switch back stay on battery; a small amount of backed load can go dark when the cut-off is reached (event-caused unserved energy is reported in every run).
3. **Participant backup depletion.** Even with all rules met, an outage soon after an event can find a participant's battery lower than in the baseline. This is measured as "participants with more critical interruption than baseline" and appears in the harm seeds.
4. **Restoration holds.** Holding EP-3 inputs after an outage spreads cold-load pickup but uses battery energy. It can contribute to small participant harm.
5. **Interrupting an inverter's input** (EP-2/EP-3) is an **experimental hypothesis**. Whether it is safe and benign for real inverters (transfer behaviour, plug current rating, warranty) is unverified.

## 5. Explicit non-deployability
- No real device control and no real messaging: commands and SMS/IVR are previews labelled MOCK.
- No grid export capability exists in the action schema.
- No certification, no field validation, no DISCOM agreement, no regulatory approval.


## 6. The real-data pipeline (`src/urjasetu/dispatch_engine.py`, `src/urjasetu/safety_gate.py`)
| Layer | Code | What it does |
|---|---|---|
| Eligibility and fairness | `dispatch_engine.evaluate_household`, `run_dispatch_round` | Excludes opted-out homes, homes on an outage (backup first), stale or low-confidence telemetry, homes above the outage-risk threshold, homes already called today, and homes whose safe offer is negligible. Fairness rotation orders the rest. No home is asked for more than its own usual load, so nothing is exported |
| Energy accounting | `dispatch_engine._dispatchable_kwh` | Load-side safe offer: `(reported SOC − 0.05 margin − reserve) × capacity`, capped by the DoD limit, then × inverter efficiency (0.85), because serving *x* kWh of load drains *x* / 0.85 from the battery |
| Fail closed | `dispatch_engine` | A NaN or negative target calls nobody; a NaN outage risk or unknown household load excludes the home |
| Independent gate | `safety_gate.gate_round` | Re-checks every selected home from first principles with its own daily ledger: consent, outage, telemetry age and confidence, outage risk, daily cap, own-load limit, reserve after losses on the lower-confidence SOC, DoD, and data consistency. A veto rewrites the decision as not selected, with zero energy and the rules it broke |
| Measurement | `pipeline.run_pipeline` → `safety` | Counts approved calls, vetoes, and calls ending below reserve on the simulated **true** charge (which the planner never sees) |

**Defect found and fixed in this release (P0-1).** Before the fix the offer ignored inverter losses and telemetry error:
12 of 67 calls on the synthetic demo ended below the 50% reserve on true charge (lowest 42.3%). After it: 0 of 77 (lowest
53.7%), with the same energy delivered. The reliability study uses the same dispatch functions, so its real-data figures
must be rerun before they are quoted. Since 28 Nov only a home that presses 1 discharges: on the synthetic demo the gate
approves 76 calls, 29 homes join, and none of them ends below the reserve.

**What the pipeline does not model.** Battery health (capacity is fixed) and event duration (rounds are hourly, one event
per home per day). The lab models both.

| Failure mode | Expected behaviour | Test |
|---|---|---|
| Any single unsafe property of a proposed call | Vetoed, with that rule named | `tests/test_safety_gate.py::test_each_rule_vetoes_on_its_own` (15 cases) |
| Engine eligibility broken (mutation) | The gate still blocks every unsafe call | `test_gate_blocks_everything_unsafe_when_engine_eligibility_is_broken` |
| Random fleets, random configurations, engine correct or broken | Every call that survives satisfies a separately written oracle; the gate only removes calls | `test_every_call_that_survives_the_gate_satisfies_the_oracle` (300 examples) |
| Reserve after inverter losses | The lower-confidence charge stays above reserve at every starting charge | `test_a_call_keeps_the_lower_confidence_charge_above_reserve_after_losses` |
| End to end | No call ends below reserve on true charge | `test_pipeline_run_ends_no_call_below_reserve_on_true_charge` |
