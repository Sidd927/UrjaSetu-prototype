# Frontend Research and Design Direction

_Phase 2 (`phase-2/experience-design`), 2026-10-21. Time-boxed research before implementation. Every tool listed as "accessible" was actually tested from this environment._

## 1. Starting point (audit of `phase-1/prototype-build` @ c299607)
- Vite 8 + React 19 + TypeScript 7, Recharts 3, self-hosted Barlow / Barlow Condensed / Noto Sans Devanagari. Hand-written CSS (~135 lines of tokens + rules), no component library, no router. About 1,400 lines across 11 views.
- FastAPI serves `web/dist` with an SPA catch-all, so client-side routes such as `/app/...` need no backend change.
- Baseline before any change: ruff clean, mypy clean, **92 passed / 1 skipped**, production build 705 kB JS (204 kB gzip).
- Main problems found by rendering every view (screenshots kept locally in `.qa/before/`, not committed):
  1. There was no landing page; `/` opened straight onto a dense dashboard.
  2. The hierarchy was flat. Every view was a stack of identical white panels and tables, and the verdict was a paragraph.
  3. Feeder diagram: nameplate text overflowed its box, home dots were 4 px with `<title>` tooltips only, and there was no selection or keyboard access.
  4. Charts: reference-line labels were clipped ("su", "rat") and the colours were hard-coded hex values.
  5. Scenario lab: 14 ungrouped sliders, no indication of what had changed from the preset, and the only run feedback was a disabled button.
  6. Mobile: the navigation filled the whole first screen.
  7. API bundles (~1 MB JSON) were served uncompressed.

## 2. Tools investigated
| Tool | Best at | Accessible here? | Output usable in this repo? | Decision |
|---|---|---|---|---|
| **Google Stitch** (MCP) | Text-to-UI mock screens and design-system docs | **Yes.** The MCP is connected and authenticated (existing projects listed) | Static HTML/Tailwind screens; no data binding | Not used. It would create artefacts in the owner's account, and its output is generic, Tailwind-based and static. The product-specific SVG work had to be hand-built anyway |
| v0 (Vercel) | React/Next + shadcn components from prompts | No: needs a Vercel account and browser session | Yes, but Next/Tailwind/shadcn oriented | Not used; documentation and patterns reviewed only |
| Lovable | Full-stack app scaffolds, GitHub sync | No: needs an account; cannot import an existing repo | React + Tailwind + Supabase; would fight the FastAPI stack | Not used |
| Bolt.new | Browser IDE app generation | No: needs an account | Exportable, but carries platform configuration | Not used |
| Framer / Webflow | Marketing sites with visual editors | No: account needed; hosted output | Not React source that drops into this repo | Not used |
| Figma (MCP) | Design files | No: the MCP requires OAuth that is not authorised in this session | n/a | Not used |
| Playwright (MCP) + in-app browser | Rendering, screenshots, interaction QA | **Yes** | n/a (QA) | **Used for all visual QA** |

## 3. Libraries
| Library | Licence | Fit | Decision |
|---|---|---|---|
| **Motion for React** (`motion`, import from `motion/react`, v14.5) | MIT | React 18/19 peer; works in Vite without setup. `MotionConfig reducedMotion="user"` respects the OS setting globally. `useInView` and `whileInView` avoid scroll listeners | **Selected as the only animation system** |
| GSAP 3 + `@gsap/react` | "Standard no-charge" licence (free, including plugins, but not open source; redistribution and modification restricted) | Strong for timelines and ScrollTrigger | Rejected. It would be a second motion system; Motion covers the needs (staged sequences, in-view reveals, layout transitions) |
| Aceternity UI / Magic UI | MIT, with paid "Pro" tiers | Tailwind + Motion copy-paste components; landing-page effects (spotlights, beams, marquees) | Rejected. They require Tailwind, which the repo does not use, and their signature effects are exactly the generic SaaS look the brief rules out |
| React Bits | MIT + Commons Clause | CSS or Tailwind variants; some components need GSAP or Three.js | Reviewed for patterns (counters, reveal text). Nothing copied; a counter that never obscures the final value is implemented locally |
| shadcn/ui / Radix | MIT | Accessible primitives | Not added. The few primitives needed (tabs, segmented control, disclosure, dialog-less drawer) are small and written against the existing CSS. Adding Tailwind to a working hand-written CSS codebase was not justified |
| Rive / Lottie / Spline (WebGL) | Mixed | Vector animation / 3D | Rejected. Every visual here is a schematic that SVG renders crisply, accessibly and printable; WebGL would cost ~0.5–1 MB for no explanatory gain |
| Recharts 3 (existing) | MIT | Already used for all dashboard charts | **Kept.** Themed through CSS tokens. The landing page uses small hand-written SVG charts so it does not load Recharts |
| Instrument Serif (`@fontsource/instrument-serif`) | OFL-1.1 | Display face, self-hosted, one weight (+ italic), ~25 kB | **Selected** for large editorial statements only |

## 4. References studied (patterns, not imitation)
- **Camus Energy (Grid DERMS)**: short, outcome-led headings under small uppercase section labels; the grid presented as topology (substation → transformer → meter), not as KPI cards.
- **Uplight / Virtual Peaker / GridBeyond**: VPP storytelling. What to avoid is as useful as what to borrow: stock photography, vague "AI-powered" claims, and logo walls used as credibility.
- **SCADA / DCS mimic panels** (single-line diagrams, ANSI/IEC symbols): dark mimic backgrounds, a high-contrast state vocabulary, and equipment nameplates. The feeder view adopts the mimic convention.
- **Editorial data journalism** (FT / Reuters graphics desks): annotated charts in which the annotation carries the finding, small multiples, and dot-and-range plots for uncertainty. The benchmark section uses dot-and-range.
- **Electricity Maps**: a single semantic colour scale applied everywhere. The app itself returned 403 to automated fetch, so this is from documented screenshots and prior knowledge.

## 5. Final visual direction: "The neighbourhood becomes a power system"
- **Two surfaces, one system.** *Schematic ink* (deep blue-green `#0C171C`) for live or operational pictures: the hero, the feeder mimic, the verdict band and the final call to action. *Drafting paper* (warm `#F3F1EA`) for analysis, tables and editorial reading.
- **Semantic colour from Indian LT phase identification (R / Y / B + earth)**, carried over from Phase 1 and formalised as tokens:
  - **Blue** marks the UrjaSetu intervention.
  - **Graphite** marks the baseline.
  - **Yellow/amber** marks forecasts, uncertainty, rebound and caution.
  - **Red** marks overload, trips and harm.
  - **Earth green** marks verified protection and measured benefit.
  - Colour is never the only signal: shapes (filled, ring, diamond, square, dot), dash patterns and text labels always accompany it.
- **Type.**
  - Instrument Serif for large statements on the landing page.
  - Barlow for interface and body text.
  - Barlow Condensed for tabular numerals and equipment nameplates, which reads like utility signage.
  - Noto Sans Devanagari for Hindi.
  - System monospace for hashes and run IDs.
- **Honesty labels as a design element.** Every number carries its provenance: `SIMULATED`, `ILLUSTRATIVE`, `ASSUMPTION`, `HYPOTHETICAL` or `FORECAST`, as consistent chips.
- **The physics is the hero.**
  - A home inverter cannot export. It runs the lights-and-fans circuit from its battery only when it stops seeing mains.
  - The hero therefore never shows energy flowing *from* homes *to* the grid. Selected homes go quiet on their service drop, and the transformer's load falls.
  - The reframe section shows the actual input-interruption mechanism as a circuit.

## 6. Motion conventions
- One system (Motion). Durations: `fast` 160 ms (hover, focus), `base` 280 ms (state change), `slow` 600 ms (reveal), `story` 0.9–1.2 s per step (the hero sequence only). The standard easing is `cubic-bezier(0.22, 1, 0.36, 1)`.
- The hero sequence plays **once** when it comes into view and then rests. It can be replayed or toggled manually. There is no perpetual pulsing.
- Section reveals use `whileInView` with `once: true` (IntersectionObserver, no scroll handlers).
- Number changes after a scenario run crossfade. Final values are rendered immediately for screen readers and are never hidden mid-animation.
- `MotionConfig reducedMotion="user"` plus a CSS `prefers-reduced-motion` block. With reduced motion the hero renders its final, fully labelled state and every reveal is instant.

## 7. Performance and accessibility trade-offs
- The dashboard (Recharts + 11 views) is **lazy-loaded**. The landing page ships Motion and its own SVG but not Recharts.
- The API adds gzip (Starlette `GZipMiddleware`), which cuts ~1 MB bundle JSON to roughly a sixth. This changes transport only; responses are byte-identical after decompression.
- SVG diagrams carry `role="img"` with a text summary or an adjacent textual equivalent. Home-level detail is reachable through lists and tables, not only by pointing at 4 px dots.
- Interactive SVG nodes that matter (transformers) are focusable SVG groups with `role="button"`, `aria-pressed`, a text label and Enter/Space handling. The 400 home glyphs are not individual tab stops (that would mean 400 Tab presses); the selected transformer's homes are listed as real `<button>`s in the detail panel instead.
- Large serif headlines are decorative-weight. Body copy stays at ≥ 16 px on the landing page and 15 px in the dashboard, with WCAG AA contrast on both surfaces.

## 8. Not done / open
- No AI site builder was used (none was accessible without new accounts, except Stitch, which was deliberately not used; see §2).
- Hindi copy is unchanged from Phase 1 and **still needs native-speaker review**.
- No automated axe audit in CI; keyboard, contrast and reduced-motion checks were done manually (see `IMPLEMENTATION_STATUS.md`).
