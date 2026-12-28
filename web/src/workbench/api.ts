// Typed client for /api/investigate (inv-1.0). Every dataset served is SYNTHETIC; nothing here sends anything anywhere.
import { describeProblem } from "../api";

export type Evidence = "REAL PUBLIC DATA" | "DERIVED FROM REAL PUBLIC DATA" | "SYNTHETIC" | "ASSUMED" | "PROPOSED" | "UNVERIFIED";
export type Status = "INVESTIGATE" | "WATCH" | "NO_RECENT" | "ABSTAIN";
export type Code = { code: string; label: string; detail: string; ordering: boolean | null; next_step: string | null };

export type Features = {
  days: number; observed_days: number; trusted_share: number; stale: boolean; offline_hours: number;
  conflict_hours: number; duplicate_hours: number; implausible_hours: number; stuck_days: number;
  n_sustained: number; sustained_min: number; n_lower_bound: number; n_brief: number; n_ambiguous: number;
  n_dropout: number; n_low_episodes: number; longest_min: number; interruption_min: number;
  evening_interruption_min: number; evening_share: number | null; low_min: number; evening_low_share: number | null;
  recent_sustained: boolean; last_sustained: string | null;
};

export type Card = {
  id: string; name: string; district: string; state: string; category: string; connection: string;
  listed_from: string | null; listed_to: string | null; listed_offline: boolean; fixture_note: string | null;
  asset_mapping: { transformer: null; feeder: null; status: string };
};

export type Review = {
  location: string; as_of: string; decision: string; decision_label: string; note: string; reviewed_at: string;
  stored: string; evidence: "PROPOSED";
};

export type QueueItem = {
  location: string; rank: number | null; status: Status; status_label: string; reasons: Code[]; caveats: Code[];
  abstentions: Code[]; features: Features; next_steps: string[]; known: string[]; unknown: string[];
  evidence_needed: string[]; card: Card; review: Review | null;
};

export type Window = { from: string; to: string; days?: number | null };
export type MethodResult = {
  method: "H" | "Hmin" | "V" | "R"; label: string; role: string; evidence: string; top: string[];
  hits: number | null; unknown: number; k: number; precision: number | null;
};
export type Comparison = {
  available: boolean; why: string | null; outcome_week: Window | null; eligible: number | null;
  outcome_known: number | null; positives: number | null; outcomes: Record<string, boolean | null> | null;
  methods: MethodResult[]; overlap_H_V: number | null; note: string | null;
  weeks: { as_of: string; eligible: number; positives: number; known: number; hits: Record<string, number | null> }[];
};
export type Times = {
  observation_period: { from: string; to: string }; as_of: string; latest_day_used: string; availability_rule: string;
  ingested_at: string; processed_at: string;
};
export type Provenance = {
  engine: string; code_fingerprint: string; dataset: string; fixture_version: string; seed: number;
  data_sha256: string; locations_sha256: string; generator: string; evidence: "SYNTHETIC";
};
export type Gate = { gate: string; verdict: string | null; mean: number | null; lo: number | null; hi: number | null };
export type Research = {
  evidence: "SYNTHETIC";
  track_s: { source: string; label: string | null; verdict: string | null; gates: Gate[]; reading: string };
  phase4: { source: string; label: string | null; precision_at_12: Record<string, number>;
    comparators: { code: string; name: string; role: string; p_at_12: number }[];
    u_minus_h: { mean: number | null; ci95: number[] | null }; reading: string };
};

export type QueueResponse = {
  evidence: "SYNTHETIC"; label: string; params: Params & { dataset: string }; times: Times;
  queue: {
    as_of: string; cut_day: number; window: Window; budget: number; in_scope: number; eligible: number;
    abstained: number; investigate: number; budget_note: string | null; items: QueueItem[]; abstentions: QueueItem[];
    hidden_by_search: number; order_method: "H";
  };
  comparison: Comparison; research: Research; provenance: Provenance;
};

export type Dataset = {
  id: string; title: string; evidence: Evidence; status: string; period: { from: string; to: string };
  locations: number | null; rows: number | null; seed: number | null; data_sha256: string | null;
  locations_sha256: string | null; note: string;
};
export type Threshold = { name: string; value: string; basis: string };
export type Meta = {
  product: string; engine: string; evidence: "SYNTHETIC"; label: string; evidence_classes: Record<Evidence, string>;
  datasets: Dataset[]; as_of_options: { as_of: string; cut_day: number; max_lookback: number; outcome: boolean }[];
  lookbacks: number[]; budget: { min: number; max: number }; sorts: string[];
  defaults: { dataset: string; as_of: string; lookback: number; budget: number; sort: string };
  filters: { category: string[]; connection: string[]; district: string[] };
  statuses: Record<Status, string>; reasons: Record<string, string>; caveats: Record<string, string>;
  abstentions: Record<string, { label: string; next_step: string }>; classification_rules: Record<string, string>;
  thresholds: Threshold[]; decisions: Record<string, string>;
  methods: Record<string, { label: string; role: string; evidence: string }>;
  product_decision: { track_s_state: string; track_p_state: string; code: string; product: string; meaning: string;
    next_step: string; source: string; track_p_published: boolean };
  research: Research; limitations: string[]; never_claimed: string[]; integrations: string; provenance: Provenance;
};

export type CoverageDay = { day: string; state: string; trusted_share: number; in_window: boolean; no_supply_min: number;
  low_min: number; flags: string[] };
export type CoverageRow = { location: string; name: string; district: string; category: string; connection: string;
  days: CoverageDay[]; window_trusted_share: number; parse: Record<string, number> };
export type Coverage = { evidence: "SYNTHETIC"; days: string[]; window: Window; states: string[]; rows: CoverageRow[];
  file: Record<string, number>; times: Times; provenance: Provenance };

export type Episode = {
  kind: "SUSTAINED" | "BRIEF" | "AMBIGUOUS" | "DROPOUT" | "LOW_VOLTAGE"; minutes: number; confidence: string;
  open_start: boolean; open_end: boolean; bridged_min: number; evening_minutes: number; start: string; end: string;
  day: string; rule: string; start_minute: number; min_v?: number; mean_v?: number;
};
export type LocationDay = { day: string; trusted_share: number; suspect_min: number; no_supply_min: number; low_min: number;
  counts: Record<string, number> };
export type LocationDetail = {
  evidence: "SYNTHETIC"; card: Card; features: Features; abstentions: Code[]; reasons: Code[]; caveats: Code[];
  days: LocationDay[]; episodes: Episode[]; parse: Record<string, number>; review: Review | null; known: string[];
  unknown: string[]; evidence_needed: string[]; times: Times;
};
export type DayTrace = {
  evidence: "SYNTHETIC"; location: string; day: string; unit: "V"; values: (number | null)[]; classes: string;
  class_legend: Record<string, string>; hour_flags: string[][]; episodes: Episode[];
};

export type Params = {
  as_of: string; lookback: number; budget: number; category: string | null; connection: string | null;
  district: string | null; q: string | null; sort: string;
};

const BASE = "/api/investigate";

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) { super(message); this.status = status; this.code = code; }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(BASE + path, { headers: { Accept: "application/json", ...(init?.body ? { "Content-Type": "application/json" } : {}) }, ...init });
  } catch {
    throw new ApiError(0, "network", "The local server did not answer. Start it with `make serve` and reload.");
  }
  if (!r.ok) {
    let body: unknown = null;
    try { body = await r.json(); } catch { /* not JSON */ }
    const b = (body ?? {}) as { code?: string };
    throw new ApiError(r.status, b.code ?? "http_error", body ? describeProblem(body) : `Request failed (${r.status})`);
  }
  return (await r.json()) as T;
}

export function query(p: Partial<Params>, extra: Record<string, string> = {}): string {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(p)) if (v !== null && v !== undefined && v !== "") s.set(k, String(v));
  for (const [k, v] of Object.entries(extra)) s.set(k, v);
  const out = s.toString();
  return out ? `?${out}` : "";
}

export const workbenchApi = {
  meta: () => call<Meta>("/meta"),
  queue: (p: Params) => call<QueueResponse>(`/queue${query(p)}`),
  coverage: (p: Params) => call<Coverage>(`/coverage${query({ as_of: p.as_of, lookback: p.lookback, category: p.category, connection: p.connection, district: p.district })}`),
  location: (id: string, p: Params) => call<LocationDetail>(`/locations/${encodeURIComponent(id)}${query({ as_of: p.as_of, lookback: p.lookback })}`),
  day: (id: string, day: string, p: Params) => call<DayTrace>(`/locations/${encodeURIComponent(id)}/days/${day}${query({ as_of: p.as_of })}`),
  review: (body: { location: string; as_of: string; decision: string; note: string }) =>
    call<Review>("/reviews", { method: "POST", body: JSON.stringify(body) }),
  reset: () => call<{ cleared_reviews: number; defaults: Meta["defaults"] }>("/reset", { method: "POST" }),
  reportUrl: (p: Params, format: "json" | "csv") => `${BASE}/report${query(p, { format })}`,
};
