import { expect, test } from "@playwright/test";
import { simulatorReady } from "./helpers";

test("mobile: the Stage 5M landing has no horizontal overflow and its menu works", async ({ page }) => {
  await page.goto("/stage5m");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(await page.evaluate(() => window.innerWidth));
  await page.getByRole("button", { name: "Sections menu" }).click();
  await page.locator(".l-nav nav.open").getByRole("link", { name: "Results" }).click();
  await expect(page).toHaveURL(/#results/);
});

test("mobile: the simulator's tab strip navigates between views", async ({ page }) => {
  await page.goto("/app/overview");
  await simulatorReady(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(await page.evaluate(() => window.innerWidth));
  await page.locator(".rail").getByRole("link", { name: /Dispatch/ }).click();
  await expect(page).toHaveURL(/\/app\/dispatch/);
  await expect(page.locator(".rail a[aria-current='page']")).toContainText("Dispatch");
});

test("mobile: the workbench has no horizontal overflow and a chosen item comes into view", async ({ page }) => {
  await page.request.post("/api/investigate/reset");
  await page.goto("/workbench");
  await expect(page.locator(".wb-list .wb-row").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(await page.evaluate(() => window.innerWidth));
  await page.locator(".wb-row").filter({ hasText: "SYN Site 10" }).getByRole("button").click();
  const h = page.locator("#wb-detail-h");
  await expect(h).toHaveText("SYN Site 10");
  await expect(h).toBeFocused();
  await expect(h).toBeInViewport();
  for (const t of ["coverage", "baselines", "method"]) {
    await page.goto(`/workbench?tab=${t}`);
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(await page.evaluate(() => window.innerWidth));
  }
});

test("mobile: the workbench home has no horizontal overflow", async ({ page }) => {
  await page.goto("/research/workbench");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(await page.evaluate(() => window.innerWidth));
  await expect(page.getByRole("link", { name: /Open the workbench/ }).first()).toBeVisible();
});

test("mobile: no virtual power plant page overflows, before or after an event", async ({ page }) => {
  const pages = ["/", "/platform", "/research", "/about", "/operator", "/forecast", "/fleet", "/fleet?home=T01-H008", "/operator/event", "/dispatch", "/settlement", "/scenarios"];
  const check = async (list: string[]) => {
    for (const p of list) {
      await page.goto(p);
      await page.waitForLoadState("networkidle");
      expect(await page.evaluate(() => document.documentElement.scrollWidth), p).toBeLessThanOrEqual(await page.evaluate(() => window.innerWidth));
    }
  };
  await check(pages);
  await page.evaluate(async () => {
    const h = { "Content-Type": "application/json", "X-Demo-Session": sessionStorage.getItem("urjasetu-vpp-session")! };
    for (const p of ["/event", "/event/notify", "/event/dispatch", "/event/settle"]) await fetch(`/api/vpp${p}`, { method: "POST", headers: h, body: "{}" });
  });
  await check(["/operator", "/fleet?home=T01-H008", "/operator/event", "/dispatch", "/settlement"]);
});

test("mobile: the menu opens and the guided demo works by touch", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Menu" }).tap();
  await page.getByRole("navigation", { name: "Site" }).getByRole("link", { name: "Operator console" }).tap();
  await expect(page).toHaveURL(/\/operator$/);
  await page.getByRole("button", { name: "Guided demo" }).tap();
  await expect(page.getByText("Step 1 of 15")).toBeVisible();
  await page.getByRole("button", { name: /^Next: / }).tap();
  await expect(page.getByText("Step 2 of 15")).toBeVisible();
  await expect(page.getByRole("note")).toContainText("No household, device, message or payment is real.");
});
