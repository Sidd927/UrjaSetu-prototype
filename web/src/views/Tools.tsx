import { useEffect, useMemo, useRef, useState } from "react";
import { api, LAB, type Bundle, type Preset, type Summary } from "../api";
import type { Focus, RunState } from "../App";
import { inr, n, signed } from "../format";
import { ALL, GROUPS, baseValues, buildOverrides, get, same, type Val } from "./labModel";

/* eslint-disable @typescript-eslint/no-explicit-any */
// The lab remembers its settings while the simulator is open (switching views does not reset them).
let memory: { preset: string; vals: Record<string, Val>; valsFor: string; seed: number } | null = null;

const COMPARE: [string, (s: Summary) => number, number, string, 1 | -1 | 0][] = [
  ["Critical household-hours avoided", (s) => s.headline.avoided, 1, "h", 1],
  ["Delivered flexibility", (s) => s.delivered_kwh, 1, "kWh", 0],
  ["Rebound extra import", (s) => s.rebound_extra_import_kwh, 1, "kWh", -1],
  ["Transformer overload energy avoided", (s) => s.overload_kwh_avoided, 1, "kWh", 1],
  ["Trips avoided", (s) => s.trips_avoided, 0, "", 1],
  ["Reserve breaches", (s) => s.reserve_breaches, 0, "", -1],
  ["Resource value per year", (s) => s.resource_value_inr_per_year, 0, "₹", 1],
];

export function Lab({ bundle, presets, run, previous, onRun, onCancel }: {
  bundle: Bundle; presets: Preset[]; run: RunState; previous: Summary | null;
  onRun: (preset: string, overrides: Record<string, unknown>, seed?: number, label?: string) => void; onGo: (v: string, f?: Focus) => void; onCancel?: () => void;
}) {
  const known = (p: string) => presets.some((x) => x.name === p);
  const [preset, setPreset] = useState(memory?.preset ?? (known(bundle.meta.scenario) ? bundle.meta.scenario : "normal"));
  const [cfg, setCfg] = useState<any | null>(null);
  const [cfgErr, setCfgErr] = useState<string | null>(null);
  const [vals, setVals] = useState<Record<string, Val>>(memory?.vals ?? {});
  const [valsFor, setValsFor] = useState<string>(memory?.valsFor ?? "");
  const valsForRef = useRef(valsFor);  // read inside the config fetch without re-running it
  useEffect(() => { valsForRef.current = valsFor; }, [valsFor]);
  const [seed, setSeed] = useState<number>(memory?.seed ?? bundle.meta.seed);
  const [open, setOpen] = useState<Record<string, boolean>>({});
  useEffect(() => {
    let live = true;
    setCfg(null); setCfgErr(null);
    api.config(preset).then((c) => {
      if (!live) return;
      setCfg(c);
      if (valsForRef.current !== preset) { setVals(baseValues(c)); setValsFor(preset); }
    }).catch((e) => live && setCfgErr(String(e?.title ?? e)));
    return () => { live = false; };
  }, [preset]);
  useEffect(() => { memory = { preset, vals, valsFor, seed }; }, [preset, vals, valsFor, seed]);
  // Presets may arrive after the lab mounts (direct link): follow the scenario on screen unless the user chose one.
  const [picked, setPicked] = useState(Boolean(memory));
  useEffect(() => { if (!picked && presets.some((x) => x.name === bundle.meta.scenario)) setPreset(bundle.meta.scenario); }, [presets, bundle, picked]);

  const base = useMemo(() => (cfg ? baseValues(cfg) : {}), [cfg]);
  const changed = useMemo(() => Object.keys(base).filter((k) => !same(vals[k], base[k])), [vals, base]);
  // Does the next run differ from the result on screen?
  const shownMatches = useMemo(() => {
    if (!cfg) return false;
    const lastBase = bundle.meta.scenario === preset || bundle.meta.scenario === "lab";
    if (!lastBase || bundle.meta.seed !== seed) return false;
    return ALL.every((c) => (c.path ? same(get(bundle.config, c.path), vals[c.key]) : c.key === "oem" ? same(bundle.config.fleet.mechanism_mix.EP4, vals.oem) : true))
      && (bundle.meta.scenario === "lab" ? changed.length > 0 : changed.length === 0);
  }, [bundle, cfg, preset, seed, vals, changed]);
  const busy = run.state === "running";
  const desc = presets.find((p) => p.name === preset)?.description ?? "";
  const doRun = () => cfg && onRun(preset, buildOverrides(cfg, vals, changed), seed, changed.length ? `${preset.replaceAll("_", " ")} + ${changed.length} change${changed.length > 1 ? "s" : ""}` : preset.replaceAll("_", " "));
  const now = bundle.summary;

  return (
    <>
      <section className="panel">
        <header className="panel-h">
          <div>
            <h2>Scenario lab</h2>
            <p className="muted small">Every run re-simulates the whole season through the engine, baseline and UrjaSetu side by side. A run takes a few seconds; repeats are cached.</p>
          </div>
        </header>
        <div className="lab-presets">
          <label className="field">Start from preset
            <select value={preset} onChange={(e) => { memory = null; setPicked(true); setPreset(e.target.value); }} disabled={busy}>
              {presets.map((p) => <option key={p.name} value={p.name}>{p.name.replaceAll("_", " ")}</option>)}
            </select>
          </label>
          <p className="small muted lab-desc">{desc}</p>
          <label className="field">Seed
            <span className="seed"><input type="number" value={seed} min={0} onChange={(e) => setSeed(Number(e.target.value))} disabled={busy} />
              <button type="button" className="btn ghost sm" disabled={busy} onClick={() => setSeed(20261121 + Math.floor(Math.random() * 1000))}>New seed</button></span>
          </label>
        </div>
        {cfgErr && <p className="alert">Could not load the preset configuration: {cfgErr}</p>}
        {!cfg && !cfgErr && <div className="skeleton" style={{ height: 240 }} aria-label="Loading preset configuration" />}
        {cfg && (
          <div className="lab-groups">
            {GROUPS.map((g) => {
              const nChanged = g.ctls.filter((c) => changed.includes(c.key)).length;
              const isOpen = open[g.g] ?? true;
              return (
                <fieldset key={g.g} className={`lab-group ${nChanged ? "dirty" : ""}`}>
                  <legend>
                    <button type="button" className="lab-group-h" aria-expanded={isOpen} onClick={() => setOpen({ ...open, [g.g]: !isOpen })}>
                      <span>{g.g}</span>{nChanged > 0 && <span className="chip info sm">{nChanged} changed</span>}<span className="caret" aria-hidden="true">{isOpen ? "−" : "+"}</span>
                    </button>
                  </legend>
                  {isOpen && <p className="xsmall muted lab-group-d">{g.d}</p>}
                  {isOpen && g.ctls.map((c) => {
                    const v = vals[c.key], dirty = changed.includes(c.key), id = `c-${c.key}`;
                    return (
                      <div key={c.key} className={`control ${dirty ? "dirty" : ""}`}>
                        <div className="control-top">
                          <label htmlFor={id}>{c.label}{c.hypo && <span className="tag hypo">Hypothetical</span>}</label>
                          {c.kind === "range" && <output htmlFor={id} className="num">{typeof v === "number" ? c.fmt!(v) : ""}</output>}
                        </div>
                        {c.kind === "range" && (
                          <input id={id} type="range" min={c.min} max={c.max} step={c.step} value={typeof v === "number" ? v : c.min} disabled={busy}
                            onChange={(e) => setVals({ ...vals, [c.key]: Number(e.target.value) })} />
                        )}
                        {c.kind === "select" && (
                          <select id={id} value={String(v)} disabled={busy} onChange={(e) => setVals({ ...vals, [c.key]: e.target.value })}>
                            {c.options!.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                          </select>
                        )}
                        {c.kind === "toggle" && (
                          <label className="toggle"><input id={id} type="checkbox" checked={Boolean(v)} disabled={busy} onChange={(e) => setVals({ ...vals, [c.key]: e.target.checked })} /><span>{v ? "On" : "Off"}</span></label>
                        )}
                        <div className="control-foot xsmall">
                          <span className="muted">{c.hint}</span>
                          {dirty && (
                            <button type="button" className="btn quiet sm" onClick={() => setVals({ ...vals, [c.key]: base[c.key] })}>
                              Reset to {c.kind === "range" ? c.fmt!(base[c.key] as number) : c.kind === "toggle" ? (base[c.key] ? "on" : "off") : c.options!.find((o) => o[0] === base[c.key])?.[1]}
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </fieldset>
              );
            })}
          </div>
        )}
        <div className={`runbar ${busy ? "busy" : ""}`} role="region" aria-label="Run the scenario">
          <div className="runbar-txt">
            {busy ? (
              <span className="runbar-state" role="status"><span className="spinner" aria-hidden="true" /> Running <b>{run.state === "running" ? run.label : ""}</b>… results update when the engine finishes.</span>
            ) : (
              <>
                <b>Next run:</b> {preset.replaceAll("_", " ")}{changed.length ? <> with <b>{changed.length}</b> change{changed.length > 1 ? "s" : ""}</> : " as defined"}, seed {seed}.
                {" "}{shownMatches ? <span className="chip neutral sm">Already shown below</span> : <span className="chip warn sm">Not yet run</span>}
                {run.state === "error" && <span className="chip harm sm">Last run failed: {run.message}</span>}
              </>
            )}
          </div>
          <div className="runbar-act">
            {!busy && changed.length > 0 && <button type="button" className="btn ghost" onClick={() => setVals(base)}>Reset all</button>}
            {busy ? <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>
              : <button type="button" className="btn primary" disabled={!cfg} onClick={doRun}>Run scenario</button>}
          </div>
        </div>
      </section>
      <section className="panel">
        <header className="panel-h">
          <div>
            <h3>Last completed run{previous ? " against the one before it" : ""}</h3>
            <p className="xsmall muted">Shown now: <b>{bundle.meta.scenario.replaceAll("_", " ")}</b>, seed {bundle.meta.seed}, <code>{bundle.meta.run_id}</code>.</p>
          </div>
        </header>
        {!previous ? <p className="empty">Run a scenario to compare it with the one shown now.</p> : (
          <div className="scroll"><table className="data compare"><thead><tr><th>Outcome</th><th className="r">Previous</th><th className="r">Last completed</th><th className="r">Change</th></tr></thead>
            <tbody>{COMPARE.map(([label, f, d, unit, good]) => {
              const delta = f(now) - f(previous);
              const cls = Math.abs(delta) < 1e-9 || good === 0 ? "" : delta * good > 0 ? "good" : "bad";
              return (
                <tr key={label}><td>{label}</td><td className="r num">{unit === "₹" ? inr(f(previous)) : `${n(f(previous), d)} ${unit}`}</td>
                  <td className="r num strong">{unit === "₹" ? inr(f(now)) : `${n(f(now), d)} ${unit}`}</td>
                  <td className={`r num ${cls}`}>{unit === "₹" ? (delta >= 0 ? "+" : "") + inr(delta) : signed(delta, d)}</td></tr>
              );
            })}</tbody></table></div>
        )}
      </section>
    </>
  );
}

const FAULTS: [string, string, string, string][] = [
  ["stress_comms_failure", "Communications loss", "Commands cannot be delivered after the decision. Failed homes deliver nothing and are not counted; devices already running stop on their local timers.", "Day 10: commands fail after the decision and nothing is counted as delivered."],
  ["estop_demo", "Emergency stop", "Operator stops everything at 19:00 on day 10. Active events end, later slots never get a command, and the stop is written to the audit trail.", "ESTOP and BLOCKED_BY_ESTOP in the audit trail."],
  ["stress_low_soc", "Unexpectedly low battery", "Telemetry overstates charge by 15 points on an older fleet. Device-side reserve limits and the conservative floor must still hold.", "Reserve breaches: how many slip through."],
  ["stress_forecast_error", "Forecast error", "Temperature forecast is 2 °C too cool with 4 °C noise: the planner under-calls on hot evenings.", "Fewer events on evenings that needed them."],
  ["stress_restoration_rebound", "Grid restoration and rebound", "Afternoon outages end into the evening peak and chargers draw 1.5× current. Pre-start re-validation must cancel drained homes.", "Restoration staggers and cancelled slots."],
  ["no_eligible", "Nobody can help", "No household consents. The system must return a valid zero result, not crash.", "A result identical to the baseline."],
];

export function Faults({ bundle, run, onRun, audit }: { bundle: Bundle; run: RunState; onRun: (p: string) => void; audit: any[] | null }) {
  const oc = bundle.ledger.flexibility.outcomes_by_reason as Record<string, number>;
  const ocRows = Object.entries(oc).sort((a, b) => b[1] - a[1]);
  const maxOc = Math.max(1, ...ocRows.map((r) => r[1]));
  const keyEvents = (audit ?? []).filter((a) => ["ESTOP", "BLOCKED_BY_ESTOP", "RESTORATION_STAGGER", "DT_TRIP"].includes(a.type)).slice(0, 14);
  const busy = run.state === "running";
  const v = bundle.summary.headline.verdict;
  return (
    <>
      <section className="panel">
        <header className="panel-h"><div><h2>Fault and failure demonstrations</h2>
          <p className="muted small">Each runs a full season with the fault injected. The result replaces the one on screen.</p></div><span className="tag sim">Simulated faults</span></header>
        <div className="faults">
          {FAULTS.map(([p, title, text, look]) => {
            const current = bundle.meta.scenario === p;
            const running = busy && run.state === "running" && run.label === p.replaceAll("_", " ");
            return (
              <article key={p} className={`fault ${current ? "current" : ""}`}>
                <div className="fault-top"><h3>{title}</h3>{current && <span className="chip info sm">Shown now</span>}</div>
                <p className="small">{text}</p>
                <p className="xsmall muted"><b>Look for:</b> {look}</p>
                <button type="button" className={`btn ${current ? "ghost" : "primary"} sm`} disabled={busy} onClick={() => onRun(p)}>
                  {running ? <><span className="spinner" aria-hidden="true" /> Running</> : current ? "Run again" : "Run this fault"}
                </button>
              </article>
            );
          })}
        </div>
      </section>
      <section className="grid2">
        <div className="panel">
          <header className="panel-h"><h3>How home-events ended in “{bundle.meta.scenario.replaceAll("_", " ")}”</h3>
            <span className={`chip ${v === "NET BENEFIT" ? "benefit" : v === "NET HARM" ? "harm" : "neutral"}`}>{v.toLowerCase()} · {signed(bundle.summary.headline.avoided, 1)} h</span></header>
          {ocRows.length === 0 ? <p className="empty">No events were called in this run.</p> : (
            <table className="data bars"><tbody>{ocRows.map(([k, val]) => (
              <tr key={k}><td>{bundle.reference.outcomes[k] ?? k}</td><td className="r num">{val}</td>
                <td className="barcell"><div className="bar"><span className={k === "COMPLETED" ? "blue" : "amber"} style={{ width: `${(val / maxOc) * 100}%` }} /></div></td></tr>
            ))}</tbody></table>
          )}
          <p className="small">Reserve breaches: <b className={bundle.summary.reserve_breaches ? "bad" : ""}>{bundle.summary.reserve_breaches}</b> · emergency stop used: <b>{bundle.summary.estop_triggered ? "yes" : "no"}</b></p>
        </div>
        <div className="panel">
          <header className="panel-h"><h3>Audit trail highlights</h3><span className={`chip ${bundle.audit.verified ? "benefit" : "harm"} sm`}>{bundle.audit.verified ? "chain verifies" : "chain does NOT verify"}</span></header>
          {audit === null ? <div className="skeleton" style={{ height: 160 }} aria-label="Loading audit trail" /> : keyEvents.length === 0 ? <p className="empty">No e-stops, restoration staggers or trips recorded in this run.</p> : (
            <ol className="timeline">{keyEvents.map((a) => (
              <li key={a.seq} className={a.type === "ESTOP" || a.type === "BLOCKED_BY_ESTOP" ? "harm" : a.type === "DT_TRIP" ? "warn" : ""}>
                <span className="num tl-t">Day {Math.floor(a.t / 96)} · {String(Math.floor((a.t % 96) / 4)).padStart(2, "0")}:{String((a.t % 4) * 15).padStart(2, "0")}</span>
                <span className="tl-e"><b>{a.type.replaceAll("_", " ").toLowerCase()}</b> <span className="xsmall muted">{a.run}</span></span>
                <span className="xsmall">{a.detail ?? a.note ?? (a.dt !== undefined ? `DT${a.dt}${a.loading_pct ? ` at ${a.loading_pct}%` : ""}` : "")}</span>
              </li>
            ))}</ol>
          )}
          <p className="xsmall muted">Entries are hash-chained ({bundle.audit.entries} in this run); tampering with any entry breaks the chain.</p>
        </div>
      </section>
    </>
  );
}

const TABLES = ["households", "decisions", "outcomes", "events", "ledger", "economics", "dt_timeseries"];
export function Exports({ bundle }: { bundle: Bundle }) {
  const id = bundle.meta.run_id;
  return (
    <section className="panel">
      <header className="panel-h"><h2>Export and reproduce this run</h2><span className="tag sim">Synthetic data only</span></header>
      <dl className="kv wide">
        <div><dt>Run identifier</dt><dd><code>{id}</code></dd></div>
        <div><dt>Scenario and seed</dt><dd>{bundle.meta.scenario}, seed {bundle.meta.seed}</dd></div>
        <div><dt>Configuration hash</dt><dd><code className="xsmall">{bundle.meta.config_hash}</code></dd></div>
        <div><dt>Result hash</dt><dd><code className="xsmall">{bundle.meta.result_hash}</code></dd></div>
        <div><dt>Code and model versions</dt><dd className="small">{Object.entries(bundle.meta.versions).map(([k, v]) => `${k} ${v}`).join(", ")}</dd></div>
      </dl>
      <h3 className="sub-h">Downloads</h3>
      <div className="downloads">
        <a className="btn primary" href={`${LAB}/runs/${id}/export/json`}>Full result bundle (JSON)</a>
        <a className="btn ghost" href={`${LAB}/runs/${id}/export/html`} target="_blank" rel="noreferrer">Human-readable report (HTML) ↗</a>
      </div>
      <p className="small">Tables (CSV): {TABLES.map((t, i) => <span key={t}>{i ? " · " : ""}<a href={`${LAB}/runs/${id}/export/csv?table=${t}`}>{t}</a></span>)}</p>
      <div className="codeblock">
        <p className="xsmall muted">Reproduce from a terminal (same code version gives the same result hash):</p>
        <code>urjasetu run --config runs/{id}/config.json</code>
        <p className="xsmall muted">Check a downloaded bundle:</p>
        <code>urjasetu validate bundle.json</code>
      </div>
    </section>
  );
}

export function Assumptions({ bundle }: { bundle: Bundle }) {
  const [q, setQ] = useState("");
  const rows = bundle.assumptions.filter((a) => `${a.section} ${a.parameter} ${a.description}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <section className="panel">
        <header className="panel-h"><h2>What this prototype does not show</h2><span className="chip warn">Limits</span></header>
        <ul className="limits">{bundle.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
      </section>
      <section className="panel">
        <header className="panel-h"><h3>Household mechanisms modelled</h3></header>
        <table className="data"><tbody>{Object.entries(bundle.reference.mechanisms).map(([k, v]) => <tr key={k}><td className="num"><b>{k}</b></td><td>{v}</td></tr>)}</tbody></table>
        <p className="xsmall muted">A current-transformer clamp measures AC current only; it is never used here as a battery charge sensor. No mechanism exports power to the grid.</p>
      </section>
      <section className="panel">
        <header className="panel-h"><h3>Every parameter in this run</h3>
          <label className="field inline">Filter <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. compliance" /></label></header>
        <div className="scroll"><table className="data">
          <thead><tr><th>Section</th><th>Parameter</th><th className="r">Value</th><th>Status</th><th>Meaning and source</th></tr></thead>
          <tbody>{rows.map((a) => (
            <tr key={`${a.section}.${a.parameter}`}><td>{a.section}</td><td><code className="xsmall">{a.parameter}</code></td>
              <td className="r small num">{typeof a.value === "object" ? JSON.stringify(a.value) : String(a.value)}</td><td className="xsmall"><span className="tag assume">{a.status}</span></td><td className="small">{a.description}</td></tr>
          ))}</tbody></table></div>
        <p className="xsmall muted">{rows.length} of {bundle.assumptions.length} parameters. IDs such as EA-10 and C-011 refer to docs/planning/CLAIM_SOURCE_ASSUMPTION_LEDGER.md.</p>
      </section>
    </>
  );
}
