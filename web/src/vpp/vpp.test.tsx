import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { navigate } from "../router";
import evenings from "../../../docs/vpp/results/demo_evenings.json";
import missed from "../../../docs/vpp/results/demo_evenings_missed.json";
import type { Accounts, AllEvenings, EveningRow, EventData, Grid, MapHome, Meta, Open, PhasePlan } from "./api";
import { Bars, ticks, TimeChart } from "./charts";
import { apart, billTotal, homeName, inr, inrPaise, kwh, needText, num, openText, pct, UNKNOWN } from "./format";
import { inWords, leftOut, phaseMinutes } from "./Evenings";
import { STEPS } from "./Guide";
import { HeldBackList, LevelTag, NotChecked, phaseTitle, whatChanged } from "./Phases";
import { About } from "./pages/About";
import { gaveText } from "./pages/Dispatch";
import { missingWhy, StaysOpen } from "./pages/EventPlan";
import { accountsHold } from "./pages/Settlement";
import { isVpp, ROUTES } from "./routes";
import { useView, useVpp, VppProvider } from "./store";
import { Evening, mapState } from "./Street";

afterEach(() => { vi.unstubAllGlobals(); sessionStorage.clear(); window.history.replaceState(null, "", "/"); });

describe("numbers on screen", () => {
  it("writes a missing value as unknown, never as zero", () => {
    for (const v of [null, undefined, NaN, Infinity]) { expect(num(v)).toBe(UNKNOWN); expect(kwh(v)).toBe(UNKNOWN); expect(pct(v)).toBe(UNKNOWN); }
    expect(inr(null)).toBe("awaiting input");
    expect(kwh(0)).toBe("0.0 kWh");
  });
  it("uses one minus sign, and none in front of a rounded zero", () => {
    expect(num(-1.25, 2)).toBe("−1.25");
    expect(num(-0.001, 1)).toBe("0.0");
    expect(inr(-73.1)).toBe("−₹73");
  });
  it("adds money lines to the paisa, as a bill does", () => {
    expect(inrPaise(-73.14045879365068)).toBe("−₹73.14");
    expect(inrPaise(-0.001)).toBe("₹0.00");
    expect(inrPaise(null)).toBe("awaiting input");
    // 0.004 three times is 0.012, but a reader who adds the three lines on screen gets zero
    expect(billTotal([0.004, 0.004, 0.004])).toBe(0);
    expect(billTotal([20.686027170961314, -30.40070297998756, -20, -43.425782984624426])).toBe(-73.14);
    expect(billTotal([1, null])).toBeNull();
  });
  it("names homes plainly", () => {
    expect(homeName("T01-H007", true)).toBe("Home 7");
    expect(homeName("T12-H007", false)).toBe("T12, home 7");
  });
});

describe("addresses", () => {
  it("knows its own pages and leaves the others alone", () => {
    for (const r of ROUTES) expect(isVpp(r)).toBe(true);
    expect(isVpp("/operator/")).toBe(true);
    for (const p of ["/workbench", "/research/workbench", "/app/overview", "/flex", "/nothing", "/constructor"]) expect(isVpp(p)).toBe(false);
  });
  it("has fifteen guide steps, each on a page that exists, with four actions", () => {
    expect(STEPS).toHaveLength(15);
    expect(new Set(STEPS.map((s) => s.title)).size).toBe(15);
    expect(STEPS.every((s) => isVpp(s.to))).toBe(true);
    expect(STEPS.filter((s) => s.todo).map((s) => s.todo!.path)).toEqual(["/event", "/event/notify", "/event/dispatch", "/event/settle"]);
  });
});

describe("charts", () => {
  const day = (f: (b: number) => number | null) => Array.from({ length: 96 }, (_, b) => f(b));
  const chart = <TimeChart title="Demand" from={64} to={68} series={[{ key: "a", label: "With", values: day((b) => (b === 65 ? null : b)), tone: "with" }, { key: "b", label: "Without", values: day((b) => b * 2), tone: "without", dash: true }]} />;
  it("round axis steps", () => { expect(ticks(0, 60)).toEqual([0, 20, 40, 60]); expect(ticks(0, 2.4)).toEqual([0, 1, 2]); });
  it("shows the same values in its table, with a gap written as unknown", () => {
    render(chart);
    fireEvent.click(screen.getByRole("button", { name: "Show table" }));
    const rows = screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell").map((c) => c.textContent));
    expect(rows).toEqual([["64.0", "128.0"], [UNKNOWN, "130.0"], ["66.0", "132.0"], ["67.0", "134.0"]]);
  });
  it("can be read with the arrow keys", () => {
    const { container } = render(chart);
    const svg = screen.getByRole("img");
    fireEvent.keyDown(svg, { key: "Home" });
    expect(container.querySelector(".v-tip")!.textContent).toContain("16:00");
    fireEvent.keyDown(svg, { key: "ArrowRight" });
    expect(container.querySelector(".v-tip")!.textContent).toMatch(/16:15.*unknown.*With.*130\.0 kW/);
    fireEvent.keyDown(svg, { key: "Escape" });
    expect(container.querySelector(".v-tip")).toBeNull();
  });
  it("bars say unknown for a missing amount and use the right word for one", () => {
    render(<Bars title="Homes" digits={0} unit={(v) => (v === 1 ? "home" : "homes")} rows={[{ label: "A", value: 1 }, { label: "B", value: 3 }, { label: "C", value: null }]} />);
    expect(screen.getByText("1 home")).toBeTruthy();
    expect(screen.getByText("3 homes")).toBeTruthy();
    expect(screen.getByText(UNKNOWN)).toBeTruthy();
  });
});

describe("the street", () => {
  const home = (x: Partial<MapHome>): MapHome => ({ id: "T01-H001", transformer: 1, kind: "eligible", plan: null, outcome: null, ...x });
  it("colours a home by what it may do, and a no beats a plan", () => {
    expect(mapState(home({ kind: "no_inverter" }))).toBe("outside");
    expect(mapState(home({}))).toBe("grid");
    expect(mapState(home({ plan: "selected" }))).toBe("chosen");
    expect(mapState(home({ plan: "selected" }), { "T01-H001": "declined" })).toBe("declined");
    expect(mapState(home({ plan: "selected" }), { "T01-H001": "no_answer" })).toBe("declined");
  });
  it("lights only the homes that are on their battery at that moment", () => {
    const flat = Array.from({ length: 96 }, () => 50);
    const metrics = { gap_kwh_without: 2, gap_kwh_with: 1, new_peak_created: false, transformers: [] } as never;
    const { container } = render(<Evening data={{ first_block: 64, times: [], without: flat, with: flat.map((v, b) => (b === 78 ? 49.8 : v)), supply: flat, delivered_kw: flat, rating_kw: 56, window_blocks: [76, 80], metrics, average: null, seed: 1, asked: 1, all_said_yes: true, chance_all_say_yes: 0.04, evenings: null,
      homes: [{ id: "a", kind: "eligible", reply: "accepted", on_battery: [77, 80], recharging: [80, 90] }, { id: "b", kind: "not_eligible", reply: null, on_battery: null, recharging: null }, { id: "c", kind: "no_inverter", reply: null, on_battery: null, recharging: null }] }} />);
    const count = (s: string) => container.querySelectorAll(`.v-street .house.${s}`).length;
    expect([count("battery"), count("grid"), count("outside")]).toEqual([1, 1, 1]);
    const slider = screen.getByRole("slider");
    fireEvent.change(slider, { target: { value: "76" } });
    expect(count("battery")).toBe(0);
    fireEvent.change(slider, { target: { value: "82" } });
    expect(count("refill")).toBe(1);
  });
});

describe("the phases", () => {
  const plan = (phase: string, peak: number, peak_high: number) => ({ phase, peak, peak_high, level: peak_high >= 100 ? "over" : "ok" }) as PhasePlan;
  const grid = (phases: PhasePlan[], x: Partial<Grid> = {}) => ({ phases_checked: true, phases, held_back: [], missing: [], ...x }) as unknown as Grid;
  const none = { over_without: 0, over_with: 0, new_over: 0, relieved: 0, worse_while_over: 0, better_while_over: 0, not_solved: 0 };
  it("names the phase that is expected over its rating before one that only might be", () => {
    expect(phaseTitle(grid([plan("A", 94, 99), plan("B", 97, 102), plan("C", 110, 116)]))).toBe("Phase C is forecast to pass its rating");
    expect(phaseTitle(grid([plan("A", 94, 99), plan("B", 97, 102)]))).toBe("Phase B could pass its rating if demand runs high");
    expect(phaseTitle(grid([plan("A", 101, 110), plan("B", 104, 112)]))).toBe("Phases A and B are forecast to pass their rating");
    expect(phaseTitle(grid([plan("A", 60, 70)]))).toBe("No phase is forecast to pass its rating");
    expect(phaseTitle(grid([], { phases_checked: false }))).toBe("The phases are not known here");
  });
  it("tells an old overload, a new one and a heavier one apart", () => {
    expect(whatChanged(none)).toBe("Not over its rating, with or without the event");
    expect(whatChanged({ ...none, over_without: 120, over_with: 120 })).toBe("Overloaded before, and no different with the event");
    expect(whatChanged({ ...none, over_without: 0, over_with: 15, new_over: 15 })).toBe("15 minutes of new overload");
    expect(whatChanged({ ...none, over_without: 60, over_with: 45, relieved: 15, worse_while_over: 30 })).toBe("Heavier for 30 minutes while already over; 15 minutes of overload removed");
  });
  it("never shows an overload, or a missing check, as good news", () => {
    const { container } = render(<><LevelTag level="over" /><LevelTag level="near" /><LevelTag level="ok" /><NotChecked missing={["Nobody knows the phases"]} /></>);
    expect(container.querySelector(".good")).toBeNull();
    expect(container.querySelector(".bad")!.textContent).toBe("Over its rating");
    expect(screen.getByText(/could be over without showing here/)).toBeTruthy();
  });
  it("lists each home held back with the place and the hour", () => {
    render(<HeldBackList single g={grid([], { held_back: [{ id: "T01-H007", transformer: 1, where: "phase", phase: "C", time: "20:15", before: 108.93, after: 110.71, energy_kwh: 0.21, reason: "" }] })} />);
    const cells = within(screen.getAllByRole("row")[1]!).getAllByRole("cell").map((c) => c.textContent);
    expect(cells).toEqual(["Phase C", "20:15", "108.9%", "110.7%", "0.21 kWh"]);
  });
});

describe("one action at a time", () => {
  const meta = { scenario: "n40", seed: 2026, demo_seed: 2026, scenarios: [], evenings: [] } as unknown as Meta;
  const calls: string[] = [];
  let hold: (() => void) | null = null;
  beforeEach(() => {
    calls.length = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      const post = init?.method === "POST";
      calls.push(`${post ? "POST" : "GET"} ${url.replace("/api/vpp", "")}`);
      if (post && url.endsWith("/slow")) await new Promise<void>((r) => { hold = r; });
      if (url.endsWith("/refused")) return new Response(JSON.stringify({ detail: "Send the notifications first.", code: "order" }), { status: 409 });
      return new Response(JSON.stringify({ data: url.endsWith("/meta") ? meta : url.endsWith("/event") ? { event: null, estop: false } : { n: calls.length } }), { status: 200 });
    }));
  });
  function Probe() {
    const { act: run, busy, failed, meta: m } = useVpp();
    const v = useView<{ n: number }>("/overview");
    return <><p>{m ? "ready" : "loading"} {busy ?? "idle"}</p><p role="alert">{failed}</p><output>{v.data?.n}</output><button type="button" onClick={() => void run("dispatch", "/slow")}>slow</button><button type="button" onClick={() => void run("dispatch", "/refused")}>refused</button></>;
  }
  it("ignores a second click while a step runs, then refreshes open views", async () => {
    render(<VppProvider><Probe /></VppProvider>);
    await screen.findByText("ready idle");
    await waitFor(() => expect(screen.getByRole("status").textContent).not.toBe(""));
    const before = screen.getByRole("status").textContent;
    const b = screen.getByRole("button", { name: "slow" });
    fireEvent.click(b); fireEvent.click(b); fireEvent.click(b);
    await screen.findByText("ready dispatch");
    expect(calls.filter((c) => c === "POST /slow")).toHaveLength(1);
    act(() => hold!());
    await screen.findByText("ready idle");
    await waitFor(() => expect(screen.getByRole("status").textContent).not.toBe(before));
  });
  it("shows the server's own explanation when a step is refused", async () => {
    render(<VppProvider><Probe /></VppProvider>);
    await screen.findByText("ready idle");
    fireEvent.click(screen.getByRole("button", { name: "refused" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toBe("Send the notifications first."));
  });
  it("keeps one session per tab across pages", async () => {
    render(<VppProvider><Probe /></VppProvider>);
    await screen.findByText("ready idle");
    const id = sessionStorage.getItem("urjasetu-vpp-session");
    act(() => navigate("/forecast"));
    expect(id).toMatch(/^web-[0-9a-f]{18}$/);
    expect(sessionStorage.getItem("urjasetu-vpp-session")).toBe(id);
  });
});

describe("what the reviews of 27 December 2026 found", () => {
  const accounts = (operator: number, households: number, combined: number, equal: boolean | null = true): Accounts => ({
    version: "x", status: "illustrative", rounding: "", boundary: "", other_prices: [], operator_without_bills: null, homes: [],
    lines: [{ key: "a", label: "A", kind: "outside", amounts: { operator, combined } }, { key: "b", label: "B", kind: "outside", amounts: { households } }],
    net: { operator, households, combined }, check: { operator_plus_households: null, combined, equal }, resources: { evening_kwh_off_the_grid: 0, refill_kwh: 0, extra_kwh: 0, wear_inr: 0 },
  });
  it("raises the alarm when the parties do not add up to the programme, not only when a column does not", () => {
    // The old page: every column added up, and 11.84 was missing between the parties.
    const old = accounts(-130.2, 45.22, -73.14);
    expect(accountsHold(old)).toBe(false);
    const good = accounts(-118.35, 45.22, -73.13);
    good.lines = [{ key: "a", label: "A", kind: "outside", amounts: { operator: -118.35, households: 45.22, combined: -73.13 } }];
    expect(accountsHold(good)).toBe(true);
    expect(accountsHold({ ...good, check: { ...good.check, equal: false } })).toBe(false);
    good.lines[0]!.amounts.combined = -73.14;
    expect(accountsHold(good)).toBe(false);
  });
  it("does not call a settlement wrong because one price is missing", () => {
    // Without a household tariff the bills are unknown, so both parties wait. The combined total does not need that price.
    const open = accounts(-118.35, 45.22, -73.13, null);
    open.lines = [
      { key: "a", label: "A", kind: "outside", amounts: { operator: -118.35, households: 45.22, combined: -73.13 } },
      { key: "bills", label: "Bills", kind: "transfer", amounts: { operator: null, households: null } },
    ];
    open.net = { operator: null, households: null, combined: -73.13 };
    expect(accountsHold(open)).toBe(true);
    // A total that ought to be unknown and shows a number is still wrong.
    expect(accountsHold({ ...open, net: { ...open.net, operator: -118.35 } })).toBe(false);
  });
  it("never calls load above a transformer's rating missing power", () => {
    expect(needText({ drivers: ["supply gap"], gap_kwh: 6.83, requested_kwh: 6.83 })).toBe("6.8 kWh of power missing");
    expect(needText({ drivers: ["supply gap", "transformer load"], gap_kwh: 0.06, requested_kwh: 1.1 })).toBe("0.06 kWh of power missing, and load above a transformer's rating, so a request for 1.1 kWh");
    expect(needText({ drivers: ["transformer load"], gap_kwh: 0, requested_kwh: 1.4 })).toBe("load above a transformer's rating by 1.4 kWh, but no power missing");
  });
  const at = (v: number) => ({ kwh: v, peak_kw: 1.2, peak_time: "19:00" });
  const open = (power: number, over = 0, more: Partial<Open> = {}): Open => ({ ...at(Math.max(power, over)), typed: false, overlap: power > 0 && over > 0, power: at(power), over_rating: { kwh: over, on: [1], of: 1 }, chosen: 3, chosen_on: 3, no_use: 0, ...more });
  const helps = "Power from elsewhere would pass through the same transformer. What helps there is less load behind it, or power made behind it.";
  it("does not send for power where the transformer is the limit", () => {
    expect(openText(open(2))).toBe("Arrange about 2.0 kWh from somewhere else, up to 1.2 kW around 19:00.");
    expect(openText(open(0, 0.7))).toBe(`About 0.7 kWh of load stays above the transformer's rating. ${helps}`);
    expect(openText(open(0.02, 0.02))).toBe("");
  });
  it("names an overload in full beside missing power, however large the missing power is", () => {
    expect(openText(open(1.26, 1.96))).toBe(`Arrange about 1.3 kWh from somewhere else, up to 1.2 kW around 19:00. Also, about 2.0 kWh of load stays above the transformer's rating. ${helps} The two overlap, so do not add them.`);
    expect(openText(open(5.79, 4.81))).toContain("Also, about 4.8 kWh of load stays above the transformer's rating.");
    expect(openText(open(5.79, 4.81, { overlap: false }))).not.toContain("overlap"); // different quarter hours
  });
  it("says which transformer it is, how many of the chosen homes are on it, and how many can do nothing", () => {
    const one = openText(open(0, 1.86, { over_rating: { kwh: 1.86, on: [4], of: 4 }, chosen: 35, chosen_on: 5, no_use: 30 }));
    expect(one).toMatch(/^About 1\.9 kWh of load stays above the rating of transformer 4\./);
    expect(one).toContain("5 of the 35 chosen homes are on it. 30 of the 35 chosen homes are on transformers that need no relief, and the forecast shows no power missing. By the forecast they are not needed.");
    const two = openText(open(20, 9.28, { over_rating: { kwh: 9.28, on: [13, 17], of: 20 }, chosen: 60, chosen_on: 1 }));
    expect(two).toMatch(/9\.3 kWh of load stays above the rating of 2 transformers\..* 1 of the 60 chosen homes is on them\. The two overlap/);
    expect(two).toContain("through the same transformers. What helps there is less load behind them, or power made behind them.");
    expect(two).not.toContain("need no relief");
    expect(openText(open(74.8, 3.61, { over_rating: { kwh: 3.61, on: [1], of: 4 }, chosen: 56, chosen_on: 0 }))).toContain("None of the 56 chosen homes are on it.");
  });
  it("keeps a target that the operator typed apart from what the forecast still lacks", () => {
    expect(openText(open(0, 0, { typed: true, ...at(2.4) }))).toBe("About 2.4 kWh of the target you set stays open, up to 1.2 kW around 19:00.");
    expect(openText(open(2.4, 0, { typed: true, ...at(0.1) }))).toBe("About 0.1 kWh of the target you set stays open, up to 1.2 kW around 19:00. By the forecast, arrange about 2.4 kWh from somewhere else, up to 1.2 kW around 19:00. Your target and the forecast are separate counts, so do not add them.");
    expect(openText(open(2.4, 0, { typed: true, ...at(0) }))).toMatch(/^By the forecast, arrange about 2\.4 kWh/);
  });
  const page = (o: Open, more: object = {}) => render(<StaysOpen e={{ still_short: o, open_after_answers: null, short_even_if_all_say_yes: at(0), summary: { selected: 3, held_back: 0, eligible: 3 }, grid: null, ...more } as unknown as EventData} />).container.textContent!;
  it("follows the homes' answers on the plan page", () => {
    expect(page(open(0, 1.1))).toMatch(/^What stays open\. About 1\.1 kWh of load stays above.*Why\. About 1\.1 kWh of the request stays open\. This allows for refusals and faults\.$/);
    const after = page(open(0, 1.1), { open_after_answers: open(0, 1.5) });
    expect(after).toMatch(/^What stays open after the answers\. About 1\.5 kWh of load/);
    expect(after).toContain("About 1.5 kWh of the request stays open. A yes from every chosen home would have covered it.");
    expect(after).not.toMatch(/1\.1 kWh|refusals and faults/);
    expect(page(open(0, 1.1), { state: "settled", open_after_answers: open(0, 1.5) })).toMatch(/^What the answers left open, before the event ran\./);
    const even = (v: number) => page(open(2), { open_after_answers: open(2.3), short_even_if_all_say_yes: at(v) });
    expect(even(1.8)).toContain("1.8 kWh of it would have stayed open even if every chosen home had said yes: too few homes pass the checks.");
    expect(even(2.3)).toContain("No answer could have closed it: too few homes pass the checks.");
  });
  it("does not call energy given elsewhere cover for a transformer", () => {
    const e = (of: number, drivers: string[]) => ({ summary: { requested_kwh: 2.17 }, need: { drivers }, still_short: open(0, 1.86, { over_rating: { kwh: 1.86, on: [1], of } }) }) as unknown as EventData;
    expect(gaveText(4.1, e(4, ["transformer load"]))).toMatch(/^The homes gave 4\.10 kWh, which equals 189% of the energy requested\. It does not mean/);
    expect(gaveText(1.085, e(1, ["transformer load"]))).toBe("The homes gave 50% of the energy requested.");
    expect(gaveText(1.085, e(4, ["supply gap"]))).toBe("The homes gave 50% of the energy requested.");
  });
  it("gives the same advice on the plan page as in the console, and none when nothing stays open", () => {
    for (const o of [open(2), open(5.79, 4.81), open(2.4, 0.9, { typed: true, ...at(0.1) })]) expect(page(o)).toContain(openText(o));
    expect(page(open(0.01))).toBe("");
  });
  it("shows two different shares apart", () => {
    expect(apart(0.42, 0.5)).toEqual(["42%", "50%"]);
    expect(apart(0.7061, 0.7093)).toEqual(["70.6%", "70.9%"]);
    expect(apart(0.5, 0.5)).toEqual(["50%", "50%"]);
  });
  const why = (kwh: number, costs: number, eligible: number) => missingWhy({ short_even_if_all_say_yes: { kwh, peak_kw: 1, peak_time: "19:00" }, summary: { selected: 3, held_back: 2, eligible }, grid: { costs_kwh: costs } } as unknown as EventData);
  it("blames the grid check only for its own part of what is missing", () => {
    expect(why(1.82, 0.48, 5)).toBe("1.3 kWh because too few homes pass the checks, and 0.5 kWh because the grid check held back 2 homes");
    expect(why(1.82, 0, 5)).toBe("too few homes pass the checks");
    expect(why(1.06, 0.42, 5)).toMatch(/^0\.64 kWh because .* and 0\.42 kWh because/); // 0.6 and 0.4 would not make 1.1
    expect(why(0.48, 0.48, 5)).toBe("the grid check held back 2 homes");
    expect(why(1.0, 0, 7)).toBe("the homes that pass cannot give more in those quarter hours");
  });
  const rows = evenings.chosen as unknown as Record<string, { row: EveningRow }>;
  it("adds new and heavier overload, and names relief", () => {
    expect(phaseMinutes(rows.adverse!.row, {})).toBe("255 to 255, with 30 new or heavier");
    expect(phaseMinutes(rows.favourable!.row, { A: 30 })).toBe("180 to 180, with 30 fewer on phase A");
    expect(phaseMinutes(rows.typical!.row, {})).toBe("120 to 120");
  });
  it("puts each evening in words that follow from its figures", () => {
    const say = (k: string) => inWords(rows[k]!.row, evenings.median);
    expect([say("typical"), say("favourable"), say("adverse")]).toEqual(["Helped a little", "Helped more than most", "The shortage grew a little"]);
  });
  it("says how many short evenings the forecast missed, with the published figures", () => {
    const text = leftOut(missed.summary as AllEvenings);
    expect(text).toContain("On the other 107 evenings the forecast asked for nothing, and 72 of them ran short all the same, by 126 kWh together.");
    expect(text).toContain("the middle result is no change at all, and the events cut 8% of all the shortage");
  });
  it("keeps the figures written into the guide and the limits equal to the published ones", () => {
    type R = { event: boolean; phase_new_over_minutes?: number; delivered_kwh?: number };
    const sum = (x: unknown, f: (r: R) => number) => (x as R[]).filter((r) => r.event).reduce((s, r) => s + f(r), 0);
    const over = (x: unknown) => sum(x, (r) => r.phase_new_over_minutes ?? 0), given = (x: unknown) => sum(x, (r) => r.delivered_kwh ?? 0);
    const text = String(STEPS.find((s) => s.at === "phases")!.text);
    expect(text).toContain(`Over ${evenings.population} simulated evenings that cut new overload from ${over(evenings.rows_without_grid_check)} to ${over(evenings.rows)} minutes`);
    expect(given(evenings.rows) / given(evenings.rows_without_grid_check)).toBeCloseTo(2 / 3, 1);
    const s = missed.summary, calm = missed.rows.filter((r) => !r.event && r.shortage_kwh <= missed.short_means_more_than_kwh && r.event_if_planned_for_high_demand).length;
    render(<About />);
    expect(screen.getByText(new RegExp(`asked for nothing on ${s.without_event.evenings}, and ${s.without_event.short} of those ran short`)).textContent).toContain(`on ${s.missed_but_planned_for_high_demand} of the ${s.without_event.short}, and also on ${calm} evenings`);
  });
});
