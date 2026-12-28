import { describe, expect, it } from "vitest";
import { makeBundle } from "../test/fixtures";
import { eventDays, pickEvening } from "./data";

describe("live preview evening selection", () => {
  it("lists only evenings with an event", () => {
    expect(eventDays(makeBundle())).toEqual([0, 1]);
  });

  it("shows the evening where outage time was avoided first, and says why", () => {
    const p = pickEvening(makeBundle());
    expect(p).toEqual({ day: 1, dt: 0, reason: "the evening with the most outage time avoided" });
  });

  it("falls back to the largest peak reduction when no outage differs", () => {
    const b = makeBundle();
    b.timeseries.baseline_cause = b.timeseries.urjasetu_cause;
    expect(pickEvening(b).reason).toBe("the evening with the largest peak reduction");
  });
});
