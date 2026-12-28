import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { LivePreview } from "./LivePreview";

describe("live preview without an engine", () => {
  it("says the engine is unreachable, substitutes no numbers, and offers a retry", async () => {
    vi.stubGlobal("fetch", async () => { throw new TypeError("Failed to fetch"); });
    render(<LivePreview />);
    expect((await screen.findByRole("alert")).textContent).toContain("The local engine is not reachable");
    expect((screen.getByRole("alert")).textContent).toContain("No result is substituted");
    expect(screen.getByRole("button", { name: "Retry" })).toBeTruthy();
    expect(screen.queryByText(/household-hours/)).toBeNull();
    vi.unstubAllGlobals();
  });
});
