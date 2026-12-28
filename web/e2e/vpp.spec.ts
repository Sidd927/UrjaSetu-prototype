import { expect, test, type Locator, type Page } from "@playwright/test";
import { watchErrors } from "./helpers";

// The virtual power plant against the real server and the real engine. Every tab has its own demo session, so tests do not mix.
const bar = (page: Page) => page.getByRole("complementary", { name: "Guided demo" });
const NOTE = "No household, device, message or payment is real.";

/** Calls the API with this tab's own session. */
const api = <T,>(page: Page, path: string, body?: unknown): Promise<{ status: number; data: T; detail?: string }> =>
  page.evaluate(async ([p, b]) => {
    const r = await fetch(`/api/vpp${p}`, { method: b === undefined ? "GET" : "POST", headers: { "Content-Type": "application/json", "X-Demo-Session": sessionStorage.getItem("urjasetu-vpp-session")! }, body: b === undefined ? undefined : JSON.stringify(b) });
    const j = await r.json();
    return { status: r.status, data: j.data, detail: j.detail };
  }, [path, body] as const);

async function open(page: Page, path: string) {
  await page.goto(path);
  await expect(page.getByText("Simulated time")).toBeVisible(); // the session exists
}
/** The three evenings the demo compares. A test names the one it needs, so a new default cannot change what it checks. */
const TYPICAL = 987071, FAVOURABLE = 2026, ADVERSE = 987002;
async function toState(page: Page, state: "planned" | "notified" | "settled", seed = TYPICAL, scenario = "n40") {
  await open(page, "/operator");
  if (seed !== TYPICAL || scenario !== "n40") expect((await api(page, "/reset", { scenario, seed })).status).toBe(200);
  for (const p of state === "planned" ? ["/event"] : state === "notified" ? ["/event", "/event/notify"] : ["/event", "/event/notify", "/event/dispatch", "/event/settle"]) expect((await api(page, p, {})).status).toBeLessThan(300);
}

test("the fifteen-step demo runs from the front page to the event report", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("already sitting in people's homes");
  await expect(page.getByText("Simulated evening, synthetic homes")).toBeVisible();
  await page.getByRole("button", { name: "Run the demo evening" }).click();
  const seen: string[] = [];
  const expected: [RegExp, string][] = [
    [/\/operator$/, "Forty homes on one transformer"], [/\/forecast$/, "Demand is expected to pass supply"], [/\/fleet$/, "3 homes can help from 18:45 to 20:15"],
    [/\/fleet$/, "5 of the 23 homes in the programme pass every check on the battery"], [/\/operator$/, "Phase C is forecast to pass its rating"], [/\/operator\/event$/, "18:45 to 20:15, 2.5 kWh requested"],
    [/\/operator\/event$/, "The safety check passed all 3 chosen homes"], [/\/dispatch$/, "1 said yes, 1 no, 1 did not answer"], [/\/dispatch$/, "The evening has run"],
    [/\/dispatch$/, "0.29 kWh moved off the grid by 1 home"], [/\/dispatch$/, "Each phase, with and without the event"], [/\/dispatch$/, "What each battery did"],
    [/\/dispatch$/, "After the event, the batteries refill"], [/\/settlement$/, "At these prices the event loses ₹13.40"], [/\/settlement$/, "What this evening shows"],
  ];
  for (let i = 0; i < 15; i++) {
    await expect(bar(page).getByText(`Simulation, step ${i + 1} of 15`)).toBeVisible();
    seen.push(await bar(page).getByRole("heading").innerText());
    const act = bar(page).getByRole("button", { name: /^(Create the event|Simulate the messages|Run the event|Settle the event)$/ });
    if ([5, 7, 8, 13].includes(i)) await act.click();
    const [url, head] = expected[i]!;
    await expect(page).toHaveURL(url);
    await expect(page.getByRole("main").getByRole("heading", { name: head })).toBeVisible(); // the page's own heading, not the guide's
    await expect(page.getByRole("note")).toContainText(NOTE);
    await bar(page).getByRole("button", { name: i < 14 ? /^Next: / : "Finish" }).click();
  }
  expect(new Set(seen).size).toBe(15);
  await expect(bar(page)).toHaveCount(0);
  await expect(page.getByText("Chain intact")).toBeVisible();
  for (const h of ["What worked", "What did not", "What nobody has tested"]) await expect(page.getByRole("heading", { name: h })).toBeVisible();
  expect(errors).toEqual([]);
});

test("reset gives the same evening again, to the last digit", async ({ page }) => {
  await toState(page, "settled");
  const first = (await api<Record<string, unknown>>(page, "/event/settlement")).data;
  await page.goto("/settlement");
  await page.getByRole("button", { name: "Reset demo" }).click();
  await expect(page.getByRole("heading", { name: "Nothing to settle" })).toBeVisible();
  await toState(page, "settled");
  expect((await api<Record<string, unknown>>(page, "/event/settlement")).data).toEqual(first);
});

test("an event cannot be dispatched twice", async ({ page }) => {
  await toState(page, "notified");
  await page.goto("/dispatch");
  await page.getByRole("button", { name: "Run the event" }).dblclick();
  await expect(page.getByRole("heading", { name: "The evening has run" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Run the event" })).toHaveCount(0);
  const before = (await api<{ metrics: unknown }>(page, "/event/results")).data;
  await api(page, "/event/dispatch", {}); // asking again, past the page
  expect((await api<{ metrics: unknown }>(page, "/event/results")).data).toEqual(before);
  await api(page, "/event/settle", {});
  const log = (await api<{ audit: { entries: { action: string }[] } }>(page, "/event/report")).data.audit.entries;
  expect(log.filter((e) => e.action === "simulated dispatch")).toHaveLength(1);
});

test("a no is honoured, and an opt-out takes effect in a planned event", async ({ page }) => {
  await toState(page, "notified", FAVOURABLE);
  await page.goto("/dispatch");
  const row = page.getByRole("group", { name: "Homes asked and their answers" }).getByRole("row").nth(2);
  const name = await row.getByRole("rowheader").innerText();
  await row.getByRole("button", { name: `Change ${name} to no` }).click();
  await expect(page.getByRole("heading", { name: "2 said yes, 1 no, 0 did not answer" })).toBeVisible();
  await expect(row.getByRole("button")).toHaveCount(0); // a no cannot be turned back into a yes, on the page or past it
  const no = Object.entries((await api<{ event: { replies: Record<string, string> } }>(page, "/event")).data.event.replies).find(([, v]) => v === "declined")![0];
  const back = await api(page, `/event/replies/${no}`, { reply: "accepted" });
  expect([back.status, back.detail]).toEqual([409, expect.stringContaining("no")]);
  await page.getByRole("button", { name: "Run the event" }).click();
  await expect(page.getByRole("heading", { name: "The evening has run" })).toBeVisible();
  await expect(page.getByRole("group", { name: "Outcome by home" }).getByRole("row").filter({ has: page.getByRole("link", { name, exact: true }) })).toContainText("Said no");

  await page.getByRole("button", { name: "Reset demo" }).click();
  await expect(page.getByRole("heading", { name: "No event to dispatch" })).toBeVisible();
  await api(page, "/event", {});
  await page.goto("/fleet?home=T01-H024");
  await page.getByRole("button", { name: "Opt this home out" }).click();
  await expect(page.getByText("This home has opted out. It will not be asked.")).toBeVisible();
  await page.goto("/operator/event");
  await expect(page.getByRole("heading", { name: "2 homes chosen, 38 not" })).toBeVisible();
});

test("the emergency stop blocks new events until it is cleared", async ({ page }) => {
  await toState(page, "notified");
  await page.goto("/dispatch");
  await page.getByRole("button", { name: "Stop everything now" }).click();
  await expect(page.getByRole("alert")).toContainText("The emergency stop is on.");
  await page.goto("/operator"); // the reason is the stop, and nothing on the page may blame the grid check
  await expect(page.getByRole("alert")).toContainText("The emergency stop is on.");
  await expect(page.locator("#outlook")).toBeVisible();
  await expect(page.getByRole("main")).not.toContainText("holds back");
  await page.goto("/operator/event");
  await expect(page.getByRole("button", { name: "Create the event" })).toBeDisabled();
  expect((await api(page, "/event", {})).status).toBe(409);
  await page.getByRole("button", { name: "Clear the emergency stop" }).click();
  await expect(page.getByRole("button", { name: "Create the event" })).toBeEnabled();
});

test("tables hold the same numbers as the charts, and charts can be read by keyboard", async ({ page }) => {
  await toState(page, "settled");
  await page.goto("/dispatch");
  const fig = page.getByRole("figure", { name: "The whole neighbourhood" });
  await fig.getByRole("img").focus();
  await page.keyboard.press("Home");
  const d = (await api<{ with: number[]; without: number[]; supply: number[] }>(page, "/event/results")).data;
  await expect(fig.locator(".v-tip")).toContainText(`${d.without[64]!.toFixed(1)} kW`);
  await page.keyboard.press("ArrowRight");
  await expect(fig.locator(".v-tip")).toContainText("16:15");
  await expect(fig.locator(".v-tip")).toContainText(`${d.supply[65]!.toFixed(1)} kW`);
  await fig.getByRole("button", { name: "Show table" }).click();
  const cells = await fig.getByRole("row").nth(1 + 12).getByRole("cell").allInnerTexts();
  expect(cells).toEqual([d.without[76]!, d.with[76]!, d.supply[76]!].map((v) => v.toFixed(1)));
});

test("a window that would make the evening worse carries a warning before anyone is asked", async ({ page }) => {
  await open(page, "/operator/event");
  await page.getByLabel("Set my own window and target").check();
  await page.getByRole("combobox", { name: /^Start/ }).selectOption("18:00");
  await page.getByRole("combobox", { name: /^Length/ }).selectOption("60 minutes");
  await page.getByLabel("Target, kW").fill("3");
  await page.getByRole("button", { name: "Create the event" }).click();
  await expect(page.getByRole("alert")).toContainText("This event is expected to make the evening worse.");
});

test("the guided demo starts from a clean evening, whatever was open before", async ({ page }) => {
  await toState(page, "settled");
  await page.goto("/settlement");
  await page.getByRole("button", { name: "Guided demo" }).click();
  await expect(bar(page).getByText("Simulation, step 1 of 15")).toBeVisible();
  await expect(page).toHaveURL(/\/operator$/);
  expect((await api<{ event: unknown }>(page, "/event")).data.event).toBeNull();
});

test("an unknown address says so and leads back", async ({ page }) => {
  await page.goto("/no-such-page");
  await expect(page.getByRole("heading", { name: "Nothing at this address." })).toBeVisible();
  await page.getByRole("link", { name: "open the operator console" }).click();
  await expect(page).toHaveURL(/\/operator$/);
});

test("mistakes and a stopped server are explained in plain words", async ({ page }) => {
  await open(page, "/operator/event");
  await page.getByLabel("Set my own window and target").check();
  await page.getByLabel("Target, kW").fill("0");
  await expect(page.getByRole("alert")).toHaveText("Give a target above zero.");
  await expect(page.getByRole("button", { name: "Create the event" })).toBeDisabled();
  await page.getByLabel("Target, kW").fill("2");
  await page.route("**/api/vpp/event", (r) => (r.request().method() === "POST" ? r.abort() : r.continue()));
  await page.getByRole("button", { name: "Create the event" }).click();
  await expect(page.getByRole("alert")).toContainText("The UrjaSetu server is not answering.");
  await page.unroute("**/api/vpp/event");
  await page.getByRole("button", { name: "Create the event" }).click();
  await expect(page.getByText("Request typed by the operator.")).toBeVisible();
});

test("the report downloads with its label, and prices can be changed without changing the energy", async ({ page }) => {
  await toState(page, "settled");
  await page.goto("/settlement");
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download report" }).click()]);
  expect(file.suggestedFilename()).toMatch(/SIMULATED\.json$/);
  const energy = page.getByRole("heading", { name: "0.29 kWh delivered, of 2.48 kWh requested" });
  await expect(energy).toBeVisible();
  await page.getByRole("combobox", { name: /^Prices/ }).selectOption("none");
  await expect(page.getByRole("heading", { name: "No prices supplied, so there is no value yet" })).toBeVisible();
  await expect(energy).toBeVisible();
});

test("every money column adds up to the paisa and is the server's own total, on all three evenings", async ({ page }) => {
  type Net = Record<"operator" | "households" | "combined", number>;
  const amounts = async (l: Locator) => (await l.allTextContents()).map((t) => { expect(t).toMatch(/^−?₹[\d,]+\.\d\d$/); return Math.round(Number(t.replace("−", "-").replace(/[₹,]/g, "")) * 100); });
  const sum = (v: number[]) => v.reduce((a, b) => a + b, 0);
  for (const [seed, asked] of [[TYPICAL, 3], [FAVOURABLE, 3], [ADVERSE, 5]] as const) {
    await toState(page, "settled", seed);
    await page.goto("/settlement");
    for (const book of ["low", "base", "high"]) {
      await Promise.all([page.waitForResponse((r) => r.url().endsWith("/event/settle") && r.ok()), page.getByRole("combobox", { name: /^Prices/ }).selectOption(book)]);
      const s = (await api<{ value: { price_book: { name: string } }; accounts: { net: Net } }>(page, "/event/settlement")).data, net = s.accounts.net;
      await expect(page.locator("#value")).toContainText(`${s.value.price_book.name}.`);
      const table = page.getByRole("group", { name: "Who pays and who gains" });
      for (const [i, key] of (["operator", "households", "combined"] as const).entries()) {
        const column = table.locator(`tr td:nth-of-type(${i + 1})`).filter({ hasText: "₹" });
        const lines = await amounts(column), last = lines.pop()!;
        expect(lines.length).toBeGreaterThanOrEqual(3);
        expect(sum(lines)).toBe(last);
        expect(last).toBe(Math.round(net[key] * 100));
      }
      expect(Math.round(net.operator * 100) + Math.round(net.households * 100)).toBe(Math.round(net.combined * 100));
      await expect(page.locator("#value").getByRole("alert")).toHaveCount(0);
      const homes = page.getByRole("group", { name: "Settlement by home" }).locator("tbody tr");
      expect(await homes.count()).toBe(asked);
      const all = [0, 0, 0, 0];
      for (const row of await homes.all()) {
        const money = await amounts(row.locator("td").filter({ hasText: "₹" }));
        const [credit, bill, wear, left] = money;
        expect(credit! - bill! - wear!).toBe(left);
        money.forEach((v, i) => { all[i] = all[i]! + v; });
      }
      expect(await amounts(page.getByRole("group", { name: "Settlement by home" }).locator("tfoot td").filter({ hasText: "₹" }))).toEqual(all);
      expect(all[3]).toBe(Math.round(net.households * 100));
    }
  }
});

test("the phases are shown before and after the event, with the server's own figures and no false good news", async ({ page }) => {
  type Plan = { phases: { phase: string; chosen: string[]; held_back: string[] }[]; held_back: { id: string }[]; summary: string };
  await toState(page, "settled", ADVERSE);
  await page.goto("/operator/event");
  const g = (await api<{ event: { grid: Plan } }>(page, "/event")).data.event.grid;
  await expect(page.getByRole("heading", { name: `The grid check held back ${g.held_back.length} homes` })).toBeVisible();
  await expect(page.locator("#grid")).toContainText(g.summary);
  await expect(page.getByRole("group", { name: "Homes held back by the grid check" }).locator("tbody tr")).toHaveCount(g.held_back.length);
  await page.goto("/dispatch");
  const n = (await api<{ summary: string; phases: { phase: string; over_without: number; over_with: number; peak_with: number; level: string; new_over: number }[] }>(page, "/event/network")).data;
  await expect(page.locator("#network")).toContainText(n.summary);
  const rows = page.getByRole("group", { name: "Phases with and without the event" }).locator("tbody tr");
  await expect(rows).toHaveCount(3);
  for (const [i, p] of n.phases.entries()) {
    await expect(rows.nth(i)).toContainText(`${p.peak_with.toFixed(1)}%`);
    await expect(rows.nth(i).locator("td").nth(3)).toHaveText(String(p.over_without));
    await expect(rows.nth(i).locator("td").nth(4)).toHaveText(String(p.over_with));
    if (p.level === "over") await expect(rows.nth(i)).toContainText("Over its rating");
    if (p.new_over) await expect(rows.nth(i)).toContainText(`${p.new_over} minutes of new overload`);
    await expect(rows.nth(i).locator(".v-tag.good")).toHaveCount(0);
  }
  expect(n.phases.some((p) => p.new_over > 0)).toBe(true); // this evening has the bad news the page must not hide
});

test("a home stopped at its start shows both decisions and the reason, and its battery is not used", async ({ page }) => {
  type Row = { id: string; state: string; explanation: string; delivered_kwh: number; at_planning: { end: number; floor: number }; at_start: { end: number; floor: number } };
  await toState(page, "settled", TYPICAL, "n400");
  await page.goto("/dispatch");
  const stops = (await api<{ outcomes: Row[] }>(page, "/event/results")).data.outcomes.filter((o) => o.state === "PROTECTIVE_STOP");
  expect(stops.length).toBeGreaterThan(0);
  await expect(page.getByRole("heading", { name: `${stops.length} homes passed at planning and were stopped at the start` })).toBeVisible();
  for (const o of stops) {
    expect(o.at_planning.end).toBeGreaterThanOrEqual(o.at_planning.floor);
    expect(o.at_start.end).toBeLessThan(o.at_start.floor);
    expect(o.delivered_kwh).toBe(0);
    await expect(page.locator("#batteries")).toContainText(o.explanation);
  }
  await page.goto(`/fleet?home=${stops[0]!.id}`);
  const steps = page.getByRole("complementary", { name: /^T\d+, home/ }).getByRole("listitem");
  await expect(steps.filter({ hasText: "Passed the safety check" })).toHaveCount(1);
  await expect(steps.filter({ hasText: "Stopped to protect the battery" })).toHaveCount(1);
  await page.goto("/operator");
  await expect(page.getByText("Phases not checked.")).toBeVisible();
});

test("the three evenings are compared on three pages, and picking one opens it", async ({ page }) => {
  await open(page, "/scenarios");
  const table = page.getByRole("group", { name: "Three evenings compared" });
  for (const seed of [TYPICAL, FAVOURABLE, ADVERSE]) await expect(table.getByRole("cell", { name: String(seed), exact: true })).toBeVisible();
  await expect(table.getByRole("row", { name: /^Combined programme net/ })).toContainText("−₹13.40");
  await table.getByRole("button", { name: "Open the adverse evening" }).click();
  await expect(page.getByRole("combobox", { name: /^Evening/ })).toHaveValue(String(ADVERSE));
  await page.goto("/operator");
  await expect(page.getByRole("heading", { name: "This is the adverse evening" })).toBeVisible();
  await page.getByRole("button", { name: "Reset demo" }).click(); // a reset keeps the evening that is open
  await expect(page.getByRole("combobox", { name: /^Evening/ })).toHaveValue(String(ADVERSE));
  await page.getByRole("combobox", { name: /^Evening/ }).selectOption("Typical");
  await expect(page.getByRole("heading", { name: "This is the typical evening" })).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "An ordinary evening, a good one and a bad one" })).toBeVisible();
  await expect(page.getByRole("group", { name: "Three evenings compared" })).toContainText("with 30 new or heavier");
  await expect(page.getByText(/On the other 107 evenings the forecast asked for nothing, and 72 of them ran short/)).toBeVisible();
});

test("an event the grid check refuses is explained, and nobody can be asked", async ({ page }) => {
  await open(page, "/operator");
  await api(page, "/reset", { scenario: "n40", seed: 987091 });
  await api(page, "/event", {});
  await page.goto("/operator/event");
  await expect(page.getByRole("heading", { name: "The grid check refused this event" })).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Nobody can be asked for this event.");
  await expect(page.getByRole("link", { name: "Go to dispatch" })).toHaveCount(0);
  await page.goto("/dispatch");
  await expect(page.getByRole("heading", { name: "Nobody can be asked" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Simulate the messages" })).toHaveCount(0);
  expect((await api(page, "/event/notify", {})).status).toBe(409);
});

test("what is missing is put down to its real causes, and a refused plan is not blamed on the grid check alone", async ({ page }) => {
  await toState(page, "planned");
  await page.goto("/operator/event");
  const causes = "1.3 kWh because too few homes pass the checks, and 0.5 kWh because the grid check held back 2 homes.";
  await expect(page.locator("#create")).toContainText(`1.8 kWh of it stays open even if every chosen home says yes: ${causes}`);
  await api(page, "/event/notify", {});
  await page.goto("/operator/event");
  await expect(page.locator("#create")).toContainText("What stays open after the answers. Arrange about 2.3 kWh from somewhere else");
  await expect(page.locator("#create")).toContainText(`1.8 kWh of it would have stayed open even if every chosen home had said yes: ${causes}`);
  await api(page, "/reset", { scenario: "n40", seed: 987065 });
  await page.goto("/operator");
  await expect(page.locator("#outlook")).toContainText("The grid check holds back 3 homes, and the other 4 could cover too little of this request");
  await api(page, "/event", {});
  await page.goto("/operator/event");
  await expect(page.getByText("Planned, nobody can be asked")).toBeVisible();
  await expect(page.getByRole("main")).not.toContainText("homes ahead in the rotation cover the request");
});

test("an evening on which nobody was asked, or nobody came, is settled in words that fit it", async ({ page }) => {
  for (const [seed, head, text] of [[987116, "Nobody was asked, so no money moved", "No home could be asked, so nothing was given"], [987114, "At these prices the event loses ₹6.00", "No home took part, so nothing was given or refilled."]] as const) {
    await toState(page, "settled", seed);
    await page.goto("/settlement");
    await expect(page.getByRole("heading", { name: head })).toBeVisible();
    await expect(page.locator("#value")).toContainText(text);
    await expect(page.getByRole("main")).not.toContainText("makes ₹0.00");
  }
});

test("when every yes becomes a no, the event can be closed and another one planned", async ({ page }) => {
  await toState(page, "notified");
  await page.goto("/dispatch");
  await page.getByRole("button", { name: /^Change Home \d+ to no$/ }).click();
  await expect(page.getByRole("heading", { name: "No home said yes, so there is nothing to run" })).toBeVisible();
  await page.getByRole("button", { name: "Close this event and plan another" }).click();
  await expect(page).toHaveURL(/\/operator\/event$/);
  await expect(page.getByRole("button", { name: "Create the event" })).toBeEnabled();
});

test("a quiet forecast does not promise a quiet evening", async ({ page }) => {
  await open(page, "/operator");
  await api(page, "/reset", { scenario: "n40", seed: 987142 }); // 10.8 kWh short in the simulation, and the forecast saw none of it
  await page.goto("/operator");
  await expect(page.getByRole("heading", { name: "The forecast asks for no event, unless demand runs high" })).toBeVisible();
  await expect(page.locator("#outlook")).toContainText("In our runs, 65 of 84 evenings with such a forecast ran short all the same.");
  // The operator can plan for high demand, and only then. The page never calls that plan a cut of a forecast shortage.
  await expect(page.locator("#outlook")).toContainText("If demand runs high: 6.8 kWh of power missing, between 18:15 and 21:15.");
  await page.goto("/operator/event");
  await expect(page.getByRole("button", { name: "Create the event" })).toBeDisabled();
  await page.getByRole("checkbox", { name: /high end of the range/ }).check();
  await expect(page.getByText(/On 3 the shortage grew: part of it came after the event and met the refill\./)).toBeVisible();
  await page.getByRole("button", { name: "Create the event" }).click();
  await expect(page.getByRole("heading", { name: "18:15 to 21:15, 6.8 kWh requested" })).toBeVisible();
  await expect(page.getByText(/the evening's shortage goes from 6\.8 kWh to 6\.0 kWh\. By the middle forecast there is nothing to relieve\. It can also make the evening worse,/)).toBeVisible();
  await api(page, "/event/notify", {});
  await api(page, "/event/dispatch", {});
  await page.goto("/dispatch");
  await expect(page.getByText("The request was 6.83 kWh, because it was planned for the high end of demand.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "The evening has run" })).toBeVisible();
  await expect(page.getByText(/The shortage fell from 10\.77 kWh to 9\.74 kWh/)).toBeVisible();
});

test("a quiet evening is described by its own forecast, not by a figure that sounds close", async ({ page }) => {
  await open(page, "/operator");
  const outlook = async (seed: number) => { await api(page, "/reset", { scenario: "n40", seed }); await page.goto("/operator"); };
  await outlook(987111); // the request would be 1.1 kWh, nearly all of it load above the transformer's rating
  await expect(page.locator("#outlook")).toContainText("If demand runs high: 0.06 kWh of power missing, and load above a transformer's rating, so a request for 1.1 kWh,");
  await outlook(987088); // the middle forecast is 0.16 kWh short, too little to plan for
  await expect(page.locator("#outlook")).toContainText("The middle forecast shows no shortage large enough to plan for.");
  await page.goto("/forecast");
  await expect(page.getByRole("heading", { name: "Demand is expected to pass supply only slightly" })).toBeVisible();
  await outlook(987006); // not even the high end asks for an event
  await expect(page.getByRole("heading", { name: "The forecast asks for no event", exact: true })).toBeVisible();
  await expect(page.locator("#outlook")).toContainText("In our runs, 7 of 23 evenings with such a forecast ran short all the same.");
  await outlook(987052); // enough power, too much load for the transformer
  await expect(page.getByRole("heading", { name: /^Transformer over its rating from/ })).toBeVisible();
  await expect(page.locator("#outlook")).toContainText("About 0.7 kWh of load stays above the transformer's rating. Power from elsewhere would pass through the same transformer");
  await expect(page.locator("#outlook")).not.toContainText("Arrange about");
  await outlook(987194); // both: the larger shortage must not hide the overload
  await expect(page.locator("#outlook")).toContainText("Arrange about 5.8 kWh from somewhere else");
  await expect(page.locator("#outlook")).toContainText("Also, about 4.8 kWh of load stays above the transformer's rating.");
  await api(page, "/reset", { scenario: "n400", seed: 500031 }); // four transformers, only the fourth over its rating
  await api(page, "/event", {});
  await page.goto("/operator/event");
  await expect(page.locator("#create")).toContainText("About 1.9 kWh of load stays above the rating of transformer 4.");
  await expect(page.locator("#create")).toContainText("5 of the 35 chosen homes are on it. 30 of the 35 chosen homes are on transformers that need no relief");
  await expect(page.locator("#create .v-facts")).toContainText("15%"); // not 100%
  await outlook(987052);
  await page.goto("/forecast");
  await expect(page.getByRole("heading", { name: /^Load is expected to pass the transformer's rating from/ })).toBeVisible();
  await expect(page.getByText(/load above a transformer's rating by 1\.4 kWh, but no power missing/)).toBeVisible();
  await api(page, "/reset", { scenario: "n400", seed: 500002 }); // the counts are for 40 homes
  await page.goto("/operator");
  await expect(page.locator("#outlook")).toContainText("forecast");
  await expect(page.locator("#outlook")).not.toContainText("In our runs");
});

test("Escape closes a home's panel and gives the keyboard its place back", async ({ page }) => {
  await open(page, "/fleet");
  const home = page.getByRole("group", { name: "Homes" }).getByRole("button", { name: "Home 35", exact: true });
  await home.click();
  await expect(page.getByRole("complementary", { name: "Home 35" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("complementary", { name: "Home 35" })).toHaveCount(0);
  await expect(home).toBeFocused();
});

test("the larger neighbourhoods open and keep the same steps", async ({ page }) => {
  await open(page, "/operator");
  await page.getByRole("combobox", { name: /^Neighbourhood/ }).selectOption("n400");
  await expect(page.getByRole("heading", { name: "400 homes on 4 transformers" })).toBeVisible();
  for (const p of ["/event", "/event/notify", "/event/dispatch"]) expect((await api(page, p, {})).status).toBeLessThan(300);
  await page.goto("/dispatch");
  await expect(page.getByRole("heading", { name: /moved off the grid by 32 homes/ })).toBeVisible();
  await expect(page.getByText(/11 kV line with 4 transformers/)).toBeVisible();
});

test("research shows failed claims beside those that held, and the earlier prototypes still open", async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto("/research");
  const claims = page.getByRole("group", { name: "Claims and results" });
  await expect(claims.getByText("Did not hold").first()).toBeVisible();
  await expect(claims.getByText("Held", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "A mistake we found and corrected" })).toBeVisible();
  await expect(page.getByRole("group", { name: "The same evenings with and without the grid check" })).toContainText("2,640 minutes");
  await expect(page.getByRole("heading", { name: "Earlier prototypes and what they found" })).toBeVisible();
  await expect(page.getByText(/First version failed its backup test in 7 of 40 seeds/)).toBeVisible();
  await page.getByRole("link", { name: "Reliability investigation workbench" }).click();
  await expect(page).toHaveURL(/\/research\/workbench$/);
  await expect(page.getByText("This is an earlier UrjaSetu prototype")).toBeVisible();
  expect(errors).toEqual([]);
});

test("the front page evening can be scrubbed by keyboard and says what it shows", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const time = page.getByRole("slider", { name: "Time of the evening" });
  await time.focus();
  await page.keyboard.press("Home");
  await expect(time).toHaveAttribute("aria-valuetext", /^16:00\. The grid carries the whole street\./);
  await expect(page.getByText("The grid carries the whole street.")).toBeVisible();
});
