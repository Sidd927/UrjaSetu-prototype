# 00 · Product decision record (ADR-W1): Reliability Investigation Workbench

_Decided 2026-12-24 on `research/phase5-track-p-validation`, after `bf4056f`. This record chooses what the prototype is
from here on. It changes no registered protocol, frozen engine or published result._

**Status:** accepted. **Primary:** option E. **Fallback:** option A. **Evidence classes used below:** SYNTHETIC,
ASSUMED, PROPOSED, UNVERIFIED. No real-data result exists for this product (Track P is NOT_OBTAINED, `../phase5/13`).

## 1. The evidence the decision has to respect

| Finding | Where | Class |
|---|---|---|
| Coordinated household inverter charging failed the registered backup-readiness criterion; early advisory benefit relied on a hypothetical quota-style shedding rule | `docs/phase2*`, Phase 2 v2 records | SYNTHETIC |
| Household advice and operator support failed gate-v3; fixed-roster interruptions did not improve | `docs/phase3/` | SYNTHETIC |
| Transformer ranking: event history H Precision@12 0.967, UrjaSetu U 0.915, U − H −0.051 [−0.072, −0.033]; gap-specific ranking showed no incremental value | `docs/phase4/06` | SYNTHETIC |
| Voltage + history inspection list on 60 held-out worlds: S-1 +0.048 [0.037, 0.059] vs the +0.05 minimum, INCONCLUSIVE; S-3a gap input +0.0003 [−0.006, +0.007], FAIL; S-5 FAIL as registered (matches the declared no-label null, not evidence of leakage) | `docs/phase5/results/di_holdout_summary.json` | SYNTHETIC |
| About 66–72 % of proposed inspections found nothing the next week; 77–94 h "lead times" came from the weekly cadence, random included | `docs/phase5/09`, `11` | SYNTHETIC |
| Real consumer-premise voltage (ESMI v2.0) not obtained; the registered decision for the current state is `NOT_SHOWN_S2_PASS__NOT_OBTAINED` → product `EVENT_HISTORY_WORKBENCH` | `docs/phase5/13`, `results/p5_17_decision_table.json` | — |

Two conclusions follow. First, nothing UrjaSetu has built has shown that it predicts better than event history.
Second, every honest result so far came from discipline that a spreadsheet does not enforce: point-in-time inputs,
the difference between missing and zero, abstention, and comparison against the simple method at the same budget.

## 2. Options scored

Scale 1 (weak) to 5 (strong). "Field validation" scores 5 when little field work is needed before the claim can be made.

| Criterion | A. Event-history + data-quality workbench | B. Consumer-premise voltage intelligence | C. Predictive DT/feeder reliability | D. Renewable-gap local intelligence | **E. Evidence + reliability-investigation workbench** |
|---|---|---|---|---|---|
| Challenge 03 fit | 2 | 2 | 3 | 5 | 3 |
| Evidence available | 4 | 1 | 1 | 1 | 3 |
| Problem importance | 4 | 3 | 5 | 4 | 4 |
| User and operational decision | 3 | 2 | 4 | 2 | 4 |
| Incremental value over current practice | 2 | 1 | 1 | 1 | 2 |
| Data feasibility | 4 | 2 | 1 | 1 | 4 |
| Safety and privacy | 5 | 4 | 4 | 4 | 5 |
| Affordability and payer | 4 | 3 | 3 | 3 | 4 |
| Implementation maturity | 4 | 3 | 3 | 2 | 4 |
| Time to demo | 5 | 3 | 2 | 2 | 4 |
| Field validation required | 3 | 2 | 1 | 1 | 3 |
| Judge defensibility | 4 | 2 | 1 | 1 | 5 |
| **Total of 60** | **44** | **28** | **29** | **27** | **45** |

The scores are judgements, not measurements. A and E are close because E is A plus the evidence handling; the choice
between them rests on §3, not on one point.

## 3. Each option: for, against, falsification, smallest demonstrator, deadline

**A. Event-history and data-quality workbench.**
- For: event history won or tied every comparison (Phase 4, Track S). It needs only data a utility already keeps.
- Against: on its own it reorganises an existing register. Utilities' outage-management and meter-data tools already
  list interruptions, so the gap over "a spreadsheet" is process discipline, not new information.
- Assumes: an interruption register or consumer-premise supply record exists for the area.
- Falsified if: engineers using it make no different or faster decisions than with their register (usability study).
- Smallest demonstrator: a ranked list by interruption count with quality flags. Deadline: feasible.

**B. Consumer-premise voltage intelligence.**
- For: ESMI is real, public and minute-stamped (`../phase5/03`). Low voltage and brief interruptions are visible
  there and not in most registers.
- Against: S-1 INCONCLUSIVE on synthetic known truth, no real Track P result, and ESMI is not obtained.
  Consumer-premise voltage is not certified asset telemetry.
- Falsified if: Track P P-1 FAIL (`../phase5/05` A14).
- Smallest demonstrator: the frozen Track P run. It is blocked on the owner's download, so the deadline is at risk.

**C. Predictive DT/feeder reliability intelligence.**
- For: this is the decision utilities care most about.
- Against: there is no public DT or feeder data; Phase 4 U lost to H; consumer series cannot be mapped to DTs
  without the utility's asset data (`../phase5/03` §6). Building it now would mean inventing labels.
- Falsified: already, on synthetic data. Deadline: infeasible honestly.

**D. Renewable-gap-specific local intelligence.**
- For: the closest literal fit to Challenge 03.
- Against: S-3a FAIL and the Phase 4 gap test INCONCLUSIVE. No local renewable or load data from the same period
  and place as any consumer series. Mixing 2014–2018 premises with 2026 system statistics would be invalid.
- Falsified: P-3 / S-3 already test it; the synthetic result shows no gap-specific value.
- Deadline: infeasible without new contemporaneous data.

**E. Evidence and reliability-investigation workbench (chosen).**
- For: it keeps what A does and adds five things a spreadsheet does not enforce:
  - classification that knows about ambiguity (missing ≠ zero; an interruption that touches a data gap is
    "ambiguous", not "short");
  - quality flags that stop a location from being prioritised;
  - explicit abstention with a reason;
  - the event-history baseline shown beside every alternative at the same budget;
  - a reproducible export with source, time and code hashes.
  It uses voltage only as context until Track P says otherwise.
- Against: none of these features has been shown to change a real engineer's decision. Its renewable link is
  indirect (§4).
- Assumes: an engineer must choose which premises or areas to look into with limited field capacity; that choice is
  harder when the data have gaps; and seeing why an item is listed, and when the tool abstains, is worth something.
  All three are ASSUMED, not interviewed.
- Falsified if, in the pilot (`04`): engineers find the reason codes and abstentions no more useful than their
  register; or the quality flags are wrong on real ESMI files; or the event-history ordering it shows is beaten by
  their own judgement more often than not.
- Smallest demonstrator: the `/workbench` route on a seeded synthetic fixture in the ESMI file layout, parsed by
  the same reader layout the real data will use. Deadline: feasible.

## 4. Challenge 03 fit: stated plainly

Challenge 03 asks for reliable electricity as intermittent renewables grow, neighbourhood by neighbourhood.

- **Directly addressed:** nothing about renewable variability itself. The workbench does not forecast solar, balance
  supply or control any device.
- **Indirectly supported:**
  - consumer-premise reliability evidence at neighbourhood scale, split into the evening window (18:00–22:00 IST,
    when solar output has fallen and demand is high; window ASSUMED, from `../phase5/05` A2);
  - quality and abstention rules that any later intermittency intervention would need for measurement and
    verification.
- **Unproven:** that any interruption seen is caused by renewable intermittency. A time-of-day coincidence is not a
  cause, and the fixture is SYNTHETIC.
- **Selection risk: material.** A judge can fairly call this generic outage analytics. We do not rename it as an
  intermittency solution.
- **Smallest feasible correction:** run the already-registered gap-specific test (P-3) on ESMI against IEX
  market-clearing data **from the same 2014–2018 period**, once the owner supplies ESMI. Report it as descriptive
  unless P-3 passes. No new method is added for this.

## 5. Decision

- **Primary proposition (E):** _An evidence-first reliability investigation workbench._ It helps a distribution
  reliability engineer decide which consumer-premise supply problems to look into this week. It orders the queue
  by event history, the method the evidence supports, and shows voltage and data quality as reasons and context. It
  abstains, with a reason, when the evidence is not good enough.
- **Fallback (A):** if no voltage series is lawfully available, the same workbench runs on interruption records
  alone. Voltage reason codes disappear; quality, ambiguity, abstention, baseline and export remain.
- **Not pursued now:** B as a predictive claim (pending Track P), C (no DT data), D (no contemporaneous local data),
  household batteries and inverter automation (Phases 2–3).
- **What would change this record:**
  - a Track P RUN_COMPLETE with P-1 PASS moves the product code to VOLTAGE_SHADOW_TRIAL (`../phase5/13` §6),
    and the voltage-informed ordering may then be offered as a shadow ranking beside event history;
  - a pilot falsifier in §3E would send the product back to A, or stop it.

## 6. Product brief

1. **Primary user:** a distribution reliability or O&M engineer at a DISCOM subdivision or circle. No such user has
   been interviewed: the user is ASSUMED.
2. **Recurring pain (ASSUMED):** many complaints and records, limited field crews, and data that is patchy. A
   blank reading is easy to mistake for an outage, and a gap is easy to mistake for good supply.
3. **Decision supported:** which monitored premises to investigate first this week, and which ones to set aside
   until the data is fixed.
4. **Inputs genuinely available today:**
   - the synthetic fixture (SYNTHETIC);
   - the ESMI layout, which is public, though the data itself is not yet obtained (UNVERIFIED for this repository).
   - The fixture has no utility register, no asset map and no load data.
5. **Software processing:**
   - minute classes (no supply < 131 V; low 131 V to below 205 V; implausible > 400 V; ESMI FAQ thresholds as registered in
     `../phase5/05` A3);
   - episode classification: sustained ≥ 16 min, brief 2–15 min, 1-minute dropouts as quality only, and ambiguous
     when touching a gap;
   - quality flags, the event-history order, reason codes, abstention and a hashed export.
6. **Output:** a PROPOSED investigation queue. Each item has its reasons, what is known and unknown, the evidence
   needed, and a safe next step. Abstentions are listed separately.
7. **Value over the current baseline (UNVERIFIED):**
   - the same ordering an event register would give;
   - plus enforced handling of gaps, conflicts and offline monitors, which stops bad data from ranking;
   - plus a reproducible record of why.
   - Whether this saves engineer time or changes decisions is not measured.
8. **Limitations:**
   - consumer premises are not transformers or feeders, and no mapping is invented;
   - no cause or planned/unplanned flag is available;
   - the fixture is synthetic;
   - there is no predictive claim.
9. **Approvals and data needed to adopt:**
   - a DISCOM's written data-sharing approval;
   - an interruption register or meter-data export;
   - optionally a consumer-to-DT mapping;
   - a privacy review;
   - an authenticated deployment.
10. **Smallest realistic pilot:** one subdivision, 8–12 weeks, read-only, in shadow mode beside the existing
    process (`04`).
11. **Measure of usefulness:**
    - the share of queued items an engineer judges worth investigating;
    - time to triage;
    - quality flags confirmed on inspection;
    - abstentions the engineer agrees with.
    - It is measured against the engineer's own register-based list.
12. **No-go:**
    - no written data approval;
    - any request to switch, control or message consumers;
    - a requirement to present consumer voltage as asset telemetry;
    - engineers find no decision difference after the shadow period.

**One sentence:** UrjaSetu is a reliability investigation workbench that shows a distribution engineer which
consumer-premise supply problems to look into first, why, and when the data is too poor to decide.

**One paragraph:** UrjaSetu reads minute-wise supply-voltage records from monitored consumer premises (the public
Prayas ESMI layout) and turns them into interruption and low-voltage episodes. It keeps missing data apart from
outages and flags episodes that touch a data gap as ambiguous. It orders a weekly investigation queue by event
history, because no tested model has beaten it, and gives each item its reasons, its unknowns and a safe next step.
Where coverage is poor, a monitor is offline or the readings are stuck, it abstains instead of ranking. Every view
carries an evidence class, and every export carries source, time and code hashes. Today it runs on a labelled
synthetic fixture; the real-data step waits for the owner's ESMI download.

**30-second explanation:** "Engineers have more supply complaints than crews. Consumer-premise voltage records can
help, but they are full of gaps, stuck sensors and offline monitors, and a blank is not an outage. UrjaSetu
classifies each interruption carefully and marks the ambiguous ones. It lists premises in the order their own event
history suggests, because our models never beat that. It explains every item and refuses to rank when the data is
too poor. What you see is synthetic demo data; real public data is the next step."
