# Source register of the submission

Sources behind the submission and the README. All opened on 27 December 2026; P1 to P3 opened again and compared on 28 December. **Read** means we read the document's own text. The longer lists are
[`docs/vpp/SOURCES.md`](../../docs/vpp/SOURCES.md) and the [deck's register](../final_pitch_deck/final_candidate/SOURCE_REGISTER.md).

## Public sources

| ID | Source | Date | Seen | What we take from it | Used in | Care |
|---|---|---|---|---|---|---|
| P1 | [EAC-PM Working Paper 53, "The Duck and The Camel"](https://eacpm.gov.in/wp-content/uploads/2026/07/2026.07.03_Working_Paper_Current.pdf), Sanjeev Sanyal and Satvik Dev, from Grid-India data. The [author's own article](https://sanjeevsanyal.com/articles/store-sunshine) gives the same figures | July 2026 | Read | National grid short at the peak outside solar hours on 36 of 61 days in April and May 2026, 6 in solar hours. Climb from 13:00 to 20:00 on an average May day: about 36 GW (2023) to 74 GW (2026) | README, video | A working paper: its views are the authors'. It says when power is short, not why |
| P2 | [Maharashtra SLDC, Power System Overview](https://mahasldc.in/assets/shared/reports/System_Overview_Report2.pdf), Table 3.5 | September 2026 | Read | More than half of the electricity cut in the month (43.4 million units) was cut between 18:30 and 24:00 | README, deck | One month, one state. **The report contradicts itself.** Section 3.4 says 53% in the evening, 29% at night and 18% in solar hours. Its Table 3.5 gives 26.20, 17.10 and 0.10 million units, which is 60%, 39% and 0.2%. Only "more than half in the evening" holds in both, so we say only that and give no figure for solar hours. **Save a copy: the address may be reused** |
| P3 | [Prayas (Energy Group), electricity supply and quality](https://energy.prayaspune.org/our-work/article-and-blog/electricity-supply-quality-issues-persist) | Survey, February to March 2019 | Read | Homes with an inverter: 31% in Uttar Pradesh, under 5% in Maharashtra | README | 3,000 semi-urban and rural homes, seven years old. The Maharashtra figure includes stabilisers |
| P4 | [MERC demand flexibility and DSM regulations](https://merc.gov.in/wp-content/uploads/2024/11/DSM-Regulations-English-and-Marathi.pdf) | 19 November 2024 | Read | ₹0.20 crore for each MW above the licensee's demand flexibility target | Cost model | It goes to the distribution licensee, never to us |
| P5 | Sellers' pages for a metering plug and a battery monitor, S-40 to S-42 in `docs/vpp/SOURCES.md` | December 2026 | Extract | Equipment cost ranges | Cost model | Not quotes. Prices move. Some products had no Indian price |

## Our own evidence

Simulation results are in `docs/vpp/results/`. Which file proves which sentence is in `CLAIM_EVIDENCE_REGISTER.md`.

## Not used

- ₹4,128 for each kW and year of grid storage. We found it only in secondary trackers. The approved deck does not have it, and it is gone from the README. It still stands in some frozen
  documents of the release and in a price note of the prototype's settlement page.
- Any count of inverters in India. We found none we trust.
- News articles about P1 and P2. We cite the originals.
