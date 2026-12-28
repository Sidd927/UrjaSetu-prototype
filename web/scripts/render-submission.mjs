// Renders the Phase 2 v2 submission artefacts from a running LOCAL server. Everything shown is SIMULATED; nothing is
// published, uploaded or sent.
//
//   make build && make serve      # terminal 1: http://127.0.0.1:8000
//   make submission               # terminal 2: runs this script with its defaults
//   cd web && node scripts/render-submission.mjs [--base URL] [--out DIR] [--copy-to-docs] [--allow-dirty]
//
// Writes into the output directory (default deliverables/phase2-v2/, git-ignored):
//   screenshots/NN_*.png, screenshots/README.md   curated /flex screenshots (1440 x 900 viewport) and their index
//   UrjaSetu_Phase2_Screenshots_v2.zip           the screenshots and the index (form field F12)
//   architecture_v2.svg / .png / .pdf             the /flex architecture diagram as a standalone file (field F4)
//   UrjaSetu_Phase2_Deck_v2.pdf                   docs/prototype/deck/deck_v2.html printed at 1280 x 720 (field F11)
//
// --copy-to-docs also copies the screenshots and index to docs/prototype/assets/v2/screenshots/, the architecture
// files to docs/prototype/assets/v2/ and the deck PDF to docs/prototype/deck/. It refuses unless the server reports
// a known commit and a clean working tree, so committed screenshots always name the code they show (commit, then
// restart `make serve`: the server reads its git state once). --allow-dirty lifts that for a local preview only.
import { execFileSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { chromium } from "@playwright/test";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const argv = process.argv.slice(2);
const VALUED = new Set(["--base", "--out"]);
const FLAGS = new Set(["--copy-to-docs", "--allow-dirty"]);
for (let i = 0; i < argv.length; i++) {
  if (VALUED.has(argv[i]) && i + 1 < argv.length) i++;
  else if (!FLAGS.has(argv[i])) fail(2, `unknown or incomplete argument: ${argv[i]}`);
}
const opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const BASE = opt("--base", "http://127.0.0.1:8000").replace(/\/+$/, "");
const OUT = resolve(opt("--out", join(ROOT, "deliverables", "phase2-v2")));
const COPY = argv.includes("--copy-to-docs");
const ALLOW_DIRTY = argv.includes("--allow-dirty");
const SHOTS = join(OUT, "screenshots");
const DECK_HTML = join(ROOT, "docs", "prototype", "deck", "deck_v2.html");
const DECK_PDF = "UrjaSetu_Phase2_Deck_v2.pdf";
const ZIP = "UrjaSetu_Phase2_Screenshots_v2.zip";
const ARCH = ["architecture_v2.svg", "architecture_v2.png", "architecture_v2.pdf"];
const MAX_SLIDES = 15;
const RUNS_API = "/api/flex2/runs";

function fail(code, message) {
  console.error(`render-submission: ${message}`);
  process.exit(code);
}

let host;
try { host = new URL(BASE).hostname; } catch { fail(2, `not a URL: ${BASE}`); }
if (!["127.0.0.1", "localhost", "[::1]"].includes(host)) fail(2, `refusing non-local base URL ${BASE}; render only from a local server`);

mkdirSync(SHOTS, { recursive: true });
// Clear an earlier render so a stale image can never be zipped, indexed or copied as if it came from this run.
for (const f of readdirSync(SHOTS)) if (/^\d\d_.+\.png$/.test(f) || f === "README.md") rmSync(join(SHOTS, f));
for (const f of [ZIP, DECK_PDF, ...ARCH]) rmSync(join(OUT, f), { force: true });

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, reducedMotion: "reduce" });
  const index = [];
  const runs = [];

  const nextRun = () => page.waitForResponse((r) => r.url().endsWith(RUNS_API) && r.request().method() === "POST", { timeout: 180_000 });

  // Wait for a POST /runs answer, then for the page to show that exact run, so no screenshot shows an older run.
  async function settle(pending, label) {
    const res = await pending;
    if (!res.ok()) throw new Error(`${label}: POST ${RUNS_API} returned HTTP ${res.status()}`);
    const p = (await res.json()).provenance;
    await page.getByText(`Run ${p.run_id} · seed ${p.seed} · day ${p.day + 1}`, { exact: true }).waitFor({ timeout: 60_000 });
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(400);
    runs.push({ label, ...p });
    return p;
  }

  async function clipFor(selectors) {
    for (const s of selectors) await page.locator(s).first().waitFor({ state: "visible", timeout: 60_000 });
    // Page coordinates, so a region taller than the viewport is captured whole (fullPage below).
    return page.evaluate((sels) => {
      const rects = sels.map((s) => document.querySelector(s).getBoundingClientRect());
      const x = Math.min(...rects.map((r) => r.left)) + window.scrollX, y = Math.min(...rects.map((r) => r.top)) + window.scrollY;
      const r = Math.max(...rects.map((q) => q.right)) + window.scrollX, b = Math.max(...rects.map((q) => q.bottom)) + window.scrollY;
      return { x: Math.max(0, x - 8), y: Math.max(0, y - 8), width: r - x + 16, height: b - y + 16 };
    }, selectors);
  }

  async function shot(file, caption, selectors) {
    const path = join(SHOTS, file);
    if (selectors) await page.screenshot({ path, clip: await clipFor(selectors), fullPage: true });
    else { await page.evaluate(() => window.scrollTo(0, 0)); await page.screenshot({ path }); }
    index.push([file, caption]);
    console.log("wrote", file);
  }

  // Regions far apart on the page (the verdict at the top, step 10 lower down), captured separately and stacked.
  async function stacked(file, caption, parts) {
    const pngs = [];
    for (const sels of parts) pngs.push((await page.screenshot({ clip: await clipFor(sels), fullPage: true })).toString("base64"));
    const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    const sp = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    await sp.setContent(`<!doctype html><html><body style="margin:0"><div id="w" style="display:inline-block;background:${bg}">` +
      pngs.map((d) => `<img style="display:block;margin-bottom:10px" src="data:image/png;base64,${d}">`).join("") + "</div></body></html>");
    await sp.waitForFunction(() => [...document.images].every((i) => i.complete && i.naturalWidth > 0));
    await sp.locator("#w").screenshot({ path: join(SHOTS, file) });
    await sp.close();
    index.push([file, caption]);
    console.log("wrote", file);
  }

  const first = nextRun();
  await page.goto(`${BASE}/flex`);
  await page.addStyleTag({ content: "html{scroll-behavior:auto !important}" });
  const canon = await settle(first, "canonical demo");
  if (COPY && !ALLOW_DIRTY && (!canon.git_commit || canon.git_dirty !== false)) {
    fail(3, `the server reports commit ${canon.git_commit ?? "unknown"} with ${canon.git_dirty === false ? "a clean tree" : "uncommitted changes"}; ` +
      "commit first, restart `make serve`, then re-run (or add --allow-dirty for a local preview only)");
  }

  await shot("01_advisory_first_intro.png", "Headline, SIMULATED label, the system → feeder → household chain and the 12-step operator journey. Primary demonstrator: voluntary advisory demand curtailment.");
  await shot("02_scenario_and_verdict.png", "Step 1: canonical scenario V0 (fixed roster), development seed 943001, first advisory day; the one-line verdict for the selected policy.", ["#step-1", ".flex-verdict"]);
  await shot("03_system_context.png", "Step 2: calibrated synthetic system context: deficit, SLDC curtailment, the day-ahead forecast, renewable-gap blocks and the advisory window.", ["#step-2"]);
  await shot("04_feeder_and_shedding_mode.png", "Step 3: four synthetic 100 kVA transformers, baseline loading and outages; the shedding mode is the conservative fixed roster (set before anyone acts).", ["#step-3"]);
  await shot("05_household_assumptions.png", "Step 4: household reach and response assumptions, each labelled ASSUMPTION or POLICY (none is measured).", ["#step-4"]);
  await shot("06_policy_and_advice.png", "Steps 5–6: the policy choices, with the gated arm not selectable, and the exact voluntary message with why it was sent.", ["#step-5", "#step-6"]);
  await shot("07_reach_understanding_action.png", "Steps 7–8: who was reached, understood and acted (the causal funnel); safety exclusions and household override.", ["#step-7", "#step-8"]);
  await shot("08_baseline_comparison.png", "Step 9: household demand with and without the advice (curtailed and rebound energy) and when each transformer was off.", ["#step-9"]);
  await shot("09_outcomes_fixed_roster.png", "Step 10: outcomes under the fixed roster: demand falls, but critical-load interruption (CLHI-RG) does not change, because the roster is set before anyone acts.", ["#step-10"]);
  await shot("10_no_effect_and_provenance.png", "Steps 11–12: when the advice has no effect, and the reproducible report: run ID, commit, versions, fingerprint, JSON export.", ["#step-11", "#step-12"]);

  await shot("13_protocol_v2_results.png", "Protocol-v2 confirmatory results (holdout seeds, run once on the frozen commit): H1–H8 verdicts against minimum practical effects.", ["section[aria-labelledby='res-holdout-h']"]);
  await page.locator("section[aria-labelledby='gated-h']").getByText(/battery-attributable/).first().waitFor({ timeout: 60_000 });
  await shot("14_gated_coordinated_charging.png", "Research only, gated: coordinated inverter charging (the \"this run\" tiles are the canonical V0 day). Its registered v1 safety endpoint failed (backup shortfall in 17.5% of holdout seeds against a 5% limit; 12.5% battery-attributable). Not a selectable policy.", ["section[aria-labelledby='gated-h']"]);
  await shot("15_architecture.png", "Architecture: inputs, UrjaSetu core, the simulated household pathway, the gated comparator and measurement, with data, energy and money boundaries.", ["section[aria-labelledby='arch-h']"]);


  // The hypothetical quota rule (a conditional comparator), same seed and day.
  let pending = nextRun();
  await page.getByRole("combobox", { name: "Shedding mode" }).selectOption("quota_credit");
  await settle(pending, "same day, HYPOTHETICAL quota-credit rule");
  await stacked("11_quota_rule_hypothetical.png", "Same day under the HYPOTHETICAL quota-credit rule: the verdict and step 10 show that any gain is grid allocation, which moves shedding onto other homes. MSEDCL Circular 56 contains no such rule.", [[".flex-verdict"], ["#step-10"]]);

  // Weak transformers: the one place advice relieves interruptions physically (changing the scenario resets the shedding mode).
  pending = nextRun();
  await page.getByRole("combobox", { name: "Scenario" }).first().selectOption("V8_weak_dt_fixed_roster");
  await settle(pending, "V8 weak transformers, fixed roster");
  await stacked("12_weak_transformer_physical_relief.png", "Scenario V8, weak 63 kVA transformers under the fixed roster (verdict and step 10): advice can reduce interruptions only where a transformer is physically overloaded (fewer protection trips).", [[".flex-verdict"], ["#step-10"]]);

  // Standalone architecture diagram, with computed styles inlined so the SVG renders outside the page.
  const svg = await page.evaluate(() => {
    const src = document.querySelector("svg.arch");
    const clone = src.cloneNode(true);
    const props = ["fill", "fill-opacity", "stroke", "stroke-width", "stroke-dasharray", "stroke-opacity", "opacity", "font-family", "font-size", "font-weight", "letter-spacing", "text-anchor", "dominant-baseline"];
    const a = src.querySelectorAll("*"), b = clone.querySelectorAll("*");
    a.forEach((el, i) => {
      const cs = getComputedStyle(el);
      b[i].setAttribute("style", props.map((p) => `${p}:${cs.getPropertyValue(p)}`).join(";"));
      b[i].removeAttribute("class");
    });
    clone.removeAttribute("class");
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("width", "1200");
    clone.setAttribute("height", "830");
    clone.setAttribute("style", `background:${getComputedStyle(document.body).backgroundColor}`);
    return new XMLSerializer().serializeToString(clone);
  });
  writeFileSync(join(OUT, ARCH[0]), svg);
  const ap = await browser.newPage({ viewport: { width: 1200, height: 830 }, deviceScaleFactor: 2 });
  await ap.setContent(`<!doctype html><html><body style="margin:0;background:#fff">${svg}</body></html>`);
  await ap.locator("svg").screenshot({ path: join(OUT, ARCH[1]) });
  await ap.pdf({ path: join(OUT, ARCH[2]), width: "1200px", height: "830px", printBackground: true, pageRanges: "1" });
  console.log(`wrote ${ARCH.join(", ")}`);

  // Screenshot index (with the provenance of every run shown) and the ZIP.
  index.sort((x, y) => x[0].localeCompare(y[0]));
  const v = canon.versions ?? {};
  const md = [
    "# UrjaSetu Phase 2 (advisory-first): screenshots", "",
    "All screens are **SIMULATED**: synthetic households and transformers on a local machine. No message was sent, and no utility, OEM or device was contacted.", "",
    `Captured ${new Date().toISOString().replace(/\.\d+Z$/, "Z")} by \`web/scripts/render-submission.mjs\` from a local build of \`/flex\` (viewport 1440 × 900).`,
    `Code commit \`${(canon.git_commit ?? "unknown").slice(0, 12)}\`, ${canon.git_dirty === false ? "clean working tree" : "**working tree had uncommitted changes**"}.`,
    `Versions: ${Object.entries(v).map(([k, x]) => `${k} \`${x}\``).join(", ")}.`, "",
    "| Run | Scenario · seed · day | Run ID | Cache |", "|---|---|---|---|",
    ...runs.map((r) => `| ${r.label} | ${r.scenario} · ${r.seed} · ${r.day + 1} | \`${r.run_id}\` | ${r.cache} |`), "",
    "| File | What it shows |", "|---|---|", ...index.map(([f, c]) => `| \`${f}\` | ${c} |`), "",
  ].join("\n");
  writeFileSync(join(SHOTS, "README.md"), md);
  execFileSync("zip", ["-j", "-q", "-X", join(OUT, ZIP), join(SHOTS, "README.md"), ...index.map(([f]) => join(SHOTS, f))]);
  console.log("wrote", ZIP);

  // Deck: print a temporary copy whose images point at the screenshots and diagram just rendered.
  const tmp = join(OUT, ".deck_render.html");
  writeFileSync(tmp, readFileSync(DECK_HTML, "utf8").replaceAll("../assets/v2/", "./"));
  try {
    const dp = await browser.newPage({ viewport: { width: 1280, height: 720 } });
    await dp.goto(pathToFileURL(tmp).href);
    await dp.waitForLoadState("networkidle");
    const check = await dp.evaluate(() => ({
      slides: document.querySelectorAll("section.slide").length,
      broken: [...document.images].filter((i) => !i.complete || i.naturalWidth === 0).map((i) => i.getAttribute("src")),
      overflow: [...document.querySelectorAll("section.slide")].map((s, i) => [i + 1, s.scrollHeight - s.clientHeight, s.scrollWidth - s.clientWidth]).filter(([, h, w]) => h > 1 || w > 1),
    }));
    if (check.slides < 1 || check.slides > MAX_SLIDES) throw new Error(`deck has ${check.slides} slides; the form allows 1 to ${MAX_SLIDES}`);
    if (check.broken.length) throw new Error(`deck images missing: ${check.broken.join(", ")}`);
    if (check.overflow.length) throw new Error(`deck content overflows slide(s) [slide, px over vertically, px over horizontally]: ${JSON.stringify(check.overflow)}`);
    await dp.pdf({ path: join(OUT, DECK_PDF), width: "1280px", height: "720px", printBackground: true });
    const pages = (readFileSync(join(OUT, DECK_PDF), "latin1").match(/\/Type\s*\/Page(?!s)/g) ?? []).length;
    if (pages !== check.slides) throw new Error(`deck PDF has ${pages} pages for ${check.slides} slides`);
    console.log(`wrote ${DECK_PDF} (${pages} pages)`);
  } finally {
    rmSync(tmp, { force: true });
  }

  if (COPY) {
    const assets = join(ROOT, "docs", "prototype", "assets", "v2");
    const shotsDir = join(assets, "screenshots");
    mkdirSync(shotsDir, { recursive: true });
    for (const f of readdirSync(shotsDir)) if (/^\d\d_.+\.png$/.test(f)) rmSync(join(shotsDir, f));
    for (const [f] of index) copyFileSync(join(SHOTS, f), join(shotsDir, f));
    copyFileSync(join(SHOTS, "README.md"), join(shotsDir, "README.md"));
    for (const f of ARCH) copyFileSync(join(OUT, f), join(assets, f));
    copyFileSync(join(OUT, DECK_PDF), join(ROOT, "docs", "prototype", "deck", DECK_PDF));
    console.log("copied the screenshots, index, architecture files and deck PDF into docs/prototype/");
  }
  if (!existsSync(join(OUT, ZIP))) throw new Error("ZIP was not written");
} finally {
  await browser.close();
}
