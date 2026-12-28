// Client for the advisory-first flex v2 API (mounted at /api/flex2). Everything is SIMULATED on SYNTHETIC inputs:
// no household, SMS/IVR gateway, utility system or device is contacted. The frozen v1 lab (/api/flex) is read only
// for its archived protocol-v1 results (the coordinated-charging safety failure, H2).
import type { Problem } from "../api";

export const FLEX2 = "/api/flex2";
export const FLEX1 = "/api/flex";

export type Arm = "baseline" | "forecast_only" | "curtail" | "backup" | "combined" | "coordinated";
export type Regime = "fixed_roster" | "dcl_slots" | "quota_credit" | "none";

export interface Flex2Meta {
  label: string; versions: Record<string, string>; arm_labels: Record<string, string>;
  regime_labels: Record<string, string>; default_arm: Arm; default_regime: Regime;
  scenarios: { name: string; description: string }[]; all_scenarios: string[]; dev_seeds: [number, number];
  live_integrations: string; results_available: { holdout: boolean; dev: boolean; calibration: boolean };
}

export interface FunnelCounts {
  requested: number; no_channel: number; opted_out: number; capped: number; gateway_down: number; sent: number;
  delivered: number; understood: number; engaged: number; curtail_act: number; backup_act: number; optout_new?: number;
}

export interface Interruptions {
  household_events: number; household_events_by_cause: Record<string, number>; household_events_touching_rg: number;
  mean_event_hours: number; p90_event_hours: number;
}

export interface ArmMetrics {
  clhi_rg_k: number; clhi_all_k: number; critical_unserved_kwh_rg: number; households_affected_rg: number;
  overload_trips: number; shed_dt_blocks_rg: number; max_dt_loading_pct: number; dt_blocks_over_rating: number;
  curtailed_kwh: number; rebound_kwh: number; shifted_kwh: number; battery_served_kwh: number;
  critical_first_outage_blocks: number; funnel: FunnelCounts; homes_messaged: number; charge_control_commands: number;
  medical_curtailment_requests: number; interruptions: Interruptions; advice_days: number;
}

export interface Attribution {
  benefit_grid_allocation_h: number; benefit_grid_physical_h: number; benefit_grid_other_h: number; benefit_battery_h: number;
  harm_grid_allocation_h: number; harm_grid_physical_h: number; harm_grid_other_h: number; harm_battery_h: number;
}

export interface Paired {
  effect_k: number; relative_improvement: number; benefit_k: number; gross_harm_k: number; effect_all_k: number;
  critical_kwh_rg_improvement: number; critical_kwh_all_improvement: number; households_helped: number;
  households_harmed: number; window_demand_reduction_pct: number; window_demand_reduction_kwh: number;
  kw_per_acting_home_event: number; dt_max_loading_change_pct: number; scheduled_shedding_identical: boolean;
  effect_inverter_k: number; effect_no_inverter_k: number; effect_by_segment_k: Record<string, number>;
  attribution: Attribution; bridge: Record<string, number>;
}

export interface Trace {
  dt_loading_pct: number[][]; dt_cause: number[][]; household_kw: number[]; curtailed_kw?: number[]; rebound_kw?: number[];
}

export interface Flex2Bundle {
  label: string;
  provenance: {
    run_id: string; scenario: string; config_hash: string; seed: number; day: number; versions: Record<string, string>;
    git_commit: string | null; git_dirty: boolean | null; computed_at_utc: string; cache: string;
  };
  scenario: {
    name: string; description: string; regime: Regime; regime_label: string; dcl_group: string; n_dt: number;
    homes_per_dt: number; dt_rating_kva: number; season_days: number; compliance: number;
  };
  arm_labels: Record<string, string>; regime_labels: Record<string, string>;
  context: {
    day: number; advisory_days: number[]; deficit_pct: number[]; curtail_pct: number[]; forecast_deficit_pct: number[];
    gap_window: number[]; solar_pu: number[]; wind_pu: number[]; demand_pu: number[]; system_window: [number, number];
    dt_windows: [number, number][]; scheduled_shed: number[][] | null; evidence: string;
  };
  population: {
    homes: number; inverter: number; medical_exempt: number; sms: number; ivr: number; no_channel: number;
    voice_preferring: number; critical_first_habit: number; assumptions: Record<string, unknown>; evidence: string;
  };
  advice: { messages: Record<string, string>; why: string[]; unsafe_phrases_found: string[]; sent_for_real: number; note: string };
  funnels: Record<string, { month: FunnelCounts; day: FunnelCounts }>;
  baseline: ArmMetrics & { clhi_rg_inverter_k: number; clhi_rg_no_inverter_k: number; critical_unserved_kwh_rg_inverter: number };
  arms: Record<string, ArmMetrics>;
  paired: Record<string, Paired>;
  traces: Record<string, Trace>;
  cause_names: Record<string, string>;
  forecast_skill: {
    system: Record<string, number | null>; advisory_targeting: Record<string, number | null>;
    local: Record<string, number | null>; note: string;
  };
  safety: { medical_curtailment_requests: number; charge_control_commands_advisory_arms: number;
            live_messages_sent: number; live_device_commands: number };
  explanations: string[];
}

/** One summary statistic over seeds: mean and paired-bootstrap 95% CI (percentile, seed-level). */
export interface Stat { mean: number; ci95: [number, number]; min: number; max: number }

export interface ArmSummary2 {
  n_seeds: number; clhi_rg_k_baseline_mean: number; clhi_rg_k_arm_mean: number; improvement_k: Stat;
  relative_improvement: number; benefit_k_mean: number; gross_harm_k_mean: number; improvement_all_k: Stat;
  critical_kwh_all_improvement: Stat; window_demand_reduction_pct: Stat; window_demand_reduction_kwh: Stat;
  households_helped_mean: number; households_harmed_mean: number; households_harmed_max: number;
  seeds_with_any_harm_share: number; battery_side_harm_seeds_share: number; trip_change: Stat;
  scheduled_shedding_identical_all: boolean; identical_to_baseline_all: boolean; homes_messaged_mean: number;
  advice_days_mean: number; medical_curtailment_requests_total: number; charge_control_commands_total: number;
  effect_by_segment_k: Record<string, number>; attribution_mean_h: Attribution; funnel_mean: FunnelCounts;
  [key: string]: unknown;
}

export interface Hypothesis { verdict: "PASS" | "FAIL" | "INCONCLUSIVE"; [key: string]: unknown }

export interface Flex2ScenarioResult {
  scenario_name: string; seeds: number[]; regime: Regime; purpose: string; summary: Record<string, ArmSummary2>;
  baseline: Record<string, Stat>; invariant_failures: unknown[]; versions: Record<string, string>;
}

export interface Flex2Results {
  label: string; seeds: string; versions: Record<string, string>; thresholds: Record<string, unknown>;
  hypotheses: Record<string, Hypothesis> | null; results: Flex2ScenarioResult[];
}

export interface V1Results {
  label: string;
  results: { scenario_name: string; seeds: number[]; summary: Record<string, {
    effect_k_mean: number; effect_k_ci95: [number, number]; readiness_harm_battery_seeds_positive_share: number;
    readiness_harm_seeds_positive_share: number; n_seeds: number }> }[];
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

export interface RunBody { scenario: string; seed: number; regime?: Regime | null; compliance?: number | null; day?: number | null }

export const flexApi = {
  meta: () => call<Flex2Meta>(`${FLEX2}/meta`),
  run: (body: RunBody, signal?: AbortSignal) =>
    call<Flex2Bundle>(`${FLEX2}/runs`, { method: "POST", body: JSON.stringify(body), signal }),
  results: () => call<Flex2Results>(`${FLEX2}/results`),
  devResults: () => call<Flex2Results>(`${FLEX2}/dev-results`),
  v1Results: () => call<V1Results>(`${FLEX1}/results`),
};

/** The strategy labels the product uses everywhere (mission §11.2). */
export const ARM_LABEL: Record<Arm, string> = {
  baseline: "Baseline — no UrjaSetu action",
  forecast_only: "Forecast only — stress windows identified, no message (negative control)",
  curtail: "Primary demonstrator — Voluntary advisory demand curtailment",
  backup: "Household resilience comparator — Critical-load-first guidance",
  combined: "Combined experimental arm",
  coordinated: "Research only / gated — Coordinated inverter charging (H2 failed)",
};
export const ARM_SHORT: Record<Arm, string> = {
  baseline: "Baseline", forecast_only: "G · Forecast only", curtail: "A · Advisory curtailment",
  backup: "B · Critical-load-first", combined: "C · Combined", coordinated: "F · Coordinated charging (gated)",
};
export const REGIME_LABEL: Record<Regime, string> = {
  fixed_roster: "Conservative operating scenario — Fixed roster",
  dcl_slots: "Fixed DCL-group clock slots (MSEDCL Circular 56 shape)",
  quota_credit: "Conditional utility-allocation scenario — Quota-responsive (hypothetical)",
  none: "No utility shedding (faults and DT protection only)",
};
/** Arms a judge can select as the advisory policy; F is shown only as a gated research comparison. */
export const POLICY_ARMS: Arm[] = ["curtail", "backup", "combined", "forecast_only"];
export const COMPLIANCE_LEVELS = [0, 0.1, 0.2, 0.3, 0.5, 0.7, 1];
