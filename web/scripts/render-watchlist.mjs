// Captures the Phase 4 transformer watch-list (/watchlist) from a running LOCAL server. Everything shown is SIMULATED:
// synthetic transformers, no work order issued, nothing published, uploaded or sent.
//
//   make build && make serve      # terminal 1: http://127.0.0.1:8000
//   make flex4-screenshots        # terminal 2: runs this script with its defaults
//   cd web && node scripts/render-watchlist.mjs [--base URL] [--out DIR]
//
// Writes into the output directory (default deliverables/phase4/, git-ignored):
//   screenshots/NN_*.png, screenshots/README.md   the 13 steps and the registered result (1440 x 900 viewport) and their index
//   UrjaSetu_Phase4_Screenshots.zip               the screenshots and the index (form field 12; the team reviews it before any upload)
import { execFileSync } from "node:child_process";
import { mkdirSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const argv = process.argv.slice(2);
const VALUED = new Set(["--base", "--out"]);
for (let i = 0; i < argv.length; i++) {
  if (VALUED.has(argv[i]) && i + 1 < argv.length) i++;
  else fail(2, `unknown or incomplete argument: ${argv[i]}`);
}
const opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const BASE = opt("--base", "http://127.0.0.1:8000").replace(/\/+$/, "");
const OUT = resolve(opt("--out", join(ROOT, "deliverables", "phase4")));
const SHOTS = join(OUT, "screenshots");
const ZIP = "UrjaSetu_Phase4_Screenshots.zip";
const RUNS_API = "/api/flex4/runs";

function fail(code, message) {
  console.error(`render-watchlist: ${message}`);
  process.exit(code);
}

let host;
try { host = new URL(BASE).hostname; } catch { fail(2, `not a URL: ${BASE}`); }
if (!["127.0.0.1", "localhost", "[::1]"].includes(host)) fail(2, `refusing non-local base URL ${BASE}; render only from a local server`);

mkdirSync(SHOTS, { recursive: true });
// Clear an earlier render so a stale image can never be zipped or indexed as if it came from this run.
for (const f of readdirSync(SHOTS)) if (/^\d\d_.+\.png$/.test(f) || f === "README.md") rmSync(join(SHOTS, f));
rmSync(join(OUT, ZIP), { force: true });

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, reducedMotion: "reduce" });
  const index = [];

  const pending = page.waitForResponse((r) => r.url().endsWith(RUNS_API) && r.request().method() === "POST", { timeout: 180_000 });
  await page.goto(`${BASE}/watchlist`);
  await page.addStyleTag({ content: "html{scroll-behavior:auto !important}" });
  const res = await pending;
  if (!res.ok()) throw new Error(`POST ${RUNS_API} returned HTTP ${res.status()}`);
  const p = (await res.json()).provenance;
  await page.getByText(`Run ${p.run_id} · seed ${p.seed}`, { exact: true }).waitFor({ timeout: 60_000 });
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(400);

  async function clipFor(selectors) {
    for (const s of selectors) await page.locator(s).first().waitFor({ state: "visible", timeout: 60_000 });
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

  await shot("01_intro_and_controls.png", "Headline, SIMULATED label and the step-1 controls: synthetic subdivision (demonstration seed), 30-day horizon, K field visits, budget and data quality.");
  await shot("02_gap_context.png", "Steps 1–2: the selected area, and the renewable-gap and system context (history only), with how the gap reaches a transformer.", ["#step-1", "#step-2"]);
  await shot("03_population_and_data.png", "Step 3: feeder and DT population, data completeness, meter lag and confidence.", ["#step-3"]);
  await shot("04_watchlist_and_card.png", "Steps 4–5: the top-K watch-list (every row NOT ISSUED) and the selected asset card: risk, consequence, confidence, freshness.", ["#step-4", "#step-5"]);
  await shot("05_reasons_and_actions.png", "Steps 6–7: reason codes with their measured values, and feasible actions with prerequisites, cost, lead time and failure conditions.", ["#step-6", "#step-7"]);
  await shot("06_budget_plan.png", "Step 8: the visit plan under the budget (predicted actions and spend).", ["#step-8"]);
  await shot("07_equal_budget_comparison.png", "Step 9: every method under the same visits and budget; the oracles are labelled not deployable.", ["#step-9"]);
  await shot("08_simulated_outcomes.png", "Steps 10–11, under the SIMULATED OUTCOME banner: what the field rule did on each visit, and the reliability, electrical and cost outcomes (hindsight from the synthetic truth).", ["#step-10", "#step-11"]);
  await shot("09_false_alerts_and_misses.png", "Step 12: false alerts, critical DTs missed, harmed DTs and receivers.", ["#step-12"]);
  await shot("10_provenance.png", "Step 13: the reproducible report: run ID, seed, commit, versions, fingerprint, time zone, interval, archetype, JSON export.", ["#step-13"]);
  await shot("11_registered_result.png", "The registered protocol-v4 result (holdout run once; development shown separately), including every FAIL.", ["section[aria-labelledby='registered-h']"]);

  const v = p.versions ?? {};
  const md = [
    "# UrjaSetu Phase 4 (transformer watch-list): screenshots", "",
    "All screens are **SIMULATED**: a synthetic subdivision on a local machine. No work order was issued, and no utility, OEM or device was contacted.", "",
    `Captured ${new Date().toISOString().replace(/\.\d+Z$/, "Z")} by \`web/scripts/render-watchlist.mjs\` from a local build of \`/watchlist\` (viewport 1440 × 900).`,
    `Run \`${p.run_id}\`, seed ${p.seed} (${p.seed_purpose}). Code commit \`${(p.git_commit ?? "unknown").slice(0, 12)}\`, ${p.git_dirty === false ? "clean working tree" : "**working tree had uncommitted changes**"}.`,
    `Versions: ${Object.entries(v).map(([k, x]) => `${k} \`${x}\``).join(", ")}.`, "",
    "| File | What it shows |", "|---|---|", ...index.map(([f, c]) => `| \`${f}\` | ${c} |`), "",
  ].join("\n");
  writeFileSync(join(SHOTS, "README.md"), md);
  execFileSync("zip", ["-j", "-q", "-X", join(OUT, ZIP), join(SHOTS, "README.md"), ...index.map(([f]) => join(SHOTS, f))]);
  console.log("wrote", ZIP);
} finally {
  await browser.close();
}
