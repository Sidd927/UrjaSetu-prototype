import { useMemo, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Bundle } from "../api";
import type { Focus } from "../App";
import { AXIS, SeasonPeaks, TOOLTIP } from "../components/Charts";
import { n } from "../format";
import { EveningPlot } from "../ui/EveningPlot";
import { DayPicker, featuredDay } from "./Overview";

/* eslint-disable @typescript-eslint/no-explicit-any */
export function Feeder({ bundle, focus }: { bundle: Bundle; onGo: (v: string, f?: Focus) => void; focus: Focus }) {
  const ts = bundle.timeseries;
  const [day, setDay] = useState(focus.day ?? featuredDay(bundle));
  const [dt, setDt] = useState(() => {
    if (focus.dt !== undefined) return focus.dt;
    let best = 0, bv = -1;
    for (let k = 0; k < bundle.summary.transformers; k++) {
      const v = Math.max(...ts.baseline_prospective_kw[k]);
      if (v > bv) { bv = v; best = k; }
    }
    return best;
  });
  const rows = useMemo(() => Array.from({ length: bundle.summary.transformers }, (_, k) => {
    const rating = ts.rating_kw;
    const over = (arr: number[], cause: number[]) => arr.reduce((a, v, i) => a + (cause[i] === 0 && v > rating ? 0.25 : 0), 0);
    const outs = (cause: number[], c: number) => cause.reduce((a, v) => a + (v === c ? 0.25 : 0), 0);
    return {
      k, homes: bundle.households.filter((h) => h.dt === k).length,
      part: bundle.households.filter((h) => h.dt === k && h.participant).length,
      peakB: Math.max(...ts.baseline_prospective_kw[k]) / rating * 100, peakU: Math.max(...ts.urjasetu_prospective_kw[k]) / rating * 100,
      overB: over(ts.baseline_prospective_kw[k], ts.baseline_cause[k]), overU: over(ts.urjasetu_prospective_kw[k], ts.urjasetu_cause[k]),
      tripB: outs(ts.baseline_cause[k], 3), tripU: outs(ts.urjasetu_cause[k], 3), shedB: outs(ts.baseline_cause[k], 2), shedU: outs(ts.urjasetu_cause[k], 2),
      faultB: outs(ts.baseline_cause[k], 1),
    };
  }), [bundle, ts]);
  const maxPk = Math.max(...rows.map((r) => Math.max(r.peakB, r.peakU)), 130);
  const delta = (b: number, u: number, d = 1) => {
    const x = u - b;
    return <span className={`delta ${x < -1e-9 ? "good" : x > 1e-9 ? "bad" : ""}`}>{n(b, d)} → {n(u, d)}</span>;
  };
  return (
    <>
      <section className="panel">
        <header className="panel-h">
          <div>
            <h2>Transformer loading, baseline against UrjaSetu</h2>
            <p className="muted small">Lines show the demand the transformer would carry if energised. The supply lanes below show when each run was de-energised and why.</p>
          </div>
          <div className="ctl-row">
            <div className="seg" role="group" aria-label="Transformer">
              {Array.from({ length: bundle.summary.transformers }, (_, k) => <button key={k} type="button" aria-pressed={k === dt} onClick={() => setDt(k)}>DT{k}</button>)}
            </div>
            <DayPicker bundle={bundle} day={day} setDay={setDay} label="Day" />
          </div>
        </header>
        <EveningPlot bundle={bundle} day={day} dt={dt} tone="paper" height={380} width={1040} />
        <p className="xsmall muted">Move the pointer over the chart, or focus it and use the arrow keys, to read any 15-minute block. All values simulated.</p>
      </section>
      <section className="panel">
        <header className="panel-h"><h2>Evening peaks across the season, DT{dt}</h2><span className="tag sim">Simulated</span></header>
        <SeasonPeaks bundle={bundle} dt={dt} onPick={setDay} />
        <p className="xsmall muted">Select a bar to open that day above.</p>
      </section>
      <section className="panel">
        <header className="panel-h"><h2>Season summary by transformer</h2></header>
        <div className="scroll"><table className="data">
          <thead><tr><th>DT</th><th className="r">Homes</th><th className="r">Participants</th><th>Highest load, baseline vs UrjaSetu</th>
            <th className="r">Hours over rating</th><th className="r">Trip outage h</th><th className="r">Shed h</th><th className="r">Fault outage h</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.k} aria-selected={r.k === dt} className="clickable" tabIndex={0} onClick={() => setDt(r.k)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setDt(r.k); } }}>
              <td><b>DT{r.k}</b></td><td className="r num">{r.homes}</td><td className="r num">{r.part}</td>
              <td className="pair">
                <span className="pairbar"><i className="b" style={{ width: `${(r.peakB / maxPk) * 100}%` }} /><i className="u" style={{ width: `${(r.peakU / maxPk) * 100}%` }} /><em style={{ left: `${(100 / maxPk) * 100}%` }} /></span>
                <span className="num xsmall">{n(r.peakB, 0)}% · <b className="blue">{n(r.peakU, 0)}%</b></span>
              </td>
              <td className="r num">{delta(r.overB, r.overU)}</td><td className="r num">{delta(r.tripB, r.tripU, 2)}</td>
              <td className="r num">{delta(r.shedB, r.shedU, 2)}</td><td className="r num">{n(r.faultB, 2)}</td></tr>
          ))}</tbody>
        </table></div>
        <p className="xsmall muted">The vertical tick marks 100% of rating. Fault outages are identical in both runs by construction (paired experiment); flexibility cannot prevent them.</p>
      </section>
    </>
  );
}

export function Forecast({ bundle }: { bundle: Bundle }) {
  const fc = bundle.forecast;
  const [split, setSplit] = useState<"validation" | "test" | "season">("test");
  const rows = split === "season" ? fc.season_evaluation : fc.evaluation.filter((r: any) => r.split === split);
  const ser = fc.test_series;
  const models = Object.keys(ser.predicted_kw);
  const bestBase = (fc.evaluation as any[]).filter((r) => r.split === "validation" && r.is_baseline)
    .sort((a, b) => a.evening.mae_kw - b.evening.mae_kw)[0]?.model;
  const data: any[] = [];
  const days = ser.days.slice(-4);
  days.forEach((d: number, i: number) => {
    const idx = ser.days.length - days.length + i;
    for (let b = 64; b < 96; b += 1) {
      const row: any = { label: `D${d} ${String(Math.floor(b / 4)).padStart(2, "0")}:${String((b % 4) * 15).padStart(2, "0")}`, actual: ser.actual_kw[idx][b] };
      models.forEach((m) => { row[m] = ser.predicted_kw[m][idx][b]; });
      data.push(row);
    }
  });
  const best = Math.min(...rows.map((r: any) => r.evening.mae_kw));
  const ev = bundle.events.find((e) => e.status === "EVENT" && e.selected);
  return (
    <>
      <section className="panel">
        <header className="panel-h">
          <div>
            <h2>Day-ahead transformer load forecast</h2>
            <p className="muted small">Issued the day before at 18:00 using loads up to two days old (the previous evening is not yet known). Synthetic data.</p>
          </div>
          <span className="tag forecast">Synthetic-data evaluation, not field accuracy</span>
        </header>
        <div className="callout-row">
          <div><span className="xsmall muted">Model used for dispatch</span><b className="num big">{fc.selected_model}</b><span className="xsmall">chosen by {fc.selection_reason}</span></div>
          <div><span className="xsmall muted">Uncertainty band (validation residuals)</span><b className="num big">{n(fc.residual_q10_kw)} / +{n(fc.residual_q90_kw)} kW</b><span className="xsmall">{n(fc.interval_coverage_validation * 100, 0)}% coverage on validation</span></div>
        </div>
        <div className="seg" role="tablist" aria-label="Evaluation period">
          {(["validation", "test", "season"] as const).map((s) => (
            <button key={s} type="button" role="tab" aria-selected={split === s} onClick={() => setSplit(s)}>
              {s === "validation" ? "Validation (used to choose)" : s === "test" ? "Test (held out)" : "Simulated season"}
            </button>
          ))}
        </div>
        <div className="scroll" style={{ marginTop: 12 }} role="tabpanel"><table className="data">
          <thead><tr><th>Model</th><th className="r">Evening MAE kW</th><th className="r">RMSE kW</th><th className="r">MAPE %</th><th className="r">Bias kW</th>
            <th className="r">Stress evenings</th><th className="r">Precision</th><th className="r">Recall</th></tr></thead>
          <tbody>{rows.map((r: any) => (
            <tr key={r.model} aria-selected={r.model === fc.selected_model}>
              <td>{r.label}{r.is_baseline ? <span className="chip neutral sm">baseline</span> : null}{r.model === fc.selected_model ? <span className="chip info sm">selected</span> : null}</td>
              <td className={`r num ${r.evening.mae_kw === best ? "strong" : ""}`}>{n(r.evening.mae_kw, 2)}</td><td className="r num">{n(r.evening.rmse_kw, 2)}</td><td className="r num">{n(r.evening.mape_pct, 1)}</td>
              <td className="r num">{n(r.evening.bias_kw, 2)}</td><td className="r num">{r.stress_detection.stress_events}</td>
              <td className="r num">{n(r.stress_detection.precision, 2)}</td><td className="r num">{n(r.stress_detection.recall, 2)}</td></tr>
          ))}</tbody>
        </table></div>
        <p className="xsmall muted">Splits are chronological: train, then validation, then test (the 30 days before the season). A stress evening is a (day, transformer) whose evening peak exceeds the dispatch target loading. Bold: lowest MAE in this split.</p>
      </section>
      <section className="panel">
        <header className="panel-h"><h2>Held-out test evenings, DT{ser.dt_index}: forecast against actual</h2><span className="tag forecast">Forecast</span></header>
        <div role="img" aria-label={`Forecast versus actual load on the last ${days.length} held-out test evenings for DT${ser.dt_index}, 16:00 to 24:00 each evening`}>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={data} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
              <CartesianGrid stroke="var(--rule)" vertical={false} />
              <XAxis dataKey="label" interval={15} {...AXIS} />
              <YAxis unit=" kW" width={64} {...AXIS} domain={["auto", "auto"]} />
              <Tooltip {...TOOLTIP} formatter={(v: any, name: any) => [`${n(v)} kW`, name]} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Line dataKey="actual" name="Actual (synthetic)" stroke="var(--text)" dot={false} strokeWidth={2} isAnimationActive={false} />
              <Line dataKey={fc.selected_model} name={`${fc.selected_model} (selected)`} stroke="var(--amber-mark)" strokeDasharray="6 3" dot={false} strokeWidth={2.2} isAnimationActive={false} />
              {bestBase && bestBase !== fc.selected_model && <Line dataKey={bestBase} name={`${bestBase} (best baseline)`} stroke="var(--base)" strokeDasharray="2 3" dot={false} isAnimationActive={false} />}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>
      {ev && (
        <section className="panel">
          <header className="panel-h"><h2>How forecast uncertainty enters dispatch (day {ev.day})</h2></header>
          <p className="small">The planner sizes each transformer's target from the forecast quantile chosen in the scenario (<b>{bundle.config.dispatch.risk_quantile.toUpperCase()}</b>), against a trigger of {n(bundle.config.dispatch.trigger_loading * 100, 0)}% and a target of {n(bundle.config.dispatch.target_loading * 100, 0)}% of rating.
            Under-forecasting means homes are not called on evenings that need them; over-forecasting spends battery cycles and causes rebound for nothing.
            Try the forecast-error stress case, or switch to P90 in the scenario lab.</p>
          <div className="scroll"><table className="data"><thead><tr><th>DT</th><th className="r">Forecast peak kW</th><th className="r">Required kW</th><th className="r">Target kW (with margin)</th><th className="r">Expected kW</th><th className="r">Delivered peak kW</th></tr></thead>
            <tbody>{ev.forecast_peak_kw.map((p: number, k: number) => (
              <tr key={k}><td>DT{k}</td><td className="r num">{n(p)}</td><td className="r num">{n(ev.dt_required_kw[k])}</td><td className="r num">{n(ev.dt_target_kw[k])}</td><td className="r num">{n(ev.dt_expected_kw[k])}</td><td className="r num">{n(ev.dt_delivered_peak_kw[k])}</td></tr>
            ))}</tbody></table></div>
        </section>
      )}
    </>
  );
}
