// Landing: the system architecture (two engines, one server) and the real-data pipeline's live status.
// The status card reads the pipeline API; it never quotes figures that this machine has not produced.
import { motion } from "motion/react";
import { n } from "../format";
import { EASE, reveal } from "../ui/motion";
import { sourceKind, usePipeline } from "./data";

const LANES = [
  {
    k: "pipeline", title: "Real-data pipeline", pkg: "urjasetu", where: "Operator console · /console/",
    input: "Real Pune load (Prayas eMARC), real outages (Prayas ESMI), real weather (Open-Meteo) and real IEX day-ahead prices, when prepared. A synthetic fallback otherwise.",
    steps: ["Quantile load forecast (P10/P50/P90)", "Next-3h outage-risk model", "Grid-stress hours from prices", "Daily target plan", "Safety-constrained dispatch", "Independent safety gate", "Year-long reliability study", "Feeder twin (unbalanced power flow)", "Savings measurement and settlement"],
    asks: "What would happen on real demand, outages and prices?",
  },
  {
    k: "lab", title: "Scenario lab", pkg: "urjasetu.lab", where: "Scenario simulator · /app",
    input: "A synthetic 4-transformer, 400-home feeder over a 30-day heat wave, with faults injected on purpose: comms loss, e-stop, low charge, forecast error, rebound.",
    steps: ["Day-ahead forecast vs baselines", "Hard eligibility rules", "Independent safety gate", "Paired engine: baseline vs UrjaSetu", "Reliability ledger", "Fairness", "Four economic perspectives", "Hash-chained audit trail", "21 presets × 10 seeds"],
    asks: "Under controlled conditions, when does it help, do nothing or cause harm?",
  },
];

export function Architecture() {
  return (
    <div className="arch" aria-labelledby="arch-h">
      <h3 id="arch-h" className="arch-h">Two engines, one question, one server</h3>
      <div className="arch-lanes">
        {LANES.map((l, i) => (
          <motion.section key={l.k} className={`arch-lane ${l.k}`} {...reveal} transition={{ duration: 0.6, ease: EASE, delay: i * 0.1 }}
            aria-label={`${l.title}: ${l.asks}`}>
            <p className="arch-ask">{l.asks}</p>
            <div className="arch-box in"><span className="arch-tag">Input</span>{l.input}</div>
            <div className="arch-arrow" aria-hidden="true">↓</div>
            <div className="arch-box core">
              <span className="arch-tag">{l.title} <code>{l.pkg}</code></span>
              <ol>{l.steps.map((s) => <li key={s}>{s}</li>)}</ol>
            </div>
            <div className="arch-arrow" aria-hidden="true">↓</div>
            <div className="arch-box out"><span className="arch-tag">Interface</span>{l.where}</div>
          </motion.section>
        ))}
      </div>
      <div className="arch-server">
        <code>urjasetu.server</code> one local process on 127.0.0.1: landing page, simulator, console, <code>/api/*</code> and <code>/api/lab/*</code>.
        Everything downstream of the inputs is <strong>simulated</strong>; nothing contacts a household or device.
      </div>
    </div>
  );
}

const SOURCE_ROWS: [string, string][] = [["load", "Household load"], ["outages", "Supply outages"], ["grid_stress", "Grid stress (prices)"], ["fleet", "Homes and batteries"]];

export function PipelineStatus() {
  const p = usePipeline();
  return (
    <section className="pipe" aria-labelledby="pipe-h">
      <div className="pipe-head">
        <h3 id="pipe-h">The real-data pipeline, as it runs on this machine</h3>
        <a className="btn ghost sm" href="/console/">Open the operator console <span className="arrow" aria-hidden="true">→</span></a>
      </div>
      {p.state === "loading" && <div className="skeleton" style={{ height: 150 }} aria-label="Loading the pipeline status" />}
      {p.state === "error" && (
        <div className="lp-error paper-error" role="alert"><strong>The pipeline API is not reachable.</strong><p className="small">{p.message}</p></div>
      )}
      {p.state === "ready" && (() => {
        const o = p.data.overview, fm = o.forecast_metrics, om = o.outage_metrics;
        const anyReal = Object.values(o.sources).some((s) => sourceKind(s) === "real");
        return (
          <div className="pipe-grid">
            <div>
              <ul className="pipe-sources">
                {SOURCE_ROWS.map(([k, label]) => {
                  const kind = sourceKind(o.sources[k] ?? "none");
                  return (
                    <li key={k}>
                      <span>{label}</span>
                      <span className={`tag ${kind === "real" ? "assume" : kind === "none" ? "illus" : "sim"}`}>{kind === "real" ? "Real" : kind === "none" ? "Not used" : kind === "synthetic" ? "Synthetic" : "Simulated"}</span>
                    </li>
                  );
                })}
              </ul>
              {!anyReal && (
                <p className="xsmall muted">The real datasets are licensed separately and downloaded by each user, so this machine is running the
                  pipeline on its synthetic fallback. See RUNNING.md, "Real data".</p>
              )}
            </div>
            <dl className="pipe-stats">
              <div><dt>Forecast error, held-out hours</dt><dd className="num">{n(fm.mae_model_kw, 2)} kW <small>vs {n(fm.mae_baseline_kw, 2)} seasonal-naive</small></dd></div>
              <div><dt>P10–P90 band coverage</dt><dd className="num">{n((fm.coverage_p10_p90 ?? 0) * 100, 0)}% <small>nominal 80%</small></dd></div>
              <div><dt>Outage-risk model, hours with supply on</dt><dd className="num">AUC {n(om.auc_supply_on ?? null, 2)}</dd></div>
              <div><dt>Independent gate (this run)</dt><dd className="num">{o.safety_gate ? `${o.safety_gate.approved_calls} approved · ${o.safety_gate.vetoes} blocked · ${o.safety_gate.reserve_breaches} below reserve` : "n/a"}</dd></div>
            </dl>
            <div className="pipe-studies">
              <p><strong>Year-long reliability study:</strong> {p.data.reliability ? "available; see the console." : "not produced on this machine. It needs all three real datasets (scripts/run_reliability_study.py)."}</p>
              <p><strong>Feeder twin (power flow):</strong> {p.data.twin ? "available; see the console." : "not produced on this machine (scripts/run_feeder_twin.py, an overnight run)."}</p>
              <p className="xsmall muted">On real Pune outages the team's study found no reduction in outages from peak calls. The gain it found came from
                backup-first shedding of non-critical load during long cuts. Those figures were produced before this release's reserve-accounting fix and
                must be rerun before they are quoted; see submission/CLAIMS_AND_EVIDENCE.md.</p>
            </div>
          </div>
        );
      })()}
    </section>
  );
}
