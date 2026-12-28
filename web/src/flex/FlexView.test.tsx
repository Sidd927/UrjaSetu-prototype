import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { stubFetch } from "../test/fixtures";
import { FlexView, funnelRows, JOURNEY, onRuns, outcomeText, scheduleStatus } from "./FlexView";
import { ARM_LABEL, REGIME_LABEL, type ArmMetrics, type Flex2Bundle, type Flex2Results, type FunnelCounts, type Paired } from "./flexApi";

const z = (v = 0) => Array.from({ length: 96 }, () => v);
const funnel = (o: Partial<FunnelCounts> = {}): FunnelCounts => ({
  requested: 392, no_channel: 96, opted_out: 0, capped: 0, gateway_down: 0, sent: 296, delivered: 272, understood: 187,
  engaged: 53, curtail_act: 53, backup_act: 0, optout_new: 2, ...o,
});
const arm = (o: Partial<ArmMetrics> = {}): ArmMetrics => ({
  clhi_rg_k: 8270, clhi_all_k: 10327.5, critical_unserved_kwh_rg: 387, households_affected_rg: 304, overload_trips: 0,
  shed_dt_blocks_rg: 170, max_dt_loading_pct: 106, dt_blocks_over_rating: 15, curtailed_kwh: 87.4, rebound_kwh: 26.2,
  shifted_kwh: 0, battery_served_kwh: 305, critical_first_outage_blocks: 411, funnel: funnel(), homes_messaged: 296,
  charge_control_commands: 0, medical_curtailment_requests: 0, advice_days: 8,
  interruptions: { household_events: 6400, household_events_by_cause: { "utility shedding": 5100 }, household_events_touching_rg: 5500, mean_event_hours: 0.85, p90_event_hours: 1 },
  ...o,
});
const paired = (o: Partial<Paired> = {}): Paired => ({
  effect_k: 0, relative_improvement: 0, benefit_k: 0, gross_harm_k: 0, effect_all_k: 0, critical_kwh_rg_improvement: 0,
  critical_kwh_all_improvement: 0, households_helped: 0, households_harmed: 0, window_demand_reduction_pct: 1.11,
  window_demand_reduction_kwh: 84.3, kw_per_acting_home_event: 0.095, dt_max_loading_change_pct: 0,
  scheduled_shedding_identical: true, effect_inverter_k: 0, effect_no_inverter_k: 0,
  effect_by_segment_k: { LOW: 0, MIDDLE: 0, HIGHER: 0 },
  attribution: { benefit_grid_allocation_h: 0, benefit_grid_physical_h: 0, benefit_grid_other_h: 0, benefit_battery_h: 0,
    harm_grid_allocation_h: 0, harm_grid_physical_h: 0, harm_grid_other_h: 0, harm_battery_h: 0 },
  bridge: {}, ...o,
});
const trace = () => ({ dt_loading_pct: [z(80), z(85), z(70), z(90)], dt_cause: [z(0), z(3), z(0), z(0)], household_kw: z(200), curtailed_kw: z(1), rebound_kw: z(0) });

function makeBundle(over: Partial<Flex2Bundle> = {}): Flex2Bundle {
  return {
    label: "SIMULATED - synthetic households",
    provenance: { run_id: "ad2a405e8f4e", scenario: "V0_canonical_fixed_roster", config_hash: "5cc3d737bbf5135e", seed: 943001, day: 3,
      versions: { engine: "flex-2.0", advisory: "advisory-v2", shedding: "shedding-regimes-v2", economics: "flex-econ-1.1", protocol: "protocol-v2", code_fingerprint: "e3e0" },
      git_commit: "ff835abba05562dff6bc3b50f620144a1f01e6c9", git_dirty: false, computed_at_utc: "2026-12-22T01:47:32Z", cache: "computed for this request" },
    scenario: { name: "V0_canonical_fixed_roster", description: "Calibrated v2 system context", regime: "fixed_roster",
      regime_label: "Conservative operating scenario", dcl_group: "G1", n_dt: 4, homes_per_dt: 100, dt_rating_kva: 100, season_days: 30, compliance: 0.3 },
    arm_labels: {}, regime_labels: {},
    context: { day: 3, advisory_days: [3, 12], deficit_pct: z(0).map((_, i) => (i >= 72 && i < 84 ? 3 : 0)), curtail_pct: z(0),
      forecast_deficit_pct: z(1), gap_window: z(0).map((_, i) => (i >= 72 && i < 84 ? 1 : 0)), solar_pu: z(0.1), wind_pu: z(0.03), demand_pu: z(1),
      system_window: [71, 87], dt_windows: [[71, 87], [71, 87], [71, 87], [71, 87]], scheduled_shed: [z(0), z(0), z(0), z(0)], evidence: "CALIBRATED SYNTHETIC system context" },
    population: { homes: 400, inverter: 96, medical_exempt: 8, sms: 244, ivr: 59, no_channel: 97, voice_preferring: 64, critical_first_habit: 8,
      assumptions: { p_sms_delivered: 0.95, p_ivr_answered: 0.7, p_sms_understood: 0.7, p_ivr_understood: 0.85, compliance: 0.3, fatigue_per_recent_message: 0.92,
        action_fraction_min: 0.05, action_fraction_max: 0.35, full_persistence_prob: 0.7, rebound_share: 0.3, optout_base: 0.01, cap_per_week: 3, cap_per_month: 8 },
      evidence: "SYNTHETIC households" },
    advice: { messages: { curtail: "UrjaSetu (pilot advisory, voluntary): please reduce non-essential use 17:45-21:45. Reply STOP to opt out.",
      backup: "UrjaSetu (pilot advisory, voluntary): keep only essential lights on the inverter. Reply STOP to opt out.",
      combined: "UrjaSetu (pilot advisory, voluntary): both. Reply STOP to opt out.",
      combined_to_medical_exempt_home: "UrjaSetu (pilot advisory, voluntary): inverter guidance only. Reply STOP to opt out." },
      why: ["System: day-ahead forecast deficit peaks at 6.0% of demand after 17:00."], unsafe_phrases_found: [], sent_for_real: 0, note: "SIMULATED messages" },
    funnels: { curtail: { month: funnel({ requested: 3136, engaged: 316, curtail_act: 316, understood: 1175 }), day: funnel() },
      backup: { month: funnel({ curtail_act: 0, backup_act: 73 }), day: funnel({ curtail_act: 0, backup_act: 13 }) },
      combined: { month: funnel({ backup_act: 73 }), day: funnel({ backup_act: 13 }) },
      forecast_only: { month: funnel({ requested: 0, sent: 0 }), day: funnel({ requested: 0, sent: 0 }) } },
    baseline: { ...arm({ curtailed_kwh: 0, rebound_kwh: 0 }), clhi_rg_inverter_k: 0, clhi_rg_no_inverter_k: 10881, critical_unserved_kwh_rg_inverter: 0 },
    arms: { forecast_only: arm({ curtailed_kwh: 0 }), curtail: arm(), backup: arm({ curtailed_kwh: 0 }), combined: arm(), coordinated: arm() },
    paired: { forecast_only: paired({ window_demand_reduction_pct: 0 }), curtail: paired(), backup: paired({ window_demand_reduction_pct: 0 }), combined: paired(), coordinated: paired({ effect_k: -0.6 }) },
    traces: { baseline: trace(), forecast_only: trace(), curtail: trace(), backup: trace(), combined: trace(), coordinated: trace() },
    cause_names: { 0: "energised", 1: "fault", 2: "overload trip", 3: "utility shedding" },
    forecast_skill: { system: { pod: 0.89, far: 0.27, lead_hours_median: 8.5 }, advisory_targeting: {}, local: {}, note: "SYNTHETIC" },
    safety: { medical_curtailment_requests: 0, charge_control_commands_advisory_arms: 0, live_messages_sent: 0, live_device_commands: 0 },
    explanations: ["Fixed roster: the utility's shedding schedule is computed before any household acts and is identical in every arm, so advice cannot shorten a scheduled interruption."],
    ...over,
  };
}

const stat = (mean: number, lo = mean, hi = mean) => ({ mean, ci95: [lo, hi] as [number, number], min: lo, max: hi });
const RESULTS: Flex2Results = {
  label: "SIMULATED", seeds: "dev", versions: { engine: "flex-2.0" }, thresholds: {},
  hypotheses: { H1: { verdict: "FAIL" }, H5: { verdict: "PASS" }, H8: { verdict: "FAIL" } },
  results: [{ scenario_name: "V0_canonical_fixed_roster", seeds: Array.from({ length: 40 }, (_, i) => 943001 + i), regime: "fixed_roster", purpose: "dev",
    baseline: {}, invariant_failures: [], versions: { engine: "flex-2.0", code_fingerprint: "fp" },
    summary: { curtail: { n_seeds: 40, clhi_rg_k_baseline_mean: 8394.8, clhi_rg_k_arm_mean: 8394.8, improvement_k: stat(0), relative_improvement: 0,
      benefit_k_mean: 0, gross_harm_k_mean: 0, improvement_all_k: stat(0), critical_kwh_all_improvement: stat(0), window_demand_reduction_pct: stat(1.32, 1.24, 1.42),
      window_demand_reduction_kwh: stat(90), households_helped_mean: 0, households_harmed_mean: 0, households_harmed_max: 0, seeds_with_any_harm_share: 0,
      battery_side_harm_seeds_share: 0, trip_change: stat(0), scheduled_shedding_identical_all: true, identical_to_baseline_all: false, homes_messaged_mean: 290,
      advice_days_mean: 7.3, medical_curtailment_requests_total: 0, charge_control_commands_total: 0, effect_by_segment_k: {}, attribution_mean_h: paired().attribution,
      funnel_mean: funnel() } } }],
};

describe("advisory-first flex page", () => {
  it("defaults to the advisory demonstrator under the fixed roster and walks the 12-step journey", async () => {
    const posts: string[] = [];
    vi.stubGlobal("fetch", stubFetch({
      "/api/flex2/meta": { label: "SIMULATED", versions: {}, arm_labels: {}, regime_labels: {}, default_arm: "curtail", default_regime: "fixed_roster",
        scenarios: [{ name: "V0_canonical_fixed_roster", description: "canonical" }, { name: "V8_weak_dt_fixed_roster", description: "weak DTs" }],
        all_scenarios: [], dev_seeds: [943001, 943040], live_integrations: "none", results_available: { holdout: false, dev: true, calibration: true } },
      "/api/flex2/runs": (init?: RequestInit) => { posts.push(String(init?.body)); return makeBundle(); },
      "/api/flex2/results": new Response(JSON.stringify({ title: "Not available" }), { status: 404 }),
      "/api/flex2/dev-results": RESULTS,
      "/api/flex/results": { label: "SIMULATED", results: [{ scenario_name: "S0_canonical", seeds: [920001], summary: { coordinated: {
        effect_k_mean: 235.5, effect_k_ci95: [187, 287], readiness_harm_battery_seeds_positive_share: 0.125, readiness_harm_seeds_positive_share: 0.175, n_seeds: 40 } } }] },
    }));
    render(<FlexView />);
    expect(await screen.findByRole("heading", { level: 1, name: "Advisory-first neighbourhood flexibility intelligence" })).toBeTruthy();
    expect(screen.getAllByText("SIMULATED").some((el) => el.classList.contains("flex-sim"))).toBe(true);
    const journey = screen.getByRole("navigation", { name: "Operator journey" });
    expect(within(journey).getAllByRole("link")).toHaveLength(12);
    for (const [i, title] of JOURNEY.entries()) expect(await screen.findByRole("heading", { name: new RegExp(`Step ${i + 1}:\\s*${title}`) })).toBeTruthy();
    const radio = screen.getByRole("radio", { name: new RegExp(ARM_LABEL.curtail) }) as HTMLInputElement;
    expect(radio.checked).toBe(true);
    expect(screen.queryByRole("radio", { name: /Coordinated inverter charging/ })).toBeNull();
    expect(screen.getByText(new RegExp(`${REGIME_LABEL.fixed_roster}\\.`))).toBeTruthy();
    expect(JSON.parse(posts[0])).toMatchObject({ scenario: "V0_canonical_fixed_roster", seed: 943001, regime: null, compliance: null });
    expect(screen.getByText(/Household demand in the advisory windows fell 1.11%; no household's critical-load interruption changed/)).toBeTruthy();
    expect(screen.getByText(/advice cannot shorten a scheduled interruption/)).toBeTruthy();
    expect(screen.getByRole("heading", { name: /Development results \(dev seeds; exploratory\)/ })).toBeTruthy();
    expect(screen.getByText(/Protocol-v2 holdout results are not available yet/)).toBeTruthy();
    expect(await screen.findByText("17.5%")).toBeTruthy();
    expect(screen.getByText(/FAILED · battery-attributable: 12.5% of seeds/)).toBeTruthy();
    expect(screen.getByRole("heading", { name: ARM_LABEL.coordinated })).toBeTruthy();
    expect(screen.getByRole("img", { name: /advisory-first architecture/ })).toBeTruthy();
    expect(screen.getByText("ad2a405e8f4e")).toBeTruthy();
    vi.unstubAllGlobals();
  });

  it("re-runs with the hypothetical quota rule and a compliance override", async () => {
    const posts: string[] = [];
    vi.stubGlobal("fetch", stubFetch({
      "/api/flex2/meta": { label: "SIMULATED", versions: {}, arm_labels: {}, regime_labels: {}, default_arm: "curtail", default_regime: "fixed_roster",
        scenarios: [{ name: "V0_canonical_fixed_roster", description: "canonical" }], all_scenarios: [], dev_seeds: [943001, 943040],
        live_integrations: "none", results_available: { holdout: false, dev: false, calibration: false } },
      "/api/flex2/runs": (init?: RequestInit) => { posts.push(String(init?.body)); return makeBundle(); },
    }));
    render(<FlexView />);
    fireEvent.change(await screen.findByLabelText("Shedding mode"), { target: { value: "quota_credit" } });
    fireEvent.change(screen.getByLabelText(/Compliance/), { target: { value: "0.1" } });
    await vi.waitFor(() => expect(posts.length).toBeGreaterThanOrEqual(3));
    expect(JSON.parse(posts[posts.length - 1])).toMatchObject({ regime: "quota_credit", compliance: 0.1 });
    vi.unstubAllGlobals();
  });

  it("explains an unreachable API instead of failing silently", async () => {
    vi.stubGlobal("fetch", async () => { throw new TypeError("Failed to fetch"); });
    render(<FlexView />);
    expect((await screen.findByRole("alert")).textContent).toContain("Cannot reach the local API");
    vi.unstubAllGlobals();
  });

  it("words outcomes honestly and keeps the funnel causal", () => {
    expect(onRuns([0, 1, 1, 0, 1])).toEqual([[1, 2], [4, 4]]);
    const b = makeBundle();
    expect(outcomeText(b, "forecast_only").text).toContain("negative control");
    expect(outcomeText(b, "curtail").tone).toBe("neutral");
    const worse = makeBundle({ paired: { ...b.paired, curtail: paired({ effect_k: -12.5 }) } });
    expect(outcomeText(worse, "curtail")).toMatchObject({ tone: "harm" });
    expect(outcomeText(worse, "curtail").text).toContain("rose by 12.5");
    const rows = funnelRows(funnel(), "curtail");
    const v = Object.fromEntries(rows.map((r) => [r.label, r.value]));
    expect(v["Message sent (simulated)"]).toBeGreaterThanOrEqual(v["Delivered / call answered"]);
    expect(v["Delivered / call answered"]).toBeGreaterThanOrEqual(v["Understood"]);
    expect(v["Understood"]).toBeGreaterThanOrEqual(v["Chose to act"]);
    expect(v["Understood but did not act (non-compliant)"]).toBe(187 - 53);
    expect(funnelRows(funnel({ backup_act: 9 }), "combined").some((r) => r.label === "Also used critical-load-first backup" && r.value === 9)).toBe(true);
  });

  it("names the mechanism whenever interruptions change, and never presents the quota rule as a plain benefit", () => {
    const b = makeBundle();
    const at = paired().attribution;
    const quota = makeBundle({
      scenario: { ...b.scenario, regime: "quota_credit" },
      paired: { ...b.paired, curtail: paired({ effect_k: 143.1, households_helped: 227, households_harmed: 77,
        attribution: { ...at, benefit_grid_allocation_h: 600, harm_grid_allocation_h: 540 } }) },
    });
    const q = outcomeText(quota, "curtail");
    expect(q.text).toContain("fell by 143.1 household-hours");
    expect(q.text).toContain("only because the HYPOTHETICAL quota-credit rule moved scheduled shedding between homes (227 homes helped, 77 harmed)");
    expect(q.tone).toBe("neutral");
    const weak = makeBundle({ paired: { ...b.paired, curtail: paired({ effect_k: 296.2, households_helped: 79,
      attribution: { ...at, benefit_grid_physical_h: 118.5 } }) } });
    expect(outcomeText(weak, "curtail")).toMatchObject({ tone: "benefit" });
    expect(outcomeText(weak, "curtail").text).toContain("through fewer transformer protection trips (physical relief; 79 homes helped, 0 harmed)");
    const backup = makeBundle({ paired: { ...b.paired, backup: paired({ effect_k: 2.5, households_helped: 3,
      attribution: { ...at, benefit_battery_h: 1 } }) } });
    expect(outcomeText(backup, "backup").text).toContain("because backup batteries lasted longer; the utility's schedule did not change");
    // With no attributed hours the note names no mechanism (never a default to the quota explanation).
    const bare = makeBundle({ paired: { ...b.paired, curtail: paired({ effect_k: 0.4, households_helped: 1 }) } });
    expect(outcomeText(bare, "curtail").text).toMatch(/month \(1 home helped, 0 harmed\)$/);
    // The schedule tile does not call quota-rule shedding "unchanged" when it moved between transformers.
    expect(scheduleStatus(quota, quota.paired.curtail).v).toBe("no");
    expect(scheduleStatus(b, b.paired.curtail)).toMatchObject({ v: "yes" });
    expect(scheduleStatus(makeBundle({ scenario: { ...b.scenario, regime: "none" } }), b.paired.curtail).v).toBe("no utility shedding");
  });
});
