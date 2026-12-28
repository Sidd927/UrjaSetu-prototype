# UrjaSetu final-round VPP prototype: release v1.1

**This is the authoritative final-round version of UrjaSetu. It is a simulated software prototype, not a deployment.**

| | |
|---|---|
| Canonical branch | `release/final-round-vpp` |
| Tag | `urjasetu-vpp-prototype-2026-12-27` |
| Release date | 27 December 2026 |
| Prototype version | v1.1 (`vpp-1.1` on the pages) |
| Engine inside it | `vpp-1.0`, frozen, code fingerprint `76019a8d91ed3c69…` |
| Built on | commit `c40a64b` |

The tag marks a prototype release. It does not claim that anything is ready for production. Every other branch is an earlier stage or a separate study.

```bash
git clone https://github.com/Sidd927/UrjaSetu-prototype.git && cd UrjaSetu-prototype
make setup && make web-install && make build
make serve
```

## Purpose and scope

In the evening the sun has gone and demand peaks, while many homes hold a charged inverter battery. The prototype shows how an operator could ask some of those homes to run
their one backed-up circuit from the battery for a short time, and what that gives and costs. It covers one simulated neighbourhood of 40 homes in depth, and 400 and 2,000
homes with less detail. All homes are synthetic.

| Stage | What it does here | State |
|---|---|---|
| **SENSE** | One record for each home: charge, battery health, load, reserve, and the age of each reading | Real software on simulated readings |
| **FORECAST** | Demand, solar and supply for each quarter hour, with a range | Real software on simulated history |
| **DECIDE** | Battery limits for each home, selection with a reason, a separate check of 38 safety rules, and a grid check | Built and tested |
| **ACT** | Messages, answers and battery discharge | Simulated only |
| **SETTLE** | Energy, refill, accounts of operator and homes, battery wear, and a tamper-evident record | Built and tested; prices are illustrative |

## Verification of this release

Run on 27 December 2026 on the files of this release, on one Mac:

| Check | Result |
|---|---|
| Python tests | 1,781 passed, 1 skipped by design |
| Slow scenario suite | 23 passed |
| Browser tests, 30 of them for accessibility | 87 passed |
| Web unit tests | 81 passed |
| Console unit tests | 36 passed |
| Python lint and types, `git diff --check` | clean |
| Web lint | no error, 29 warnings |
| Install and production build in a clean clone | passed, 95 built files identical to the project's |
| Demo: four evenings, eleven views, project against clone | the same 44 hashes |
| Both demo manifests and the three published sets of evenings | match |
| Independent review of the last two changes | nothing that blocks a release, one minor finding, listed below |

What passed and what failed at first: [final verification](FINAL_VERIFICATION.md), section 8.

**On Linux two tests fail, one Python and one browser test, for one known reason.** The GitHub Actions run (in the team's private repository) of the release commit passed 1,779 Python tests and failed one, on a published evening outside the demonstration. Its browser tests and
scenario suite did not run because of that. Our own full run on Linux gave the same Python result, and one of the 87 browser tests failed, "a quiet forecast does not promise a quiet evening". The three demonstration evenings matched on Linux ([limitation 51](KNOWN_LIMITATIONS.md)). This was added after the tag; the product code is that of the tag, except for the wording of one sentence on the settlement page.

## What the demonstration shows

| Evening, 40 homes | Energy the homes gave | Evening shortage, refill included | Operator | Homes | Together |
|---|---|---|---|---|---|
| Typical, seed 987071 | 0.29 kWh | 1.37 to 1.14 kWh | −₹16.80 | +₹3.40 | **−₹13.40** |
| Favourable, seed 2026 | 0.91 kWh | 6.00 to 5.09 kWh | −₹38.40 | +₹14.46 | **−₹23.94** |
| Adverse, seed 987002 | 0.45 kWh | 0.09 to 0.10 kWh, **worse** | −₹51.12 | +₹29.97 | **−₹21.15** |

The page, the API, the JSON report and the CSV report give the same totals on all three.

**Why 0.29 kWh given cut the shortage by only 0.23 kWh.** They are two different quantities. The first is all the energy the home gave during the event. The second is how much
less power was missing over the whole evening. The event was planned from the forecast, and power was not really missing in every quarter hour of it:

| Typical evening | kWh |
|---|---|
| Given by the home, 18:45 to 20:15 | 0.294 |
| Given at 18:45, when nothing was short yet | −0.040 |
| Given at 19:45 beyond the 0.026 kWh that was short | −0.020 |
| **Cut from the shortage** | **0.234** |

The refill added nothing to the shortage on that evening. On the adverse evening nothing was short during the event at all, and the refill afterwards added 0.017 kWh.

## Not implemented

- Physical control of an inverter or a battery. No device is connected.
- Export of energy to the grid. The prototype does not allow it, in the simulation either.
- A live connection to a DISCOM or any of its systems.
- Real payments, messages or calls.

No company, DISCOM or regulator has reviewed or supported this prototype.

## Remaining limitations

**Technical**
- With several transformers the planner can ask more homes than needed, in one case 30 of 35 without need by the forecast. The page says so. It cannot happen on the 40-home street.
- Which phase each home is on is assumed. At 400 and 2,000 homes phases are not checked at all.
- The load of each circuit comes from a simulated survey, and the allowance for its error is thin: 24% of completed runs used more than it allowed.
- Planning for high demand made the evening worse on 3 of the 84 evenings that offer it. The console cannot tell which.
- The forecast misses evenings: of 107 for which it asked for nothing, 72 ran short all the same.
- A plan keeps two hours of backup, but does not guarantee it.
- The server is meant for one user on one computer. Dozens of comparison requests at once, right after a start, can make it wait for some 10 to 20 seconds.
- Ten of the 200 published evenings, all outside the demonstration, do not reproduce exactly on Linux. The totals do ([limitation 51](KNOWN_LIMITATIONS.md)).

**Economic**
- Every demonstration evening loses money at the illustrative prices. The programme would need a payment for being available, and nobody has agreed one.
- In the registered one-time test of the engine 6 of 14 claims held. It ran without the grid check, so its figures would change with it.

All of them: [known limitations](KNOWN_LIMITATIONS.md).

## Where to go next

- [Demo runbook](DEMO_RUNBOOK.md): the 15 steps, what to say, and what to avoid
- [Final verification](FINAL_VERIFICATION.md)
- [Known limitations](KNOWN_LIMITATIONS.md)
- [Red-team review](RED_TEAM_REVIEW.md), by an AI reviewer that took no part in the work
- [24 screenshots](screenshots/README.md). They were taken just before the release commit, so their index names `c40a64b` plus uncommitted files. The product code is the same
- [Settlement accounts explained](SETTLEMENT_ACCOUNTING_RECONCILIATION.md), [how the evenings were chosen](SCENARIO_REPRESENTATIVENESS.md), [architecture](ARCHITECTURE.md)
