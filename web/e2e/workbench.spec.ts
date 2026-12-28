import { expect, test, type Page } from "@playwright/test";
import { watchErrors } from "./helpers";

// The reliability investigation workbench against the real server and engine (inv-1.0, SYNTHETIC seeded fixture).
// The fixture is pinned (seed 20261224), so the order below is the deterministic demo, not a claim about real premises.

async function ready(page: Page, path = "/workbench") {
  await page.request.post("/api/investigate/reset"); // the demo starts clean whatever ran before
  await page.goto(path);
  await expect(page.locator(".wb-list .wb-row").first()).toBeVisible();
}

test("the full operator journey: scope, queue, evidence, day trace, review, export, reset", async ({ page }) => {
  const errors = watchErrors(page);
  await ready(page);

  // 1. scope and evidence class are on screen before anything else
  await expect(page.locator(".wb-mode")).toHaveText("SYNTHETIC DEMO DATA");
  const banner = page.getByRole("note", { name: "Evidence status" });
  await expect(banner).toContainText("Seeded demonstration data in the Prayas ESMI file layout");
  await expect(banner).toContainText("NOT OBTAINED");
  await expect(page.locator(".wb-datasets")).toContainText("Prayas ESMI");
  await expect(page.locator(".wb-datasets li.off")).toContainText("NOT OBTAINED");

  // 2. the queue: event-history order, the crew-budget line, abstentions held apart and unranked
  const rows = page.locator(".wb-list").first().locator(".wb-row");
  await expect(rows.nth(0)).toContainText("SYN Site 16");
  await expect(rows.nth(0)).toContainText("Investigate");
  await expect(page.locator(".wb-budget-line")).toContainText("Crew budget 3");
  await expect(page.locator(".wb-row.inv")).toHaveCount(3);
  const held = page.locator(".wb-row.abstain");
  await expect(held).toHaveCount(4);
  for (const s of ["SYN Site 06", "SYN Site 07", "SYN Site 08", "SYN Site 11"]) await expect(held.filter({ hasText: s })).toHaveCount(1);
  await expect(held.first().locator(".rank")).toHaveText("—");

  // 3. evidence for one item: reasons, caveats, no inferred asset mapping
  await rows.filter({ hasText: "SYN Site 09" }).getByRole("button").click();
  await expect(page).toHaveURL(/loc=syn-site-09/);
  const detail = page.locator("article.wb-detail");
  await expect(detail.getByRole("heading", { level: 2 })).toHaveText("SYN Site 09");
  await expect(detail.locator(".wb-nomap")).toContainText("not available");
  await expect(detail.locator(".wb-codes.reason")).toContainText("R_REPEAT_SUSTAINED");
  await expect(detail.getByRole("list", { name: "Status of this item" })).toContainText("Sent to a utilitynone");

  // 4. a day's minute readings: chart and table views, episode focus
  const days = detail.getByRole("group", { name: /Days in the window/ }).getByRole("button");
  await expect(days).toHaveCount(28);
  await days.nth(10).click();
  await expect(page).toHaveURL(/day=2025-06-12/);
  await expect(detail.getByRole("img").first()).toHaveAttribute("aria-label", /12 Jun/);
  await detail.getByRole("radiogroup", { name: "Show as" }).getByRole("radio", { name: "Table" }).click();
  await expect(detail.locator("table").filter({ hasText: "Hour" }).first()).toBeVisible();
  await detail.getByRole("radiogroup", { name: "Show as" }).getByRole("radio", { name: "Chart" }).click();

  // 5. the operator review is kept in the session and lands in the export
  const review = detail.getByRole("form", { name: "Operator review" });
  await review.getByRole("radio", { name: /Data issue/ }).check();
  await review.getByRole("textbox").fill("E2E: compare with the register first.");
  const saved = page.waitForResponse((r) => r.url().endsWith("/api/investigate/reviews") && r.request().method() === "POST");
  await review.getByRole("button", { name: "Save review" }).click();
  expect((await saved).status()).toBe(201);
  await expect(rows.filter({ hasText: "SYN Site 09" }).locator(".wb-reviewed")).toBeVisible();
  const report = await (await page.request.get("/api/investigate/report?as_of=2025-06-30&lookback=28&budget=3")).json();
  expect(report.evidence).toBe("SYNTHETIC");
  expect(report.reviews).toEqual([expect.objectContaining({ location: "syn-site-09", decision: "data_issue" })]);
  const href = await page.getByRole("link", { name: "Export report (JSON)" }).getAttribute("href");
  expect(href).toContain("/api/investigate/report?");

  // 6. the budget and the window change the proposal, and only that
  await page.getByRole("button", { name: "One more location" }).click();
  await expect(page.locator(".wb-row.inv")).toHaveCount(4);
  await page.getByRole("radiogroup", { name: "History window" }).getByRole("radio", { name: "7 days" }).click();
  await expect(page.locator(".wb-summary")).toContainText("7-day window");

  // 7. reset clears reviews and returns to the default view
  await page.getByRole("button", { name: "Reset demo" }).click();
  await expect(page).toHaveURL(/\/workbench$/);
  await expect(page.locator(".wb-summary")).toContainText("28-day window · crew budget 3");
  await expect(page.locator(".wb-reviewed")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("coverage, baselines and method tabs show the data's limits and the losing comparisons", async ({ page }) => {
  const errors = watchErrors(page);
  await ready(page);
  const tabs = page.getByRole("tablist", { name: "Workbench views" });

  await tabs.getByRole("tab", { name: "Coverage and quality" }).click();
  await expect(page).toHaveURL(/tab=coverage/);
  await expect(page.getByRole("group", { name: /Coverage of 16 SYNTHETIC monitored premises over 28 days/ })).toBeVisible();
  await expect(page.locator(".wb-legend").filter({ hasText: "Stuck sensor" })).toBeVisible();
  await expect(page.getByRole("row", { name: /SYN Site 09/ }).last()).toContainText("6"); // identical duplicate hours

  await tabs.getByRole("tab", { name: "Baselines" }).click();
  const cmp = page.locator("table").filter({ hasText: "Random order (expected value)" });
  await expect(cmp).toContainText("Event history: sustained count, then minutes");
  await expect(cmp).toContainText("UNVALIDATED alternative");
  await expect(page.getByText("S-1 · INCONCLUSIVE")).toBeVisible();
  await expect(page.getByText("S-3a · FAIL")).toBeVisible();
  await expect(page.locator("tr.oracle").first()).toContainText("not deployable");

  await tabs.getByRole("tab", { name: "Evidence, method and limits" }).click();
  await expect(page.getByText("NOT_SHOWN_S2_PASS__NOT_OBTAINED")).toBeVisible();
  await expect(page.getByText("Four clocks, kept apart")).toBeVisible();
  await expect(page.getByText(/no utility, meter-data, SCADA, messaging or device system is connected/)).toBeVisible();

  // arrow keys move between tabs
  await tabs.getByRole("tab", { name: "Evidence, method and limits" }).press("ArrowLeft");
  await expect(tabs.getByRole("tab", { name: "Baselines" })).toBeFocused();
  await expect(page).toHaveURL(/tab=baselines/);
  expect(errors).toEqual([]);
});

test("an abstained item says why and what evidence would resolve it", async ({ page }) => {
  await ready(page, "/workbench?loc=syn-site-07");
  const detail = page.locator("article.wb-detail");
  await expect(detail.getByRole("heading", { level: 2 })).toHaveText("SYN Site 07");
  await expect(detail.locator(".wb-detail-st")).toContainText("Abstain");
  await expect(detail.locator(".wb-codes.abstain")).toContainText("A_STUCK_SENSOR");
});

test("the API refuses the unobtained ESMI dataset and any day after the as-of cut", async ({ request }) => {
  const esmi = await request.get("/api/investigate/queue?dataset=esmi-v2");
  expect(esmi.status()).toBe(409);
  expect(esmi.headers()["content-type"]).toContain("application/problem+json");
  expect((await esmi.json()).code).toBe("dataset_unavailable");
  const late = await request.get("/api/investigate/locations/syn-site-01/days/2025-06-30?as_of=2025-06-30");
  expect(late.status()).toBe(409);
  expect((await late.json()).code).toBe("after_cut");
  const meta = await request.get("/api/investigate/meta");
  expect(meta.headers()["x-urjasetu-evidence"]).toBe("SYNTHETIC");
});

test("the workbench home is kept at its archive address and still leads to the workbench", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/research/workbench");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Find the supply problems worth a crew's time");
  await expect(page.locator("#main")).toContainText("SYNTHETIC DEMO DATA");
  await expect(page.locator("#evidence")).toContainText("NOT OBTAINED");
  await page.getByRole("link", { name: "Stage 5M landing page (historical)" }).click();
  await expect(page).toHaveURL(/\/stage5m$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("The battery is already there.");
  await page.goto("/research/workbench");
  await page.getByRole("link", { name: /Open the workbench/ }).first().click();
  await expect(page).toHaveURL(/\/workbench$/);
  await expect(page.locator(".wb-list .wb-row").first()).toBeVisible();
  expect(errors).toEqual([]);
});
