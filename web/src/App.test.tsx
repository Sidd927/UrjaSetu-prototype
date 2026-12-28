import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { App, RunStatus } from "./App";

describe("simulator shell", () => {
  it("shows a useful error and a retry when the API is down", async () => {
    window.history.replaceState(null, "", "/app/overview");
    vi.stubGlobal("fetch", async () => { throw new TypeError("Failed to fetch"); });
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toContain("Could not load a run.");
    expect((screen.getByRole("alert")).textContent).toContain("Cannot reach the local API");
    expect(screen.getByRole("button", { name: "Retry the default scenario" })).toBeTruthy();
    vi.unstubAllGlobals();
  });

  it("reports each run state in words", () => {
    const { rerender } = render(<RunStatus run={{ state: "running", label: "weak transformers", started: Date.now() }} onCancel={() => {}} />);
    expect((screen.getByRole("status")).textContent).toContain("Simulating weak transformers");
    expect(screen.getByRole("button", { name: "Cancel" })).toBeTruthy();
    rerender(<RunStatus run={{ state: "done", seconds: 2.4, cached: false }} onCancel={() => {}} />);
    expect((screen.getByRole("status")).textContent).toContain("Completed in 2.4 s");
    rerender(<RunStatus run={{ state: "error", message: "x", label: "lab" }} onCancel={() => {}} />);
    expect((screen.getByRole("status")).textContent).toContain("Run failed: lab");
  });
});
