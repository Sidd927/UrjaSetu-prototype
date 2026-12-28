import { expect, test } from "@playwright/test";
import { watchErrors } from "./helpers";

// The Phase 5 inspection-priority workbench against the real server and engine (SYNTHETIC; demonstration seeds only).
test("inspection-priority workbench runs the 12-step journey on a demonstration world", async ({ page }) => {
  const errors = watchErrors(page);
  const run = page.waitForResponse((r) => r.url().endsWith("/api/di/runs") && r.request().method() === "POST");
  await page.goto("/earlywarning");
  const res = await run;
  expect(res.status()).toBe(201);
  expect(res.headers()["x-urjasetu-mode"]).toBe("SIMULATION");
  expect(JSON.parse(res.request().postData() ?? "{}")).toEqual({ seed: 975001, week: 82 });
  await expect(page.locator(".flex-sim")).toHaveText("SYNTHETIC");
  await expect(page.getByText(/Run [0-9a-f]{12} · seed 975001 · week 82/)).toBeVisible({ timeout: 60_000 });
  for (let i = 1; i <= 12; i++) await expect(page.locator(`#step-${i}`)).toBeVisible();
  const rows = page.locator("table.watch tbody tr");
  const listed = await rows.count();
  expect(listed).toBeGreaterThan(0);
  // one exact PROPOSED status chip per row (the table caption also says "Proposed", so match exactly, in the body)
  await expect(page.locator("table.watch tbody").getByText("PROPOSED", { exact: true })).toHaveCount(listed);
  // the four statuses: proposed, nothing simulated, authorised or done
  await expect(page.getByRole("list", { name: "Status of this list" })).toContainText("Completed field actionnone");
  // open the second card when there is one
  if (listed > 1) {
    const second = rows.nth(1).getByRole("button");
    const id = (await second.textContent()) ?? "";
    await second.click();
    await expect(page.getByRole("heading", { name: `#2 · ${id}` })).toBeVisible();
  }
  await expect(page.locator("#step-9")).toContainText("upper bound (method check)");
  await expect(page.getByRole("note")).toContainText("RETROSPECTIVE OUTCOME");
  await expect(page.getByText(/Track P: Prayas ESMI minute-wise voltage/)).toBeVisible();
  // the published holdout result: S-5 stays a FAIL, with erratum E2's reading (declared before the holdout) under it
  const holdout = page.getByRole("list", { name: /^Track S holdout seeds 979001–979060 .*: gates$/ });
  await expect(holdout).toContainText("S-5 · FAIL");
  await expect(holdout).toContainText("The FAIL stands as registered. It matches the no-label null, so it is not evidence of leakage");
  // another week re-runs
  const rerun = page.waitForResponse((r) => r.url().endsWith("/api/di/runs") && r.request().method() === "POST");
  await page.getByRole("combobox", { name: "Week (as_of Monday 00:00)" }).selectOption("70");
  expect(JSON.parse((await rerun).request().postData() ?? "{}")).toEqual({ seed: 975001, week: 70 });
  await expect(page.getByText(/Run [0-9a-f]{12} · seed 975001 · week 70/)).toBeVisible({ timeout: 60_000 });
  expect(errors).toEqual([]);
});

test("the workbench API refuses holdout and calibration seeds", async ({ request }) => {
  for (const seed of [979001, 970001]) {
    const r = await request.post("/api/di/runs", { data: { seed, week: 80 } });
    expect(r.status()).toBe(422);
    expect(r.headers()["content-type"]).toContain("application/problem+json");
    expect((await r.json()).code).toBe("reserved_seed");
  }
});
