import { describe, expect, it } from "vitest";
import { buildTour, hourSentence, lampCounts, peakLoadHour, reasonCounts, reasonInfo, sourceTag, zoneName, zonesWithoutSupply, fmtRs, reliabilityRows, feederTwinRows, backupRows } from "./derive.js";

// Exact strings produced by dispatch_engine.py and the timeline endpoint.
const REASONS = {
  "selected: fairness_rank=0, offered=0.700kWh, used=0.250kWh": ["supplying", "Called"],
  ready: ["ready", "Ready"],
  "excluded: target_shift_already_met (fairness_rank=9)": ["ready", "Not needed"],
  "excluded: grid_outage_active (backup-first priority)": ["outage", "No supply"],
  "excluded: high_outage_risk (0.42 > 0.30, backup-first)": ["held", "Outage risk"],
  "excluded: opted_out": ["held", "Opted out"],
  "excluded: stale_telemetry (40min > 30min)": ["held", "Old reading"],
  "excluded: low_confidence (0.40 < 0.60)": ["held", "Unsure reading"],
  "excluded: daily_event_cap_reached (1/1)": ["held", "Used today"],
  "excluded: insufficient_reserve_margin (offer=0.010kWh)": ["held", "Low battery"],
  "excluded: outage_risk_unknown (risk model returned no value; fail closed)": ["held", "Outage risk"],
  "excluded: invalid_target (nan)": ["held", "Held back"],
  "vetoed: reserve_floor,daily_cap (reserve_floor: lower-confidence SOC 0.510 - 0.100 drained < reserve 0.50)": ["held", "Blocked by safety gate"],
  "excluded: declined_by_phone": ["held", "Said no"],
  "excluded: no_answer (called, but no key pressed, so not counted)": ["held", "No answer"],
};

const home = (id, zone, reason, selected = false) => ({ id, zone, reason, selected, soc: 0.9, outage_risk: 0.1, kwh: selected ? 0.25 : 0 });

function hourAt(step, timestamp, overrides = {}) {
  return { step, timestamp, stress: false, drivers: [], target_kwh: 0, delivered_kwh: 0, actual_kw: 5, homes: [home("hh_000", "zone_0", "ready")], ...overrides };
}

describe("reasonInfo", () => {
  it.each(Object.entries(REASONS))("maps %s", (reason, [lamp, group]) => {
    expect(reasonInfo(reason)).toMatchObject({ lamp, group });
  });

  it("states risk as a percentage", () => {
    expect(reasonInfo("excluded: high_outage_risk (0.42 > 0.30, backup-first)").why).toContain("42%");
  });

  it("does not hide an unknown reason", () => {
    expect(reasonInfo("excluded: something_new (x)").why).toContain("something_new");
  });
});

describe("hour summaries", () => {
  const hour = hourAt(0, "2019-06-28T21:00:00", {
    target_kwh: 1.5,
    delivered_kwh: 0.5,
    drivers: ["grid_stress"],
    homes: [
      home("hh_000", "zone_0", "selected: fairness_rank=0, offered=0.700kWh, used=0.500kWh", true),
      home("hh_001", "zone_1", "excluded: grid_outage_active (backup-first priority)"),
      home("hh_002", "zone_1", "excluded: opted_out"),
      home("hh_003", "zone_2", "ready"),
    ],
  });

  it("counts lamps, reasons and zones without supply", () => {
    expect(lampCounts(hour)).toEqual({ supplying: 1, ready: 1, outage: 1, held: 1 });
    expect(reasonCounts(hour.homes)).toHaveLength(2);
    expect([...zonesWithoutSupply(hour)]).toEqual(["zone_1"]);
  });

  it("reports a shortfall instead of hiding it", () => {
    expect(hourSentence(hour)).toContain("falls short of the 1.50 kWh");
  });

  it("says when nothing is called", () => {
    expect(hourSentence(hourAt(0, "2019-06-28T03:00:00"))).toContain("no homes are called");
  });
});

describe("labels", () => {
  it("tags sources from the API label", () => {
    expect(sourceTag("REAL ESMI outages")).toBe("real");
    expect(sourceTag("SYNTHETIC load")).toBe("synthetic");
    expect(sourceTag("SIMULATED households")).toBe("simulated");
    expect(sourceTag("none: feeder peaks only")).toBe("missing");
  });

  it("reads zone names naturally", () => {
    expect(zoneName("Baner- Pune")).toBe("Baner, Pune");
  });

  it("finds the peak hour of day", () => {
    const hours = [hourAt(0, "2019-06-28T08:00:00", { actual_kw: 9 }), hourAt(1, "2019-06-28T20:00:00", { actual_kw: 7 }), hourAt(2, "2019-06-29T08:00:00", { actual_kw: null })];
    expect(peakLoadHour(hours)).toEqual({ hour: 8, kw: 9 });
  });
});

describe("buildTour", () => {
  const base = { forecast_metrics: { mae_model_kw: 1, mae_baseline_kw: 2 }, sources: { load: "SYNTHETIC x", fleet: "SIMULATED y" } };

  it("skips the grid stop and the outage stop when the run has neither", () => {
    const hours = [hourAt(0, "2019-06-28T08:00:00", { target_kwh: 1, delivered_kwh: 1, drivers: ["feeder_peak"] })];
    const titles = buildTour({ ...base, hours }).map((s) => s.title);
    expect(titles).not.toContain("Homes and the grid peak at different times");
    expect(titles).not.toContain("Backup comes first");
    expect(titles).toHaveLength(3);
  });

  it("includes both when the data supports them", () => {
    const hours = [
      hourAt(0, "2019-06-28T08:00:00", { actual_kw: 11 }),
      hourAt(1, "2019-06-28T21:00:00", { stress: true, target_kwh: 1, delivered_kwh: 1, drivers: ["grid_stress"], homes: [home("hh_000", "zone_0", "excluded: grid_outage_active (backup-first priority)")] }),
    ];
    const tour = buildTour({ ...base, hours });
    expect(tour.map((s) => s.title)).toContain("Backup comes first");
    expect(tour[0].body).toContain("08:00");
    expect(tour[0].body).toContain("21:00");
  });
});

describe("settlement copy", () => {
  it("formats rupees with their sign", () => {
    expect(fmtRs(-470.4)).toBe("-Rs 470");
    expect(fmtRs(2.314)).toBe("Rs 2.31");
  });

  it("says when real load fell short of the plan", () => {
    const homes = [{ selected: true, reason: "selected: fairness_rank=0" }];
    const text = hourSentence({ target_kwh: 1, delivered_kwh: 1, possible_kwh: 0.6, drivers: ["grid_stress"], homes });
    expect(text).toContain("covers 0.60 kWh");
    expect(text).toContain("1.00 kWh was planned");
  });

  it("explains a home that uses too little to call", () => {
    expect(reasonInfo("excluded: low_household_load (usual 0.020kWh this hour)").group).toBe("Low usage");
  });
});

describe("reliability rows", () => {
  const metric = (mean) => ({ mean });
  const scenario = (served, hours) => ({
    backup_served_share_base: metric(0.9),
    backup_served_share: metric(served),
    worst_home_extra_hours_per_year: metric(5),
    feeder_hours_over_before: metric(100),
    feeder_hours_over_after: metric(hours),
    feeder_kwh_over_before: metric(200),
    feeder_kwh_over_after: metric(190),
    stress_relief_kwh: metric(10),
    stress_load_kwh: metric(1000),
  });

  it("leads with the baseline and takes every figure from the study", () => {
    const rows = reliabilityRows({ scenarios: { urjasetu: scenario(0.89, 110), urjasetu_quiet_recharge: scenario(0.88, 90) } });
    expect(rows.map((r) => r.key)).toEqual(["no_coordination", "urjasetu", "urjasetu_quiet_recharge"]);
    expect(rows[0].served).toBe(0.9);
    expect(rows[0].worstHours).toBeNull();
    expect(rows[2].hoursOver).toBe(90);
    expect(rows[1].relief).toBeCloseTo(0.01);
  });
});

describe("feeder twin rows", () => {
  const value = (mean) => ({ mean, low: mean, high: mean });
  const scenario = (peak, lowHours, losses, lowChange, lossChange) => ({
    peak_loading_percent: value(peak),
    hours_over_rating: value(0),
    lowest_voltage_v: value(230),
    low_voltage_home_hours: value(lowHours),
    losses_kwh: value(losses),
    low_voltage_home_hours_change: value(lowChange),
    losses_change_kwh: value(lossChange),
    stress_low_voltage_home_hours: value(lowHours / 2),
    stress_losses_change_kwh: value(lossChange / 2),
    hours_not_converged: value(0),
  });

  it("leads with the baseline and carries paired changes", () => {
    const rows = feederTwinRows({ scenarios: { urjasetu: scenario(95, 8, 110, -2, 10), no_coordination: scenario(90, 10, 100, 0, 0) } });
    expect(rows.map((row) => row.key)).toEqual(["no_coordination", "urjasetu"]);
    expect(rows[1]).toMatchObject({ peakLoading: 95, lowVoltageHomeHours: 8, lowVoltageChange: -2, lossesChange: 10 });
  });

  it("leaves out scenarios the run did not include", () => {
    expect(feederTwinRows({ scenarios: { no_coordination: scenario(90, 0, 100, 0, 0) } })).toHaveLength(1);
  });
});

describe("backup rows", () => {
  const value = (mean) => ({ mean, low: mean - 1, high: mean + 1 });
  const scenario = (critical, full, gain) => ({
    critical_served_share_base: value(0.9),
    critical_served_share: value(critical),
    evening_critical_served_share_base: value(0.85),
    evening_critical_served_share: value(critical - 0.01),
    backup_served_share_base: value(0.9),
    backup_served_share: value(full),
    critical_hours_gained_per_home_year: value(gain),
  });

  it("is empty for a study from before backup-first", () => {
    expect(backupRows({ scenarios: { urjasetu: {} } })).toEqual([]);
  });

  it("leads with the baseline and states what each case needs", () => {
    const rows = backupRows({ scenarios: { backup_first: scenario(0.97, 0.8, 13), extra_battery: scenario(0.97, 0.97, 12) } });
    expect(rows.map((r) => r.key)).toEqual(["no_coordination", "backup_first", "extra_battery"]);
    expect(rows[0]).toMatchObject({ critical: 0.9, full: 0.9, gain: null, hardware: "None" });
    expect(rows[1]).toMatchObject({ critical: 0.97, full: 0.8, gain: 13, gainLow: 12, gainHigh: 14, hardware: "Switch in each home" });
    expect(rows[2].hardware).toBe("More battery");
  });
});

describe("tour stops for the feeder twin", () => {
  const value = (mean) => ({ mean, low: mean, high: mean });
  const row = (peak, change) => ({
    peak_loading_percent: value(peak), hours_over_rating: value(0), lowest_voltage_v: value(230), low_voltage_home_hours: value(0),
    losses_kwh: value(100), losses_change_kwh: value(change), low_voltage_home_hours_change: value(0),
    stress_low_voltage_home_hours: value(0), stress_losses_change_kwh: value(0), hours_not_converged: value(0),
  });
  const base = { forecast_metrics: { mae_model_kw: 1, mae_baseline_kw: 2 }, sources: { load: "REAL x", fleet: "SIMULATED y" } };
  const hours = [hourAt(0, "2019-06-28T08:00:00", { target_kwh: 1, delivered_kwh: 1, drivers: ["feeder_peak"] })];

  it("adds a stop only when the twin has run, with figures from the run", () => {
    expect(buildTour({ ...base, hours }).map((s) => s.title)).not.toContain("What the wires see");
    const twin = { groups: { pune: { designs: { typical: { design: { transformer_kva: 25 }, scenarios: { no_coordination: row(131, 0), urjasetu_default: row(132, 14) } } } } } };
    const stop = buildTour({ ...base, hours, feeder_twin: twin }).find((s) => s.title === "What the wires see");
    expect(stop.spotlight).toBe("feeder-twin");
    expect(stop.body).toContain("131%");
    expect(stop.body).toContain("132%");
    expect(stop.body).toContain("14 kWh");
  });
});

describe("phone preview", () => {
  it("shows the chosen home, else the first home called this hour, else nothing", async () => {
    const { previewHome } = await import("../components/PhonePreview.jsx");
    const hour = { homes: [home("hh_000", "zone_0", "ready"), home("hh_004", "zone_0", "selected: x", true)] };
    expect(previewHome(hour, "hh_009")).toBe("hh_009");
    expect(previewHome(hour, null)).toBe("hh_004");
    expect(previewHome({ homes: [home("hh_000", "zone_0", "ready")] }, null)).toBeNull();
  });

  it("says whose reply it is, and never passes off a simulated one as real", async () => {
    const { replyNote } = await import("../components/PhonePreview.jsx");
    expect(replyNote(null)).toBe("No reply yet. The keys below simulate a keypress.");
    expect(replyNote({ choice: "no_answer", source: "assumed" }, 0.45)).toContain("not counted and gets no credit");
    expect(replyNote({ choice: "no_answer", source: "assumed" }, 0.45)).toContain("45% of called homes press 1");
    expect(replyNote({ choice: "join", source: "assumed" })).toContain("assumes this home presses 1");
    expect(replyNote({ choice: "skip", source: "simulated" })).toBe("Simulated reply: skips. Dispatch was rerun without this home.");
    expect(replyNote({ choice: "join", source: "real" })).toBe("Real reply from a live call: joins.");
  });
});
