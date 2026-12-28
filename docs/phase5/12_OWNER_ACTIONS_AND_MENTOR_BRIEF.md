# 12 — The real-data test, step by step, and questions for a utility engineer (Phase 5)

_This document belongs to an earlier product, the inspection-priority workbench. In this public copy it holds only what the software and the
protocol refer to: the steps of the real-data test (Track P), the questions for a utility engineer and a template for consent. Sections 3 to 6, 9
and 10 were the team's own administration and are left out. Section numbers are unchanged. "The owner" is the project team._

**Where Phase 5 stands:**
- **Track S.** The protocol-v5 Track S holdout ran once on synthetic known truth. Verdict: **"Not shown"**. S-1 was
  INCONCLUSIVE (4.8 extra finds per 100 inspections against a registered 5), S-3a FAILED (the gap input adds
  nothing), and S-5 FAILED. The S-5 FAIL matches the no-label null, so it is not evidence of leakage, but S-5 cannot
  show that no input leaks either (`07` §1, §3, §10).
- **Track P.** The real-data test on Prayas ESMI is frozen under the same fingerprint and waits for the owner's
  download (§1). Before it runs, a point-in-time fix to its minute path and the reading of its result must be
  registered (P5-16, P5-17; §1 step 0). Both are now registered in `05` Part C (2026-12-24). Until Track P runs,
  nothing beyond the synthetic method evidence may be claimed.
- **Recommended direction** (PROPOSED): a history-first evening-reliability evidence workbench, with the predictive
  layer gated on Track P (`07` §14).

## 1. Track P: the owner's steps (P5-05, P5-06)

Track P runs **once**. Read every step before starting, because the optional IEX file (step 3) can only be included
in that one run.

0. **First, two registrations (P5-16, P5-17), before any ESMI file is opened.** The independent red team found both
   (`11` §5).
   - **The point-in-time fix (P5-16).** The frozen minute path classifies each no-supply run by its full length and
     credits it to the day it starts, so day D's all-hours counts and quality flags can use minutes of D + 1 (`07`
     §13). The fix cuts runs at the end of D for each as_of. It changes frozen code, so it needs:
     - an erratum in `05`, registered before the change;
     - the change itself, with a new engine fingerprint registered in `05` Part B, which `esmi-confirm` checks;
     - a test that changes only minutes after D and checks that no decision input moves.
   - **The reading (P5-17).** `05` A15 reads Track P only when the Track S verdict holds or S-2 fails. The verdict is
     "Not shown" and S-2 passed. Register what a P-1 PASS, INCONCLUSIVE and FAIL would each mean in this case.
   - Commit and push both before step 1. Neither may use any ESMI file.
   - **Done (2026-12-24), without any ESMI file:** `05` Part C registers erratum E3 (the fix, as a new Track P
     engine di-5.0.1, `di/pit.py`, with its fingerprint in Part C rather than Part B, so that Part B stays word for
     word), amendment A15b (the reading of every outcome, `di/interpret.py`) and an audit quality gate (C3). It is
     on the research branch `research/phase5-track-p-validation`. Merging it is the owner's decision.
1. **Download ESMI v2.0** (`doi:10.7910/DVN/CLLZZM`, https://doi.org/10.7910/DVN/CLLZZM) from Harvard Dataverse in
   your own browser.
   - Fill in the guestbook yourself, if Dataverse shows one, and read the terms. The dataset text allows "any
     non-commercial, academic and research purpose", with the source acknowledged, and Prayas asks to be told of
     publications (`03` §3.1).
   - Where Dataverse offers a choice, take the **archival (tab-delimited)** format. The audit checks the 14 archival
     sizes registered in `03` §3.1 and refuses anything else.
   - The archival download is about 2.2 GB. Nothing is paid.
2. **Put the files in `dataverse_files/`** at the repository root. The folder is git-ignored, so the data never
   enters Git.
   - Do not edit, rename inside or re-save any file.
   - File names do not matter: files are identified by their header and size.
   - A Dataverse `MANIFEST.TXT` can stay.
3. **Optional: the IEX day-ahead price workbook**, the public-data proxy for evening system stress.
   - Its link is behind a bot check, so save it by hand into `data/iex/raw/` (git-ignored).
   - It is checked against the registered SHA-256 (`03` §3.4).
   - Its site terms allow personal, non-commercial use (`03` §3.4).
   - If you skip it, Track P runs without the gap proxy, and MG, Full, HG-LR and G-LR are not reported (`05` A14).
4. **Audit, which computes no result:**
   ```bash
   make di-esmi-audit
   ```
   - With the IEX file, run `.venv/bin/python -m urjasetu.di.cli esmi-audit --dataset-version 2.0 --iex
     data/iex/raw/<file>` instead.
   - Open `runs/di-esmi-audit/<UTC>-<hex>/audit.json`. The verdict must start with "OK". If it says REFUSED, stop and
     keep the audit file: the download does not match the registered identity.
5. **The one confirmatory run**, from a clean tree, with no uncommitted change:
   ```bash
   make di-esmi-confirm
   ```
   - With the IEX file, run `.venv/bin/python -m urjasetu.di.cli esmi-confirm --confirm-track-p --iex
     data/iex/raw/<file>` instead.
   - It refuses on a dirty tree, on a changed engine, without a matching audit, or if a run already exists. Never
     try to run it twice.
6. **Publish the slim summary**, which holds aggregates only and no location names:
   ```bash
   .venv/bin/python -m urjasetu.di.cli publish runs/di-track-p/<UTC>-<hex> --purpose track-p > docs/phase5/results/di_track_p_summary.json
   ```
   Then commit it on the Phase 5 branch. `07` §13 says how to read P-1, P-2 and P-3. Report the verdict exactly as the
   run gives it, with every FAIL. **Do not change any threshold, rule or text in `05` because of the result.**
7. **Optional, not needed for protocol-v5:** the CEEW smart-meter data (`03` §3.2) is not part of any registered
   test. Using it would need a new protocol registered before the data is opened.

## 2. Steps of the real-data test

| ID | Action | Where | How | Feeds |
|---|---|---|---|---|
| P5-05 | Run Track P | §1 | Steps 1–6, only after P5-16 and P5-17 (step 0) | `07` §13 |
| P5-06 | Optional: save the IEX workbook before Track P | §1 step 3 | Only before P5-05's single run | Gap proxy in Track P |
| P5-07 | Optional: the CEEW data | §1 step 7 | Not needed now | — |
| P5-16 | Authorise the registered point-in-time fix to the ESMI minute path: erratum, code change, new fingerprint and a minute-level test | §1 step 0; `07` §13; `11` §5 finding 15 | Decide, then have it done and pushed before any ESMI file is opened. It changes frozen code, so it is registered first. **Done on `research/phase5-track-p-validation` (`05` Part C, E3); merging is the owner's decision** | P5-05 |
| P5-17 | Register how a Track P result is read when Track S is "Not shown" and S-2 passed | §1 step 0; `07` §13; `05` A15 | Write the reading of each P-1 verdict into `05` as an erratum before the run. **Done (`05` Part C, A15b, every combination)** | P5-05 |

## 7. Questions for a utility engineer (P5-09)

**Questions** (the answers that would change the decision):
1. Is "which few premises or DTs to inspect pre-emptively each week" a real decision in an MSEDCL O&M subdivision?
   Who makes it, how often, and with what budget? Is about 5% of supply points a week realistic?
2. Which records exist per DT or LT section (complaints, fuse-off calls, trips, failures)? Are they linked to the
   right DT, and how complete are they?
3. Are smart-meter voltage and power-off/on events available to a subdivision today? With what delay, and how good
   is the consumer-to-DT mapping?
4. How are load-shedding and under-frequency interruptions told apart from faults in the records? Would separating
   them help an engineer?
5. When a preventive inspection finds something, what is recorded? Is there a finding category we could use as a
   label?
6. What would make an engineer reject a weekly list like this? What would make them use it?
7. What integration and cyber-security rules would a pilot have to meet (ADMS, MDMS, GIS)?
8. Is there an anonymised or aggregated extract that could be shared for a retrospective study, and through whom?

Answers shape the next protocol. They never change a registered result.

## 8. Consent and notice template (P5-15; PROPOSED, for review by the utility and counsel)

_Phase 5 uses no consumer data, and no study with consumers is planned. This template exists so that any future
consumer-linked use starts from a reviewed notice. It is not legal advice._

> **Notice: use of electricity-supply data for network maintenance research**
>
> [Utility name] is the data fiduciary for the meter and supply data described here.
>
> - **Purpose:** to study whether supply-quality records can help plan preventive maintenance of the local
>   low-voltage network. No decision about any individual consumer is made from this study.
> - **Data used:** [list, for example daily minutes without supply and of low voltage per meter, aggregated to the
>   transformer]. Not used: names, contact details, addresses, payments or consumption for billing.
> - **Who processes it:** [processor name], only on [utility]'s written instructions.
> - **Retention:** until [date], then deleted. Results are published only in aggregate, with no group smaller than
>   [minimum count].
> - **Your choices:** [how to ask a question, withdraw where consent is the basis, or raise a grievance, with the
>   utility's contact].
> - **Exclusions:** premises flagged as medical or critical-care, and anyone who has opted out, are excluded from any
>   study involving an action at the premises. This study involves no such action.
