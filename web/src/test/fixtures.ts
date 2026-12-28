// A tiny, hand-built scenario-lab bundle: 2 transformers, 2 days, enough fields for the components under test.
// Values are invented test data, not engine output.
import type { Bundle } from "../api";

/* eslint-disable @typescript-eslint/no-explicit-any */
const BLOCKS = 96;

function series(days: number, f: (t: number) => number): number[] {
  return Array.from({ length: days * BLOCKS }, (_, t) => f(t));
}

export function makeBundle(over: Partial<Record<string, any>> = {}): Bundle {
  const days = 2, rating = 90;
  const evening = (t: number) => { const b = t % BLOCKS; return b >= 72 && b < 84; };
  const base = series(days, (t) => (evening(t) ? 118 : 60));
  const urja = series(days, (t) => (evening(t) ? 110 : 60));
  // DT0 on day 1: the baseline trips during the evening, UrjaSetu does not.
  const bcause = series(days, (t) => (t >= BLOCKS + 76 && t < BLOCKS + 80 ? 3 : 0));
  const ucause = series(days, () => 0);
  const zeros = series(days, () => 0);
  const b: any = {
    meta: { run_id: "run_0123456789abcdef", scenario: "normal", description: "Test feeder", seed: 7, config_hash: "c", result_hash: "sha256:deadbeef00000000000", versions: {}, mode: "SIMULATION" },
    config: { grid: { sustained_overload_ratio: 1.25 }, fleet: { power_factor: 0.9, mechanism_mix: { EP1: 0.45, EP2: 0.35, EP3: 0.1, EP4: 0.1 } }, dispatch: { trigger_loading: 1.15 }, safety: {} },
    summary: {
      simulated_homes: 200, inverter_homes: 100, participating_homes: 60, participants_by_mechanism: {}, transformers: 2, transformer_rating_kw: rating,
      season_days: days, event_days: 2, home_events_called: 40, forecast_model: "gbm", forecast_peak_kw_max: 120, forecast_peak_block_mode: 76,
      requested_kwh: 30, delivered_kwh: 20, delivery_ratio: 0.66, rebound_extra_import_kwh: 35,
      headline: { metric: "critical_interruption_household_hours avoided", baseline: 100, urjasetu: 80, avoided: 20, verdict: "NET BENEFIT" },
      unserved_kwh_avoided: 5, overload_kwh_avoided: 3, trips_avoided: 1, safety_vetoes: 0, reserve_breaches: 0, estop_triggered: false,
      resource_value_inr_per_year: -50000, societal_value_inr_per_year: -20000, mode: "SIMULATION",
    },
    ledger: { baseline: { critical_interruption_household_hours: 100 }, urjasetu: { critical_interruption_household_hours: 80 } },
    events: [
      { day: 0, status: "EVENT", window: [72, 84], selected: 10, delivered_kwh: 8 },
      { day: 1, status: "EVENT", window: [72, 84], selected: 12, delivered_kwh: 12 },
    ],
    timeseries: {
      rating_kw: rating,
      baseline_prospective_kw: [base, base], urjasetu_prospective_kw: [urja, urja],
      baseline_cause: [bcause, zeros], urjasetu_cause: [ucause, zeros], delivered_kw: [zeros, zeros],
    },
    households: [], forecast: {}, fairness: {}, economics: {}, messages_sample: {}, audit: { verified: true, entries: 0 },
    reference: { reasons: {}, outcomes: {}, mechanisms: {} }, assumptions: [], limitations: [],
  };
  return { ...b, ...over } as Bundle;
}

export const BENCHMARK = {
  seeds_per_preset: 10,
  note: "test",
  presets: {
    normal: {
      description: "Default", seeds: [1, 2],
      stats: {
        avoided_critical_interruption_household_hours: { mean: 40, p10: -1, p50: 0, p90: 140, share_positive: 0.4 },
        resource_inr_per_year: { mean: -68000, p10: 0, p50: 0, p90: 0, share_positive: 0 },
      },
      verdicts: { "NET BENEFIT": 4, "NO MATERIAL CHANGE": 5, "NET HARM": 1 },
    },
    weak_transformers: {
      description: "Weak", seeds: [1, 2],
      stats: {
        avoided_critical_interruption_household_hours: { mean: 110, p10: -1, p50: 50, p90: 270, share_positive: 0.6 },
        resource_inr_per_year: { mean: -72000, p10: 0, p50: 0, p90: 0, share_positive: 0 },
      },
      verdicts: { "NET BENEFIT": 6, "NO MATERIAL CHANGE": 1, "NET HARM": 3 },
    },
    no_eligible: {
      description: "Nobody", seeds: [1, 2],
      stats: {
        avoided_critical_interruption_household_hours: { mean: 0, p10: 0, p50: 0, p90: 0, share_positive: 0 },
        resource_inr_per_year: { mean: 0, p10: 0, p50: 0, p90: 0, share_positive: 0 },
      },
      verdicts: { "NO MATERIAL CHANGE": 10 },
    },
  },
};

/** A fetch stub routing by URL substring. Unmatched URLs fail like a dead server. */
export function stubFetch(routes: Record<string, unknown | ((init?: RequestInit) => unknown)>): typeof fetch {
  return (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const hit = Object.keys(routes).find((k) => url.includes(k));
    if (hit === undefined) throw new TypeError("Failed to fetch");
    const v = routes[hit];
    const body = typeof v === "function" ? (v as (i?: RequestInit) => unknown)(init) : v;
    if (body instanceof Response) return body;
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
}
