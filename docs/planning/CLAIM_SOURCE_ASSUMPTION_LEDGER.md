# Claim, Source and Assumption Ledger

> **Status: PROPOSAL — awaiting human approval.** Phase 0, 2026-10-21. This is a living register. It must be updated whenever a claim is used in the product, deck, video or report. Status labels are defined in README.

**Rules**
1. No claim is used externally unless its status is VERIFIED-PRIMARY or VERIFIED-SECONDARY and the "Used in" column is filled in.
2. An ASSUMPTION is never upgraded to a fact without a new evidence row.
3. Any regulatory claim marked INTERPRETATION carries the label "subject to legal/regulatory confirmation" wherever it is used.
4. Primary documents relied on must be archived under `research/sources/` with a provenance sidecar. This is a proposed MS1 task. Nothing has been archived yet.

The registers, and where each one lives:

| Register | Location |
|---|---|
| Material claims (C-) | §1 below |
| Engineering assumptions (EA-) | §2 below |
| Financial assumptions (FA-) | §3 below |
| Data provenance (DP-) | §4 below |
| Safety hazards (HZ-) | [PHYSICAL_FEASIBILITY_AND_SAFETY.md §8](PHYSICAL_FEASIBILITY_AND_SAFETY.md) |
| Product risks (PR-), external dependencies (X-), open questions (Q-) | RISKS_DEPENDENCIES_AND_OPEN_DECISIONS.md |
| Unresolved decisions (D-) | DECISIONS_REQUIRED_FROM_HUMAN.md |

---

## 1. Material claims register

Columns: ID · Claim (exact or paraphrased deck/brief wording) · Category · Source (title, publisher, date, location) · URL · Evidence summary · Status · Confidence and limitations · Used in · Next action.

### 1.1 Storage need, grid and market context

| ID | Claim | Cat. | Source | URL | Evidence | Status | Confidence / limits | Used in | Next action |
|---|---|---|---|---|---|---|---|---|---|
| C-001 | CEA estimates 60.63 GW of storage needed by 2029–30: 18.98 GW PSP (128.15 GWh) + 41.65 GW BESS (208.25 GWh) = 336.4 GWh | Scientific/market | CEA, *Report on Optimal Generation Capacity Mix for 2029-30, Version 2.0*, April 2023 (uploaded May 2023) | https://cea.nic.in/wp-content/uploads/notification/2023/05/Optimal_mix_report__2029_30_Version_2.0__For_Uploading.pdf (this address gave "not found" on 28 December 2026) | Figures match across Power Line (Jun 2023) and KNN. Some 2025 coverage cites 18.2 GW PSP | VERIFIED-SECONDARY | High for the numbers. Exact page/table not yet captured because the PDF is behind a CAPTCHA wall | Deck slide 2 | Download manually; record page and table in `research/` |
| C-002 | "100% of that pipeline is centralised (SECI/NTPC/NHPC)" | Market | Deck slide 2 | — | No source. The draft NEP 2026 explicitly promotes consumer-side and DISCOM-led storage. Some BTM BESS programmes exist (e.g. BRPL standalone BESS, DISCOM tenders) | **CONTRADICTED / overstated** | Low | Deck | Remove "100%". Say "predominantly utility-scale and tender-led" with a source |
| C-003 | Solar output falls toward evening as residential demand rises; the evening net-load peak | Scientific | EAC-PM Working Paper EAC-PM/WP/53/2026, "The Duck and The Camel", 2026-07-03 | https://eacpm.gov.in/wp-content/uploads/2026/07/2026.07.03_Working_Paper_Current.pdf | A search summary reports DAM prices pinned at ₹10 from midnight to 05:00 and from 18:30 onward, and below ₹2 between ~07:45 and 14:00 on 21 May 2026. The May monthly-average daily peak price rose from ₹8.08 (2023) to ₹9.71/kWh (2026) | VERIFIED-SECONDARY (PDF did not open: TLS error) | Medium-high for the price-shape pattern. It is a working paper (authors' views) | New: value-timing argument | Open the PDF manually and archive it |
| C-004 | RDSS: "4.05 crore smart meters installed of 19.79 crore sanctioned (Jan 2026)" | Market | MoP reply, Rajya Sabha Unstarred Q.943, answered 27.07.2026; PIB PRID 2200456 (Dec 2025) | https://www.powermin.gov.in/static/uploads/2026/07/f59419a881df9acc24bed8753f6d9fda.pdf | Latest official figures: **5.73 crore installed under RDSS (7.24 crore all schemes) as of 30.06.2026**. **20.33 crore smart meters** sanctioned, covering 19.79 crore *consumers* plus DT and feeder meters. The scheme was extended to 31 Mar 2028 | Deck figure **OUTDATED and conflated** (consumers vs meters) | High (secondary-consistent; PDF returned 403) | Deck slide 2 | Replace with the 30.06.2026 figures and quote the exact wording |
| C-005 | ToD tariff mandated: C&I >10 kW by 1 Apr 2024; other non-agricultural consumers by 1 Apr 2025; immediately on smart-meter installation | Regulatory | MoP, Electricity (Rights of Consumers) Amendment Rules, 2023 (notified 14.06.2023), Rule 8A; PIB PRID 1934673 | https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=1934673 | Text confirmed by PIB and LegitQuest. Peak/solar-hour multipliers come from the draft; whether they survived into the final text is not confirmed | VERIFIED-SECONDARY (rule text via LegitQuest) | High for dates. State implementation varies and is not verified | Deck slide 8 | Check state tariff orders (KERC, RERC, MERC) for domestic ToD actually in force |
| C-006 | BESCOM domestic tariff is a flat ₹5.80/unit | Economic | KERC MYT tariff order dated 27.03.2025 (FY26–FY27), as reported by Deccan Herald and bill calculators | — | Third-party sources agree on ₹5.80/kWh flat for FY26 and FY27, fixed charge ₹150/kW from 1 Apr 2026, plus a FY25 true-up charge (~56 p/unit from May 2026). The KERC order was not opened | VERIFIED-SECONDARY (weak: calculators and news) | Medium | Deck slides 2 and 8 | Archive the KERC order. Note the Gruha Jyothi effect (C-007) |
| C-007 | Karnataka Gruha Jyothi: free electricity up to the 12-month average + 10%, capped at 200 units/month | Economic/adoption | Bill-calculator summaries of the scheme | — | Several sources agree. **Implication:** many low-income target households pay ₹0 marginal tariff, so bill savings give them no incentive | VERIFIED-SECONDARY (weak) | Medium | New: adoption analysis | Verify against a Government of Karnataka order. Check equivalent schemes in the target state |
| C-008 | IEX DAM price ceiling ₹10/kWh. Evening and night blocks frequently at the cap in 2026. HP-DAM up to ₹20 | Market | EarthSync analysis (Jun 2026); energymap.in; EAC-PM WP (C-003); scanx (Apr 2026) | various | June 2026 DAM: 08–16 h average ₹1.63; 18–23 h average ₹8.10; 91–97% of 21:00–23:00 blocks at the ₹10 cap | VERIFIED-SECONDARY | Medium-high. Should be rebuilt from IEX market data directly | New: economics | Download IEX DAM/RTM data for a defined period; archive with terms of use |

### 1.2 Regulation and market mechanisms

| ID | Claim | Cat. | Source | URL | Evidence | Status | Confidence / limits | Used in | Next action |
|---|---|---|---|---|---|---|---|---|---|
| C-010 | Rajasthan: RERC DF/DSM Regulations 2026 notified; DFPO 0.25% (FY27, preparatory) → 1% (FY28) → 1.5% (FY29) → 2% (FY30) of the previous year's peak; ₹0.20 Cr/MW incentive and disincentive | Regulatory | RERC Notification No. RERC/Secy/Reg.165, Jaipur, 17 Apr 2026; *Rajasthan Raj-Patra* Part 7, 15 Jun 2026, pp. ~194–219. Reg. 1(3)–(4); Reg. 3.4.1(c)–(d) | https://www.eqmagpro.com/wp-content/uploads/2026/08/Reg165-31-56_compressed.pdf (mirror of the Gazette pages; the RERC site page was not found) | Gazette text read in this session. Reg. 3.4.1(d): "Distribution Licensee shall be eligible for an incentive of INR 0.20 Crores for every MW achieved in excess of DFPO", with an equal disincentive and none in the first (preparatory) year. Effective on Gazette publication; DFPO from 1 Apr 2026 | **VERIFIED-PRIMARY** (Gazette scan via mirror) | High. The mirror is not the official RERC host, so obtain the official copy | Deck slides 5 and 8 | Archive the official RERC copy |
| C-011 | "Aggregator earns [₹0.20 Cr/MW] for over-achievement … a share flows to households" | Regulatory/economic | Deck slide 8 | — | **The regulation gives the incentive to the Distribution Licensee** (Reg. 3.4.1(d)). Aggregators are "registered with the Distribution Licensee" (Reg. 2.1(b)) and their costs "are embedded in the programme costs" (Reg. 3.4.1(f)). No aggregator payment rate is specified | **CONTRADICTED** | High | Deck slide 8 (business model) | Rewrite: aggregator revenue would be a **contract price negotiated with a DISCOM**, bounded above by the DISCOM's marginal DFPO value. INTERPRETATION; needs legal confirmation |
| C-012 | RERC regulations name behind-the-meter battery storage and aggregators | Regulatory | RERC Reg. 3.4.1(f)(iii) and (x); Reg. 2.1(b) and (m) | as C-010 | (iii) "behind-the-meter battery energy storage systems in accordance with RERC BESS Regulation"; (x) "Centralised procurement of demand flexibility from the aggregators". DF Gateway is defined (2.1(m)) | **VERIFIED-PRIMARY** | High for the text. **Whether existing inverter/UPS batteries qualify under the "RERC BESS Regulation" is unknown** | Deck slide 5 | Read the RERC BESS Regulation (X-03, Q-01) |
| C-013 | RERC: consent, withdrawal, aggregator switching, data protection, EMV | Regulatory | RERC Reg. 3.4.1(f)–(g); Ch. III, Regs. 10–17 | as C-010 | "willful consent", awareness of withdrawal rights, free switching between aggregators, no third-party sharing of load data "without explicit, revocable consent, except for … settlement and verification by the IVA". EMV via IPMVP options A–D, deemed savings, or large-scale data analysis. IVAs are separate from aggregators | **VERIFIED-PRIMARY** | High | New: requirements FR-CON, FR-MV | Map each provision to a requirement (done in PRODUCT_REQUIREMENTS) |
| C-014 | RERC cost-effectiveness: TRC main hurdle, RIM, LRIRIM (< ₹0.005/kWh or 0.05%); avoided purchase = ΔS/[(1−TL)(1−DL)]; APPC = APP × R; 5% escalation; WACC discount; "warrantied life" | Regulatory/economic | RERC Regs. 5–7, Annexure 2 | as C-010 | Formula text read in this session | **VERIFIED-PRIMARY** | High | New: economics model | Implement as the "RERC test mode" in the economic model |
| C-015 | Maharashtra: MERC DF/DSM Regulations 2024 set a DFPO with ₹0.20 Cr/MW incentive and disincentive | Regulatory | MERC (Demand Flexibility and DSM – Implementation Framework, Cost-effectiveness Assessment; and EM&V) Regulations, 2024 | https://merc.gov.in/regulation_type/current-regulations-demand-side-management/ | Final text through LegitQuest: DFPO 1.5% (FY26), 1.5% (FY27), 2.0% (FY28), 2.5% (FY29); FY30 not captured. ₹0.20 Cr/MW incentive and penalty (CEEW summary). The draft had 3%→7% | VERIFIED-SECONDARY | Medium; the Gazette was not opened | Deck slide 5 | Archive the MERC final text and Statement of Reasons |
| C-016 | Karnataka (KERC) notified a DF/DSM framework (reported Mar 2026) with ₹2 million/MW tied to DFPO | Regulatory | Mercom India, 2026-03-24 (paywalled); EQ Mag draft (Oct 2025) | https://www.mercomindia.com/karnataka-notifies-framework-for-demand-flexibility-and-demand-side-management | Headline confirmed; details unread | REPORTED-UNVERIFIED (detail) | Low-medium | — (the deck uses BESCOM but not KERC DF) | Obtain the KERC regulation. Relevant if Bengaluru stays the demo geography |
| C-017 | CERC Ancillary Services Regulations 2022 recognise demand response for SRAS/TRAS | Regulatory | CERC (Ancillary Services) Regulations, 2022 | https://www.cercind.gov.in/Regulations/Ancillary-Service-Regulations-2022.pdf | DR is eligible on a standalone or aggregated basis. SRAS requires SCADA telemetry, a response within 30 s and full delivery within 15 min. Grid-India's revised SRAS procedure says DR may be included **once baseline methodologies are established** | VERIFIED-SECONDARY (regulation PDF not opened) | Medium. **Not a near-term revenue path** for residential inverter fleets | Deck slide 5 | State clearly that it is not accessible in practice today |
| C-018 | DPDP Act 2023 enacted; DPDP Rules 2025 notified 13 Nov 2025; consent-manager provisions from 13 Nov 2026; core obligations from 13 May 2027 | Regulatory | MeitY G.S.R. 846(E) and 843(E) | (Gazette; via India Briefing and Legal500) | Consistent secondary reporting | VERIFIED-SECONDARY | High | Deck slide 5; privacy design | Archive the Gazette notification |
| C-019 | Draft National Electricity Policy 2026 proposes aggregators, DR through aggregators, consumer storage, DISCOM-led storage for small consumers | Regulatory | MoP, Draft NEP 2026 (released for consultation 20 Jan 2026) | https://www.powermin.gov.in/static/uploads/2026/06/0593dd0f9b721abdb5227d7ddf5ca439.pdf | Secondary quotes of clause (7) and Ch. 9 | VERIFIED-SECONDARY. **DRAFT, not policy** | Medium | New | Label "draft" everywhere |
| C-020 | "Three regulators, three consecutive years, one direction" | Narrative | Deck slide 5 | — | The broad direction is supported (C-010, C-015, C-016, C-019). The chronology on the slide mixes in Schneider corporate events (C-040..C-042) | Partially supported | — | Deck | Remove the corporate-strategy thread (see C-042) |

### 1.3 Household battery, inverter and hardware facts

| ID | Claim | Cat. | Source | URL | Evidence | Status | Confidence / limits | Used in | Next action |
|---|---|---|---|---|---|---|---|---|---|
| C-030 | Typical home UPS: on mains, loads are bypassed to mains and the battery is charged; on failure, the unit transfers to the inverter within ~10–20 ms | Technical | Luminous Eco Volt catalogue (transfer time 10 ms; mains-mode output "same as input"; recharge 10–12 h); Luminous manual summaries; third-party explainers | https://www.slideshare.net/slideshow/eco-volt-catalogue/69089627 | Consistent across sources | VERIFIED-SECONDARY | Medium-high for this product class. Topology varies by model | Physical feasibility §2 | Archive 3–5 OEM manuals (X-05) |
| C-031 | Charging current up to ~17 A (Eco Volt 850, 12 V); selectable low/medium/high; battery type selectable (flat/tubular/SMF) | Technical | Luminous Eco Volt specs (third-party copy); catalogue | https://www.electricallearner.com/luminous-eco-volt-850-inverter-user-manual/ | ~17 A × ~14 V ≈ 240 W DC, ≈ 280–320 W AC drawn during bulk charge | VERIFIED-SECONDARY (weak) | Medium | Rebound model (EA-09) | Confirm from the OEM PDF; measure in S-1 |
| C-032 | Connected inverters with telemetry exist (Luminous Zelio Wi-Fi app shows backup time, load %, battery %, charge time, input voltage, power-cut trend) | Technical/competitive | App Store / Play Store listings; Saur Energy launch article | https://apps.apple.com/lc/app/zelio-wi-fi/id1397281286 | Read telemetry confirmed. **Remote control of charging or mode is not confirmed** | VERIFIED-SECONDARY | Medium | Option D | Ask the OEM / inspect the app (Q-04) |
| C-033 | "₹900–1,200 retrofit (ESP32 + CT clamp + relay), no rewiring" | Economic/technical | Deck slides 3, 4, 8 | — | Indicative component prices from listings in this session: ESP32 dev module ₹209–370; INA226 ₹139–529; BIS 16A energy-monitoring smart plug ₹599–1,000. A safe, enclosed, certified, connected unit with DC sensing and protection plus installation is materially more. **A relay that interrupts the inverter's mains input is rewiring of a mains circuit** unless done by a certified plug-in device | **CONTRADICTED** ("no rewiring"; cost as an installed figure) | Medium | Deck | Replace with the BOM tiers in PHYSICAL §6 |
| C-034 | SCT-013-000: split-core CT, 100 A : 50 mA (1:2000), ±1% (vendor), needs an external burden, AC only, 50 Hz–1 kHz | Technical | YHDC datasheet copies and distributor pages | https://poweruc.com/product/current-transformers-sct013 | Consistent; vendor linearity claims vary (0.2%–3%) | VERIFIED-SECONDARY | High that it is AC-current-only. **It cannot measure battery DC current or SOC** | Deck slide 4 | — |
| C-035 | "Lead-acid batteries hold 1,200+ cycles at 40% DoD, so grid service barely touches backup life" / "~3,000 cycles at 20% DoD vs ~300 at 100%" | Technical | Deck slides 3 and 4 | — | Vendor listings: Exide Solar C10 150 Ah: 1,200 @80%, 3,000 @50%, 5,000 @20% DoD. Luminous LPTT12150H: 1,500 @80% DoD. Test conditions unknown. Note these are **solar** C10 batteries; "inverter" C20 flat/tall-tubular products differ. "~300 at 100%" is unsourced | **Unsupported as phrased** | Low-medium. Daily cycling interacts with high temperature, partial-state-of-charge and incomplete recharge | Deck slides 3 and 4 | Obtain manufacturer datasheets for inverter (C20) models. Model wear as a range (EA-07) |
| C-036 | "90%+ of a typical inverter battery's life spent fully charged, doing nothing" | Technical | Deck slide 3 | — | No source. Plausible only in low-outage areas; in high-outage areas batteries cycle often | REPORTED-UNVERIFIED | Low | Deck slide 3 ("the one fact worth repeating") | **Do not use** until outage-frequency data supports a segment-specific version |
| C-037 | 150 Ah tall-tubular battery price ₹11,000–16,000 (2026); exchange value of a used battery ₹4,000–5,500 | Economic | CashKaro (updated 2026-09-28); LithiumInverter.in; IndiaMART listings; LN Batteries (Apr 2026) | various | Consistent ranges | VERIFIED-SECONDARY | Medium | Economics (FA-05) | Refresh before submission |
| C-038 | "Millions of Indian households already own inverter/UPS batteries" | Market | Deck slide 3 | — | No representative national ownership rate was found. A LocalCircles 2022 poll (self-selected, urban-leaning, n = 10,505) had 41% of respondents using inverters during outages. Market reports value inverter batteries at ~US$1.0 B (2025) | Plausible but **UNQUANTIFIED** | Low | Deck | Find CMIE CPHS / NSS / IRES microdata; meanwhile say "large but unquantified installed base" |

### 1.4 Precedents, competitors and corporate relationships

| ID | Claim | Cat. | Source | URL | Evidence | Status | Confidence / limits | Used in | Next action |
|---|---|---|---|---|---|---|---|---|---|
| C-040 | "Schneider Electric leads a $1.5 B funding round in Uplight (2021)" | Corporate | Uplight/AES coverage | https://uplight.com/press/uplight-to-acquire-autogrid/ | In 2021 Rubicon sold its majority stake in Uplight **at a ~$1.5 B valuation** to buyers co-led by Schneider. **It was a valuation, not a $1.5 B round** | **CONTRADICTED as worded** | Medium | Deck slide 5 | Remove |
| C-041 | Schneider acquired AutoGrid (2022) and sold it to Uplight (announced 14 Dec 2023, closed 9 Feb 2024) | Corporate | Uplight press release; MarketScreener; AES SEC filings | as C-040 | Confirmed. In 2026, Octopus Energy is taking a majority stake in Uplight; Schneider keeps a minority | VERIFIED-SECONDARY | High | Deck slide 5 | Remove from the pitch (C-042) |
| C-042 | "This is the pitch most directly aligned with what Schneider Electric has already spent real money betting on, twice" | Narrative | Deck slide 10 | — | Speculative inference about sponsor strategy. It risks implying endorsement, and judges may read it as flattery | **Do not use** | — | Deck slides 5 and 10 | Remove. Keep the hackathon relationship factual only |
| C-043 | Schneider Electric is the majority/full owner of Luminous Power Technologies (a leading Indian home-inverter OEM) | Corporate | Business Standard (2011, 74% for ₹1,400 Cr); Planify (says 100% after 2017) | https://www.business-standard.com/article/companies/schneider-takes-over-luminous-for-rs-1-400-cr-111060100050_1.html | 74% in 2011 confirmed; 100% from 2017 is weakly sourced | VERIFIED-SECONDARY (74%) / unverified (100%) | Medium | New: Option D context | **Never imply that Luminous or Schneider supports UrjaSetu.** Record as context only |
| C-044 | Schneider acquired Zenatix (Indian IoT building EMS) | Corporate | Zenatix announcement (X, 2024-03-28); PitchBook | https://x.com/zenatix_/status/1772919841055220145 | Dates disagree (2023 vs 2024) | VERIFIED-SECONDARY | Medium | — | Context only |
| C-045 | Octopus Saving Sessions: 200k+ households in the first session, 59% average reduction in a single hour, zero new hardware, points-based payment | Precedent | Octopus Energy press releases (Nov 2022); Octopus analysis PDF | https://octopus.energy/press/believe-it-or-watt-octopus-energy-customers-provide-108mw-of-grid-flexibility-in-first-saving-session-equivalent-of-a-gas-power-station/ | 15 Nov 2022, 17:00–18:00: >200k households, 108 MW, 59% average reduction vs normal use (Octopus's own preliminary figures). Winter 2022/23: ~700k households, 1.86 GWh, 188 MW peak, >£5.4 M paid | VERIFIED-SECONDARY (company-reported) | Medium (self-reported; baseline method matters) | Deck slide 6 | Note that it is **behavioural load reduction measured by smart meters, not battery dispatch**, and was paid through the NG ESO Demand Flexibility Service |
| C-046 | Tesla/South Australia VPP: "~$64.17 M total project cost; ARENA ~$8.2 M"; Phase 3A targeted Housing SA tenants | Precedent | ARENA project page and Lessons Learnt Report 2 (Aug 2022) | https://arena.gov.au/projects/tesla-virtual-power-plant/ | ARENA $8.2 M, SA Gov $10 M, CEFC $30 M loan, Tesla $18 M; ~$60.6 M for the 4,100-home expansion. Tenants received **new 5 kW PV + 13.5 kWh Powerwall** | Partially verified ($64.17 M not found) | Medium | Deck slide 6 | Use the ARENA figures with a citation. Emphasise that new hardware was installed |
| C-047 | sonnenCommunity, "Europe's largest virtual home battery network (self-described)" | Precedent | sonnen marketing | — | Not checked in this session | REPORTED-UNVERIFIED | Low | Deck slide 6 | Check, or drop |
| C-048 | "Confirmed by direct competitive search: no Indian residential-battery VPP or aggregator startup found" | Competitive | Deck slide 6 | — | This session's search also found none, **but a null search proves nothing**. Strong adjacent players were found: TPDDL behavioural DR (2.2 lakh consumers in 2026, smart-meter based); TPDDL–AutoGrid residential AC DR; BRPL BESS; Zenatix; OEM connected inverters (C-032); utility-scale BESS developers | **Overclaim** | — | Deck slide 6 | Replace with a documented search method and an adjacent-player map (PRODUCT_REQUIREMENTS §1.5) |
| C-049 | Tata Power-DDL behavioural DR: FY22 pilot 2,000 customers, 7.7 MW cumulative; FY24 1.01 lakh customers, 560 MW cumulative, 35 MW average shed/event over 16 events; residential pilot 21% average reduction | Precedent/competitive | TPDDL deck at SEforALL (14 May 2024); TPDDL website; CEEP study; news (Oct 2026) | https://www.seforall.org/system/files/2024-05/TPDDL_DSM%20initatives%20in%20Tata%20Power%20Delhi%20Distribution%20Limited.pdf | Consistent. "Cumulative MW" is a sum across events, **not** simultaneous capacity | VERIFIED-SECONDARY | Medium-high | New: competitive alternative | Use it as the main "why not just behavioural DR?" counterargument |
| C-050 | India had ~11 documented DR pilots, 2012–2025 (CEEW count) | Precedent | Secondary citation of CEEW | — | Not opened | REPORTED-UNVERIFIED | Low | — | Find the CEEW report |

### 1.5 Hackathon facts

| ID | Claim | Cat. | Source | URL | Evidence | Status | Confidence / limits | Used in | Next action |
|---|---|---|---|---|---|---|---|---|---|
| C-061 | Challenge 03 deliverables: write-up, architecture diagram, design artefacts; **a measurable reliability improvement against a defined baseline**; ownership/O&M model and unit economics for low-income users; software prototype or simulation encouraged but not mandatory; **no physical hardware build expected** | Programme | yuvayodhatech.com/challenges | https://www.yuvayodhatech.com/challenges | Fetched in this session | VERIFIED-PRIMARY | High | Requirements FR-REL, FR-ECO | Map to deliverables (RTM) |
| C-062 | "Submissions must not contain unauthorized AI-generated content or plagiarized material"; must be the team's own original work | Programme | YouNoodle competition page | https://apply.younoodle.com/showcase/competition/yuva_yodha_tech_hackathon_2026 | Fetched in this session. "Authorized" is not defined | VERIFIED-PRIMARY | High; ambiguous scope | Governance | AI assistance is disclosed in the `README.md` |

### 1.6 Communications regulation

| ID | Claim | Cat. | Source | URL | Evidence | Status | Confidence / limits | Used in | Next action |
|---|---|---|---|---|---|---|---|---|---|
| C-070 | Commercial SMS in India (including transactional alerts) requires DLT registration: principal entity, header (sender ID) and content templates, under TRAI TCCCPR 2018; templates scrubbed at the network | Regulatory | Vendor guides (Exotel, Telerivet, SMSHorizon), 2024–2026 | https://support.exotel.com/support/solutions/articles/3000096504-trai-regulations-on-commercial-communications-dlt-portal-sms-in-india | Consistent vendor descriptions; TRAI text not opened | VERIFIED-SECONDARY (vendor) | Medium | Messaging (FR-MSG-03) | Read the TRAI TCCCPR text before Level B |

---

## 2. Engineering assumptions register (EA-)

Every value is a **configurable parameter** in the simulator, with a default and a range. The "Validation" column says what evidence would replace the assumption.

| ID | Assumption | Default | Range for sensitivity | Basis | Validation |
|---|---|---|---|---|---|
| EA-01 | Battery nominal capacity (lead-acid, 12 V) | 150 Ah (1.80 kWh) | 100–220 Ah; 24 V systems 2 × 150 Ah | Common product sizes (C-031, C-037) | Household survey S-2 |
| EA-02 | Usable fraction of nominal at evening discharge rates (C/5–C/8 vs a C/10–C/20 rating) | 0.85 | 0.70–0.95 | Rate-dependent capacity of lead-acid (Peukert behaviour) | Bench test S-1 |
| EA-03 | State of health (SOH) distribution of the installed fleet | mean 0.80, sd 0.12 | 0.5–1.0; 10% of fleet "unknown" | Batteries are typically 0–5 years old; not measured | Survey plus capacity test |
| EA-04 | Temperature effect on available capacity | −1%/°C below 25 °C; ageing doubles per +10 °C | — | General lead-acid behaviour; needs datasheets | OEM datasheets |
| EA-05 | Inverter discharge efficiency (AC out / DC in) at 20–40% load | 0.80 | 0.70–0.90 | Low-frequency transformer inverters lose relatively more at part load | S-1 |
| EA-06 | Battery charge acceptance and charger efficiency (DC stored / AC drawn) | 0.70 | 0.60–0.85 | Coulombic losses plus transformer charger losses | S-1 |
| EA-07 | Cycle-life curve, lead-acid tubular | interpolate 5,000@20%, 3,000@50%, 1,200@80% | ×0.5 to ×1.2 | Vendor claims (C-035), derated for heat and PSoC | OEM data plus literature |
| EA-08 | Round-trip AC→AC efficiency (derived = EA-05 × EA-06 × EA-02 effects) | ~0.55 | 0.45–0.70 | Derived | S-1 |
| EA-09 | Post-event recharge: starts **immediately** on mains reconnection, CC at 10–17 A, then taper; ~4–6 h to restore 40% DoD | 12 A bulk | 6–17 A | Standard UPS behaviour (C-030, C-031) | S-1 |
| EA-10 | Inverter-backed circuit load during 18:00–22:00 (what the battery can actually displace) | 0.20 kW mean | 0.08–0.45 kW; lognormal | Lights, fans, TV, router on the backed circuit; heavy loads are usually not backed | Survey S-2 plus smart-plug logs |
| EA-11 | Inverter input connection type | 60% plug-connected (EP-2 eligible) | 20–90% | Many home UPS units plug into a wall socket; not verified | **Survey S-2 (critical)** |
| EA-12 | Household compliance with a behavioural request (EP-1) | 0.45 | 0.2–0.7 | TPDDL residential BDR showed ~21% *energy* reduction, not compliance; assumption only | Pilot |
| EA-13 | Probability a grid outage starts during or within 3 h after an event | 0.05 per event | 0.01–0.30 by area segment | Area-dependent; IRES 2020 reports ~20 h/day average supply (2019 data) | DISCOM reliability indices / SAIDI data |
| EA-14 | Household evening peak demand (whole home) | 0.6 kW low-income; 1.2 kW middle | 0.3–2.0 kW | Not verified; the deck used 1.2 kW | Smart-meter data (X-04) |
| EA-15 | Telemetry availability (EP-2/EP-3) | 0.95 per 15-min interval | 0.7–0.99 | Wi-Fi availability in low-income homes is uncertain | Pilot |
| EA-16 | SOC estimate uncertainty (1σ) by method: voltage-only at rest ±10%; under load ±20%; coulomb counting with periodic reset ±7%; OEM BMS ±5% | — | — | General battery-estimation practice; to be measured | S-1 |
| EA-17 | Transfer interruption (10–20 ms) is harmless to backed loads | true for UPS mode | — | The inverter is designed for it (C-030) | S-1 |
| EA-18 | Feeder/DT topology for the synthetic demo | 1 feeder, 4 DTs × 100 homes | 40–5,000 homes | Illustrative | DISCOM data |
| EA-19 | Event-window duration | 2 h (19:00–21:00) | 1–3 h | Aligned to the evening net-load peak (C-003) | Price/feeder data |
| EA-20 | Lithium (LFP) inverter-battery share | 5% | 0–30% | Emerging product class | Market data |

## 3. Financial assumptions register (FA-)

All values are scenario inputs. None is presented as revenue. See ECONOMIC_MODEL.

| ID | Assumption | Default (₹) | Range | Basis / status |
|---|---|---|---|---|
| FA-01 | Device tier cost, EP-2 (certified smart plug) | 900 | 600–1,600 | Listings Oct 2026 (C-033) |
| FA-02 | Device tier cost, EP-3 (plug + battery monitor) | 3,000 | 2,000–5,000 | Estimate; needs quotes |
| FA-03 | Install / onboarding visit | 400 | 0–1,000 | Assumption |
| FA-04 | Communications per home per year (SMS/IVR/data) | 120 | 50–600 | Assumption; DLT/IVR vendor quotes needed |
| FA-05 | Battery replacement cost, 150 Ah tubular | 13,000 | 11,000–16,000 | C-037 |
| FA-06 | DFPO marginal value to the DISCOM | ₹0.20 Cr/MW-yr | 0–0.40 | C-010 (incentive or avoided penalty; count once) |
| FA-07 | Power-purchase price by time block | Profile: ₹10 (18:30–24:00), ₹8 (00–06), ₹2 (08–16) | ±40% | C-003, C-008 (DAM shape) |
| FA-08 | T&D losses (TL, DL) | TL 3.5%, DL 15% | DL 8–25% | Placeholder; use state ARR values |
| FA-09 | Participant credit per event | 10 | 0–30 | Design parameter |
| FA-10 | Platform operating cost per home per year | 150 | 60–400 | Assumption |
| FA-11 | Discount rate (WACC) | 10% | 8–14% | RERC requires WACC (C-014); value is an assumption |
| FA-12 | Escalation of benefits | 5% | — | RERC Reg. 7 (C-014) |
| FA-13 | Measure life (device) | 5 yr | 3–7 | "Warrantied life" rule (C-014) |
| FA-14 | Network-deferral value (DT upgrade avoided) | 0 by default | 0–₹3,000/kW-yr | **Unknown; requires DISCOM data. Excluded unless provided** |

## 4. Data provenance register (DP-)

| ID | Dataset | Origin | Licence / terms | Real or synthetic | Status |
|---|---|---|---|---|---|
| DP-01 | Deck illustrative solar/demand curve (13 points) | Hand-entered in the deck workbook | Own work | **Illustrative**, not data | Do not reuse as data |
| DP-02 | Deck fulfilment series D0–D13 | Hand-entered; source run unknown | Own work | Unknown provenance | Do not reuse |
| DP-03 | Synthetic feeder and household load (proposed) | Generated by `urjasetu.sim` with a seed | Own | **SYNTHETIC** | Proposed (MS2) |
| DP-04 | Historical hourly temperature and irradiance for the chosen city (proposed) | Open-Meteo historical API or NASA POWER | Open-Meteo CC BY 4.0 (attribution); NASA POWER open | Real (reanalysis/model) | Proposed; cache the file plus its hash |
| DP-05 | IEX DAM/RTM price history (proposed) | IEX market data | Check IEX terms before redistribution | Real | Proposed (X-06) |
| DP-06 | State or regional demand (proposed) | Grid-India / SLDC published reports | Public reports; check terms | Real (aggregate) | Optional, P1 |
| DP-07 | Bench-test logs (proposed) | Experiment S-1 | Own | Real (lab) | Pending D-07 |
| DP-08 | Household survey (proposed) | Experiment S-2 | Own; consent required; pseudonymised | Real | Pending D-07; needs a consent protocol |
