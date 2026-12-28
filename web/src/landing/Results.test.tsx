import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BENCHMARK, stubFetch } from "../test/fixtures";
import { Results } from "./Results";

describe("honest results", () => {
  it("computes its callouts from the benchmark, including the negative economics", async () => {
    vi.stubGlobal("fetch", stubFetch({ "/api/lab/benchmark": BENCHMARK }));
    render(<Results />);
    // 2 presets besides the no-eligible control, both with negative resource value
    expect(await screen.findByText("presets have a negative resource value.", { exact: false })).toBeTruthy();
    expect(document.querySelector(".callout.neg .big")?.textContent).toBe("2/2");
    expect(screen.getByRole("img", { name: "4 of 10 seeds net benefit, 5 no material change, 1 net harm" })).toBeTruthy();
    expect(screen.getAllByText(/Simulated · synthetic feeder · not field results/).length).toBeGreaterThan(0);
    vi.unstubAllGlobals();
  });

});
