// Takes the submission's screenshots from a running local server of the released code. Nothing on a page is changed.
// Usage: node capture_screenshots.mjs <server URL> <output folder>
import { createRequire } from "node:module";
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
const here = dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(join(here, "../../../web/package.json"))("@playwright/test");
const [BASE = "http://127.0.0.1:8000", OUT = join(here, "../screenshots")] = process.argv.slice(2);
if (!/^http:\/\/(127\.0\.0\.1|localhost)(:|\/|$)/.test(BASE)) throw new Error("local server only");
mkdirSync(OUT, { recursive: true });
const errors = [], index = [];
const browser = await chromium.launch();
const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, reducedMotion: "reduce" })).newPage();
page.on("pageerror", (e) => errors.push(String(e)));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
const open = async (p) => { await page.goto(BASE + p); await page.waitForLoadState("networkidle"); await page.waitForFunction(() => !document.querySelector(".v-loading .spinner, .v-evening-wait"), null, { timeout: 60000 }); await page.waitForTimeout(500); };
const step = (p, body = {}) => page.evaluate(async ([p, body]) => {
  const r = await fetch(`/api/vpp${p}`, { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json", "X-Demo-Session": sessionStorage.getItem("urjasetu-vpp-session") } });
  if (!r.ok) throw new Error(`${p}: HTTP ${r.status}`);
}, [p, body]);
let seed = 987071;
const save = (file, caption, buf) => { writeFileSync(join(OUT, file), buf); index.push({ file, caption, seed, taken: new Date().toISOString(), sha256: createHash("sha256").update(readFileSync(join(OUT, file))).digest("hex") }); console.log(file); };
// The window as a user sees it, of a given height, from the top of the page.
const view = async (file, caption, height) => { await page.setViewportSize({ width: 1440, height }); await page.waitForTimeout(300); save(file, caption, await page.screenshot()); await page.setViewportSize({ width: 1440, height: 900 }); };
// One or more whole sections, from the top of the first to the bottom of the last.
const cut = async (file, caption, ids) => {
  const q = [];
  for (const id of ids) { const l = typeof id === "string" ? page.locator(id).first() : id; await l.waitFor({ state: "visible" }); q.push(await l.evaluate((el) => { const r = el.getBoundingClientRect(); return { x: r.left + scrollX, y: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY }; })); }
  const x = Math.max(0, Math.min(...q.map((a) => a.x)) - 24), y = Math.max(0, Math.min(...q.map((a) => a.y)) - 16);
  save(file, caption, await page.screenshot({ fullPage: true, clip: { x, y, width: Math.max(...q.map((a) => a.r)) + 24 - x, height: Math.max(...q.map((a) => a.b)) + 16 - y } }));
};
await open("/operator"); await step("/reset", { scenario: "n40", seed });
await open("/"); await view("01_front_page.png", "Front page: what UrjaSetu is, and the typical evening replayed on 40 synthetic homes.", 1390);
await open("/operator"); await view("02_operator_console.png", "The operator console at 16:00: when supply runs short, what to do, and why tonight.", 1060);
await cut("03_forty_homes.png", "The simulated street: forty homes on one 63 kVA transformer.", ["#street"]);
await open("/forecast"); await view("04_forecast.png", "Demand forecast for every quarter hour with its likely range, against the power available.", 1200);
await open("/fleet"); await view("05_homes_and_batteries.png", "Every home and battery: who can help tonight, and the reason for each that cannot.", 1250);
await step("/event"); await open("/operator/event");
await cut("06_event_plan.png", "The planned event: requested, planned and expected energy, and what stays open.", ["#create"]);
await cut("07_safety_check.png", "The independent safety check with 38 rules, why homes were left out, and the limits applied.", ["#safety"]);
await cut("08_grid_check.png", "The grid check by phase: two homes held back because their refill would load a full phase. Phases are assumed.", ["#grid"]);
await step("/event/notify"); await step("/event/dispatch");
await page.setViewportSize({ width: 780, height: 900 }); await open("/dispatch");
// Ends below the table of answers. The message drafts under it are left out: no native speaker has checked the Hindi and Marathi texts.
await cut("09_household_answers.png", "The simulated answers: one yes, one no, one without an answer.", [page.locator("#ask h2"), page.locator("#ask table")]);
await page.setViewportSize({ width: 1440, height: 900 }); await open("/dispatch");
await cut("10_event_result.png", "The same evening with and without the event: 0.29 kWh from one home, shortage 1.37 to 1.14 kWh.", ["#feeder"]);
await cut("11_battery_decisions.png", "What each battery did, with the safety decision at planning and the one at its start.", ["#batteries"]);
await cut("12_refill.png", "The refill after the event: 0.54 kWh comes back for 0.29 kWh given.", ["#rebound"]);
await step("/event/settle"); await open("/settlement");
await cut("13_settlement.png", "The accounts of operator, homes and both together, at illustrative prices. The evening loses ₹13.40.", ["#value"]);
await cut("14_conclusion.png", "What worked, what did not and what nobody has tested.", ["#verdict"]);
await cut("15_audit_record.png", "The event report: every step in order, in a record that shows any change.", ["#report"]);
await open("/scenarios"); await view("16_three_evenings.png", "Typical, favourable and adverse evening side by side. On the adverse one the event makes the shortage larger.", 2200);
seed = 987002; await step("/reset", { scenario: "n40", seed }); for (const s of ["/event", "/event/notify", "/event/dispatch"]) await step(s);
await open("/dispatch"); await cut("17_adverse_evening.png", "The adverse evening: the refill makes the shortage larger, 0.09 to 0.10 kWh.", ["#feeder"]);
await browser.close();
if (errors.length) throw new Error("the pages reported errors:\n" + errors.join("\n"));
writeFileSync(join(OUT, "index.json"), JSON.stringify({ product: "vpp-1.1", evidence: "SIMULATED on SYNTHETIC homes", pictures: index }, null, 1) + "\n");
