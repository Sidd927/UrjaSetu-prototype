// Client and types for /api/vpp. Every answer arrives in one envelope that says what kind of evidence it is.
export type Envelope<T> = { label: string; evidence: string; engine: string; product: string; scenario: string | null; seed: number | null; data: T };
export type Nums = number[];

export type Meta = {
  label: string; engine: string; product: string; grid_check: string | null; safety: string; scenario: ScenarioKey; seed: number; demo_seed: number;
  /** The three evenings the demo can open, chosen by a rule written down before they were run. */
  evenings: { key: EveningKey; seed: number; title: string }[];
  scenarios: { key: ScenarioKey; title: string; homes: number; transformers: number; kva: number; purpose: string }[];
  date: string; now: string; config_hash: string; build_seconds: number; event_state: EventState | null; event_id: string | null;
  estop: boolean; ran: boolean; scripted_day: string; price_books: Record<string, string>; rules: Record<Rule, string>;
};
export type ScenarioKey = "n40" | "n400" | "n2000";
export type EveningKey = "typical" | "favourable" | "adverse";
export type Rule = "forecast" | "fair" | "random" | "fixed";
export type EventState = "planned" | "notified" | "dispatched" | "settled" | "cancelled";
export type Need = {
  needed: boolean; drivers: string[]; requested_kwh: number; gap_kwh: number; start_block?: number; end_block?: number; start?: string; end?: string;
  minutes?: number; peak_kw?: number; by_block?: Nums; gap_by_block?: Nums; transformer_excess_by_block?: Nums;
};
type ByForecast = { short_kwh_without: number; short_kwh_with: number; refill_kwh: number; peak_kw_without: number; peak_kw_with: number; worse: boolean };
/** The evening's shortage by the middle forecast, without the plan and with it, refill included. `high` is there for a plan made for high demand. */
export type Effect = ByForecast & { high: ByForecast | null };
/** Minutes at or over 100% of a rating, and what changed inside them. */
export type Minutes = { over_without: number; over_with: number; new_over: number; relieved: number; worse_while_over: number; better_while_over: number; not_solved: number };
export type Level = "ok" | "near" | "over";
export type HeldBack = { id: string; transformer: number; where: "phase" | "transformer" | "rating"; phase: string | null; time: string; before: number | null; after: number | null; energy_kwh: number; reason: string };
export type PhasePlan = {
  phase: string; level: Level; homes: string[]; enrolled: number; chosen: string[]; held_back: string[]; without: Nums; high: Nums; with: Nums;
  peak: number; peak_high: number; peak_time: string; forecast: Minutes; high_forecast: Minutes;
};
/** The grid check before anyone is asked. Percentages of the rating, by forecast. */
export type Grid = {
  version: string; status: "accepted" | "restricted" | "refused"; phases_checked: boolean; missing: string[]; checked: number; kept: number; held_back: HeldBack[];
  waits_for_maker: string[]; rating_kw: number | null; power_factor: number; limit: number; smallest_change: number; evidence: string; phase_source: string | null; costs_kwh: number;
  times: string[]; phases: PhasePlan[]; transformers: (Minutes & { transformer: number; peak_without: number; peak_with: number; peak_high: number })[]; summary: string;
};
/** Energy that is still missing, its highest power and when. */
export type Short = { kwh: number; peak_kw: number; peak_time: string | null };
/** What a request still lacks: missing power, which can come from elsewhere, and load above a transformer's rating, which cannot be helped that way. `overlap`: both in the same quarter hour. `chosen_on`: chosen homes on those transformers. `no_use`: chosen homes that can do nothing for this request. */
export type Open = Short & { typed: boolean; overlap: boolean; power: Short; over_rating: { kwh: number; on: number[]; of: number }; chosen: number; chosen_on: number; no_use: number };
export type HomeKind = "no_inverter" | "not_enrolled" | "eligible" | "not_eligible";
export type MapHome = { id: string; transformer: number; kind: HomeKind; plan: string | null; outcome: string | null };
export type TransformerRow = {
  transformer: number; kva: number; rating_kw: number; homes: number; enrolled: number; eligible: number; forecast_peak_kw: number;
  forecast_peak_time: string; loading: number; loading_high: number; feasible_kw: number; need_kwh: number;
};
export type Overview = {
  homes: number; inverter_homes: number; enrolled: number; eligible: number; flexible_kw: number; flexible_kwh: number; battery_kwh: number;
  transformers: TransformerRow[]; transformer_kva: number; local_solar_kwp: number; need: Need; homes_map: MapHome[]; evidence: string;
  outlook: { asked: number; eligible: number; expected_kwh: number; still_short: Open; effect: Effect; grid: Grid | null } | null;
  past_events: { day: number; date: string; window: [string, string]; drivers: string[]; requested_kwh: number; asked: number; took_part: number; delivered_kwh: number }[];
};
export type Scores = { mae: number; rmse: number; evening_mae?: number };
export type ForecastView = {
  times: string[]; demand: { p10: Nums; p50: Nums; p90: Nums }; solar: { p50: Nums; low: Nums; high: Nums }; supply: Nums; net_load: Nums;
  firm_kw: number; wind_kw: number; wind_average_kw: number; firm_ratio: number; last_7_days_mean: Nums; temperature: Nums; actual: Nums | null; actual_supply: Nums | null;
  actual_note: string;
  metrics: {
    split: { train_days: number; validation_days: number; test_days: number; rule: string }; unit: string; method: string; transformer_method: string;
    test: Record<string, Scores>; peak_error_kw: number; peak_error_days: number; coverage_p10_p90: number; mean_evening_kw: number;
    missing_readings: number; missing_rule: string; solar: { method: string; unit: string; test: Record<string, Scores> };
  };
  method_labels: Record<string, string>; need: Need; need_high: Need; wind: { forecast_kw: number; average_kw: number; gap_kwh: number; gap_kwh_with_average_wind: number }; many_neighbourhoods?: { coverage: number; neighbourhoods: number; result: string } | null; transformers: { transformer: number; p10: Nums; p50: Nums; p90: Nums }[]; rating_kw: number;
};
export type FleetRow = {
  id: string; transformer: number; phase: string | null; enrolled: boolean; has_inverter: boolean; opted_out: boolean; chemistry: string | null; nominal_kwh: number | null;
  soc: number | null; soh: number | null; backed_kw: number | null; circuit_kw: number | null; inverter_kw: number | null; reserve: number | null;
  reading_age_min: number | null; quality: number | null; route: string | null; sensing: string; events_7d: number; events_total: number;
  days_since_event: number | null; eligible: boolean; feasible_kw: number | null; feasible_kwh: number | null; minutes: number | null;
  reason_codes: string[]; reason: string; grid_reason: string | null; plan: string | null; plan_reason: string | null;
};
export type Policy = Record<string, number>;
export type FleetView = { rows: FleetRow[]; window: [string, string]; policy: Policy; chemistry: Record<string, { label: string; max_event_depth: number; basis: Record<string, string> }> };
/** One battery, by the check's own arithmetic: what it reads, where it could end, and what it must keep. Shares of a full battery. */
export type Projection = { reading: number; error: number; low: number; use: number; end: number; floor: number; floor_from: string; margin: number };
export type JourneyStep = { state: string; phase: "planning" | "start" | "event"; time: string; passed: boolean; text: string };
export type Journey = { state: string; codes: string[]; at_planning: Projection | null; at_start: Projection | null; steps: JourneyStep[]; explanation: string };
export type Decision = {
  id: string; transformer: number; status: "selected" | "standby" | "refused" | "excluded" | "held_back"; codes: string[]; reason: string; feasible_kw: number | null;
  feasible_kwh: number | null; minutes: number | null; power_binding: string | null; energy_binding: string | null; score: number | null;
  score_parts: Record<string, number> | null; slot: { start: string; end: string; start_block: number; blocks: number; planned_kwh: number; planned_kw: number } | null;
  precheck?: Projection; close_to_reserve?: boolean;
};
export type HomeView = {
  id: string; transformer: number; phase: string | null; enrolled: boolean; opted_out: boolean; medical: boolean; available: boolean; route: string | null; sensing: string;
  language: string; fields: { name: string; value: string | number | null; unit: string; evidence: string }[]; eligible: boolean;
  reasons: { code: string; text: string }[]; feasible: Record<string, number | string> | null; backup_hours_now: number | null; past_events: string[];
  decision: Decision | null;
  outcome: null | { status: string; detail: string; delivered_kwh: number; soc_start: number | null; soc_end: number | null; soc: Nums; soc_without: Nums | null; reserve: number | null; journey: Journey | null };
};
export type Alternative = { rule: Rule; label: string; current: boolean; selected: number; held_back: number; planned_kwh: number; expected_kwh: number; expected_unserved_kwh: number; asked_again_this_week: number };
export type PlanSummary = Record<"requested_kwh" | "requested_peak_kw" | "feasible_kwh" | "feasible_kw" | "planned_kwh" | "planned_peak_kw" | "expected_kwh" | "expected_unserved_kwh" | "selected" | "refused" | "eligible" | "enrolled" | "homes" | "held_back", number>;
export type EventData = {
  id: string; operator: string; note: string; state: EventState; source: string; rule: Rule; rule_label: string; rebound_aware: boolean; quantile: string;
  need: Need; summary: PlanSummary; still_short: Open; open_after_answers: Open | null; short_even_if_all_say_yes: Short; effect: Effect; repeated_requests: number; curves: { times: string[]; requested: Nums; planned: Nums; expected: Nums }; decisions: Decision[];
  excluded_by_reason: { code: string; label: string; count: number; example: string }[]; alternatives: Alternative[];
  safety: { version: string; rules_per_home: number; checked: number; approved: number; refused: number }; replies: Record<string, Reply>;
  price_book: string; estop_block: number | null; grid: Grid | null;
};
export type EventView = { event: EventData | null; need?: Need; estop: boolean };
export type Reply = "accepted" | "declined" | "no_answer";
export type Message = { household_id: string; channel: string; direction: string; block: number; language: string; text: string; status: string; reply: string | null; time: string; english: string | null };
export type MessagesView = { messages: Message[]; sent_for_real: number; replies: Record<string, Reply>; note: string };
export type RunMetrics = Record<string, number> & { new_peak_created: boolean; transformers: { transformer: number; rating_kw: number; peak_kw_without: number; peak_kw_with: number; minutes_over_without: number; minutes_over_with: number; reduction_kw_mean: number; rebound_kw_max: number }[] };
export type OutcomeRow = { id: string; transformer: number; status: string; detail: string; start: string; planned_end: string; end: string | null; planned_kwh: number; delivered_kwh: number; soc_start: number | null; soc_end: number | null; reserve: number | null; breach: boolean } & Partial<Journey>;
export type Results = {
  times: string[]; without: Nums; with: Nums; supply: Nums; worst_transformer: { number: number; without: Nums; with: Nums; rating_kw: number };
  delivered_kw: Nums; requested_kw: Nums; expected_kw: Nums; extra_recharge_kw: Nums; metrics: RunMetrics; still_short: Short; refill_adds: null | { kwh: number; time: string; short_kw_without: number; short_kw_with: number }; outcomes: OutcomeRow[];
  window: [string, string]; window_blocks: [number, number]; fairness: Record<string, number>;
};
export type Network = { level: string; solver: string; limit_v?: number; declared_v?: number; assumptions: string[]; rows: Record<string, number | string | null>[]; evidence: string; note: string;
  busiest_phase: { times: string[]; without: (number | null)[]; with: (number | null)[]; minutes_over_without: number; minutes_over_with: number; new_over: number; relieved: number; worse_while_over: number; not_solved: number } | null;
  phases: (Minutes & { phase: string; homes: number; took_part: number; without: (number | null)[]; with: (number | null)[]; peak_without: number; peak_with: number; level: Level })[];
  transformers: { count: number; over_without: number; over_with: number; longer: number; shorter: number; minutes_without: number; minutes_with: number; new_over: number; worse_while_over: number };
  summary: string; phases_checked: boolean; missing: string[] };
export type SettleRow = { household_id: string; transformer: number; status: string; reply: string; detail: string; start_block: number; end_block: number | null; planned_kwh: number; delivered_kwh: number; measured_kwh: number | null; payable_kwh: number | null; overrun_kwh: number; battery_kwh: number; recharge_kwh: number; soc_start: number | null; soc_end: number | null; reserve_soc: number | null; reserve_breach: boolean; backup_hours_after: number | null; credit_inr: number | null; extra_bill_inr: number | null; wear_inr: number | null; household_net_inr: number | null };
export type Party = "operator" | "households" | "combined";
/** The published money. Every amount is rounded once, on the server, to the paisa. `transfer` lines move money between the parties and cancel. */
export type Accounts = {
  version: string; status: string; rounding: string; boundary: string; other_prices: { key: string; label: string; value: string; basis: string }[]; lines: { key: string; label: string; kind: "outside" | "transfer"; amounts: Partial<Record<Party, number | null>> }[];
  net: Record<Party, number | null>; check: { operator_plus_households: number | null; combined: number | null; equal: boolean | null }; operator_without_bills: number | null;
  resources: { evening_kwh_off_the_grid: number; refill_kwh: number; extra_kwh: number; wear_inr: number | null };
  homes: { household_id: string; credit_inr: number | null; extra_bill_inr: number | null; wear_inr: number | null; net_inr: number | null }[];
};
export type Lessons = { worked: string[]; did_not: string[]; untested: string[] };
export type Settlement = {
  evidence: string; unit: string; energy: Record<string, number>; participation: Record<string, number>;
  measurement: { credit_method: string; reference: string; circuit_reading_kwh: number; smart_meter_baseline_kwh: number; simulated_truth_kwh: number; smart_meter_error_kwh: number; note: string };
  value: { price_book: { name: string; basis: Record<string, string> } & Record<string, unknown>; status: string }; accounts: Accounts;
  rows: SettleRow[]; price_key: string; event_id: string;
};
export type AuditEntry = { seq: number; sim_time: string; actor: string; action: string; detail: Record<string, unknown>; prev_hash: string; hash: string };
export type Report = { title: string; label: string; scenario: string; seed: number; engine: string; product: string; grid_check: string | null; safety: string; config_hash: string; date: string; content_sha256: string; audit: { entries: AuditEntry[]; head: string; count: number; verified: boolean; first_bad: number | null; note: string } };
export type CostCase = { capex_inr: number; opex_inr_year: number; cost_inr_year: number; energy_value_inr_year: number; wear_inr_year: number; net_without_capacity_inr_year: number; break_even_capacity_inr_per_kw_year: number | null; net_with_capacity_inr_year: number | null };
export type PriceLine = { key: string; label: string; unit: string; low: number; base: number; high: number; basis: string; source: string; per: string };
export type Economics = {
  evidence: string; inputs: Record<string, number>; yearly_lines: PriceLine[]; basis: string;
  tiers: Record<string, { label: string; measures: string; usable_today: boolean; cases: Record<"pessimistic" | "base" | "optimistic", CostCase>; lines: PriceLine[] }>;
  reference_capacity_values: { label: string; inr_per_kw_year: number; note: string }[]; deck_claim: Record<string, string>;
};
export type ScaleRow = Record<string, number | string | boolean | [string, string]> & { key: ScenarioKey; title: string; homes: number; transformers: number; needed: boolean };
export type Interval = { mean: number; low: number; high: number; n: number };
export type Verdict = { id: string; claim: string; rule: string; result: "PASS" | "FAIL"; values: Record<string, unknown> };
export type ArmSummary = { label: string; asked: number; started: number; delivered_kwh: number; gap_reduction_share: number; peak_reduction_share_on_event_days: number | null; mean_rebound_kw: number | null; reserve_breaches: number; starts_over_event_depth: number; starts_over_battery_rate: number; max_depth: number; harm_home_hours: number; backup_short_home_hours: number; backup_gain_home_hours: number; jain: number; new_peak_day_share: number | null; gap_reduction_kwh_per_season: Interval; net_inr_per_season: Interval };
export type Provenance = { engine: string; code_fingerprint: string; seeds: [number, number, number]; season_days: number };
export type Benchmark = { purpose: string; provenance: Provenance; summary: { faults: Record<string, ArmSummary>; shedding?: Record<string, ArmSummary>; cut_after_every_event?: Record<string, { harm_home_hours: number; hours_without_supply_after_events: number; seeds_with_harm: number; seeds: number }> }; verdicts: Verdict[] };
export type EvidenceView = {
  confirmatory: Benchmark | null; development: Benchmark | null;
  sensitivity: null | { provenance: Provenance; cases: Record<string, { started: number; gap_reduction_share: number; reserve_breaches: number; reserve_breach_rate: number; harm_home_hours: number; mean_rebound_kw: number }> };
  conditions: null | { provenance: Provenance; conditions: {
    note: string; shortage_due_to_weak_wind: number; homes_with_a_battery: Record<string, { shortage_covered: number }>;
    length_of_the_shortage: Record<string, { evenings: number; shortage_covered: number }>;
    battery_type: Record<string, { starts: number; kwh_per_start: number; refill_per_kwh_given: number }>;
  } };
  circuit_limit: null | { label: string; old_overstatement_factor: number; rows: Record<string, { events: number; delivered_kwh: number; kwh_per_event: number; events_above_the_backed_up_load: number }> };
};
export type Interface = { key: string; name: string; status: string; what_it_does: string; what_it_cannot_do: string; source: string };
export type Showcase = {
  first_block: number; times: string[]; without: Nums; with: Nums; supply: Nums; delivered_kw: Nums; rating_kw: number; window_blocks: [number, number];
  homes: { id: string; kind: HomeKind; reply: Reply | null; on_battery: [number, number] | null; recharging: [number, number] | null }[]; metrics: RunMetrics;
  average: null | { gap_covered: number; neighbourhoods: number; days: number; purpose: string; homes_ran: number; backup_lost_home_hours: number; backup_short_without_home_hours: number; two_hour_cut: { backup_lost_home_hours: number; home_hours: number; neighbourhoods_with_loss: number; neighbourhoods: number }; claims_held: number; claims: number };
  seed: number; asked: number; all_said_yes: boolean; chance_all_say_yes: number; evenings: Evenings | null;
};
type Group = { evenings: number; short: number; shortage_kwh: number; largest_shortage_kwh: number };
/** All evenings that were run, also those on which the forecast asked for no event. */
export type AllEvenings = {
  with_event: Group; without_event: Group; missed_but_planned_for_high_demand: number; median_cut_on_short_evenings_kwh: number; share_of_all_shortage_cut: number;
  street_above_high_end: number; phase_above_high_end: number; completed_runs: number; gave_more_than_highest_likely: number;
};
/** The evenings the middle forecast calls quiet, planned for the high end of demand all the same. */
export type HighDemand = {
  evenings: number; short: number; shortage_kwh: number; shortage_cut_kwh: number; median_cut_on_short_evenings_kwh: number; shortage_grew: number[]; shortage_grew_and_warned: number; asked: number; started: number;
  combined_net_inr: number; not_short: { evenings: number; asked: number; combined_net_inr: number };
};
/** One evening in one row, measured the same way for all of them. */
export type EveningRow = {
  seed: number; event: boolean; window_blocks: [number, number]; homes: number; enrolled: number; eligible: number; held_back: number; asked: number; requested_kwh: number; feasible_kwh: number;
  planned_kwh: number; expected_kwh: number; grid_status: string; started: number; completed: number; protective_stops: number; delivered_kwh: number; delivered_share: number | null; shortage_kwh: number;
  shortage_cut_kwh: number; shortage_covered: number | null; peak_kw_without: number; peak_kw_with: number; refill_kwh: number; rebound_kw_max: number; backup_harm_h: number; reserve_breaches: number;
  operator_net_inr: number; households_net_inr: number; combined_net_inr: number; phase_minutes_without: number; phase_minutes_with: number; phase_new_over_minutes: number; phase_worse_minutes: number;
  phase_peak_without: number; phase_peak_with: number;
};
type Spread = { min: number; p10: number; p25: number; median: number; p75: number; p90: number; max: number; n: number };
type Totals = { delivered_kwh: number; shortage_cut_kwh: number; phase_new_over_minutes: number; phase_worse_minutes: number; asked: number; started: number; combined_net_inr: number };
export type Evenings = {
  label: string; protocol: string; seeds: [number, number]; evenings: number; population: number; nobody_asked: number; refused_by_grid_check: number; median: number; favourable_kept: boolean;
  chosen: Record<EveningKey, { row: EveningRow; places: Partial<Record<keyof EveningRow, number>> }>; titles: Record<EveningKey, { title: string; text: string }>;
  spread: Partial<Record<keyof EveningRow, Spread>>; better_than_favourable: number; nobody_started: number; made_worse: number; settled: number;
  relieved: Record<EveningKey, Record<string, number>>; all: AllEvenings | null; high_demand: HighDemand | null;
  quiet: null | Record<"high_end_short" | "high_end_clear", { evenings: number; short: number }>;
  totals: { with_grid_check: Totals; without_grid_check: Totals };
};

export class ApiError extends Error {
  constructor(message: string, readonly code: string, readonly status: number) { super(message); }
}

/** One demo per browser tab: two windows do not disturb each other, and a reload keeps your place. */
export function sessionId(): string {
  const key = "urjasetu-vpp-session";
  let v = sessionStorage.getItem(key);
  if (!v) {
    v = `web-${Array.from(crypto.getRandomValues(new Uint8Array(9)), (b) => b.toString(16).padStart(2, "0")).join("")}`;
    sessionStorage.setItem(key, v);
  }
  return v;
}

type Detail = string | { loc?: (string | number)[]; msg?: string }[];
const FIELD: Record<string, string> = { target_kw: "Target", minutes: "Length", start_block: "Start", operator: "Operator name", note: "Note", evening_inr_per_kwh: "Evening price", recharge_inr_per_kwh: "Refill price", retail_inr_per_kwh: "Household tariff", delivery_loss: "Network loss", credit_inr_per_event: "Credit per event", credit_inr_per_kwh: "Credit per kWh", seed: "Seed" };

function explain(detail: Detail | undefined, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0]) {
    const d = detail[0], name = String(d.loc?.[d.loc.length - 1] ?? "");
    return `${FIELD[name] ?? "One value"}: ${(d.msg ?? "not valid").replace(/^Input/, "it")}.`;
  }
  return `The server answered with an error (${status}).`;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`/api/vpp${path}`, { ...init, headers: { "Content-Type": "application/json", "X-Demo-Session": sessionId(), ...init?.headers } });
  } catch {
    throw new ApiError("The UrjaSetu server is not answering. Check that it is running, then try again.", "offline", 0);
  }
  const body = await r.json().catch(() => null) as (Envelope<T> & { detail?: Detail; code?: string }) | null;
  if (!r.ok || !body) throw new ApiError(explain(body?.detail, r.status), body?.code ?? "http_error", r.status);
  return body.data;
}
export const get = <T,>(path: string) => call<T>(path);
export const post = <T,>(path: string, body: unknown = {}) => call<T>(path, { method: "POST", body: JSON.stringify(body) });

/** Downloads go through fetch so that they carry this tab's session. */
export async function download(path: string, name: string): Promise<void> {
  const r = await fetch(`/api/vpp${path}`, { headers: { "X-Demo-Session": sessionId() } });
  if (!r.ok) throw new ApiError("The file could not be prepared. Settle the event first.", "download", r.status);
  const url = URL.createObjectURL(await r.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
