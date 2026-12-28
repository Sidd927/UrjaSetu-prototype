# 06 — Claim, source and assumption ledger; source-conflict register

_Research date 2026-12-16. Every claim id used in `00`–`05`, `07` and `calc/urjasetu_research_calcs.py` is defined here.
"Accessed" = during this research session (Dec 2026). Where an official PDF could not be fetched directly, the entry says
so and the claim is marked for verification. Secondary sources are labelled. URLs are as retrieved; some official PDFs
returned 403/404 to automated fetches and may need a browser._

Prefix key: **P** = project/repository · **B** = battery/inverter · **C** = grid assets & utility practice ·
**D** = demand, outages, data · **E** = economics/prices · **R** = regulation · **S** = Schneider/Luminous.

## 1. Claim-level ledger

| ID | Claim (as used) | Class | Source(s) | Notes |
|---|---|---|---|---|
| R-P-005 | The round-1 deck's "ESP32 + CT clamp reads battery state non-invasively" is wrong: a CT clamp measures AC current, not battery SOC | CONTRADICTED (deck) | Repo `docs/URJASETU_MASTER_CONTEXT.md`; Handoff §E; physics | Internal |
| R-B-003 | Tall tubular inverter batteries: ~1,200–1,250 cycles at 80% DoD (Exide IT500 1,200; Luminous LT500 >1,250); Exide IMST1500 1,000 | VERIFIED (vendor/retail datasheets) | inverterchennai.com Exide IT500 page; yosigpower.com Luminous 150 Ah tall tubular; intermaxindia.com Exide InvaTubular | Vendor claims under test conditions |
| R-B-004 | 150 Ah tubular retail price ~₹12,000–15,000 | VERIFIED range (retail listings) | indiamart.com Exide 150 Ah listing; solarclue.com Luminous 150 Ah | Varies by channel/time |
| R-B-006 | Luminous Zelio+ 1100: 900 VA/756 W, 12 V, 15 A max charge, <20 ms transfer; efficiency 80–90% (retail) | VERIFIED (retailer spec) | moglix.com Zelio 1100 listing; moglix.com article on Luminous inverter types | Not an official datasheet |
| R-B-007 | Luminous Zelio Wi-Fi app / ConnectX show battery %, backup time, load, charge time; ConnectX supports Zelio Wifi V2 since Jul 2025; users report inaccurate battery % and no settings control | VERIFIED (app listing + reviews) | play.google.com `com.luminous.zelio`; luminous-connectx.apps112.com; multinetcity.com ConnectX dongle; luminousindia.com/digital-solution | No API documentation found |
| R-C-004 | India has ~1.51 crore DTs (31 Mar 2024); ~1.82 crore DTs, >9.44 lakh MVA (May 2026 spec) | VERIFIED (2024); located-by-search, fetch failed (2026) | cea.nic.in Metering status report (31 Mar 2024); cea.nic.in Standard Technical Specifications for CRGO DTs Part I (May 2026) | Verify the 2026 figure in a browser |
| R-C-005 | National DT failure rate ~10% (~1.3 million/yr), stated at the CEA meeting of 29 Oct 2025; IEEMA attributes ~90% of failures to moisture ingress; state variation (some northern states >20%, Kerala ~1.9%, TPDDL <0.5%) | VERIFIED as reported (secondary) | mercomindia.com "CEA steps in as distribution transformer failures hit 1.3 million a year" (28 Nov 2025); tndindia.com; legalitysimplified.com | "10%" is itself an assumed rate in CEA's estimate |
| R-C-013 | IS 1180 (Part 1):2014 covers outdoor oil-immersed DTs up to 2,500 kVA, 33 kV, secondary 433 V (3-ph)/250 V (1-ph); three energy-efficiency levels with max total losses at 50%/100% load, mapped to BEE star levels | VERIFIED (secondary summaries of the standard) | scribd IS 1180 Part 1 2014; standphillindia.in; linkedin summary | Purchase the standard for exact tables |
| R-C-014 | IEC 60076-7 / IS loading-guide thermal limits (hot-spot reference ~98 °C, ageing doubling per ~6 K) | INFERRED (engineering knowledge) | Not obtained in this research | **Verify against the standard** |
| R-C-016 | Single-phase residential load causes phase imbalance, neutral current and extra losses on LV networks; smart-meter data can support LV control | INFERRED + literature | researchgate "Smart meter data as a basis for smart control in LV distribution networks"; general literature | General, not India-specific |
| R-C-020 | Tata Power-DDL behavioural DR on AutoGrid: FY24 1,01,000 enrolled, 16 events, avg 27,050 participants, 35 MW avg/event, 560 MW cumulative; ~2.2 lakh participants and ~1,900 MW cumulative by 2026 | VERIFIED (utility slides) + secondary | seforall.org TPDDL DSM initiatives (2024); aida-india.org TPDDL demand response (Jul 2026); delhinewslive.com (1,900 MW cumulative) | Mixed residential/C&I; no batteries |
| R-C-021 | BSES Rajdhani: behavioural EE reports; ADR PoC 1,005 kW avoided; 62% of surveyed residential customers willing | VERIFIED (utility slides) | seforall.org BRPL DSM initiatives (2024) | Small PoC |
| R-D-002 | CLASP/BEE 2024 household survey (~4,300 households): fans 99%, TV 55%, washing machine 22%, AC 13%, cooler 11%; thermal comfort 40% of use; upper-income rural 1,880 kWh/yr | VERIFIED | beeindia.gov.in report PDF (May 2026) | Survey frame mostly urban |
| R-D-003 | IRES 2020: average supply 20.6 h/day (urban 22.3, rural 19.9); 76% face unexpected interruptions; 6.8% have non-grid solutions (95% as backup) | VERIFIED | ceew.in "State of electricity access and coverage in India" (IRES 2020) | "Non-grid solution" ≠ inverter |
| R-D-004 | Prayas 2019 survey of 3,000 semi-urban/rural households: UP ~31% own inverters, Maharashtra <5%; UP stabilisers 28%; appliance damage reported by 47% in UP; supply ~22 h MH vs ~15 h UP | VERIFIED | Prayas "Energy consumption patterns in Indian households: insights from UP and Maharashtra" (Feb 2020); indiacoolingcoalition.org copy of the report | 2019, not urban |
| R-D-005 | LocalCircles May 2022: 41% use inverter/similar during outages (10,505 respondents) | Low-quality secondary | localcircles.com India electricity outages; statista summary | Self-selected online panel |
| R-D-006 | Prayas ESMI Maharashtra (2016–19): evening outage ~3 min/evening in megacity, ~7 min other municipal, ~18 min rural; Pune ~24 h supply; most outages in daylight | VERIFIED | energy.prayaspune.org "ESMI in Maharashtra"; "Quality of electricity supply"; watchyourpower.org reports | Historic period |
| R-D-007 | ~6.2 million inverters+UPS sold in 2025 (Ken Research); inverter-battery market ~US$1.0–1.1 bn, lead-acid ~85% | Market estimates | kenresearch.com; techsciresearch.com; mordorintelligence.com; imarcgroup.com | Paywalled reports; summaries only |
| R-D-008 | RDSS (MoP reply, data to 30 Jun 2026): 20.33 cr meters sanctioned (19.79 cr consumer, 52.53 lakh DT, 2.05 lakh feeder); installed 5.73 cr (5.53 cr consumer, 18.50 lakh DT, 1.85 lakh feeder); 7.24 cr smart meters nationally; Maharashtra leads (>1.33 cr); Jan 2026 NSGM: 1.2 million DT meters installed & communicating; RDSS sunset 31 Mar 2028 | VERIFIED (MoP) + secondary | powermin.gov.in reply PDF (Jul 2026; direct fetch blocked, content via search); tndindia.com "India's smart meter population at 7.24 crore"; kimbal.io RDSS update; smartutilities.net.in | Verify MoP PDF in browser |
| R-D-009 | National: 250 GW record on 30 May 2024 in solar hours; non-solar peak lower (~224 GW FY25); 25 Apr 2026 shortage 2.5 GW at 22:45; 12 Oct 2026 peak 251 GW at 15:48 with no shortage but 4,268 MW unmet at 19:00; typical peaks ~15:00 and 21:00–23:00 | VERIFIED via secondary reporting of Grid-India/CREA/IEEFA | business-standard.com (solar-power grid gaps, evening shortages); deccanherald.com (CREA); ieefa.org "Meeting India's peak power demand with clean energy" (Jul 2025); tribuneindia.com (Citi report) | Primary = Grid-India daily PSP reports |
| R-D-010 | MSLDC System Overview Report, Sep 2026: 15.25% of time <49.90 Hz; 48% of daily minimum frequencies at 17:00–19:59; curtailment on 17 days (29 events, 43.368 MU), 53% in 18:30–24:00; 4,074 MW thermal unavailable in non-solar hours; MSEDCL evening (18–20) shortfall in 64% of blocks, avg 554 MW (max 1,645 MW); reserve avg 46 MW, <10 MW in 93% of evening blocks; solar curtailed on 4 days (6.04 MU; peak 1,673 MW), 98% due to midday under-drawal; MSEDCL max 26,414 MW (12 Sep 11:00), state max 30,724 MW (28 Sep 16:00); daily peak at 19:00 on 26 days (2025) vs 4 days (2026) | VERIFIED (primary) | mahasldc.in/assets/shared/reports/System_Overview_Report2.pdf | Single month; read in full text extract |
| R-D-012 | MSEDCL peak ~26.5 GW (2025); ~27.2–27.4 GW (Apr 2026); state ~32.3 GW (May 2026) | Secondary | business-standard.com (Maharashtra utility); news reports | Used only for DFPO scale |
| R-D-020 | CEA: 60.63 GW storage need by 2029–30 (deck claim) | UNVERIFIED | Not re-found | Re-find CEA Optimal Generation Mix v2.0 |
| R-E-003 | MERC MSEDCL MYT order (Case 217/2024, from 1 Apr 2025): residential ToD rebate ₹0.80/kWh (FY26) → ₹1.00 (FY30) for 09:00–17:00; no residential peak charge; +20%/+25% evening ToD for some non-residential categories; MERC notes surplus sold at ~₹3/unit in solar hours; MSEDCL ~3.16 crore consumers | VERIFIED (press note) | merc.gov.in Press-Note MSEDCL MYT Order; mahadiscom.in MYT Order Case 217 of 2024 | Rebate applies to ToD/smart-metered consumers |
| R-E-004 | IEX DAM evening prices often at/near the ₹10/kWh ceiling in scarcity periods; midday low | VERIFIED range (secondary) + ASSUMPTION for model | Mendeley IEX dataset (doi:10.17632/7t5jg4ms99.1); news reports | Model uses ₹10 / ₹8 / ₹3 |
| R-E-006 | VoLL: MoP Resource Adequacy Guidelines (Jun 2023) example ₹140/kWh; Khanna & Rowe (2024) ₹124.22/kWh; diesel backup ~₹25–40/kWh | VERIFIED example + secondary | iisd.org "India budgeting for net zero FDRE" (Dec 2025); esig.energy resource adequacy report | VoLL is societal, not DISCOM cash |
| R-E-007 | Karnataka industrial cost of unserved power (1999 data): ₹22.10/kWh production loss | VERIFIED (old) | researchgate "Cost of unserved power in Karnataka, India" (Energy Policy) | Dated |
| R-E-010 | Standalone 2-h BESS tariffs: ₹1.48 lakh/MW/month (APTRANSCO Dec 2025), ₹1.97 (SJVN), ₹2.10–2.12 (GUVNL); viability benchmark ~₹2.3 | VERIFIED (secondary) | ieefa.org viability of standalone BESS tariffs 2025; pv-magazine-india.com (19 May 2026); saurenergy.com (SJVN) | Converted to ₹1,776–2,544/kW-yr in T7 |
| R-R-001 | MERC (DF & DSM) Regulations 2024 (No. MERC/Tech/Regulations/2024/702, gazette 19 Nov 2024): aggregator defined; DFPO 1.5% FY26, 1.5% FY27, 2% FY28, 2.5% FY29, 3.5% FY30 then 3.5%; ±₹0.20 cr/MW; ≥1 DF event in top-10 peak days; behind-the-meter BESS listed; discount rate 10.5%; baseline-based EM&V | VERIFIED (primary) | merc.gov.in/wp-content/uploads/2024/11/DSM-Regulations-English-and-Marathi.pdf | Read in full text extract |
| R-R-002 | ₹0.20 crore/MW incentive/disincentive ⇒ ₹2,000 per kW per year of obligation (MERC; also RERC) | VERIFIED (derived) | R-R-001, R-R-003 | Used in calc |
| R-R-003 | RERC DF/DSM Regulations 2026: DFPO 0.25% (FY27) → 2% (FY30); ±₹0.20 cr/MW to DISCOMs; FY27 preparatory; independent verification agencies; "DF Gateway"; diesel gensets excluded. KERC framework 2026 notified | Secondary | eqmagpro.com RERC DF/DSM Regulations 2026; yellowhaze.com; mercomindia.com (Karnataka) | Verify RERC gazette |
| R-R-004 | CERC Ancillary Services Regulations 2022: DR eligible on standalone or aggregated basis; SRAS/TRAS with 1 MW minimum, SCADA telemetry, 30 s/15 min/30 min (SRAS) and 15/60 min (TRAS) | VERIFIED | cercind.gov.in/Regulations/Ancillary-Service-Regulations-2022.pdf; scconline.com | Out of reach for a pilot |
| R-R-006 | Electricity (Rights of Consumers) Rules 2020, Rule 10: SERCs fix SAIFI/SAIDI and automatic compensation; 2024 amendment adds online reliability monitoring for cities over 1 lakh population (per MPERC order 20 Jun 2024); CSERC (Feb 2024) SAIFI standard 15/customer for class-A cities, compensation ₹500 | VERIFIED (orders) | mperc.in SAIFI/SAIDI order 20-06-2024; cserc.gov.in upload 20-02-2024; legalserviceindia.com | State specifics vary |
| R-S-001 | Luminous Power Technologies is a wholly owned Schneider subsidiary; market leader in inverters, top-2 in inverter batteries; revenue FY25 ~₹5,470 cr, FY26 est. ₹6,800–6,900 cr; 74% acquired 2011, remaining 26% Jan 2017 | VERIFIED | crisilratings.com Luminous rationale (17 Jul 2026); wikipedia (history) | — |
| R-S-002 | Schneider completed acquisition of Temasek's 35% in SEIPL (18 Dec 2025; ~€5.5 bn) | VERIFIED | se.com India press release; finanzwire.com; zeebiz.com | — |
| R-S-004 | AutoGrid sold to Uplight: agreed 14 Dec 2023, completed 9 Feb 2024; Schneider's Uplight interest 43.46%; €220 m impairment (H1 2024); Octopus majority owner of Uplight from Mar 2026 (secondary) | VERIFIED (Schneider H1 2024 accounts; Uplight) + secondary | se.com accounts-hy-results-2024.pdf; uplight.com/uplight-acquires-autogrid; marketscreener; kurrant.com (Octopus) | — |
| R-S-009 | Schneider PME protocols: Modbus TCP/RTU, ION, OPC DA/UA; SOAP web services; no documented public REST | VERIFIED (product docs/literature) | productinfo.schneider-electric.com; researchgate PME/Modbus paper | — |
| R-S-010 | No public Luminous developer API, charge-control interface or partner programme found | UNKNOWN (absence of evidence) | Search of luminousindia.com, app listings | Ask the mentor (`05` Q4) |

## 2. Source ledger (principal sources)

| Source | Type | Date | Used for | Reliability |
|---|---|---|---|---|
| `problem_statement.md`; yuvayodhatech.com (challenges, FAQ, terms) | Official | 2026 | Challenge text, rubric, deadlines | High |
| MSLDC System Overview Report (Sep 2026) | Official primary | Oct 2026 | Evening deficit, curtailment | High |
| MERC DF/DSM Regulations 2024 | Official primary | Nov 2024 | DFPO, aggregators, EM&V | High |
| MERC MSEDCL MYT press note (Case 217/2024) | Official | Mar 2025 | ToD rebate | High |
| CERC Ancillary Services Regulations 2022 | Official | 2022 | DR eligibility | High |
| CEA metering report (31 Mar 2024) | Official | 2024 | DT counts | High |
| MoP Rajya Sabha reply (Jul 2026) | Official | 2026 | RDSS progress | High (via search) |
| Prayas reports & ESMI | NGO research | 2017–2020 | Outages, inverter ownership | High for its sample |
| CEEW IRES 2020 | Research survey | 2020 | Supply hours | High for its sample |
| CLASP/BEE 2024 household survey | Official/NGO | May 2026 | Appliances | High |
| TPDDL / BRPL slides (SEforALL, AIDA) | Utility | 2024–2026 | DR precedents | Medium–high |
| CRISIL rating rationale (Luminous) | Rating agency | Jul 2026 | Ownership, revenue | High |
| Schneider H1 2024 accounts; press releases | Company | 2024–2025 | AutoGrid/Uplight, SEIPL | High |
| IEEFA, CREA, IISD | Think tanks | 2025–2026 | Peaks, BESS tariffs, VoLL | Medium–high |
| Mercom, T&D India, Business Standard, pv-magazine | Trade press | 2025–2026 | Secondary reports | Medium |
| Retail listings (Moglix, IndiaMART, dealers) | Commercial | 2026 | Specs, prices | Medium–low |
| Market research summaries (Ken, TechSci, Mordor, IMARC) | Commercial | 2025–2026 | Market size | Low–medium |
| LocalCircles | Online poll | 2022 | Inverter use | Low |

## 3. Assumptions register
See `05` §D (A-01…A-13) for the full table with criticality. The calc script labels each constant SOURCED, SOURCED-RANGE
or ASSUMPTION inline.

## 4. Source-conflict register

| ID | Topic | Conflict | Resolution / status |
|---|---|---|---|
| SC-01 | Inverter ownership | Lab defaults 35/65/80% vs Prayas MH <5% (semi-urban/rural), UP ~31%; LocalCircles 41% | Treat lab defaults as unsupported for Maharashtra; measure in field (U-04) |
| SC-02 | VPP / zero capex vs ₹900–1,200 retrofit | Round-1 deck says both "zero capex" and a retrofit sensor; "VPP" language vs no export | Withdraw "VPP"; state hardware status honestly |
| SC-03 | MERC/RERC DFPO | Deck/playbook figures vs gazette | **Resolved**: MERC 1.5%→3.5% (FY30), RERC 0.25%→2%, ±₹0.20 cr/MW verified (R-R-001, R-R-003). Trade-press headlines (saurenergy.com, energetica-india.net) report a "7%" target from the Aug 2024 draft; the notified text read here (§c, DFPO table) gives 1.5% → 3.5% and 3.5% thereafter — use the notified text |
| SC-04 | AutoGrid ownership dates | Deck: "acquired outright 2022", "sold Dec 2023" | Agreement Dec 2023, completion Feb 2024 (R-S-004) |
| SC-05 | Uplight "$1.5B" | Deck: Schneider "leads a $1.5B round" | 2021 consortium *valued* Uplight at ~$1.5 bn (secondary); reword |
| SC-06 | Cause of DT failures | Overload framing vs IEEMA "~90% moisture ingress" | Overload is a minor reported cause; weakens DT-overload premise |
| SC-07 | Pune evening outages | Product premise of frequent evening outages vs ESMI ~3 min/evening megacity | Target geography must be re-examined (peri-urban/rural or curtailment-prone feeders) |
| SC-08 | Deadlines | Older dates in repo planning vs FAQ (first-phase 4 Oct 2026) | Use the official FAQ |
| SC-09 | Renewable representation | Submission language on intermittency vs scalar AR(1) index in code | Disclosed as limitation; fix in MVP |
| SC-10 | Seeds | External playbook ran fresh seeds 20261201–30 that Stage 5M treats as burned | Do not cite playbook fresh-seed results as canonical |
| SC-11 | Smart-meter figures | Deck 4.05 cr installed (Jan 2026) vs MoP 5.53 cr consumer meters (30 Jun 2026) | Use MoP figures with date |
| SC-12 | v1 vs v2 benchmark numbers | 85/92/33 & 7,670.25 h (v1) vs 85/94/31 & 7,879.50 h (v2) | Never mix; cite version |
| SC-13 | Test counts | Stage 5M 1,010 tests (incl. parametrised) vs 559 `def test_` functions | Different counting units; tests not re-run here |
| SC-14 | Cycles/DoD | Deck "1,200+ cycles at 40% DoD" vs datasheets 1,200–1,250 at **80%** DoD | Use datasheet basis; lab caps DoD at 30%/50% |
| SC-15 | "90% of battery life fully charged" | Deck claim | No source found; UNVERIFIED — remove |
| SC-16 | Peak timing | Assumed evening residential DT peak vs MSEDCL system peak at 11:00 / state at 16:00 (agricultural day-feeders) | Separate system and DT levels; evening *deficit* (not peak) is the system problem |
