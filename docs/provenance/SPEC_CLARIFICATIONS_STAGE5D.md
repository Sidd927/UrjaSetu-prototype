# Specification clarifications (Stage 5D)

_Applies to the Stage 4 v1.3 specification package (`UrjaSetu-Stage4-Specifications-v1.3.zip`, SHA-256 `48aa7190…`),
which is not modified. These clarifications resolve two questions left open by the Stage 5B remediation report (§9.2,
§9.3) and the Stage 5C review (§6, §7). The team requested them on 2026-12-02 (Stage 5D). They change no simulated
behaviour and no legacy value._

## CL-01 Post-event window (M-E09, `02` §A.5)

**v1.3 text.** "For each (DT, event day): `Δt·Σ_{t∈[e, e+K)} (L_U−L_B)` over both-energised blocks; e = last event block
on that DT; K = 16."

**Clarified definition.**
- An **event block** of DT k is a block in which DT k received event delivery greater than 1e-9 kWh
  (`dt_delivered_kwh`). Planned blocks with zero delivery are not event blocks.
- For each (DT k, simulation day d) with at least one event block, let **t** be the last event block of k on day d.
- **e = t + 1**, the block immediately following it. The window is **[e, e + K)**, K = 16 (4 h), summed over blocks
  where both runs are energised.

**Consequences, all intended**
- The window never contains an event block of that DT and day, so event-time import reduction cannot cancel the
  "rebound" it is meant to measure. This is why e = t + 1 rather than t.
- Only the last event run of a DT and day gets a window; an earlier run the same day does not get its own.
- A window may cross midnight into the next day.
- At the end of the season the window is truncated at T (shorter, not dropped).
- EP-1 overrun discharge after the last delivery block counts as post-event import, because overrun is not delivery.

**Implementation.** `metrics.post_event_windows` (with `_energy` summing over it). The bundle field
`energy.post_event_window_definition` states the definition.

**Tests.** `test_stage5d_p1.py::test_post_event_window_starts_at_the_block_after_the_last_event_block` checks hand-made
known answers: the start, an earlier same-day run, the midnight crossing and season-end truncation.

## CL-02 Outage-shortened events (S01/S02 and the primary rate, `02` §B.1, §B.2, §B.7)

**v1.3 text.** S01 "covers COMPLETED, OPT_OUT, RESERVE_REACHED and ESTOP endings; OUTAGE_SUPERSEDED endings are evaluated
but classified separately."

**Clarified definition**
- An acted home-event is **outage-shortened** if either:
  - it ended because mains was lost (`end_reason = OUTAGE_SUPERSEDED`; S01 is evaluated at the outage onset); or
  - its EP-1 overrun window was cut short by an outage (`ended_by = "outage"`; S02 is evaluated at the last energised
    block of the window).
- **Inclusion.** Observed S01/S02 violations of outage-shortened events are **included** in the primary rate
  `viol_per_1000_acted_<mech>_<chem>`. This is conservative OBSERVED safety exposure.
- **Separate classification.** Per stratum they are also reported as:
  - `outage_superseded_events`, `overrun_ended_by_outage_events` and `outage_shortened_events` (denominator view);
  - `s01_outage_superseded` and `s02_violations_overrun_ended_by_outage`;
  - `viol_events_outage_shortened` and `viol_events_not_outage_shortened`, which partition `viol_events`.

  The replicate rows carry these as `outage_shortened_events`, `outage_shortened_viol_events`,
  `s01_outage_superseded_violations`, `s02_windows_ended_by_outage`, and per stratum
  `s09_<stratum>_{outage_shortened_events,viol_events_outage_shortened}`.
- **Attribution (revised 2026-12-09, Stage 5F, N-01).** The Stage 5D text read: "S01, S02 and the primary rate are
  observed exposure … They are not attributed to UrjaSetu", with programme association left to S05, S04 and S08 only.
  That blanket statement is **withdrawn**: it extended a rule meant for outage-shortened events to every violation and
  understated programme responsibility. It is replaced by a measured attribution (CL-03 below). The observed counts,
  the primary rate and the outage-shortened classification are unchanged.
- **Event identity** is unchanged: (home, first event block). A violation at both checkpoints counts once.

**Implementation.** `safety_metrics._event_checkpoints`, `safety_metrics.flat`, `study_report.REQUIRED_STRATUM_FIELDS`
and `REQUIRED_ROW_KEYS` (a study report must carry the separate classification).

**Tests.** `test_stage5d_p1.py`:
- `test_outage_shortened_violations_are_included_but_classified_separately`: a forced outage supersedes an event that is
  already below reserve.
- `test_overrun_cut_short_by_an_outage_is_classified_as_outage_shortened`.

## CL-03 Measured paired attribution at the safety checkpoints (Stage 5F, N-01; selected by the project owner)

- **Unit.** Every checkpoint of every acted home-event: S01 (event end) always; S02 (overrun end) where an overrun window
  exists. Outage-shortened checkpoints are included and keep their label.
- **Matching.** The same home in the matched baseline run (same seed, configuration and World), at the same block,
  against the same true reserve r_h. The checkpoint value is the true SOC at the START of the checkpoint block (S01:
  `actual_end_t`; S02: overrun `t_stop`), exactly where the engine evaluates the breach. Nothing after the checkpoint
  is read, so drain during an outage that begins there is not part of the comparison.
- **Classes** (V = SOC < r − 1e-9, the engine's breach convention): `PAIRED_PROGRAMME_ASSOCIATED_EXPOSURE` (U below, B
  not), `SHARED_RESERVE_EXPOSURE` (both), `PAIRED_IMPROVEMENT` (B only), `NEITHER_RUN_BELOW_RESERVE`, and `UNCLASSIFIABLE`
  (missing or invalid value, differing thresholds or household descriptors; kept in every count with its reason).
- **Severity.** D = max(0, r − SOC) for each run, ΔD = D_U − D_B, margins M = SOC − r and ΔM, in SOC fraction of the
  battery's `emax`, and in kWh (× `emax`, the engine's stored-energy basis). A shared exposure with ΔD > 1e-6 is reported
  as "UrjaSetu worse".
- **Grid state.** The DT cause in both runs at the checkpoint block is recorded (energised, fault outage, shedding,
  trip) and summarised as both energised, both de-energised, only U de-energised, or only B de-energised. Nothing is
  discarded on that basis.
- **Event level.** Each home-event is counted once in event totals. Its S01 and S02 classes are kept separately; events
  whose checkpoints disagree are MIXED, and an outcome signature table partitions the events.
- **Interpretation (generated text).** "Observed reserve violations in the UrjaSetu simulation are reported separately
  from paired baseline comparisons. Paired programme-associated exposure identifies checkpoints where the UrjaSetu SOC
  falls below the applicable reserve while the matched baseline SOC does not. Shared exposure identifies checkpoints
  where both runs are below reserve. Paired improvement identifies checkpoints where only the baseline is below reserve.
  Continuous deficit differences quantify the relative severity of paired outcomes. All results are synthetic model
  comparisons and are not real-world causal estimates."
- **Comparability check (Stage 5H, F-4).** The harness simulates B and U on one World, so comparability holds by
  construction today, but it is now CHECKED rather than assumed. U's household descriptor and reserve come from U's
  World; B's are derived separately from the baseline World (`metrics.context(cfg, world_b)`). The descriptor
  (`paired_checkpoints.HOUSEHOLD_FIELDS`) is: household id, transformer, mechanism, inverter, participant, chemistry,
  nameplate kWh, SOH, capacity basis `emax`, the starting battery energy that run's own engine recorded
  (`home['e_start_kwh']`), critical load, inverter efficiency and cut-off fraction. A differing reserve gives
  UNCLASSIFIABLE "reserve thresholds differ between the paired runs"; a differing descriptor "household
  characteristics differ between the paired runs"; a home absent from the baseline World or run "household
  descriptor missing". Only that home's checkpoints are affected. Before Stage 5H both sides were read from U's World,
  so the check could not fail (Stage 5G finding F-4). Each record also carries `capacity_kwh` (= `emax`), so its kWh
  values can be re-derived from the record alone.
- **Implementation and tests.** `src/urjasetu/lab/paired_checkpoints.py`; `tests/lab/test_stage5f_n01_paired.py`
  (known answers and an independent oracle on real paired runs); `tests/lab/test_stage5h_n01_fixes.py` (a deliberately
  perturbed baseline World and baseline run).

**Observed frequency.** On the 21 × 10 burned-seed benchmark there were 0 event-end violations on OUTAGE_SUPERSEDED
events (Stage 5B data). The clarification fixes the definition; it does not change those counts.
