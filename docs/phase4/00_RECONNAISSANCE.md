# 00 — Reconnaissance (Gate 0)

_Checked on 2026-12-23, before any Phase 4 code was written. Nobody outside the team was contacted. Downloaded files
were kept outside the repository and read as data only._

## 1. Repository baseline

| Item | State found |
|---|---|
| Base commit | `ec029d8094df52941d8938a0bde1e07ae539ca2f` on `feature/phase3-viability-rescue`. The tree was clean, and the remote tip was identical |
| Phase 4 branch | `feature/phase4-transformer-prioritisation`, created from that commit. It did not exist locally or on the remote |
| CI | Run 51255765447 on `ec029d8` passed all three jobs. pytest on Linux gave 1127 passed and 2 skipped. On the reference Mac it gives 1128 passed and 1 skipped, out of 1129 |

## 2. What Phase 3 hands over

- **Verdict.** Every household-advisory arm and operator support failed gate-v3 in a one-time holdout. No household
  reliability claim is made (`docs/phase3/03_RESULTS.md`).
- **Mechanisms that carry over:**
  - Trips followed transformer rating, so they are a capacity problem.
  - A whole-DT trip threshold overstated benefits. MSEDCL's specification protects each outgoing circuit and phase
    separately.
  - Restoring supply into an unresolved overload causes repeat trips.
  - Shedding by a fixed roster is exogenous, and nothing at household level changes it.
- **Frozen code.** Phase 4 must not change it:
  - v1 `src/urjasetu/flex/`, fingerprint `1a7692718da31eec`;
  - v2 `src/urjasetu/flex2/`, fingerprint `b7b2498206a6416b`;
  - flex-3.0's registered modules, fingerprint `aadfbfd85092ec8a`.
- **Phase 3's proposal** (`03` §6–§7). Phase 3 proposed this direction as an untested hypothesis, with criteria AC-1…AC-8.
  Phase 4 does not inherit their thresholds (1%, ₹50). It derives its own in `02_PROTOCOL_V1.md`.

## 3. Official challenge (re-opened 2026-12-23)

- **Challenge 03, "Grid Reliability — Renewable Intermittency".**
  - Asks for affordable, neighbourhood-scale flexibility that keeps power available when renewable supply falls
    short.
  - Solutions should stay local and manageable, be affordable for low-income urban and peri-urban communities, and
    support the DISCOM with data, forecasts or demand-response signals.
  - Its illustrative areas include DISCOM-facing analytics dashboards that predict feeder stress, identify voltage
    violations and recommend local actions.
  - The problem statement stresses tools that work without major capital investment in grid reinforcement.
- **Deliverables listed:**
  - a write-up;
  - an architecture showing data, energy and money flows;
  - UX, process or data and model artefacts;
  - an optional software prototype or simulation (no hardware expected);
  - a measurable reliability improvement during intermittency windows against a defined baseline;
  - an ownership and O&M model with unit economics.

## 4. Primary sources re-opened

The SHA-256 prefixes are of the downloaded files. Both MSEDCL PDFs are byte-identical to the Phase 3 copies.

| Source | Version, scope | What Phase 4 uses | What it does not show | SHA-256 |
|---|---|---|---|---|
| MSEDCL maintenance circular, "Maintenance schedule for Transformers of capacities less than 1000 KVA" | CE(Dist)/D-III. The number and date are illegible in the scan; the file name says 27.7.16. It follows Office Note 1154 of 01.06.2016 | Quarterly: measure the feeders' load (amps) in peak hours; if unbalanced, balance it; "If found overloaded & new transformer, divert load or augment transformer". Quarterly LT and far-end voltage. Monthly oil, connections and fuses. Results go into ERP | Current practice in 2026, who decides, or how sites are chosen. It is a documented reference, not proof of practice | `de2b50e2d4aa54d8` |
| MSEDCL spec MMC:MSC/DB/01/2018 (page footer MMC:MSC/LTDB/01/2018): LT distribution box with MCCBs, urban areas | 433 V, 3-phase 4-wire boxes for 63, 100 and 200 kVA DTs | Full-load current 84, 133 and 270 A. Outgoing circuits: 2, 2 and 3. Incoming HRC fuse links 100, 160 and 315 A. One single-pole MCCB per phase per circuit, fixed setting 60, 90 and 120 A. Clause 7.2 trip times by multiple of setting, at 50 °C | What is installed at any site, or how often protection is bypassed. The fuse class is not stated (gG assumed) | `6b1eaa063ac811b6` |
| MSEDCL CSP DT spec (2011) | 63 and 100 kVA self-protected DTs | The breaker is thermally coordinated with the transformer, and an overload lamp latches | No trip curve: the bidder supplies it. **CSP DTs get no trip model in Phase 4** | `58063dc161367a98` |
| IS 13703 (Part 1):1993 = IEC 269-1 (1986), Table II, from law.resource.org | gG fuse links | Non-fusing current 1.25 In and fusing current 1.6 In. Conventional time 2 h for 63 < In ≤ 160 A, 3 h for 160 < In ≤ 400 A | The full time-current curve between those points | `ed5c2f0e94833e1c` |
| MSEDCL Cost Data 2024-25: Activity Rates and Bill of Quantity (supplier pages) | ₹ lakh, DPR amount and tender cost. Units checked: item 1203 totals ₹4,85,008 / ₹3,44,541 in the BoQ and 4.850 / 3.445 in Activity Rates | 11/0.4 kV augmentation 63→100 kVA 3.301 / 2.345 and 100→200 kVA 5.906 / 4.196. A new 63 kVA centre costs 4.118 / 2.925. Three-phase LT line costs 4.691 / 3.332 per km (item 1401: 20 poles) | Labour-only jobs such as phase balancing: no item exists. Field crew cost per visit | `fcb1b45e463ae8d6`, `70b578c80eb34358` |
| MERC Supply Code and SoP Regulations 2021 (MSEDCL CC 336), checked in Phase 3 | Urban restoration standards | Fuse-off call 3 h, line breakdown 4 h, DT and switchgear failure 18 h. ₹50 per hour of delay for an LT consumer | Which standard covers a DT-side MCCB or fuse operating, or actual restoration times | (Phase 3 copy) |
| MSLDC September 2026 summary statistics, already in `flex/context.py` | Eleven monthly statistics | They calibrate the synthetic system context: MSEDCL was short in 64% of 18:00–20:00 blocks, and load was curtailed on 17 of 30 days | Any hourly trace, or any feeder or DT loading | (in repository) |
| Research branch `docs/research/02` | Secondary compilation | Says no public DT loading data exists, and that 18.5 lakh DT smart meters were installed under RDSS nationally by 30 June 2026 | Maharashtra DT-meter coverage, latency or access | (in repository) |

## 5. Seed audit

- **Method:**
  - `git grep` for any six-digit number 96xxxx, on all 32 local and remote refs;
  - a search of every run output under `runs/`.
- **Result:**
  - No tracked file on any ref contains one.
  - In `runs/`, the only match is a digit fragment (966405) inside a v1 manifest.
  - Phase 3's proposed ranges 961001–961040 (development) and 969001–969060 (holdout) are unused, and Phase 4
    adopts them.
  - It also registers 965001–965010 for demonstrations and the user interface, never for a gate.
  - It registers 960001–960010 to calibrate the world's load level on no-action outcomes only, before
    development (`02_PROTOCOL_V1.md` A2.4). The whole 96xxxx space was searched, so this range is also unused.

## 6. Unknowns that shape the design

1. **No DT loading data.** There is no MSEDCL fleet distribution of DT loading, phase imbalance, customers per DT or
   growth. The population is synthetic and labelled as such.
2. **Installed protection** may differ from the specification, or be bypassed (Phase 3 `04` §8).
3. **Restoration time** after an MCCB or fuse operates on the DT side is unknown. The MERC standards bound it only
   loosely.
4. **Cold-load pickup** at restoration has no Indian measurement.
5. **Unsourced field costs.** Field-visit and phase-balancing costs have no source, and neither does the
   availability of LT ties between neighbouring DTs.
6. **Data access.** DT-meter coverage, latency and access in Maharashtra, and the payer, are unknown.

## 7. Decisions taken at Gate 0

- **Code layout.** Phase 4 code goes in a new package, `src/urjasetu/flex4/` (engine `flex-4.0`). It imports the
  frozen v1 context generator and the v2 calibrated parameters read-only, and edits no frozen module.
- **CSP DTs.** The trip model covers only the spec-backed urban LT distribution box. CSP DTs are out of scope for
  trip modelling (§4).
- **Size: one synthetic urban subdivision of 120 DTs** on six 11 kV feeders, instead of Phase 3's suggested 200:
  - **Coherence.** Each DT has named neighbours on the same feeder, so a load transfer can be checked against a
    specific receiving DT. The feeders map onto shedding groups.
  - **Metrics.** 120 is large enough for top-K metrics with a crew budget of K = 12 visits (10%).
  - **Sample size.** Each seed is one subdivision, so the holdout's 60 seeds give 60 independent subdivisions.
