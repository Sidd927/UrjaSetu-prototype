# Economics

All values are in Indian rupees (₹) per year for the simulated feeder unless stated otherwise. Every price and cost is an **assumption** applied to **simulated** quantities. Nothing here is verified revenue. Code: `src/urjasetu/lab/economics.py`. Phase 0 rationale: ECONOMIC_MODEL_AND_SENSITIVITY_PLAN.

## 1. Streams and perspectives
| Stream | Formula (season, then × annualisation A) | Resource | Societal | DISCOM | Participant |
|---|---|---|---|---|---|
| Net avoided power purchase | `Σ_t (import_base − import_urja)·price(t) / ((1−TL)(1−DL))`. Includes rebound, losses, and the extra energy bought because fewer outages occur | + | + | + | |
| Avoided network/capacity cost | `peak reduction kW × ₹/kW-yr` (default **0**: no DISCOM data) | + | + | + | |
| DFPO incentive / avoided penalty | `firm kW × ₹2,000/kW-yr` (RERC ₹0.20 Cr/MW). **Paid to the DISCOM, transfer** (C-011) | | | + | |
| Value of lost load | `(non-critical avoided × VoLL) + (critical avoided × VoLL × 3)`, VoLL ₹60/kWh (ASSUMPTION) | | + | | |
| Programme capex | `Σ participants × capex(mechanism) × CRF(10%, 5 y)` | − | − | − | |
| Programme opex | comms + platform + support per participant | − | − | − | |
| Battery wear | `Σ events price_battery / N(DoD)`, vendor cycle curves × 0.6 derate | − | − | | − |
| Participant credits | ₹10/event + ₹5/kWh delivered. **Transfer** | | | − | + |
| Refill losses | `Σ delivered × (1/(η_inverter·η_charging) − 1) × retail tariff` (₹8/kWh, ASSUMPTION): the extra electricity a participant buys to refill the battery. A bill change, so in the participant view only | | | | − |

- Annualisation `A = 120 stress days / season_days`.
- Firm kW = 10th percentile across event days of mean delivered kW.
- Price profile (stylised from the IEX day-ahead shape, C-003/C-008): ₹8 for 00:00–06:00, ₹5 for 06:00–08:00, ₹2 for 08:00–16:00, ₹6 for 16:00–18:30, ₹10 for 18:30–24:00.
- Default capex per participant: EP-1 ₹150, EP-2 ₹1,300, EP-3 ₹3,800, EP-4 ₹700 (OEM increment, placeholder).
- Default opex per year: ₹220–320 per participant.

**The household is defined the same way in both engines** (since 2026-11-28): credits received, less the refill losses at
the retail tariff, less battery wear. The real-data pipeline's indicative settlement (`src/urjasetu/settlement.py`) uses the
same three terms, and shows a share of any flexibility incentive separately, priced on the fleet's average firm kW per
home. The engines still differ in their credit rule: the lab pays a planning value of ₹10 an event plus ₹5 per kWh, the
pipeline credits half the event's system value at real IEX prices. So on the default lab run a participant nets about
+₹18 a year, while the pipeline's household figure, from a run on real Pune load, ESMI outages and IEX prices with a
simulated fleet (2026-11-28; needs the datasets), is negative (−₹19 to −₹146 a year): its credits are below the
₹3.76/kWh it takes just to pay for the refill losses. Neither is large enough to be an incentive.

**Double counting is prevented by construction.** Avoided purchase is the only energy stream. Peak reduction is valued only through capacity or DFPO. DFPO and credits are transfers and never enter the resource test. Delivered kWh is not valued separately from the paired import difference.

## 2. Outputs per run
- The four perspectives, per feeder and per participant.
- Pessimistic / base / optimistic cost cases: costs ×1.5 / ×1 / ×0.6; cycle-life derate 0.4 / 0.6 / 1.0; VoLL ₹30 / 60 / 100; stress days 90 / 120 / 150; avoided capacity 0 / 0 / ₹1,500 per kW-yr.
- **Break-even thresholds:** capex multiplier, energy-value multiplier, avoided capacity value and VoLL needed for each test to reach zero.
- **By mechanism:** event energy value with each mechanism's actual recharge timing (immediate vs solar-hour deferral).
- **Tornado** over capex, opex, cycle life, VoLL, stress days, avoided capacity, and the peak/solar price spread.

## 3. Findings (10-seed benchmark: see [VALIDATION_REPORT](VALIDATION_REPORT.md) for numbers)
1. **The resource test is negative in every preset and every seed.** The reliability gain is real in some conditions, but the energy value is too small to repay per-participant operating and device costs.
2. **Recharge timing dominates the energy value.** A standard inverter recharges immediately, during night hours priced like the evening peak, so displaced energy is worth roughly zero or less after losses. Only deferral to solar hours (EP-4, a hypothetical OEM capability) makes event energy value positive.
3. **Fixed per-participant costs dominate.** Opex (₹220–320 per participant-year) is larger than any energy value a 0.1–0.3 kW contribution can earn. The programme becomes viable only if one of these holds:
   - (a) costs fall by roughly an order of magnitude (for example, bundled into an existing smart-meter/SMS programme);
   - (b) a verified capacity or network-deferral value is paid for firm kW on constrained transformers;
   - (c) reliability is valued explicitly, via VoLL in a societal test, on feeders where trips and shedding actually occur.
4. **The DFPO incentive does not rescue the case for UrjaSetu.** It accrues to the DISCOM. Any aggregator payment would be a negotiated contract bounded by the DISCOM's cheapest alternative (for example behavioural DR, C-049).

## 4. What would have to change
| Lever | Evidence needed |
|---|---|
| Hardware cost near zero (EP-1 only, or OEM firmware at scale) | OEM partnership; behavioural compliance data |
| Opex below ~₹50 per participant-year | Integration with existing DISCOM SMS/AMI channels |
| Paid capacity/network value | DISCOM DT-loading and upgrade-cost data; DF/DSM programme terms |
| Solar-hour recharge | A verified OEM control interface (Q-04) |
| Explicit reliability value | DISCOM outage data, plus a regulator-accepted VoLL or reliability incentive |
