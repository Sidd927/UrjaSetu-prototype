import { expect, test } from "@playwright/test";
import { watchErrors } from "./helpers";

// The Phase 4 transformer watch-list against the real server and engine (SIMULATION; demonstration seeds only).
test("watch-list runs the 13-step journey on a demonstration subdivision", async ({ page }) => {
  const errors = watchErrors(page);
  const run = page.waitForResponse((r) => r.url().endsWith("/api/flex4/runs") && r.request().method() === "POST");
  await page.goto("/watchlist");
  const res = await run;
  expect(res.status()).toBe(201);
  expect(res.headers()["x-urjasetu-mode"]).toBe("SIMULATION");
  expect(JSON.parse(res.request().postData() ?? "{}")).toEqual({ seed: 965001, k: 12, budget: 300000, data_variant: "D0" });
  await expect(page.locator(".flex-sim")).toHaveText("SIMULATED");
  await expect(page.getByText(/Run [0-9a-f]{12} · seed 965001/)).toBeVisible({ timeout: 60_000 });
  for (let i = 1; i <= 13; i++) await expect(page.locator(`#step-${i}`)).toBeVisible();
  const rows = page.locator("table.watch tbody tr");
  await expect(rows).toHaveCount(12);
  await expect(page.locator("table.watch").getByText("NOT ISSUED")).toHaveCount(12);
  // open the second card
  const second = rows.nth(1).getByRole("button");
  const id = (await second.textContent()) ?? "";
  await second.click();
  await expect(page.getByRole("heading", { name: `#2 · ${id}` })).toBeVisible();
  await expect(page.locator("#step-9")).toContainText("Oracle · not deployable");
  await expect(page.getByRole("note")).toContainText("SIMULATED OUTCOME");
  // the published holdout result: its headline names the transparent method that won as the recommendation
  await expect(page.getByRole("heading", { name: "Holdout seeds 969001–969060 (confirmatory, run once)" })).toBeVisible();
  await expect(page.locator(".gate-headline").first()).toContainText("not UrjaSetu");
  // a smaller crew re-runs with K = 6
  const rerun = page.waitForResponse((r) => r.url().endsWith("/api/flex4/runs") && r.request().method() === "POST");
  await page.getByRole("combobox", { name: "Field visits (K)" }).selectOption("6");
  expect(JSON.parse((await rerun).request().postData() ?? "{}")).toMatchObject({ k: 6 });
  await expect(rows).toHaveCount(6, { timeout: 60_000 });
  expect(errors).toEqual([]);
});

test("the watch-list API refuses holdout and calibration seeds", async ({ request }) => {
  for (const seed of [969001, 960001]) {
    const r = await request.post("/api/flex4/runs", { data: { seed } });
    expect(r.status()).toBe(422);
    expect(r.headers()["content-type"]).toContain("application/problem+json");
    expect((await r.json()).code).toBe("reserved_seed");
  }
});
