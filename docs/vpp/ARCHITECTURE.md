# Architecture

One Python server and one web app, on one laptop. No cloud service, no database, no account, no external call. Everything
that flows through it is synthetic or simulated.

## 1. The five parts

```mermaid
flowchart LR
  W["world.py<br/>synthetic street: homes, weather,<br/>demand, supply, cuts"]
  subgraph Operator["What the operator can know"]
    S["SENSE<br/>telemetry.py"] --> R["HomeRecord<br/>contracts.py"]
    F["FORECAST<br/>forecast.py"] --> N["Requirement"]
    R --> E["DECIDE<br/>eligibility.py, battery.py"]
    N --> D["dispatch.py"]
    E --> D
    D --> G["Independent check<br/>safety.py"]
    G --> Q["Grid check, phase by phase<br/>ops/grid.py"]
    Q -. "home held back: plan again without it" .-> D
    Q --> P["Approved slots"]
  end
  W --> S
  W -. "past readings and weather forecast only" .-> F
  P --> M["ACT<br/>notifications.py, twin.py"]
  W --> M
  M --> T["SETTLE<br/>settlement.py, metrics.py"]
  T --> A["Event report and<br/>hash-chained record"]
  M --> K["network.py<br/>power-flow check"]
```

The line that matters is the border of the box. The planner sees only `HomeRecord` and the forecast. It never reads the
true state of a battery, the true load, or what will happen. The simulation in `twin.py` knows the truth and runs the
same safety check again when a slot starts.

## 2. Modules

| Module | Job |
|---|---|
| `config.py` | Every parameter, with unit and basis. A run is defined by its configuration and seed |
| `contracts.py` | Records passed between parts. Missing values are `None`, never zero |
| `world.py` | Synthetic neighbourhood from named random streams |
| `telemetry.py` | True state to what an operator would see: error, age, gaps, quality |
| `forecast.py` | Five methods, choice on validation days, range, the need |
| `battery.py` | Power, energy and time limits; wear |
| `eligibility.py` | A yes, or every reason for a no |
| `dispatch.py` | Score, slots, four selection rules |
| `safety.py` | 38 rules, written separately, can only say no |
| `twin.py` | Quarter-hour simulation of every home, with and without the event |
| `events.py` | Order of steps, audit trail |
| `notifications.py` | Text of calls and messages. Nothing is sent |
| `metrics.py` | Effect of the event as a paired difference; fairness |
| `network.py` | pandapower checks on an assumed network |
| `settlement.py`, `economics.py` | Energy account and illustrative money for one event; programme cost per home and year |
| `season.py`, `benchmark.py` | Many days without an operator, in which the forecaster reads each day's simulated meters; experiments |
| `ops/grid.py` | The grid check of product vpp-1.1: holds back a home whose refill could overload its phase or transformer |
| `ops/lifecycle.py` | Each home from planning to its end, with the reading that each of the two safety checks knew |
| `ops/accounts.py` | Operator, households and both together, in decimal paise |
| `ops/evenings.py`, `ops/lessons.py` | The three evenings of the demonstration; what worked, what did not, what is untested |
| `service.py`, `api.py` | One demo session per browser; HTTP |
| `evidence.py` | Evidence classes, maturity labels, register of interfaces |

`src/urjasetu/server.py` mounts the API at `/api/vpp` beside the earlier APIs and serves the built web app. The web app is
`web/src/vpp/`: one store (`store.tsx`), one API client (`api.ts`), hand-written SVG charts, no chart library.

## 3. One evening through the API

| Step | Call | Notes |
|---|---|---|
| Start or reset | `POST /reset` | Scenario and seed. Back to 16:00 |
| Look | `GET /overview`, `/forecast`, `/fleet`, `/fleet/{id}` | |
| Plan | `POST /event` | Runs the selection and the safety check |
| Ask | `POST /event/notify`, `POST /event/replies/{id}` | Simulated. A yes can be changed to a no. A no or a missing answer can never become a yes |
| Run | `POST /event/dispatch` | Runs the day twice. A second call changes nothing |
| Check | `GET /event/network` | Power flow for every quarter hour from 17:00 to midnight |
| Settle | `POST /event/settle` | Low, base, high, no prices, or typed prices |
| Report | `GET /event/report`, `/event/report.csv` | With the audit trail |
| Stop | `POST /emergency-stop`, `/event/cancel`, `/homes/{id}/opt-out` | At any time |

`GET /evenings` gives the three compared evenings and `GET /event/lessons` the closing lists.

Everything in `ops/` was added on 27 December 2026 around the frozen engine vpp-1.0, whose code fingerprint is unchanged. The one-time test
and the published engine figures do not use it. `Demo(..., grid_check=False)` gives the engine alone.

Every answer names its evidence class, engine version, scenario and seed. Errors are RFC 9457 problems in plain words.
The live description is at `/api/vpp/docs`.

## 4. Same input, same output

All randomness comes from named, seeded streams: weather, demand, cuts, behaviour and readings are separate, so changing
one does not shift another. LightGBM runs on one thread in deterministic mode. The same scenario and seed give the same
numbers on the same machine. Between processor types the last digits can differ, because maths libraries differ.

Published experiment files carry the seeds, the configuration hash, a fingerprint of the code, the commit, library
versions and the bootstrap settings. Each run folder also holds a SHA-256 manifest.

## 5. Security and privacy

- The server listens on this computer only, by default. **There is no login**: the operator name is typed and the record
  says it is not authenticated. Do not put it on a network.
- No personal data. Homes have made-up codes. No phone number exists anywhere in the engine.
- No API key is needed or read. The earlier message code can only run in its dry mode here.
- Bodies are checked and extra fields refused. At most two heavy runs at once, at most 12 sessions in memory.
- The record is a hash chain. Each entry is hashed when it is written, and the last hash and the count are kept apart, so an
  edited, removed or added entry shows. `scripts/vpp_verify_report.py` checks a downloaded report without the server.
  Nothing is signed: somebody who can rewrite the whole file can also recompute it. A real system would send the last hash
  to a second party.

## 6. What a real deployment would add

None of this exists. A real one would need, at least: login and roles; a database; device identity and signed readings; a
connection to the DISCOM's outage and metering systems; an approved message sender; consent records under the data
protection rules; and a process for complaints and for a battery that fails.
