import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { stubFetch } from "../test/fixtures";
import { Results } from "./Results";

describe("honest results without a benchmark", () => {
  it("states plainly when the benchmark cannot be loaded", async () => {
    vi.stubGlobal("fetch", stubFetch({ "/api/lab/benchmark": new Response("{}", { status: 404 }) }));
    render(<Results />);
    expect((await screen.findByRole("alert")).textContent).toContain("could not be loaded");
    vi.unstubAllGlobals();
  });
});
