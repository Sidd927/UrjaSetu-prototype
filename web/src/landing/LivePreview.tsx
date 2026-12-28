// Landing section 5: a compact preview driven by the real engine through the local API. No fake data:
// if the API is unreachable the section says so and offers a retry.
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import type { Bundle } from "../api";
import { n, signed } from "../format";
import { Link } from "../router";
import { EveningPlot } from "../ui/EveningPlot";
import { EASE, reveal } from "../ui/motion";
import { seedSpread, spreadSentence, spreadTone, verdictCounts } from "../ui/SeedSpread";
import { eventDays, pickEvening, useBenchmark, usePresetRun } from "./data";

const PRESETS = [
  { id: "normal", label: "Default feeder", d: "A stressed peri-urban feeder in a 30-day heat wave." },
  { id: "weak_transformers", label: "Weak transformers", d: "Older transformers whose protection trips at a lower sustained overload." },
  { id: "frequent_shortfall", label: "Frequent shortfall", d: "Weak evening supply, so load shedding is frequent and deeper." },
];

function verdictOf(b: Bundle) {
  const h = b.summary.headline;
  if (h.verdict === "NET BENEFIT") return { tone: "benefit", text: `${n(h.avoided, 0)} critical-load household-hours of interruption avoided` };
  if (h.verdict === "NET HARM") return { tone: "harm", text: `${n(-h.avoided, 0)} critical-load household-hours of interruption added` };
  return { tone: "neutral", text: "No material change in critical-load interruptions" };
}

function Elapsed() {
  const [s, setS] = useState(0);
  useEffect(() => { const id = window.setInterval(() => setS((x) => x + 1), 1000); return () => window.clearInterval(id); }, []);
  return <span className="num">{s}s</span>;
}

function Result({ b, preset }: { b: Bundle; preset: string }) {
  const pick = useMemo(() => pickEvening(b), [b]);
  const days = useMemo(() => eventDays(b), [b]);
  const [day, setDay] = useState(pick.day);
  const [dt, setDt] = useState(pick.dt);
  useEffect(() => { setDay(pick.day); setDt(pick.dt); }, [pick]);
  const bench = useBenchmark();
  const spread = seedSpread(bench.state === "ready" ? bench.data : null, preset);
  const v = verdictOf(b), s = b.summary, led = b.ledger;
  const di = days.indexOf(day);
  return (
    <div className="lp-result">
      <div className="lp-verdict">
        {spread && (
          <div className="lp-spread">
            <span className="tag sim">Simulated · {spread.seeds}-seed benchmark, this preset at its default settings</span>
            <p className={`lp-spread-line ${spreadTone(spread)}`}>{spreadSentence(spread)}</p>
          </div>
        )}
        <span className="tag sim">{spread ? "This run, one draw" : "Simulated"} · seed {b.meta.seed}</span>
        <p className={`lp-verdict-line ${v.tone}${spread ? " lp-seed-line" : ""}`}>{v.text}</p>
        <p className="xsmall lp-verdict-sub">
          Over {s.season_days} simulated days: {n(led.baseline.critical_interruption_household_hours, 0)} household-hours without coordination,
          {" "}{n(led.urjasetu.critical_interruption_household_hours, 0)} with UrjaSetu.
        </p>
        <dl className="lp-stats">
          <div><dt>Home-evenings called</dt><dd className="num">{s.home_events_called}</dd></div>
          <div><dt>Energy displaced</dt><dd className="num">{n(s.delivered_kwh, 0)}<small> kWh</small></dd></div>
          <div><dt>Recharge rebound</dt><dd className="num amber">+{n(s.rebound_extra_import_kwh, 0)}<small> kWh</small></dd></div>
          <div><dt>Overload trips avoided</dt><dd className="num">{signed(s.trips_avoided, 0)}</dd></div>
          <div><dt>Reserve breaches</dt><dd className="num">{s.reserve_breaches}</dd></div>
          <div><dt>Resource value / yr</dt><dd className={`num ${s.resource_value_inr_per_year < 0 ? "red" : ""}`}>{s.resource_value_inr_per_year < 0 ? "−" : ""}₹{Math.abs(Math.round(s.resource_value_inr_per_year)).toLocaleString("en-IN")}</dd></div>
        </dl>
        {spread && (
          <p className="lp-context xsmall">
            <strong>One seed is one draw.</strong> Across {spread.seeds} seeds of this preset: {verdictCounts(spread)}.
          </p>
        )}
        {v.tone === "neutral" && preset === "normal" && (
          <p className="lp-context xsmall">Here most interruptions come from fault outages and whole-transformer shedding, which a battery-backed fan circuit cannot prevent.
            Try <em>Weak transformers</em>, where protection trips near the margin.</p>
        )}
      </div>
      <div className="lp-chart">
        <div className="lp-chart-head">
          <div>
            <strong>DT{dt}, day {day}</strong>
            <span className="xsmall muted"> · shown first: {pick.reason}</span>
          </div>
          <div className="lp-chart-ctl">
            <div className="seg" role="group" aria-label="Transformer">
              {Array.from({ length: s.transformers }, (_, k) => (
                <button key={k} type="button" aria-pressed={k === dt} onClick={() => setDt(k)}>DT{k}</button>
              ))}
            </div>
            <div className="lp-days" role="group" aria-label="Event evening">
              <button type="button" className="btn ghost sm" disabled={di <= 0} onClick={() => setDay(days[di - 1])} aria-label="Previous event evening">←</button>
              <span className="xsmall num">{di + 1} / {days.length} event evenings</span>
              <button type="button" className="btn ghost sm" disabled={di < 0 || di >= days.length - 1} onClick={() => setDay(days[di + 1])} aria-label="Next event evening">→</button>
            </div>
          </div>
        </div>
        {days.length ? <EveningPlot bundle={b} day={day} dt={dt} tone="ink" height={290} /> : <p className="lp-empty">No events were called in this run.</p>}
      </div>
    </div>
  );
}

export function LivePreview() {
  const [preset, setPreset] = useState("normal");
  const [nonce, setNonce] = useState(0);
  const run = usePresetRun(preset, nonce);
  return (
    <section className="l-section paper" id="live" aria-labelledby="live-h">
      <div className="l-wrap">
        <motion.div {...reveal} className="lp-head">
          <div>
            <span className="eyebrow">Live from the engine</span>
            <h2 id="live-h" className="l-h2 narrow">Run the real simulation, right here.</h2>
            <p className="lede narrow">Each choice runs a full paired season through the same engine the simulator uses: baseline and UrjaSetu
              on identical weather, outages and households. Results are cached after the first run.</p>
          </div>
        </motion.div>
        <div className="lp-presets" role="group" aria-label="Scenario">
          {PRESETS.map((p) => (
            <button key={p.id} type="button" aria-pressed={p.id === preset} className="lp-preset" onClick={() => setPreset(p.id)}>
              <span className="lp-preset-t">{p.label}</span>
              <span className="lp-preset-d">{p.d}</span>
            </button>
          ))}
        </div>
        <div className="lp-console ink" aria-busy={run.state === "loading"}>
          <AnimatePresence mode="wait">
            {run.state === "loading" && (
              <motion.div key="l" className="lp-loading" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} role="status">
                <span className="spinner" aria-hidden="true" />
                <span>Simulating 30 days of baseline and UrjaSetu for “{PRESETS.find((p) => p.id === preset)?.label}”… <Elapsed /></span>
              </motion.div>
            )}
            {run.state === "error" && (
              <motion.div key="e" className="lp-error" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} role="alert">
                <strong>The local engine is not reachable, so there is nothing to show.</strong>
                <p className="small">{run.message} Start it with <code>make serve</code>, then retry. No result is substituted.</p>
                <button type="button" className="btn ghost sm" onClick={() => setNonce((x) => x + 1)}>Retry</button>
              </motion.div>
            )}
            {run.state === "ready" && (
              <motion.div key={run.data.meta.run_id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.4, ease: EASE }}>
                <Result b={run.data} preset={preset} />
                <div className="lp-foot">
                  <span className="xsmall mono">{run.data.meta.run_id} · result {run.data.meta.result_hash.slice(0, 19)}…</span>
                  <Link to={`/app/overview?run=${run.data.meta.run_id}`} className="btn primary">Open this run in the simulator <span className="arrow" aria-hidden="true">→</span></Link>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </section>
  );
}
