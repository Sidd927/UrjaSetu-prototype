# 03 — Official sources, dataset audit and task selection (Phase 5, Gates 2 and 3)

_Checked on 2026-12-23. Facts are labelled **VERIFIED** (read today from the publisher or registry), **UNVERIFIED**
(not confirmed today, with the reason) or **ASSUMED**. No dataset file was downloaded. One download, the IEX file
(§3.4), was attempted and refused, and the error page was deleted. No form, guestbook or terms page was filled in or
accepted._

## 1. The challenge and the Terms

### 1.1 Challenge 03 (VERIFIED, yuvayodhatech.com/challenges)
- **Title:** "Grid Reliability", with "Renewable Intermittency" on a second line.
- **Problem:** renewable variability makes supply unreliable when it is most needed, and low-income urban and
  peri-urban areas suffer most. DISCOMs need low-cost local flexibility at feeder level (demand response,
  community storage, peer-to-peer sharing) without major capital investment in grid reinforcement.
- **Deliverables:**
  - a write-up;
  - an architecture showing data, energy and money flows;
  - design artefacts;
  - an optional software prototype or simulation (no hardware);
  - a measurable reliability gain against a defined baseline in intermittency windows;
  - a local ownership and O&M model with unit economics that shows affordability.
- **Idea areas include** DISCOM dashboards that "predict feeder stress and voltage violations and recommend local
  demand-response actions".
- **Constraints:** neighbourhood or district scale with minimal grid-level intervention; affordable for low-income
  communities; data, forecasts or demand-response signals for the DISCOM. No numeric cost cap or target.

## 2. What the dataset audit had to answer

- The mission asks seven questions of every dataset:
  1. Can it train demand forecasting?
  2. Can it evaluate future event prediction?
  3. Does it have asset-linked DT trip, fault or overload labels?
  4. Can it evaluate lead time?
  5. Does it have topology, phase, voltage or protection data?
  6. Can it support a utility decision?
  7. Which claims can it not support?
- **Sources used:**
  - the publishers' own pages;
  - DataCite, the DOI registry that Harvard Dataverse deposits its metadata with;
  - the Mendeley Data public API.
- **Harvard Dataverse was unavailable all day.**
  - Every API call returned HTTP 301 to `support.dataverse.harvard.edu/status`.
  - So file names that have no file DOI, the per-file checksums and whether a guestbook applies are UNVERIFIED.
  - `RUNNING.md` records that ESMI needs a guestbook form "filled in yourself in a browser", from an earlier
    download.

## 3. Dataset cards

### 3.1 Prayas ESMI — minute-wise supply voltage at consumer premises

| Item | Value | Status |
|---|---|---|
| Identifier | doi:10.7910/DVN/CLLZZM, "Minute-wise voltage data collected in Electricity Supply Monitoring Initiative", version 2.0. Available 2019-02-19; updated 2021-02-18 | VERIFIED (DataCite) |
| Publisher | Prayas (Energy Group), Pune, through Harvard Dataverse | VERIFIED |
| Licence and terms | The DataCite rights field says CC0 1.0. The dataset's own terms say the data may be used "for any non-commercial, academic and research purpose, provided source of the information is clearly acknowledged". Phase 5 treats it as **non-commercial research use with acknowledgement**. Prayas asks to be told of any publication that uses it | VERIFIED (description text) |
| Access | Harvard Dataverse download. Guestbook: UNVERIFIED today (Dataverse down). Previously recorded as required (`RUNNING.md`) | Owner action |
| Files | 14 files, 2,185,993,808 bytes in archival form: 11 tab-separated, 1 PDF and 2 CSV added in version 2. Archival sizes in bytes: 15,311,456; 644,407 (PDF); 56,731; 205,062,222; 235,647,532; 208,964,288; 187,685,638; 181,410,105; 180,982,884; 168,156,428; 141,815,974; 232,186,851; 186,876,236 (CSV); 241,193,056 (CSV). Twelve have file DOIs (for example 10.7910/dvn/cllzzm/u2fgxi). Which size belongs to which name is UNVERIFIED | Sizes VERIFIED; names UNVERIFIED |
| Location file columns | Location name; From date; To date; District; State; Category (rural, town or mega city); Connection type (domestic, non-domestic or agricultural) | VERIFIED (description) |
| Data file columns | Location name; Date; Hour (0–23); Min 0 … Min 59 (voltage each minute) | VERIFIED (description) |
| Measurement | Plug-in monitor at the consumer's socket. Voltage every minute, "+/- 4 V" accuracy, sent over GPRS | VERIFIED (description) |
| Reading rules | "A '0' voltage reading means a power outage"; "Missing data should be interpreted as unavailable data and not as interruption"; "[Offline]" marks a discontinued location | VERIFIED (description) |
| Period | "November 2014 to December 2018" in the description. The two version-2 CSVs are, by the repository's earlier use, 2019 January–June and July–December. The July–December 2019 Hour column is corrupted (`scripts/prepare_esmi.py`) | VERIFIED; 2019 file names UNVERIFIED |
| Geography | Prayas reports over 400 locations in more than 89 districts of 20 states, and about 70 locations in 11 Maharashtra districts, including Pune. The count in the files is UNVERIFIED | UNVERIFIED |
| Prayas's own analysis rules (watchyourpower.org FAQ) | "Voltage below 131 (i.e. 130 and less) is considered as no supply (or zero voltage)". The devices "operate within the supply range of 130-300 Volts". Short interruptions last "2-15 minutes and 16 -60 minutes"; long ones "1-3 hours and more than 3 hours". 131–204 V is shown as low voltage and above 271 V as high. The dataset text names only 0 V, and the repository's earlier code uses 0 V (below 1 V). Phase 5 follows the publisher's FAQ (`05` A3): no supply at 130 V or below, low voltage at 131–204 V, interruption classes as the FAQ gives them. 0 V only is registered as a sensitivity | VERIFIED (FAQ read 2026-12-23) |
| Site status | watchyourpower.org says "ESMI was operational at scale primarily from 2015-2018" and is kept as a proof of concept; collection continued at some locations until 2023 | VERIFIED |

**The seven questions:**
1. **Demand forecasting:** no. It measures voltage, not load.
2. **Future event prediction:** yes, at the monitored location. Interruptions (runs of 0 V minutes) and voltage
   excursions are time-stamped to the minute. They are derived from measurements, not recorded by a utility.
3. **Asset-linked DT labels:** no. There is no feeder, DT, GPS or customer link, only an area name, district and
   state.
4. **Lead time:** yes, in minutes, for the derived events.
5. **Topology, phase, voltage or protection:** consumer-end single-phase voltage only.
6. **Utility decision:**
   - Indirectly. A utility with similar consumer-end voltage data (smart-meter voltage and power-off events) could
     prioritise inspection of the LT network serving the affected premises.
   - ESMI itself cannot be acted on: the monitors are a volunteer sample, and the period is 2014–2019.
7. **Claims it cannot support:**
   - any DT, feeder or protection-trip claim;
   - cause, or planned versus unplanned (ESMI records neither);
   - district or state reliability rates (the sample is not representative);
   - any statement that an alert would have prevented an interruption;
   - any statement about today's renewable gap, since the period predates Maharashtra's recent solar growth.

### 3.2 CEEW smart meters, Mathura and Bareilly (Uttar Pradesh)
- **Identifier:** doi:10.7910/DVN/GOCHJH, version 2.0 (2021-11-22). DataCite says CC0. Guestbook UNVERIFIED.
- **Files:** 10 files, 1,048,534,805 bytes; names UNVERIFIED.
- **Content:** about 100 smart meters read every 3 minutes, May 2019 to October 2021, with consumption, supply hours,
  voltage and current (per the agent's reading of the record).
- **The seven questions:**
  1. Demand forecasting: household consumption, yes.
  2. Event prediction: supply-loss events can be derived.
  3. Asset links: none stated.
  4. Lead time: yes, at 3-minute resolution.
  5. Topology and protection: voltage and current only.
  6. Utility decision: indirectly, as for ESMI.
  7. It cannot support anything about Maharashtra, or any DT claim.
- **Role:** an out-of-region replication candidate for the ESMI test, after the owner downloads it. It is not
  part of the registered primary test.

### 3.3 Prayas eMARC — household load
- **Identifier:** doi:10.7910/DVN/YJ5SP1, "Processed data", version 1.1, published 2021-07-07.
- **Licence:** DataCite says CC0. The same Prayas non-commercial terms apply. `RUNNING.md` lists CC0 only, which is
  incomplete (§4).
- **Files:** 3 files, 8,583,260, 14,342 and 368,001,967 bytes; names UNVERIFIED. `RUNNING.md` names "eMARC load
  blocks.csv" and the household deployment information.
- **Content:** daily kWh and mean load in 15-minute blocks, January 2018 to June 2020. Prayas's analysis sample is
  115 homes in Pune city and district, Aurangabad, Gonda and rural Kanpur.
- **Voltage:** the processed files have none. Minute data with voltage is available only on request.
- **The seven questions:**
  1. Demand forecasting: household load forecasting, yes.
  2. Event prediction: no labels.
  3. Asset links: none.
  4. Lead time: no.
  5. Topology, phase or voltage: none.
  6. Utility decision: none directly.
  7. Averaged homes are not a feeder or DT (mission §7.1). It cannot support any reliability claim.
- **Role in Phase 5:** none.

### 3.4 IEX day-ahead market prices (Mendeley Data)
- **Identifier:** doi:10.17632/7t5jg4ms99.1, published 2024-04-16, CC BY 4.0. One file, "electricity price
  data.xlsx", 3,358,288 bytes, SHA-256 `d226cc6b5a8442ec8864af312c27485ee317623221fd175e6e2391655016a707`
  (VERIFIED, Mendeley public API).
- **Access:** the public download link is behind a Cloudflare bot check. The attempt on 2026-12-23 returned HTTP
  403 and a 5,359-byte challenge page, which was deleted. Phase 5 does not try to pass bot checks, so the download
  is an owner action in a browser.
- **Provenance:** IEX's own website terms allow only personal, non-commercial use, which is stricter than the
  uploader's CC BY 4.0. The years and sheet layout are UNVERIFIED. The repository's loader expects "DAM year"
  sheets with 96 blocks a day.
- **The seven questions:**
  1. Demand forecasting: no.
  2. Event prediction: no labels.
  3. Asset links: none.
  4. Lead time: no.
  5. Topology, phase or voltage: none.
  6. Utility decision: none.
  7. It is a national market price, not local stress.
- **Role:** the optional gap-context covariate in the real-data test (`05` A5). If the file is not supplied, the
  gap-context comparisons are skipped, as registered.

### 3.5 Open-Meteo weather
- **Licence and limits:** CC BY 4.0 with attribution. The free tier is non-commercial and rate-limited.
- **Archives:**
  - The Historical Weather API is reanalysis (ERA5 from 1940).
  - The Historical Forecast and Previous Runs archives cover India only from 2016–2018, with one coarse model, and
    most models only from 2024.
- **The seven questions:**
  1. Demand forecasting: it is a covariate only.
  2–6. No labels, no assets, no lead-time, network or decision use.
  7. Reanalysis used as a forecast would leak the future.
- **Role:** none. Weather is not used (`01` item 4.7).

### 3.6 Grid-India daily PSP reports and MSLDC daily system reports
- **Grid-India:** about one report a day since FY2013-14, as PDF (PDF and XLS from about January 2023). Open links,
  but the site policy says the material is copyrighted and reproduction needs written consent.
- **MSLDC:** daily PDFs. The site reserves all rights.
- **Coverage:** both are national or state level, with no local labels.
- **The seven questions:**
  1. Demand forecasting: state-level only.
  2–6. No local events, assets, lead time, network data or local decision.
  7. State figures say nothing about a DT.
- **Role:** none in Phase 5. The repository's published MSLDC monthly statistics (`flex/context.py`) remain
  calibration context only.

### 3.7 NFMS, CEA and URJA Mitra
- **NFMS (nfms.powermin.gov.in):**
  - Public city-level cumulative SAIFI/SAIDI, monthly and daily, exportable from the browser, plus PDFs for
    FY2025-26 and August–October 2026.
  - Feeder-level reports need a login. Pune coverage is UNVERIFIED.
- **CEA:** metering-status reports (2023–2026) and DT O&M guidelines. No public interruption or DT-failure dataset.
- **URJA Mitra:** live national totals only, with no historical download.
- **The seven questions:** none of them gives public, time-stamped, asset-linked events. NFMS city indices are
  context for the owner's problem statement, after the owner checks them (`12`).

### 3.8 BDG2 and other non-Indian building data
- BDG2: CC BY-SA. 3,053 meters in 1,636 non-residential buildings in North America and Europe, 2016–2017, with no
  reliability labels.
- It can test forecasting methods only and has no role in Phase 5.

## 4. Corrections to earlier repository statements

| Statement | Where | Correction |
|---|---|---|
| eMARC "CC0" | `RUNNING.md`, real-data section | CC0 per DataCite, **plus** Prayas's non-commercial, academic and research terms with acknowledgement |
| IEX "CC BY 4.0" | `RUNNING.md` | CC BY 4.0 from the uploader. IEX's own site terms allow personal, non-commercial use only. The file is now behind a bot check |
| ESMI licence (not stated) | `RUNNING.md` | CC0 per DataCite, with the same Prayas terms |
| ESMI outage-risk AUC 0.61 described as real-data evidence | Teammate plan §1 | Synthetic fallback (`01` C1) |

`RUNNING.md` is updated in the Phase 5 commit that adds the real-data commands (Gate 10).

## 5. Data manifests

No dataset file is present, so no SHA-256 manifest of data can be computed in this mission. Instead:
- **What is registered now.** The publisher-side identity the real-data run must match: the ESMI DOI and version
  2.0, the 14 archival sizes above, and the IEX SHA-256 above.
- **What the run does.** The ingestion command (`05` A12, Gate 6) computes the SHA-256 of every file it reads and
  writes a manifest through `lab.safe_io` before any processing.
- **When it refuses.** If the ESMI version is not 2.0, or any registered file is missing, the run stops.

## 6. Task selection (Gate 3)

| Task (mission §7.4) | Possible here? | Why |
|---|---|---|
| **A** — real event early-warning benchmark with asset-linked, time-stamped events | **Not in its full form.** No public dataset links events to DTs, feeders or protection | §3 |
| **A-narrow** — real early warning of supply interruptions at monitored consumer locations | **Yes, once ESMI is downloaded.** Its events are time-stamped to the minute and tied to a stable location | §3.1 |
| **B** — real demand forecast or stress proxy | Weak. eMARC is household load; state demand is not local | §3.3, §3.6 |
| **C** — event and data-quality evidence workbench | Yes, as a supporting capability. Abstention depends on data coverage and freshness | `01` items 4.6 and 4.14 |
| **D** — synthetic known-truth demonstrator | Yes, now | `01` item 4.2 |

**Selected:**
1. **Primary: Task A-narrow on ESMI** (REAL PUBLIC DATA, once downloaded).
   - **Question:** at a fixed weekly inspection budget, does adding consumer-end supply-quality signals (undervoltage
     and short interruptions) to a location's interruption history find more next-week evening interruptions at
     locations with no recent evening interruption than the best event-history method?
   - **Status:** the test is registered and frozen in `05` before any ESMI file is seen. It runs once, when the
     owner has downloaded the files.
   - **Claims allowed:** predictive performance at the monitored locations, 2015–2019. Nothing about DTs,
     feeders, causes, prevention or today's grid.
2. **Run in this mission: Task D (SYNTHETIC).**
   - **Purpose:** it tests whether the method finds a precursor that is really there, finds nothing in worlds where
     none exists, handles reporting delay and missing data, abstains when it should, and defers to event history
     when that is as good.
   - **Status:** methodology evidence only. It is never presented as accuracy on real data.
3. **Supporting capability: Task C.**
   - **Purpose:** data-quality checks, coverage and freshness, and an alert ledger. Together they make every
     recommendation or abstention reviewable.

**What this means for the decisive question.** The mission asks whether UrjaSetu can give "an earlier, more useful
and more defensible signal" than event history:
- **Real DTs:** Phase 5 cannot answer it, because no data with DT-linked events is available.
- **Monitored consumer locations:** the answer depends on the ESMI run, which needs the owner's download.
- **Until then:** the honest statement is that the real-data answer is **not yet known**. `07` reports the
  synthetic results, and `12` gives the precise owner actions.
