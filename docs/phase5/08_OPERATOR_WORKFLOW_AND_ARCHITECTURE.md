# 08 — Operator workflow and architecture (Phase 5)

- _The five views in §4 are technical diagrams in Mermaid, which GitHub renders in Markdown. All five were
  render-checked locally, offline, with `@mermaid-js/mermaid-cli` 12.0.0 (exit 0, no errors)._
- _Dashed boxes are **not integrated**: no utility, meter-data, SCADA or work-order system is connected. Everything
  inside the prototype runs on **SYNTHETIC** worlds. ESMI (**REAL PUBLIC DATA**) enters only through the owner's
  one Track P run._
- _The workflow in §2 is **PROPOSED**. No utility, engineer or mentor has seen or endorsed it._

## 1. How the work is done today (public sources)

_Desk research, 2026-12-23, by a research pass in this session that read public documents only. Nobody was
contacted. The figures are as the pass reported them and were not re-checked for this document. Percentages and
sums marked (pass) are the research pass's own arithmetic. UNVERIFIED means not confirmed in a primary source. None
of this implies endorsement by, or partnership with, any organisation named._

**Obligations and workload (Maharashtra):**

| # | Source | What it shows | Limits |
|---|---|---|---|
| 1 | MERC Supply Code and Standards of Performance Regulations 2021, MSEDCL's copy: https://www.mahadiscom.in/consumer/wp-content/uploads/2025/08/MERC-SOP-including-PQ-Reg-2021.pdf | A failed DT or switchgear must be restored within 18 h (urban) or 48 h (rural). Fuse-off calls have shorter limits. A 24×7 call centre gives each complaint a unique ID. SAIFI and SAIDI come from feeder monitoring and exclude scheduled, ≤5-minute and grid outages. Compensation becomes automatic where smart meters are installed | The duties are about restoration speed, not prediction |
| 2 | MSEDCL Standards of Performance return, January–March 2026: https://www.mahadiscom.in/wp-content/uploads/2026/07/March-2026-Quarter.pdf | 379,201 fuse-off calls, 21% resolved late (pass). 900 DT or switchgear failure complaints; 677 of the 876 resolved were late, 77% (pass). 18,611 voltage complaints. 1,682,444 faulty consumer meters pending | Says nothing about causes. Field figures are subject to correction |
| 3 | MSEDCL Annual Report 2020-21: https://www.mahadiscom.in/wp-content/uploads/2023/01/MSEDCL-ENGLISH-ANNUAL-REPORT-2020-21.pdf | DT failure rate 7.3% (from 7.5%). The consumer app can report a transformer failure. A DT-centre dashboard sorts DTs by connected load and arrears. The Bhiwandi franchise cut DT-centre failures from 34.41% (2006-07) to 0.89% (2020-21) | No later MSEDCL failure rate was found (UNVERIFIED). Loading is judged from connected load, not measured load |
| 4 | MSEDCL sector report, 1 December 2026: https://www.mahadiscom.in/wp-content/uploads/2026/12/Master_MSEDCL-Industry-Chapter_v22-Clean.pdf | About 1.0 million DTs. 431,807 DT meters awarded. 12.38 million smart meters installed by June 2026 (51% of target). DT-centre metering expected by 30 June 2027 | DT telemetry is not yet at scale |
| 5 | MSEDCL reliability indices, March 2025 (provisional): https://www.mahadiscom.in/wp-content/uploads/2026/02/Mar-25-RI-aw.pdf | Pune Zone SAIFI 1.44 and SAIDI 129.48 minutes; Pune Rural 2.99 and 210.27. Counted on feeders, excluding farm feeders | No DT-level or LT-level index (the pass's inference from the feeder-based table) |
| 6 | Nirantar Vij Yojana (Nagpur Today, October 2024): https://www.nagpurtoday.in/msedcl-chalks-out-nirantar-vij-yojana-earmarks-rs-1500-cr-outlay-over-next-3-years/10091524 | A ₹1,500 crore plan over three years, focused on DTs: replace units 15 years or older or that fail repeatedly, and target places with frequent tripping | A news report. No published evaluation of the age-plus-history rule was found |
| 7 | National figures: CSRD FY2024-25 (https://www.saurenergy.com/solar-energy-news/six-discoms-secure-a-rating-sector-shows-upward-trend-csrd-report-fy25-11247679); CEA Standardisation Cell, 29 October 2025 (https://solarquarter.com/2025/11/18/cea-pushes-for-standardization-to-reduce-1-3-million-distribution-transformer-failures-nationwide/); Prayas, 27 October 2026 (https://energy.prayaspune.org/power-perspectives/dt-feeder-smart-metering); GIZ-Accenture 2023 (https://energyforum.in/fileadmin/india/media_elements/publications/20230413_DISCOM_REPORTS/GIZ-Accenture_IT-OT_Integration_for_Indian_DISCOMs.pdf) | Average DT failure rate 5.02% (CSRD), against about 10%, or about 1.3 million failures a year (CEA, as reported). 56% of DTs unmetered and 35% of sanctioned DT meters installed (Prayas). Few utilities have connected their outage, GIS and customer systems (GIZ-Accenture) | The national figures conflict, and the first two come through news sites. There is no trusted failure baseline |

**Existing products and practice:**

| # | Source | What it shows | Limits |
|---|---|---|---|
| 8 | Schneider Electric case study, Tata Power Mumbai (undated): https://download.se.com/files?p_Doc_Ref=998-20186520_GMA-US&p_enDocType=Customer+success+story | ADMS with smart ring-main units restores supply in under a minute | MV fault isolation, not DT or LT targeting |
| 9 | Schneider transformer monitoring, India page: https://www.se.com/in/en/work/services/transformers-monitoring-solutions/ | Probes on oil transformers track temperature, oil level, moisture and vibration; the service interprets dissolved-gas tests | Sensor-based, per instrumented unit. No fleet-wide DISCOM use was found |
| 10 | Tata Power-DDL: https://www.tatapower-ddl.com/corporate/smart-grid-index/Data-analytics and https://smartutilities.net.in/2025/02/05/new-applications-growing-role-of-mdms-in-energy-management/ | A DT health index from age, loading, smart-meter power quality and insulation tests. DT meters raise oil alarms. Last-gasp alerts reach the ADMS for outages over six minutes. Consumer meters are summed into virtual DT load curves | Self-reported. No lead time or independent evaluation |
| 11 | CESC interview, 2018: https://powerlineonline.in/2018/09/02/interview-debasish-banerjee/ | DT failure under 0.4% a year; automatic meter reading on all DTs | What drives the low rate is not stated |
| 12 | Last gasp and first breath (meter power-off and power-on messages) | Required by Indian smart-meter specifications | Seen only in search excerpts: UNVERIFIED. Detects an outage after it starts; gives no warning |

**Evidence on warning earlier than event history:**

| # | Source | What it shows | Limits |
|---|---|---|---|
| 13 | PG&E EPIC 3.20: https://www.pge.com/assets/pge/docs/about/corporate-responsibility-and-sustainability/PGE-EPIC-Project-3.20.pdf | A smart-meter voltage model. Of 270+ predictions reviewed, 64% were confirmed transformer anomalies. About 28% of failures showed a warning signal at short horizons. Meters mapped to the wrong transformer caused false positives | California. A minority of failures flagged |
| 14 | ComEd (T&D World, 2018): https://www.tdworld.com/grid-innovations/asset-management-service/article/20971387/predicting-distribution-transformer-failures | About 500,000 DTs and about 2,000 failures a year. AUC 0.84, just under 60% of failures caught six weeks ahead with few false alarms. Models trained on one season did poorly on another | A study, not operational use |
| 15 | EPRI and Hydro-Québec, 2018: https://restservice.epri.com/publicdownload/000000003002011236/0/Product | About 20% of transformers were linked to at least one wrong customer address | Canada |
| 16 | Prayas ESMI: https://energy.prayaspune.org/our-work/article-and-blog/esmi-in-maharashtra and https://energy.prayaspune.org/our-work/article-and-blog/quality-of-electricity-supply | Near-24-hour supply in Pune city. Megacity evening outages averaged about 3 minutes a day. Rural interruptions peaked in the monsoon. Voltage problems are attributed mainly to DT sizing, loading and distance, which the study could not record | Voltage only: no outage cause and no DT link |
| 17 | Verschuur and Balakrishnan, preprint: https://egusphere.copernicus.org/preprints/2024/egusphere-2024-3176/ | ESMI data from 370 sites: days of intense rain had 80–220% more outage minutes | Seen as an abstract only: UNVERIFIED detail |
| 18 | Jha, Preonas and Burlig, September 2026: https://fionaburlig.com/s/20260916_JPB_Blackouts_with_appx.pdf | Distribution companies buy less power when wholesale costs rise, and ESMI voltage data show the resulting blackouts. So some interruptions are rationing, not equipment faults | A working paper. It does not separate rationing from faults site by site |

**The evening gap:**

| # | Source | What it shows | Limits |
|---|---|---|---|
| 19 | MSLDC September 2026 overview and OCC minutes: https://mahasldc.in/assets/shared/reports/System_Overview_Report2.pdf and https://mahasldc.in/assets/public-ui/files/15th_OCC_MOM_Final_04_10_2026.pdf | 48% of daily frequency lows fell between 17:00 and 19:59. 43.368 MU of load was curtailed in 29 events, mostly outside solar hours. Under-frequency relays tripped feeders on 8 days, and DISCOMs were told to list low-priority feeders for cutting | Feeder-level curtailment. No link to DT failures was found |
| 20 | Doshi, October 2026: https://siddhi-doshi.com/papers/Siddhi_Doshi_JMP.pdf | More solar generation cut outages, measured by night lights, by 9%, through coal stock effects | No hourly or distribution-level effect |

**Three unmet gaps** (the research pass's conclusions; `02` §5 and `07` §14 use them):
1. **A DT and LT interruption and repeat-failure record with causes.** It would join complaints, fuse-off calls,
   feeder trips, SLDC curtailment and under-frequency trips, and later meter power-off/on messages, and separate
   rationing from faults. Today's indices are feeder-based, ESMI has no causes, and there are only about 900 DT
   or switchgear failure complaints a quarter.
2. **Pre-season screening on measured DT load and voltage, once DT metering arrives** (about 2027, item 4). Its
   warning would be weeks to months, not hours, and it would have to beat the age-plus-repeat-failure rule (item 6).
3. **Consumer-to-DT mapping and meter-health checks.** Every DT-level signal depends on them (items 2, 13 and 15).

**Why an O&M engineer or a distribution-automation expert would be sceptical:**
- **Prediction catches a minority of failures.** Age plus event history already picks which DTs to replace. The
  US studies flag only about 28–60% of failures early, and no field validation in India was found. (Phase 5's own
  result is SYNTHETIC and says nothing about field rates: in its worlds even a planted precursor added less than the
  registered margin over event history, `07`.)
- **The bottleneck is restoration and O&M.** In one quarter 677 of the 876 resolved DT or switchgear failure
  complaints, 77%, were resolved late (item 2), and Bhiwandi cut failures through network works (item 3).
- **The data is not ready.** DT metering runs to about 2027, and there are faulty meters and mapping errors.
- **Outage records mix causes.** Planned outages, ≤5-minute outages, curtailment and under-frequency trips sit
  alongside real faults (items 1, 18 and 19).
- **Integration is the real work.** ADMS and OMS already locate outages from calls and last-gasp messages, and
  automatic fault isolation already handles MV faults. Any new tool must integrate with ADMS, MDMS and GIS and pass
  cyber-security review.
- **Wrong owner for the gap.** The evening gap is a supply-adequacy problem for the SLDC and power purchase, not a
  DT-asset problem.

## 2. The weekly workflow (PROPOSED)

The user is the engineer in charge of an O&M subdivision (`02` §1, ASSUMED). The decision is which few supply
points' LT supply to inspect pre-emptively next week, among those with no recent evening interruption.

| When | Who | Step | What exists in Phase 5 |
|---|---|---|---|
| Daily | Meter-data and complaint systems (utility) | Readings and events arrive with a known latency | Not integrated. Track S generates them; Track P reads the owner's ESMI files |
| Sunday night | UrjaSetu (scheduled job) | Build the daily table up to the latest usable day. Apply the exclusion codes. Score with the frozen model; retraining would need its own registration | The engine does this for one synthetic world and week on request. There is no scheduler |
| Monday 00:00 (`as_of`) | UrjaSetu | Rank the new-problem list at budget K. Run the trailing 13-week check and defer to event history if M has not been ahead. Flag wide bands and out-of-range inputs. Append each decision to the ledger | Built and tested (`05` A8, S-6) |
| Monday morning | O&M engineer (decision owner) | Review the PROPOSED list, its reasons, data quality and event history's own list, then accept, reorder or reject it | The workbench shows all of this (§5). No accept or reject control exists, on purpose |
| During the week | Line crew, under the engineer | Inspect the LT supply: DT loading, LT fuses and joints, voltage at the DT and the premises | **Not built and never simulated.** No work order is issued |
| Following weeks | Engineer and UrjaSetu | Record what was found and the next weeks' interruptions; score every method retrospectively | Retrospective scoring is built for synthetic worlds. Recording findings needs a utility partner |

**Hand-offs the prototype never makes:** a work order, a message to a crew or consumer, any switching, any change at
a premises, and any device command.

## 3. The status ladder

Every list carries four statuses, from `ACTION_STATUS` in `src/urjasetu/di/__init__.py`, and the workbench shows them
in step 7:

| Status | Meaning | Who may change it | Value in Phase 5 |
|---|---|---|---|
| Recommendation | UrjaSetu proposes the list | UrjaSetu | **PROPOSED** |
| Simulated action | An inspection carried out inside a simulation | Nobody: Phase 5 simulates no field work | none |
| Authorised action | A utility engineer approves an inspection | Only the utility's engineer, in the utility's own system | none |
| Completed field action | A crew carries out the inspection and records the result | Only the crew and the utility's system | none |

UrjaSetu can only ever set the first rung. The other three belong to the utility, and none exists here.

## 4. Five views

### V1. Context: who and what surrounds the decision

```mermaid
flowchart LR
  subgraph UTIL["Utility: not integrated (dashed)"]
    ENG["O&M subdivision engineer<br/>decision owner"]
    CREW["Line crew<br/>field action"]:::ext
    CC["Complaint and call-centre log"]:::ext
    MDMS["MDMS: meter voltage,<br/>power-off and power-on events"]:::ext
    GIS["GIS and CIS:<br/>consumer-to-DT mapping"]:::ext
    WO["Work-order system"]:::ext
  end
  SLDC["SLDC curtailment and<br/>under-frequency logs"]:::ext
  ESMI["Prayas ESMI v2.0<br/>REAL PUBLIC DATA, owner download"]:::ext
  subgraph URJA["UrjaSetu di-5.0: local prototype, SYNTHETIC worlds"]
    ENGINE["Weekly list engine"]
    WB["/earlywarning workbench"]
  end
  ESMI -. "Track P, once" .-> ENGINE
  CC -. "would supply event history" .-> ENGINE
  MDMS -. "would supply supply-quality signals" .-> ENGINE
  GIS -. "would supply mapping" .-> ENGINE
  SLDC -. "would supply gap context" .-> ENGINE
  ENGINE --> WB
  WB -- "PROPOSED list" --> ENG
  ENG -. "authorises: not built" .-> WO
  WO -. "dispatches: not built" .-> CREW
  classDef ext stroke-dasharray: 5 5
```

### V2. Data flow and point-in-time rules

```mermaid
flowchart TB
  MIN["Minute readings, stamped with event_time"] --> AV["available_time = end of day d + latency L<br/>L = 1 day"]
  AV --> VIS{"Visible at as_of?<br/>d + 1 + L ≤ as_of"}
  VIS -- "no" --> HID["Not yet known: ignored at this as_of"]
  VIS -- "yes" --> DAY["Daily table: no-supply, low and implausible minutes,<br/>observed-day and evening-observed flags"]
  DAY --> FEAT["Features on W7, W28 and W84,<br/>reference R = D−83 to D−7"]
  DAY --> SETS["Decision-time sets: E eligible, with exclusion codes,<br/>and Q, the new-problem list"]
  FEAT --> SCORE["Frozen models, trained once on as_of weeks 13–55,<br/>before every evaluation week"]
  SETS --> LIST["List: top K = ceil(5% of E) from Q"]
  SCORE --> LIST
  LIST --> LEDGER["Append-only, hash-chained ledger"]
  subgraph AFTER["After as_of: evaluation only"]
    LAB["Label Y: an evening interruption in the next 7 days,<br/>known if at least 5 of 7 days are evening-observed"]
  end
  LAB -. "scored afterwards, never an input" .-> EVAL["Retrospective metrics and gates"]
  LIST --> EVAL
```

The rules and their tests are in `04` (§3 the four times, §5 the decision sets, §7 the tests).

### V3. Components

```mermaid
flowchart LR
  subgraph FP["di-5.0 engine: fingerprint 76b5d949c83a8e03"]
    CFG["config.py and seeds.py"]
    ESM["esmi.py: ESMI reader, Track P"]
    MINS["minutes.py: minutes to daily table"]
    SYN["synth.py: SYNTHETIC worlds I, N, G, IW"]
    FEA["features.py: visibility, windows, sets"]
    MET["methods.py: R, history rules, H-LR, V, M, MG, Oracle"]
    EVA["evaluate.py: lists, metrics, policy"]
    LED["ledger.py: hash-chained records"]
    EXP["experiment.py: worlds in parallel"]
    GAT["gate.py: bootstrap and verdicts"]
  end
  subgraph NFP["Not fingerprinted"]
    CLI["cli.py: calibrate, dev, holdout, demo, esmi-audit, esmi-confirm, publish"]
    REP["report.py: 12-step workbench report"]
    API["api.py: /api/di"]
    DIA["diagnose.py: development diagnostics"]
  end
  SAFE["lab/safe_io.py: new run directory and MANIFEST.json"]
  SRV["server.py: FastAPI on 127.0.0.1"]
  WEB["web/src/earlywarning: React view"]
  ESM --> MINS --> FEA
  SYN --> FEA
  FEA --> MET --> EVA --> LED
  EXP --> EVA
  EXP --> GAT
  CLI --> EXP
  CLI --> SAFE
  DIA --> EXP
  REP --> EVA
  API --> REP
  SRV --> API
  WEB --> SRV
```

The shared modules `src/urjasetu/outage_risk.py` and `src/urjasetu/grid_stress.py` are also fingerprinted
(`05` B8).

### V4. One weekly decision

```mermaid
sequenceDiagram
  autonumber
  participant DATA as Data: SYNTHETIC world or ESMI files
  participant ENG as di-5.0 engine
  participant LED as Ledger
  participant WB as Workbench
  participant OM as O&M engineer
  participant FLD as Work order and crew, not built
  Note over DATA,ENG: as_of is Monday 00:00. Only days with d + 1 + L ≤ as_of are visible
  DATA->>ENG: daily table up to the latest usable day D = as_of − 2
  ENG->>ENG: exclusion codes, sets E and Q, budget K
  ENG->>ENG: trailing 13 weeks with known labels, M against H*
  alt M found no more true positives than H*
    ENG->>ENG: DEFER_TO_HISTORY, recommend the H* list
  else M was ahead
    ENG->>ENG: recommend the M list, with bands and flags
  end
  ENG->>LED: append one record per decision
  ENG->>WB: list, reasons, data quality, abstention
  WB->>OM: PROPOSED inspection list, recommendation only
  OM-->>FLD: authorise or reject, outside UrjaSetu
  FLD-->>OM: done or not done, outside UrjaSetu
  Note over ENG,LED: Two weeks later the outcome is known and every method is scored
```

### V5. Deployment and trust boundary

```mermaid
flowchart TB
  subgraph LOCAL["The owner's computer: the only place the prototype runs"]
    BR["Browser"] -- "http://127.0.0.1:8000, no login" --> SRV2["server.py: FastAPI bound to 127.0.0.1<br/>body-size cap, 2 concurrent runs, RFC 9457 errors"]
    SRV2 --> ENG2["di-5.0 engine"]
    ENG2 --> RUNS["runs/: git-ignored,<br/>a new directory and MANIFEST.json per run"]
    SRV2 --> PUB["docs/phase5/results/:<br/>published summaries, read only"]
    DL["dataverse_files/: git-ignored,<br/>the owner's ESMI download"] --> ENG2
  end
  subgraph NEVER["Not allowed in Phase 5"]
    PUBLIC["Public deployment or port forwarding"]:::no
    UTIL2["Any utility, MDMS, SCADA or work-order connection"]:::no
    MSG["SMS, calls, e-mail, WhatsApp or device commands"]:::no
  end
  SRV2 -. "never" .-> PUBLIC
  ENG2 -. "never" .-> UTIL2
  SRV2 -. "never" .-> MSG
  classDef no stroke-dasharray: 5 5
```

What a utility deployment would need instead (PROPOSED; none of it exists):
- the utility's own network and identity provider;
- role-based access: viewers, the deciding engineer and administrators;
- an audit trail of who saw and changed what;
- encryption in transit and at rest;
- data held in the utility's systems, under its retention rules;
- a cyber-security review under the utility's policy;
- integration through the utility's MDMS, OMS and GIS interfaces, not direct database access.

## 5. The §14 elements and where the workbench shows them

The workbench is `/earlywarning` (`web/src/earlywarning/EarlyWarningView.tsx`). It reads `POST /api/di/runs`
(`src/urjasetu/di/report.py`). A header legend explains the evidence labels REAL PUBLIC DATA, PUBLIC-DATA PROXY,
SYNTHETIC and ASSUMED. It also says that Track P and the IEX proxy have not run.

| §14 element | Workbench step | Report field | Evidence label shown |
|---|---|---|---|
| Dataset, area, asset, horizon, provenance | 1 (dataset, week, horizon); 12 (provenance) | `provenance` (run, versions, seed, world type, unit, horizon, `as_of`, latest usable day, latency) | SYNTHETIC, ASSUMED |
| Coverage, freshness, quality | 2; per location in 5 | `week`, `excluded`, `excluded_examples`, `list[].data_quality` | SYNTHETIC |
| Event history known at the time | 4 | `list[].history_known_at_as_of` | SYNTHETIC |
| Trend and uncertainty | 5 | `list[].trend`, `band_p10_p90`, `flags`, `confidence` | SYNTHETIC |
| Risk and lead time | 5 (risk); 9 (lead time, pooled) | `list[].p_event_next_week`; `comparison[].lead_h` | SYNTHETIC; RETROSPECTIVE |
| Reason codes | 6 | `list[].reason_codes` | — (an explanation, not proof of a fault) |
| Comparison with H | 8 (event history's own list); 9 (all methods) | `h_star_list`, `comparison` | SYNTHETIC, RETROSPECTIVE |
| Ranking at a fixed budget | 3 | `list`, `week.budget_k`, `week.policy` | SYNTHETIC, PROPOSED |
| False alerts, misses, subgroups | 10 (this week); 9 (pooled); 11 (subgroups) | `this_week_retrospective`, `comparison`, `subgroups` | RETROSPECTIVE |
| Suggested inspection, not a grid action | 7 | `list[].suggested_inspection` | PROPOSED |
| Abstention | 3 (deferral); 5 (flags); 11 (rates) | `week.deferred_to_history`, `week.calibration_degraded`, `list[].flags`, `abstention` | SYNTHETIC |
| Retrospective outcome | 10; per location in the cards | `list[].retrospective_outcome`, `this_week_retrospective` | RETROSPECTIVE, after a banner |
| Proposed / simulated / authorised / completed | 7 (status ladder) | `status` | PROPOSED, none, none, none |
| Registered results, every FAIL included | Results panel | `GET /api/di/results`, `/dev-results`, `/calibration`, `/track-p` | SYNTHETIC; REAL PUBLIC DATA once Track P runs |

Accessibility is checked by an axe scan of `/earlywarning` in the E2E suite (`web/e2e/a11y.spec.ts`, tags wcag2a,
wcag2aa, wcag21a and wcag21aa). The view uses labelled lists, numbered step headings and an sr-only table caption.
Every verdict and status is written as text, so colour is never the only carrier.

## 6. API

The routes are mounted at `/api/di` on the same local server (`make serve`). The full table is in `RUNNING.md`,
Phase 5.
- **Header.** Every response carries `X-UrjaSetu-Mode: SIMULATION`.
- **Errors** use RFC 9457 problem details.
- **Seed checks.** Calibration, holdout, earlier-phase and unregistered seeds, and unknown fields, get 422.
- **Load limits.** Simulation POSTs share the server's cap of 2 concurrent runs; a third gets 429.
- **Cache.** Results are cached in process (8 entries) and labelled as served from the cache.
- **Published files.** `GET /api/di/results`, `/dev-results`, `/calibration` and `/track-p` return the published
  summaries, or 404.
- **Status.** `GET /api/di/meta` reports "live integrations: none" and the Track P status.

## 7. Security, privacy and DPDP

**The prototype:**
- **No login.** The server binds to 127.0.0.1 by default. It is a local demonstration and must never be deployed
  or exposed (`src/urjasetu/server.py`, module docstring).
- **Request limits.** Bodies are size-capped. Simulation runs are capped at two concurrent requests.
- **Nothing outbound.** The di-5.0 engine and the `/api/di` routes make no outbound call, and need no credential,
  token or environment variable. Other parts of the repository have network code behind flags, such as the weather
  fetch and the telephony sender (`RUNNING.md`); Phase 5 uses none of it.
- **No personal data.** There is no customer name, phone number, address, account ID or precise location in any
  input, output or log.
  - Synthetic locations have synthetic keys.
  - ESMI identifies monitored locations by name and district. Those names stay in the owner's git-ignored
    `dataverse_files/` and `runs/`. Only aggregate statistics are published (`04` §8).
- **Write discipline.** Every run writes through the safe writer into a new directory. Published files hold
  aggregates only.

**A utility deployment** (PROPOSED; this is not legal advice, and counsel must confirm it):
- **DPDP applies.** Consumer meter data linked to an account is personal data under India's Digital Personal Data
  Protection Act, 2023. The utility would be the data fiduciary.
- **What the deployment would need:**
  - a stated purpose, here network maintenance;
  - only the fields that purpose needs;
  - aggregation to the supply point before analysis;
  - set retention periods;
  - access logs;
  - a written agreement with any processor.
- **Re-identification risk.** A supply-point list can identify a household where one premises sits on a DT or LT
  section. Lists should therefore stay inside the utility. Any shared output should be aggregated above a minimum
  count (`04` §8).
- **Ineligible premises.** Medical, critical and opted-out premises are ineligible for any flexibility action under
  the project rules. Phase 5 proposes inspections only: of utility assets, plus at most a voltage reading at the
  premises. It never proposes a control or flexibility action at a premises.

## 8. Integration needs (PROPOSED)

What a utility trial would need. None is connected, and no utility has been asked.

| Input | Source system | Grain and latency needed | Used for | Status |
|---|---|---|---|---|
| Interruptions with start and end times | OMS, call centre, feeder trips | Per supply point, daily, ≤ 1 day late | Event history (H) and labels | Not available. Requested in the Track D draft (`12` §6) |
| Meter voltage profile and power-off/on events | MDMS (smart meters) | Per meter, daily summaries, ≤ 1 day late | Supply-quality signals (V) | Not available |
| Consumer-to-DT and DT-to-feeder mapping | GIS, CIS | Monthly snapshot, with change dates | Supply-point aggregation and the mapping check | Not available |
| Inspection and repair records | Work-order system | Per job: date, asset, finding | Measuring decision value | Not available |
| Curtailment and under-frequency trip events | SLDC, DISCOM control room | Per event: time, feeders | Interruption attribution (`07` §14) | Public summaries only (§1 item 19) |
| The PROPOSED list | Into the work-order system | Weekly | The engineer's decision | Not built, on purpose |
