// Captures the virtual power plant site and operator console from a running LOCAL server.
// Everything shown is SIMULATED on SYNTHETIC homes: no real home, device, message, payment or utility.
//
//   make build && make serve      # terminal 1: http://127.0.0.1:8000
//   make vpp-screenshots          # terminal 2: runs this script with its defaults
//   cd web && node scripts/render-vpp.mjs [--base URL] [--out DIR]
//
// Runs the typical evening from forecast to report, then the adverse evening, a refused event and the 400-home neighbourhood, all in
// its own demo session, so an open console is not disturbed. Every run writes a NEW folder and never touches an older one:
//   deliverables/vpp/<product>_<time>/NN_*.png      the pictures (git-ignored)
//   deliverables/vpp/<product>_<time>/README.md     index: scenario, seed, evidence class, code version and capture time of each picture
//   deliverables/vpp/<product>_<time>/index.json    the same for programs, with the SHA-256 of each picture
//   deliverables/vpp/<product>_<time>/UrjaSetu_VPP_Screenshots.zip      all of it (the team reviews it before any upload)
//   deliverables/vpp/INDEX.md                       which sets exist, newest first
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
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
const HOME = resolve(opt("--out", join(ROOT, "deliverables", "vpp")));
const ZIP = "UrjaSetu_VPP_Screenshots.zip";
const TYPICAL = 987071, ADVERSE = 987002, REFUSED = 987091;

function fail(code, message) {
  console.error(`render-vpp: ${message}`);
  process.exit(code);
}

let host;
try { host = new URL(BASE).hostname; } catch { fail(2, `not a URL: ${BASE}`); }
if (!["127.0.0.1", "localhost", "[::1]"].includes(host)) fail(2, `refusing non-local base URL ${BASE}; render only from a local server`);

const sha = (x) => createHash("sha256").update(x).digest("hex");
const git = (...a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
/** The code behind the pictures. With uncommitted changes the commit alone would be a false statement, so the changed files are hashed. */
function version() {
  const commit = git("rev-parse", "HEAD");
  const changed = git("ls-files", "-m", "-o", "--exclude-standard").split("\n").filter(Boolean).sort();
  const worktree = changed.length ? sha(changed.map((f) => `${f} ${existsSync(join(ROOT, f)) ? sha(readFileSync(join(ROOT, f))) : "deleted"}`).join("\n")) : null;
  const text = worktree ? `commit ${commit.slice(0, 12)} **plus ${changed.length} files changed and not committed** (worktree fingerprint ${worktree.slice(0, 16)})` : `commit ${commit.slice(0, 12)}, clean working tree`;
  return { commit, uncommitted_files: changed.length, worktree_sha256: worktree, text };
}
const code = version();
const get = (path) => fetch(`${BASE}/api/vpp${path}`).then((r) => r.json());
const first = await get("/meta");
const taken = new Date().toISOString().replace(/\.\d+Z$/, "Z");
const OUT = join(HOME, `${first.data.product}_${taken.replace(/[-:]/g, "")}`);
if (existsSync(OUT)) fail(2, `${OUT} exists`);
mkdirSync(OUT, { recursive: true });

const index = [], errors = [];
const NAMES = { [TYPICAL]: "typical", [ADVERSE]: "adverse", [REFUSED]: "refused by the grid check" };
let now = { scenario: "n40", seed: TYPICAL };
const note = (file, caption, view) => {
  index.push({ file, caption, scenario: now.scenario, seed: now.seed, evening: NAMES[now.seed], evidence: "SIMULATED on SYNTHETIC homes", view, taken: new Date().toISOString(), sha256: sha(readFileSync(join(OUT, file))) });
  console.log("wrote", file);
};
const browser = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
try {
  async function visitor(options) {
    const context = await browser.newContext({ reducedMotion: "reduce", ...options });
    const page = await context.newPage();
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    const open = async (path) => {
      await page.goto(`${BASE}${path}`);
      await page.waitForLoadState("networkidle");
      await page.waitForFunction(() => !document.querySelector(".v-loading .spinner, .v-evening-wait"), null, { timeout: 60_000 });
      await page.waitForTimeout(400);
    };
    // The same calls as the console's buttons, in the session of the open page.
    const step = (path, body = {}) => page.evaluate(async ([path, body]) => {
      const r = await fetch(`/api/vpp${path}`, { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json", "X-Demo-Session": sessionStorage.getItem("urjasetu-vpp-session") } });
      if (!r.ok) throw new Error(`POST ${path} returned HTTP ${r.status}`);
    }, [path, body]);
    const evening = async (scenario, seed, steps = []) => {
      now = { scenario, seed };
      await step("/reset", { scenario, seed });
      for (const s of steps) await step(s);
    };
    return { context, page, open, step, evening };
  }
  const { context, page, open, step, evening } = await visitor({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const DESK = "desktop, 1440 px";

  /** `what`: "page", or ids of sections and locators that are cut out together. */
  async function shot(file, caption, what) {
    const path = join(OUT, file);
    if (what === "page") await page.screenshot({ path, fullPage: true });
    else {
      const rects = [];
      for (const id of what) {
        const l = typeof id === "string" ? page.locator(`#${id}`) : id;
        await l.waitFor({ state: "visible", timeout: 60_000 });
        rects.push(await l.evaluate((el) => { const r = el.getBoundingClientRect(); return { x: r.left + scrollX, y: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY }; }));
      }
      const x = Math.min(...rects.map((q) => q.x)), y = Math.min(...rects.map((q) => q.y));
      const r = Math.max(...rects.map((q) => q.r)), b = Math.max(...rects.map((q) => q.b));
      await page.screenshot({ path, fullPage: true, clip: { x: Math.max(0, x - 24), y: Math.max(0, y - 16), width: r - x + 48, height: b - y + 32 } });
    }
    note(file, caption, DESK);
  }

  await open("/operator");
  await evening("n40", TYPICAL);
  await open("/");
  await shot("01_homepage.png", "Front page: what UrjaSetu is, the word simulation, and three evenings side by side.", "page");
  await open("/scenarios");
  await shot("02_three_evenings.png", "Typical, favourable and adverse evening beside the middle of 93, then three sizes. On the adverse evening the event makes the shortage larger.", "page");
  await open("/operator");
  await shot("03_neighbourhood.png", "The street at 16:00: when supply runs short, what to do, and the forty homes on one transformer.", ["outlook", "street"]);
  await shot("04_phases_before.png", "Each phase by forecast, before anybody is asked. Phase C is forecast over its rating.", ["phases"]);
  await open("/forecast");
  await shot("05_forecast.png", "Demand forecast for every quarter hour with its range, the supply limit and the methods that competed.", "page");
  await open("/fleet");
  await shot("06_homes.png", "Every home and battery: who can help tonight, and the reason for each that cannot.", "page");
  await step("/event");
  await open("/operator/event");
  await shot("07_event_and_grid_check.png", "The planned event, and the grid check: two homes held back because their refill would load a full phase.", ["create", "grid"]);
  await shot("08_safety_and_reasons.png", "The independent safety check of every planned home, and why each home was chosen or left out.", ["safety", "homes"]);
  await step("/event/notify");
  await step("/event/dispatch");
  await open("/dispatch");
  await shot("09_participation.png", "Simulated messages and the answer of each home: one yes, one no, one without an answer.", ["ask"]);
  await shot("10_delivered.png", "The same evening with and without the event: 0.29 kWh from one home.", ["feeder"]);
  await shot("11_phases_after.png", "Each phase with and without the event. Phase C stays over its rating for 120 minutes. The event did not relieve it.", ["network"]);
  await shot("12_batteries.png", "What each battery did, with the decision at planning and the one at its start.", ["batteries"]);
  await shot("13_refill.png", "The refill after the event: more energy comes back than was given.", ["rebound"]);
  await step("/event/settle");
  await open("/settlement");
  await shot("14_settlement.png", "Energy measured, and the accounts of operator, homes and both together. The evening loses money.", ["energy", "value"]);
  await shot("15_conclusion.png", "What worked, what did not and what nobody has tested.", ["verdict"]);
  await shot("16_audit_report.png", "The event report: every step in order, with its hash chain.", ["report"]);
  const envelope = await page.evaluate(() => fetch("/api/vpp/event/report", { headers: { "X-Demo-Session": sessionStorage.getItem("urjasetu-vpp-session") } }).then((r) => r.json()));

  await evening("n40", ADVERSE, ["/event", "/event/notify", "/event/dispatch", "/event/settle"]);
  await open("/dispatch");
  await shot("17_adverse_evening.png", "The adverse evening: the refill makes the shortage larger and loads phase A while it is over its rating.", ["feeder", "network"]);
  await evening("n40", REFUSED, ["/event"]);
  await open("/operator/event");
  await shot("18_refused_event.png", "An event the grid check refuses: every suitable home would load a full phase, so nobody can be asked.", ["create", "grid"]);
  await evening("n400", TYPICAL, ["/event", "/event/notify", "/event/dispatch"]);
  await open("/dispatch");
  await shot("19_protective_stops.png", "400 homes: two passed at planning and were stopped at their start by a new reading. Their batteries gave nothing.", ["batteries"]);
  await page.setViewportSize({ width: 1440, height: 1900 }); // the whole record of one home, which scrolls on a lower screen
  await open("/fleet?home=T02-H050");
  await shot("20_one_home_stopped.png", "One of them from planning to its stop, each decision with the reading it used.", [page.getByRole("complementary", { name: /home 50/ })]);
  now = { scenario: "n40", seed: TYPICAL };
  await page.setViewportSize({ width: 1440, height: 900 });
  await open("/research");
  await shot("21_research.png", "The registered one-time test of the engine: 6 of 14 claims held. And what the grid check costs and prevents.", "page");
  await context.close();

  const phone = await visitor({ ...devices["Pixel 7"] });
  await phone.open("/operator");
  await phone.evening("n40", TYPICAL, ["/event", "/event/notify", "/event/dispatch", "/event/settle"]);
  for (const [file, path, id, caption] of [
    ["22_phone_neighbourhood.png", "/operator", null, "The console on a phone."],
    ["23_phone_phases.png", "/dispatch", "network", "The phases on a phone."],
    ["24_phone_settlement.png", "/settlement", "value", "The accounts on a phone."],
  ]) {
    await phone.open(path);
    if (id) await phone.page.locator(`#${id}`).evaluate((el) => el.scrollIntoView({ block: "start" }));
    await phone.page.screenshot({ path: join(OUT, file) });
    note(file, caption, "phone, Pixel 7 emulation");
  }
  await phone.context.close();

  if (errors.length) throw new Error(`the pages reported errors:\n${errors.join("\n")}`);
  const after = version();
  if (after.worktree_sha256 !== code.worktree_sha256 || after.commit !== code.commit) throw new Error("the code changed while the pictures were taken, so their version is not known; run it again");
  const report = envelope.data;
  const facts = { taken, code: { commit: code.commit, uncommitted_files: code.uncommitted_files, worktree_sha256: code.worktree_sha256 }, product: first.data.product, engine: envelope.engine, evidence: "SIMULATED on SYNTHETIC homes", typical_config_hash: report.config_hash, audit_verified: report.audit.verified, pictures: index };
  writeFileSync(join(OUT, "index.json"), JSON.stringify(facts, null, 1) + "\n");
  writeFileSync(join(OUT, "README.md"), [
    "# UrjaSetu virtual power plant: screenshots", "",
    "All screens are **SIMULATED on SYNTHETIC homes**, on a local machine. No real home, device, message, payment or utility.", "",
    `Captured ${taken} by \`web/scripts/render-vpp.mjs\`. Product \`${first.data.product}\`, engine \`${envelope.engine}\`. Code: ${code.text}.`,
    `Evening of ${report.date}, configuration hash \`${report.config_hash.slice(0, 16)}…\`, audit chain ${report.audit.verified ? "verified" : "**NOT verified**"}.`,
    "Desktop views have device scale 2. SHA-256 of each picture: `index.json`.", "",
    "| File | What it shows | Homes | Evening | Seed | View |", "|---|---|---|---|---|---|",
    ...index.map((x) => `| \`${x.file}\` | ${x.caption} | ${x.scenario.slice(1)} | ${x.evening} | ${x.seed} | ${x.view} |`), "",
  ].join("\n"));
  execFileSync("zip", ["-j", "-q", "-X", join(OUT, ZIP), join(OUT, "README.md"), join(OUT, "index.json"), ...index.map((x) => join(OUT, x.file))]);

  const sets = readdirSync(HOME, { withFileTypes: true }).filter((d) => d.isDirectory() && existsSync(join(HOME, d.name, "index.json"))).map((d) => ({ name: d.name, ...JSON.parse(readFileSync(join(HOME, d.name, "index.json"), "utf8")) })).sort((a, b) => b.taken.localeCompare(a.taken));
  writeFileSync(join(HOME, "INDEX.md"), [
    "# Screenshot sets of the virtual power plant", "", "All SIMULATED on SYNTHETIC homes. Newest first. No set is ever overwritten.", "",
    "| Folder | Taken | Product | Code | Pictures |", "|---|---|---|---|---|",
    ...sets.map((s) => `| \`${s.name}/\` | ${s.taken} | ${s.product} | ${s.code.commit.slice(0, 12)}${s.code.uncommitted_files ? ` plus ${s.code.uncommitted_files} uncommitted files (${s.code.worktree_sha256.slice(0, 16)})` : ", clean"} | ${s.pictures.length} |`),
    ...(existsSync(join(HOME, "screenshots", "README.md")) ? ["| `screenshots/` | see its README.md | vpp-1.0, before the hardening of 2026-12-27 | see its README.md | 13 |"] : []), "",
  ].join("\n"));
  console.log("wrote", join(OUT, ZIP));
} finally {
  await browser.close();
}
