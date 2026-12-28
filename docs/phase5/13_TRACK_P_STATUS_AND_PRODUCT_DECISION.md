# 13 — Track P status, dataset handoff and product-direction decision (Phase 5 addendum, 2026-12-24)

_Evidence classes as in `05`: **REAL PUBLIC DATA**, **DERIVED FROM REAL PUBLIC DATA**, **SYNTHETIC**, **ASSUMED**,
**PROPOSED**, **UNVERIFIED**. This document adds to `03`, `07`, `10` and `12`; it rewrites none of them._

**Status in one line.** The two open protocol items (P5-16, P5-17) are registered (`05` Part C) and pushed. Track P
has **not run**: no ESMI file has been obtained, so there is no real-data result. Under the registered reading
(`05` C2), the current outcome is `NOT_SHOWN_S2_PASS__NOT_OBTAINED`: **no claim beyond the synthetic method
evidence**, and the product stays the event-history and data-quality workbench.

## 1. Chronology (exact)

| Step | When (UTC) | Evidence |
|---|---|---|
| Track S holdout run once, di-5.0 `76b5d949c83a8e03` | 2026-12-23 | `07`; `results/di_holdout_summary.json` |
| P5-16 reproduced on SYNTHETIC files (the frozen path's inputs at as_of move when only minutes after D change) | 2026-12-24, before any amendment text | `tests/test_di_pit.py` (the reproduction is kept as a regression test) |
| Amendment `05` Part C written; di-5.0.1 code and tests; red-team review (internal, then independent) | 2026-12-24 | `05` C1–C4 |
| Code frozen: di-5.0.1 fingerprint `03bc056b804f2414` registered in `05` C5 | 2026-12-24 | `05` C5; `test_di501_fingerprint_registered` |
| Registration committed and pushed to `research/phase5-track-p-validation` | 2026-12-24 09:01:28 (commit time); pushed 09:01:36 | commit `56ff93c` (`56ff93cfe34b684455dbc17a5f2da55c981fdfc0`); 0 GitHub Actions runs on the branch, as its filters predict`; remote tip checked equal |
| ESMI access attempted (metadata only; official route) | 2026-12-24 09:02:11 | §2 |
| ESMI data opened | **not done**: no file obtained | — |
| `esmi-audit` | **not run** | — |
| `esmi-confirm` (the one run) | **not run** | — |
| Track P summary published | **not published** | `/api/di/track-p` returns 404 |

## 2. ESMI access (official route only)

- **Attempted** (after the registration was pushed and its remote commit checked), once each, read-only, for public
  metadata only: the Dataverse dataset API (`dataverse.harvard.edu`) and the DOI resolver (`doi.org`).
- **Result:** both were refused by this working environment's network policy (HTTP 403 at the proxy). No metadata, no
  file list and no data were received. Nothing about the dataset was re-verified today; `03` §3.1 stands as
  recorded on 2026-12-23.
- **So Track P is in state `NOT_OBTAINED`.** As the mission requires when ESMI cannot be obtained, the reader,
  validator, quality gate and run-once path are finished and tested on SYNTHETIC files in the ESMI layout, and no
  real-data run is invented.

**What was not done, and why.** No guestbook, account form or licence acceptance was submitted, and no unofficial
copy was sought: those are the owner's steps (mission rules; `12` §1). No raw file is in the repository, a review
ZIP or a screenshot. `dataverse_files/`, `data/` and `runs/` are git-ignored (`.gitignore` lines 16, 20, 21).

**Exact owner handoff** (the only steps left before the one run):
1. Open https://doi.org/10.7910/DVN/CLLZZM in your own browser. Confirm the page shows **version 2.0**. If it shows
   another version, stop: a different version needs a new registration (`05` C2, `IDENTITY_MISMATCH`).
2. Read the terms ("any non-commercial, academic and research purpose, provided source of the information is
   clearly acknowledged"; Prayas asks to be told of publications). Fill in the guestbook yourself, if one is shown.
3. Download every file, choosing the **archival (tab-delimited)** format where offered, into
   `dataverse_files/` at the root of a clean checkout of `research/phase5-track-p-validation` (or of the branch the
   owner merges it into). Do not rename files. Do not commit them.
4. Optionally save the IEX workbook by hand into `data/iex/raw/` (`12` §1 step 3). It can only be included in the one
   run.
5. Run `make di-esmi-audit`. It refuses unless the 14 archival sizes match (`03` §3.1, §5), then writes
   `runs/di-esmi-audit/<UTC>-<hex>/audit.json` with the quality gate (`05` C3). It computes no result.
6. If its state is `AUDITED`, run `make di-esmi-confirm` **once**, from a clean committed tree. If the state is
   anything else, stop: the registered outcome is "No claim" with the reason the audit names (`05` C2).
7. Publish with `python -m urjasetu.di.cli publish runs/di-track-p/<dir> --purpose track-p >
   docs/phase5/results/di_track_p_summary.json` and commit that file only.

## 3. Dataset card additions for ESMI v2.0 (to `03` §3.1)

`03` §3.1 is the card. The mission's card checklist adds the items below. Everything here is from the published
description and earlier repository notes; **nothing comes from the files, which have not been seen**.

| Item | Value | Status |
|---|---|---|
| Cadence, units, time zone | One voltage reading per minute, in volts; rows are (location, date, hour) with 60 minute columns. Dates and hours are taken as IST | Cadence and units VERIFIED (description); time zone ASSUMED (`05` A2) |
| Sensor and placement | Plug-in monitor at a consumer socket, "+/- 4 V", GPRS upload | VERIFIED (description) |
| Series identifiers | Location name, normalised by `outage_risk.normalise_location`; no person, meter or address | VERIFIED (description); anonymisation of the names themselves UNVERIFIED |
| What a reading signifies | Voltage at that socket. Below 131 V is treated as no supply (`05` A3, Prayas's own rule). A 0 V or < 131 V minute is a **candidate** no-supply minute, not outage truth: it cannot separate a supply interruption from a tripped house circuit, an unplugged monitor that still reports, or a monitor fault | Prayas rule VERIFIED; the separation is not possible (stated) |
| Missing minutes | "Missing data should be interpreted as unavailable data and not as interruption" (description). `05` A3 treats a missing minute as unknown: it ends a run and is never counted as an interruption. A monitor that loses power, a logger fault and a network gap all look the same: **UNKNOWN** | VERIFIED (description); cause of a gap UNKNOWN |
| Flatlines, implausible, duplicates, out-of-order | FLATLINE (≥ 600 identical supplied minutes), IMPLAUSIBLE (> 400 V), DUPLICATE and CONFLICT hours, BAD_DATE and BAD_HOUR rows are flagged (`05` A3, C9). Rows are placed by their date and hour, whatever their order in the file | Rules registered; frequencies UNVERIFIED until the audit |
| Quality or calibration flags in the data | None described beyond "[Offline]" for a discontinued location | VERIFIED (description) |
| Asset, DT or feeder mapping | None: area name, district and state only | VERIFIED (description) |
| Selection and representativeness | Volunteer premises; not a random sample of any utility's consumers | VERIFIED (description) |
| Transformations | Minute series → the A3 daily table (full and point-in-time cut, `05` C1) → weekly inputs at as_of (A5, A6). Committed outputs aggregate across locations; location names stay in git-ignored run directories | Registered |
| Claims permitted | Only `05` A1's Track P claim, at the ESMI monitored locations, 2018–2019, and only on a "Supported" verdict (`05` C2) | Registered |
| Claims prohibited | MSEDCL or any DT or feeder failure or overload prediction; phase or equipment diagnosis; Pune-wide or state prevalence; prevented outages; field impact; utility endorsement. No consumer series is ever assigned to a DT ID, real or synthetic | Registered |

## 4. Track P audit, run and result reports

- **Audit report:** not run. There are no files to audit.
- **Run report:** not run.
- **Result:** none. Registered reading (`05` C2): Track S `NOT_SHOWN_S2_PASS`, Track P `NOT_OBTAINED` →
  "The real-data answer is not known: no ESMI file has been audited and run. Nothing beyond the synthetic method
  evidence may be claimed." Product: event-history and data-quality workbench. Caveats: S-1, S-3 and S-5, as in
  `05` C2.
- **What the method has been tested on instead:** SYNTHETIC files in the ESMI layout, including a sandboxed
  `esmi-audit` → `esmi-confirm` run (`tests/test_di_pit.py`). Those runs are method tests, never a result.

## 5. Product-direction decision (mission §8)

Scored on present evidence. "Shown" means shown by a registered test; nothing here is a field result.

| Criterion | 1 Event-history inspection-priority workbench | 2 Consumer-premise voltage intelligence | 3 Predictive distribution reliability (asset-linked) | 4 Renewable-gap-specific local intelligence | 5 Evidence and data-quality workbench | 6 No-go on the current differentiator |
|---|---|---|---|---|---|---|
| Challenge 03 fit | Evening reliability, LT inspection priority | Same, if Track P supports it | Strongest fit, if data existed | Direct fit in wording | Supports the others | — |
| User and decision | O&M engineer: K extra inspections a week (`05` A1, PROPOSED) | Same | Same, at DT/feeder | Same | Engineer and data owner: what can be trusted | — |
| Problem evidence | MSLDC evening shortfall tables (REAL PUBLIC DATA, statewide); local link not shown | Same | Same | Statewide only | Same | — |
| Data validity | Needs the utility's own event history (Track D, not obtained) | ESMI is consumer-socket, volunteer, 2014–2019 | No asset-linked public data found | IEX prices are all-India | Works on any of these | — |
| Incremental value | It is the baseline; no gain to show | **Not shown**: Track S S-1 INCONCLUSIVE; Track P not run | None tested | **Not shown**: S-3a FAIL | Not a predictive claim | — |
| Lead time | Weekly cadence | Weekly cadence (`07` §1: not earlier) | — | — | — | — |
| False alerts and misses | As event history | Synthetic only (`07` §6) | — | — | — | — |
| Actionability | A list, abstention, reason codes (built, SYNTHETIC demo) | Same list with voltage reasons | — | — | Quality flags, exclusions, mapping checks (built) | — |
| Cost and payer | Payer unknown (`09`) | Same | Same | Same | Same | — |
| Deployment and O&M | Runs locally; no integration | Needs smart-meter voltage with permission | Needs utility asset data | — | Runs locally | — |
| Safety and privacy | Advisory only; no command | Consumer data needs consent (`12` §8) | Same | — | Same | — |
| Differentiation | Low on its own | High, if shown | High, if shown | Abandoned (S-3a) | Moderate: honest abstention and evidence trail | — |
| Limitations | No real-data result | Track P gate | No data | Value not shown | Not predictive | — |
| **Decision** | **Chosen, with 5** | **Gated on Track P** (`05` C2) | **Not possible now** | **No-go** (S-3a) | **Chosen, with 1** | **Applies to predictive claims now**: no predictive claim is made until Track P is "Supported" |

**Decision (PROPOSED):** an event-history inspection-priority and data-quality workbench (options 1 and 5), as
`07` §14 recommended. The voltage layer stays a research path, gated on Track P under `05` C2. The predictive branding
is not kept: the product is described as an inspection-priority list, and `/earlywarning` stays a route name only.

## 6. The `/earlywarning` workbench

Unchanged in substance. Its Track P line now says the two registrations are made and the owner's download comes next
(`api.py`, `EarlyWarningView.tsx`). It still shows every item mission §9 asks for, on a SYNTHETIC world, with the
SYNTHETIC, PROPOSED and REAL PUBLIC DATA labels (`08` §7). No Track P view exists, because no Track P result exists;
none is added until one is published.
