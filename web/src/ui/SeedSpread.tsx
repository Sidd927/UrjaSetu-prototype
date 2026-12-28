// The benchmark's seed-to-seed spread for a preset. One seed is one draw, so the first number a reader meets should be
// the spread across seeds, with the single run shown as one of them. SIMULATED, synthetic feeder.
import type { Benchmark } from "../landing/data";
import { n, signed } from "../format";

const HEADLINE = "avoided_critical_interruption_household_hours";

export interface Spread { seeds: number; mean: number; ci: [number, number] | null; benefit: number; none: number; harm: number }

export function seedSpread(bench: Benchmark | null | undefined, preset: string): Spread | null {
  const p = bench?.presets[preset];
  const st = p?.stats[HEADLINE];
  if (!bench || !p || !st) return null;
  return {
    seeds: bench.seeds_per_preset, mean: st.mean, ci: st.ci95_mean ?? null,
    benefit: p.verdicts["NET BENEFIT"] ?? 0, none: p.verdicts["NO MATERIAL CHANGE"] ?? 0, harm: p.verdicts["NET HARM"] ?? 0,
  };
}

export const spreadTone = (s: Spread) => (s.ci ? (s.ci[0] > 0 ? "benefit" : s.ci[1] < 0 ? "harm" : "neutral") : s.mean > 0 ? "benefit" : s.mean < 0 ? "harm" : "neutral");

export function spreadSentence(s: Spread): string {
  const ci = s.ci ? ` (95% interval of the mean ${n(s.ci[0], 0)} to ${n(s.ci[1], 0)})` : "";
  return `${signed(s.mean, 0)} critical-load household-hours of interruption avoided on average across ${s.seeds} seeds${ci}`;
}

export const verdictCounts = (s: Spread) => `${s.benefit} benefit, ${s.none} no material change, ${s.harm} harm`;
