import { describe, expect, it } from "vitest";
import { clock, inr, n, pct, signed } from "./format";

describe("format", () => {
  it("turns 15-minute blocks into clock times", () => {
    expect(clock(0)).toBe("00:00");
    expect(clock(77)).toBe("19:15");
    expect(clock(96 + 4)).toBe("01:00"); // wraps past midnight
  });
  it("never prints NaN or undefined", () => {
    expect(n(Number.NaN)).toBe("n/a");
    expect(n(null)).toBe("n/a");
    expect(n(undefined)).toBe("n/a");
  });
  it("uses Indian digit grouping and a true minus sign", () => {
    expect(inr(-1234567)).toBe("−₹12,34,567");
    expect(signed(-2.5, 1)).toBe("−2.5");
    expect(signed(0, 1)).toBe("±0.0");
    expect(pct(0.715)).toBe("72%");
  });
});
