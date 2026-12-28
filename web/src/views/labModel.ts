// Scenario-lab model: the controls, their base values from a preset, and the exact overrides sent to the engine.
// Pure functions, unit-tested in labModel.test.ts.
import { n } from "../format";

/* eslint-disable @typescript-eslint/no-explicit-any */
export type Val = number | string | boolean;
export type Ctl = {
  key: string; label: string; path?: string[]; kind: "range" | "select" | "toggle";
  min?: number; max?: number; step?: number; fmt?: (v: number) => string; hint: string; options?: [string, string][]; hypo?: boolean;
};
const PCT = (v: number) => `${n(v * 100, 0)}%`;
export const GROUPS: { g: string; d: string; ctls: Ctl[] }[] = [
  { g: "Grid conditions", d: "How stressed the feeder is before anyone helps.", ctls: [
    { key: "ren", label: "Evening renewable availability", path: ["grid", "renewable_mean"], kind: "range", min: 0.2, max: 0.9, step: 0.05, fmt: (v) => n(v, 2), hint: "Lower means more supply-shortfall evenings" },
  ] },
  { g: "Household participation", d: "Who signs up, and who acts when asked.", ctls: [
    { key: "part", label: "Inverter owners who consent", path: ["fleet", "participation_rate"], kind: "range", min: 0, max: 1, step: 0.05, fmt: PCT, hint: "Share of inverter owners enrolled (assumption)" },
    { key: "comp", label: "Behavioural compliance", path: ["devices", "ep1_compliance"], kind: "range", min: 0, max: 1, step: 0.05, fmt: PCT, hint: "Chance an SMS/IVR request is acted on" },
    { key: "comm", label: "Device and phone reachability", path: ["devices", "comm_availability"], kind: "range", min: 0.5, max: 1, step: 0.01, fmt: PCT, hint: "Daily chance a home can be reached" },
  ] },
  { g: "Battery and device availability", d: "How much energy exists, and how it can be controlled.", ctls: [
    { key: "batt", label: "Battery energy available", path: ["fleet", "battery_energy_scale"], kind: "range", min: 0.5, max: 2, step: 0.1, fmt: (v) => `×${n(v, 1)}`, hint: "Scales every battery's capacity" },
    { key: "oem", label: "OEM flex-ready inverter share", kind: "range", min: 0, max: 0.8, step: 0.05, fmt: PCT, hint: "Assumes a manufacturer interface that has not been verified to exist", hypo: true },
    { key: "defer", label: "OEM homes recharge in solar hours", path: ["dispatch", "ep4_charge_defer_to_solar"], kind: "toggle", hint: "Hypothetical OEM capability", hypo: true },
  ] },
  { g: "Forecast uncertainty", d: "How wrong the day-ahead forecast is, and how cautiously events are sized.", ctls: [
    { key: "fce", label: "Forecast temperature error", path: ["forecast", "temp_forecast_error_sd_c"], kind: "range", min: 0, max: 6, step: 0.5, fmt: (v) => `${n(v, 1)} °C`, hint: "Day-ahead error, 1 standard deviation (retrains the forecast)" },
    { key: "risk", label: "Size events from forecast", path: ["dispatch", "risk_quantile"], kind: "select", options: [["p50", "P50 (median)"], ["p90", "P90 (cautious)"]], hint: "P90 plans for a hotter evening than expected" },
  ] },
  { g: "Safety constraints", d: "Hard limits that protect each household's backup.", ctls: [
    { key: "soc", label: "Minimum battery charge after an event", path: ["safety", "min_soc_floor"], kind: "range", min: 0.2, max: 0.7, step: 0.05, fmt: PCT, hint: "Safety floor (0.2 is the hard minimum)" },
    { key: "bk", label: "Backup kept for essential load", path: ["safety", "backup_floor_hours"], kind: "range", min: 0, max: 4, step: 0.5, fmt: (v) => `${n(v, 1)} h`, hint: "Hours of fans and lights left after an event" },
    { key: "dur", label: "Maximum event duration", path: ["safety", "max_event_hours"], kind: "range", min: 0.5, max: 3, step: 0.25, fmt: (v) => `${n(v, 2)} h`, hint: "Hard cap on any interruption" },
  ] },
  { g: "Dispatch policy", d: "When to call homes, and in what order.", ctls: [
    { key: "trig", label: "Call events when forecast loading exceeds", path: ["dispatch", "trigger_loading"], kind: "range", min: 0.9, max: 1.4, step: 0.05, fmt: (v) => `${n(v * 100, 0)}% of rating`, hint: "Lower calls more often (more wear and rebound)" },
    { key: "mode", label: "Selection order", path: ["dispatch", "fairness_mode"], kind: "select", options: [["rotation", "Rotate by recent burden"], ["max_contribution", "Largest contribution first"]], hint: "Fairness rotation or greedy" },
  ] },
  { g: "Recovery and rebound", d: "What happens when batteries reconnect.", ctls: [
    { key: "reb", label: "Rebound severity", path: ["faults", "charger_current_multiplier"], kind: "range", min: 0.5, max: 2, step: 0.1, fmt: (v) => `×${n(v, 1)}`, hint: "Charger current after reconnection" },
  ] },
  { g: "Economic assumptions", d: "Prices and costs. They change money, not physics.", ctls: [
    { key: "voll", label: "Assumed value of lost load", path: ["economics", "voll_inr_per_kwh"], kind: "range", min: 0, max: 200, step: 10, fmt: (v) => `₹${n(v, 0)}/kWh`, hint: "Societal view only" },
    { key: "capex", label: "Programme cost multiplier", kind: "range", min: 0.25, max: 2, step: 0.05, fmt: (v) => `×${n(v, 2)}`, hint: "Scales one-time cost per participant" },
  ] },
];
export const ALL = GROUPS.flatMap((g) => g.ctls);

export function get(obj: any, path: string[]) { return path.reduce((o, k) => o?.[k], obj); }
function set(obj: any, path: string[], v: unknown) {
  let o = obj;
  path.slice(0, -1).forEach((k) => { o[k] = o[k] ?? {}; o = o[k]; });
  o[path[path.length - 1]] = v;
}
export function baseValues(cfg: any): Record<string, Val> {
  const v: Record<string, Val> = {};
  ALL.forEach((c) => { if (c.path) v[c.key] = get(cfg, c.path); });
  v.oem = cfg.fleet.mechanism_mix.EP4;
  v.capex = 1;
  return v;
}
export const same = (a: Val | undefined, b: Val | undefined) => (typeof a === "number" && typeof b === "number" ? Math.abs(a - b) < 1e-9 : a === b);

export function buildOverrides(cfg: any, vals: Record<string, Val>, changed: string[]) {
  const o: any = {};
  changed.forEach((k) => {
    const c = ALL.find((x) => x.key === k)!;
    if (c.path) set(o, c.path, vals[k]);
  });
  if (changed.includes("oem")) {
    const m = cfg.fleet.mechanism_mix, rest = 1 - m.EP4 || 1, oem = vals.oem as number, scale = (1 - oem) / rest;
    set(o, ["fleet", "mechanism_mix"], { EP1: m.EP1 * scale, EP2: m.EP2 * scale, EP3: m.EP3 * scale, EP4: oem });
  }
  if (changed.includes("capex")) {
    set(o, ["economics", "capex_inr"], Object.fromEntries(Object.entries(cfg.economics.capex_inr as Record<string, number>).map(([k, v]) => [k, v * (vals.capex as number)])));
  }
  if (changed.length) o.name = "lab";
  return o;
}

