# 01 — Product viability and Challenge 03 alignment (Gates 1 and 2)

_Written on 2026-12-23, before any Phase 4 engine code or development run. Everything here is a design decision or a
hypothesis. Nothing in this file is a result. Every load, trip and outage number in Phase 4 is SIMULATED._

## 1. Verdict of Gates 1 and 2, before any experiment

- **The product is defined narrowly enough to be tested:**
  - one user;
  - one recurring decision;
  - one renewable-gap mechanism;
  - five actions with physical effects;
  - one reliability outcome.
- **The product is a Challenge 03 product only if three things hold:**
  - the gap-conditioned ranking selects different transformers from an all-hours ranking;
  - those selections produce a larger reliability gain *inside* the gap windows;
  - the gain comes from low-cost local actions, not from capital augmentation.
- **Otherwise it is generic transformer maintenance.** In that case Phase 4 will say so (`02_PROTOCOL_V1.md` A9).

## 2. Primary user and the decision (Gate 1)

### 2.1 User

The **engineer in charge of an urban O&M subdivision**. This is the office that owns the distribution transformers
(DTs), the LT network and the line crews. A subdivision typically has a few hundred DTs. The exact MSEDCL title and
span of control are to be confirmed by a utility engineer (`12_OWNER_ACTIONS.md`). Phase 4 does not claim it.

Secondary readers (not designed for):
- the division planning engineer, who receives augmentation proposals;
- the DT-metering / MDM team, who supplies the data.

### 2.2 The decision

> **Once every 30 days, choose which K = 12 DTs get a targeted peak-hour measurement visit, ahead of the next
> month's renewable-gap evenings. Then decide which corrective action follows each visit, within a fixed corrective
> budget.**

- **Why a measurement visit.**
  - The 2016 maintenance circular already asks for quarterly peak-hour load measurement of each LT feeder, followed by
    balancing, diversion or augmentation (`00` §4).
  - A visit with a clamp meter is the only way to see the current on each outgoing circuit and phase. A DT meter
    measures the whole DT, phase by phase, but not each outgoing circuit, and the MCCBs protect each circuit (§4.2).
- **Why 12 visits.**
  - Routine quarterly visits for 120 DTs come to about 40 a month.
  - Phase 4 assumes the subdivision can add 12 targeted visits a month (10% of its DTs) without new staff. This is an
    assumption, not a sourced crew capacity. It is varied (6 and 24) in sensitivity runs.
- **Why 30 days.** It is the planning rhythm of a monthly crew schedule. It is also the window for which the system
  context is calibrated (MSLDC September 2026 statistics).

### 2.3 What the engineer has today, and what is missing

| Data | Available today (assumed for the model) | What is missing or late |
|---|---|---|
| Quarterly peak-hour readings per LT circuit (circular) | One reading per DT per quarter, at one moment, possibly months old | Everything between readings. The record may be on paper or in ERP |
| DT meter, 15-minute per-phase current (RDSS) | On a share of DTs only. 18.5 lakh DT meters were installed nationally by 30 June 2026, of 52.53 lakh sanctioned (research branch, secondary) | Each outgoing circuit's current. Gaps in communication. A reporting lag. Coverage in Maharashtra is unknown |
| Billed energy per DT (consumer indexing) | Monthly | Theft and unbilled use. Net metering hides evening load in rooftop-PV areas |
| Complaint and fuse-call records | Kept by the call centre and the section office | Not every local trip is recorded. The circuit may not be recorded |
| Load-shedding (roster) log | Kept by the DISCOM | Its link to the next hour's local trips is not analysed today (assumed) |
| System gap forecast (SLDC / DISCOM) | Day-ahead | Not used in DT-level maintenance planning (assumed) |

### 2.4 Resource constraint, frequency and success measure

- **Crew constraint:** K = 12 targeted visits per 30 days.
- **Money constraint:** a corrective budget B per cycle for labour-only rebalancing and LT transfer works (₹3 lakh
  central assumption, varied).
  - Augmentation is capital work. It is proposed, not executed, inside a cycle (§4.4).
- **Frequency:** monthly.
- **Success:** fewer customer-interruption hours caused by DT-side protection operating, inside renewable-gap windows
  and the restoration periods after rostered shedding. Compared under the same budget with the methods the engineer
  could use today (`02` A3).

## 3. The renewable-gap mechanism, at three distinct levels

### 3.1 System level (calibrated synthetic context, reused read-only)

The frozen v1 context generator with the v2 parameters (`flex/context.py`, `flex2/config.py`) is calibrated to eleven
MSLDC September 2026 statistics. On five scratch seeds (1–5; system context only, no DT or ranking code), its 30-day
profile is:

| Hour band | Share of blocks in deficit (gap window) | Share of blocks under SLDC curtailment |
|---|---|---|
| 04:00–06:59 | 21–69% | 9–36% |
| 07:00–16:59 | 0% (solar hours) | 0% |
| 18:00–19:59 | 66–71% | 29–48% |
| 20:00–22:59 | 14–33% | 6–16% |
| 23:00–03:59 | 5–20% | 0–9% |

Curtailment events: 22–50 per 30 days, mean duration 1.7 h (10th–90th percentile 1–3 h), shedding a mean 21% of the
curtailment pool. These are SIMULATED statistics of a calibrated generator. They are not a chronological
reconstruction of any real month.

### 3.2 Distribution level: how a system gap reaches one DT

1. **Coincidence.** The evening gap (18:00–21:00) overlaps the residential DT peak (expected 19:00–23:00, research
   branch). A DT that is close to its limits is most stressed exactly when the system is short. This is a
   coincidence in time, not causation. A statewide deficit does not, by itself, overload any DT.
2. **Restoration surge (the causal channel).**
   - When SLDC directs curtailment, the DISCOM sheds feeders by a roster.
   - When a shed feeder is restored, the load returns with a cold-load-pickup surge: fridges and coolers restart
     together, and home inverter batteries recharge at once.
   - That surge on top of the evening peak can operate an outgoing-circuit MCCB, or, rarely, an incoming fuse. The
     result is a local interruption that outlasts the roster, and possibly a repeat trip after the crew resets it
     (Phase 3 `03`).
   - **The size of the surge is an assumption.** No Indian measurement was found (`00` §6). Phase 4 therefore
     reports every result also with no surge at all, which leaves only the coincidence channel.
3. **What does not happen.** Reducing household demand does not change the roster (Phase 3). The roster is
   exogenous and identical in every arm of every experiment.
4. **PV masking.** Net metering lowers billed energy in rooftop-PV areas while the evening peak, after sunset, is
   unchanged. A billing-based ranking will under-rank those DTs.

### 3.3 Customer level

- Customers are counted per outgoing circuit and phase, so a single-pole MCCB trip interrupts only that circuit's
  customers on that phase.
- Customer counts per DT are synthetic. There is no critical-load register in Phase 4, so no claim about
  hospitals, water works or medical users is made.

## 4. Product boundary (unchanged by any result)

- **What UrjaSetu does:**
  - computes predictions, a watch-list and recommended actions;
  - simulates what those actions would change in a synthetic network.
- **What it does not do:**
  - operate breakers, switchgear, transformers or feeder topology;
  - issue work orders or field commands. Every card says "not integrated / not issued".
- **Who decides:** the engineer.
- **Claims:**
  - No MSEDCL integration, endorsement, data access or field validation is claimed.
  - Asset IDs are synthetic (`SYN-F3-DT07` style) and cannot be mistaken for MSEDCL codes.

## 5. Challenge 03 fit, versus generic asset maintenance

| Challenge 03 asks for | Phase 4 answer | What would break the fit |
|---|---|---|
| Reliability during intermittency windows, against a defined baseline | The outcome counts interruption hours only inside gap windows and post-restoration periods. Six transparent comparators are run under the same budget (`02` A3–A4) | If the gap-window gain equals the all-hours gain, the gap label is decoration |
| Local, manageable, low-cost; no major grid reinforcement | Rebalancing and LT transfers come first. Augmentation is a secondary planning output with no benefit counted inside the cycle | If most of the benefit needs augmentation, it conflicts with the challenge (§15.3 of the mission) |
| Support DISCOMs with data and forecasts | A DT watch-list conditioned on the gap forecast and on roster restoration | If the ranking ignores the system context, it is generic maintenance |
| Affordable unit economics | The platform must beat simply spending its cost on extra crew visits with today's method (`02` A5, G-E1) | If extra visits buy more reliability than the platform, it is not affordable |
| Lower-income communities | Results by area type. Billing-based targeting under-ranks dense low-income DTs, where unbilled use is high (assumption) | If UrjaSetu neglects low-income DTs (G-F) |

The official page lists, among its illustrative areas, DISCOM-facing analytics that predict feeder stress and
recommend local actions (`00` §3). That supports a utility-facing product. It does not, by itself, make a DT
ranking a reliability solution. That is what the outcome gate tests.

## 6. Intervention design (Gate 2)

### 6.1 The five actions

Costs marked **(A)** are assumptions with no public source; they are varied in sensitivity runs. Cost Data items are
MSEDCL Cost Data 2024-25, Activity Rates. Phase 4 uses the tender cost as central and the DPR amount as a
sensitivity.

| Action | Prerequisites | Role | Time to effect | Cost | Electrical change in the model | Expected outcome | Fails or harms when |
|---|---|---|---|---|---|---|---|
| **Inspect / measure** (peak-hour clamp-meter reading of every circuit and phase, with the connection map) | A crew visit slot (one of K) | Lineman crew, section engineer | Same day | ₹2,500 per visit **(A)** | **None.** Information only | Reveals the circuit and phase split, which no DT meter shows. It enables the corrective actions below | It finds nothing actionable (a false alert), or the DT is stressed but nothing in-cycle can help |
| **Rebalance phases and circuits** (shift single-phase service connections between phases and outgoing circuits) | Inspection shows a circuit-phase near its MCCB setting while the DT as a whole has headroom | Section engineer approves, crew executes | 3–7 days after the visit **(A)** | ₹8,000 per DT **(A)**; no Cost Data item exists | Circuit-phase shares move 70% of the way to equal **(A)** (connections are discrete). Total DT load unchanged. A 1 h planned interruption, on a weekday at 11:00, for the customers on that DT | Fewer MCCB operations. **No relief** if the DT itself is overloaded | The imbalance was not the cause. The planned outage is counted as harm |
| **LT load transfer** to a neighbouring DT (close a normally-open LT tie, or build a short LT extension) | Topology: a named neighbour with an LT tie, or a buildable link of 0.1–0.4 km. **The receiver's headroom is checked** with the engineer's own data | Subdivision engineer approves, crew executes | Existing tie: 2–5 days **(A)**. New link: 14–28 days **(A)** | Tie: ₹5,000 **(A)**. Link: Cost Data item 1401 (LT line, 3-phase 4-wire, AAAC 55 sqmm), ₹3.332 lakh/km tender (₹4.691 lakh/km DPR) × length, plus ₹10,000 **(A)** | From completion, a share of the donor's load and customers moves to the receiver, which then carries it on its own circuits | The donor's overload falls | **Rejected if the receiver would exceed 85% of its rating or 85% of its MCCB setting** on the engineer's estimate. If that estimate is wrong, the transfer can overload the receiver. This is counted as harm, never hidden |
| **Augment** (63→100 kVA, 100→200 kVA; a new 100 kVA DT centre beside a 200 kVA DT) | The DT is overloaded as a whole and no transfer is feasible | Proposed by the subdivision; approved and funded by the division and circle (capital) | 60–180 days **(A)** | Items 1301 ₹2.345 lakh; 1302 ₹4.196 lakh; 1203 ₹3.445 lakh (tender) | Capacity and the LT box change **only at commissioning**. A 6 h planned outage at commissioning | Long-term relief. **Inside a 30-day cycle it never completes**, so no in-cycle benefit is counted | Lead time. Capital competes with every other scheme. It is not local flexibility (§5) |
| **Watch / no action** | Evidence or expected benefit is insufficient, or the budget is spent | Engineer | — | ₹0 | None | Honest abstention. The DT stays on the watch-list | A real risk is missed. This is counted as a missed-critical DT |

### 6.2 The field rule (identical for every ranking method)

All methods select K DTs. After each visit, the same rule runs on the *measured* data, in the method's priority order:

1. **Rebalance** if a measured circuit-phase is at ≥ 90% of its MCCB setting, and an even split of the measured
   per-phase totals would bring every circuit-phase to ≤ 85%.
2. **Otherwise transfer** if the DT is at ≥ 95% of its rating, or a circuit-phase is still at ≥ 90% when the DT is
   balanced, and a neighbour passes the headroom check. The transfer moves just enough load to bring the donor to 80%
   of its rating, limited by the receiver's headroom.
3. **Otherwise propose augmentation** if the DT is at ≥ 95% of its rating.
4. **Otherwise watch.**
5. **Budget.** Corrective works are executed in priority order while the cycle's budget B lasts. A work order that
   does not fit is **deferred**: no effect, reported as "cost exceeds budget".

The thresholds (90%, 85%, 95%, 80%) are design choices. They are registered in Part A, may be revised only on
development seeds, and are frozen in Part B (`02` A8).

### 6.3 No false benefits (enforced in code and tests)

- A ranking is never counted as a trip avoided. Only the electrical simulation counts interruptions.
- An inspection changes no load.
- A proposed augmentation adds no capacity until it is commissioned (never inside a 30-day cycle).
- A transfer is executed only if it passes the check. Its effect starts at completion, and the receiver's outcome is
  counted.
- Deferred work has no effect.
- Planned outages for works count as interruption hours (harm).

## 7. Why this direction, and what would make Phase 4 abandon it

- **Why.** Phase 3 showed that household advice cannot change the roster, and that the trips it saw were a capacity
  and protection problem at specific DTs. A utility-facing tool works where the utility can act.
- **Abandon or narrow the claim if any of these happens** (registered in `02` A9):
  1. A transparent rule matches UrjaSetu's ranking under the same budget. Then the product is that rule, not
     UrjaSetu.
  2. Visits chosen by UrjaSetu do not reduce gap-window interruption hours more than those chosen by the baselines.
     Then it is an inspection-prioritisation aid, not a reliability solution.
  3. The benefit disappears without the restoration-surge assumption. Then the renewable-gap link rests on an
     unmeasured assumption, and the claim must be conditional.
  4. Buying extra crew visits with the platform's cost does as well as the platform.
  5. The benefit relies on augmentation.
