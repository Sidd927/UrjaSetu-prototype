import type { ConsoleMessage, Page } from "@playwright/test";

/** Collect console errors and page crashes; tests assert the list stays empty. */
export function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m: ConsoleMessage) => { if (m.type() === "error") errors.push(m.text()); });
  return errors;
}

/** Wait until the simulator has a loaded run (verdict visible and no run in progress). */
export async function simulatorReady(page: Page): Promise<void> {
  await page.locator("#verdict-h, .panel-h h2").first().waitFor();
  await page.locator(".runstatus.running").waitFor({ state: "detached" }).catch(() => undefined);
}
