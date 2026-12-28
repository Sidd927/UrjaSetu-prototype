import { afterEach, describe, expect, it, vi } from "vitest";
import { api, describeProblem, LAB } from "./api";

afterEach(() => { vi.unstubAllGlobals(); });

describe("lab API client", () => {
  it("calls the lab under /api/lab", async () => {
    const seen: string[] = [];
    vi.stubGlobal("fetch", async (u: string) => { seen.push(u); return new Response("[]", { status: 200 }); });
    await api.presets();
    await api.decisions("run_a", 3);
    expect(LAB).toBe("/api/lab");
    expect(seen).toEqual(["/api/lab/presets", "/api/lab/runs/run_a/decisions?day=3"]);
  });

  it("turns a dead server into a clear, actionable problem", async () => {
    vi.stubGlobal("fetch", async () => { throw new TypeError("Failed to fetch"); });
    await expect(api.presets()).rejects.toMatchObject({ code: "network", title: "Cannot reach the local API" });
  });

  it("keeps the server's problem+json title and field errors", async () => {
    const body = { title: "Invalid scenario configuration", code: "invalid_config", detail: [{ path: "safety.min_soc_floor", message: "too low" }] };
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify(body), { status: 422 }));
    const err = await api.run("normal", {}).catch((e) => e);
    expect(err.status).toBe(422);
    expect(describeProblem(err)).toBe("Invalid scenario configuration. safety.min_soc_floor: too low");
  });

  it("reports a cancelled run as aborted, not as a failure", async () => {
    vi.stubGlobal("fetch", async () => { throw new DOMException("aborted", "AbortError"); });
    await expect(api.run("normal")).rejects.toMatchObject({ code: "aborted" });
  });
});
