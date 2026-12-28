import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import captured from "../test/workbench-fixture.json";
import { stubFetch } from "../test/fixtures";
import type { DayTrace, LocationDetail, Meta, QueueResponse } from "./api";
import { WorkbenchView } from "./WorkbenchView";

// Engine output captured from the inv-1.0 API on the SYNTHETIC fixture and trimmed (scripts/capture_workbench_fixture.py).
const META = captured.meta as unknown as Meta;
const QUEUE = captured.queue as unknown as QueueResponse;
const DETAIL = captured.detail as unknown as LocationDetail;
const DAY = captured.day as unknown as DayTrace;
const HELD = captured.held_detail as unknown as LocationDetail;
const FIRST = QUEUE.queue.items[0];
const ABSTAINED = QUEUE.queue.abstentions[0];

function routes(extra: Record<string, unknown> = {}) {
  return {
    "/days/": DAY,
    [`/locations/${ABSTAINED.location}`]: HELD,
    "/locations/": DETAIL,
    "/queue": QUEUE,
    "/meta": META,
    ...extra, // overrides replace a route's response (Object.keys keeps the first position, so matching order holds)
  };
}

function open(path = "/workbench") {
  window.history.pushState({}, "", path);
  return render(<WorkbenchView />);
}

beforeEach(() => vi.stubGlobal("fetch", stubFetch(routes())));
afterEach(() => vi.unstubAllGlobals());

describe("WorkbenchView", () => {
  it("states the evidence class and the real-data status before the queue", async () => {
    open();
    const banner = await screen.findByRole("note", { name: "Evidence status" });
    expect(banner.textContent).toContain("SYNTHETIC");
    expect(banner.textContent).toContain("NOT OBTAINED");
    expect(screen.getByText("SYNTHETIC DEMO DATA")).toBeTruthy();
    // the dataset is shown with its status, not offered as a choice that cannot be made
    expect(screen.queryByRole("combobox", { name: "Dataset" })).toBeNull();
    expect(screen.getByRole("list", { name: "Dataset" }).textContent).toContain("NOT OBTAINED");
  });

  it("lists the queue in its returned order, marks the crew budget and keeps abstentions unranked", async () => {
    open();
    const list = await screen.findByRole("list", { name: /Investigation queue/ });
    const rows = within(list).getAllByRole("button");
    expect(rows[0].textContent).toContain(FIRST.card.name);
    expect(rows[0].textContent).toContain("1");
    expect(screen.getByLabelText(/Crew budget: 3\. Items below the line are watched, not proposed\./)).toBeTruthy();
    const heldRow = screen.getAllByRole("button").find((b) => b.textContent?.includes(ABSTAINED.card.name));
    expect(heldRow).toBeTruthy();
    expect(within(heldRow as HTMLElement).getByLabelText("Not ranked")).toBeTruthy();
  });

  it("opens the first item with its reasons, caveats and no inferred asset mapping", async () => {
    open();
    expect(await screen.findByRole("heading", { level: 2, name: FIRST.card.name })).toBeTruthy();
    expect(screen.getByText(/Transformer \/ feeder:/).parentElement?.textContent).toContain("not available");
    for (const r of FIRST.reasons) expect(screen.getAllByText(r.code).length).toBeGreaterThan(0);
    expect(await screen.findByRole("img", { name: new RegExp(`Supply voltage on .* at ${FIRST.card.name}`) })).toBeTruthy();
    expect(screen.getByRole("list", { name: "Status of this item" }).textContent).toContain("Sent to a utilitynone");
  });

  it("shows an abstained item's reason and does not offer it as ranked", async () => {
    open(`/workbench?loc=${ABSTAINED.location}`);
    expect(await screen.findByRole("heading", { level: 2, name: ABSTAINED.card.name })).toBeTruthy();
    for (const a of ABSTAINED.abstentions) expect(screen.getAllByText(a.code).length).toBeGreaterThan(0);
  });

  it("refuses to save a review without a decision, then posts exactly what the operator chose", async () => {
    const posted: unknown[] = [];
    vi.stubGlobal("fetch", stubFetch(routes({
      "/reviews": (init?: RequestInit) => {
        posted.push(JSON.parse(String(init?.body)));
        return new Response(JSON.stringify({ ...posted[0] as object, reviewed_at: "2026-12-24T00:00:00Z" }), { status: 201 });
      },
    })));
    open();
    const form = await screen.findByRole("form", { name: "Operator review" });
    fireEvent.click(within(form).getByRole("button", { name: "Save review" }));
    expect(within(form).getByRole("status").textContent).toBe("Choose a decision first.");
    expect(posted).toEqual([]);
    fireEvent.click(within(form).getByRole("radio", { name: /Data issue/ }));
    fireEvent.change(within(form).getByRole("textbox"), { target: { value: "check the register" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save review" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toEqual({ location: FIRST.location, as_of: "2025-06-30", decision: "data_issue", note: "check the register" });
  });

  it("shows an API problem with a working retry instead of an empty page", async () => {
    let fail = true;
    vi.stubGlobal("fetch", stubFetch(routes({
      "/queue": () => fail
        ? new Response(JSON.stringify({ title: "Busy", detail: "try again", code: "busy" }), { status: 503, headers: { "Content-Type": "application/problem+json" } })
        : QUEUE,
    })));
    open();
    const retry = await screen.findByRole("button", { name: "Try again" });
    fail = false;
    fireEvent.click(retry);
    expect(await screen.findByRole("list", { name: /Investigation queue/ })).toBeTruthy();
  });

  it("moves between views with the arrow keys and keeps the view in the URL", async () => {
    open();
    const tabs = await screen.findByRole("tablist", { name: "Workbench views" });
    const queueTab = within(tabs).getByRole("tab", { name: "Investigation queue" });
    expect(queueTab.getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(tabs, { key: "ArrowRight" });
    await waitFor(() => expect(window.location.search).toContain("tab=coverage"));
    expect(within(tabs).getByRole("tab", { name: "Coverage and quality" }).getAttribute("aria-selected")).toBe("true");
  });
});
