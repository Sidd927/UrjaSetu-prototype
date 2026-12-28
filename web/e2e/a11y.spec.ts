import { AxeBuilder } from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { simulatorReady } from "./helpers";

// Automated WCAG 2.1 A/AA checks with axe. Serious and critical violations fail the test; the rest are reported.
const VPP = ["/", "/platform", "/research", "/about", "/operator", "/forecast", "/fleet", "/fleet?home=T01-H008", "/operator/event", "/dispatch", "/settlement", "/scenarios"];
const PAGES = [...VPP, "/research/workbench", "/workbench", "/workbench?tab=coverage", "/workbench?tab=baselines", "/workbench?tab=method", "/stage5m", "/flex", "/watchlist", "/earlywarning", "/app/overview", "/app/feeder", "/app/dispatch", "/app/reliability", "/app/economics", "/app/lab", "/app/faults", "/console/"];

for (const path of PAGES) {
  test(`axe: ${path}`, async ({ page }, info) => {
    await page.emulateMedia({ reducedMotion: "reduce" }); // final states, no mid-animation colours
    await page.goto(path);
    if (path.startsWith("/app")) await simulatorReady(page);
    else await page.waitForLoadState("networkidle");
    await page.waitForTimeout(1500); // Motion keeps opacity fades under reduced motion: test the settled page
    const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    const blocking = res.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    await info.attach("axe.json", { body: JSON.stringify(res.violations, null, 1), contentType: "application/json" });
    expect(blocking.map((v) => `${v.id}: ${v.help} (${v.nodes.length}) e.g. ${v.nodes[0]?.target.join(" ")}`)).toEqual([]);
  });
}

// The operator pages change most once an event exists, so check them again at the end of the workflow.
test("axe: operator pages after a settled event", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/operator");
  await page.getByText("Simulated time").waitFor();
  await page.evaluate(async () => {
    const h = { "Content-Type": "application/json", "X-Demo-Session": sessionStorage.getItem("urjasetu-vpp-session")! };
    for (const p of ["/event", "/event/notify", "/event/dispatch", "/event/settle"]) await fetch(`/api/vpp${p}`, { method: "POST", headers: h, body: "{}" });
    sessionStorage.setItem("urjasetu-vpp-guide", "15"); // with the guide bar open; its button would start a clean evening
  });
  await page.goto("/settlement");
  await expect(page.getByRole("complementary", { name: "Guided demo" })).toBeVisible();
  for (const path of ["/operator", "/fleet?home=T01-H008", "/operator/event", "/dispatch", "/settlement"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    await expect(page.getByText("EventSettled", { exact: true })).toBeVisible();
    const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    const blocking = res.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    expect(blocking.map((v) => `${path} ${v.id}: ${v.help} (${v.nodes.length}) e.g. ${v.nodes[0]?.target.join(" ")}`)).toEqual([]);
  }
});
