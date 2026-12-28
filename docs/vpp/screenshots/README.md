# UrjaSetu virtual power plant: screenshots

All screens are **SIMULATED on SYNTHETIC homes**, on a local machine. No real home, device, message, payment or utility.

Captured 2026-12-27T11:28:57Z by `web/scripts/render-vpp.mjs`. Product `vpp-1.1`, engine `vpp-1.0`. Code: commit c40a64b1e6c1 **plus 79 files changed and not committed** (worktree fingerprint 8d87058f8f454fe0).
Evening of 2026-05-21, configuration hash `ddb7a6f42032ba47…`, audit chain verified.
Desktop views have device scale 2. SHA-256 of each picture: `index.json`.

| File | What it shows | Homes | Evening | Seed | View |
|---|---|---|---|---|---|
| `01_homepage.png` | Front page: what UrjaSetu is, the word simulation, and three evenings side by side. | 40 | typical | 987071 | desktop, 1440 px |
| `02_three_evenings.png` | Typical, favourable and adverse evening beside the middle of 93, then three sizes. On the adverse evening the event makes the shortage larger. | 40 | typical | 987071 | desktop, 1440 px |
| `03_neighbourhood.png` | The street at 16:00: when supply runs short, what to do, and the forty homes on one transformer. | 40 | typical | 987071 | desktop, 1440 px |
| `04_phases_before.png` | Each phase by forecast, before anybody is asked. Phase C is forecast over its rating. | 40 | typical | 987071 | desktop, 1440 px |
| `05_forecast.png` | Demand forecast for every quarter hour with its range, the supply limit and the methods that competed. | 40 | typical | 987071 | desktop, 1440 px |
| `06_homes.png` | Every home and battery: who can help tonight, and the reason for each that cannot. | 40 | typical | 987071 | desktop, 1440 px |
| `07_event_and_grid_check.png` | The planned event, and the grid check: two homes held back because their refill would load a full phase. | 40 | typical | 987071 | desktop, 1440 px |
| `08_safety_and_reasons.png` | The independent safety check of every planned home, and why each home was chosen or left out. | 40 | typical | 987071 | desktop, 1440 px |
| `09_participation.png` | Simulated messages and the answer of each home: one yes, one no, one without an answer. | 40 | typical | 987071 | desktop, 1440 px |
| `10_delivered.png` | The same evening with and without the event: 0.29 kWh from one home. | 40 | typical | 987071 | desktop, 1440 px |
| `11_phases_after.png` | Each phase with and without the event. Phase C stays over its rating for 120 minutes. The event did not relieve it. | 40 | typical | 987071 | desktop, 1440 px |
| `12_batteries.png` | What each battery did, with the decision at planning and the one at its start. | 40 | typical | 987071 | desktop, 1440 px |
| `13_refill.png` | The refill after the event: more energy comes back than was given. | 40 | typical | 987071 | desktop, 1440 px |
| `14_settlement.png` | Energy measured, and the accounts of operator, homes and both together. The evening loses money. | 40 | typical | 987071 | desktop, 1440 px |
| `15_conclusion.png` | What worked, what did not and what nobody has tested. | 40 | typical | 987071 | desktop, 1440 px |
| `16_audit_report.png` | The event report: every step in order, with its hash chain. | 40 | typical | 987071 | desktop, 1440 px |
| `17_adverse_evening.png` | The adverse evening: the refill makes the shortage larger and loads phase A while it is over its rating. | 40 | adverse | 987002 | desktop, 1440 px |
| `18_refused_event.png` | An event the grid check refuses: every suitable home would load a full phase, so nobody can be asked. | 40 | refused by the grid check | 987091 | desktop, 1440 px |
| `19_protective_stops.png` | 400 homes: two passed at planning and were stopped at their start by a new reading. Their batteries gave nothing. | 400 | typical | 987071 | desktop, 1440 px |
| `20_one_home_stopped.png` | One of them from planning to its stop, each decision with the reading it used. | 400 | typical | 987071 | desktop, 1440 px |
| `21_research.png` | The registered one-time test of the engine: 6 of 14 claims held. And what the grid check costs and prevents. | 40 | typical | 987071 | desktop, 1440 px |
| `22_phone_neighbourhood.png` | The console on a phone. | 40 | typical | 987071 | phone, Pixel 7 emulation |
| `23_phone_phases.png` | The phases on a phone. | 40 | typical | 987071 | phone, Pixel 7 emulation |
| `24_phone_settlement.png` | The accounts on a phone. | 40 | typical | 987071 | phone, Pixel 7 emulation |
