import { useEffect, useMemo, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { describeProblem } from "../api";
import { AXIS, TOOLTIP } from "../components/Charts";
import { n, pct, signed } from "../format";
import { Link } from "../router";
import { Brand } from "../ui/Brand";
import { Architecture } from "./Architecture";
import {
  ARM_LABEL, ARM_SHORT, COMPLIANCE_LEVELS, flexApi, POLICY_ARMS, REGIME_LABEL,
  type Arm, type Flex2Bundle, type Flex2Meta, type Flex2Results, type FunnelCounts, type Paired, type Regime, type V1Results,
} from "./flexApi";
import "../styles/app.css";
import "../styles/flex.css";

const CANON = "V0_canonical_fixed_roster";
const hh = (b: number) => `${String(Math.floor(b / 4) % 24).padStart(2, "0")}:${String((b % 4) * 15).padStart(2, "0")}`;
const REGIMES: Regime[] = ["fixed_roster", "dcl_slots", "quota_credit", "none"];
const SEGMENT: Record<string, string> = { LOW: "Lower-income homes", MIDDLE: "Middle-income homes", HIGHER: "Higher-income homes" };

export const JOURNEY = [
  "Load a scenario", "System context: the renewable gap", "Feeder constraint and shedding mode",
  "Households: reach and response assumptions", "Choose the advisory policy", "The advice and why it was sent",
  "Who was reached, understood and acted", "Safety exclusions and household override", "Compare with the baseline",
  "Outcomes: reliability, energy, harm and fairness", "When the advice has no effect", "Reproducible report and provenance",
] as const;

const REGIME_NOTE: Record<Regime, string> = {
  fixed_roster: "The utility's rotation is fixed before any household acts (exogenous). Advice cannot shorten a scheduled interruption; it can only lower demand, and help where a transformer is physically overloaded. This is the conservative default.",
  dcl_slots: "Clock slots shaped on MSEDCL Circular 56 (18.04.2022) Annexure-A for the selected DCL group. Also exogenous: the slots are the same whatever households do.",
  quota_credit: "HYPOTHETICAL rule from the v1 lab: SLDC curtailment is shared by DT quota, so a DT that draws less is shed less. Circular 56 does not say this; any benefit here exists only if a DISCOM adopted such a rule.",
  none: "No utility shedding: only faults and transformer protection can interrupt supply. Used for the no-event control and the local-overload scenario.",
};

const ASSUMPTIONS: { key: string; label: string; kind: "ASSUMPTION" | "POLICY"; fmt?: "pct" | "int" }[] = [
  { key: "p_sms_delivered", label: "SMS delivered", kind: "ASSUMPTION", fmt: "pct" },
  { key: "p_ivr_answered", label: "IVR call answered", kind: "ASSUMPTION", fmt: "pct" },
  { key: "p_sms_understood", label: "Delivered SMS read and understood", kind: "ASSUMPTION", fmt: "pct" },
  { key: "p_ivr_understood", label: "Answered IVR understood", kind: "ASSUMPTION", fmt: "pct" },
  { key: "compliance", label: "Acts, if understood (before fatigue)", kind: "ASSUMPTION", fmt: "pct" },
  { key: "fatigue_per_recent_message", label: "Fatigue multiplier per message in last 7 days", kind: "ASSUMPTION" },
  { key: "action_fraction_min", label: "Smallest cut of curtailable load", kind: "ASSUMPTION", fmt: "pct" },
  { key: "action_fraction_max", label: "Largest cut of curtailable load", kind: "ASSUMPTION", fmt: "pct" },
  { key: "full_persistence_prob", label: "Keeps the cut for the whole window", kind: "ASSUMPTION", fmt: "pct" },
  { key: "rebound_share", label: "Curtailed energy that returns later (rebound)", kind: "ASSUMPTION", fmt: "pct" },
  { key: "optout_base", label: "Opt-out after a received message", kind: "ASSUMPTION", fmt: "pct" },
  { key: "cap_per_week", label: "Message cap per home, 7 days", kind: "POLICY", fmt: "int" },
  { key: "cap_per_month", label: "Message cap per home, 30 days", kind: "POLICY", fmt: "int" },
];

const HYPOTHESIS_TEXT: Record<string, string> = {
  H1: "Advisory curtailment lowers household demand in the targeted windows (at least 2%, CI above 0)",
  H2: "Backup guidance improves critical-load service at inverter homes without changing the schedule (at least 5%)",
  H3: "A reliability gain survives the fixed roster (CLHI-RG at least 1%, CI above 0), else claims stay conditional",
  H4: "The effect holds at 10% compliance (at least 1% window demand reduction)",
  H5: "The forecast finds stress days with useful lead time (POD ≥ 0.70, FAR ≤ 0.50, lead ≥ 6 h)",
  H6: "The combined arm is attributable: interaction within 10% or CI spanning 0",
  H7: "No new overload, no material harm to households or battery readiness",
  H8: "A credible operator and payer pathway exists (needs a confirmed payer)",
};

/** Results tables list the advisory arms first (A, B, C), then the negative control (G), then the gated arm (F). */
const ARM_ORDER = ["curtail", "backup", "combined", "forecast_only", "coordinated"];
const armRank = (k: string) => (ARM_ORDER.includes(k) ? ARM_ORDER.indexOf(k) : ARM_ORDER.length);

/** Contiguous runs where a 0/1 series is on, for shaded bands. */
export function onRuns(mask: number[]): [number, number][] {
  const out: [number, number][] = [];
  let s = -1;
  mask.forEach((v, i) => {
    if (v && s < 0) s = i;
    if ((!v || i === mask.length - 1) && s >= 0) { out.push([s, v ? i : i - 1]); s = -1; }
  });
  return out;
}

/** Plain-language reading of one arm's paired result. Never claims more than the simulation shows. */
export function outcomeText(b: Flex2Bundle, arm: Arm): { text: string; tone: "benefit" | "harm" | "neutral" } {
  const p = b.paired[arm];
  if (!p) return { text: "Baseline: no UrjaSetu action.", tone: "neutral" };
  if (arm === "forecast_only") return { text: "Forecast only: no message was sent, so every outcome equals the baseline (negative control).", tone: "neutral" };
  const red = p.window_demand_reduction_pct;
  const demand = red > 0 ? `Household demand in the advisory windows fell ${n(red, 2)}%` : "Household demand in the advisory windows did not fall";
  const hypothetical = b.scenario.regime === "quota_credit";
  if (p.effect_k > 0) return { text: `${demand}, and critical-load interruption in renewable-gap windows fell by ${n(p.effect_k, 1)} household-hours per 1,000 homes this simulated month${mechanismNote(b, p)}`, tone: hypothetical ? "neutral" : "benefit" };
  if (p.effect_k < 0) return { text: `${demand}, but critical-load interruption in renewable-gap windows rose by ${n(-p.effect_k, 1)} household-hours per 1,000 homes this simulated month${mechanismNote(b, p)}`, tone: "harm" };
  return { text: `${demand}; no household's critical-load interruption changed in renewable-gap windows`, tone: "neutral" };
}

/** Names the mechanism behind a change in interruptions, so the verdict never reads as "advice cut load-shedding". */
export function mechanismNote(b: Flex2Bundle, p: Paired): string {
  const a = p.attribution;
  const who = `${p.households_helped} home${p.households_helped === 1 ? "" : "s"} helped, ${p.households_harmed} harmed`;
  const hours: [string, number][] = [
    ["allocation", a.benefit_grid_allocation_h + a.harm_grid_allocation_h],
    ["physical", a.benefit_grid_physical_h + a.harm_grid_physical_h],
    ["battery", a.benefit_battery_h + a.harm_battery_h],
    ["other", a.benefit_grid_other_h + a.harm_grid_other_h],
  ];
  const [top, topHours] = hours.reduce((m, x) => (x[1] > m[1] ? x : m));
  const rule = b.scenario.regime === "quota_credit" ? "; the HYPOTHETICAL quota-credit rule was in force" : "";
  if (topHours <= 0) return ` (${who})${rule}`;
  if (top === "allocation") {
    return `, only because the HYPOTHETICAL quota-credit rule moved scheduled shedding between homes (${who}); no published MSEDCL rule credits household demand reduction`;
  }
  const better = p.effect_k > 0;
  if (top === "physical") return `${better ? ", through fewer transformer protection trips (physical relief" : ", through more or moved transformer protection trips (physical"}; ${who})${rule}`;
  if (top === "battery") return `, because backup batteries ${better ? "lasted longer" : "ran out sooner"}; the utility's schedule did not change (${who})${rule}`;
  return ` (${who})${rule}`;
}

/** Whether the utility's shedding stayed as scheduled. Under the hypothetical quota rule it follows each DT's demand. */
export function scheduleStatus(b: Flex2Bundle, p: Paired): { v: string; sub: string } {
  const mode = b.scenario.regime;
  if (mode === "none") return { v: "no utility shedding", sub: "only faults and transformer protection interrupt supply here" };
  if (mode === "quota_credit") {
    const moved = p.attribution.benefit_grid_allocation_h + p.attribution.harm_grid_allocation_h > 0 || (p.bridge.shed_dt_blocks_change ?? 0) !== 0;
    return { v: moved ? "no" : "yes", sub: "HYPOTHETICAL quota rule: shedding is re-allocated by each transformer's demand" };
  }
  return { v: p.scheduled_shedding_identical ? "yes" : "no", sub: "fixed roster or clock slots: set before any household acts" };
}

/** Funnel stages for one arm: each count is a subset of the one above it (the causal chain). */
export function funnelRows(f: FunnelCounts, arm: Arm): { label: string; value: number; note?: string }[] {
  const acted = arm === "backup" ? f.backup_act : f.curtail_act;
  const rows = [
    { label: "Asked (eligible home-days)", value: f.requested, note: "medical-exempt homes are never asked to curtail" },
    { label: "Not reachable (no registered channel)", value: f.no_channel },
    { label: "Opted out earlier (STOP)", value: f.opted_out },
    { label: "Held back by the message cap", value: f.capped },
    { label: "Gateway outage (simulated)", value: f.gateway_down },
    { label: "Message sent (simulated)", value: f.sent },
    { label: "Delivered / call answered", value: f.delivered },
    { label: "Understood", value: f.understood },
    { label: "Chose to act", value: f.engaged },
    { label: arm === "backup" ? "Used critical-load-first backup" : "Cut discretionary use", value: acted },
    { label: "Understood but did not act (non-compliant)", value: Math.max(0, f.understood - f.engaged) },
  ];
  if (arm === "combined") rows.splice(10, 0, { label: "Also used critical-load-first backup", value: f.backup_act });
  return rows;
}

function Ev({ k }: { k: string }) {
  const tone = /HYPOTH|GATED|RESEARCH/.test(k) ? "hypo" : /ASSUMPTION|POLICY/.test(k) ? "assume" : "sim";
  return <span className={`tag ${tone} ev`}>{k}</span>;
}

function Step({ n: i, title, ev, children, intro }: { n: number; title: string; ev?: string[]; intro?: string; children: React.ReactNode }) {
  return (
    <section className="panel step" id={`step-${i}`} aria-labelledby={`step-${i}-h`}>
      <div className="panel-h">
        <div>
          <h2 id={`step-${i}-h`}><span className="step-n" aria-hidden="true">{i}</span><span className="sr-only">Step {i}: </span>{title}</h2>
          {intro && <p className="small muted">{intro}</p>}
        </div>
        {ev && <div className="evs">{ev.map((k) => <Ev key={k} k={k} />)}</div>}
      </div>
      {children}
    </section>
  );
}

function DtStrip({ causes, title }: { causes: number[][]; title: string }) {
  const tone = ["on", "fault", "trip", "shed"];
  const out = causes.map((row) => row.filter((c) => c !== 0).length);
  return (
    <figure className="dtstrip" aria-label={`${title}: ${out.map((o, k) => `transformer ${k + 1} off ${o * 15} min`).join(", ")}`}>
      <figcaption className="xsmall muted">{title}</figcaption>
      {causes.map((row, k) => (
        <div key={k} className="dtrow">
          <span className="dtname">DT{k + 1}</span>
          <div className="dtcells" aria-hidden="true">{row.map((c, i) => <i key={i} className={tone[c]} />)}</div>
        </div>
      ))}
    </figure>
  );
}

function Tile({ k, v, sub }: { k: string; v: React.ReactNode; sub?: string }) {
  return <div className="tile"><dt>{k}</dt><dd className="num">{v}</dd>{sub && <dd className="xsmall muted">{sub}</dd>}</div>;
}

function Funnel({ b, arm }: { b: Flex2Bundle; arm: Arm }) {
  const f = b.funnels[arm];
  if (!f || arm === "forecast_only") return <p className="empty">No message is sent in the forecast-only control, so nobody is reached.</p>;
  const day = funnelRows(f.day, arm), month = funnelRows(f.month, arm);
  const top = Math.max(1, f.month.requested);
  return (
    <div className="scroll noborder">
      <table className="flextable funnel">
        <caption className="sr-only">Message funnel for {ARM_LABEL[arm]}</caption>
        <thead><tr><th scope="col">Stage</th><th scope="col">This day</th><th scope="col">Simulated month</th><th scope="col"><span className="sr-only">Share of asked home-days</span></th></tr></thead>
        <tbody>
          {month.map((r, i) => (
            <tr key={r.label}>
              <th scope="row">{r.label}{r.note && <span className="xsmall muted"> · {r.note}</span>}</th>
              <td className="num">{n(day[i].value, 0)}</td>
              <td className="num">{n(r.value, 0)}</td>
              <td className="fbar" aria-hidden="true"><i style={{ width: `${Math.min(100, (r.value / top) * 100)}%` }} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Outcomes({ b, arm }: { b: Flex2Bundle; arm: Arm }) {
  const p = b.paired[arm], a = b.arms[arm], base = b.baseline;
  if (!p || !a) return null;
  const rows: [string, string, string, string][] = [
    ["CLHI-RG: critical-load interruption in renewable-gap windows (household-hours per 1,000 homes)", n(base.clhi_rg_k, 1), n(a.clhi_rg_k, 1), signed(p.effect_k, 1)],
    ["Critical-load interruption, all hours (per 1,000 homes)", n(base.clhi_all_k, 1), n(a.clhi_all_k, 1), signed(p.effect_all_k, 1)],
    ["Unserved critical energy in gap windows (kWh)", n(base.critical_unserved_kwh_rg, 1), n(a.critical_unserved_kwh_rg, 1), signed(p.critical_kwh_rg_improvement, 2)],
    ["Household demand reduction in advisory windows", "—", `${n(p.window_demand_reduction_kwh, 1)} kWh`, `${n(p.window_demand_reduction_pct, 2)}%`],
    ["Average cut per acting home-event (kW)", "—", n(p.kw_per_acting_home_event, 3), "—"],
    ["Curtailed / rebound / shifted energy (kWh)", "—", `${n(a.curtailed_kwh, 1)} / ${n(a.rebound_kwh, 1)} / ${n(a.shifted_kwh, 0)}`, "—"],
    ["Transformer overload trips", String(base.overload_trips), String(a.overload_trips), signed(base.overload_trips - a.overload_trips, 0)],
    ["Transformer 15-min blocks above rating", String(base.dt_blocks_over_rating), String(a.dt_blocks_over_rating), signed(base.dt_blocks_over_rating - a.dt_blocks_over_rating, 0)],
    ["Households with a critical-load interruption in gap windows", String(base.households_affected_rg), String(a.households_affected_rg), signed(base.households_affected_rg - a.households_affected_rg, 0)],
  ];
  const at = p.attribution;
  return (
    <>
      <div className="scroll noborder">
        <table className="flextable">
          <caption className="sr-only">Outcomes for {ARM_LABEL[arm]} against the baseline</caption>
          <thead><tr><th scope="col">Metric (this seed, simulated month)</th><th scope="col">Baseline</th><th scope="col">{ARM_SHORT[arm]}</th><th scope="col">Improvement (baseline − arm)</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r[0]}><th scope="row">{r[0]}</th><td className="num">{r[1]}</td><td className="num">{r[2]}</td><td className="num">{r[3]}</td></tr>)}</tbody>
        </table>
      </div>
      <div className="grid3">
        <dl className="fkv">
          <Tile k="Gross benefit / gross harm (per 1,000 homes)" v={`${n(p.benefit_k, 1)} / ${n(p.gross_harm_k, 1)}`} sub="household-hours; reported apart, never netted silently" />
          <Tile k="Households helped / harmed" v={`${p.households_helped} / ${p.households_harmed}`} />
          <Tile k="Utility shedding unchanged" {...scheduleStatus(b, p)} />
        </dl>
        <div>
          <h3 className="sub-h">Fairness: improvement by group (per 1,000 homes)</h3>
          <dl className="fkv">
            {Object.entries(p.effect_by_segment_k).map(([s, v]) => <Tile key={s} k={SEGMENT[s] ?? s} v={signed(v, 1)} />)}
            <Tile k="Homes with an inverter" v={signed(p.effect_inverter_k, 1)} />
            <Tile k="Homes without an inverter" v={signed(p.effect_no_inverter_k, 1)} />
          </dl>
        </div>
        <div>
          <h3 className="sub-h">Which mechanism moved the interruptions (household-hours)</h3>
          <dl className="fkv">
            <Tile k="Grid: shedding allocation (quota rule only)" v={`+${n(at.benefit_grid_allocation_h, 2)} / −${n(at.harm_grid_allocation_h, 2)}`} />
            <Tile k="Grid: physical relief (fewer trips)" v={`+${n(at.benefit_grid_physical_h, 2)} / −${n(at.harm_grid_physical_h, 2)}`} />
            <Tile k="Battery lasted longer / shorter" v={`+${n(at.benefit_battery_h, 2)} / −${n(at.harm_battery_h, 2)}`} />
          </dl>
        </div>
      </div>
    </>
  );
}

function AllArms({ b }: { b: Flex2Bundle }) {
  const arms = (Object.keys(b.paired) as Arm[]).filter((a) => a !== "coordinated");
  return (
    <div className="scroll noborder">
      <table className="flextable">
        <caption className="sr-only">All advisory arms against the baseline, this seed</caption>
        <thead><tr><th scope="col">Arm</th><th scope="col">CLHI-RG improvement</th><th scope="col">All-hours improvement</th><th scope="col">Critical kWh improvement</th><th scope="col">Window demand reduction</th><th scope="col">Harmed homes</th></tr></thead>
        <tbody>
          {arms.map((a) => {
            const p = b.paired[a];
            return (
              <tr key={a}>
                <th scope="row">{ARM_SHORT[a]}</th>
                <td className="num">{signed(p.effect_k, 1)}</td><td className="num">{signed(p.effect_all_k, 1)}</td>
                <td className="num">{signed(p.critical_kwh_all_improvement, 2)}</td><td className="num">{n(p.window_demand_reduction_pct, 2)}%</td>
                <td className="num">{p.households_harmed}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Results({ res, title, kind }: { res: Flex2Results; title: string; kind: "holdout" | "dev" }) {
  const names = res.results.map((r) => r.scenario_name);
  const [sc, setSc] = useState(names.includes(CANON) ? CANON : names[0]);
  const r = res.results.find((x) => x.scenario_name === sc) ?? res.results[0];
  if (!r) return null;
  const seeds = r.seeds;
  return (
    <section className="panel" aria-labelledby={`res-${kind}-h`}>
      <div className="panel-h">
        <div>
          <h2 id={`res-${kind}-h`}>{title}</h2>
          <p className="small muted">{kind === "holdout"
            ? "Fresh protocol-v2 holdout seeds, run once from the frozen commit. Thresholds were fixed before the run."
            : "Development seeds only: used to build and check the model. Exploratory, not confirmatory."} Paired difference baseline − arm, 95% seed-level bootstrap interval. Positive = better.</p>
        </div>
        <label className="field inline">Scenario
          <select value={sc} onChange={(e) => setSc(e.target.value)}>
            {names.map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
        </label>
      </div>
      {res.hypotheses && (
        <ul className="hyps" aria-label="Hypothesis verdicts">
          {Object.entries(res.hypotheses).map(([h, v]) => (
            <li key={h}>
              <span className={`chip ${v.verdict === "PASS" ? "benefit" : v.verdict === "FAIL" ? "harm" : "neutral"}`}>{h} · {v.verdict}</span>
              <span className="small">{HYPOTHESIS_TEXT[h] ?? h}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="scroll">
        <table className="flextable">
          <caption className="sr-only">{title}: {r.scenario_name}</caption>
          <thead><tr><th scope="col">Arm</th><th scope="col">CLHI-RG improvement [95% CI]</th><th scope="col">All-hours improvement</th><th scope="col">Window demand reduction [95% CI]</th><th scope="col">Critical kWh, all hours</th><th scope="col">Harmed homes (mean / max)</th><th scope="col">Battery-harm seeds</th></tr></thead>
          <tbody>
            {Object.entries(r.summary).sort(([x], [y]) => armRank(x) - armRank(y)).map(([arm, s]) => (
              <tr key={arm}>
                <th scope="row">{ARM_SHORT[arm as Arm] ?? arm}</th>
                <td className="num">{signed(s.improvement_k.mean, 1)} [{n(s.improvement_k.ci95[0], 1)}, {n(s.improvement_k.ci95[1], 1)}]</td>
                <td className="num">{signed(s.improvement_all_k.mean, 1)}</td>
                <td className="num">{n(s.window_demand_reduction_pct.mean, 2)}% [{n(s.window_demand_reduction_pct.ci95[0], 2)}, {n(s.window_demand_reduction_pct.ci95[1], 2)}]</td>
                <td className="num">{signed(s.critical_kwh_all_improvement.mean, 2)}</td>
                <td className="num">{n(s.households_harmed_mean, 2)} / {s.households_harmed_max}</td>
                <td className="num">{pct(s.battery_side_harm_seeds_share)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="xsmall muted">{r.scenario_name} · regime {r.regime} · {seeds.length} seeds {seeds[0]}–{seeds[seeds.length - 1]} · engine {r.versions.engine} · fingerprint {r.versions.code_fingerprint} · invariant failures {r.invariant_failures.length}. {res.label}</p>
    </section>
  );
}

function Gated({ b, v1 }: { b: Flex2Bundle | null; v1: V1Results | null }) {
  const s0 = v1?.results.find((r) => r.scenario_name === "S0_canonical");
  const c = s0?.summary.coordinated;
  const p = b?.paired.coordinated;
  return (
    <section className="panel gated" aria-labelledby="gated-h">
      <div className="panel-h">
        <div>
          <h2 id="gated-h">{ARM_LABEL.coordinated}</h2>
          <p className="small muted">Shown only as a research comparison. It is not a selectable policy and no OEM interface exists: the charging control is simulated by the frozen v1 engine.</p>
        </div>
        <div className="evs"><Ev k="RESEARCH ONLY · GATED" /></div>
      </div>
      <dl className="fkv">
        {c ? (
          <>
            <Tile k="v1 holdout: seeds with a backup shortfall the baseline did not have (registered safety endpoint)" v={pct(c.readiness_harm_seeds_positive_share, 1)} sub={`pre-registered limit ≤ 5% · ${c.n_seeds} holdout seeds · FAILED · battery-attributable: ${pct(c.readiness_harm_battery_seeds_positive_share, 1)} of seeds`} />
            <Tile k="v1 holdout: CLHI-RG improvement (quota-credit world)" v={`${signed(c.effect_k_mean, 1)} [${n(c.effect_k_ci95[0], 1)}, ${n(c.effect_k_ci95[1], 1)}]`} sub="depends on the hypothetical quota rule" />
          </>
        ) : <Tile k="v1 holdout results" v="not available" sub="docs/prototype/results/flex_holdout_summary.json" />}
        {p && (
          <>
            <Tile k="This run (v2 world): CLHI-RG improvement" v={signed(p.effect_k, 1)} />
            <Tile k="This run: battery-side harm (household-hours)" v={n(p.attribution.harm_battery_h, 2)} />
          </>
        )}
      </dl>
    </section>
  );
}

export function FlexView() {
  const [meta, setMeta] = useState<Flex2Meta | null>(null);
  const [scenario, setScenario] = useState(CANON);
  const [regime, setRegime] = useState<Regime | "">("");
  const [compliance, setCompliance] = useState<number | null>(null);
  const [seed, setSeed] = useState(943001);
  const [day, setDay] = useState<number | null>(null);
  const [arm, setArm] = useState<Arm>("curtail");
  const [bundle, setBundle] = useState<Flex2Bundle | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [holdout, setHoldout] = useState<Flex2Results | null>(null);
  const [dev, setDev] = useState<Flex2Results | null>(null);
  const [v1, setV1] = useState<V1Results | null>(null);

  useEffect(() => {
    flexApi.meta().then(setMeta).catch((e) => setError(describeProblem(e)));
    flexApi.results().then(setHoldout).catch(() => setHoldout(null));
    flexApi.devResults().then(setDev).catch(() => setDev(null));
    flexApi.v1Results().then(setV1).catch(() => setV1(null));
  }, []);

  useEffect(() => {
    const ctl = new AbortController();
    setBusy(true);
    flexApi.run({ scenario, seed, day, regime: regime || null, compliance }, ctl.signal)
      .then((b) => { setBundle(b); setError(null); })
      .catch((e) => { if (e?.code !== "aborted") setError(describeProblem(e)); })
      .finally(() => setBusy(false));
    return () => ctl.abort();
  }, [scenario, seed, day, regime, compliance]);

  const seeds = useMemo(() => {
    const [a, z] = meta?.dev_seeds ?? [943001, 943040];
    return Array.from({ length: z - a + 1 }, (_, i) => a + i);
  }, [meta]);

  const chart = useMemo(() => {
    if (!bundle) return [];
    const c = bundle.context, base = bundle.traces.baseline, t = bundle.traces[arm] ?? base;
    return c.deficit_pct.map((_, i) => ({
      t: hh(i), deficit: c.deficit_pct[i], forecast: Math.max(0, c.forecast_deficit_pct[i]), curtail: c.curtail_pct[i],
      solar: c.solar_pu[i] * 100, base: base.household_kw[i], arm: t.household_kw[i], cut: t.curtailed_kw?.[i] ?? 0,
      rebound: t.rebound_kw?.[i] ?? 0, dt1: base.dt_loading_pct[0][i], dt2: base.dt_loading_pct[1][i],
      dt3: base.dt_loading_pct[2][i], dt4: base.dt_loading_pct[3][i],
    }));
  }, [bundle, arm]);

  const b = bundle;
  const sysWin = b && b.context.system_window[0] >= 0 ? b.context.system_window : null;
  const dtWin = b ? b.context.dt_windows.filter(([s]) => s >= 0) : [];
  const win: [number, number] | null = dtWin.length ? [Math.min(...dtWin.map((w) => w[0])), Math.max(...dtWin.map((w) => w[1]))] : sysWin;
  const winBand = win ? <ReferenceArea x1={hh(win[0])} x2={hh(Math.min(95, win[1] - 1))} fill="var(--blue-soft)" fillOpacity={0.55} ifOverflow="hidden" /> : null;
  const gapBands = b ? onRuns(b.context.gap_window).map(([s, e]) => <ReferenceArea key={s} x1={hh(s)} x2={hh(e)} fill="var(--red-soft)" fillOpacity={0.6} ifOverflow="hidden" />) : null;
  const effRegime = (b?.scenario.regime ?? "fixed_roster") as Regime;
  const out = b ? outcomeText(b, arm) : null;
  const msg = b ? (arm === "forecast_only" ? "" : b.advice.messages[arm] ?? "") : "";
  const desc = meta?.scenarios.find((s) => s.name === scenario)?.description ?? b?.scenario.description;
  const request = { scenario, seed, day: b?.provenance.day ?? day, regime: regime || null, compliance };

  const download = () => {
    if (!b) return;
    const blob = new Blob([JSON.stringify({ request, bundle: b }, null, 1)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `urjasetu-flex2-${b.provenance.run_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex-page">
      <header className="flex-top ink">
        <Brand sub="Advisory-first flexibility · Phase 2 prototype" />
        <nav aria-label="Site">
          <Link to="/">Home</Link>
          <Link to="/app">Scenario simulator</Link>
        </nav>
        <span className="chip lg flex-sim" title={meta?.label ?? "SIMULATED"}>SIMULATED</span>
      </header>

      <main className="flex-main">
        <section className="flex-intro">
          <p className="eyebrow">Phase 2 prototype · simulation-first · synthetic households</p>
          <h1 className="l-h2">Advisory-first neighbourhood flexibility intelligence</h1>
          <p>UrjaSetu reads the day-ahead renewable-gap outlook for the <b>system</b>, checks what it means for each <b>distribution transformer</b>, and sends <b>households</b> short, voluntary advice: cut discretionary use in the stress window, and, if the power goes off, keep the inverter for essentials. It never controls a device, never exports power and cannot change the utility's shedding schedule. Messages, households and the system context are <b>simulated</b>; no real SMS or IVR has been sent and no customer behaviour has been measured.</p>
          <ol className="chain" aria-label="System to feeder to household">
            <li className="chain-col"><span className="chain-k">System</span><span>Renewable gap and SLDC curtailment, forecast a day ahead</span><Ev k="CALIBRATED SYNTHETIC" /></li>
            <li className="chain-col"><span className="chain-k">Feeder</span><span>Transformer loading, protection and the utility's shedding rule</span><Ev k="SYNTHETIC · SOURCED RULE SHAPE" /></li>
            <li className="chain-col"><span className="chain-k">Household</span><span>Reach, understanding, voluntary action, safety exclusions</span><Ev k="ASSUMPTION" /></li>
          </ol>
        </section>

        <nav className="journey panel" aria-label="Operator journey">
          <h2 className="sub-h">Operator journey</h2>
          <ol>{JOURNEY.map((j, i) => <li key={j}><a href={`#step-${i + 1}`}>{j}</a></li>)}</ol>
        </nav>

        {error && <div className="alert" role="alert"><b>Could not run the flex v2 model.</b> <span>{error}</span></div>}

        <Step n={1} title={JOURNEY[0]} ev={["SIMULATED"]} intro="Pick a scenario, a development seed and a day. The default day is the first advisory day of the month (not chosen for a flattering result).">
          <div className="flex-controls">
            <label className="field">Scenario
              <select value={scenario} onChange={(e) => { setScenario(e.target.value); setDay(null); setRegime(""); }}>
                {(meta?.scenarios ?? [{ name: CANON, description: "" }]).map((s) => <option key={s.name} value={s.name}>{s.name}</option>)}
              </select>
            </label>
            <label className="field">Seed (development)
              <select value={seed} onChange={(e) => { setSeed(Number(e.target.value)); setDay(null); }}>
                {seeds.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </label>
            <label className="field">Day
              <select value={b?.provenance.day ?? ""} onChange={(e) => setDay(Number(e.target.value))} disabled={!b}>
                {Array.from({ length: b?.scenario.season_days ?? 30 }, (_, d) => (
                  <option key={d} value={d}>Day {d + 1}{b?.context.advisory_days.includes(d) ? " · advisory day" : ""}</option>
                ))}
              </select>
            </label>
            <span className="runstatus" role="status">{busy ? "Simulating…" : b ? `Run ${b.provenance.run_id} · seed ${b.provenance.seed} · day ${b.provenance.day + 1}` : ""}</span>
          </div>
          {desc && <p className="small">{desc}</p>}
        </Step>

        {b && out && (
          <>
            <section className={`flex-verdict ${out.tone}`} aria-live="polite">
              <span className={`chip lg ${out.tone}`}>{ARM_SHORT[arm]}</span>
              <p className="flex-verdict-line">{out.text}.</p>
              <p className="xsmall muted">{b.label}. One seed is one simulated month; the results tables below average many seeds.</p>
            </section>

            <Step n={2} title={JOURNEY[1]} ev={["CALIBRATED SYNTHETIC"]} intro="State deficit and SLDC curtailment (% of demand), the day-ahead forecast deficit and solar output. Red: renewable-gap blocks (deficit above 0); blue: the advisory window.">
              <div role="img" aria-label={`Day ${b.provenance.day + 1}: actual deficit peaks at ${n(Math.max(...b.context.deficit_pct), 1)}% of demand, forecast ${n(Math.max(...b.context.forecast_deficit_pct), 1)}%`}>
                <ResponsiveContainer width="100%" height={250}>
                  <ComposedChart data={chart} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    {gapBands}{winBand}
                    <CartesianGrid stroke="var(--rule)" vertical={false} />
                    <XAxis dataKey="t" {...AXIS} interval={15} />
                    <YAxis {...AXIS} unit="%" width={44} />
                    <Tooltip {...TOOLTIP} formatter={(x: unknown, name: unknown) => [`${n(Number(x), 2)}%`, String(name)]} />
                    <Area dataKey="deficit" name="Deficit (actual)" stroke="var(--red)" fill="var(--red)" fillOpacity={0.2} isAnimationActive={false} />
                    <Area dataKey="curtail" name="SLDC curtailment" stroke="var(--red)" fill="var(--red)" fillOpacity={0.5} isAnimationActive={false} />
                    <Line dataKey="forecast" name="Deficit (day-ahead forecast)" stroke="var(--text)" strokeDasharray="5 3" dot={false} isAnimationActive={false} />
                    <Line dataKey="solar" name="Solar (% of mean demand)" stroke="var(--amber-mark)" dot={false} strokeWidth={2} isAnimationActive={false} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <dl className="fkv">
                <Tile k="Advisory days this month" v={b.context.advisory_days.length} sub={b.context.advisory_days.map((d) => d + 1).join(", ") || "none"} />
                <Tile k="Stress-day detection (POD / FAR)" v={b.forecast_skill.system.pod == null ? "n/a" : `${n(Number(b.forecast_skill.system.pod), 2)} / ${n(Number(b.forecast_skill.system.far), 2)}`} sub="synthetic forecast: model-internal skill only" />
                <Tile k="Lead time" v={b.forecast_skill.system.lead_hours_median == null ? "n/a" : `${n(Number(b.forecast_skill.system.lead_hours_median), 1)} h`} sub="message at 10:00 for an evening window" />
              </dl>
              <p className="xsmall muted">{b.context.evidence}. State-level statistics do not show which local transformer is stressed; the feeder step does that.</p>
            </Step>

            <Step n={3} title={JOURNEY[2]} ev={effRegime === "quota_credit" ? ["HYPOTHETICAL RULE"] : ["SOURCED RULE SHAPE", "SYNTHETIC FEEDER"]}
                  intro={`${b.scenario.n_dt} transformers × ${b.scenario.homes_per_dt} homes, ${n(b.scenario.dt_rating_kva, 0)} kVA each (synthetic). Baseline loading as % of rating, and when each transformer was off supply.`}>
              <div className="flex-controls">
                <label className="field">Shedding mode
                  <select value={regime} onChange={(e) => setRegime(e.target.value as Regime | "")}>
                    <option value="">Scenario default: {REGIME_LABEL[(b.scenario.regime as Regime) ?? "fixed_roster"]}</option>
                    {REGIMES.map((r) => <option key={r} value={r}>{REGIME_LABEL[r]}</option>)}
                  </select>
                </label>
              </div>
              <p className="small regime-note"><b>{REGIME_LABEL[effRegime]}.</b> {REGIME_NOTE[effRegime]}</p>
              <div className="grid2">
                <div role="img" aria-label={`Baseline transformer loading peaks at ${n(Math.max(...b.traces.baseline.dt_loading_pct.flat()), 0)}% of rating`}>
                  <ResponsiveContainer width="100%" height={220}>
                    <ComposedChart data={chart} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                      {winBand}
                      <CartesianGrid stroke="var(--rule)" vertical={false} />
                      <XAxis dataKey="t" {...AXIS} interval={15} />
                      <YAxis {...AXIS} unit="%" width={48} />
                      <Tooltip {...TOOLTIP} formatter={(x: unknown, name: unknown) => [`${n(Number(x), 0)}%`, String(name)]} />
                      <ReferenceLine y={100} stroke="var(--red)" strokeDasharray="4 3" label={{ value: "rating", fontSize: 11, fill: "var(--text-2)", position: "insideTopLeft" }} />
                      {["dt1", "dt2", "dt3", "dt4"].map((k, i) => <Line key={k} dataKey={k} name={`DT${i + 1}`} stroke={["var(--blue)", "var(--text)", "var(--amber-mark)", "var(--green)"][i]} dot={false} isAnimationActive={false} />)}
                      <Legend wrapperStyle={{ fontSize: 12 }} />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
                <div>
                  <DtStrip causes={b.traces.baseline.dt_cause} title="Baseline: when each transformer was off" />
                  <div className="hours xsmall muted" aria-hidden="true"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span></div>
                  <p className="xsmall muted"><span className="band shed">utility shedding</span> <span className="band fault">fault</span> <span className="band trip">overload trip</span> · each cell is 15 minutes.</p>
                </div>
              </div>
            </Step>

            <Step n={4} title={JOURNEY[3]} ev={["SYNTHETIC HOUSEHOLDS", "ASSUMPTION"]} intro="Who can be reached, and how likely each step is. No household behaviour has been measured: every probability below is a planning assumption, swept in the sensitivity runs.">
              <dl className="fkv">
                <Tile k="Homes" v={b.population.homes} />
                <Tile k="Reachable by SMS / IVR" v={`${b.population.sms} / ${b.population.ivr}`} />
                <Tile k="No registered channel" v={b.population.no_channel} sub="cannot be reached" />
                <Tile k="Voice-preferring (SMS understood less)" v={b.population.voice_preferring} />
                <Tile k="Own an inverter" v={b.population.inverter} />
                <Tile k="Medical-exempt homes" v={b.population.medical_exempt} sub="never asked to curtail" />
              </dl>
              <div className="flex-controls">
                <label className="field">Compliance (acts if understood)
                  <select value={compliance ?? ""} onChange={(e) => setCompliance(e.target.value === "" ? null : Number(e.target.value))}>
                    <option value="">Scenario default ({pct(b.scenario.compliance)})</option>
                    {COMPLIANCE_LEVELS.map((c) => <option key={c} value={c}>{pct(c)}</option>)}
                  </select>
                </label>
              </div>
              <div className="scroll noborder">
                <table className="flextable assumptions">
                  <caption className="sr-only">Household response assumptions</caption>
                  <thead><tr><th scope="col">Assumption</th><th scope="col">Value</th><th scope="col">Class</th></tr></thead>
                  <tbody>
                    {ASSUMPTIONS.map((a) => {
                      const v = Number(b.population.assumptions[a.key]);
                      return <tr key={a.key}><th scope="row">{a.label}</th><td className="num">{a.fmt === "pct" ? pct(v) : a.fmt === "int" ? n(v, 0) : n(v, 2)}</td><td><Ev k={a.kind} /></td></tr>;
                    })}
                  </tbody>
                </table>
              </div>
            </Step>

            <Step n={5} title={JOURNEY[4]} intro="All arms run on the same simulated month; switching here does not re-run anything.">
              <fieldset className="arms">
                <legend className="sr-only">Advisory policy</legend>
                {POLICY_ARMS.map((a) => (
                  <label key={a} className={`arm ${arm === a ? "on" : ""}`}>
                    <input type="radio" name="arm" value={a} checked={arm === a} onChange={() => setArm(a)} />
                    <span><b>{ARM_LABEL[a]}</b>{a === "curtail" && <span className="chip sm info">default</span>}</span>
                  </label>
                ))}
              </fieldset>
              <p className="xsmall muted">The quota-responsive (conditional) and fixed-roster (conservative) cases are operating scenarios for the same advice: choose them as the shedding mode in step 3. Coordinated inverter charging is research-only and gated after its safety test (H2) failed; it appears only in the research comparison below.</p>
            </Step>

            <Step n={6} title={JOURNEY[5]} ev={["SIMULATED · NOT SENT"]}>
              <ul className="why">{b.advice.why.map((w) => <li key={w}>{w}</li>)}</ul>
              {msg ? (
                <figure className="msg">
                  <figcaption className="xsmall muted">Message a reachable home would receive on day {b.provenance.day + 1} ({ARM_SHORT[arm]})</figcaption>
                  <blockquote>{msg}</blockquote>
                </figure>
              ) : <p className="empty">{arm === "forecast_only" ? "Forecast only: stress windows are identified, but no message is sent." : "No message on this day."}</p>}
              {b.advice.messages.combined_to_medical_exempt_home && arm !== "forecast_only" && arm !== "curtail" && (
                <figure className="msg">
                  <figcaption className="xsmall muted">The same day for a medical-exempt home: no curtailment request</figcaption>
                  <blockquote>{b.advice.messages.combined_to_medical_exempt_home}</blockquote>
                </figure>
              )}
              <p className="xsmall muted">{b.advice.note}. Unsafe-phrase check: {b.advice.unsafe_phrases_found.length === 0 ? "no forbidden phrase found" : b.advice.unsafe_phrases_found.join(", ")}.</p>
            </Step>

            <Step n={7} title={JOURNEY[6]} ev={["SIMULATED", "ASSUMPTION"]} intro="Each stage is a subset of the one above: nobody acts without a delivered and understood message.">
              <Funnel b={b} arm={arm} />
            </Step>

            <Step n={8} title={JOURNEY[7]} ev={["POLICY"]}>
              <dl className="fkv">
                <Tile k="Medical-exempt homes asked to curtail" v={b.safety.medical_curtailment_requests} sub={`${b.population.medical_exempt} exempt homes in this world`} />
                <Tile k="Opted out this month (STOP)" v={b.funnels[arm]?.month.optout_new ?? 0} />
                <Tile k="Messages held back by the cap" v={b.funnels[arm]?.month.capped ?? 0} sub="3 per 7 days, 8 per 30 days" />
                <Tile k="Understood but chose not to act" v={Math.max(0, (b.funnels[arm]?.month.understood ?? 0) - (b.funnels[arm]?.month.engaged ?? 0))} sub="the household always decides" />
                <Tile k="Device commands in advisory arms" v={b.safety.charge_control_commands_advisory_arms} />
                <Tile k="Real messages / device commands sent" v={`${b.safety.live_messages_sent} / ${b.safety.live_device_commands}`} />
              </dl>
              <p className="xsmall muted">Advice never asks anyone to switch off medical equipment, refrigeration, safety devices or cooling needed for health, and never suggests wiring, bypassing or opening an inverter or battery. Curtailment is drawn only from discretionary load above each home's critical load and refrigeration.</p>
            </Step>

            <Step n={9} title={JOURNEY[8]} ev={["SIMULATED"]} intro="Household demand of all homes with and without the advice (identical weather, faults and households), and when each transformer was off.">
              <div role="img" aria-label={`Household demand, baseline versus ${ARM_SHORT[arm]}`}>
                <ResponsiveContainer width="100%" height={250}>
                  <ComposedChart data={chart} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    {winBand}
                    <CartesianGrid stroke="var(--rule)" vertical={false} />
                    <XAxis dataKey="t" {...AXIS} interval={15} />
                    <YAxis {...AXIS} unit=" kW" width={60} />
                    <Tooltip {...TOOLTIP} formatter={(x: unknown, name: unknown) => [`${n(Number(x), 1)} kW`, String(name)]} />
                    <Line dataKey="base" name="Baseline demand" stroke="var(--base)" dot={false} strokeWidth={2} isAnimationActive={false} />
                    <Line dataKey="arm" name={`${ARM_SHORT[arm]} demand`} stroke="var(--blue)" dot={false} strokeWidth={2} isAnimationActive={false} />
                    <Area dataKey="cut" name="Curtailed" stroke="var(--green)" fill="var(--green)" fillOpacity={0.3} isAnimationActive={false} />
                    <Area dataKey="rebound" name="Rebound (returns later)" stroke="var(--amber-mark)" fill="var(--amber-mark)" fillOpacity={0.3} isAnimationActive={false} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <div className="grid2">
                <DtStrip causes={b.traces.baseline.dt_cause} title="Baseline" />
                <DtStrip causes={(b.traces[arm] ?? b.traces.baseline).dt_cause} title={ARM_SHORT[arm]} />
              </div>
            </Step>

            <Step n={10} title={JOURNEY[9]} ev={["SIMULATED"]} intro="CLHI-RG counts household-hours without critical load (fans, lights, phone charging) inside renewable-gap windows, per 1,000 homes per simulated month. Improvement = baseline − arm; positive is better.">
              <Outcomes b={b} arm={arm} />
              <h3 className="sub-h">All advisory arms, this seed</h3>
              <AllArms b={b} />
            </Step>

            <Step n={11} title={JOURNEY[10]}>
              {b.explanations.length ? <ul className="why">{b.explanations.map((e) => <li key={e}>{e}</li>)}</ul> : <p className="small">The advice changed outcomes in this run; see step 10 for gross benefit and harm.</p>}
            </Step>

            <Step n={12} title={JOURNEY[11]} ev={["SIMULATED"]}>
              <dl className="fkv prov">
                <Tile k="Run ID" v={b.provenance.run_id} />
                <Tile k="Scenario · seed · day" v={`${b.provenance.scenario} · ${b.provenance.seed} · ${b.provenance.day + 1}`} />
                <Tile k="Config hash" v={b.provenance.config_hash} />
                <Tile k="Code commit" v={b.provenance.git_commit ? b.provenance.git_commit.slice(0, 12) : "unknown"} sub={b.provenance.git_dirty ? "working tree had uncommitted changes" : "clean tree"} />
                <Tile k="Model versions" v={`${b.provenance.versions.engine} · ${b.provenance.versions.advisory}`} sub={`${b.provenance.versions.shedding} · ${b.provenance.versions.economics} · ${b.provenance.versions.protocol} · fingerprint ${b.provenance.versions.code_fingerprint}`} />
                <Tile k="Computed" v={b.provenance.computed_at_utc} sub={b.provenance.cache} />
              </dl>
              <div className="ctl-row">
                <button type="button" className="btn primary" onClick={download}>Download this run (JSON)</button>
                <code className="xsmall">POST /api/flex2/runs {JSON.stringify(request)}</code>
              </div>
            </Step>
          </>
        )}

        {holdout ? <Results res={holdout} kind="holdout" title="Protocol-v2 confirmatory results (holdout seeds, run once)" />
          : <p className="empty">Protocol-v2 holdout results are not available yet (see RUNNING.md).</p>}
        {dev && <Results res={dev} kind="dev" title="Development results (dev seeds; exploratory)" />}

        <Gated b={b} v1={v1} />

        <section className="panel" aria-labelledby="arch-h">
          <div className="panel-h"><div><h2 id="arch-h">Architecture: data, energy and money boundaries</h2><p className="small muted">What is real, what is simulated and where UrjaSetu sits. Nothing in this prototype touches the power path or moves money.</p></div></div>
          <Architecture />
        </section>

        <section className="flex-notes small muted">
          <p><b>What this is not.</b> No SMS gateway, IVR, inverter, manufacturer cloud, transformer or utility system is contacted, and no household has received a message. Curtailment is not load shifting: energy that returns later is reported as rebound. Backup guidance makes a battery last longer; it does not prevent an outage. A quota-responsive utility rule is hypothetical until a DISCOM confirms it. Results are for 400 synthetic homes and are not scaled to Maharashtra. Assumptions and adverse results: <code>docs/prototype/</code>.</p>
        </section>
      </main>
    </div>
  );
}
