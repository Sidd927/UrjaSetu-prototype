import { describe, expect, it } from "vitest";
import { ALL, baseValues, buildOverrides, same } from "./labModel";

const CFG = {
  grid: { renewable_mean: 0.55 },
  fleet: { participation_rate: 0.6, battery_energy_scale: 1, mechanism_mix: { EP1: 0.45, EP2: 0.35, EP3: 0.1, EP4: 0.1 } },
  devices: { ep1_compliance: 0.45, comm_availability: 0.95 },
  dispatch: { ep4_charge_defer_to_solar: false, risk_quantile: "p50", trigger_loading: 1.15, fairness_mode: "rotation" },
  forecast: { temp_forecast_error_sd_c: 1.5 },
  safety: { min_soc_floor: 0.3, backup_floor_hours: 2, max_event_hours: 2 },
  faults: { charger_current_multiplier: 1 },
  economics: { voll_inr_per_kwh: 60, capex_inr: { EP1: 0, EP2: 1000, EP3: 2500, EP4: 500 } },
};
const changedFrom = (vals: Record<string, unknown>) => Object.keys(baseValues(CFG)).filter((k) => !same(vals[k] as never, baseValues(CFG)[k]));

describe("scenario lab overrides", () => {
  it("reads every control's base value from the preset", () => {
    const base = baseValues(CFG);
    for (const c of ALL) expect(base[c.key]).not.toBeUndefined();
    expect(base.oem).toBe(0.1);
    expect(base.capex).toBe(1);
  });

  it("sends nothing and keeps the preset's name when nothing changed", () => {
    expect(buildOverrides(CFG, baseValues(CFG), [])).toEqual({});
  });

  it("sends only the changed values, as a named lab run", () => {
    const vals = { ...baseValues(CFG), part: 0.9, risk: "p90" };
    const o = buildOverrides(CFG, vals, changedFrom(vals));
    expect(o).toEqual({ fleet: { participation_rate: 0.9 }, dispatch: { risk_quantile: "p90" }, name: "lab" });
  });

  it("rescales the other mechanisms so the mix still sums to one", () => {
    const vals = { ...baseValues(CFG), oem: 0.6 };
    const mix = buildOverrides(CFG, vals, ["oem"]).fleet.mechanism_mix;
    expect(mix.EP4).toBe(0.6);
    expect(Object.values(mix as Record<string, number>).reduce((a, b) => a + b, 0)).toBeCloseTo(1, 9);
    expect(mix.EP1 / mix.EP2).toBeCloseTo(0.45 / 0.35, 9); // proportions kept
  });

  it("scales every capex line by the programme cost multiplier", () => {
    const o = buildOverrides(CFG, { ...baseValues(CFG), capex: 2 }, ["capex"]);
    expect(o.economics.capex_inr).toEqual({ EP1: 0, EP2: 2000, EP3: 5000, EP4: 1000 });
  });

  it("treats float noise as unchanged", () => {
    expect(same(0.1 + 0.2, 0.3)).toBe(true);
    expect(same("p50", "p50")).toBe(true);
    expect(same(true, false)).toBe(false);
  });
});
