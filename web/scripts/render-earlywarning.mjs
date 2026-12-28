// Captures the Phase 5 inspection-priority workbench (/earlywarning) from a running LOCAL server. Everything shown is
// SYNTHETIC: a known-truth world with synthetic keys, no ESMI or utility data, no inspection issued, nothing
// published, uploaded or sent.
//
//   make build && make serve      # terminal 1: http://127.0.0.1:8000
//   make di-screenshots           # terminal 2: runs this script with its defaults
//   cd web && node scripts/render-earlywarning.mjs [--base URL] [--out DIR]
//
// Writes into the output directory (default deliverables/phase5/, git-ignored):
//   screenshots/NN_*.png, screenshots/README.md   the 12 steps and the registered result (1440 x 900 viewport) and their index
//   UrjaSetu_Phase5_Screenshots.zip               the screenshots and the index (form field 12; the team reviews it before any upload)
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
const OUT = resolve(opt("--out", join(ROOT, "deliverables", "phase5")));
const SHOTS = join(OUT, "screenshots");
const ZIP = "UrjaSetu_Phase5_Screenshots.zip";
const RUNS_API = "/api/di/runs";

function fail(code, message) {
  console.error(`render-earlywarning: ${message}`);
  process.exit(code);
}

let host;
try { host = new URL(BASE).hostname; } catch { fail(2, `not a URL: ${BASE}`); }
if (!["127.0.0.1", "localhost", "[::1]"].includes(host)) fail(2, `refusing non-local base URL ${BASE}; render only from a local server`);

// The commit and tree state of the checkout that renders (the workbench's provenance carries versions, not git).
const git = (...a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const commit = git("rev-parse", "HEAD");
const clean = git("status", "--porcelain") === "";

mkdirSync(SHOTS, { recursive: true });
// Clear an earlier render so a stale image can never be zipped or indexed as if it came from this run.
for (const f of readdirSync(SHOTS)) if (/^\d\d_.+\.png$/.test(f) || f === "README.md") rmSync(join(SHOTS, f));
rmSync(join(OUT, ZIP), { force: true });

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, reducedMotion: "reduce" });
  const index = [];

  const pending = page.waitForResponse((r) => r.url().endsWith(RUNS_API) && r.request().method() === "POST", { timeout: 180_000 });
  await page.goto(`${BASE}/earlywarning`);
  await page.addStyleTag({ content: "html{scroll-behavior:auto !important}" });
  const res = await pending;
  if (!res.ok()) throw new Error(`POST ${RUNS_API} returned HTTP ${res.status()}`);
  const body = await res.json();
  const p = body.provenance;
  await page.getByText(`Run ${p.run_id} · seed ${p.seed} · week ${body.week.week}`, { exact: true }).waitFor({ timeout: 60_000 });
  await page.locator("section[aria-labelledby='registered-h']").waitFor({ timeout: 60_000 });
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

  await shot("01_intro_and_legend.png", "Headline, the SYNTHETIC label and the evidence legend (REAL PUBLIC DATA, PUBLIC-DATA PROXY, SYNTHETIC, ASSUMED), with Track P shown as not run.");
  await shot("02_dataset_and_quality.png", "Steps 1–2: the synthetic world, week and horizon; coverage, freshness and the exclusion codes this week.", ["#step-1", "#step-2"]);
  await shot("03_list_and_history.png", "Steps 3–4: the PROPOSED inspection list at the fixed budget (or the deferral to event history), and the event history known at as_of.", ["#step-3", "#step-4"]);
  await shot("04_trend_risk_reasons.png", "Steps 5–6: supply-quality trend, risk with its P10–P90 band and flags, and the reason codes (an explanation, not proof of a fault).", ["#step-5", "#step-6"]);
  await shot("05_suggested_inspection_and_status.png", "Step 7: the suggested inspection (never a grid action) and the status ladder: PROPOSED, then no simulated, authorised or completed action.", ["#step-7"]);
  await shot("06_event_history_and_comparison.png", "Steps 8–9, after the RETROSPECTIVE OUTCOME banner: event history's own list, and every method at the same budget.", ["#step-8", "#step-9"]);
  await shot("07_retrospective_outcome.png", "Step 10: what happened the next week in the synthetic world: finds, false alerts, misses and unknown outcomes.", ["#step-10"]);
  await shot("08_subgroups_and_abstention.png", "Step 11: subgroups (reported only with at least 30 positives) and abstention over the evaluation period.", ["#step-11"]);
  await shot("09_provenance.png", "Step 12: the reproducible report: run ID, versions, code fingerprint, config hash, as_of, latency and the JSON export.", ["#step-12"]);
  await shot("10_registered_result.png", "The registered protocol-v5 results: the Track S holdout (run once) and development, every gate with its interval, including every FAIL; Track P status.", ["section[aria-labelledby='registered-h']"]);

  const v = Object.entries(p).filter(([k]) => ["engine", "protocol", "world", "code_fingerprint", "config_hash"].includes(k));
  const md = [
    "# UrjaSetu Phase 5 (inspection-priority workbench): screenshots", "",
    "All screens are **SYNTHETIC**: a known-truth world on a local machine, with synthetic keys. No ESMI or utility data, no inspection issued, and no utility, OEM or person contacted.", "",
    `Captured ${new Date().toISOString().replace(/\.\d+Z$/, "Z")} by \`web/scripts/render-earlywarning.mjs\` from a local build of \`/earlywarning\` (viewport 1440 × 900).`,
    `Run \`${p.run_id}\`, seed ${p.seed} (world type ${p.world_type}), week ${body.week.week}. Code commit \`${commit.slice(0, 12)}\`, ${clean ? "clean working tree" : "**working tree had uncommitted changes**"}.`,
    `Versions: ${v.map(([k, x]) => `${k} \`${x}\``).join(", ")}.`, "",
    "| File | What it shows |", "|---|---|", ...index.map(([f, c]) => `| \`${f}\` | ${c} |`), "",
  ].join("\n");
  writeFileSync(join(SHOTS, "README.md"), md);
  execFileSync("zip", ["-j", "-q", "-X", join(OUT, ZIP), join(SHOTS, "README.md"), ...index.map(([f]) => join(SHOTS, f))]);
  console.log("wrote", ZIP);
} finally {
  await browser.close();
}
