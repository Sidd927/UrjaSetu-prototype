// Captures the reliability investigation workbench (/workbench) and the home page from a running LOCAL server.
// Everything shown is SYNTHETIC: the seeded inv-fixture-1 (16 premises in the Prayas ESMI file layout). No ESMI or
// utility data, no consumer, nothing published, uploaded or sent. The script resets the demo before and after.
//
//   make build && make serve      # terminal 1: http://127.0.0.1:8000
//   make inv-screenshots          # terminal 2: runs this script with its defaults
//   cd web && node scripts/render-workbench.mjs [--base URL] [--out DIR]
//
// Writes into the output directory (default deliverables/workbench/, git-ignored):
//   screenshots/NN_*.png, screenshots/README.md   the workflow at 1440 x 900 CSS px (2x pixels), one phone view, and the index
//   UrjaSetu_Workbench_Screenshots.zip            the screenshots and the index (the team reviews it before any upload)
import { execFileSync } from "node:child_process";
import { mkdirSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, devices } from "@playwright/test";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const argv = process.argv.slice(2);
const VALUED = new Set(["--base", "--out"]);
for (let i = 0; i < argv.length; i++) {
  if (VALUED.has(argv[i]) && i + 1 < argv.length) i++;
  else fail(2, `unknown or incomplete argument: ${argv[i]}`);
}
const opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const BASE = opt("--base", "http://127.0.0.1:8000").replace(/\/+$/, "");
const OUT = resolve(opt("--out", join(ROOT, "deliverables", "workbench")));
const SHOTS = join(OUT, "screenshots");
const ZIP = "UrjaSetu_Workbench_Screenshots.zip";
const API = `${BASE}/api/investigate`;

function fail(code, message) {
  console.error(`render-workbench: ${message}`);
  process.exit(code);
}

let host;
try { host = new URL(BASE).hostname; } catch { fail(2, `not a URL: ${BASE}`); }
if (!["127.0.0.1", "localhost", "[::1]"].includes(host)) fail(2, `refusing non-local base URL ${BASE}; render only from a local server`);

const git = (...a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const commit = git("rev-parse", "HEAD");
const clean = git("status", "--porcelain") === "";

mkdirSync(SHOTS, { recursive: true });
for (const f of readdirSync(SHOTS)) if (/^\d\d_.+\.png$/.test(f) || f === "README.md") rmSync(join(SHOTS, f));
rmSync(join(OUT, ZIP), { force: true });

async function reset() {
  const r = await fetch(`${API}/reset`, { method: "POST" });
  if (!r.ok) throw new Error(`POST /api/investigate/reset returned HTTP ${r.status}`);
}

const index = [];
const browser = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
try {
  await reset();
  const meta = await (await fetch(`${API}/meta`)).json();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, reducedMotion: "reduce" });

  async function open(path) {
    await page.goto(`${BASE}${path}`);
    await page.addStyleTag({ content: "html{scroll-behavior:auto !important}" });
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(300);
  }
  const section = (title) => page.locator("section.wb-section").filter({ has: page.locator(`header h3:text-is("${title}")`) }).first();

  async function shot(file, caption, locators) {
    const path = join(SHOTS, file);
    if (locators) {
      const rects = [];
      for (const l of locators) {
        await l.waitFor({ state: "visible", timeout: 60_000 });
        rects.push(await l.evaluate((el) => { const r = el.getBoundingClientRect(); return { x: r.left + window.scrollX, y: r.top + window.scrollY, r: r.right + window.scrollX, b: r.bottom + window.scrollY }; }));
      }
      const x = Math.min(...rects.map((q) => q.x)), y = Math.min(...rects.map((q) => q.y));
      const r = Math.max(...rects.map((q) => q.r)), b = Math.max(...rects.map((q) => q.b));
      await page.screenshot({ path, fullPage: true, clip: { x: Math.max(0, x - 12), y: Math.max(0, y - 12), width: r - x + 24, height: b - y + 24 } });
    } else {
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({ path });
    }
    index.push([file, caption]);
    console.log("wrote", file);
  }

  await open("/");
  await shot("01_home.png", "Home: what the product is, the SYNTHETIC DEMO DATA notice and the way into the workbench.");
  await shot("02_home_evidence.png", "Home: the end-to-end workflow, the Challenge 03 fit stated plainly, and what is real and what is not.", [page.locator(".home-flow"), page.locator("#evidence")]);

  await open("/workbench");
  await page.locator(".wb-list .wb-row").first().waitFor();
  await shot("03_workbench_overview.png", "Workbench at the default view (as of Mon 30 Jun 2025 06:00 IST, 28-day window, crew budget 3): the SYNTHETIC banner, workspace controls and the view's totals.");
  await shot("04_queue_and_reasons.png", "The investigation queue in event-history order with the crew-budget line, and the first item's reasons and caveats.", [page.locator(".wb-queue"), section("Why it is in the queue"), section("Caveats on this evidence")]);
  await shot("05_day_trace.png", "One premises' window and one day's minute readings: no supply, low voltage and unknown kept apart, with the episodes found that day.", [section("Days in the window"), page.locator(".wb-detail .wb-figure").first(), page.locator(".wb-detail .wb-tablewrap").first()]);
  await shot("06_next_steps_and_status.png", "Known, unknown, the evidence still needed, the safe next steps and the status ladder: PROPOSED, nothing sent, authorised or done.", [section("Known"), section("Safe next steps")]);

  const review = page.getByRole("form", { name: "Operator review" });
  await review.getByRole("radio", { name: /Data issue/ }).check();
  await review.getByRole("textbox").fill("Compare with the register before any field request.");
  await review.getByRole("button", { name: "Save review" }).click();
  await page.locator(".wb-reviewed").first().waitFor();
  await page.waitForTimeout(300);
  await shot("07_operator_review.png", "The operator review saved for the week: kept in memory for this session and included in the export, never sent.", [section("Operator review")]);

  await open("/workbench?loc=syn-site-07");
  await shot("08_abstention.png", "An abstention: a stuck sensor, so UrjaSetu does not rank the premises and says what would resolve it.", [page.locator(".wb-detail-h"), section("Why UrjaSetu abstains")]);

  await open("/workbench?tab=coverage");
  await shot("09_coverage.png", "Coverage before the as-of cut: every premises and day, with partial, missing, stuck and offline-marked days shown as such.", [section("Coverage before the as-of cut")]);
  await shot("10_data_quality.png", "Data-quality findings from reading the files: duplicates, conflicting hours, implausible readings and bad timestamps, none repaired silently.", [section("Data-quality findings")]);

  await open("/workbench?tab=baselines");
  await shot("11_baselines.png", "Same budget, same premises: event history, an interruption-minutes variant, a voltage-informed order (UNVERIFIED) and random, scored on the week the queue never saw.", [section("Same budget, same premises: which list would have found next week's interruptions?")]);
  await shot("12_research_reference.png", "Why the queue is ordered by event history: the registered Phase 5 Track S and Phase 4 results, including every FAIL.", [section("Why the queue is ordered by event history")]);

  await open("/workbench?tab=method");
  await shot("13_decision_datasets_clocks.png", "The registered product decision, the datasets with their real status (ESMI NOT OBTAINED) and the four clocks kept apart.", [section("Registered product decision"), section("Datasets"), section("Four clocks, kept apart")]);
  await shot("14_limits_and_provenance.png", "Evidence classes, limitations, what is never claimed, and the provenance hashes behind every export.", [section("Evidence classes"), section("Limitations"), section("Provenance")]);

  await open("/research");
  await shot("15_research_archive.png", "The research archive: each earlier prototype, what it tested and its verdict.");

  const phone = await browser.newContext({ ...devices["Pixel 7"], reducedMotion: "reduce" });
  const m = await phone.newPage();
  await m.goto(`${BASE}/workbench`);
  await m.waitForLoadState("networkidle");
  await m.locator(".wb-list .wb-row").first().waitFor();
  await m.screenshot({ path: join(SHOTS, "16_phone_workbench.png") });
  index.push(["16_phone_workbench.png", "The workbench on a phone (Pixel 7 emulation): the same banner, controls and totals, single column."]);
  console.log("wrote 16_phone_workbench.png");
  await phone.close();

  await reset();
  const pv = meta.provenance;
  const md = [
    "# UrjaSetu reliability investigation workbench: screenshots", "",
    "All screens are **SYNTHETIC**: the seeded demonstration fixture in the Prayas ESMI file layout, on a local machine. No ESMI or utility data, no consumer, and nothing sent to any utility, device or person.", "",
    `Captured ${new Date().toISOString().replace(/\.\d+Z$/, "Z")} by \`web/scripts/render-workbench.mjs\` from a local build. Desktop views at 1440 × 900 CSS px, device scale 2; one Pixel 7 emulation.`,
    `Code commit \`${commit.slice(0, 12)}\`, ${clean ? "clean working tree" : "**working tree had uncommitted changes**"}. Engine \`${pv.engine}\`, code fingerprint \`${pv.code_fingerprint}\`, fixture \`${pv.fixture_version}\` seed ${pv.seed}, data sha256 \`${pv.data_sha256.slice(0, 16)}…\`.`,
    "The demo was reset before and after capture; the review in 07 was entered by this script.", "",
    "| File | What it shows |", "|---|---|", ...index.map(([f, c]) => `| \`${f}\` | ${c} |`), "",
  ].join("\n");
  writeFileSync(join(SHOTS, "README.md"), md);
  execFileSync("zip", ["-j", "-q", "-X", join(OUT, ZIP), join(SHOTS, "README.md"), ...index.map(([f]) => join(SHOTS, f))]);
  console.log("wrote", ZIP);
} finally {
  await browser.close();
}
