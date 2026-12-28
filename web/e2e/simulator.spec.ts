import { expect, test } from "@playwright/test";
import { simulatorReady, watchErrors } from "./helpers";

test("the simulator loads a real run with its context", async ({ page, request }) => {
  const errors = watchErrors(page);
  await page.goto("/app/overview");
  await simulatorReady(page);
  await expect(page).toHaveURL(/run=run_[0-9a-f]{16}(?:[0-9a-f]{16})?(?:&|$)/); // 32 hex (run-id-2) or legacy 16 hex
  const runId = new URL(page.url()).searchParams.get("run")!;
  const bundle = await (await request.get(`/api/lab/runs/${runId}`)).json();
  await expect(page.locator(".topbar-verdict .num")).toContainText(`${bundle.summary.headline.avoided >= 0 ? (bundle.summary.headline.avoided > 0 ? "+" : "±") : "−"}`);
  await expect(page.locator(".anatomy .anat")).toHaveCount(6);
  await expect(page.getByText("Simulation · synthetic data")).toBeVisible();
  // One seed is one draw: the overview leads with the preset's benchmark mean, read from the same benchmark file.
  const bench = await (await request.get("/api/lab/benchmark")).json();
  const mean = Math.round(bench.presets[bundle.meta.scenario].stats.avoided_critical_interruption_household_hours.mean);
  await expect(page.locator(".verdict-spread-line")).toContainText(`${mean > 0 ? "+" : mean < 0 ? "−" : "±"}${Math.abs(mean)} critical-load household-hours`);
  await expect(page.locator(".verdict-spread-line")).toContainText(`across ${bench.seeds_per_preset} seeds`);
  expect(errors).toEqual([]);
});

test("choosing a scenario re-runs the engine and updates the results", async ({ page }) => {
  await page.goto("/app/overview");
  await simulatorReady(page);
  const before = new URL(page.url()).searchParams.get("run");
  await page.locator(".topbar select").selectOption("weak_transformers");
  await expect(page.locator(".runstatus.done")).toBeVisible({ timeout: 60_000 });
  await expect.poll(() => new URL(page.url()).searchParams.get("run")).not.toBe(before);
  await expect(page.locator(".scenario-line")).toContainText("weak transformers");
  await expect(page.locator("#verdict-h")).toContainText("fell by");
});

test("feeder mimic is keyboard operable and links to the decision explanation", async ({ page }) => {
  await page.goto("/app/overview");
  await simulatorReady(page);
  const dt = page.getByRole("button", { name: /^DT1:/ });
  await dt.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(".mimic-detail-h h3")).toHaveText("DT1");
  const chip = page.locator(".home-chip").first();
  if (await chip.count()) {
    await chip.click();
    await page.getByRole("button", { name: /Explain every rule for this home/ }).click();
    await expect(page).toHaveURL(/\/app\/dispatch/);
    await expect(page.locator(".explain")).toBeVisible();
    await expect(page.locator(".explain-reason")).not.toBeEmpty();
  }
});

test("dispatch explanations switch language and show every rule", async ({ page }) => {
  await page.goto("/app/dispatch");
  await simulatorReady(page);
  await expect(page.locator(".explain")).toBeVisible();
  await page.locator("summary", { hasText: "Every rule checked" }).click();
  await expect(page.locator(".checks li")).toHaveCount(11);
  await page.getByRole("button", { name: "हिन्दी" }).click();
  await expect(page.locator(".explain-reason.hi")).toBeVisible();
  await expect(page.getByText("draft translations pending native-speaker review")).toBeVisible();
});

test("the scenario lab runs the engine with the changed settings and compares results", async ({ page }) => {
  await page.goto("/app/lab");
  await simulatorReady(page);
  await page.locator("#c-part").fill("0.9");
  await expect(page.locator(".runbar-txt")).toContainText("with 1 change");
  await expect(page.locator(".runbar .chip.warn")).toHaveText("Not yet run");
  await page.getByRole("button", { name: "Run scenario" }).click();
  await expect(page.locator("table.compare")).toBeVisible({ timeout: 60_000 });
  await expect(page.locator(".runbar .chip.neutral")).toHaveText("Already shown below");
  await expect(page.locator(".scenario-line")).toContainText("lab");
});

test("a fault demonstration exercises the real failure path and shows the safety response", async ({ page }) => {
  await page.goto("/app/faults");
  await simulatorReady(page);
  await page.locator(".fault", { hasText: "Emergency stop" }).getByRole("button").click();
  await expect(page.locator(".fault.current h3")).toHaveText("Emergency stop", { timeout: 60_000 });
  await expect(page.locator(".timeline")).toContainText("estop");
  await expect(page.locator(".timeline")).toContainText("new dispatch blocked");
  await expect(page.getByText("chain verifies")).toBeVisible();
});

test("exports return the run being displayed", async ({ page, request }) => {
  await page.goto("/app/exports");
  await simulatorReady(page);
  const runId = new URL(page.url()).searchParams.get("run")!;
  const href = await page.getByRole("link", { name: "Full result bundle (JSON)" }).getAttribute("href");
  const json = await (await request.get(href!)).json();
  expect(json.meta.run_id).toBe(runId);
  const csv = await request.get(`/api/lab/runs/${runId}/export/csv?table=decisions`);
  expect(csv.status()).toBe(200);
  expect((await csv.text()).startsWith("# SIMULATION")).toBe(true);
});

test("an API failure produces a clear error, not fabricated data", async ({ page }) => {
  await page.route("**/api/lab/**", (route) => route.abort());
  await page.goto("/app/overview");
  await expect(page.getByRole("alert")).toContainText("Could not load a run");
  await expect(page.getByRole("button", { name: "Retry the default scenario" })).toBeVisible();
  await expect(page.locator("#verdict-h")).toHaveCount(0);
});

test("the operator console loads the real-data pipeline and reports the safety gate", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/console/");
  await expect(page.getByRole("heading", { name: "Independent safety gate" })).toBeVisible();
  await expect(page.getByText(/approved, \d+ blocked/)).toBeVisible();
  await expect(page.getByText("No call ended below the reserve on the simulated true charge.")).toBeVisible();
  expect(errors).toEqual([]);
});
