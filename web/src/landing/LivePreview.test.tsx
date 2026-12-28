import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BENCHMARK, makeBundle, stubFetch } from "../test/fixtures";
import { LivePreview } from "./LivePreview";

describe("live preview on the engine", () => {
  it("shows the engine's verdict, the seed context and a link to the same run", async () => {
    const posts: string[] = [];
    vi.stubGlobal("fetch", stubFetch({
      "/api/lab/runs/run_0123456789abcdef": makeBundle(),
      "/api/lab/runs": (init?: RequestInit) => { posts.push(String(init?.body)); return { run_id: "run_0123456789abcdef", cached: true, summary: makeBundle().summary }; },
      "/api/lab/benchmark": BENCHMARK,
    }));
    render(<LivePreview />);
    expect(await screen.findByText("20 critical-load household-hours of interruption avoided")).toBeTruthy();
    // The spread across seeds leads, since one seed is one draw.
    expect(await screen.findByText("+40 critical-load household-hours of interruption avoided on average across 10 seeds")).toBeTruthy();
    expect(screen.getByText(/This run, one draw/)).toBeTruthy();
    expect(document.querySelectorAll(".lp-verdict-line")).toHaveLength(1); // the run's own line, which e2e compares
    const context = (await screen.findByText((_, el) => !!el?.classList.contains("lp-context") && !!el.textContent?.includes("One seed"))).textContent ?? "";
    expect(context).toContain("One seed is one draw.");
    expect(context).toContain("4 benefit, 5 no material change, 1 harm");
    const open = screen.getByRole("link", { name: /Open this run in the simulator/ });
    expect(open.getAttribute("href")).toBe("/app/overview?run=run_0123456789abcdef");
    expect(JSON.parse(posts[0])).toMatchObject({ preset: "normal" }); // the default feeder, not the flattering preset
    vi.unstubAllGlobals();
  });
});
