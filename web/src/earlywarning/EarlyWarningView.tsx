import { useEffect, useMemo, useState, type ReactNode } from "react";
import { describeProblem } from "../api";
import { n, pct, signed } from "../format";
import { Link } from "../router";
import { Brand } from "../ui/Brand";
import {
  EXCLUSION, GATES, REASON, WORLD_TYPE, earlyWarningApi,
  type ActionStatus, type CompareRow, type DIMeta, type DIReport, type DIResults, type FullGateRow, type ListCard,
  type Outcome, type TrackPResults,
} from "./earlyWarningApi";
import "../styles/app.css";
import "../styles/flex.css";
import "../styles/watchlist.css";
import "../styles/earlywarning.css";

// The di-5.0 operator workbench (docs/phase5/08). Every world here is SYNTHETIC; the list is a PROPOSED inspection
// list and nothing is issued, simulated as done, authorised or done in the field.
export const JOURNEY = [
  "Choose the dataset, week and horizon", "Coverage, freshness and data quality this week",
  "The proposed inspection list at a fixed budget", "Event history known at the time", "Trend, risk and uncertainty",
  "Why each location is on the list", "Suggested inspection, and what has not happened",
  "Event history's own list at the same budget", "Compare methods at the same budget",
  "Retrospective outcome for this week", "Subgroups and abstention over the evaluation period",
  "Reproducible report and provenance",
] as const;

export const STATUS_LADDER: { key: keyof ActionStatus; label: string }[] = [
  { key: "recommendation", label: "Recommendation" }, { key: "simulated_action", label: "Simulated action" },
  { key: "authorised_action", label: "Authorised action" }, { key: "completed_field_action", label: "Completed field action" },
];

const KIND_TONE: Record<string, string> = { "comparator (event history)": "hist", UrjaSetu: "ours", "no-skill control": "ctl", "upper bound (method check)": "oracle" };
const verdictTone = (v: string) => (v === "PASS" ? "benefit" : v === "FAIL" ? "harm" : "neutral");
const p0 = (v: number | null | undefined, d = 0) => (v === null || v === undefined ? "n/a" : pct(v, d));

function Ev({ k }: { k: string }) {
  const tone = /ASSUMED/.test(k) ? "assume" : /PROPOSED|RETROSPECTIVE/.test(k) ? "hypo" : /REAL PUBLIC DATA|PROXY/.test(k) ? "illus" : "sim";
  return <span className={`tag ${tone} ev`}>{k}</span>;
}

function Step({ n: i, title, ev, intro, children }: { n: number; title: string; ev?: string[]; intro?: ReactNode; children: ReactNode }) {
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

function Tile({ k, v, sub }: { k: string; v: ReactNode; sub?: ReactNode }) {
  return <div className="tile"><dt>{k}</dt><dd className="num">{v}</dd>{sub && <dd className="xsmall muted">{sub}</dd>}</div>;
}

export function outcomeText(o: Outcome): string {
  if (!o.label_known) return "unknown (too few evening-observed days)";
  if (!o.evening_interruption) return "no evening interruption";
  const when = o.first_event_hours_after_as_of === null ? "" : `, first ${n(o.first_event_hours_after_as_of, 0)} h after as_of`;
  return `evening interruption${o.severe ? " (severe)" : ""}${when}`;
}

/** One-line reading of this world's equal-budget comparison. Never claims more than this one world shows. */
export function comparisonText(rows: CompareRow[], hStar: string): string {
  const sys = rows.find((r) => r.method === "system");
  const h = rows.find((r) => r.method === "H*");
  if (!sys || !h || sys.p_at_k === null || h.p_at_k === null) return "";
  const d = Math.round((sys.p_at_k - h.p_at_k) * 100);
  const lead = d > 0 ? `${d} more` : d < 0 ? `${-d} fewer` : "the same number of";
  return `In this one synthetic world, over the 44 evaluation weeks, UrjaSetu's policy found ${lead} next-week evening interruptions per 100 inspections than event history (${hStar}) at the same budget: ${pct(sys.p_at_k, 1)} against ${pct(h.p_at_k, 1)}. One world proves nothing: the registered holdout decides the claim.`;
}

function CardView({ c, deferred }: { c: ListCard; deferred: boolean }) {
  const [lo, hi] = c.band_p10_p90 ?? [null, null];
  return (
    <article className="assetcard" aria-labelledby={`card-${c.location}`}>
      <header>
        <h3 id={`card-${c.location}`}>#{c.rank} · {c.location}</h3>
        <span className="chip info">{c.status}</span>
      </header>
      <p className="xsmall muted">{c.area} · region {c.region} · a synthetic monitored premise, not a DT, feeder or real customer</p>
      <dl className="fkv">
        <Tile k="P(evening interruption next week)" v={p0(c.p_event_next_week, 0)}
          sub={<>{lo !== null && hi !== null ? `band P10–P90 ${pct(lo, 0)}–${pct(hi, 0)}` : "no band"}{deferred ? " · UrjaSetu's estimate; this week's list is event history's (deferred)" : ""}</>} />
        <Tile k="Confidence" v={c.confidence} sub={c.flags.length ? c.flags.join(" · ") : "no flag"} />
        <Tile k="Rank: UrjaSetu · event history" v={`${c.m_rank ?? "—"} · ${c.h_star_rank ?? "—"}`} sub="in the quiet set, best first" />
      </dl>
    </article>
  );
}

/** What neither S-5 nor its no-label null can show (the independent red team, docs/phase5/11 §5 finding 5). */
export const E2_LIMIT = "Neither S-5 nor this null can show that no input leaks: both run the same procedure. The direct check is a narrow unit test (docs/phase5/07 §10).";

/**
 * Erratum E2's reading of S-5, declared before the holdout (docs/phase5/05 B3). It explains a verdict and never
 * changes one: a FAIL whose (statistic − no-label null) interval contains 0 stays a FAIL.
 */
export function e2Text(g: FullGateRow | undefined): string | null {
  const d = g?.descriptive_gate_minus_null;
  if (!g || !d || d.mean == null || d.lo == null || d.hi == null) return null;
  const nl = g.descriptive_no_label_null;
  const nums = `${nl?.mean != null ? `No-label null ${n(nl.mean, 3)} [${n(nl.lo ?? null, 3)}, ${n(nl.hi ?? null, 3)}]; ` : ""}`
    + `statistic − null ${signed(d.mean, 3)} [${signed(d.lo, 3)}, ${signed(d.hi, 3)}]`;
  if (d.lo > 0) return `${nums}: above the no-label null, so possible leakage. No Track P run may follow until it is explained (erratum E2).`;
  if (d.hi < 0) return `${nums}: below the no-label null. Erratum E2 declared no reading for this case; the ${g.verdict} stands as registered.`;
  return g.verdict === "FAIL"
    ? `${nums}. The FAIL stands as registered. It matches the no-label null, so it is not evidence of leakage (erratum E2, declared before the holdout). ${E2_LIMIT}`
    : `${nums}: within the no-label null (erratum E2). ${E2_LIMIT}`;
}

function GateBlock({ res, title }: { res: DIResults; title: string }) {
  const h = res.headline;
  const gates = h.gates ?? {};
  const types = Object.entries(h.world_types);
  const e2 = e2Text(res.gate?.gates?.["S-5"]);
  return (
    <div className="gateblock">
      <h3 className="sub-h">{title}</h3>
      {h.verdict && <p className={`flex-verdict ${h.verdict.startsWith("The method behaves") ? "benefit" : "harm"}`}><span className="flex-verdict-line">Verdict: <b>{h.verdict}</b></span></p>}
      <ul className="hyps" aria-label={`${title}: gates`}>
        {Object.entries(gates).map(([k, g]) => (
          <li key={k}><span className={`chip ${verdictTone(g.verdict)}`}>{k} · {g.verdict}</span>
            <span className="small">{GATES[k] ?? k}{g.mean !== undefined && g.mean !== null ? ` — mean ${n(g.mean, 3)} [${n(g.lo ?? null, 3)}, ${n(g.hi ?? null, 3)}]` : ""}
              {k === "S-5" && e2 && <span className="e2-note">{e2}</span>}</span></li>
        ))}
      </ul>
      {types.length > 0 && (
        <div className="scroll noborder">
          <table className="flextable">
            <caption className="sr-only">{title}: mean precision at the budget by world type (new-problem list)</caption>
            <thead><tr><th scope="col">World type</th><th scope="col">Worlds</th><th scope="col">Prevalence</th><th scope="col">Random</th><th scope="col">Event history (H*)</th><th scope="col">UrjaSetu (M)</th><th scope="col">UrjaSetu policy</th><th scope="col">With gap (MG)</th><th scope="col">Oracle</th></tr></thead>
            <tbody>{types.map(([t, r]) => (
              <tr key={t}><th scope="row">{t} <span className="xsmall muted">{WORLD_TYPE[t] ?? ""}</span></th><td className="num">{r.worlds}</td><td className="num">{p0(r.prevalence_new, 1)}</td>
                <td className="num">{p0(r.p_at_k_new.R, 1)}</td><td className="num">{p0(r.p_at_k_new["H*"], 1)}</td><td className="num">{p0(r.p_at_k_new.M, 1)}</td>
                <td className="num">{p0(r.p_at_k_new.system, 1)}</td><td className="num">{p0(r.p_at_k_new.MG, 1)}</td><td className="num">{p0(r.p_at_k_new.Oracle, 1)}</td></tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <p className="xsmall muted">Source: <code>{res.source.run_dir}</code> · manifest SHA-256 <code>{res.source.manifest_sha256.slice(0, 16)}…</code> · engine {res.versions.engine} · fingerprint {res.versions.code_fingerprint}</p>
    </div>
  );
}

function TrackPBlock({ meta, res }: { meta: DIMeta | null; res: TrackPResults | null }) {
  if (!res) {
    return (
      <div className="gateblock">
        <h3 className="sub-h">Track P: Prayas ESMI minute-wise voltage <Ev k="REAL PUBLIC DATA" /></h3>
        <p className="small">Status: <b>{meta?.track_p.status ?? "not run"}</b>. No real-data result exists, so nothing beyond the synthetic method test on this page may be claimed.</p>
      </div>
    );
  }
  return (
    <div className="gateblock">
      <h3 className="sub-h">Track P: Prayas ESMI minute-wise voltage, holdout run once <Ev k="REAL PUBLIC DATA" /></h3>
      <p className="flex-verdict"><span className="flex-verdict-line">Verdict: <b>{res.gate.verdict}</b></span></p>
      <ul className="hyps" aria-label="Track P gates">
        {Object.entries(res.gate.gates ?? {}).map(([k, g]) => (
          <li key={k}><span className={`chip ${verdictTone(g.verdict)}`}>{k} · {g.verdict}</span><span className="small">{GATES[k] ?? k}</span></li>
        ))}
      </ul>
      {res.gate.gap_specific_claim && <p className="small">Renewable-gap claim: {res.gate.gap_specific_claim}.</p>}
      <p className="xsmall muted">Source: <code>{res.source.run_dir}</code> · manifest SHA-256 <code>{res.source.manifest_sha256.slice(0, 16)}…</code></p>
    </div>
  );
}

export function EarlyWarningView() {
  const [meta, setMeta] = useState<DIMeta | null>(null);
  const [seed, setSeed] = useState(975001);
  const [week, setWeek] = useState(82);
  const [report, setReport] = useState<DIReport | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // the request whose answer (report or error) is on screen; busy while the current request differs
  const [doneKey, setDoneKey] = useState<string | null>(null);
  const requestKey = `${seed}|${week}`;
  const busy = doneKey !== requestKey;
  const [holdout, setHoldout] = useState<DIResults | null>(null);
  const [dev, setDev] = useState<DIResults | null>(null);
  const [trackP, setTrackP] = useState<TrackPResults | null>(null);

  useEffect(() => {
    // fetch only the summaries the server reports as published, so an unpublished one is not a failed request
    earlyWarningApi.meta().then((m) => {
      setMeta(m);
      if (m.results_available.holdout) earlyWarningApi.results().then(setHoldout).catch(() => setHoldout(null));
      if (m.results_available.dev) earlyWarningApi.devResults().then(setDev).catch(() => setDev(null));
      if (m.results_available.track_p) earlyWarningApi.trackP().then(setTrackP).catch(() => setTrackP(null));
    }).catch((e) => setError(describeProblem(e)));
  }, []);

  useEffect(() => {
    const ctl = new AbortController();
    const key = `${seed}|${week}`;
    earlyWarningApi.run({ seed, week }, ctl.signal)
      .then((r) => {
        setReport(r); setError(null); setDoneKey(key);
        setSel((s) => (s && r.list.some((c) => c.location === s) ? s : r.list[0]?.location ?? null));
      })
      .catch((e) => { if (e?.code !== "aborted") { setError(describeProblem(e)); setDoneKey(key); } });
    return () => ctl.abort();
  }, [seed, week]);

  const weeks = useMemo(() => {
    const [a, z] = meta?.weeks ?? [60, 103];
    return Array.from({ length: z - a + 1 }, (_, i) => a + i);
  }, [meta]);
  const seeds = meta?.demo_seeds ?? [{ seed: 975001, world_type: "I" }, { seed: 975002, world_type: "N" }, { seed: 975003, world_type: "G" }, { seed: 975004, world_type: "IW" }];

  const r = report;
  const card = r?.list.find((c) => c.location === sel) ?? r?.list[0] ?? null;
  const deferred = r?.week.deferred_to_history ?? false;
  const request = { seed, week };

  const download = () => {
    if (!r) return;
    const blob = new Blob([JSON.stringify({ request, report: r }, null, 1)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `urjasetu-di-workbench-${r.provenance.run_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex-page">
      <header className="flex-top ink">
        <Brand sub="Inspection-priority workbench · Phase 5 prototype" />
        <nav aria-label="Site">
          <Link to="/">Home</Link>
          <Link to="/watchlist">Transformer watch-list</Link>
          <Link to="/flex">Advisory flex lab</Link>
          <Link to="/app">Scenario simulator</Link>
        </nav>
        <span className="chip lg flex-sim" title={meta?.label ?? "SYNTHETIC"}>SYNTHETIC</span>
      </header>

      <main className="flex-main">
        <section className="flex-intro">
          <p className="eyebrow">Phase 5 prototype · decision support only · synthetic known-truth worlds</p>
          <h1 className="l-h2">Which monitored premises should a crew inspect this week, and is that list better than event history?</h1>
          <p>Every Monday at 00:00 UrjaSetu ranks the monitored premises that had <b>no evening interruption in the last 28 days</b> (the quiet set) by the chance of a sustained evening interruption (18:00–21:59, 16 minutes or more) in the coming week. It uses the event history known at that time plus supply-quality signals from minute-wise voltage. The list is capped at a fixed budget of 5% of the eligible premises. Event history ranked the same way at the same budget is the comparator. When event history did better over the last 13 weeks with known outcomes, UrjaSetu <b>defers</b> to it.</p>
          <ul className="ev-legend" aria-label="Evidence classes on this page">
            <li><Ev k="SYNTHETIC" /> Every world on this page: generated with a known truth, not ESMI, utility or customer data.</li>
            <li><Ev k="ASSUMED" /> The world's parameters: hazard rates, the strength of the voltage precursor, roster behaviour.</li>
            <li><Ev k="REAL PUBLIC DATA" /> Prayas ESMI v2.0 (Track P): {meta?.results_available.track_p ? "published below" : "not run; the two registrations (P5-16, P5-17) are made (05 Part C) and the owner's download comes next"}.</li>
            <li><Ev k="PUBLIC-DATA PROXY" /> IEX evening prices as a stand-in for system stress (Track P only): not run.</li>
            <li><Ev k="PROPOSED" /> Every list entry. Nothing is issued, and no inspection has been simulated, authorised or done.</li>
          </ul>
        </section>

        <nav className="journey panel" aria-label="Operator journey">
          <h2 className="sub-h">Operator journey</h2>
          <ol>{JOURNEY.map((j, i) => <li key={j}><a href={`#step-${i + 1}`}>{j}</a></li>)}</ol>
        </nav>

        {error && <div className="alert" role="alert"><b>Could not build the workbench report.</b> <span>{error}</span></div>}

        <Step n={1} title={JOURNEY[0]} ev={["SYNTHETIC", "ASSUMED"]} intro="Each demonstration seed is one synthetic world of 160 monitored premises over 728 days. Calibration and holdout seeds cannot be opened here. The horizon is fixed by protocol-v5 (docs/phase5/05).">
          <div className="flex-controls">
            <label className="field">World (demonstration seed)
              <select value={seed} onChange={(e) => setSeed(Number(e.target.value))}>
                {seeds.map((s) => <option key={s.seed} value={s.seed}>SYN-{s.seed} · {s.world_type}: {WORLD_TYPE[s.world_type] ?? ""}</option>)}
              </select>
            </label>
            <label className="field">Week (as_of Monday 00:00)
              <select value={week} onChange={(e) => setWeek(Number(e.target.value))}>
                {weeks.map((w) => <option key={w} value={w}>Week {w}</option>)}
              </select>
            </label>
            <label className="field">Forecast horizon
              <select value="7" disabled aria-describedby="horizon-note"><option value="7">The next 7 days (registered)</option></select>
            </label>
            <span className="runstatus" role="status" aria-live="polite">{busy ? <><span className="spinner" aria-hidden="true" /> Evaluating the world…</> : r ? `Run ${r.provenance.run_id} · seed ${r.provenance.seed} · week ${r.week.week}` : ""}</span>
          </div>
          {r && (
            <dl className="fkv">
              <Tile k="Dataset" v={r.provenance.dataset} sub={`world type ${r.provenance.world_type}: ${WORLD_TYPE[r.provenance.world_type] ?? ""}`} />
              <Tile k="Unit (asset)" v="Monitored premise" sub={r.provenance.unit} />
              <Tile k="Decision time" v={r.provenance.as_of} sub={`latest usable day ${r.provenance.latest_usable_day} (${r.provenance.latency_days}-day data latency)`} />
              <Tile k="Horizon" v="7 days" sub={r.provenance.horizon} />
            </dl>
          )}
          <p id="horizon-note" className="xsmall muted">Evening window 18:00–21:59. A sustained interruption is 16 minutes or more of no supply (below 131 V). The label is known only when at least 5 of the 7 evenings were observed.</p>
        </Step>

        {r && (
          <>
            <Step n={2} title={JOURNEY[1]} ev={["SYNTHETIC"]} intro="A premise is eligible only if its data are fresh and complete enough. Excluded premises are never listed; each carries a code. The quiet set is the eligible premises with no evening interruption in the last 28 days and at least 20 evening-observed days.">
              <dl className="fkv">
                <Tile k="Eligible premises" v={r.week.eligible} sub="of 160" />
                <Tile k="Quiet set (new-problem list)" v={r.week.quiet} sub="no evening interruption in 28 days" />
                <Tile k="Budget K" v={r.week.budget_k} sub={`5% of the eligible premises; list size ${r.week.new_problem_list_size}`} />
              </dl>
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">Premises excluded this week, by code</caption>
                  <thead><tr><th scope="col">Code</th><th scope="col">Meaning</th><th scope="col">Premises</th><th scope="col">Examples</th></tr></thead>
                  <tbody>{Object.entries(r.excluded).map(([c, k]) => (
                    <tr key={c}><th scope="row"><code>{c}</code></th><td className="small">{EXCLUSION[c] ?? c}</td><td className="num">{k}</td>
                      <td className="xsmall">{r.excluded_examples.filter((x) => x.code === c).map((x) => x.location).join(", ") || "—"}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Step>

            <Step n={3} title={JOURNEY[2]} ev={["SYNTHETIC", "PROPOSED"]} intro={<>Policy this week: <b>{r.week.policy}</b>. Over the last {r.week.trailing_window_weeks} weeks with known outcomes UrjaSetu's list found {n(r.week.trailing_tp_m, 0)} next-week evening interruptions and event history's ({r.week.h_star}) {n(r.week.trailing_tp_h_star, 0)}{deferred ? ", so this week UrjaSetu defers to event history" : ""}. Select a premise to open its card.</>}>
              {r.week.calibration_degraded && <p className="small regime-note"><b>CALIBRATION_DEGRADED.</b> UrjaSetu's probabilities were worse than the base rate over the trailing window; treat them as a ranking only.</p>}
              <div className="scroll noborder">
                <table className="flextable watch">
                  <caption className="sr-only">Proposed inspection list, {r.list.length} premises</caption>
                  <thead><tr><th scope="col">Rank</th><th scope="col">Premise</th><th scope="col">Area</th><th scope="col">P(next week)</th><th scope="col">Band P10–P90</th><th scope="col">Confidence</th><th scope="col">Event-history rank</th><th scope="col">Status</th></tr></thead>
                  <tbody>{r.list.map((c) => (
                    <tr key={c.location} className={c.location === card?.location ? "on" : ""}>
                      <td className="num">{c.rank}</td>
                      <th scope="row"><button type="button" className="linkbtn" aria-pressed={c.location === card?.location} onClick={() => setSel(c.location)}>{c.location}</button></th>
                      <td>{c.area}</td>
                      <td className="num">{p0(c.p_event_next_week)}</td>
                      <td className="num">{c.band_p10_p90 && c.band_p10_p90[0] !== null && c.band_p10_p90[1] !== null ? `${pct(c.band_p10_p90[0])}–${pct(c.band_p10_p90[1])}` : "—"}</td>
                      <td>{c.confidence}{c.flags.length ? <span className="xsmall muted"> · {c.flags.join(", ")}</span> : null}</td>
                      <td className="num">{c.h_star_rank ?? "—"}</td>
                      <td><span className="chip sm info">{c.status}</span></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
              {r.list.length === 0 && <p className="empty">No premise is in the quiet set this week, so the list is empty.</p>}
            </Step>

            <Step n={4} title={JOURNEY[3]} ev={["SYNTHETIC"]} intro="Only what was known at as_of: interruptions recorded up to the latest usable day.">
              {card ? (
                <>
                  <CardView c={card} deferred={deferred} />
                  <dl className="fkv">
                    <Tile k="Evening interruptions (84 d)" v={`${n(card.history_known_at_as_of.evening_rate_84d_per_week, 2)} / week`} />
                    <Tile k="Interruptions at any hour (28 d)" v={`${n(card.history_known_at_as_of.allhours_rate_28d_per_week, 2)} / week`} />
                    <Tile k="Days since the last evening interruption" v={card.history_known_at_as_of.days_since_last_evening_interruption} sub="the quiet set has none in 28 days" />
                  </dl>
                </>
              ) : <p className="empty">No premise selected.</p>}
            </Step>

            <Step n={5} title={JOURNEY[4]} ev={["SYNTHETIC"]} intro="Supply-quality trend against the 84-day reference, data freshness, and the uncertainty of the estimate. A wide band (P90 − P10 above 0.25) or an input outside the training range downgrades confidence.">
              {card && (
                <dl className="fkv">
                  <Tile k="Low-voltage share of evening supply (7 d)" v={p0(card.trend.low_voltage_share_7d, 1)} sub={`change ${card.trend.low_voltage_share_change === null ? "n/a" : `${n(card.trend.low_voltage_share_change * 100, 1)} points`}`} />
                  <Tile k="Evening voltage vs reference" v={`${n(card.trend.evening_voltage_change_v, 1)} V`} />
                  <Tile k="Brief interruptions (7 d)" v={`${n(card.trend.brief_interruptions_7d_per_week, 1)} / week`} sub={`change ${n(card.trend.brief_change_per_week, 1)} / week`} />
                  <Tile k="Observed days (7 d)" v={p0(card.data_quality.observed_days_share_7d)} sub={`last reading ${card.data_quality.days_since_last_reading} d before the latest usable day`} />
                  <Tile k="Evening coverage (84 d)" v={p0(card.data_quality.evening_coverage_84d)} />
                  <Tile k="Risk and band" v={p0(card.p_event_next_week)} sub={card.band_p10_p90 && card.band_p10_p90[0] !== null && card.band_p10_p90[1] !== null ? `P10–P90 ${pct(card.band_p10_p90[0])}–${pct(card.band_p10_p90[1])} (50 bootstrap refits)` : "no band"} />
                </dl>
              )}
            </Step>

            <Step n={6} title={JOURNEY[5]} intro="Reason codes are the inputs that push this premise's estimate up the most (at most two). A reason is an explanation of the ranking, not proof of a fault.">
              {card && <ul className="why" aria-label={`Reasons for ${card.location}`}>{card.reason_codes.map((c) => <li key={c}><code>{c}</code>: {REASON[c] ?? c}</li>)}</ul>}
            </Step>

            <Step n={7} title={JOURNEY[6]} ev={["PROPOSED"]} intro="The suggestion is an inspection, never a grid action: no switching, no load transfer, no change at the premises.">
              {card && <p className="flex-verdict"><span className="flex-verdict-line">{card.suggested_inspection}</span></p>}
              <ol className="status-ladder" aria-label="Status of this list">
                {STATUS_LADDER.map((s) => (
                  <li key={s.key} className={r.status[s.key] === "none" ? "none" : "on"}><span className="status-k">{s.label}</span><b>{r.status[s.key]}</b></li>
                ))}
              </ol>
              <p className="xsmall muted">Decisions stay with the utility's engineers. A simulated, authorised or completed action would need a utility partner; none exists.</p>
            </Step>

            <p className="outcome-banner" role="note"><b>RETROSPECTIVE OUTCOME.</b> Steps 8–11 use the synthetic truth for the weeks after each as_of. No method saw it, and none of it happened at a real premise.</p>

            <Step n={8} title={JOURNEY[7]} ev={["SYNTHETIC", "RETROSPECTIVE"]} intro={`Event history's best rule this world (${r.week.h_star}, chosen on the inner validation weeks), ranked over the same quiet set with the same budget.`}>
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">Event history's list at the same budget</caption>
                  <thead><tr><th scope="col">Rank</th><th scope="col">Premise</th><th scope="col">Also on this week's list</th><th scope="col">Retrospective outcome</th></tr></thead>
                  <tbody>{r.h_star_list.map((h) => (
                    <tr key={h.location}><td className="num">{h.rank}</td><th scope="row">{h.location}</th><td>{h.on_system_list ? "yes" : "no"}</td><td className="small">{outcomeText(h.retrospective_outcome)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Step>

            <Step n={9} title={JOURNEY[8]} ev={["SYNTHETIC", "RETROSPECTIVE"]} intro="Pooled over the 44 evaluation weeks of this world (weeks 60–103), new-problem list (premises with no evening interruption in 28 days), the same budget for every method. A find is a listed premises with an evening interruption the next week, not a confirmed defect. Lead time runs from as_of to a find's first evening interruption.">
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">Methods compared at the same budget in this world</caption>
                  <thead><tr><th scope="col">Method</th><th scope="col">Kind</th><th scope="col">Precision at K</th><th scope="col">Recall</th><th scope="col">False alerts per 100 premise-weeks</th><th scope="col">Severe recall</th><th scope="col">Median lead (h)</th><th scope="col">Visits per find</th><th scope="col">Brier skill</th></tr></thead>
                  <tbody>{r.comparison.map((c) => (
                    <tr key={c.method} className={c.method === "Oracle" ? "oracle" : c.method === "system" ? "on" : ""}>
                      <th scope="row"><abbr title={c.label}>{c.method}</abbr> <span className="xsmall muted">{c.label}</span></th>
                      <td className={`small kind-${KIND_TONE[c.kind] ?? "base"}`}>{c.kind}</td>
                      <td className="num">{p0(c.p_at_k, 1)}</td><td className="num">{p0(c.recall, 1)}</td><td className="num">{n(c.false_alerts_per_100, 1)}</td>
                      <td className="num">{p0(c.severe_recall, 0)}</td><td className="num">{n(c.lead_h.median ?? null, 0)}</td><td className="num">{n(c.visits_per_finding, 1)}</td>
                      <td className="num">{c.bss === null || c.bss === undefined ? "—" : n(c.bss, 3)}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
              <p className="small">{comparisonText(r.comparison, r.week.h_star)}</p>
            </Step>

            <Step n={10} title={JOURNEY[9]} ev={["SYNTHETIC", "RETROSPECTIVE"]}>
              <dl className="fkv">
                <Tile k="Listed" v={r.this_week_retrospective.picks} />
                <Tile k="Finds" v={r.this_week_retrospective.true_positives} sub="an evening interruption the next week, not a confirmed defect" />
                <Tile k="False alerts" v={r.this_week_retrospective.false_alerts} sub={`${r.this_week_retrospective.unknown_outcome} with an unknown outcome`} />
                <Tile k="Misses in the quiet set" v={r.this_week_retrospective.misses_in_quiet_set} sub={`of ${r.this_week_retrospective.quiet_positives} quiet premises with an interruption`} />
              </dl>
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">Retrospective outcome of each listed premise</caption>
                  <thead><tr><th scope="col">Rank</th><th scope="col">Premise</th><th scope="col">Outcome the next week</th></tr></thead>
                  <tbody>{r.list.map((c) => (
                    <tr key={c.location}><td className="num">{c.rank}</td><th scope="row">{c.location}</th><td className="small">{outcomeText(c.retrospective_outcome)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </Step>

            <Step n={11} title={JOURNEY[10]} ev={["SYNTHETIC", "RETROSPECTIVE"]} intro="Precision at K by subgroup, reported only where a subgroup has at least 30 positives. Abstention shows how often the system declined to rank or downgraded its confidence.">
              <div className="scroll noborder">
                <table className="flextable">
                  <caption className="sr-only">Subgroups over the evaluation period</caption>
                  <thead><tr><th scope="col">Subgroup</th><th scope="col">Premises</th><th scope="col">Positives</th><th scope="col">UrjaSetu (M)</th><th scope="col">Event history (H*)</th><th scope="col">UrjaSetu policy</th></tr></thead>
                  <tbody>{Object.entries(r.subgroups).flatMap(([attr, groups]) => Object.entries(groups).map(([g, s]) => (
                    <tr key={`${attr}-${g}`}><th scope="row">{attr} · {g}</th><td className="num">{s.locations}</td><td className="num">{s.positives}</td>
                      {s.reported ? <><td className="num">{p0(s.M?.p_at_k, 1)}</td><td className="num">{p0(s["H*"]?.p_at_k, 1)}</td><td className="num">{p0(s.system?.p_at_k, 1)}</td></>
                        : <td colSpan={3} className="xsmall muted">not reported: fewer than 30 positives</td>}</tr>
                  )))}</tbody>
                </table>
              </div>
              <dl className="fkv">
                <Tile k="Eligible share of premise-weeks" v={p0(r.abstention.eligible_share, 1)} sub={Object.entries(r.abstention.rates_of_location_weeks).map(([c, v]) => `${c} ${pct(v, 1)}`).join(" · ")} />
                <Tile k="Weeks deferred to event history" v={p0(r.abstention.defer_to_history_weeks, 1)} sub={`calibration degraded in ${p0(r.abstention.calibration_degraded_weeks, 1)} of weeks`} />
                <Tile k="Listed premises with a wide band" v={p0(r.abstention.wide_band_share_picks, 1)} sub={`outside the training range ${p0(r.abstention.out_of_range_share_picks, 1)}`} />
              </dl>
            </Step>

            <Step n={12} title={JOURNEY[11]} ev={["SYNTHETIC"]}>
              <dl className="fkv prov">
                <Tile k="Run ID" v={r.provenance.run_id} sub={r.provenance.cache} />
                <Tile k="Engine · protocol · world" v={`${r.provenance.engine} · ${r.provenance.protocol}`} sub={r.provenance.world} />
                <Tile k="Code fingerprint · config hash" v={r.provenance.code_fingerprint} sub={`config ${r.provenance.config_hash}`} />
                <Tile k="Computed" v={r.provenance.computed_at_utc} sub={`${n(r.provenance.seconds, 2)} s`} />
              </dl>
              <div className="ctl-row">
                <button type="button" className="btn primary" onClick={download}>Download this report (JSON)</button>
                <code className="xsmall">POST /api/di/runs {JSON.stringify(request)}</code>
              </div>
            </Step>
          </>
        )}

        <section className="panel" aria-labelledby="registered-h">
          <div className="panel-h"><div>
            <h2 id="registered-h">Registered result: does the method work, and does it beat event history?</h2>
            <p className="small muted">Protocol-v5 (docs/phase5/05): thresholds fixed before any run. Track S tests the method on synthetic known truth (never an accuracy figure). Track P is the only real-data test. 95% seed-level bootstrap intervals. A FAIL here outranks any single world above.</p>
          </div></div>
          {holdout ? <GateBlock res={holdout} title="Track S holdout seeds 979001–979060 (confirmatory, run once)" /> : <p className="empty">The protocol-v5 Track S holdout result is not published yet (see RUNNING.md).</p>}
          {dev && <GateBlock res={dev} title="Track S development seeds 971001–971040 (exploratory; used for bug fixes only)" />}
          <TrackPBlock meta={meta} res={trackP} />
        </section>

        <section className="flex-notes small muted">
          <p><b>What this is not.</b> Not an MSEDCL system and not endorsed by MSEDCL, Prayas, Schneider Electric or any DISCOM. The premises, their voltage, interruptions and outcomes on this page are synthetic, and a monitored premise is not a distribution transformer or a feeder. No inspection, work order or field action is created, and no premise has been visited. A statewide renewable gap does not show that any particular premise, DT or feeder is at risk. Nothing here is scaled to Maharashtra. Assumptions and limitations: <code>docs/phase5/</code>.</p>
        </section>
      </main>
    </div>
  );
}
