# Screenshot manifest

17 pictures, in [`screenshots/`](screenshots/).

**All screens are simulated on synthetic homes.** Taken on 27 December 2026 from the running prototype, product `vpp-1.1`, on a local computer. The code that draws and computes them is the tagged release
`urjasetu-vpp-prototype-2026-12-27`: `git diff` between the tag and the current commit is empty for `src/`, `web/`, `scripts/` and `tests/`. No picture was retouched. The message drafts beside the answers
were left out of picture 09, because no native speaker has checked the Hindi.

Take them again: `make serve`, then `node source/capture_screenshots.mjs http://127.0.0.1:8000 "$PWD/screenshots"`.

| File | Stage | What it shows | What is simulated or assumed in it | Seed | Pixels | kB | SHA-256, first 12 |
|---|---|---|---|---|---|---|---|
| [`01_front_page.png`](screenshots/01_front_page.png) | Overview | Front page: what UrjaSetu is, and the typical evening replayed on 40 synthetic homes. | Homes, evening and result | 987071 | 2880 × 2780 | 362 | `8796b4a21a88` |
| [`02_operator_console.png`](screenshots/02_operator_console.png) | Overview | The operator console at 16:00: when supply runs short, what to do, and why tonight. | Supply, demand, clock | 987071 | 2880 × 2120 | 376 | `333bc0fdad26` |
| [`03_forty_homes.png`](screenshots/03_forty_homes.png) | Sense | The simulated street: forty homes on one 63 kVA transformer. | Homes and transformer | 987071 | 2480 × 1512 | 158 | `af3bb63d21cb` |
| [`04_forecast.png`](screenshots/04_forecast.png) | Forecast | Demand forecast for every quarter hour with its likely range, against the power available. | Demand, supply and range | 987071 | 2880 × 2400 | 420 | `cc6b326e9b1e` |
| [`05_homes_and_batteries.png`](screenshots/05_homes_and_batteries.png) | Sense | Every home and battery: who can help tonight, and the reason for each that cannot. | Batteries, readings, participation | 987071 | 2880 × 2500 | 459 | `2d023a8457bf` |
| [`06_event_plan.png`](screenshots/06_event_plan.png) | Decide | The planned event: requested, planned and expected energy, and what stays open. | The plan's inputs | 987071 | 2480 × 1711 | 254 | `74e7c006e10b` |
| [`07_safety_check.png`](screenshots/07_safety_check.png) | Decide | The independent safety check with 38 rules, why homes were left out, and the limits applied. | The homes checked; the rules are real code | 987071 | 2480 × 1446 | 298 | `992dd4fb7c0a` |
| [`08_grid_check.png`](screenshots/08_grid_check.png) | Decide | The grid check by phase: two homes held back because their refill would load a full phase. Phases are assumed. | Loads; the phase of each home is assumed | 987071 | 2480 × 2299 | 433 | `6dc9082c729e` |
| [`09_household_answers.png`](screenshots/09_household_answers.png) | Act | The simulated answers: one yes, one no, one without an answer. | Messages and answers | 987071 | 1531 × 577 | 56 | `6c36fa7ae8a6` |
| [`10_event_result.png`](screenshots/10_event_result.png) | Act | The same evening with and without the event: 0.29 kWh from one home, shortage 1.37 to 1.14 kWh. | Both evenings | 987071 | 2480 × 3479 | 466 | `ae313c4e4d82` |
| [`11_battery_decisions.png`](screenshots/11_battery_decisions.png) | Act | What each battery did, with the safety decision at planning and the one at its start. | Battery use | 987071 | 2480 × 1603 | 305 | `1373ef24e246` |
| [`12_refill.png`](screenshots/12_refill.png) | Act | The refill after the event: 0.54 kWh comes back for 0.29 kWh given. | Refill | 987071 | 2480 × 1231 | 171 | `dc6efd28b90a` |
| [`13_settlement.png`](screenshots/13_settlement.png) | Settle | The accounts of operator, homes and both together, at illustrative prices. The evening loses ₹13.40. | Energy and money, example prices | 987071 | 2480 × 2302 | 477 | `da00fcb032f2` |
| [`14_conclusion.png`](screenshots/14_conclusion.png) | Settle | What worked, what did not and what nobody has tested. | Energy and money | 987071 | 2480 × 903 | 262 | `b4b8fd9896d6` |
| [`15_audit_record.png`](screenshots/15_audit_record.png) | Settle | The event report: every step in order, in a record that shows any change. | The events recorded | 987071 | 2480 × 1853 | 422 | `257ea48f3e0f` |
| [`16_three_evenings.png`](screenshots/16_three_evenings.png) | Results | Typical, favourable and adverse evening side by side. On the adverse one the event makes the shortage larger. | Three evenings | 987071 | 2880 × 4400 | 751 | `1776363b77a7` |
| [`17_adverse_evening.png`](screenshots/17_adverse_evening.png) | Results | The adverse evening: the refill makes the shortage larger, 0.09 to 0.10 kWh. | The adverse evening | 987002 | 2480 × 3428 | 474 | `d823e418d0b1` |
