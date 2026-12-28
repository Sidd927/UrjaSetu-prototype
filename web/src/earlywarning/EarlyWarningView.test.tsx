import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { stubFetch } from "../test/fixtures";
import { comparisonText, E2_LIMIT, e2Text, EarlyWarningView, JOURNEY, outcomeText, STATUS_LADDER } from "./EarlyWarningView";
import type { CompareRow, DIMeta, DIReport, DIResults, FullGateRow, ListCard } from "./earlyWarningApi";

// Hand-built test data, not engine output.
const STATUS = { recommendation: "PROPOSED", simulated_action: "none", authorised_action: "none", completed_field_action: "none" };
const INSPECT = "PROPOSED: check the LT supply serving the premises, including the DT loading, LT fuses and joints, and voltage at the DT and the premises";
const card = (rank: number, location: string, interruption: boolean): ListCard => ({
  rank, location, area: "urban", region: "MH", p_event_next_week: 0.42, band_p10_p90: [0.3, 0.55], flags: [], confidence: "normal",
  reason_codes: ["LOW_VOLTAGE", "EVENING_HISTORY"],
  history_known_at_as_of: { evening_rate_84d_per_week: 0.5, allhours_rate_28d_per_week: 1.2, days_since_last_evening_interruption: 35 },
  trend: { low_voltage_share_7d: 0.12, low_voltage_share_change: 0.08, evening_voltage_change_v: -6.5, brief_interruptions_7d_per_week: 3, brief_change_per_week: 2 },
  data_quality: { observed_days_share_7d: 1, days_since_last_reading: 0, evening_coverage_84d: 0.95 },
  h_star_rank: rank + 4, m_rank: rank, suggested_inspection: INSPECT, status: "PROPOSED",
  retrospective_outcome: { label_known: true, evening_interruption: interruption, severe: false, first_event_hours_after_as_of: interruption ? 66 : null },
});
const row = (method: string, kind: string, p: number): CompareRow => ({
  method, label: `${method} label`, kind, p_at_k: p, recall: 0.3, false_alerts_per_100: 4, severe_recall: 0.3,
  lead_h: { n: 10, median: 70, p10: 20, p90: 140, share_ge48: 0.6 }, earliness_weeks: { n: 10, mean: 0.2, share_ge1: 0.2 },
  visits_per_finding: 1 / p, bss: method === "M" ? 0.04 : null,
});

function makeReport(): DIReport {
  return {
    label: "SYNTHETIC - known-truth world", evidence_class: "SYNTHETIC", status: STATUS,
    provenance: { run_id: "ba0e6545b936", engine: "di-5.0", protocol: "protocol-v5", world: "world-v5.0", code_fingerprint: "0123456789abcdef",
      config_hash: "fedcba9876543210", seed: 975001, world_type: "I", dataset: "SYN-975001",
      unit: "synthetic monitored premise (not a DT, feeder or real customer)", horizon: "the week after as_of: Monday 00:00 to Sunday 24:00",
      as_of: "SYN-day-574 (Monday 00:00)", latest_usable_day: "SYN-day-572", latency_days: 1, seconds: 1.3, computed_at_utc: "2026-12-23T18:00:00Z",
      cache: "computed for this request" },
    week: { week: 82, eligible: 120, quiet: 40, budget_k: 6, new_problem_list_size: 2, full_list_size: 6, deferred_to_history: false,
      calibration_degraded: false, trailing_window_weeks: 13, trailing_tp_m: 30, trailing_tp_h_star: 22, h_star: "H-LR", policy: "M list" },
    excluded: { STALE: 3, INCOMPLETE: 2, SHORT_HISTORY: 1, MAPPING_UNCERTAIN: 4, ROSTER_PATTERN: 2 },
    excluded_examples: [{ location: "SYN-975001-012", code: "STALE" }],
    list: [card(1, "SYN-975001-003", true), card(2, "SYN-975001-017", false)],
    h_star_list: [{ rank: 1, location: "SYN-975001-090", on_system_list: false, retrospective_outcome: { label_known: false, evening_interruption: null, severe: null, first_event_hours_after_as_of: null } }],
    this_week_retrospective: { picks: 2, true_positives: 1, false_alerts: 1, unknown_outcome: 0, misses_in_quiet_set: 3, quiet_positives: 4 },
    comparison: [row("R", "no-skill control", 0.14), row("H*", "comparator (event history)", 0.3), row("M", "UrjaSetu", 0.36),
      row("system", "UrjaSetu", 0.35), row("Oracle", "upper bound (method check)", 0.8)],
    subgroups: { area: { urban: { locations: 90, positives: 180, reported: true, M: { picks_known: 100, tp: 36, p_at_k: 0.36, recall: 0.2 },
      "H*": { picks_known: 100, tp: 30, p_at_k: 0.3, recall: 0.17 }, system: { picks_known: 100, tp: 35, p_at_k: 0.35, recall: 0.19 } },
      rural: { locations: 70, positives: 12, reported: false } } },
    abstention: { rates_of_location_weeks: { STALE: 0.07 }, eligible_share: 0.75, quiet_share: 0.25, wide_band_share_q: 0.06, out_of_range_share_q: 0.06,
      wide_band_share_picks: 0.3, out_of_range_share_picks: 0.2, defer_to_history_weeks: 0.14, calibration_degraded_weeks: 0 },
    world_summary: { h_star: { new: { method: "H-LR", inner_p_at_k: {} } }, sizes: {}, defer_weeks: 0.14 },
    metric_definitions: {}, evaluation_weeks: [60, 103],
  };
}

const META: DIMeta = {
  label: "SYNTHETIC - known-truth world", real_label: "REAL PUBLIC DATA - Prayas ESMI", versions: {}, status: STATUS, methods: [],
  metric_definitions: {}, exclusion_codes: [], suggested_inspection: INSPECT, budget_share: 0.05,
  demo_seeds: [{ seed: 975001, world_type: "I" }, { seed: 975002, world_type: "N" }], dev_seeds: [971001, 971040], weeks: [60, 103],
  defaults: { seed: 975001, week: 82 }, live_integrations: "none", track_p: { status: "not run: the point-in-time fix to the ESMI minute path and the reading of the result are registered (05 Part C; P5-16, P5-17); the owner downloads ESMI v2.0 through the Dataverse guestbook (docs/phase5/12)" },
  results_available: { holdout: true, dev: false, calibration: true, track_p: false },
};

const RESULTS: DIResults = {
  label: "SYNTHETIC", purpose: "holdout", versions: { engine: "di-5.0", code_fingerprint: "0123456789abcdef" },
  headline: { label: "SYNTHETIC", verdict: "Not shown on synthetic known truth: S-1 FAIL",
    gates: { "S-1": { mean: 0.01, lo: -0.01, hi: 0.03, verdict: "FAIL" }, "S-5": { mean: 0.032, lo: 0.02, hi: 0.044, verdict: "FAIL" }, "S-6": { verdict: "PASS" } },
    world_types: { I: { worlds: 15, prevalence_new: 0.15, q_share: 0.33, p_at_k_new: { R: 0.15, "H*": 0.3, M: 0.31, system: 0.3, MG: 0.3, Oracle: 0.8 },
      h_star_choice: { new: ["H-LR"] }, defer_weeks: 0.2 } } },
  gate: { gates: { "S-5": { mean: 0.032, lo: 0.02, hi: 0.044, verdict: "FAIL",
    descriptive_no_label_null: { mean: 0.028, lo: 0.025, hi: 0.031, n: 60 }, descriptive_gate_minus_null: { mean: 0.004, lo: -0.009, hi: 0.016, n: 60 } } } },
  source: { run_dir: "runs/di/x", manifest_sha256: "ab".repeat(32) },
};
const s5 = (lo: number, hi: number, verdict = "FAIL"): FullGateRow => ({ mean: 0.03, lo: 0.02, hi: 0.04, verdict,
  descriptive_no_label_null: { mean: 0.028, lo: 0.025, hi: 0.031 }, descriptive_gate_minus_null: { mean: (lo + hi) / 2, lo, hi } });

describe("EarlyWarningView", () => {
  it("walks the 12-step journey with SYNTHETIC and PROPOSED labels, the four statuses and the registered result", async () => {
    const posts: string[] = [];
    let devCalls = 0;
    let trackCalls = 0;
    vi.stubGlobal("fetch", stubFetch({
      "/api/di/meta": META,
      "/api/di/runs": (init?: RequestInit) => { posts.push(String(init?.body)); return makeReport(); },
      "/api/di/results": RESULTS,
      "/api/di/dev-results": () => { devCalls++; return new Response(JSON.stringify({ title: "Not available" }), { status: 404 }); },
      "/api/di/track-p": () => { trackCalls++; return new Response(JSON.stringify({ title: "Not available" }), { status: 404 }); },
    }));
    render(<EarlyWarningView />);
    expect(await screen.findByRole("heading", { level: 1 })).toBeTruthy();
    expect(screen.getAllByText("SYNTHETIC").some((el) => el.classList.contains("flex-sim"))).toBe(true);
    const journey = screen.getByRole("navigation", { name: "Operator journey" });
    expect(within(journey).getAllByRole("link")).toHaveLength(12);
    expect(await screen.findByText(/Run ba0e6545b936 · seed 975001 · week 82/)).toBeTruthy();
    for (let i = 1; i <= 12; i++) expect(document.getElementById(`step-${i}`)).not.toBeNull();
    expect(JSON.parse(posts[0])).toEqual({ seed: 975001, week: 82 });
    // the evidence classes are named, including the real data that has not been run
    const legend = screen.getByRole("list", { name: "Evidence classes on this page" });
    for (const k of ["SYNTHETIC", "ASSUMED", "REAL PUBLIC DATA", "PUBLIC-DATA PROXY", "PROPOSED"]) expect(within(legend).getByText(k)).toBeTruthy();
    // every list row is PROPOSED; the card opens on selection
    const table = document.querySelector("table.watch") as HTMLElement;
    expect(within(table).getAllByText("PROPOSED")).toHaveLength(2);
    expect(screen.getByRole("heading", { name: "#1 · SYN-975001-003" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "SYN-975001-017" }));
    expect(screen.getByRole("heading", { name: "#2 · SYN-975001-017" })).toBeTruthy();
    expect(screen.getByRole("list", { name: "Reasons for SYN-975001-017" }).textContent).toContain("LOW_VOLTAGE");
    // the four statuses: proposed, and nothing simulated, authorised or done
    const ladder = screen.getByRole("list", { name: "Status of this list" });
    expect(within(ladder).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "RecommendationPROPOSED", "Simulated actionnone", "Authorised actionnone", "Completed field actionnone"]);
    expect(screen.getAllByText(INSPECT).length).toBeGreaterThanOrEqual(1);
    // the comparison names event history; the oracle and the retrospective outcome are labelled
    expect(document.getElementById("step-9")?.textContent).toContain("upper bound (method check)");
    expect(screen.getByRole("note").textContent).toContain("RETROSPECTIVE OUTCOME");
    expect(document.getElementById("step-11")?.textContent).toContain("not reported: fewer than 30 positives");
    // the registered result, including the failure; unpublished summaries are not requested
    expect(await screen.findByText("S-1 · FAIL")).toBeTruthy();
    expect(screen.getByText(/Not shown on synthetic known truth: S-1 FAIL/)).toBeTruthy();
    // S-5 stays a FAIL; erratum E2's declared reading sits under it
    expect(screen.getByText("S-5 · FAIL")).toBeTruthy();
    expect(screen.getByText(/The FAIL stands as registered\. It matches the no-label null/).textContent).toContain("statistic − null +0.004 [−0.009, +0.016]");
    expect(devCalls).toBe(0);
    expect(trackCalls).toBe(0);
    expect(screen.getByText(/registered \(05 Part C; P5-16, P5-17\); the owner downloads ESMI v2.0/)).toBeTruthy();
    // changing the week re-runs with the new week
    fireEvent.change(screen.getByRole("combobox", { name: "Week (as_of Monday 00:00)" }), { target: { value: "70" } });
    await screen.findByText(/Run ba0e6545b936/);
    expect(JSON.parse(posts.at(-1) ?? "{}")).toEqual({ seed: 975001, week: 70 });
    vi.unstubAllGlobals();
  });

  it("explains an unreachable API instead of failing silently", async () => {
    vi.stubGlobal("fetch", async () => { throw new TypeError("Failed to fetch"); });
    render(<EarlyWarningView />);
    expect((await screen.findByRole("alert")).textContent).toContain("Cannot reach the local API");
    vi.unstubAllGlobals();
  });

  it("words one world's comparison without claiming the gate", () => {
    const t = comparisonText([row("H*", "comparator (event history)", 0.3), row("system", "UrjaSetu", 0.28)], "Hall28");
    expect(t).toContain("2 fewer next-week evening interruptions per 100 inspections than event history (Hall28)");
    expect(t).toContain("One world proves nothing");
    expect(comparisonText([row("system", "UrjaSetu", 0.3)], "H84")).toBe("");
    expect(JOURNEY).toHaveLength(12);
    expect(STATUS_LADDER.map((s) => s.key)).toEqual(["recommendation", "simulated_action", "authorised_action", "completed_field_action"]);
  });

  it("states a retrospective outcome only from what is known", () => {
    expect(outcomeText({ label_known: false, evening_interruption: null, severe: null, first_event_hours_after_as_of: null })).toContain("unknown");
    expect(outcomeText({ label_known: true, evening_interruption: false, severe: false, first_event_hours_after_as_of: null })).toBe("no evening interruption");
    expect(outcomeText({ label_known: true, evening_interruption: true, severe: true, first_event_hours_after_as_of: 30.4 })).toBe("evening interruption (severe), first 30 h after as_of");
  });

  it("reads S-5 by erratum E2 without ever turning the FAIL into a PASS", () => {
    const within0 = e2Text(s5(-0.009, 0.016)) ?? "";
    expect(within0).toContain("No-label null 0.028 [0.025, 0.031]; statistic − null +0.004 [−0.009, +0.016]");
    expect(within0).toContain("The FAIL stands as registered");
    expect(within0).toContain("not evidence of leakage");
    expect(within0).not.toContain("PASS");
    expect(within0).toContain(E2_LIMIT);
    expect(E2_LIMIT).toContain("Neither S-5 nor this null can show that no input leaks");
    const above = e2Text(s5(0.004, 0.03)) ?? "";
    expect(above).toContain("possible leakage");
    expect(above).toContain("No Track P run may follow until it is explained");
    expect(above).not.toContain("not evidence of leakage");
    expect(above).not.toContain(E2_LIMIT);
    expect(e2Text(s5(-0.03, -0.004))).toContain("declared no reading for this case; the FAIL stands as registered");
    expect(e2Text(s5(-0.009, 0.016, "PASS"))).toContain("within the no-label null");
    expect(e2Text(s5(-0.009, 0.016, "PASS"))).toContain(E2_LIMIT);
    expect(e2Text({ verdict: "FAIL" })).toBeNull();
    expect(e2Text(undefined)).toBeNull();
  });
});
