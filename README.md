<h1 align="center">UrjaSetu</h1>

<p align="center"><b>Turning existing household inverter batteries into coordinated neighbourhood grid flexibility.</b></p>

<p align="center">
Yuva Yodha Energy Tech Hackathon 2026 &nbsp;·&nbsp; Challenge 03: Grid Reliability and Renewable Intermittency &nbsp;·&nbsp; Prototype v1.1
</p>

<p align="center">
<a href="submission/final_pitch_deck/final_candidate/UrjaSetu_Final_Round_Pitch_Deck_Final_Candidate.pdf">Pitch deck (PDF)</a> &nbsp;·&nbsp;
<a href="#installation-and-quick-start">Run the demo</a> &nbsp;·&nbsp;
<a href="#demonstrated-results">Results</a> &nbsp;·&nbsp;
<a href="#architecture-and-data-flow">Architecture</a> &nbsp;·&nbsp;
<a href="docs/README.md">All documents</a>
</p>

UrjaSetu is a neighbourhood-level coordination platform that simulates how existing household inverter batteries can reduce grid import
during local evening stress, while respecting each family's backup reserve and the limits of the street transformer.

![The UrjaSetu front page: a simulated evening on a street of 40 homes, with one home running its inverter circuit from its own battery](docs/assets/readme/01_street.webp)

> **What this is.** A working software prototype, tested in simulation. The forecasting, planning, safety, grid-check and accounting code is
> real. The homes, batteries, answers and payments are simulated. It is not a deployed virtual power plant, and no device, household or
> electricity company is connected.

**At a glance**, all in simulation on a 40-home street:

| 7.9% | 38 | 94% | 0 kWh |
| :---: | :---: | :---: | :---: |
| less evening shortage over 200 evenings, battery refill included | independent safety rules, checked at planning and again at the start | less phase overload from our own events with the grid check than without it, over 93 evenings | exported to the grid, by design |

## The problem

- **Solar fades when homes need power most.** In April and May 2026 India's grid fell short at its peak outside solar hours on 36 of 61 days,
  against 6 days in solar hours ([EAC-PM Working Paper 53](https://eacpm.gov.in/wp-content/uploads/2026/07/2026.07.03_Working_Paper_Current.pdf)).
- **The evening strain is also local.** All the homes behind one transformer peak at the same time.
- **Some flexibility may already be there.** Many homes own an inverter battery that waits, alone, for the next power cut.
- **The missing piece is coordination.** Somebody has to know which batteries can help, ask the family, keep their backup safe, choose the time,
  and make sure that refilling the batteries does not overload the same transformer an hour later.

Inverter ownership differs widely between states, so this is a case for some neighbourhoods, not for all of India
([sources and their limits](submission/final_submission/SOURCE_REGISTER.md)).

## The core idea

| On an ordinary evening | During an UrjaSetu event |
| --- | --- |
| The grid supplies the whole home | The family has agreed to help, for 30 to 120 minutes |
| The battery stays full and waits for a power cut | Its own battery runs its own backed-up circuit: lights, fans, a socket |
| | The rest of the home stays on the grid, and the street needs less power |
| | At least half the charge and two hours of backup are kept in every plan |

**No grid export. No physical battery pooling. Each household battery supports only its own home's backed-up circuits.** What is shared is
the coordination, not the electricity. A family can always say no, and silence counts as no.

## Five stages

```mermaid
flowchart TB
  subgraph SW["UrjaSetu software: information and checks"]
    direction LR
    S["<b>1. SENSE</b><br/>charge, health,<br/>load, age of reading"]
    F["<b>2. FORECAST</b><br/>when, how long<br/>and how much is short"]
    D["<b>3. DECIDE</b><br/>which homes, when,<br/>and a reason for each"]
    C{"<b>CHECKS</b><br/>38 safety rules,<br/>then every phase"}
    A["<b>4. ACT</b><br/>ask the family,<br/>start, stop"]
    L["<b>5. SETTLE</b><br/>energy, refill,<br/>wear, money"]
    S --> F --> D --> C -->|passed| A --> L
    C -->|"home held back"| D
  end
  subgraph ST["One home that said yes: electricity (simulated)"]
    direction LR
    G["Grid supply"]
    T["Street<br/>transformer"]
    R["Rest of the house"]
    B["Its own<br/>inverter battery"]
    K["Its own<br/>backed-up circuit"]
    G ==> T ==> R
    B ==>|"during the event"| K
    T ==>|"refill, later"| B
  end
  SW -->|"start and stop"| ST
  ST -->|"readings"| SW
  SW -.->|"credit to the family, calculated only"| ST

  classDef stage fill:#1d6b52,stroke:#124635,color:#ffffff
  classDef check fill:#fbe3df,stroke:#a8322a,color:#5c1610
  classDef power fill:#fdf1dc,stroke:#b86e00,color:#3d2600
  class S,F,D,A,L stage
  class C check
  class G,T,R,B,K power
  linkStyle 0,1,2,4,10,11 stroke:#1d6b52,stroke-width:2px
  linkStyle 3,5 stroke:#a8322a,stroke-width:2px
  linkStyle 6,7,8,9 stroke:#b86e00,stroke-width:4px
  linkStyle 12 stroke:#5b4a9c,stroke-width:2px
```

**How to read it:** green lines are information, thick orange lines are electricity, red marks a safety check, and the dotted purple line is money.

| Stage | What it does |
| --- | --- |
| **Sense** | Keeps one record for each home: charge, battery health, backed-up load, reserve and the age of the reading. Missing data means the home is not asked |
| **Forecast** | Predicts demand, solar and supply for every quarter hour, with a likely range. Five methods compete on past days and the most accurate one is used |
| **Decide** | Picks homes, times and a reason for every yes and no. A separate program then tests 38 safety rules, and a grid check tests each battery's refill on its transformer phase |
| **Act** | Sends the request, records the answers and runs the event. **Simulated only** |
| **Settle** | Compares the evening with and without the event: energy given, refill, battery wear, money, and a record that shows any later change |

## The prototype

These are screens of the released v1.1 software on its typical demonstration evening, cropped but not retouched.

| Forecast | Eligibility |
| --- | --- |
| ![Forecast page: demand is expected to pass the power available from 18:45 to 20:15](docs/assets/readme/02_forecast.webp) | ![Homes page: charge, load and the age of the reading for each home, with the reason why it can or cannot help](docs/assets/readme/03_eligibility.webp) |
| Demand passes the available power from 18:45 to 20:15, with a likely range around the forecast. | Each home with its charge, the reserve it must keep, and the reason why it can or cannot help. |

| Battery safety | Transformer phase check |
| --- | --- |
| ![Safety check: 38 rules passed by all three chosen homes, reasons for the homes left out, and the limits applied](docs/assets/readme/04_battery_safety.webp) | ![Grid check: phase C is over its rating, so homes 7 and 34 are held back](docs/assets/readme/05_phase_check.webp) |
| 38 rules, in code that the planner does not share. The page lists why homes were left out and which limits applied. | Phase C is already over its rating. Two homes are held back, because their refill would add to it. |

| Household response | Dispatch |
| --- | --- |
| ![Simulated answers: one yes, one no, one without an answer](docs/assets/readme/06_answers.webp) | ![What each battery did: the check at planning, the check at the start, charge and energy given](docs/assets/readme/07_dispatch.webp) |
| Simulated answers: one yes, one no, one silence. Only the yes takes part. | Every home is checked again at its start. One home gives 0.29 kWh and ends at 70% charge. |

| Result | Settlement |
| --- | --- |
| ![Demand with and without the event against the power available: the shortage falls from 1.37 to 1.14 kWh](docs/assets/readme/08_result.webp) | ![Settlement: accounts of the operator, the households and both together, with a combined loss of 13.40 rupees](docs/assets/readme/09_settlement.webp) |
| The same evening with and without the event. The shortage falls from 1.37 to 1.14 kWh, refill included. | Operator, households and both together. At example prices the evening loses ₹13.40. |

More: [17 full screenshots](submission/final_submission/SCREENSHOT_MANIFEST.md) and the [15-step demo script](docs/vpp/DEMO_RUNBOOK.md).

<!-- DEMO VIDEO: replace the next line with the link after the film has been uploaded. -->
**Demonstration film:** hosted separately. The link will be added here once the film is online.

## Demonstrated results

Each evening is simulated twice, with the same homes, weather and behaviour: once without UrjaSetu, which is the baseline, and once with it.
*Shortage* is demand above the available power, in kWh. It is energy, not hours of outage. **None of this was measured in a real home.**

### Experiment 1: 200 evenings on a 40-home street

| Measure | Result |
| --- | --- |
| Shortage without UrjaSetu | 387.8 kWh |
| Shortage removed, battery refill included | **30.6 kWh, or 7.9%** |
| Evenings that ran short | 160 of 200 |
| Short evenings on which the forecast called for no event | 72 of 160 |
| Evenings with a planned event | 93: shortage fell on 77, did not change on 15, grew on 1 |

The largest lever is visible in the table: on 72 short evenings the forecast did not see the shortage coming, so nothing was asked.

### Experiment 2: what the grid check changes

A separate comparison: the 93 evenings with a planned event, run with and without the transformer phase check.

| Measure | Without the check | With the check |
| --- | --- | --- |
| Phase overload caused by our own events | 2,970 minutes | **180 minutes, about 94% less** |
| Energy given by homes | 71.8 kWh | 47.1 kWh |

The check costs a third of the energy. We keep it, because help that overloads the street is not help. It does not relieve a transformer that is
already full.

### Three evenings you can open in the demo

| Evening | Shortage, without and with | Homes that took part, of those asked | Operator and homes together |
| --- | --- | --- | --- |
| Typical, the middle one of 93 | 1.37 to 1.14 kWh, 17% less | 1 of 3 | −₹13.40 |
| Favourable | 6.00 to 5.09 kWh, 15% less | 3 of 3 | −₹23.94 |
| Adverse | 0.086 to 0.104 kWh, **20% more** | 4 of 5 | −₹21.15 |

On the adverse evening the refill came while power was short. The demo shows that case too.

Both experiments are exploratory. An earlier test of the engine, before the grid check existed, was registered in advance and run once: 6 of its 14 claims
held. It used larger neighbourhoods, so its figures must not be mixed with those above
([full register, failures included](docs/vpp/EXPERIMENT_REGISTER.md)).

## Economics, stated openly

At today's example prices an event costs more than the energy it moves. The typical demonstration evening:

| Line | ₹ |
| --- | ---: |
| Evening electricity not bought | +2.88 |
| Electricity to refill the battery | −4.63 |
| Calls and texts | −6.00 |
| Battery wear | −5.65 |
| **Operator and homes together** | **−13.40** |

The operator also pays the family a credit (₹11.05 here). It moves money from one to the other and does not change the total. Equipment and staff
come on top. Our illustrative model of a whole programme, at 40 events a year:

| Way of connecting a home | Modelled programme cost per kW and year |
| --- | --- |
| Through the inverter maker's own app | about ₹7,000 to ₹10,000 |
| With a smart plug and a battery monitor in each home | about ₹29,000 to ₹43,000 |

**Behind these ranges:** the lower figure is before the grid check and the upper one adds a rough allowance for it. A kW is the average simulated
contribution of about 13 fitted homes, not proven capacity. Shop prices and our own assumptions are used, not quotations. Household credits,
central staff, taxes and profit are left out.

So the value has to come from being available at the right hour, not from the energy itself. Nobody has agreed such a payment, and what it could be worth
is one of the questions for a pilot ([full calculation](docs/vpp/SETTLEMENT_AND_ECONOMICS.md)).

## Current implementation status

| Category | Meaning | What is in it |
| --- | --- | --- |
| **Built and tested** | Working software, covered by automatic tests | Battery limits and eligibility, planner, 38 safety rules, grid check by phase for 40 homes, settlement, tamper-evident record, API, operator console |
| **Simulated** | Represented by a controlled simulation | Homes, demand, weather, supply, battery behaviour, messages, answers, dispatch, payments, power flow on an assumed street |
| **Partly implemented** | Some parts exist, real operation is incomplete | Forecasting runs, but is not validated on field data, and its solar part has no range. Above 40 homes the grid check covers the transformer total, not each phase |
| **Proposed** | For a physical pilot | Certified switch or a maker's battery mode, battery monitor, electricity-company data, real messages, an agreed payment |

No physical inverter has been controlled, no real household has taken part, nothing is exported to the grid, and no utility connection or commercial
settlement exists. Requirement by requirement, with the proof for each: [`IMPLEMENTATION_STATUS.md`](docs/vpp/IMPLEMENTATION_STATUS.md).

Earlier prototypes stay in the repository and still run, all on synthetic data: [what each one was and how its test ended](docs/EARLIER_WORK.md).

## Technology

| Part | Built with |
| --- | --- |
| Engine | Python 3.12, NumPy, LightGBM (boosted-trees forecast) beside simpler averages and a linear model |
| Power network | pandapower, three-phase power flow |
| API | FastAPI, Pydantic, Uvicorn |
| Web console | React 19, TypeScript, Vite, hand-written SVG charts |
| Tests | pytest, Hypothesis, Playwright, axe-core, Vitest, Ruff, mypy, oxlint |
| Packaging | Docker, GitHub Actions |

There is no database: a demo session lives in the server's memory, and experiments write files with SHA-256 manifests. scikit-learn is a required
package, because two fairness formulas sit in an older module that loads it. No forecast, plan or result of the product is calculated with it.

## Architecture and data flow

```mermaid
flowchart LR
  subgraph IN["Inputs (simulated)"]
    H["Homes and<br/>batteries"]
    W["Demand, weather,<br/>supply"]
    X["Transformer and<br/>assumed phases"]
  end
  subgraph EN["Python engine: src/urjasetu/vpp"]
    TE["Household record<br/>telemetry.py"]
    FO["Forecasting<br/>forecast.py"]
    PL["Planning<br/>eligibility, battery,<br/>dispatch.py"]
    SA{"Safety gate<br/>safety.py"}
    GR{"Grid gate<br/>ops/grid.py"}
    EX["Event execution<br/>twin.py (simulated)"]
    SE["Settlement<br/>settlement.py,<br/>ops/accounts.py"]
    RE["Event record<br/>and report<br/>events.py"]
  end
  API["API layer<br/>FastAPI, /api/vpp"]
  UI["Operator console<br/>React, web/src/vpp"]
  subgraph PR["Proposed for a pilot, not built"]
    P1["Certified switch or<br/>maker's battery mode"]
    P2["Battery monitor"]
    P3["Utility data"]
  end
  H --> TE --> PL
  W --> FO --> PL
  X --> GR
  PL --> SA --> GR --> EX --> SE --> RE
  GR -->|"home held back"| PL
  EX -->|"check again at the start"| SA
  EN <--> API <--> UI
  P1 -.-> EX
  P2 -.-> TE
  P3 -.-> FO

  classDef built fill:#1d6b52,stroke:#124635,color:#ffffff
  classDef gate fill:#fbe3df,stroke:#a8322a,color:#5c1610
  classDef sim fill:#fdf1dc,stroke:#b86e00,color:#3d2600
  classDef prop fill:#f3f3f3,stroke:#777777,color:#333333,stroke-dasharray:5 4
  class TE,FO,PL,SE,RE,API,UI built
  class SA,GR gate
  class H,W,X,EX sim
  class P1,P2,P3 prop
```

**Green** is built and tested, **red** is a gate that can only say no, **orange** is simulated, **grey** is proposed. The planner sees only what an operator could
know. It never reads the true state of a battery or what will happen next.

Details: [architecture](docs/vpp/ARCHITECTURE.md), [full diagram as PDF](submission/final_submission/UrjaSetu_Solution_Architecture.pdf),
[battery and safety model](docs/vpp/BATTERY_AND_SAFETY_MODEL.md), [phases and the grid check](docs/vpp/PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md).

## Repository structure

| Folder | Purpose |
| --- | --- |
| [`src/urjasetu/vpp/`](src/urjasetu/vpp/) | **The product engine**, from readings to settlement, and its API |
| [`web/src/vpp/`](web/src/vpp/) | **The website and operator console** |
| [`tests/vpp/`](tests/vpp/), [`web/e2e/`](web/e2e/) | Tests of the engine, and browser tests against the real server |
| [`docs/vpp/`](docs/vpp/) | Architecture, models, experiments, results and limitations of the product |
| [`submission/`](submission/) | The approved deck, architecture diagram, screenshots, and claim and source registers |
| [`scripts/`](scripts/) | Experiments, checks and the server start |
| `src/urjasetu/` (other folders), `console/`, `scenarios/`, `docs/phase*`, `evidence/` | Earlier prototypes with their protocols and results, and archived run records that the tests read |

## Installation and quick start

You need **Python 3.12**, **Node 22.22.2+ (or 24.15+, or 26+)**, `make` and `git`. On macOS also run `brew install libomp`. No API key, account
or dataset is needed. After the set-up everything runs offline.

```bash
git clone https://github.com/Sidd927/UrjaSetu-prototype.git
```
```bash
cd UrjaSetu-prototype && make setup && make web-install && make build
```
```bash
make serve
```

Open <http://127.0.0.1:8000> and press **Run the demo evening**. Fifteen steps lead from the forecast to the settled event in about four minutes. One
server provides both the backend and the web console.

**Or with Docker**, without Python or Node:

```bash
docker build -t urjasetu .
```
```bash
docker run --rm -p 127.0.0.1:8000:8000 urjasetu
```

The server has no login, so keep it on your own computer. More commands, ports and troubleshooting: [`RUNNING.md`](RUNNING.md).

## Tests and reproducibility

```bash
make check
```
```bash
.venv/bin/pytest -m slow
```
```bash
make web-test && (cd web && npx playwright install chromium) && make e2e
```

| Suite | macOS, Apple silicon (reference) | Linux, Ubuntu 24.04 ARM |
| --- | --- | --- |
| Python | 1,781 passed, 1 skipped by design | 1,779 passed, 2 skipped, **1 failed** |
| Slow scenarios | 23 passed | 23 passed |
| Browser, 30 of them for accessibility | 87 passed | 86 passed, **1 failed** |
| Web and console unit tests | 81 and 36 passed | 81 and 36 passed |

**The two Linux failures have one known cause.** A few sine and cosine values differ between the systems in their last digit, and boosted trees can turn
that into another decision. Ten of the 200 published evenings therefore come out differently on Linux. The totals above do not change, and the three demo evenings match. We left both
tests strict ([limitation 51](docs/vpp/KNOWN_LIMITATIONS.md)).

GitHub Actions runs the complete suite on macOS, and installation, scenarios, demo figures and the container on Linux. The complete Linux suite, with its two known
failures, is a [separate workflow](.github/workflows/linux-full-suite.yml).

## Data and evidence

| Question | Where to look |
| --- | --- |
| Which file proves which claim? | [Claims of this README](submission/final_submission/CLAIM_EVIDENCE_REGISTER.md), [claims of the deck, slide by slide](submission/final_pitch_deck/final_candidate/CLAIM_EVIDENCE_REGISTER.md) |
| Published results | [`docs/vpp/results/`](docs/vpp/results/): experiment 1 in `demo_evenings_missed.json`, experiment 2 in `demo_evenings.json` |
| How were the evenings chosen? | [Protocol, written first](docs/vpp/SCENARIO_PROTOCOL.md), [choice and results](docs/vpp/SCENARIO_REPRESENTATIVENESS.md) |
| What was verified for the release? | [Final verification](docs/vpp/FINAL_VERIFICATION.md) |
| Which public sources are used? | [Source register](submission/final_submission/SOURCE_REGISTER.md) |

The product uses only synthetic data, made from fixed seeds. No dataset is in this repository. The earlier pipeline can read four public datasets, which each user downloads
under the publisher's own terms ([notes on terms and quality](docs/phase5/03_DATASET_AUDIT_AND_CARDS.md)): Prayas (Energy Group) eMARC, `doi:10.7910/DVN/YJ5SP1`; Prayas ESMI,
`doi:10.7910/DVN/CLLZZM`; IEX day-ahead prices, `doi:10.17632/7t5jg4ms99.1`; Open-Meteo historical weather.

## Known limitations

- **Simulation only.** Battery limits, answers, supply and network data are assumed. No bench or field test has been done.
- **The forecast misses evenings**, 72 of the 160 short ones, and its likely range is too narrow: 74.9% where 80% was meant.
- **The effect per home is small**, about 0.2 kWh in an event, and the evening peak hardly falls.
- **An event moves demand, it does not save energy.** On the typical evening 0.29 kWh given takes 0.54 kWh to refill.
- **Events can shorten backup a little.** The registered test found 4 home-hours lost in 5,722 battery runs.
- **It does not pay at today's example prices.**

All 51: [`KNOWN_LIMITATIONS.md`](docs/vpp/KNOWN_LIMITATIONS.md).

## Pilot roadmap

Proposed. Nothing is arranged with anyone. Each step has to pass before the next one starts.

| Step | What happens | Go on only if |
| --- | --- | --- |
| **1. Measure** | About 20 homes for two weeks, nothing switched: circuit load, battery charge, willingness | Backed-up circuits draw 0.1 kW or more in most homes |
| **2. One transformer** | Written consent, certified device, technician, known phases, an engineer's review | No reserve is broken and no phase is made worse |
| **3. One feeder** | With an electricity company: reliability, cost, participation and battery health against similar homes | The gain is measured, not modelled |
| **4. Scale** | More feeders | It helps, and a payer covers the full cost |

## Team

Siddhant Patil ([Sidd927](https://github.com/Sidd927)) and Abhishek Gore ([ABHISHEKGORE2305](https://github.com/ABHISHEKGORE2305)).

## Licence and acknowledgements

**No open-source licence has been chosen, so all rights are reserved.** The repository is public so that it can be evaluated. That does not by itself give
permission to reuse, modify or redistribute the code. Third-party packages keep their own licences and are installed from their registries, not
copied here.

We thank Prayas (Energy Group), Open-Meteo and the authors of the public reports cited above, and the maintainers of the open-source tools listed under
Technology. None of them has reviewed or endorsed this work.

**AI assistance.** Software, tests and documents were built with substantial AI coding assistance (Anthropic's Claude, through Claude Code). The team directed,
reviewed and tested the work and is responsible for every claim.

This is a public release without the earlier commits. What that means: [`ABOUT_THIS_COPY.md`](ABOUT_THIS_COPY.md). How the project developed, by date: [`docs/DEVELOPMENT_HISTORY.md`](docs/DEVELOPMENT_HISTORY.md).
