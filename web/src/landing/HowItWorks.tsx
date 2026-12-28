// Landing section 4: the six-stage pipeline, matched to the engine modules that implement it.
import { AnimatePresence, motion, useInView } from "motion/react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { EASE } from "../ui/motion";

const VB = "0 0 360 240";
const draw = (delay = 0) => ({ initial: { pathLength: 0 }, animate: { pathLength: 1 }, transition: { duration: 1, ease: EASE, delay } });
const fade = (delay = 0) => ({ initial: { opacity: 0 }, animate: { opacity: 1 }, transition: { duration: 0.5, delay } });

function VForecast() {
  const pts = (o: number) => Array.from({ length: 41 }, (_, i) => {
    const hr = i / 40;
    return [20 + i * 8, 190 - 120 * (0.3 + 0.65 * Math.exp(-((hr - 0.62) ** 2) / 0.045)) - o * (0.4 + hr)] as const;
  });
  const line = (o: number) => pts(o).map(([x, y], i) => `${i ? "L" : "M"}${x},${y.toFixed(1)}`).join("");
  const band = `${line(12)}${pts(-9).reverse().map(([x, y]) => `L${x},${y.toFixed(1)}`).join("")}Z`;
  return (
    <svg viewBox={VB} aria-hidden="true">
      <motion.path d={band} fill="var(--amber-mark)" initial={{ opacity: 0 }} animate={{ opacity: 0.16 }} transition={{ duration: 0.6, delay: 0.3 }} />
      <line x1={20} x2={340} y1={78} y2={78} stroke="var(--red)" strokeDasharray="3 3" />
      <text x={340} y={70} textAnchor="end" className="svg-note" style={{ fill: "var(--red)" }}>trigger loading</text>
      <motion.path d={line(0)} fill="none" stroke="var(--amber-mark)" strokeWidth={2.2} strokeDasharray="6 4" {...draw()} />
      <motion.circle cx={20 + 25 * 8} cy={pts(0)[25][1]} r={7} fill="none" stroke="var(--red)" strokeWidth={2} {...fade(0.9)} />
      <text x={20} y={214} className="svg-note">D−1 18:00: tomorrow evening's forecast, P10–P90 band</text>
    </svg>
  );
}
function VEligible() {
  // Proportions of the default synthetic feeder (400 / 198 / 122 / 103), scaled to 40 dots.
  const stages = [40, 20, 12, 10];
  const labels = ["homes", "own an inverter", "consented", "pass every rule once"];
  return (
    <svg viewBox={VB} aria-hidden="true">
      {stages.map((n, row) => (
        <g key={row}>
          {Array.from({ length: 40 }, (_, i) => (
            <motion.circle key={i} cx={22 + (i % 20) * 9} cy={30 + row * 52 + Math.floor(i / 20) * 10} r={3.2}
              fill={i < n ? (row === 3 ? "var(--blue)" : "var(--text)") : "none"} stroke={i < n ? "none" : "var(--rule-2)"}
              initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: row * 0.25 + i * 0.004 }} />
          ))}
          <text x={210} y={39 + row * 52} className="svg-note">{labels[row]}</text>
        </g>
      ))}
    </svg>
  );
}
function VSafety() {
  const y = (u: number) => 210 - u * 180;
  return (
    <svg viewBox={VB} aria-hidden="true">
      <rect x={44} y={26} width={70} height={188} rx={6} fill="none" stroke="var(--text)" strokeWidth={2} />
      <rect x={66} y={18} width={26} height={8} fill="var(--text)" />
      <motion.rect x={50} width={58} rx={3} fill="var(--blue)" initial={{ y: y(0.9), height: 0.9 * 180 - 2 }} animate={{ y: y(0.62), height: 0.62 * 180 - 2 }}
        transition={{ duration: 1.6, ease: EASE, delay: 0.4 }} opacity={0.85} />
      <rect x={50} y={y(0.9)} width={58} height={(0.9 - 0.75) * 180} fill="url(#unc)" opacity={0.5} />
      <defs><pattern id="unc" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="var(--amber-mark)" strokeWidth="2" /></pattern></defs>
      {[[0.75, "charge: lower-confidence estimate", "var(--amber)"], [0.5, "backup floor for essential load", "var(--green)"], [0.3, "minimum charge floor", "var(--red)"]].map(([u, t, c]) => (
        <g key={t as string}>
          <line x1={36} x2={124} y1={y(u as number)} y2={y(u as number)} stroke={c as string} strokeWidth={1.6} strokeDasharray="4 3" />
          <text x={132} y={y(u as number) + 4} className="svg-note" style={{ fill: c as string }}>{t as string}</text>
        </g>
      ))}
      <text x={132} y={232} className="svg-note">An independent gate re-checks it</text>
    </svg>
  );
}
function VCoordinate() {
  const slots = [[0, 3], [1, 4], [0, 2], [2, 5], [3, 6], [1, 3], [4, 7], [2, 4]];
  return (
    <svg viewBox={VB} aria-hidden="true">
      <rect x={70} y={14} width={8 * 32} height={190} fill="var(--blue-soft)" />
      <text x={70} y={226} className="svg-note">event window, 15-minute blocks</text>
      {slots.map(([s, e], i) => (
        <g key={i}>
          <text x={10} y={34 + i * 22} className="svg-note">home {String.fromCharCode(65 + i)}</text>
          <motion.rect x={70 + s * 32} y={22 + i * 22} height={14} rx={2} fill="var(--blue)"
            initial={{ width: 0 }} animate={{ width: (e - s) * 32 - 3 }} transition={{ duration: 0.6, ease: EASE, delay: 0.1 + i * 0.09 }} />
        </g>
      ))}
    </svg>
  );
}
function VMeasure() {
  const base = (i: number) => 150 - 95 * Math.exp(-(((i / 40) - 0.6) ** 2) / 0.04);
  const coord = (i: number) => base(i) + (i > 19 && i < 29 ? 10 * Math.sin(((i - 19) / 10) * Math.PI) : 0) - (i >= 29 && i < 34 ? 5 * Math.sin(((i - 29) / 5) * Math.PI) : 0);
  const pth = (f: (i: number) => number) => Array.from({ length: 41 }, (_, i) => `${i ? "L" : "M"}${20 + i * 8},${f(i)}`).join("");
  return (
    <svg viewBox={VB} aria-hidden="true">
      <line x1={20} x2={340} y1={70} y2={70} stroke="var(--red)" strokeDasharray="3 3" />
      <text x={340} y={62} textAnchor="end" className="svg-note" style={{ fill: "var(--red)" }}>rating</text>
      <motion.path d={pth(base)} fill="none" stroke="var(--base)" strokeWidth={2.2} {...draw()} />
      <motion.path d={pth(coord)} fill="none" stroke="var(--blue)" strokeWidth={2.4} {...draw(0.4)} />
      <text x={20} y={190} className="svg-note"><tspan style={{ fill: "var(--base)" }}>■</tspan> same feeder, weather and outages, no coordination</text>
      <text x={20} y={208} className="svg-note"><tspan style={{ fill: "var(--blue)" }}>■</tspan> with UrjaSetu</text>
    </svg>
  );
}
function VAccount() {
  const rows: [string, number, string][] = [["requested", 1, "var(--text)"], ["delivered", 0.71, "var(--blue)"], ["lost: no response, comms, outages", 0.29, "var(--amber-mark)"], ["recharge rebound", 1.15, "var(--amber)"]];
  return (
    <svg viewBox={VB} aria-hidden="true">
      {rows.map(([l, v, c], i) => (
        <g key={l}>
          <text x={20} y={30 + i * 48} className="svg-note">{l}</text>
          <motion.rect x={20} y={38 + i * 48} height={14} rx={2} fill={c} initial={{ width: 0 }} animate={{ width: v * 250 }} transition={{ duration: 0.8, ease: EASE, delay: i * 0.15 }}
            opacity={i === 3 ? 0.55 : 1} />
        </g>
      ))}
      <text x={20} y={232} className="svg-note">Shape only. Real ledgers are in the simulator.</text>
    </svg>
  );
}

const STEPS: { n: string; t: string; d: string; code: string; v: () => ReactNode }[] = [
  { n: "01", t: "Forecast feeder stress", d: "A day-ahead forecast of every transformer's evening load, issued at 18:00 the day before. Persistence, seasonal and four-week baselines compete with ridge regression and gradient boosting on a chronological, leakage-tested split.", code: "forecast.py", v: VForecast },
  { n: "02", t: "Find who can actually help", d: "Most homes cannot. A home needs an inverter, consent, a battery-backed circuit large enough to matter, and a reachable device. Homes with a critical or medical load are permanently exempt.", code: "eligibility.py", v: VEligible },
  { n: "03", t: "Protect the household reserve", d: "Every plan must keep a minimum charge, enough backup hours for essential load and a depth-of-discharge limit, all judged on a lower-confidence estimate of charge. An independent safety gate re-checks each plan separately.", code: "safety.py", v: VSafety },
  { n: "04", t: "Coordinate a limited intervention", d: "Only on stressed transformers. Short slots are staggered across the event window and ordered by a fairness rotation. The plan is re-validated at the start of each slot, with a local fail-safe and an emergency stop.", code: "dispatch.py", v: VCoordinate },
  { n: "05", t: "Measure against a baseline", d: "Every run is paired with the same feeder, weather, outages and household behaviour, with no coordination. The headline is critical-load household-hours of interruption avoided, or added.", code: "ledger.py", v: VMeasure },
  { n: "06", t: "Account for failure, rebound, fairness and cost", d: "No-shows, communication loss and outages mid-event are counted, as is the recharge rebound afterwards. Burden is measured with Jain's index and Gini, and cost from four economic perspectives.", code: "ledger.py · fairness.py · economics.py", v: VAccount },
];

function Step({ s, i, onActive }: { s: (typeof STEPS)[number]; i: number; onActive: (i: number) => void }) {
  const ref = useRef<HTMLLIElement>(null);
  const active = useInView(ref, { margin: "-45% 0px -50% 0px" });
  useEffect(() => { if (active) onActive(i); }, [active, i, onActive]);
  const V = s.v;
  return (
    <li ref={ref} className="how-step">
      <span className="how-n num">{s.n}</span>
      <div>
        <h3>{s.t}</h3>
        <p>{s.d}</p>
        <p className="how-code xsmall"><span className="muted">In the engine:</span> <code>{s.code}</code> <span className="tag sim">Simulated</span></p>
        <div className="how-inline" aria-hidden="true"><V /></div>
      </div>
    </li>
  );
}

export function HowItWorks() {
  const [active, setActive] = useState(0);
  const V = STEPS[active].v;
  return (
    <section className="l-section paper" id="how" aria-labelledby="how-h">
      <div className="l-wrap">
        <span className="eyebrow">How UrjaSetu works</span>
        <h2 id="how-h" className="l-h2 narrow">Six stages, each with a hard rule about what it is allowed to assume.</h2>
      </div>
      <div className="l-wrap how-grid">
        <ol className="how-steps">
          {STEPS.map((s, i) => <Step key={s.n} s={s} i={i} onActive={setActive} />)}
        </ol>
        <div className="how-sticky" aria-hidden="true">
          <div className="how-panel">
            <div className="how-panel-head"><span className="num">{STEPS[active].n}</span> {STEPS[active].t}<span className="tag illus">Diagram</span></div>
            <AnimatePresence mode="wait">
              <motion.div key={active} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.3, ease: EASE }}>
                <V />
              </motion.div>
            </AnimatePresence>
            <div className="how-progress">{STEPS.map((s, i) => <span key={s.n} className={i <= active ? "on" : ""} />)}</div>
          </div>
        </div>
      </div>
    </section>
  );
}
