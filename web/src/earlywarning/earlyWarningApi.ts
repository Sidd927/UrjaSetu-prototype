// Client for the di-5.0 inspection-priority workbench API (mounted at /api/di). Track S worlds are SYNTHETIC: no utility
// system, meter-data system or device is contacted, and no inspection is ever issued. Track P (ESMI, REAL PUBLIC
// DATA) is shown only once its one confirmatory run is published.
import type { Problem } from "../api";

export const DI = "/api/di";

export interface ActionStatus {
  recommendation: string; simulated_action: string; authorised_action: string; completed_field_action: string;
}

export interface DIMeta {
  label: string; real_label: string; versions: Record<string, string>; status: ActionStatus;
  methods: { method: string; label: string }[]; metric_definitions: Record<string, string>;
  exclusion_codes: string[]; suggested_inspection: string; budget_share: number;
  demo_seeds: { seed: number; world_type: string }[]; dev_seeds: [number, number]; weeks: [number, number];
  defaults: { seed: number; week: number }; live_integrations: string; track_p: { status: string };
  results_available: { holdout: boolean; dev: boolean; calibration: boolean; track_p: boolean };
}

export interface Outcome {
  label_known: boolean; evening_interruption: boolean | null; severe: boolean | null;
  first_event_hours_after_as_of: number | null;
}

export interface ListCard {
  rank: number; location: string; area: string; region: string; p_event_next_week: number | null;
  band_p10_p90: [number | null, number | null] | null; flags: string[]; confidence: "normal" | "downgraded";
  reason_codes: string[];
  history_known_at_as_of: { evening_rate_84d_per_week: number | null; allhours_rate_28d_per_week: number | null;
    days_since_last_evening_interruption: number };
  trend: { low_voltage_share_7d: number | null; low_voltage_share_change: number | null;
    evening_voltage_change_v: number | null; brief_interruptions_7d_per_week: number | null;
    brief_change_per_week: number | null };
  data_quality: { observed_days_share_7d: number | null; days_since_last_reading: number;
    evening_coverage_84d: number | null };
  h_star_rank: number | null; m_rank: number | null; suggested_inspection: string; status: string;
  retrospective_outcome: Outcome;
}

export interface Dist { n: number; median?: number | null; p10?: number | null; p90?: number | null; share_ge48?: number | null;
  mean?: number | null; share_ge1?: number | null }

export interface CompareRow {
  method: string; label: string; kind: string; p_at_k: number | null; recall: number | null;
  false_alerts_per_100: number | null; severe_recall: number | null; lead_h: Dist; earliness_weeks: Dist;
  visits_per_finding: number | null; bss: number | null | undefined;
}

export interface SubgroupRow {
  locations: number; positives: number; reported: boolean;
  M?: { picks_known: number; tp: number; p_at_k: number | null; recall: number };
  "H*"?: { picks_known: number; tp: number; p_at_k: number | null; recall: number };
  system?: { picks_known: number; tp: number; p_at_k: number | null; recall: number };
}

export interface DIReport {
  label: string; evidence_class: string; status: ActionStatus;
  provenance: {
    run_id: string; engine: string; protocol: string; world: string; code_fingerprint: string; config_hash: string;
    seed: number; world_type: string; dataset: string; unit: string; horizon: string; as_of: string;
    latest_usable_day: string; latency_days: number; seconds: number; computed_at_utc: string; cache?: string;
  };
  week: {
    week: number; eligible: number; quiet: number; budget_k: number; new_problem_list_size: number;
    full_list_size: number; deferred_to_history: boolean; calibration_degraded: boolean; trailing_window_weeks: number;
    trailing_tp_m: number; trailing_tp_h_star: number; h_star: string; policy: string;
  };
  excluded: Record<string, number>; excluded_examples: { location: string; code: string }[];
  list: ListCard[];
  h_star_list: { rank: number; location: string; on_system_list: boolean; retrospective_outcome: Outcome }[];
  this_week_retrospective: { picks: number; true_positives: number; false_alerts: number; unknown_outcome: number;
    misses_in_quiet_set: number; quiet_positives: number };
  comparison: CompareRow[];
  subgroups: Record<string, Record<string, SubgroupRow>>;
  abstention: {
    rates_of_location_weeks: Record<string, number>; eligible_share: number; quiet_share: number;
    wide_band_share_q: number | null; out_of_range_share_q: number | null; wide_band_share_picks: number | null;
    out_of_range_share_picks: number | null; defer_to_history_weeks: number; calibration_degraded_weeks: number;
  };
  world_summary: { h_star: Record<string, { method: string; inner_p_at_k: Record<string, number | null> }>;
    sizes: Record<string, number | null>; defer_weeks: number };
  metric_definitions: Record<string, string>; evaluation_weeks: [number, number];
}

export interface GateRow { mean?: number | null; lo?: number | null; hi?: number | null; verdict: string; mean_slope?: number | null }
export interface Interval { mean?: number | null; lo?: number | null; hi?: number | null; n?: number }
/** A gate as `gate.json` records it; S-5 also carries erratum E2's descriptive no-label null (docs/phase5/05). */
export interface FullGateRow extends GateRow { rule?: string; descriptive_no_label_null?: Interval; descriptive_gate_minus_null?: Interval }

export interface DIResults {
  label: string; purpose: string; versions: Record<string, string>;
  gate?: { verdict?: string; gates?: Record<string, FullGateRow> };
  headline: { label: string; verdict?: string; gates?: Record<string, GateRow>;
    world_types: Record<string, { worlds: number; prevalence_new: number | null; q_share: number | null;
      p_at_k_new: Record<string, number | null>; h_star_choice: Record<string, string[]>; defer_weeks: number | null }> };
  source: { run_dir: string; manifest_sha256: string };
}

export interface TrackPResults {
  label: string; purpose: string; versions: Record<string, string>;
  gate: { verdict: string; gates?: Record<string, GateRow>; gap_specific_claim?: string };
  source: { run_dir: string; manifest_sha256: string };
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

export interface RunBody { seed: number; week: number }

export const earlyWarningApi = {
  meta: () => call<DIMeta>(`${DI}/meta`),
  run: (body: RunBody, signal?: AbortSignal) =>
    call<DIReport>(`${DI}/runs`, { method: "POST", body: JSON.stringify(body), signal }),
  results: () => call<DIResults>(`${DI}/results`),
  devResults: () => call<DIResults>(`${DI}/dev-results`),
  trackP: () => call<TrackPResults>(`${DI}/track-p`),
};

/** Plain names for the registered gates (docs/phase5/05 A14; S-5 as amended by erratum E1 in Part B). */
export const GATES: Record<string, string> = {
  "S-1": "Informative world: UrjaSetu's list beats the best event-history list by at least 0.05 precision",
  "S-2a": "No-signal world: no false gain over event history (upper bound below 0.05)",
  "S-2b": "No-signal world: the deferring policy is no worse than event history (margin 0.02)",
  "S-3a": "Gap world: the renewable-gap feature adds at least 0.03 precision",
  "S-3b": "Informative world: the gap feature adds nothing spurious (upper bound below 0.03)",
  "S-4": "Probabilities beat the base rate (Brier skill, lower bound above 0) with a calibration slope of 0.8–1.25",
  "S-5": "Fitted on shuffled labels, the method falls to no skill (upper bound below 0.03 above random; erratum E1)",
  "S-6": "No excluded location is ever listed, every decision has a reason code and every list has the right size",
  "S-7": "Weak-signal world: descriptive only",
  "P-1": "ESMI: UrjaSetu's list beats the best event-history list by at least 0.05 precision",
  "P-2": "ESMI: probabilities beat the base rate (Brier skill)",
  "P-3": "ESMI: misses no more severe evening interruptions than event history (margin 0.05)",
};

export const WORLD_TYPE: Record<string, string> = {
  I: "informative: a voltage precursor exists", N: "no signal: history only", G: "gap: evening system stress matters",
  IW: "weak signal",
};

/** The engine's reason codes (src/urjasetu/di/config.py REASON_OF_FEATURE, methods.py RULE_REASON). */
export const REASON: Record<string, string> = {
  EVENING_HISTORY: "Evening interruptions known at as_of (7–84 days, minutes, days since the last one)",
  ALLHOURS_EVENTS: "Interruptions at any hour known at as_of",
  LOW_VOLTAGE: "Low-voltage minutes in the evening, and their change",
  VOLTAGE_SAG: "Evening voltage falling against the 84-day reference",
  BRIEF_INTERRUPTIONS: "Brief interruptions (2–15 minutes), and their change",
  GAP_EXPOSURE: "Evening system stress (renewable-gap context, IEX)",
  SEASONAL: "Interruptions in the same weeks last year",
  NO_DOMINANT_FACTOR: "No single input pushes the estimate up",
};

/** The registered exclusion codes (docs/phase5/05 A5; thresholds in src/urjasetu/di/config.py). */
export const EXCLUSION: Record<string, string> = {
  STALE: "No reading on the last 3 usable days",
  INCOMPLETE: "Fewer than 4 observed days in the last 7",
  SHORT_HISTORY: "Fewer than 42 evening-observed days in the last 84",
  MAPPING_UNCERTAIN: "The location's mapping is uncertain",
  ROSTER_PATTERN: "Evening interruptions start at the same hour on 14 of the last 28 evening-observed days: a likely roster, not a local fault",
};
