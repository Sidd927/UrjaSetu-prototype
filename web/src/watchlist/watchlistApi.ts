// Client for the flex-4.0 transformer watch-list API (mounted at /api/flex4). Everything is SIMULATED on a synthetic
// subdivision: no utility system, meter-data system or device is contacted, and no work order is ever created.
import type { Problem } from "../api";

export const FLEX4 = "/api/flex4";

export interface ActionInfo {
  action: string; label: string; prerequisites: string; who: string; time: string; cost: string;
  electrical_change: string; failure: string;
}

export interface Flex4Meta {
  label: string; versions: Record<string, string>; status: string;
  methods: { method: string; label: string; kind: string }[];
  actions: ActionInfo[]; metric_definitions: Record<string, string>;
  data_variants: Record<string, { model: string; missing_share: number; lag_days: number }>;
  demo_seeds: [number, number]; dev_seeds: [number, number];
  defaults: { seed: number; k: number; budget: number; data_variant: string };
  horizon_days: number; live_integrations: string;
  results_available: { holdout: boolean; dev: boolean; calibration: boolean };
}

export interface Card {
  rank: number; id: string; feeder: string; area: string; kva: number; archetype: string; customers: number;
  horizon: string; p_event: number; p_any: number; consequence_gap_cih: number;
  loading: { phase_p95_of_full_load: number; peak_period_phase_of_full_load: number; circuit_phase_peak_of_mccb: number;
    mccb_headroom_a: number; full_load_headroom_a: number };
  gap_exposure: number; restorations_30d: number;
  data: { confidence: string; metered: boolean; valid_share: number; lag_days: number; reading_age_days: number;
    recorded_complaints_90d: number };
  reasons: string[];
  recommended: { action: string; note: string; receiver: string | null; share_moved: number; link_km: number;
    estimated_cost: number; capex_proposed: number; lead_days: [number, number] | null;
    expected_avoided_gap_cih: number; feasibility: string };
  status: string;
}

export interface MethodRow {
  method: string; label: string; kind: string; p_at_k: number; recall_at_k: number; missed_critical: number;
  false_alerts: number; avoided_gap_cih: number; avoided_all_cih: number; spend_visits: number;
  spend_corrective: number; deferred: number; capex_proposed: number; harmed_dts: number; receiver_harm: number;
  transfers_executed: number; mix: Record<string, number>;
}

export interface PlanRow {
  visit: number; day: number; id: string; predicted_action: string; predicted_cost: number; within_budget: boolean;
  cumulative_predicted_spend: number; expected_avoided_gap_cih: number;
}

export interface RecordRow {
  dt: string; rank: number; visit_day: number; action: string; executed: boolean; deferred: boolean; cost: number;
  deferred_cost: number; capex_proposed: number; lead_days: number; effective_in_horizon: boolean;
  receiver: string | null; share: number; note: string;
}

export interface Flex4Bundle {
  label: string; simulated: boolean; status: string;
  provenance: {
    run_id: string; report_version: string; seed: number; seed_purpose: string; inputs: Record<string, unknown>;
    versions: Record<string, string>; git_commit: string | null; git_dirty: boolean | null; computed_at_utc: string;
    time_zone: string; interval: string; protection_archetype: string; ranking_action_version: string;
    budget: number; k: number; metric_definitions: Record<string, string>; cache?: string;
  };
  step1_area: { subdivision: string; seed: number; purpose: string; feeders: number; dts: number; decision_time: string;
    horizon_days: number; note: string };
  step2_gap_context: {
    window: string; gap_days_28d: number; gap_hours_28d: number; mean_gap_hours_per_day: number;
    share_of_days_with_gap_by_hour: number[]; peak_deficit_share_of_demand: number; curtailment_days_28d: number;
    roster: { exempt_feeder: string; order: string[]; rule: string };
    feeders: { feeder: string; exempt: boolean; shed_events_28d: number; shed_hours_28d: number; restorations_28d: number;
      w_ext_hours_28d: number }[];
    caveat: string;
  };
  step3_population: {
    dts: number;
    feeders: { feeder: string; dts: number; dominant_area: string; metered: number; mean_valid_share_28d: number;
      exempt: boolean }[];
    completeness: { data_variant: string; metered_share: number; registered_missing_share: number; lag_days: number;
      mean_valid_share_28d_metered: number; readings_older_than_90d: number; confidence_counts: Record<string, number> };
  };
  step4_watchlist: Card[];
  step7_actions: ActionInfo[];
  step8_budget: { k: number; budget: number; visit_cost: number; rule: string; plan: PlanRow[] };
  step9_comparison: MethodRow[];
  outcome_label: string;
  step10_simulation: { records: RecordRow[]; per_dt: { id: string; no_action_gap_cih: number; with_plan_gap_cih: number;
    no_action_events: number; with_plan_events: number; no_action_hours_over_100pc: number;
    with_plan_hours_over_100pc: number }[] };
  step11_outcomes: {
    no_action: { gap_cih: number; all_cih: number; events: number; unserved_kwh: number; dts_with_gap_event: number;
      critical_dts: number };
    urjasetu: { avoided_gap_cih: number; avoided_all_cih: number; avoided_events: number; avoided_unserved_kwh: number;
      harmed_dts: number; transfers_executed: number; receiver_harm: number; spend_visits: number;
      spend_corrective: number; capex_proposed: number; deferred_cost: number; deferred: number;
      planned_cih: number; mix: Record<string, number> };
  };
  step12_adverse: {
    false_alerts: { id: string; rank: number; p_event: number; confidence: string; reasons: string[] }[];
    missed_critical: { id: string; rank: number; no_action_gap_cih: number; p_event: number; metered: boolean;
      confidence: string; recorded_complaints_90d: number }[];
    harmed_dts: string[]; receivers_with_more_operations: string[]; note: string;
  };
}

export interface GateSummary {
  verdicts: Record<string, string>; claim: string;
  classification: { label: string; [k: string]: unknown };
  criteria?: Record<string, unknown>;
}

export interface Flex4Results {
  label: string; purpose: string; versions: Record<string, string>; run: Record<string, unknown>;
  gate: GateSummary; headline: { contexts: Record<string, { seeds: number; prevalence: number;
    p_at_12: Record<string, number>; avoided_gap_cih: Record<string, number> }> };
  source: { run_dir: string; manifest_sha256: string; git?: { git_commit?: string | null; git_dirty?: boolean | null } };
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
    let body: Partial<Problem> = {};
    try { body = await res.json(); } catch { /* not json */ }
    throw { title: body.title ?? `Request failed (${res.status})`, detail: body.detail ?? res.statusText, code: body.code ?? "error", status: res.status } as Problem;
  }
  return res.json() as Promise<T>;
}

export interface RunBody { seed: number; k: number; budget: number; data_variant: string }

export const watchlistApi = {
  meta: () => call<Flex4Meta>(`${FLEX4}/meta`),
  run: (body: RunBody, signal?: AbortSignal) =>
    call<Flex4Bundle>(`${FLEX4}/runs`, { method: "POST", body: JSON.stringify(body), signal }),
  results: () => call<Flex4Results>(`${FLEX4}/results`),
  devResults: () => call<Flex4Results>(`${FLEX4}/dev-results`),
};

/** Plain names for the registered criteria (docs/phase4/02 A8). */
export const CRITERIA: Record<string, string> = {
  "G-R1": "Top-12 hit rate beats every transparent method by at least 1 DT in 12 (complete data)",
  "G-R2": "The same under 20% missing data with a 1-day lag (random and load-dependent missingness)",
  "G-R3": "Misses no more critical DTs than any transparent method (margin 0.5 per subdivision)",
  "G-R4": "At least half of the top-12 visits find a DT that has an event (false alerts manageable)",
  "G-R5": "Probabilities beat the base rate (Brier skill) and every top-12 DT has a reason",
  "G-O1": "The visit plan avoids at least 44 more gap-window customer-hours than every transparent method",
  "G-O2": "No net harm all-hours, at most 1.2 harmed DTs per subdivision, at most 10% of transfers harm the receiver",
  "G-O3": "Negative controls N1-N8 behave as registered",
  "G-E1": "Beats spending the platform's cost on 2 more visits or Rs 5,000 more budget for each transparent method",
  "G-F": "Finds low-income at-risk DTs at no less than 0.8 of its overall rate",
};

export const ACTION_LABEL: Record<string, string> = {
  rebalance: "Rebalance phases / circuits", tie: "Transfer over an existing LT tie", link: "Transfer over a new LT link",
  augment: "Augmentation (proposal only)", watch: "Watch (no corrective work)",
};

export const VARIANT_LABEL: Record<string, string> = {
  D0: "D0 · complete", D1: "D1 · 20% missing at random", D2: "D2 · 20% missing at high load",
  D3: "D3 · 1-day lag", D4: "D4 · 20% random missing + lag", D5: "D5 · 20% high-load missing + lag",
  D6: "D6 · 45% high-load missing + lag (stress)",
};
