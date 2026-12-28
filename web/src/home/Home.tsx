// Home page of the reliability workbench (/research/workbench), the product before the virtual power plant (docs/workbench/00,
// ADR-W1). Kept as it was. The current product is in src/vpp; every earlier prototype is listed at /research.
import { useEffect } from "react";
import { Link } from "../router";
import { Brand } from "../ui/Brand";
import "../styles/home.css";

const FLOW = [
  ["Workspace", "Choose the dataset, the as-of Monday and the history window. The evidence class is always on screen."],
  ["Coverage", "Every premises × day before the cut: observed, partial, missing, stuck, offline-marked."],
  ["Episodes", "Minutes become no supply, low voltage or unknown. Interruptions that touch a gap are marked ambiguous."],
  ["Quality", "Duplicates, conflicting rows, implausible readings and bad timestamps are counted, never silently repaired."],
  ["Queue", "Premises ordered by their own event history at the crew's budget, each with its reasons and caveats."],
  ["Abstention", "Where the monitor is offline, stuck or too patchy, UrjaSetu says so and does not rank it."],
  ["Baselines", "Other orderings at the same budget, scored on the week the queue never saw. A losing method stays visible."],
  ["Next steps", "Only safe, human steps: check the register, request the asset mapping, request an authorised reading."],
  ["Review", "The engineer records a decision and a note for the week. Kept in the session, never sent."],
  ["Export", "A JSON or CSV export of exactly what is shown, with thresholds, times and SHA-256 hashes."],
] as const;

const LEDGER: [string, string, string][] = [
  ["Minute readings in the workbench", "SYNTHETIC", "Seeded fixture in the Prayas ESMI file layout, 16 premises, 5 weeks in 2025"],
  ["Prayas ESMI v2.0 (real consumer-premise voltage)", "NOT OBTAINED", "The owner downloads it through Harvard Dataverse; then the registered Track P run decides what it shows"],
  ["Classification thresholds", "REGISTERED", "131 V, 205 V and 400 V from the ESMI FAQ, registered in the Phase 5 protocol before any data"],
  ["Abstention and reason cut-offs", "ASSUMED", "Shown in the app and in every export"],
  ["That the queue predicts better than event history", "NOT CLAIMED", "Phase 4 and Track S found no such advantage, on synthetic data"],
  ["Transformer or feeder mapping", "NOT AVAILABLE", "Consumer premises only; no mapping is inferred"],
  ["Utility integration, pilot, user interviews", "NONE", "Nothing is connected and nothing is sent"],
];

export function Home() {
  useEffect(() => { document.title = "UrjaSetu · Reliability Investigation Workbench"; }, []);
  return (
    <div className="home paper">
      <a href="#main" className="skip">Skip to content</a>
      <header className="home-top ink">
        <div className="home-wrap home-top-in">
          <Brand to="/" />
          <nav aria-label="Main">
            <Link to="/workbench">Workbench</Link>
            <a href="#evidence">What is real</a>
            <Link to="/research">Research archive</Link>
          </nav>
        </div>
      </header>
      <main id="main">
        <p className="home-earlier" role="note"><span className="home-wrap">This is an earlier UrjaSetu prototype, kept for reference. The current one is the <Link to="/">neighbourhood virtual power plant</Link>.</span></p>
        <section className="home-hero ink" aria-labelledby="home-h">
          <div className="home-wrap">
            <p className="eyebrow on-ink">Distribution reliability · Challenge 03 prototype</p>
            <h1 id="home-h">Find the supply problems worth a crew's time, and know when the data is too poor to say.</h1>
            <p className="home-lede">
              UrjaSetu is a reliability investigation workbench for a distribution engineer. It reads minute-wise
              supply voltage from monitored consumer premises and keeps missing data apart from outages. It orders a
              weekly investigation queue by event history and explains every item. Where the evidence is
              insufficient, it abstains.
            </p>
            <div className="home-cta">
              <Link to="/workbench" className="home-btn primary">Open the workbench <span aria-hidden="true">→</span></Link>
              <a href="#evidence" className="home-btn ghost">What is real and what is not</a>
            </div>
            <p className="home-flag" role="note"><b>SYNTHETIC DEMO DATA.</b> The workbench runs on a seeded fixture in the public
              Prayas ESMI file layout. No real reading, utility system or consumer is involved, and nothing is sent anywhere.</p>
          </div>
        </section>

        <section className="home-wrap home-sec" aria-labelledby="flow-h">
          <h2 id="flow-h">One workflow, end to end</h2>
          <ol className="home-flow">
            {FLOW.map(([t, d], i) => <li key={t}><span className="num">{String(i + 1).padStart(2, "0")}</span><b>{t}</b><p>{d}</p></li>)}
          </ol>
        </section>

        <section className="home-wrap home-sec home-split" aria-labelledby="why-h">
          <div>
            <h2 id="why-h">Why event history orders the queue</h2>
            <p>
              Three earlier rounds tried to beat simple event history. A transformer-ranking model (Phase 4) and a
              voltage-informed inspection list (Phase 5, 60 held-out synthetic worlds) both did no better. The
              voltage list's gain was below the registered minimum effect (S-1 INCONCLUSIVE), and its gap-specific
              input showed no value (S-3a FAIL). The workbench therefore uses event history for the order and shows
              voltage as context. Its contribution is the evidence handling around the list, not a better predictor.
            </p>
            <p className="small muted">All research results are SYNTHETIC. See <Link to="/research">the research archive</Link> for each phase and its verdict.</p>
          </div>
          <div className="home-card">
            <h3>Challenge 03 fit, stated plainly</h3>
            <ul>
              <li><b>Direct:</b> none. The workbench does not forecast renewables, balance supply or control devices.</li>
              <li><b>Indirect:</b> neighbourhood-scale reliability evidence. It shows the evening 18:00–22:00 window
                when solar output falls, and the measurement discipline any intermittency intervention would need.</li>
              <li><b>Unproven:</b> any link between an interruption and renewable variability. Time of day is not a cause.</li>
            </ul>
          </div>
        </section>

        <section className="home-wrap home-sec" id="evidence" aria-labelledby="ev-h">
          <h2 id="ev-h">What is real and what is not</h2>
          <div className="home-tablewrap">
            <table className="home-table">
              <caption className="sr-only">Evidence status of each part of the prototype</caption>
              <thead><tr><th scope="col">Item</th><th scope="col">Status</th><th scope="col">Detail</th></tr></thead>
              <tbody>{LEDGER.map(([a, b, c]) => <tr key={a}><th scope="row">{a}</th><td><span className={`home-st s-${b.replace(/\s/g, "")}`}>{b}</span></td><td>{c}</td></tr>)}</tbody>
            </table>
          </div>
        </section>

        <section className="home-wrap home-sec home-end">
          <div>
            <h2>A realistic next step</h2>
            <p>A read-only, 8–12 week shadow trial in one subdivision under a DISCOM's written data approval. It would
              compare the workbench's queue and abstentions with the engineers' own register-based list. It has not
              been arranged.</p>
          </div>
          <Link to="/workbench" className="home-btn primary">Open the workbench <span aria-hidden="true">→</span></Link>
        </section>
      </main>
      <footer className="home-foot">
        <div className="home-wrap">
          <span>UrjaSetu · decision support only · local demonstration server, no authentication: keep it on localhost.</span>
          <span><Link to="/research">Research archive</Link> · <Link to="/stage5m">Stage 5M landing page (historical)</Link></span>
        </div>
      </footer>
    </div>
  );
}
