# Product requirements

Each requirement has an ID, a test or screen that shows it, and a maturity label. Labels are defined in
`IMPLEMENTATION_STATUS.md`, which holds the current state of each.

## SENSE

| ID | Requirement |
|---|---|
| SE-1 | Every household record carries: anonymous ID, transformer, chemistry, capacity, state of charge, inverter rating, backed-up circuit load and rating, reserve, consent, availability, health, last reading time, data quality, participation history |
| SE-2 | Each reading shows its age, its error and a quality score. A missing reading stays missing. It never becomes zero or "full" |
| SE-3 | Every field shows its evidence class: real public, synthetic, simulated telemetry, assumed, or unavailable |

## FORECAST

| ID | Requirement |
|---|---|
| FO-1 | Day-ahead, 15-minute demand and solar forecasts for the neighbourhood and each transformer, with a P10 to P90 range |
| FO-2 | Net load, evening peak, supply gap and the flexibility needed in each 15 minutes |
| FO-3 | Trained and scored in time order. No feature may use information later than the end of the previous day, except the weather forecast issued then |
| FO-4 | Scored against simple baselines, with MAE and RMSE. The better method is used even if it is the simple one |

## DECIDE

| ID | Requirement |
|---|---|
| DE-1 | Feasible power per home is the smallest of: backed-up load, circuit rating, inverter rating, battery discharge limit |
| DE-2 | Feasible energy is limited by the protected reserve, the depth limit for that chemistry, and the event length |
| DE-3 | Unknown backed-up circuit, unknown charge, stale reading, low quality or unknown temperature means not eligible |
| DE-4 | An independent safety check, sharing no code with the selection, tests every chosen home again and can only remove homes |
| DE-5 | Rotation, daily, weekly and consecutive-day limits, household opt-out, medical exemption, emergency stop, approval expiry |
| DE-6 | Every home gets a plain reason for being chosen or left out |
| DE-8 | *(Added 2026-12-27.)* The decision at planning and the decision at the start are shown apart, each with the reading it used |
| DE-7 | The operator can compare the plan with at least one alternative before approving |

## ACT

| ID | Requirement |
|---|---|
| AC-1 | Simulated call, text, missed call and reply for each chosen home, inside permitted hours. Nothing leaves the machine |
| AC-2 | A decline or an opt-out removes the home before dispatch |
| AC-3 | An event can be dispatched once. A second request changes nothing and says so |
| AC-4 | Emergency stop ends active events and blocks new ones until it is cleared |

## SETTLE

| ID | Requirement |
|---|---|
| SL-1 | Requested, planned, dispatched and delivered energy are separate numbers in the same unit |
| SL-2 | Delivered energy is measured against the same day without an event. It is never called exported energy |
| SL-3 | Losses, recharge energy, wear and the household's own extra cost are shown beside any credit |
| SL-4 | A missing price gives "awaiting input", never zero. Illustrative prices are labelled as such |
| SL-6 | *(Added 2026-12-27.)* Operator, households and the two together have one boundary each, and operator plus households equals the total to the paisa |
| SL-5 | An event report and an audit trail that shows tampering can be exported |

## GRID AND SCALE

| ID | Requirement |
|---|---|
| GR-1 | Transformer loading with and without the event, and the rebound peak afterwards |
| GR-2 | Scenarios of 40, 400 and about 2,000 homes with standard transformer sizes |
| GR-3 | Results separate computing speed, feasibility inside the model, and field evidence (none) |
| GR-4 | *(Added 2026-12-27.)* No home is asked whose refill could overload its phase or transformer, or add to an overload. Where phases are unknown the result says so |

## WEBSITE

| ID | Requirement |
|---|---|
| WE-1 | The VPP is the front page. Earlier research stays reachable under Research |
| WE-2 | A fifteen-step demonstration (twelve until 2026-12-27) on an ordinary evening, with a good and a bad one beside it, that runs offline, gives the same numbers each time and has a visible reset |
| WE-3 | Keyboard use, reduced motion, phones and tablets, and clear errors |
| WE-4 | "SIMULATED" is visible on every operating screen |

## Not required, on purpose

Hardware, live calls, live inverter control, DISCOM integration, real payments, grid export.
