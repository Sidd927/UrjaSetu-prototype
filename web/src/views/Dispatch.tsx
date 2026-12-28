import { useEffect, useMemo, useState } from "react";
import { api, describeProblem, type Bundle } from "../api";
import type { Focus } from "../App";
import { clock, MECH, n } from "../format";
import { DayPicker, featuredDay } from "./Overview";

/* eslint-disable @typescript-eslint/no-explicit-any */
const MECHS = ["EP1", "EP2", "EP3", "EP4"];
export const DECISION_LABEL: Record<string, string> = {
  SELECTED: "Called", ELIGIBLE_NOT_SELECTED: "Eligible, not called", EXCLUDED: "Excluded", VETOED: "Blocked by safety gate", BLOCKED: "Blocked (e-stop)",
};
const DECISION_TONE: Record<string, string> = { SELECTED: "info", ELIGIBLE_NOT_SELECTED: "neutral", EXCLUDED: "warn", VETOED: "harm", BLOCKED: "harm" };
const RULES: { label: string; codes: string[] }[] = [
  { label: "Household has consented", codes: ["EXCL_NO_CONSENT", "EXCL_NO_INVERTER"] },
  { label: "No critical or medical load", codes: ["EXCL_CRITICAL_LOAD"] },
  { label: "Not already called today", codes: ["EXCL_DAILY_CAP"] },
  { label: "Within weekly and annual event budget", codes: ["EXCL_EVENT_BUDGET"] },
  { label: "Reachable, with fresh telemetry", codes: ["EXCL_TELEMETRY_STALE"] },
  { label: "Mains on and battery not recovering from an outage", codes: ["EXCL_ON_OUTAGE", "EXCL_RECOVERING"] },
  { label: "Charge estimate certain enough", codes: ["EXCL_SOC_UNCERTAIN"] },
  { label: "Battery health above minimum", codes: ["EXCL_BATTERY_DEGRADED"] },
  { label: "Inverter-backed load large enough to matter", codes: ["EXCL_NEGLIGIBLE_LOAD"] },
  { label: "Depth of discharge, SOC floor and backup floor all kept (for at least 30 min)", codes: ["EXCL_DOD_CAP", "EXCL_SOC_FLOOR", "EXCL_BACKUP_FLOOR"] },
  { label: "Independent safety gate approves", codes: ["SAFETY_VETO", "BLOCKED_ESTOP"] },
];
const shortCode = (c: string) => c.replace(/^(EXCL|NS|SEL)_/, "").toLowerCase().replaceAll("_", " ");

/** A horizontal meter: value against a limit, with the side that passes marked. */
function Meter({ label, value, limit, max, unit, higherIsSafe = true, note }: { label: string; value: number; limit: number; max: number; unit: string; higherIsSafe?: boolean; note?: string }) {
  const ok = higherIsSafe ? value >= limit : value <= limit;
  const pctOf = (v: number) => `${Math.max(0, Math.min(100, (v / max) * 100))}%`;
  return (
    <div className={`meter ${ok ? "ok" : "fail"}`}>
      <div className="meter-top"><span>{label}</span><b className="num">{n(value, unit === "%" ? 0 : 1)}{unit === "%" ? "%" : ` ${unit}`}</b></div>
      <div className="meter-track" aria-hidden="true">
        <span className="meter-fill" style={{ width: pctOf(value) }} />
        <span className="meter-limit" style={{ left: pctOf(limit) }} />
      </div>
      <div className="meter-foot xsmall"><span>{ok ? "✓ keeps" : "✕ breaks"} the limit of {n(limit, unit === "%" ? 0 : 1)}{unit === "%" ? "%" : ` ${unit}`}</span>{note && <span className="muted">{note}</span>}</div>
    </div>
  );
}

function Explanation({ bundle, rec, outcome, lang }: { bundle: Bundle; rec: any; outcome: any; lang: "en" | "hi" }) {
  const codes = new Set((rec.reasons ?? []).map((r: any) => r.code));
  const ref = bundle.reference.reasons;
  // Consent / inverter checks short-circuit: later rules were never evaluated for these homes.
  const shortCircuit = codes.has("EXCL_NO_CONSENT") || codes.has("EXCL_NO_INVERTER");
  const gateNotRun = rec.decision === "EXCLUDED" || rec.decision === "ELIGIBLE_NOT_SELECTED";
  const main = rec.reasons?.[0];
  const sf = bundle.config.safety;
  return (
    <article className="explain" aria-live="polite" aria-labelledby="explain-h">
      <header className="explain-h">
        <div>
          <h3 id="explain-h" className="mono">{rec.hh_id}</h3>
          <p className="xsmall muted">DT{rec.dt} · {MECH[MECHS[rec.mechanism]] ?? "no participation profile"} · estimates are what an operator could know, not simulator truth</p>
        </div>
        <span className={`chip ${DECISION_TONE[rec.decision] ?? "neutral"} lg`}>{DECISION_LABEL[rec.decision] ?? rec.decision}</span>
      </header>
      {main && (
        <div className="explain-main" lang={lang}>
          <span className="xsmall muted">{rec.decision === "SELECTED" ? "Why it was called" : "The deciding reason"}</span>
          <p className={`explain-reason ${lang === "hi" ? "hi" : ""}`}>{ref[main.code]?.[lang] ?? main.code}</p>
          {main.observed !== null && main.threshold !== null && main.observed !== undefined && (
            <p className="xsmall muted">Observed {n(main.observed, 2)} {main.unit}; limit {n(main.threshold, 2)}.</p>
          )}
          {(rec.reasons ?? []).slice(1).map((r: any, i: number) => (
            <p key={i} className={`small ${lang === "hi" ? "hi" : ""}`}>Also: {ref[r.code]?.[lang] ?? r.code}
              {r.observed !== null && r.threshold !== null && r.observed !== undefined && <span className="muted"> ({n(r.observed, 2)} {r.unit}; limit {n(r.threshold, 2)})</span>}</p>
          ))}
          {rec.violations && <p className="small bad">Gate rules violated: {rec.violations.map((v: any) => `${v.rule} ${v.detail}`).join("; ")}</p>}
        </div>
      )}
      {!shortCircuit && rec.soc_lb !== undefined && (
        <div className="meters">
          <Meter label="Charge, lower-confidence estimate" value={rec.soc_lb * 100} limit={sf.min_soc_floor * 100} max={100} unit="%"
            note={`estimate ${n(rec.soc_est * 100, 0)}% ± ${n(rec.soc_sigma * 100, 0)}`} />
          {rec.post_backup_h !== undefined && <Meter label="Backup left for essential load after the slot" value={rec.post_backup_h} limit={sf.backup_floor_hours} max={Math.max(8, rec.post_backup_h)} unit="h" />}
          {rec.window_blocks > 0 && <Meter label="Longest safe interruption" value={rec.feasible_blocks * 15} limit={30} max={rec.window_blocks * 15} unit="min"
            note={rec.binding_constraint ? `limited by ${shortCode(rec.binding_constraint)}` : `of a ${rec.window_blocks * 15}-minute window`} />}
        </div>
      )}
      {!shortCircuit && (
        <dl className="kv compact">
          <div><dt>Estimated inverter-backed load</dt><dd className="num">{n(rec.est_kw, 2)} kW</dd></div>
          <div><dt>Expected contribution (after response odds)</dt><dd className="num">{n(rec.expected_kw, 3)} kW</dd></div>
          {rec.slot && <div><dt>Assigned slot</dt><dd className="num">{clock(rec.slot[0])}–{clock(rec.slot[1])}</dd></div>}
          <div><dt>Called in the last 7 days / season</dt><dd className="num">{rec.events_week} / {rec.events_total}</dd></div>
          {rec.rank && <div><dt>Fairness rotation rank on its transformer</dt><dd className="num">{rec.rank}</dd></div>}
        </dl>
      )}
      {outcome && (
        <div className="explain-outcome">
          <span className="xsmall muted">What happened</span>
          <p><b>{bundle.reference.outcomes[outcome.end_reason] ?? outcome.end_reason}.</b> Delivered {n(outcome.delivered_kwh, 3)} kWh; battery {n(outcome.soc_start * 100, 0)}% → {outcome.soc_end !== undefined ? `${n(outcome.soc_end * 100, 0)}%` : "n/a"}
            {outcome.reserve_breach ? <b className="bad"> (ended below reserve)</b> : ""}.</p>
        </div>
      )}
      <details className="rules">
        <summary>Every rule checked ({RULES.length})</summary>
        <ul className="checks">
          {RULES.map((r, i) => {
            const fail = r.codes.some((c) => codes.has(c));
            const unknown = !fail && ((shortCircuit && i > 0) || (gateNotRun && r.label.startsWith("Independent")));
            return (
              <li key={r.label} className={fail ? "fail" : unknown ? "unknown" : "pass"}>
                <span className="tick" aria-hidden="true">{fail ? "✕" : unknown ? "–" : "✓"}</span>
                <span>{r.label}{unknown ? " (not evaluated)" : ""}<span className="sr-only">{fail ? ": failed" : unknown ? ": not evaluated" : ": passed"}</span></span>
              </li>
            );
          })}
        </ul>
      </details>
    </article>
  );
}

export function Dispatch({ bundle, focus }: { bundle: Bundle; onGo: (v: string, f?: Focus) => void; focus: Focus }) {
  const [day, setDay] = useState(focus.day ?? featuredDay(bundle));
  const [rows, setRows] = useState<any[] | null>(null);
  const [outs, setOuts] = useState<any[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [filter, setFilter] = useState("ALL");
  const [dtF, setDtF] = useState(-1);
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<string | null>(focus.hh ?? null);
  const [lang, setLang] = useState<"en" | "hi">("en");
  useEffect(() => {
    let live = true;
    setRows(null); setErr(null);
    Promise.all([api.decisions(bundle.meta.run_id, day), api.outcomes(bundle.meta.run_id, day)])
      .then(([d, o]) => {
        if (!live) return;
        setRows(d); setOuts(o);
        setSel((cur) => (cur && d.some((r: any) => r.hh_id === cur) ? cur : (d.find((r: any) => r.decision === "SELECTED") ?? d[0])?.hh_id ?? null));
      })
      .catch((e) => live && setErr(describeProblem(e)));
    return () => { live = false; };
  }, [bundle, day]);
  const ev = bundle.events.find((e) => e.day === day);
  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    (rows ?? []).forEach((r) => { (r.reasons ?? []).forEach((x: any) => { c[x.code] = (c[x.code] ?? 0) + 1; }); });
    return Object.entries(c).sort((a, b) => b[1] - a[1]);
  }, [rows]);
  const byDecision = useMemo(() => Object.keys(DECISION_LABEL).map((k) => [k, (rows ?? []).filter((r) => r.decision === k).length] as const).filter(([, c]) => c > 0), [rows]);
  const shown = (rows ?? []).filter((r) => (filter === "ALL" || r.decision === filter) && (dtF < 0 || r.dt === dtF) && (!q || r.hh_id.toLowerCase().includes(q.toLowerCase())));
  const rec = (rows ?? []).find((r) => r.hh_id === sel);
  const outcome = outs.find((o) => o.hh_id === sel);
  const total = rows?.length || 1;
  return (
    <>
      <section className="panel">
        <header className="panel-h">
          <div>
            <h2>Why these homes, and not those</h2>
            <p className="muted small">Day-of decision at {clock(bundle.config.dispatch.decision_block)}. Hard safety rules run first; the fairness rotation only orders homes that pass them.</p>
          </div>
          <DayPicker bundle={bundle} day={day} setDay={setDay} />
        </header>
        {ev && (
          <p className="event-line">
            <span className={`chip ${ev.status === "EVENT" ? "info" : ev.status === "BLOCKED_ESTOP" ? "harm" : "neutral"}`}>
              {ev.status === "EVENT" ? `Event ${clock(ev.window[0])}–${clock(ev.window[1])}` : ev.status === "BLOCKED_ESTOP" ? "Blocked by emergency stop" : "No event"}
            </span>
            <span>{ev.status_reason}.{ev.status === "EVENT" && ` ${ev.selected} homes called, ${ev.vetoes} blocked by the safety gate, ${n(ev.delivered_kwh, 2)} kWh delivered.`}
              {ev.shortfall_announced ? " A supply shortfall was announced for this evening." : ""}</span>
          </p>
        )}
        {rows && rows.length > 0 && (
          <div className="decision-bar" role="img" aria-label={byDecision.map(([k, c]) => `${DECISION_LABEL[k]} ${c}`).join(", ")}>
            {byDecision.map(([k, c]) => <span key={k} className={`db ${k}`} style={{ flexGrow: c }} title={`${DECISION_LABEL[k]}: ${c}`}>{c / total > 0.07 ? `${DECISION_LABEL[k]} ${c}` : c}</span>)}
          </div>
        )}
        {err && <p className="alert">{err}</p>}
        {rows === null && !err && <div className="skeleton" style={{ height: 360 }} aria-label="Loading decisions" />}
        {rows && rows.length === 0 && <p className="empty">No household decisions were made this evening (no participants, or the evening was not stressed).</p>}
        {rows && rows.length > 0 && (
          <div className="dispatch-grid">
            <div>
              <div className="filters">
                <div className="seg" role="group" aria-label="Filter by decision">
                  <button type="button" aria-pressed={filter === "ALL"} onClick={() => setFilter("ALL")}>All {rows.length}</button>
                  {byDecision.map(([k, c]) => <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}>{DECISION_LABEL[k]} {c}</button>)}
                </div>
                <div className="filters-row">
                  <label className="field inline">Transformer <select value={dtF} onChange={(e) => setDtF(Number(e.target.value))}>
                    <option value={-1}>All</option>
                    {Array.from({ length: bundle.summary.transformers }, (_, k) => <option key={k} value={k}>DT{k}</option>)}
                  </select></label>
                  <label className="field inline">Home <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="hh_…" /></label>
                </div>
              </div>
              <div className="scroll"><table className="data">
                <caption className="sr-only">Household decisions for day {day}. Select a row to see its explanation.</caption>
                <thead><tr><th>Home</th><th>DT</th><th>Profile</th><th>Decision</th><th>Main reason</th><th className="r">Exp. kW</th></tr></thead>
                <tbody>{shown.map((r) => (
                  <tr key={r.hh_id} className="clickable" aria-selected={sel === r.hh_id} tabIndex={0}
                      onClick={() => setSel(r.hh_id)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSel(r.hh_id); } }}>
                    <td><code>{r.hh_id}</code></td><td>DT{r.dt}</td><td>{MECHS[r.mechanism] ?? "none"}</td>
                    <td><span className={`chip ${DECISION_TONE[r.decision] ?? "neutral"}`}>{DECISION_LABEL[r.decision] ?? r.decision}</span></td>
                    <td className="small">{shortCode(r.reasons?.[0]?.code ?? "")}</td>
                    <td className="r num">{n(r.expected_kw, 3)}</td></tr>
                ))}</tbody>
              </table></div>
              <p className="xsmall muted">{shown.length} of {rows.length} homes shown.</p>
            </div>
            <div className="explain-col">
              <div className="lang">
                <span className="xsmall muted">Explanation language</span>
                <div className="seg" role="group" aria-label="Explanation language">
                  <button type="button" aria-pressed={lang === "en"} onClick={() => setLang("en")}>English</button>
                  <button type="button" aria-pressed={lang === "hi"} onClick={() => setLang("hi")} className="hi" lang="hi">हिन्दी</button>
                </div>
              </div>
              {rec ? <Explanation bundle={bundle} rec={rec} outcome={outcome} lang={lang} /> : <p className="empty">Select a home to see every rule it was checked against.</p>}
              {lang === "hi" && <p className="xsmall muted">Hindi strings are draft translations pending native-speaker review.</p>}
            </div>
          </div>
        )}
      </section>
      {counts.length > 0 && (
        <section className="panel">
          <header className="panel-h"><h2>Reasons recorded this evening</h2><span className="xsmall muted">A home can carry several reasons.</span></header>
          <table className="data bars"><tbody>{counts.map(([c, k]) => (
            <tr key={c}><td>{bundle.reference.reasons[c]?.en ?? c}</td><td className="r num">{k}</td>
              <td className="barcell"><div className="bar"><span className={c.startsWith("EXCL") || c === "SAFETY_VETO" ? "amber" : "blue"} style={{ width: `${(k / total) * 100}%` }} /></div></td></tr>
          ))}</tbody></table>
        </section>
      )}
    </>
  );
}
