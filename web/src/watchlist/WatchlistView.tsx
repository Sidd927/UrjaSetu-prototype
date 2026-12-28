import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { describeProblem } from "../api";
import { AXIS, TOOLTIP } from "../components/Charts";
import { inr, n, pct, signed } from "../format";
import { Link } from "../router";
import { Brand } from "../ui/Brand";
import {
  ACTION_LABEL, CRITERIA, VARIANT_LABEL, watchlistApi,
  type Card, type Flex4Bundle, type Flex4Meta, type Flex4Results, type MethodRow,
} from "./watchlistApi";
import "../styles/app.css";
import "../styles/flex.css";
import "../styles/watchlist.css";

export const JOURNEY = [
  "Choose the area and horizon", "System context: the renewable gap and the roster", "Feeders, transformers and data completeness",
  "Top-K watch-list", "Risk, consequence, confidence and freshness", "Why each transformer is on the list",
  "Feasible actions and their prerequisites", "Allocate the visits and the budget", "Compare methods under the same budget",
  "Simulate the interventions", "Reliability, electrical and cost outcomes", "False alerts, missed critical DTs and harm",
  "Reproducible report and provenance",
] as const;

const KS = [6, 12, 24];
const BUDGETS = [0, 100_000, 300_000, 600_000];
const KIND_LABEL: Record<string, string> = { transparent: "Transparent", urjasetu: "UrjaSetu", ablation: "Ablation", oracle: "Oracle · not deployable" };
const verdictTone = (v: string) => (v === "PASS" ? "benefit" : v === "FAIL" ? "harm" : "neutral");

function Ev({ k }: { k: string }) {
  const tone = /ASSUMPTION|POLICY/.test(k) ? "assume" : /HINDSIGHT|NOT ISSUED/.test(k) ? "hypo" : "sim";
  return <span className={`tag ${tone} ev`}>{k}</span>;
}

function Step({ n: i, title, ev, intro, children }: { n: number; title: string; ev?: string[]; intro?: string; children: ReactNode }) {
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

function Tile({ k, v, sub }: { k: string; v: ReactNode; sub?: string }) {
  return <div className="tile"><dt>{k}</dt><dd className="num">{v}</dd>{sub && <dd className="xsmall muted">{sub}</dd>}</div>;
}

/** One-line reading of the equal-budget comparison for this subdivision. Never claims more than this seed shows. */
export function comparisonText(rows: MethodRow[]): string {
  const u = rows.find((r) => r.method === "U");
  const best = rows.filter((r) => r.kind === "transparent").reduce<MethodRow | null>((m, r) => (!m || r.avoided_gap_cih > m.avoided_gap_cih ? r : m), null);
  if (!u || !best) return "";
  const d = u.avoided_gap_cih - best.avoided_gap_cih;
  const lead = d > 0 ? `avoided ${n(d, 0)} more` : d < 0 ? `avoided ${n(-d, 0)} fewer` : "avoided the same";
  return `In this one simulated subdivision UrjaSetu's visit plan ${lead} gap-window customer-hours than the best transparent method here (${best.method}, ${n(best.avoided_gap_cih, 0)}). One subdivision proves nothing: the registered holdout decides the claim.`;
}

function CardView({ c }: { c: Card }) {
  const L = c.loading;
  return (
    <article className="assetcard" aria-labelledby={`card-${c.id}`}>
      <header>
        <h3 id={`card-${c.id}`}>#{c.rank} · {c.id}</h3>
        <span className="chip harm">{c.status.split(":")[0]}</span>
      </header>
      <p className="xsmall muted">{c.archetype}</p>
      <dl className="fkv">
        <Tile k="Rating · area · customers" v={`${c.kva} kVA · ${c.area} · ${c.customers}`} sub={c.feeder} />
        <Tile k="Forecast horizon" v="30 days" sub={c.horizon} />
        <Tile k="P(gap-window protection event)" v={pct(c.p_event)} sub={`P(any local event, all hours) ${pct(c.p_any)}`} />
        <Tile k="Expected consequence" v={`${n(c.consequence_gap_cih, 0)} CIH`} sub="gap-window customer-interruption hours, 30 days, no action" />
        <Tile k="Highest circuit-phase vs its MCCB setting" v={pct(L.circuit_phase_peak_of_mccb)} sub={`headroom ${n(L.mccb_headroom_a, 1)} A`} />
        <Tile k="Highest phase vs full-load current" v={pct(L.phase_p95_of_full_load)} sub={`95th percentile; headroom at the evening peak ${n(L.full_load_headroom_a, 1)} A`} />
        <Tile k="Gap exposure" v={pct(c.gap_exposure)} sub={`of its top-decile load in gap or post-restoration windows; ${c.restorations_30d} rostered restorations in 30 days`} />
        <Tile k="Data confidence" v={c.data.confidence} sub={`${c.data.metered ? `DT meter, ${pct(c.data.valid_share)} usable` : "no DT meter"} · lag ${c.data.lag_days} d · reading ${c.data.reading_age_days} d old · ${c.data.recorded_complaints_90d} recorded complaints`} />
      </dl>
    </article>
  );
}

const TRANSPARENT_NAME: Record<string, string> = {
  Q: "the quarterly peak-load review", B: "billed energy", R: "random order", S: "the simple physics rule over all hours",
  G: "the simple physics rule in gap windows", H: "event history from recorded complaints",
};

/** The registered headline (primary world, complete data): UrjaSetu against the best transparent method, which the
 *  summary names. When the claim is not supported, it says that the transparent method is the recommendation. */
export function headlineText(res: Flex4Results): string | null {
  const cls = res.gate.classification as { label: string; best_transparent_ranking?: string; best_transparent_outcome?: string };
  const d0 = res.headline?.contexts?.["primary/D0"];
  const r = cls.best_transparent_ranking;
  const o = cls.best_transparent_outcome;
  if (!d0 || !r || !o || d0.p_at_12.U === undefined || d0.p_at_12[r] === undefined
      || d0.avoided_gap_cih.U === undefined || d0.avoided_gap_cih[o] === undefined) return null;
  const name = (m: string) => `${TRANSPARENT_NAME[m] ?? m} (${m})`;
  const rec = !cls.label.startsWith("not supported") ? ""
    : r === o ? ` The honest recommendation is ${name(r)}, not UrjaSetu.`
      : ` The honest recommendation is ${name(r)} for ranking and ${name(o)} for outcome, not UrjaSetu.`;
  return `Primary world, complete data, ${d0.seeds} seeds. Top-12 hit rate: UrjaSetu ${pct(d0.p_at_12.U, 1)}; best transparent method, ${name(r)}, ${pct(d0.p_at_12[r], 1)}. `
    + `Avoided gap-window customer-hours per subdivision per 30 days: UrjaSetu ${n(d0.avoided_gap_cih.U, 0)}; ${o} ${n(d0.avoided_gap_cih[o], 0)}.${rec}`;
}

function GateBlock({ res, title }: { res: Flex4Results; title: string }) {
  const g = res.gate;
  const headline = headlineText(res);
  const claim = g.claim === "PASS" ? "supported" : g.claim === "FAIL" ? "not supported" : "not demonstrated";
  // the classification label repeats the claim ("not supported: ..."); show the claim once
  const label = g.classification.label.startsWith(`${claim}: `) ? g.classification.label.slice(claim.length + 2) : g.classification.label;
  return (
    <div className="gateblock">
      <h3 className="sub-h">{title}</h3>
      <p className={`flex-verdict ${g.claim === "PASS" ? "benefit" : g.claim === "FAIL" ? "harm" : ""}`}>
        <span className="flex-verdict-line">Claim: <b>{claim}</b> — {label}</span>
      </p>
      {headline && <p className="small gate-headline">{headline}</p>}
      <ul className="hyps" aria-label={`${title}: criteria`}>
        {Object.entries(g.verdicts).map(([k, v]) => (
          <li key={k}><span className={`chip ${verdictTone(v)}`}>{k} · {v}</span><span className="small">{CRITERIA[k] ?? k}</span></li>
        ))}
      </ul>
      <p className="xsmall muted">Source: <code>{res.source.run_dir}</code> · manifest SHA-256 <code>{res.source.manifest_sha256.slice(0, 16)}…</code> · engine {res.versions.engine} · fingerprint {res.versions.code_fingerprint}</p>
    </div>
  );
}

export function WatchlistView() {
  const [meta, setMeta] = useState<Flex4Meta | null>(null);
  const [seed, setSeed] = useState(965001);
  const [k, setK] = useState(12);
  const [budget, setBudget] = useState(300_000);
  const [variant, setVariant] = useState("D0");
  const [bundle, setBundle] = useState<Flex4Bundle | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [holdout, setHoldout] = useState<Flex4Results | null>(null);
  const [dev, setDev] = useState<Flex4Results | null>(null);

  useEffect(() => {
    // fetch only the summaries the server reports as published, so an unpublished one is not a failed request
    watchlistApi.meta().then((m) => {
      setMeta(m);
      if (m.results_available.holdout) watchlistApi.results().then(setHoldout).catch(() => setHoldout(null));
      if (m.results_available.dev) watchlistApi.devResults().then(setDev).catch(() => setDev(null));
    }).catch((e) => setError(describeProblem(e)));
  }, []);

  useEffect(() => {
    const ctl = new AbortController();
    setBusy(true);
    watchlistApi.run({ seed, k, budget, data_variant: variant }, ctl.signal)
      .then((b) => { setBundle(b); setError(null); setSel((s) => (s && b.step4_watchlist.some((c) => c.id === s) ? s : b.step4_watchlist[0]?.id ?? null)); })
      .catch((e) => { if (e?.code !== "aborted") setError(describeProblem(e)); })
      .finally(() => setBusy(false));
    return () => ctl.abort();
  }, [seed, k, budget, variant]);

  const seeds = useMemo(() => {
    const [a, z] = meta?.demo_seeds ?? [965001, 965010];
    return Array.from({ length: z - a + 1 }, (_, i) => a + i);
  }, [meta]);

  const b = bundle;
  const card = b?.step4_watchlist.find((c) => c.id === sel) ?? b?.step4_watchlist[0] ?? null;
  const action = card ? b?.step7_actions.find((a) => a.action === card.recommended.action) : undefined;
  const gapChart = b ? b.step2_gap_context.share_of_days_with_gap_by_hour.map((v, h) => ({ h: `${String(h).padStart(2, "0")}:00`, share: v * 100 })) : [];
  const request = { seed, k, budget, data_variant: variant };
  const u = b?.step11_outcomes.urjasetu;

  const download = () => {
    if (!b) return;
    const blob = new Blob([JSON.stringify({ request, report: b }, null, 1)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `urjasetu-flex4-watchlist-${b.provenance.run_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex-page">
      <header className="flex-top ink">
        <Brand sub="Transformer watch-list · Phase 4 prototype" />
        <nav aria-label="Site">
          <Link to="/">Home</Link>
          <Link to="/flex">Advisory flex lab</Link>
          <Link to="/app">Scenario simulator</Link>
        </nav>
        <span className="chip lg flex-sim" title={meta?.label ?? "SIMULATED"}>SIMULATED</span>
      </header>

      <main className="flex-main">
        <section className="flex-intro">
          <p className="eyebrow">Phase 4 prototype · decision support only · synthetic subdivision</p>
          <h1 className="l-h2">Which transformers will trip in the renewable-gap windows, and what can a crew do about it?</h1>
          <p>For a subdivision engineer: UrjaSetu ranks distribution transformers (DTs) by the chance of a <b>local protection operation</b> (an MCCB trip or fuse operation) inside the evening <b>renewable-gap window</b> or the 3 hours after a rostered restoration. It proposes the field action a crew could take within a limited visit and rupee budget. The subdivision, its loads and its outcomes are <b>simulated</b>. Nothing is integrated with a utility system and no work order is issued. Simple transparent methods are compared under the same budget, and the registered result below shows where UrjaSetu does <b>not</b> beat them.</p>
          <ol className="chain" aria-label="System to feeder to transformer">
            <li className="chain-col"><span className="chain-k">System</span><span>Renewable gap and SLDC curtailment drive the feeder roster</span><Ev k="CALIBRATED SYNTHETIC" /></li>
            <li className="chain-col"><span className="chain-k">Feeder</span><span>Rostered shedding and the restoration surge that follows</span><Ev k="SYNTHETIC ROSTER" /></li>
            <li className="chain-col"><span className="chain-k">Transformer</span><span>Circuit loading against the MCCB settings of the LT distribution box</span><Ev k="SOURCED SPEC · SIMULATED LOAD" /></li>
          </ol>
        </section>

        <nav className="journey panel" aria-label="Operator journey">
          <h2 className="sub-h">Operator journey</h2>
          <ol>{JOURNEY.map((j, i) => <li key={j}><a href={`#step-${i + 1}`}>{j}</a></li>)}</ol>
        </nav>

        {error && <div className="alert" role="alert"><b>Could not build the watch-list.</b> <span>{error}</span></div>}

        <Step n={1} title={JOURNEY[0]} intro="Each demonstration seed is one synthetic urban subdivision: 6 feeders, 120 DTs. The decision is taken at 00:00 IST on day 90 for the next 30 days. Calibration and holdout seeds cannot be opened here.">
          <div className="flex-controls">
            <label className="field">Subdivision (demonstration seed)
              <select value={seed} onChange={(e) => setSeed(Number(e.target.value))}>
                {seeds.map((s) => <option key={s} value={s}>SYN-SUBDIV-{s}</option>)}
              </select>
            </label>
            <label className="field">Forecast horizon
              <select value="30" disabled aria-describedby="horizon-note"><option value="30">30 days (registered)</option></select>
            </label>
            <label className="field">Field visits (K)
              <select value={k} onChange={(e) => setK(Number(e.target.value))}>
                {KS.map((x) => <option key={x} value={x}>{x} visits</option>)}
              </select>
            </label>
            <label className="field">Corrective budget
              <select value={budget} onChange={(e) => setBudget(Number(e.target.value))}>
                {BUDGETS.map((x) => <option key={x} value={x}>{x === 0 ? "₹0 (inspection only)" : inr(x)}</option>)}
              </select>
            </label>
            <label className="field">DT-meter data quality
              <select value={variant} onChange={(e) => setVariant(e.target.value)}>
                {Object.keys(VARIANT_LABEL).map((v) => <option key={v} value={v}>{VARIANT_LABEL[v]}</option>)}
              </select>
            </label>
            <span className="runstatus" role="status" aria-live="polite">{busy ? <><span className="spinner" aria-hidden="true" /> Simulating the subdivision…</> : b ? `Run ${b.provenance.run_id} · seed ${b.provenance.seed}` : ""}</span>
          </div>
          <p id="horizon-note" className="xsmall muted">The 30-day horizon, the 15-minute interval and IST are registered in protocol-v4 (docs/phase4/02). {b?.step1_area.note}</p>
        </Step>

        {b && (
          <>
            <Step n={2} title={JOURNEY[1]} ev={["SIMULATED", "HISTORY ONLY"]} intro={`${b.step2_gap_context.window}. The gap window W is when the system's deficit is above zero.`}>
              <dl className="fkv">
                <Tile k="Days with a gap window (28 d)" v={b.step2_gap_context.gap_days_28d} />
                <Tile k="Gap hours per day" v={n(b.step2_gap_context.mean_gap_hours_per_day, 2)} sub={`${n(b.step2_gap_context.gap_hours_28d, 1)} h in 28 days`} />
                <Tile k="Days with SLDC curtailment" v={b.step2_gap_context.curtailment_days_28d} />
                <Tile k="Exempt feeder" v={b.step2_gap_context.roster.exempt_feeder} sub="essential services; never rostered" />
              </dl>
              <div className="grid2">
                <div role="img" aria-label="Share of the last 28 days with a renewable-gap window, by hour of day">
                  <ResponsiveContainer width="100%" height={200}>
                    <BarChart data={gapChart} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                      <CartesianGrid stroke="var(--rule)" vertical={false} />
                      <XAxis dataKey="h" {...AXIS} interval={3} />
                      <YAxis {...AXIS} unit="%" width={44} />
                      <Tooltip {...TOOLTIP} formatter={(x: unknown) => [`${n(Number(x), 0)}% of days`, "Gap window"]} />
                      <Bar dataKey="share" fill="var(--red)" fillOpacity={0.7} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div className="scroll noborder">
                  <table className="flextable">
                    <caption className="sr-only">Rostered shedding by feeder, last 28 days</caption>
                    <thead><tr><th scope="col">Feeder</th><th scope="col">Shed events</th><th scope="col">Shed hours</th><th scope="col">Restorations</th><th scope="col">W_ext hours</th></tr></thead>
                    <tbody>{b.step2_gap_context.feeders.map((f) => (
                      <tr key={f.feeder}><th scope="row">{f.feeder}{f.exempt && <span className="chip sm info">exempt</span>}</th><td className="num">{f.shed_events_28d}</td><td className="num">{n(f.shed_hours_28d, 1)}</td><td className="num">{f.restorations_28d}</td><td className="num">{n(f.w_ext_hours_28d, 1)}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              </div>
              <p className="small regime-note"><b>How the gap reaches a DT.</b> {b.step2_gap_context.caveat}</p>
              <p className="xsmall muted">{b.step2_gap_context.roster.rule}</p>
            </Step>

            <Step n={3} title={JOURNEY[2]} ev={["SYNTHETIC", "DECISION-TIME DATA"]}>
              <dl className="fkv">
                <Tile k="Transformers" v={b.step3_population.dts} sub={`${b.step3_population.feeders.length} feeders`} />
                <Tile k="With a DT meter" v={pct(b.step3_population.completeness.metered_share)} />
                <Tile k="Usable meter blocks (metered DTs, 28 d)" v={pct(b.step3_population.completeness.mean_valid_share_28d_metered)} sub={`${VARIANT_LABEL[b.step3_population.completeness.data_variant]}`} />
                <Tile k="Meter lag" v={`${b.step3_population.completeness.lag_days} day${b.step3_population.completeness.lag_days === 1 ? "" : "s"}`} />
                <Tile k="Circuit readings older than 90 days" v={b.step3_population.completeness.readings_older_than_90d} />
                <Tile k="Confidence High / Medium / Low" v={`${b.step3_population.completeness.confidence_counts.High} / ${b.step3_population.completeness.confidence_counts.Medium} / ${b.step3_population.completeness.confidence_counts.Low}`} />
              </dl>
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">Feeders and data completeness</caption>
                  <thead><tr><th scope="col">Feeder</th><th scope="col">Dominant area</th><th scope="col">DTs</th><th scope="col">Metered</th><th scope="col">Usable meter blocks</th></tr></thead>
                  <tbody>{b.step3_population.feeders.map((f) => (
                    <tr key={f.feeder}><th scope="row">{f.feeder}{f.exempt && <span className="chip sm info">exempt</span>}</th><td>{f.dominant_area}</td><td className="num">{f.dts}</td><td className="num">{f.metered}</td><td className="num">{pct(f.mean_valid_share_28d)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Step>

            <Step n={4} title={JOURNEY[3]} ev={["SIMULATED", "NOT ISSUED"]} intro="UrjaSetu's risk list: P(gap-window protection event in 30 days) from its twin (ties by recorded complaints, then consequence). Select a row to open its asset card.">
              <div className="scroll noborder">
                <table className="flextable watch">
                  <caption className="sr-only">Top {b.step4_watchlist.length} transformers by risk</caption>
                  <thead><tr><th scope="col">Rank</th><th scope="col">Transformer</th><th scope="col">Rating</th><th scope="col">P(event)</th><th scope="col">Consequence (CIH)</th><th scope="col">Confidence</th><th scope="col">Likely action</th><th scope="col">Status</th></tr></thead>
                  <tbody>{b.step4_watchlist.map((c) => (
                    <tr key={c.id} className={c.id === card?.id ? "on" : ""}>
                      <td className="num">{c.rank}</td>
                      <th scope="row"><button type="button" className="linkbtn" aria-pressed={c.id === card?.id} onClick={() => setSel(c.id)}>{c.id}</button></th>
                      <td>{c.kva} kVA · {c.area}</td>
                      <td className="num">{pct(c.p_event)}</td>
                      <td className="num">{n(c.consequence_gap_cih, 0)}</td>
                      <td>{c.data.confidence}</td>
                      <td>{ACTION_LABEL[c.recommended.action] ?? c.recommended.action}</td>
                      <td><span className="chip sm harm">NOT ISSUED</span></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            </Step>

            <Step n={5} title={JOURNEY[4]} ev={["SIMULATED"]}>
              {card ? <CardView c={card} /> : <p className="empty">No transformer selected.</p>}
            </Step>

            <Step n={6} title={JOURNEY[5]} intro="Reason codes come from the twin's own estimates and the decision-time data. A reason is an explanation, not proof.">
              {card && <ul className="why" aria-label={`Reasons for ${card.id}`}>{card.reasons.map((r) => <li key={r}><code>{r.split(":")[0]}</code>{r.includes(":") ? `: ${r.split(":").slice(1).join(":").trim()}` : ""}</li>)}</ul>}
            </Step>

            <Step n={7} title={JOURNEY[6]} ev={["ASSUMPTION COSTS", "POLICY"]} intro="The field rule is identical for every method, and it decides on the visit's own measurement. UrjaSetu's 'likely action' is only its prediction of that outcome.">
              {card && (
                <div className="flex-verdict">
                  <p className="flex-verdict-line"><b>{card.id}: {ACTION_LABEL[card.recommended.action] ?? card.recommended.action}</b> — {card.recommended.note}</p>
                  <p className="small">{card.recommended.feasibility}. Estimated cost {inr(card.recommended.estimated_cost)}{card.recommended.capex_proposed > 0 ? `; capital proposed ${inr(card.recommended.capex_proposed)} (never a benefit inside the horizon)` : ""}{card.recommended.lead_days ? `; lead time ${card.recommended.lead_days[0]}–${card.recommended.lead_days[1]} days` : ""}{card.recommended.receiver ? `; receiver ${card.recommended.receiver}, ${pct(card.recommended.share_moved)} of the circuit moved` : ""}. Twin's expected avoided gap CIH: {n(card.recommended.expected_avoided_gap_cih, 0)}.</p>
                  {action && <p className="small"><b>Prerequisites:</b> {action.prerequisites}. <b>Who:</b> {action.who}.</p>}
                </div>
              )}
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">The action catalogue</caption>
                  <thead><tr><th scope="col">Action</th><th scope="col">Prerequisites</th><th scope="col">Time</th><th scope="col">Cost</th><th scope="col">Electrical change</th><th scope="col">When it fails</th></tr></thead>
                  <tbody>{b.step7_actions.map((a) => (
                    <tr key={a.action}><th scope="row">{a.label}</th><td className="small">{a.prerequisites}</td><td className="small">{a.time}</td><td className="small">{a.cost}</td><td className="small">{a.electrical_change}</td><td className="small">{a.failure}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Step>

            <Step n={8} title={JOURNEY[7]} ev={["POLICY"]} intro={b.step8_budget.rule}>
              <dl className="fkv">
                <Tile k="Visits" v={b.step8_budget.k} sub={`${inr(b.step8_budget.visit_cost)} each, 2 a day from day 90`} />
                <Tile k="Corrective budget" v={inr(b.step8_budget.budget)} />
                <Tile k="Predicted corrective spend" v={inr(b.step8_budget.plan.at(-1)?.cumulative_predicted_spend ?? 0)} />
              </dl>
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">UrjaSetu's visit plan</caption>
                  <thead><tr><th scope="col">Visit</th><th scope="col">Day</th><th scope="col">Transformer</th><th scope="col">Predicted action</th><th scope="col">Predicted cost</th><th scope="col">Within budget</th><th scope="col">Cumulative</th><th scope="col">Expected avoided CIH</th></tr></thead>
                  <tbody>{b.step8_budget.plan.map((r) => (
                    <tr key={r.visit}><td className="num">{r.visit}</td><td className="num">{r.day}</td><th scope="row">{r.id}</th><td>{ACTION_LABEL[r.predicted_action] ?? r.predicted_action}</td><td className="num">{inr(r.predicted_cost)}</td><td>{r.predicted_action === "watch" || r.predicted_action === "augment" ? "—" : r.within_budget ? "yes" : "no: deferred"}</td><td className="num">{inr(r.cumulative_predicted_spend)}</td><td className="num">{n(r.expected_avoided_gap_cih, 0)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Step>

            <Step n={9} title={JOURNEY[8]} ev={["SIMULATED", "HINDSIGHT"]} intro={`Every method gets the same ${b.step8_budget.k} visits, the same ${inr(b.step8_budget.budget)} budget, the same field rule, costs, world and roster. Hit rate and missed critical DTs use the simulated outcome, which no method saw.`}>
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">Methods compared under the same budget, this subdivision</caption>
                  <thead><tr><th scope="col">Method</th><th scope="col">Kind</th><th scope="col">Top-{b.step8_budget.k} hit rate</th><th scope="col">Missed critical</th><th scope="col">False alerts</th><th scope="col">Avoided gap CIH</th><th scope="col">Avoided all-hours CIH</th><th scope="col">Corrective spend</th><th scope="col">Harmed DTs</th></tr></thead>
                  <tbody>{b.step9_comparison.map((r) => (
                    <tr key={r.method} className={r.kind === "oracle" ? "oracle" : r.method === "U" ? "on" : ""}>
                      <th scope="row"><abbr title={r.label}>{r.method}</abbr> <span className="xsmall muted">{r.label}</span></th>
                      <td className="small">{KIND_LABEL[r.kind] ?? r.kind}</td>
                      <td className="num">{pct(r.p_at_k)}</td><td className="num">{r.missed_critical}</td><td className="num">{r.false_alerts}</td>
                      <td className="num">{n(r.avoided_gap_cih, 0)}</td><td className="num">{n(r.avoided_all_cih, 0)}</td>
                      <td className="num">{inr(r.spend_corrective)}</td><td className="num">{r.harmed_dts}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
              <p className="small">{comparisonText(b.step9_comparison)}</p>
            </Step>

            <p className="outcome-banner" role="note"><b>{b.outcome_label}.</b> Steps 10–12 show what the synthetic truth says happened. No method saw it, and none of it happened in a real network.</p>

            <Step n={10} title={JOURNEY[9]} ev={["SIMULATED", "HINDSIGHT"]} intro="UrjaSetu's visits in order: what the field rule decided on each visit's measurement, what was executed within the budget and whether it took effect inside the 30 days.">
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">Simulated work orders from UrjaSetu's plan (not issued)</caption>
                  <thead><tr><th scope="col">Visit</th><th scope="col">Day</th><th scope="col">Transformer</th><th scope="col">Field-rule action</th><th scope="col">Executed</th><th scope="col">Cost</th><th scope="col">Lead (days)</th><th scope="col">In horizon</th><th scope="col">Note</th></tr></thead>
                  <tbody>{b.step10_simulation.records.map((r) => (
                    <tr key={r.rank}><td className="num">{r.rank}</td><td className="num">{r.visit_day}</td><th scope="row">{r.dt}</th><td>{ACTION_LABEL[r.action] ?? r.action}{r.receiver ? ` → ${r.receiver}` : ""}</td><td>{r.executed ? "yes" : r.deferred ? "deferred (budget)" : "—"}</td><td className="num">{inr(r.executed ? r.cost : r.deferred_cost)}</td><td className="num">{r.lead_days || "—"}</td><td>{r.executed ? (r.effective_in_horizon ? "yes" : "no") : "—"}</td><td className="xsmall">{r.note}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Step>

            <Step n={11} title={JOURNEY[10]} ev={["SIMULATED", "HINDSIGHT"]} intro="Avoided = no action − with the plan; positive is better. Planned-works customer-hours count against the plan in the all-hours figure.">
              {u && (
                <dl className="fkv">
                  <Tile k="Avoided gap-window CIH" v={signed(u.avoided_gap_cih, 0)} sub={`no action: ${n(b.step11_outcomes.no_action.gap_cih, 0)} CIH, ${b.step11_outcomes.no_action.dts_with_gap_event} DTs with an event`} />
                  <Tile k="Avoided all-hours CIH (planned works counted)" v={signed(u.avoided_all_cih, 0)} sub={`planned-works customer-hours ${n(u.planned_cih, 0)}`} />
                  <Tile k="Protection operations avoided" v={signed(u.avoided_events, 0)} sub={`of ${b.step11_outcomes.no_action.events} with no action`} />
                  <Tile k="Unserved energy avoided" v={`${signed(u.avoided_unserved_kwh, 0)} kWh`} />
                  <Tile k="Money: visits + corrective" v={`${inr(u.spend_visits)} + ${inr(u.spend_corrective)}`} sub={`deferred ${inr(u.deferred_cost)}; capital proposed ${inr(u.capex_proposed)}`} />
                  <Tile k="Transfers executed / receivers harmed" v={`${u.transfers_executed} / ${u.receiver_harm}`} />
                </dl>
              )}
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">Visited and affected transformers: electrical change</caption>
                  <thead><tr><th scope="col">Transformer</th><th scope="col">Gap CIH, no action</th><th scope="col">Gap CIH, with plan</th><th scope="col">Operations, no action</th><th scope="col">Operations, with plan</th><th scope="col">Hours above rating, no action</th><th scope="col">Hours above rating, with plan</th></tr></thead>
                  <tbody>{b.step10_simulation.per_dt.map((r) => (
                    <tr key={r.id}><th scope="row">{r.id}</th><td className="num">{n(r.no_action_gap_cih, 0)}</td><td className="num">{n(r.with_plan_gap_cih, 0)}</td><td className="num">{r.no_action_events}</td><td className="num">{r.with_plan_events}</td><td className="num">{n(r.no_action_hours_over_100pc, 1)}</td><td className="num">{n(r.with_plan_hours_over_100pc, 1)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Step>

            <Step n={12} title={JOURNEY[11]} ev={["SIMULATED", "HINDSIGHT"]} intro={b.step12_adverse.note}>
              <div className="grid2">
                <div>
                  <h3 className="sub-h">False alerts in the top {b.step8_budget.k} ({b.step12_adverse.false_alerts.length})</h3>
                  {b.step12_adverse.false_alerts.length ? <ul className="why">{b.step12_adverse.false_alerts.map((f) => <li key={f.id}><b>{f.id}</b> (rank {f.rank}, P {pct(f.p_event)}, {f.confidence}): {f.reasons[0] ?? "—"}</li>)}</ul> : <p className="small">None in this subdivision.</p>}
                </div>
                <div>
                  <h3 className="sub-h">Critical DTs outside the top {b.step8_budget.k} ({b.step12_adverse.missed_critical.length})</h3>
                  {b.step12_adverse.missed_critical.length ? <ul className="why">{b.step12_adverse.missed_critical.map((f) => <li key={f.id}><b>{f.id}</b>: rank {f.rank}, {n(f.no_action_gap_cih, 0)} gap CIH, P {pct(f.p_event)}, {f.metered ? "metered" : "no DT meter"}, {f.recorded_complaints_90d} recorded complaints</li>)}</ul> : <p className="small">None in this subdivision.</p>}
                </div>
              </div>
              <p className="small">Harmed DTs: {b.step12_adverse.harmed_dts.length ? b.step12_adverse.harmed_dts.join(", ") : "none"}. Receivers with more operations: {b.step12_adverse.receivers_with_more_operations.length ? b.step12_adverse.receivers_with_more_operations.join(", ") : "none"}.</p>
            </Step>

            <Step n={13} title={JOURNEY[12]} ev={["SIMULATED"]}>
              <dl className="fkv prov">
                <Tile k="Run ID" v={b.provenance.run_id} sub={b.provenance.cache} />
                <Tile k="Subdivision · seed" v={`${b.step1_area.subdivision} · ${b.provenance.seed_purpose}`} />
                <Tile k="Code commit" v={b.provenance.git_commit ? b.provenance.git_commit.slice(0, 12) : "unknown"} sub={b.provenance.git_dirty ? "working tree had uncommitted changes" : "clean tree"} />
                <Tile k="Engine · protocol · fingerprint" v={`${b.provenance.versions.engine} · ${b.provenance.versions.protocol}`} sub={`fingerprint ${b.provenance.versions.code_fingerprint}`} />
                <Tile k="Time zone · interval" v={`${b.provenance.time_zone} · ${b.provenance.interval}`} />
                <Tile k="Protection archetype" v="Urban LT distribution box" sub={b.provenance.protection_archetype} />
                <Tile k="Computed" v={b.provenance.computed_at_utc} />
              </dl>
              <div className="ctl-row">
                <button type="button" className="btn primary" onClick={download}>Download this report (JSON)</button>
                <code className="xsmall">POST /api/flex4/runs {JSON.stringify(request)}</code>
              </div>
            </Step>
          </>
        )}

        <section className="panel" aria-labelledby="registered-h">
          <div className="panel-h"><div>
            <h2 id="registered-h">Registered result: does UrjaSetu beat the simple methods?</h2>
            <p className="small muted">Protocol-v4 (docs/phase4/02): thresholds fixed before any run; the holdout ran once, from the registered commit. 95% seed-level bootstrap intervals. A FAIL here outranks any single subdivision above.</p>
          </div></div>
          {holdout ? <GateBlock res={holdout} title="Holdout seeds 969001–969060 (confirmatory, run once)" /> : <p className="empty">The protocol-v4 holdout result is not published yet (see RUNNING.md).</p>}
          {dev && <GateBlock res={dev} title="Development seeds 961001–961040 (exploratory; used to tune UrjaSetu)" />}
        </section>

        <section className="flex-notes small muted">
          <p><b>What this is not.</b> Not an MSEDCL system and not endorsed by MSEDCL, Schneider Electric or any DISCOM. The transformer IDs, loads, meters, complaints and outcomes are synthetic. No work order, switching instruction or field action is created, and no asset has been inspected, rebalanced, transferred or upgraded. The protection settings come from the published MSEDCL urban LT distribution box specification (MMC:MSC/DB/01/2018) and IS 13703. The trip timing inside the specification's band is an assumption. Results are for synthetic subdivisions and are not scaled to Maharashtra. Assumptions and limitations: <code>docs/phase4/</code>.</p>
        </section>
      </main>
    </div>
  );
}
