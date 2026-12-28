# 00 — Current-state reconnaissance (Phase 2 prototype mission, Gate 0)

_Written 2026-12-22, before any code change on this branch. Everything UrjaSetu computes is a simulation; nothing in
this repository is a field measurement._

## 1. Repository, branch and worktree

| Item | Observed (2026-12-22) | How verified |
|---|---|---|
| Starting branch | `research/urjasetu-deep-research-2026-12` @ `6573e5649e513657d8bb6f240f46aadd8c44400e`, clean, equal to its remote | `git status --short --branch` |
| Ancestry | `9c58b8e` (Stage 5M closeout, `feature/ws01-ws02-measurement-provenance`) is the direct parent of `6573e56`; the research commit adds only `docs/research/**` (12 files) | `git merge-base --is-ancestor`, `git show --stat` |
| Implementation branch created | `feature/phase2-grid-flexibility-prototype` from `6573e56` (= Stage 5M engineering + research docs, linear history; no merge, no rebase) | `git switch -c` in a clean tree |
| Authoritative engineering baseline | `9c58b8e` code, carried unchanged by `6573e56` | diff `9c58b8e..6573e56` touches `docs/research/` only |
| Python environment | `.venv` created in this worktree with `make setup` (Python 3.12.13, pinned wheels); package installed editable **from this worktree** (`src/urjasetu/__init__.py` path checked) | `python -c "import urjasetu"` |
| Baseline test run | `pytest` default selection: 1,010 collected, suite passed (`-x`, 3 min 25 s) | run on 2026-12-22 |

Decision: implement on the new branch; never commit to `main`, release or research branches; no merge without the
owner's approval.

## 2. Architecture and runnable entry points (unchanged from Stage 5M)

- **Scenario lab** `src/urjasetu/lab/` — synthetic 4 DT × 100-home feeder, 30-day season, 15-min blocks; paired baseline
  vs UrjaSetu on common random numbers; forecast, dispatch (EP-1…EP-4 evening load substitution), eligibility,
  independent gate, ledgers, fairness, economics, S01–S11 safety measurement, provenance, canonical environment.
  CLI `urjasetu run|benchmark|suite`; API `/api/lab/*`.
- **Real-data pipeline** `src/urjasetu/` — LightGBM feeder forecast, IEX price stress, ESMI outage risk, dispatch, gate,
  closed-loop 40-home simulated fleet, reliability replay, feeder twin (pandapower, assumed network), settlement,
  notifications (Exotel, mock-tested). API `/api/*`, console `/console/`.
- **Server** `urjasetu.server` (FastAPI, 127.0.0.1, no auth): `/`, `/app` (React 19 simulator, 11 views), `/console/`.
- **Output protection** `lab/safe_io.py`: no writer may touch `docs/`, `submission/`, `scripts/`, `web/src`, … ;
  new results go to `runs/<kind>/<UTC>-<hex>/` with SHA-256 manifests.

## 3. Capability status (code and tests decide; documents do not)

| Capability | Status | Evidence |
|---|---|---|
| Paired synthetic feeder simulation, EP-1…EP-4 substitution | Implemented + tested (SIMULATED, SYNTHETIC) | `lab/engine.py`, `tests/lab/*` |
| Independent safety gates (lab, pipeline) | Implemented + tested (software only) | `lab/safety.py`, `safety_gate.py`, `scripts/demo_safety_gate.py` |
| Restoration stagger (EP-3 hold, EP-4 ramp) and solar-window deferral flag | Implemented as **side features of the substitution engine**; deferral off by default; **never ablated** | `lab/engine.py` §5b, `DispatchConfig.ep4_charge_defer_to_solar` |
| Renewable intermittency | **Scalar daily AR(1) "renewable index"** that only sets evening shortfall depth; no PV, wind, demand-supply balance, net load, surplus or deficit windows | `lab/synth.py` `make_world` |
| Technical losses | **Not modelled** in the lab; pipeline feeder twin (assumed network) showed losses *rising* under the default dispatch (teammate review, not re-run here) | code search; `HACKATHON_JUDGE_REVIEW.md` §P0-4 |
| Forecasting | Implemented + tested on synthetic (lab) and eMARC (pipeline, when prepared) | `lab/forecast.py`, `forecast.py` |
| Real datasets (eMARC, ESMI, IEX) | **Not present on this machine** (`data/` empty in both checkouts); preparation scripts exist | `ls data` |
| Phone/SMS flow | Mocked (faked Exotel); no real call or text | `telephony.py`, tests |
| Device/OEM/DISCOM interface | None | code search (no Modbus/MQTT/serial/OEM client) |
| Authentication, hosting | None; local-only server | `server.py` |
| Economics | Implemented; resource value negative in all 200 called-home seeds (discharge-based) | `lab/economics.py`, benchmark |

## 4. Preserved records (must not be altered)

- Historical v1 benchmark `docs/results/benchmark.json` (SHA-256 `d681869f…`): 85/92/33 verdicts, 7,670.25 h.
- Canonical v2 benchmark archive `evidence/stage4-ws01-ws02/stage5l-canonical-benchmark/…` (SHA-256 `d4a26d74…`):
  85/94/31, 7,879.50 h, 11,285 kWh, 78 S01 / 364 S02 / 423 distinct violating events.
- **Burned seeds:** 20261121–20261130 (benchmark), 20261201–20261230 (external playbook "fresh seeds", SC-10). Neither
  range may support a new confirmatory claim.
- Lab fingerprints: every `*.py` under `src/urjasetu/lab/` must belong to a fingerprint set and enters `run_id`.
  **Consequence for this mission:** new engine code lives in a new package (`src/urjasetu/flex/`) so historical run
  identities, benchmarks and regression tiers are untouched.

## 5. Official sources re-checked on 2026-12-22

| Source | Result |
|---|---|
| https://www.yuvayodhatech.com/challenges | Challenge 03 goals, deliverables and illustrative ideas match `problem_statement.md`. No Phase 2 dates on the page |
| https://www.yuvayodhatech.com/faq | First-evaluation weights 20/20/25/20/15; reasons teams did not progress (incomplete/placeholder content, weak alignment, undefined concept, gaps in measurable impact, cost realism, architecture, substantiated sustainability). No Phase 2 rubric, deck limit, video or repository rules on the page |
| https://www.yuvayodhatech.com/terms | Warranty: "not to submit code containing unauthorized AI-generated content or plagiarized material"; participants keep IP; sponsor licence for evaluation/promotion/recruitment; top-10 finalists present in Bengaluru |
| Phase 2 form | Taken from the owner's screenshots as reproduced in the mission brief: **20 fields, 14 mandatory, 6 optional** |

## 6. Primary data source re-verified: MSLDC September 2026 System Overview Report

Downloaded 2026-12-22 from `https://mahasldc.in/assets/shared/reports/System_Overview_Report2.pdf`
(1,750,152 bytes, SHA-256 `34b6cd6848839d221de84db333a485b01d42ed47d206d15c7edec9550b885f8b`), read page by page.
Figures used by this prototype (page/table in brackets):

| Figure | Value |
|---|---|
| State demand, Sep 2026 average / max / min [§2.2, T2.1] | 26,383 MW / 30,724 MW (28 Sep 16:00) / 22,417 MW (15 Sep 03:00) |
| MSEDCL max / min / avg energy [T2.2] | 26,414 MW (12 Sep 11:00) / 19,274 MW (25 Sep 14:00) / 541.10 MU/day |
| Solar hourly max, month energy [T2.5] | 5,643 MW; 944 MU |
| Wind hourly max / min, month energy [T2.5] | 3,233 MW / 70 MW; 689 MU |
| Load curtailment [T1.1, §3.4] | 17 days, 29 events, 43.368 MU |
| Curtailment by period [T3.5] | Evening non-solar 18:30–24:00: 14 events, 26.20 MU, avg 612 MW, max 1,320 MW · Night/morning non-solar: 14 events, 17.10 MU, avg 491 MW, max 1,275 MW · Solar hours: 1 event, 0.10 MU |
| MSEDCL evening shortfall 18:00–20:00 [T3.8, T3.9] | short in 64% of blocks (154 of 240), average when short 554 MW, worst block 1,645 MW |
| MSEDCL evening reserve [§3.7] | 46 MW average vs ~550 MW shortfall; < 10 MW in 93% of evening blocks |
| Thermal unavailable, non-solar [§3.6] | 4,074 MW average (25% of 16,168 MW ex-bus) |
| Solar curtailment [§3.5, T3.7] | 4 days, 6.04 MU, peak 1,673 MW (25 Sep); 3 events "to control heavy underdrawal" (5.90 MU = 97.7%), 1 for line overloading |
| Daily lowest frequency [§3.1] | 48% of daily minima between 17:00 and 19:59 |

**Source conflict resolved (SC-17, new):** §3.4 narrative states curtailment was "53% … evening non-solar, 29% between
00:00 and 06:15, and 18% in solar hours". Table 3.5's "Share" column (48.28 / 48.28 / 3.45%) is the share of **events**
(14/29, 14/29, 1/29). Its energy column (26.20 / 17.10 / 0.10 MU) gives **60.4% / 39.4% / 0.2% of curtailed energy**.
The narrative's 53/29/18 matches neither column. This prototype uses Table 3.5 only and never quotes "53%". The
table-supported statement is: **about 99.8% of curtailed energy in September 2026 fell outside solar hours, and about
39% of it fell in the night/early-morning non-solar window, not the evening.** That second fact matters for design: a
battery recharge moved from the evening into the night is not safe from curtailment; only the solar window is.

## 7. Gaps between implementation, research recommendation, Challenge 03 and the Phase 2 form

| # | Gap | Severity | Where addressed |
|---|---|---|---|
| G-1 | No time-resolved renewable / net-load / deficit model; the intermittency link is asserted, not modelled | P0 | New `flex.context` (this branch) |
| G-2 | Charging coordination (stagger, solar window) never ablated; mixed into the substitution engine | P0 | New `flex` engine with separate policy arms |
| G-3 | Headline metric not restricted to intermittency windows | P0 | Primary KPI defined on deficit windows (protocol) |
| G-4 | Technical losses not modelled in the lab | P1 | Loss proxy in `flex.feeder` (stated simplification) |
| G-5 | Discharge economics negative everywhere; no positive, assumption-explicit configuration | P0 | `flex.economics` value-stream separation |
| G-6 | Inclusion: benefit to non-inverter (low-income) homes never separated | P1 | By-segment and by-ownership KPIs |
| G-7 | No architecture diagram with energy and money flows; no household service blueprint | P1 | `docs/prototype/05_ARCHITECTURE…` |
| G-10 | Real datasets absent here; teammate's real-data reruns (backup-first finding, 84% coverage, AUC 0.83) are **unverified** in this checkout | P1 | Labelled as unverified; not used as evidence |

## 8. Conflicts or unknowns that could change product direction

1. **KT-1 OEM charge control** — no public interface; the coordinated-charging arm needs it. Fallback must work without it.
2. **KT-3 fleet size** — Maharashtra semi-urban/rural inverter ownership < 5% (Prayas 2019); urban unknown. The effect
   must be reported as a function of enrolled share, not at one assumed share.
3. **Curtailment allocation** — whether a feeder group's own demand reduction reduces *its* shedding (quota with DR
   credit) or not (fixed roster) decides whether the local reliability channel exists at all. Both are modelled.
4. **Teammate's judge review** recommends pivoting to backup-first resilience on real-data evidence that cannot be
   reproduced here. It is treated as a hypothesis and included as an advisory arm, not as evidence.
5. **Prototype-stage rubric** unknown; first-phase weights used as the best available proxy.
