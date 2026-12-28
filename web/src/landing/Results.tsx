// Landing section 7: honest results from the seeded benchmark (GET /api/lab/benchmark). Nothing here is hard-coded;
// callouts are computed from the data, so a regenerated benchmark updates the page.
import { motion } from "motion/react";
import { useMemo, useState } from "react";
import { n } from "../format";
import { EASE, reveal } from "../ui/motion";
import { PipelineStatus } from "./Architecture";
import { useBenchmark, type Benchmark } from "./data";

export const PRESET_LABEL: Record<string, string> = {
  normal: "Default feeder", weak_transformers: "Weak transformers", frequent_shortfall: "Frequent supply shortfall",
  oem_solar_recharge: "OEM solar-hour recharge", optimistic: "Optimistic participation", pessimistic: "Pessimistic participation",
  low_participation: "Low participation", no_eligible: "Nobody eligible", stress_comms_failure: "Communications failure",
  stress_low_soc: "Overstated battery charge", stress_forecast_error: "Forecast error", stress_restoration_rebound: "Restoration rebound",
  estop_demo: "Emergency stop", asset_protection_policy: "Call more often (95% trigger)", capacity_greedy: "Largest batteries first",
  strict_safety: "Strict safety policy",
};
const HYPO = new Set(["oem_solar_recharge"]);
const CURATED = ["weak_transformers", "oem_solar_recharge", "stress_restoration_rebound", "frequent_shortfall", "normal", "asset_protection_policy", "stress_forecast_error", "strict_safety"];
const KEY = "avoided_critical_interruption_household_hours";

function Strip({ v, seeds }: { v: Record<string, number>; seeds: number }) {
  const b = v["NET BENEFIT"] ?? 0, h = v["NET HARM"] ?? 0, z = seeds - b - h;
  const cells = [...Array(b).fill("b"), ...Array(z).fill("z"), ...Array(h).fill("h")];
  return (
    <span className="strip" role="img" aria-label={`${b} of ${seeds} seeds net benefit, ${z} no material change, ${h} net harm`}>
      {cells.map((c, i) => <i key={i} className={c} />)}
    </span>
  );
}

function Chart({ data, names }: { data: Benchmark; names: string[] }) {
  const rows = names.map((k) => ({ k, s: data.presets[k].stats[KEY], v: data.presets[k].verdicts, eco: data.presets[k].stats.resource_inr_per_year.mean }))
    .sort((a, b) => b.s.mean - a.s.mean);
  const lo = Math.min(-20, ...rows.map((r) => r.s.p10)), hi = Math.max(...rows.map((r) => r.s.p90)) * 1.05;
  const x = (v: number) => ((v - lo) / (hi - lo)) * 100;
  const ecoMin = Math.min(...rows.map((r) => r.eco), -1);
  return (
    <div className="bench" role="table" aria-label="Benchmark: critical-load household-hours avoided per preset, 10 paired seeds each">
      <div className="bench-row bench-head" role="row">
        <span role="columnheader">Scenario preset</span>
        <span role="columnheader">Critical household-hours avoided: P10–P90 range, <b>●</b> mean</span>
        <span role="columnheader">10 seeds</span>
        <span role="columnheader" className="r">Resource value, ₹/yr (mean)</span>
      </div>
      {rows.map((r, i) => (
        <motion.div key={r.k} className="bench-row" role="row" initial={{ opacity: 0, x: -8 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }}
          transition={{ duration: 0.45, ease: EASE, delay: i * 0.04 }}>
          <span role="cell" className="bench-name">{PRESET_LABEL[r.k] ?? r.k}{HYPO.has(r.k) && <span className="tag hypo">Hypothetical</span>}</span>
          <span role="cell" className="bench-range" aria-label={`mean ${n(r.s.mean, 1)}, P10 ${n(r.s.p10, 1)}, P90 ${n(r.s.p90, 1)}`}>
            <span className="zero" style={{ left: `${x(0)}%` }} />
            <span className="bar" style={{ left: `${x(r.s.p10)}%`, width: `${Math.max(0.6, x(r.s.p90) - x(r.s.p10))}%` }} />
            <span className="dot" style={{ left: `${x(r.s.mean)}%` }} />
            <span className="val num" style={{ left: `${x(r.s.mean)}%` }}>{n(r.s.mean, 0)} h</span>
          </span>
          <span role="cell"><Strip v={r.v} seeds={data.seeds_per_preset} /></span>
          <span role="cell" className="bench-eco r">
            <span className="eco-bar" style={{ width: `${(Math.abs(r.eco) / Math.abs(ecoMin)) * 100}%` }} />
            <span className={`num ${r.eco < 0 ? "red" : ""}`}>{r.eco < 0 ? "−" : ""}₹{Math.abs(Math.round(r.eco)).toLocaleString("en-IN")}</span>
          </span>
        </motion.div>
      ))}
      <div className="bench-axis" aria-hidden="true">
        <span />
        <span className="axis"><span style={{ left: `${x(0)}%` }}>0</span><span style={{ left: `${x(100)}%` }}>100 h</span><span style={{ left: `${x(200)}%` }}>200 h</span></span>
        <span /><span />
      </div>
    </div>
  );
}

export function Results() {
  const bench = useBenchmark();
  const [all, setAll] = useState(false);
  const facts = useMemo(() => {
    if (bench.state !== "ready") return null;
    const p = bench.data.presets, keys = Object.keys(p).filter((k) => k !== "no_eligible");
    const negEco = keys.filter((k) => p[k].stats.resource_inr_per_year.mean < 0).length;
    const harmSeeds = keys.reduce((a, k) => a + (p[k].verdicts["NET HARM"] ?? 0), 0);
    const total = keys.length * bench.data.seeds_per_preset;
    const best = keys.reduce((a, k) => (p[k].stats[KEY].mean > p[a].stats[KEY].mean ? k : a));
    const noHarm = keys.filter((k) => !(p[k].verdicts["NET HARM"] ?? 0));
    return { negEco, keys: keys.length, harmSeeds, total, best, noHarm, normal: p.normal };
  }, [bench]);
  return (
    <section className="l-section paper results" id="results" aria-labelledby="results-h">
      <div className="l-wrap">
        <motion.div {...reveal}>
          <span className="eyebrow">Honest results</span>
          <h2 id="results-h" className="l-h2 serif narrow">Coordination is not automatically beneficial.</h2>
          <p className="lede narrow">UrjaSetu tests when flexibility helps, when it does nothing, when rebound or failure makes things worse, and when the
            economics do not work. Every scenario-lab preset below was run on 10 paired seeds; the real-data pipeline's status follows.</p>
        </motion.div>
        {bench.state === "loading" && <div className="skeleton" style={{ height: 320 }} aria-label="Loading benchmark" />}
        {bench.state === "error" && (
          <div className="lp-error paper-error" role="alert">
            <strong>The benchmark could not be loaded from the local API.</strong>
            <p className="small">{bench.message} It is generated with <code>make benchmark</code> and is also tabulated in docs/VALIDATION_REPORT.md.</p>
          </div>
        )}
        {bench.state === "ready" && facts && (
          <>
            <div className="callouts">
              <motion.div {...reveal} className="callout">
                <span className="num big">{facts.normal.verdicts["NET BENEFIT"] ?? 0}<small>/10</small></span>
                <p>seeds of the default feeder show a net benefit; {facts.normal.verdicts["NO MATERIAL CHANGE"] ?? 0} show no material change and {facts.normal.verdicts["NET HARM"] ?? 0} show harm.</p>
              </motion.div>
              <motion.div {...reveal} className="callout">
                <span className="num big">{PRESET_LABEL[facts.best]}</span>
                <p>has the largest mean benefit. Benefit concentrates where transformers actually trip or supply is shed near the margin.</p>
              </motion.div>
              <motion.div {...reveal} className="callout neg">
                <span className="num big">{facts.negEco}<small>/{facts.keys}</small></span>
                <p>presets have a negative resource value. A standard inverter recharges straight away at night prices, so the energy alone does not pay for the programme.</p>
              </motion.div>
            </div>
            <Chart data={bench.data} names={all ? Object.keys(bench.data.presets) : CURATED.filter((k) => k in bench.data.presets)} />
            <div className="bench-foot">
              <div className="legend xsmall">
                <span><i className="sq b" /> net benefit</span><span><i className="sq z" /> no material change (within ±0.25 h)</span><span><i className="sq h" /> net harm</span>
                <span className="tag sim">Simulated · synthetic feeder · not field results</span>
              </div>
              <button type="button" className="btn ghost sm" onClick={() => setAll((a) => !a)} aria-expanded={all}>
                {all ? "Show the key presets" : `Show all ${Object.keys(bench.data.presets).length} presets`}
              </button>
            </div>
            <p className="small muted bench-note">
              {facts.harmSeeds} of {facts.total} seeded runs (excluding the no-eligible control) end in small net harm. A typical cause is an outage soon after an
              event, which finds a participant's battery lower than it would otherwise have been (docs/SAFETY_AND_FAILURE_MODES.md). {facts.noHarm.length ? `Presets with no harm seeds: ${facts.noHarm.map((k) => PRESET_LABEL[k] ?? k).join(", ")}.` : ""}
            </p>
            <PipelineStatus />
          </>
        )}
      </div>
    </section>
  );
}
