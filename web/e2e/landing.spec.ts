import { expect, test } from "@playwright/test";
import { watchErrors } from "./helpers";

test("landing page loads, explains the idea and labels its evidence", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/stage5m");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("The battery is already there.");
  await expect(page.getByText("Illustrative sequence")).toBeVisible();
  for (const id of ["problem", "reframe", "how", "live", "engineering", "results", "safety"]) {
    await expect(page.locator(`#${id}`)).toBeAttached();
  }
  expect(errors).toEqual([]);
});

test("the hero scopes the page and points to the Phase 2 advisory demonstrator", async ({ page }) => {
  await page.goto("/stage5m");
  const notice = page.getByRole("note", { name: "Phase 2 submission" });
  await expect(notice).toContainText("advisory-first neighbourhood flexibility intelligence");
  await expect(notice).toContainText("not part of the Phase 2 product");
  await notice.getByRole("link", { name: /Open the Phase 2 advisory demonstrator/ }).click();
  await expect(page).toHaveURL(/\/flex$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Advisory-first neighbourhood flexibility intelligence");
});

test("the main call to action opens the working simulator", async ({ page }) => {
  await page.goto("/stage5m");
  await page.getByRole("link", { name: /Explore the live simulation/ }).click();
  await expect(page).toHaveURL(/\/app/);
  await expect(page.locator("#verdict-h")).toBeVisible();
});

test("the live preview runs the real engine and hands the same run to the simulator", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/stage5m#live");
  const verdict = page.locator(".lp-verdict-line");
  await expect(verdict).toBeVisible(); // default feeder, run by the engine
  await expect(page.locator(".lp-spread-line")).toContainText("on average across"); // the seed spread leads
  await page.getByRole("button", { name: /Weak transformers/ }).click();
  await expect(page.locator(".lp-verdict-line.benefit")).toBeVisible();
  const text = (await page.locator(".lp-verdict-line").innerText()).trim();
  const runId = (await page.locator(".lp-foot .mono").innerText()).split(" ")[0];
  // run_id is 32 hex since the Stage 4 v1.3 scheme (run-id-2); 16-hex legacy ids remain valid for old runs.
  expect(runId).toMatch(/^run_[0-9a-f]{16}(?:[0-9a-f]{16})?$/);
  await page.getByRole("link", { name: /Open this run in the simulator/ }).click();
  await expect(page).toHaveURL(new RegExp(`run=${runId}`));
  // The landing rounds to whole hours and the simulator shows one decimal (336.5 vs 337 on Linux), so compare values.
  const num = (s: string) => Number(s.replace(/,/g, ""));
  const landingHours = num(text.match(/^([\d,]+)/)?.[1] ?? "NaN");
  await expect(page.locator("#verdict-h")).toContainText("fell by");
  const simText = await page.locator("#verdict-h").innerText();
  const simHours = num(simText.match(/fell by ([\d,.]+)/)?.[1] ?? "NaN");
  expect(Math.abs(simHours - landingHours)).toBeLessThanOrEqual(0.5);
  expect(errors).toEqual([]);
});

test("honest results come from the benchmark and include negative economics", async ({ page, request }) => {
  const bench = await (await request.get("/api/lab/benchmark")).json();
  await page.goto("/stage5m#results");
  await expect(page.locator(".bench-row").first()).toBeVisible();
  const negative = Object.entries(bench.presets).filter(([k, v]: [string, any]) => k !== "no_eligible" && v.stats.resource_inr_per_year.mean < 0).length;
  const total = Object.keys(bench.presets).length - 1;
  await expect(page.locator(".callout.neg .big")).toHaveText(`${negative}/${total}`);
  await page.getByRole("button", { name: /Show all \d+ presets/ }).click();
  await expect(page.locator(".bench-row:not(.bench-head)")).toHaveCount(Object.keys(bench.presets).length);
});

test("the real-data pipeline card reports what this machine actually ran, and links to the console", async ({ page, request }) => {
  const overview = await (await request.get("/api/overview")).json();
  await page.goto("/stage5m#results");
  const card = page.locator(".pipe");
  await expect(card.locator(".pipe-stats")).toBeVisible();
  const loadIsReal = String(overview.sources.load).startsWith("REAL");
  await expect(card.locator(".pipe-sources li").first()).toContainText(loadIsReal ? "Real" : "Synthetic");
  await expect(card).toContainText(`${overview.safety_gate.approved_calls} approved`);
  await card.getByRole("link", { name: /Open the operator console/ }).click();
  await expect(page).toHaveURL(/\/console\/$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("operator console");
  await page.getByRole("link", { name: "Scenario simulator" }).click();
  await expect(page.locator("#verdict-h")).toBeVisible();
});
