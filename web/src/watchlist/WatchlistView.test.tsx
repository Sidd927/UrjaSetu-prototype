import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { stubFetch } from "../test/fixtures";
import { comparisonText, headlineText, JOURNEY, WatchlistView } from "./WatchlistView";
import type { Card, Flex4Bundle, Flex4Results, MethodRow } from "./watchlistApi";

// Hand-built test data, not engine output.
const NOT_ISSUED = "NOT ISSUED: decision support only. Not integrated with any utility system.";
const card = (rank: number, id: string, action = "rebalance"): Card => ({
  rank, id, feeder: "SYN-F1", area: "dense_li", kva: 100, customers: 210,
  archetype: "Urban LT distribution box (MMC:MSC/DB/01/2018): 2 outgoing circuits, single-pole MCCB 90 A per circuit-phase",
  horizon: "30 days: days 90-119 from 00:00 IST on day 90", p_event: 0.9, p_any: 0.95, consequence_gap_cih: 420,
  loading: { phase_p95_of_full_load: 0.97, peak_period_phase_of_full_load: 0.9, circuit_phase_peak_of_mccb: 1.12, mccb_headroom_a: -10.8, full_load_headroom_a: 13 },
  gap_exposure: 0.6, restorations_30d: 12,
  data: { confidence: "High", metered: true, valid_share: 0.98, lag_days: 0, reading_age_days: 40, recorded_complaints_90d: 31 },
  reasons: ["CIRCUIT_NEAR_SETTING: estimated circuit-phase peak 112% of its MCCB setting", "TWIN: 58 of 64 replays had a gap-window protection operation"],
  recommended: { action, note: "circuit-phase at 112% of setting", receiver: null, share_moved: 0, link_km: 0, estimated_cost: 8000,
    capex_proposed: 0, lead_days: [3, 7], expected_avoided_gap_cih: 300, feasibility: "feasible on the estimate" },
  status: NOT_ISSUED,
});
const row = (method: string, kind: string, avoided: number): MethodRow => ({
  method, label: `${method} label`, kind, p_at_k: 0.5, recall_at_k: 0.4, missed_critical: 1, false_alerts: 6, avoided_gap_cih: avoided,
  avoided_all_cih: avoided - 50, spend_visits: 30000, spend_corrective: 40000, deferred: 0, capex_proposed: 0, harmed_dts: 0,
  receiver_harm: 0, transfers_executed: 0, mix: {},
});

function makeBundle(): Flex4Bundle {
  return {
    label: "SIMULATED - synthetic subdivision", simulated: true, status: NOT_ISSUED,
    provenance: { run_id: "d65d80d53327", report_version: "flex4-report-1", seed: 965001, seed_purpose: "demo", inputs: {},
      versions: { engine: "flex-4.0", protocol: "protocol-v4", code_fingerprint: "0123456789abcdef" }, git_commit: "c2e53e1aaaaaaaaa",
      git_dirty: false, computed_at_utc: "2026-12-23T08:00:00Z", time_zone: "IST (UTC+05:30)", interval: "15 min",
      protection_archetype: "urban LT distribution box", ranking_action_version: "flex-4.0", budget: 300000, k: 12, metric_definitions: {},
      cache: "computed for this request" },
    step1_area: { subdivision: "SYN-SUBDIV-965001", seed: 965001, purpose: "demo", feeders: 6, dts: 120, decision_time: "00:00 IST on day 90", horizon_days: 30, note: "A synthetic urban subdivision." },
    step2_gap_context: { window: "days 62-89", gap_days_28d: 20, gap_hours_28d: 70, mean_gap_hours_per_day: 2.5,
      share_of_days_with_gap_by_hour: Array.from({ length: 24 }, (_, h) => (h >= 18 && h <= 21 ? 0.7 : 0)), peak_deficit_share_of_demand: 0.08,
      curtailment_days_28d: 9, roster: { exempt_feeder: "SYN-F3", order: ["SYN-F1"], rule: "Synthetic roster rule." },
      feeders: [{ feeder: "SYN-F1", exempt: false, shed_events_28d: 4, shed_hours_28d: 8, restorations_28d: 4, w_ext_hours_28d: 80 }],
      caveat: "A system-level renewable gap does not mean that a given DT is overloaded." },
    step3_population: { dts: 120, feeders: [{ feeder: "SYN-F1", dts: 20, dominant_area: "dense_li", metered: 16, mean_valid_share_28d: 0.8, exempt: false }],
      completeness: { data_variant: "D0", metered_share: 0.8, registered_missing_share: 0, lag_days: 0, mean_valid_share_28d_metered: 0.98,
        readings_older_than_90d: 18, confidence_counts: { High: 80, Medium: 30, Low: 10 } } },
    step4_watchlist: [card(1, "SYN-F1-DT03"), card(2, "SYN-F2-DT11", "tie")],
    step7_actions: [{ action: "rebalance", label: "Phase / circuit rebalancing", prerequisites: "A circuit-phase at >= 90% of its MCCB setting", who: "Line staff",
      time: "3-7 days (A)", cost: "Rs 8,000 (A)", electrical_change: "Moves customers between phases", failure: "Does nothing when every phase is overloaded" },
      { action: "tie", label: "Load transfer over an existing LT tie", prerequisites: "Receiver check", who: "Section engineer", time: "2-5 days (A)", cost: "Rs 5,000 (A)",
        electrical_change: "Moves part of a circuit", failure: "Receiver estimate can be wrong" }],
    step8_budget: { k: 12, budget: 300000, visit_cost: 2500, rule: "Visit first the DTs with the largest expected avoided gap CIH.",
      plan: [{ visit: 1, day: 90, id: "SYN-F1-DT03", predicted_action: "rebalance", predicted_cost: 8000, within_budget: true, cumulative_predicted_spend: 8000, expected_avoided_gap_cih: 300 }] },
    step9_comparison: [row("H", "transparent", 900), row("Q", "transparent", 400), row("U", "urjasetu", 950), row("O-benefit", "oracle", 1200)],
    outcome_label: "SIMULATED OUTCOME: hindsight from the synthetic truth, which no method saw",
    step10_simulation: { records: [{ dt: "SYN-F1-DT03", rank: 1, visit_day: 90, action: "rebalance", executed: true, deferred: false, cost: 8000, deferred_cost: 0,
      capex_proposed: 0, lead_days: 4, effective_in_horizon: true, receiver: null, share: 0, note: "circuit-phase at 110% of setting" }],
      per_dt: [{ id: "SYN-F1-DT03", no_action_gap_cih: 400, with_plan_gap_cih: 120, no_action_events: 9, with_plan_events: 3, no_action_hours_over_100pc: 5, with_plan_hours_over_100pc: 1 }] },
    step11_outcomes: { no_action: { gap_cih: 3000, all_cih: 4000, events: 80, unserved_kwh: 900, dts_with_gap_event: 18, critical_dts: 9 },
      urjasetu: { avoided_gap_cih: 950, avoided_all_cih: 900, avoided_events: 30, avoided_unserved_kwh: 300, harmed_dts: 0, transfers_executed: 1,
        receiver_harm: 0, spend_visits: 30000, spend_corrective: 40000, capex_proposed: 0, deferred_cost: 0, deferred: 0, planned_cih: 50, mix: {} } },
    step12_adverse: { false_alerts: [{ id: "SYN-F4-DT02", rank: 7, p_event: 0.8, confidence: "High", reasons: ["CIRCUIT_NEAR_SETTING: 96%"] }],
      missed_critical: [{ id: "SYN-F5-DT09", rank: 15, no_action_gap_cih: 168, p_event: 0.5, metered: true, confidence: "High", recorded_complaints_90d: 24 }],
      harmed_dts: [], receivers_with_more_operations: [], note: "The registered holdout result decides the claim." },
  };
}

const RESULTS: Flex4Results = {
  label: "SIMULATED", purpose: "holdout", versions: { engine: "flex-4.0", code_fingerprint: "0123456789abcdef" }, run: {},
  gate: { verdicts: { "G-R1": "FAIL", "G-R4": "PASS", "G-O1": "INCONCLUSIVE" }, claim: "FAIL",
    classification: { label: "not supported: the best transparent method is the honest recommendation",
      best_transparent_ranking: "H", best_transparent_outcome: "H" } },
  headline: { contexts: { "primary/D0": { seeds: 60, prevalence: 0.16, p_at_12: { U: 0.9, H: 0.95 }, avoided_gap_cih: { U: 1000, H: 1010 } } } },
  source: { run_dir: "runs/flex4/x", manifest_sha256: "ab".repeat(32) },
};

describe("WatchlistView", () => {
  it("walks the 13-step journey with SIMULATED and NOT ISSUED labels and shows the registered failure", async () => {
    const posts: string[] = [];
    let devCalls = 0;
    vi.stubGlobal("fetch", stubFetch({
      "/api/flex4/meta": { label: "SIMULATED", versions: {}, status: NOT_ISSUED, methods: [], actions: [], metric_definitions: {}, data_variants: {},
        demo_seeds: [965001, 965003], dev_seeds: [961001, 961040], defaults: { seed: 965001, k: 12, budget: 300000, data_variant: "D0" },
        horizon_days: 30, live_integrations: "none", results_available: { holdout: true, dev: false, calibration: true } },
      "/api/flex4/runs": (init?: RequestInit) => { posts.push(String(init?.body)); return makeBundle(); },
      "/api/flex4/results": RESULTS,
      "/api/flex4/dev-results": () => { devCalls++; return new Response(JSON.stringify({ title: "Not available" }), { status: 404 }); },
    }));
    render(<WatchlistView />);
    expect(await screen.findByRole("heading", { level: 1 })).toBeTruthy();
    expect(screen.getAllByText("SIMULATED").some((el) => el.classList.contains("flex-sim"))).toBe(true);
    const journey = screen.getByRole("navigation", { name: "Operator journey" });
    expect(within(journey).getAllByRole("link")).toHaveLength(13);
    expect(await screen.findByText(/Run d65d80d53327 · seed 965001/)).toBeTruthy();
    for (let i = 1; i <= 13; i++) expect(document.getElementById(`step-${i}`)).not.toBeNull();
    expect(JSON.parse(posts[0])).toEqual({ seed: 965001, k: 12, budget: 300000, data_variant: "D0" });
    // the watch-list marks every row NOT ISSUED, and the card names the archetype and the status
    expect(screen.getAllByText("NOT ISSUED").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByRole("heading", { name: "#1 · SYN-F1-DT03" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "SYN-F2-DT11" }));
    expect(screen.getByRole("heading", { name: "#2 · SYN-F2-DT11" })).toBeTruthy();
    expect(screen.getByText(/Prerequisites:/).parentElement?.textContent).toContain("Receiver check");
    // the oracle is labelled as not deployable; the outcome banner says hindsight
    expect(screen.getByText("Oracle · not deployable")).toBeTruthy();
    expect(screen.getByRole("note").textContent).toContain("SIMULATED OUTCOME");
    // the registered result is shown, including the failure
    expect(await screen.findByText("G-R1 · FAIL")).toBeTruthy();
    expect(devCalls).toBe(0);   // meta says the development summary is not published, so it is not requested
    // the claim is stated once: "Claim: not supported — the best transparent method is the honest recommendation"
    const verdictLine = document.querySelector(".gateblock .flex-verdict-line")?.textContent ?? "";
    expect(verdictLine).toBe("Claim: not supported — the best transparent method is the honest recommendation");
    // the headline names the transparent method that won and says it, not UrjaSetu, is the recommendation
    const headline = document.querySelector(".gate-headline")?.textContent ?? "";
    expect(headline).toContain("best transparent method, event history from recorded complaints (H), 95.0%");
    expect(headline).toContain("UrjaSetu 1,000; H 1,010");
    expect(headline).toContain("The honest recommendation is event history from recorded complaints (H), not UrjaSetu.");
    // changing the budget re-runs with the new budget
    fireEvent.change(screen.getByRole("combobox", { name: "Corrective budget" }), { target: { value: "0" } });
    await screen.findByText(/Run d65d80d53327/);
    expect(JSON.parse(posts.at(-1) ?? "{}")).toMatchObject({ budget: 0 });
    vi.unstubAllGlobals();
  });

  it("explains an unreachable API instead of failing silently", async () => {
    vi.stubGlobal("fetch", async () => { throw new TypeError("Failed to fetch"); });
    render(<WatchlistView />);
    expect((await screen.findByRole("alert")).textContent).toContain("Cannot reach the local API");
    vi.unstubAllGlobals();
  });

  it("words the one-subdivision comparison without claiming the gate", () => {
    const t = comparisonText([row("H", "transparent", 900), row("U", "urjasetu", 850), row("O-benefit", "oracle", 2000)]);
    expect(t).toContain("avoided 50 fewer");
    expect(t).toContain("(H, 900)");
    expect(t).toContain("One subdivision proves nothing");
    expect(JOURNEY).toHaveLength(13);
  });

  it("states the registered headline only from what the summary contains", () => {
    expect(headlineText(RESULTS)).toContain("not UrjaSetu");
    expect(headlineText({ ...RESULTS, headline: { contexts: {} } })).toBeNull();
    // a different winner for outcome is named separately; a supported claim makes no recommendation
    const split = { ...RESULTS, gate: { ...RESULTS.gate, classification: { ...RESULTS.gate.classification, best_transparent_outcome: "G" } },
      headline: { contexts: { "primary/D0": { seeds: 60, prevalence: 0.16, p_at_12: { U: 0.9, H: 0.95 }, avoided_gap_cih: { U: 1000, G: 990 } } } } };
    expect(headlineText(split)).toContain("(H) for ranking and the simple physics rule in gap windows (G) for outcome, not UrjaSetu.");
    const passed = { ...RESULTS, gate: { ...RESULTS.gate, claim: "PASS", classification: { ...RESULTS.gate.classification, label: "supported" } } };
    expect(headlineText(passed)).not.toContain("recommendation");
  });
});
