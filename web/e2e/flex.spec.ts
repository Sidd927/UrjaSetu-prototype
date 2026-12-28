import { expect, test } from "@playwright/test";

// The advisory-first flex v2 page against the real server and engine (SIMULATION; development seeds only).
test("flex page runs the advisory-first journey with the fixed roster by default", async ({ page }) => {
  const run = page.waitForResponse((r) => r.url().endsWith("/api/flex2/runs") && r.request().method() === "POST");
  await page.goto("/flex");
  const res = await run;
  expect(res.status()).toBe(201);
  expect(res.headers()["x-urjasetu-mode"]).toBe("SIMULATION");
  expect(JSON.parse(res.request().postData() ?? "{}")).toMatchObject({ scenario: "V0_canonical_fixed_roster", regime: null });
  await expect(page.locator(".flex-sim")).toHaveText("SIMULATED");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Advisory-first neighbourhood flexibility intelligence");
  await expect(page.getByText(/Run [0-9a-f]{12} · seed 943001 · day \d+/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("radio", { name: /Primary demonstrator — Voluntary advisory demand curtailment/ })).toBeChecked();
  await expect(page.getByText(/Conservative operating scenario — Fixed roster\./)).toBeVisible();
  await expect(page.locator("#step-12")).toContainText("flex-2.0");
  await expect(page.getByRole("heading", { name: /Research only \/ gated — Coordinated inverter charging \(H2 failed\)/ })).toBeVisible();
  // Switching the policy does not re-run; switching the shedding mode does.
  await page.getByRole("radio", { name: /Household resilience comparator/ }).check();
  await expect(page.locator(".flex-verdict")).toContainText("B · Critical-load-first");
  const rerun = page.waitForResponse((r) => r.url().endsWith("/api/flex2/runs") && r.request().method() === "POST");
  await page.getByRole("combobox", { name: "Shedding mode" }).selectOption("quota_credit");
  expect(JSON.parse((await rerun).request().postData() ?? "{}")).toMatchObject({ regime: "quota_credit" });
  await expect(page.getByText(/HYPOTHETICAL rule from the v1 lab/)).toBeVisible({ timeout: 30_000 });
  // The verdict names the hypothetical allocation mechanism instead of reading as "advice cut load-shedding".
  await page.getByRole("radio", { name: /Primary demonstrator/ }).check();
  await expect(page.locator(".flex-verdict")).toContainText("only because the HYPOTHETICAL quota-credit rule moved scheduled shedding between homes");
});

test("reserved seeds are refused by both flex APIs", async ({ request }) => {
  expect((await request.post("/api/flex/runs", { data: { seed: 20261121 } })).status()).toBe(422);
  const r = await request.post("/api/flex2/runs", { data: { seed: 949001 } });
  expect(r.status()).toBe(422);
  expect(r.headers()["content-type"]).toContain("application/problem+json");
});
