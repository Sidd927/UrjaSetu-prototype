// Landing hero, navigation, engineering, safety and limitations, final call to action, footer.
import { motion, useInView } from "motion/react";
import { useRef, useState, type RefObject } from "react";
import { Brand } from "../ui/Brand";
import { EASE, reveal, stagger } from "../ui/motion";
import { Link } from "../router";
import { Architecture } from "./Architecture";
import { NetworkStory } from "./NetworkStory";

export function LandingNav({ heroRef }: { heroRef: RefObject<HTMLElement | null> }) {
  const atTop = useInView(heroRef, { margin: "-72px 0px 0px 0px" });
  const [open, setOpen] = useState(false);
  const links: [string, string][] = [["/flex", "Phase 2 demo"], ["#how", "How it works"], ["#live", "Live engine"], ["#results", "Results"], ["#safety", "Safety"], ["/console/", "Console"]];
  return (
    <header className={`l-nav ink ${atTop ? "" : "solid"}`}>
      <div className="l-wrap l-nav-in">
        <Brand />
        <nav aria-label="Page sections" className={open ? "open" : ""}>
          {links.map(([h, l]) => <a key={h} href={h} onClick={() => setOpen(false)}>{l}</a>)}
        </nav>
        <div className="l-nav-cta">
          <Link to="/app" className="btn primary sm">Open simulator</Link>
          <button type="button" className="l-nav-menu btn ghost sm" aria-expanded={open} aria-label="Sections menu" onClick={() => setOpen((o) => !o)}>
            <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d={open ? "M3 3 L13 13 M13 3 L3 13" : "M2 4 H14 M2 8 H14 M2 12 H14"} stroke="currentColor" strokeWidth="1.6" /></svg>
          </button>
        </div>
      </div>
    </header>
  );
}

export function Hero({ heroRef }: { heroRef: RefObject<HTMLElement | null> }) {
  return (
    <section className="hero ink" ref={heroRef} aria-labelledby="hero-h">
      <div className="hero-grid-bg" aria-hidden="true" />
      <div className="l-wrap hero-in">
        <div className="hero-copy">
          <p className="hero-phase2 small" role="note" aria-label="Phase 2 submission">
            <strong>Phase 2 submission:</strong> the current product is <em>advisory-first neighbourhood flexibility
            intelligence</em>. It sends voluntary, capped advice, controls no device, and is tested under realistic shedding
            rules (simulated). <Link to="/flex">Open the Phase 2 advisory demonstrator<span className="arrow" aria-hidden="true"> →</span></Link>{" "}
            The rest of this page documents the earlier Stage-5 battery-coordination research. Its device mechanisms are not
            part of the Phase 2 product.
          </p>
          <motion.span className="eyebrow" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.6 }}>
            Neighbourhood feeder flexibility · simulation-first prototype
          </motion.span>
          <h1 id="hero-h" className="hero-h">
            <motion.span initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, ease: EASE }}>The battery is already there.</motion.span>
            <motion.em initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, ease: EASE, delay: 0.15 }}>The intelligence isn’t.</motion.em>
          </h1>
          <motion.p className="hero-lede" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.8, delay: 0.35 }}>
            UrjaSetu explores whether the inverter batteries already sitting in homes could keep a stressed neighbourhood feeder
            more reliable: keeping lights, fans and phones running through power cuts first, and easing the evening peak only
            with a reserve kept in every home it calls.
          </motion.p>
          <motion.div className="hero-cta" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, delay: 0.5 }}>
            <Link to="/app" className="btn primary lg">Explore the live simulation <span className="arrow" aria-hidden="true">→</span></Link>
            <a href="#how" className="btn ghost lg">See how it works</a>
          </motion.div>
          <p className="hero-note xsmall">Simulated homes and inverters throughout. The simulator’s feeder is synthetic; the operator console replays real Pune load, ESMI outage and IEX price records on a simulated fleet where those datasets are prepared. Every result is measured against a paired baseline.</p>
        </div>
        <motion.div className="hero-visual" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 1, delay: 0.2 }}>
          <NetworkStory />
        </motion.div>
      </div>
    </section>
  );
}

const ENG = [
  { t: "Real-data forecasting and outage risk", d: "On real Pune load and outages when prepared: a LightGBM P10/P50/P90 day-ahead load forecast against seasonal-naive, and a next-3-hour outage-risk model that holds back homes likely to need their backup.", e: "Time-ordered holdouts; every metric reported against a naive baseline, including where the model is weak.", m: "forecast.py · outage_risk.py · grid_stress.py" },
  { t: "Feeder twin and reliability study", d: "A year of real outages replayed against a closed-loop fleet, and the same fleets through unbalanced pandapower power flow on an assumed feeder.", e: "The team's own finding: peak calls did not reduce outages; the reliability lever is backup-first shedding.", m: "reliability.py · feeder_twin.py" },
  { t: "Forecasting against honest baselines", d: "Day-ahead transformer load from persistence, seasonal-naive and four-week baselines, ridge and gradient boosting. Selection uses validation error only.", e: "Leakage test: perturbing the day before leaves every feature unchanged.", m: "forecast.py" },
  { t: "Safety-gated, constrained dispatch", d: "Hard eligibility rules, then an independently written safety gate in both engines, then pre-start re-validation, a local fail-safe and an emergency stop.", e: "Mutation tests: break the engine's eligibility and the gate still blocks; random fleets are checked against separately written oracles.", m: "safety.py · safety_gate.py · dispatch_engine.py" },
  { t: "Household fairness", d: "Selection rotates by recent burden rather than calling the biggest batteries every night. Burden is measured, not assumed.", e: "Jain's index, Gini and burden by income segment, mechanism and battery.", m: "fairness.py" },
  { t: "Reliability accounting", d: "The headline is critical-load household-hours of interruption against a paired baseline, net of failures, rebound and participant risk.", e: "Delivered energy reconciles three ways; failed devices are never counted.", m: "ledger.py" },
  { t: "Rebound and failure modelling", d: "No response, communication loss, device failure, outages mid-event, chargers that draw extra current after reconnection, restoration pickup.", e: "Six fault presets, each runnable from the simulator.", m: "engine.py" },
  { t: "Transparent economics", d: "Resource, societal, DISCOM and participant perspectives, with transfers kept separate, break-even thresholds and a sensitivity tornado.", e: "Credits and incentives are shown to be transfers: they never change the resource test.", m: "economics.py" },
  { t: "Reproducible runs", d: "Seeded random streams, configuration and result hashes, a hash-chained audit trail and full CSV and JSON exports.", e: "Same configuration, same platform, same result hash. Across platforms the boosted-tree forecaster differs slightly; the benchmark's conclusions hold on both.", m: "runner.py · audit.py · report.py" },
];

export function Engineering() {
  return (
    <section className="l-section ink" id="engineering" aria-labelledby="eng-h">
      <div className="l-wrap">
        <motion.div {...reveal}>
          <span className="eyebrow">The engineering behind it</span>
          <h2 id="eng-h" className="l-h2 serif narrow">Built to be argued with.</h2>
          <p className="lede narrow">Every claim the interface makes traces to a module, a test or a run. Two engines test the same idea in
            two ways: on real data where it exists, and under controlled stress where it does not.</p>
        </motion.div>
        <Architecture />
        <ul className="eng">
          {ENG.map((x, i) => (
            <motion.li key={x.t} {...stagger(i % 3)}>
              <h3>{x.t}</h3>
              <p>{x.d}</p>
              <p className="eng-e"><span aria-hidden="true">✓</span> {x.e}</p>
              <code className="eng-m">{x.m}</code>
            </motion.li>
          ))}
          <motion.li {...stagger(1)} className="eng-cta">
            <h3>Read the evidence</h3>
            <p>The validation report covers the tests, the forecast evaluation and the 16-preset benchmark, including the results that did not work.</p>
            <p>In the repository: <code>docs/VALIDATION_REPORT.md</code></p>
          </motion.li>
        </ul>
      </div>
    </section>
  );
}

const ENFORCED = [
  ["Household reserve", "A minimum charge floor, backup hours kept for essential load and a depth-of-discharge cap, all judged on a lower-confidence estimate of charge."],
  ["Eligibility and capability", "Consent, the device capability of each mechanism, fresh telemetry and event budgets. Critical and medical loads are permanently exempt."],
  ["Independent safety gate", "Separately written code re-checks every plan and vetoes any breach before a command is simulated."],
  ["Dispatch failure", "No-shows, communication loss and device failures are modelled and never counted as delivered."],
  ["Emergency stop", "Ends active events, blocks later dispatch and writes the stop to a hash-chained audit trail."],
  ["Fairness", "A rotation by recent burden, with Jain's index, Gini and burden by group reported for every run."],
  ["Uncertain battery health", "Unknown health is assumed to be 0.65. A strict policy that excludes homes without telemetry is offered as a human decision, not a default."],
];
const NOT_SHOWN = [
  "Real feeder data. The feeder is synthetic and uncalibrated.",
  "Real household behaviour, consent or compliance.",
  "Inverter input-interruption physics. This needs a supervised bench test with certified equipment.",
  "Certified device behaviour, or any manufacturer control interface.",
  "Prices, costs and battery degradation. All are assumptions, shown next to every financial output.",
  "The regulatory eligibility of household inverter batteries.",
  "Any deployment. There is no utility, manufacturer or organiser partnership.",
];

export function Safety() {
  return (
    <section className="l-section paper-2" id="safety" aria-labelledby="safety-h">
      <div className="l-wrap">
        <motion.div {...reveal}>
          <span className="eyebrow">Safety and limitations</span>
          <h2 id="safety-h" className="l-h2 narrow">A family’s backup comes first. The limits are part of the result.</h2>
        </motion.div>
        <div className="safety-grid">
          <div>
            <h3 className="safety-h"><span className="chip benefit">Enforced in software</span></h3>
            <dl className="enforced">
              {ENFORCED.map(([k, v], i) => (
                <motion.div key={k} {...stagger(i, 0.04)}><dt>{k}</dt><dd>{v}</dd></motion.div>
              ))}
            </dl>
            <p className="xsmall muted">These are software policy checks inside a simulation, not certified electrical protection.</p>
          </div>
          <div className="notshown">
            <h3 className="safety-h"><span className="chip warn">Not shown by this prototype</span></h3>
            <ul>{NOT_SHOWN.map((x, i) => <motion.li key={x} {...stagger(i, 0.04)}>{x}</motion.li>)}</ul>
            <p className="small">Every assumption and its source: <code>docs/MODEL_AND_ASSUMPTIONS.md</code> in the repository.</p>
          </div>
        </div>
      </div>
    </section>
  );
}

export function FinalCta() {
  const ref = useRef<HTMLElement>(null);
  return (
    <section className="final ink" ref={ref} aria-labelledby="final-h">
      <div className="hero-grid-bg" aria-hidden="true" />
      <div className="l-wrap final-in">
        <motion.h2 {...reveal} id="final-h" className="l-h2 serif final-h">Run the feeder yourself.</motion.h2>
        <motion.p {...stagger(1)} className="lede">
          In the simulator, change participation, battery health, forecast error or the safety floor, or trigger a communications
          failure or an emergency stop, and see which homes were called, why, and what it cost. In the console, replay the
          real-data pipeline hour by hour.
        </motion.p>
        <motion.div {...stagger(2)} className="hero-cta">
          <Link to="/app" className="btn primary lg">Open the simulator <span className="arrow" aria-hidden="true">→</span></Link>
          <a href="/console/" className="btn ghost lg">Open the operator console</a>
        </motion.div>
        <p className="xsmall final-note">Runs locally with <code>make serve</code>. Works offline after setup. Synthetic data only.</p>
      </div>
    </section>
  );
}

export function Footer() {
  return (
    <footer className="l-footer ink">
      <div className="l-wrap l-footer-in">
        <div className="l-footer-brand">
          <Brand />
          <p className="xsmall">A simulation-first decision-support prototype for Yuva Yodha Energy Tech Hackathon 2026, Challenge 03: Grid Reliability &amp;
            Renewable Intermittency. An independent submission. No endorsement by the organisers, any utility or any manufacturer is implied.</p>
          <p className="xsmall">Built with AI coding assistance under the project owner’s direction. Hindi explanations are draft translations awaiting native-speaker review.</p>
        </div>
        <nav aria-label="Project documents" className="l-footer-links">
          <h3>Project</h3>
          <Link to="/app">Scenario simulator</Link>
          <a href="/console/">Operator console (real-data pipeline)</a>
          <Link to="/app/assumptions">Assumptions and limits</Link>
        </nav>
        <div className="l-footer-links">
          <h3>Documents in docs/</h3>
          <span className="small">VALIDATION_REPORT.md</span>
          <span className="small">MODEL_AND_ASSUMPTIONS.md</span>
          <span className="small">SAFETY_AND_FAILURE_MODES.md</span>
          <span className="small">ECONOMICS.md</span>
        </div>
      </div>
    </footer>
  );
}
