// Thin client for the scenario-lab API (mounted at /api/lab). All data is SIMULATED on SYNTHETIC inputs.
export const LAB = "/api/lab";
/* eslint-disable @typescript-eslint/no-explicit-any */

export type Num = number | null;
export interface Preset { name: string; description: string }
export interface Problem { title: string; detail: unknown; code: string; status: number }

export interface Summary {
  simulated_homes: number; inverter_homes: number; participating_homes: number;
  participants_by_mechanism: Record<string, number>; transformers: number; transformer_rating_kw: number;
  season_days: number; event_days: number; home_events_called: number; forecast_model: string;
  forecast_peak_kw_max: number; forecast_peak_block_mode: number; requested_kwh: number; delivered_kwh: number;
  delivery_ratio: number; rebound_extra_import_kwh: number;
  headline: { metric: string; baseline: number; urjasetu: number; avoided: number; verdict: string };
  unserved_kwh_avoided: number; overload_kwh_avoided: number; trips_avoided: number; safety_vetoes: number;
  reserve_breaches: number; estop_triggered: boolean; resource_value_inr_per_year: number;
  societal_value_inr_per_year: number; mode: string;
}

export interface Bundle {
  meta: { run_id: string; scenario: string; description: string; seed: number; config_hash: string; result_hash: string;
          versions: Record<string, string>; mode: string; compute_seconds?: number };
  config: any; summary: Summary; forecast: any; ledger: any; fairness: any; economics: any;
  events: any[]; households: any[]; timeseries: any; messages_sample: any; audit: { verified: boolean; entries: number };
  reference: { reasons: Record<string, { en: string; hi: string }>; outcomes: Record<string, string>; mechanisms: Record<string, string> };
  assumptions: any[]; limitations: string[];
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...init });
  } catch (e) {
    if ((e as Error)?.name === "AbortError") throw { title: "Cancelled", detail: "The request was cancelled.", code: "aborted", status: 0 } as Problem;
    throw { title: "Cannot reach the local API", detail: "Start it with `make serve` (http://127.0.0.1:8000).", code: "network", status: 0 } as Problem;
  }
  if (!res.ok) {
    let body: any = {};
    try { body = await res.json(); } catch { /* not json */ }
    throw { title: body.title ?? `Request failed (${res.status})`, detail: body.detail ?? res.statusText, code: body.code ?? "error", status: res.status } as Problem;
  }
  return res.json() as Promise<T>;
}

export const api = {
  presets: () => call<Preset[]>(`${LAB}/presets`),
  run: (preset: string, overrides: Record<string, unknown> = {}, seed?: number, signal?: AbortSignal) =>
    call<{ run_id: string; cached: boolean; summary: Summary; meta: Bundle["meta"] }>(`${LAB}/runs`, {
      method: "POST", body: JSON.stringify({ preset, overrides, ...(seed !== undefined ? { seed } : {}) }), signal,
    }),
  bundle: (id: string, signal?: AbortSignal) => call<Bundle>(`${LAB}/runs/${id}`, { signal }),
  config: (preset: string) => call<any>(`${LAB}/config/${preset}`),
  decisions: (id: string, day: number) => call<any[]>(`${LAB}/runs/${id}/decisions?day=${day}`),
  outcomes: (id: string, day: number) => call<any[]>(`${LAB}/runs/${id}/outcomes?day=${day}`),
  household: (id: string, hh: string) => call<any>(`${LAB}/runs/${id}/households/${hh}`),
  benchmark: () => call<any>(`${LAB}/benchmark`),
  audit: (id: string) => call<{ verified: boolean; entries: any[] }>(`${LAB}/runs/${id}/audit`),
};

export function describeProblem(e: unknown): string {
  const p = e as Problem;
  if (!p || typeof p !== "object") return String(e);
  const d = Array.isArray(p.detail)
    ? (p.detail as any[]).map((x) => (x.path ? `${x.path}: ${x.message}` : x.msg ?? JSON.stringify(x))).join("; ")
    : typeof p.detail === "string" ? p.detail : JSON.stringify(p.detail);
  return `${p.title}. ${d}`;
}
