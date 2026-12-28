// Hero visual: a neighbourhood feeder told as a six-step sequence. ILLUSTRATIVE, not a simulation result.
// Physics kept honest: no home exports. Called homes stop drawing from mains for a short slot and run their
// lights-and-fans circuit from their own battery, so the transformer carries less. Plays once, then rests.
// Scale kept honest too: the dip is a percent or two of rating, about what the simulator measures (0.2 to 2.9 kW
// on a ~360 kW feeder), so it only matters for a transformer that sits right at its trip margin.
import { motion, useInView, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { EASE } from "../ui/motion";

type Kind = "n" | "p" | "x" | "e" | "s"; // no inverter, not participating, excluded by a rule, eligible, selected
const DT = [
  { name: "DT0", homes: "npnenpxnpnen", aft: 0.6, eve: 0.93, coord: 0.93 },
  { name: "DT1", homes: "nsnpxsnpnenp", aft: 0.68, eve: 1.11, coord: 1.1 },
  { name: "DT2", homes: "snpsnxenpsnp", aft: 0.72, eve: 1.16, coord: 1.14 },
  { name: "DT3", homes: "npsnpxnsnpen", aft: 0.66, eve: 1.08, coord: 1.07 },
];
const TRIP = 1.15;

export const STEPS = [
  { t: "Afternoon", d: "Four distribution transformers feed a peri-urban neighbourhood. About half the homes own an inverter battery, bought for outage backup." },
  { t: "Evening peak", d: "Cooling demand climbs. Two transformers run above their rating; one approaches the level at which its protection would trip." },
  { t: "Forecast", d: "A day-ahead forecast flagged this evening as stressed, so a limited event is planned only where it is needed." },
  { t: "Safety gates", d: "Only consenting homes with enough charge, backup hours and fresh telemetry qualify. Excluded homes are marked; nobody with a medical load is ever called." },
  { t: "Coordinate", d: "A few qualified homes briefly stop drawing from mains and run their fans and lights on their own battery, as modelled; how a home would switch safely is unverified. Nothing is exported." },
  { t: "Measure", d: "The peak eases only slightly, about as much as the simulator measures, which matters only for a transformer sitting right at its trip margin, as this one is. The recharge rebound adds load afterwards. Both are measured against an identical feeder without coordination." },
] as const;

const W = 640, H = 372, BUS = 44, XF = 84, METER = 116, SPINE0 = 136, ROW = 37;
const cx = (k: number) => 92 + k * 152;
const SCALE = 1.3, MW = 112;

function loadAt(k: number, step: number) {
  const d = DT[k];
  return step === 0 ? d.aft : step >= 4 ? d.coord : d.eve;
}
function status(v: number) { return v >= TRIP ? "trip" : v > 1 ? "over" : "ok"; }
const STATUS_WORD = { ok: "within rating", over: "over rating", trip: "near trip level" } as const;
const STATUS_COLOR = { ok: "var(--base-ink)", over: "var(--amber-ink)", trip: "var(--red-ink)" } as const;

function House({ x, y, kind, step, side, i }: { x: number; y: number; kind: Kind; step: number; side: -1 | 1; i: number }) {
  const gated = step >= 3, running = step >= 4 && kind === "s";
  const hasBatt = kind !== "n";
  const bx = x + side * 19;
  const battStroke = !hasBatt ? "none" : gated && (kind === "e" || kind === "s") ? "var(--blue-ink)" : gated && kind === "x" ? "var(--amber-ink)" : "var(--on-ink-3)";
  const dropFrom = x - side * 11, dropTo = x - side * 33;
  return (
    <g>
      {/* service drop to the LT spine: goes quiet (dashed, faint) while the home runs on battery */}
      <motion.line x1={dropFrom} x2={dropTo} y1={y + 2} y2={y + 2} strokeLinecap="round"
        animate={{ stroke: running ? "rgba(108,149,255,0.35)" : "rgba(176,208,214,0.45)", strokeWidth: step === 0 ? 1 : running ? 1 : 1.8 }}
        strokeDasharray={running ? "2 3" : "0"} transition={{ duration: 0.6, ease: EASE }} />
      <motion.path d={`M${x - 10},${y + 8} V${y - 2} L${x},${y - 10} L${x + 10},${y - 2} V${y + 8} Z`} strokeWidth={1.4} strokeLinejoin="round"
        animate={{ fill: running ? "rgba(108,149,255,0.30)" : step >= 1 && kind !== "n" ? "rgba(233,239,237,0.06)" : "rgba(233,239,237,0.02)",
                   stroke: running ? "var(--blue-ink)" : "var(--on-ink-3)" }}
        transition={{ duration: 0.6, ease: EASE, delay: running ? (i % 4) * 0.08 : 0 }} />
      {hasBatt && (
        <g>
          <motion.rect x={bx - 3.5} y={y - 4} width={7} height={11} rx={1} strokeWidth={1.3}
            animate={{ stroke: battStroke, fill: running ? "var(--blue-ink)" : "rgba(0,0,0,0)" }} transition={{ duration: 0.5, ease: EASE }} />
          <rect x={bx - 1.6} y={y - 6} width={3.2} height={2} fill={battStroke === "none" ? "var(--on-ink-3)" : battStroke} />
          {gated && kind === "x" && <path d={`M${bx - 3},${y + 12} l3,-3 l3,3 l-3,3 z`} fill="var(--amber-ink)" />}
          {running && <line x1={bx - side * 3.5} x2={x + side * 10} y1={y + 3} y2={y + 3} stroke="var(--blue-ink)" strokeWidth={1.6} />}
        </g>
      )}
    </g>
  );
}

function Transformer({ k, step }: { k: number; step: number }) {
  const x = cx(k), v = loadAt(k, step), st = status(v), dt = DT[k];
  const fx = (u: number) => x - MW / 2 + (Math.min(u, SCALE) / SCALE) * MW;
  return (
    <g>
      <line x1={x} x2={x} y1={BUS} y2={XF - 10} stroke="var(--on-ink-2)" strokeWidth={1.6} />
      <motion.g animate={{ stroke: st === "trip" && step >= 1 ? "var(--red-ink)" : "var(--on-ink)" }} transition={{ duration: 0.5 }} fill="none" strokeWidth={1.6}>
        <circle cx={x - 6} cy={XF} r={9} />
        <circle cx={x + 6} cy={XF} r={9} />
      </motion.g>
      <text x={x + 22} y={XF + 4} className="svg-label strong">{dt.name}</text>
      {/* loading meter: graphite within rating, amber above rating, red near the trip level */}
      <rect x={x - MW / 2} y={METER} width={MW} height={7} rx={1} fill="rgba(255,255,255,0.06)" />
      <motion.rect x={x - MW / 2} y={METER} height={7} rx={1}
        initial={false} animate={{ width: fx(v) - (x - MW / 2), fill: STATUS_COLOR[st] }} transition={{ duration: 0.9, ease: EASE }} />
      <line x1={fx(1)} x2={fx(1)} y1={METER - 3} y2={METER + 10} stroke="var(--on-ink-2)" strokeWidth={1} />
      <line x1={fx(TRIP)} x2={fx(TRIP)} y1={METER - 3} y2={METER + 10} stroke="var(--red-ink)" strokeWidth={1} strokeDasharray="2 2" />
      {step >= 2 && step <= 3 && (
        <motion.path d={`M${fx(dt.eve + 0.015) - 4},${METER - 9} h8 l-4,5 z`} fill="var(--amber-ink)"
          initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4 }} />
      )}
      <motion.text key={st} x={x - MW / 2} y={METER + 22} className="svg-label" style={{ fill: STATUS_COLOR[st] }}
        initial={{ opacity: 0 }} animate={{ opacity: 1 }}>{STATUS_WORD[st]}</motion.text>
      {/* LT spine down the street */}
      <line x1={x} x2={x} y1={XF + 9} y2={METER - 4} stroke="var(--on-ink-3)" strokeWidth={1.2} />
      <line x1={x} x2={x} y1={METER + 28} y2={SPINE0 + 5.5 * ROW + 8} stroke="rgba(176,208,214,0.45)" strokeWidth={1.8} />
      {dt.homes.split("").map((kind, i) => {
        const side = (i % 2 === 0 ? -1 : 1) as -1 | 1;
        return <House key={i} i={i} kind={kind as Kind} step={step} side={side} x={x + side * 33} y={SPINE0 + 16 + Math.floor(i / 2) * ROW} />;
      })}
    </g>
  );
}

/** Small illustrative evening curve: baseline vs coordinated, with the event window and the recharge rebound. */
function Curve({ step }: { step: number }) {
  const w = 640, h = 150, l = 40, r = 10, t = 14, b = 24;
  const xs = (hour: number) => l + ((hour - 14) / 10) * (w - l - r);
  const ys = (u: number) => t + (1 - (u - 0.55) / 0.72) * (h - t - b);
  const base = (hr: number) => 0.62 + 0.54 * Math.exp(-((hr - 20.1) ** 2) / 4.2) - (hr > 22.5 ? (hr - 22.5) * 0.06 : 0);
  const coord = (hr: number) => {
    const inEvent = hr >= 18.75 && hr <= 20.75 ? 0.022 * Math.sin(((hr - 18.75) / 2) * Math.PI) ** 0.5 : 0;
    const rebound = hr > 20.75 && hr < 22.25 ? 0.02 * Math.sin(((hr - 20.75) / 1.5) * Math.PI) : 0;
    return base(hr) - inEvent + rebound;
  };
  const path = (f: (h: number) => number) => Array.from({ length: 81 }, (_, i) => 14 + i * 0.125).map((hr, i) => `${i ? "L" : "M"}${xs(hr).toFixed(1)},${ys(f(hr)).toFixed(1)}`).join("");
  const band = (() => {
    const pts = Array.from({ length: 81 }, (_, i) => 14 + i * 0.125);
    return pts.map((hr, i) => `${i ? "L" : "M"}${xs(hr).toFixed(1)},${ys(base(hr) + 0.05).toFixed(1)}`).join("") +
      pts.reverse().map((hr) => `L${xs(hr).toFixed(1)},${ys(base(hr) - 0.035).toFixed(1)}`).join("") + "Z";
  })();
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="story-curve" aria-hidden="true">
      {[16, 18, 20, 22].map((hr) => (
        <g key={hr}>
          <line x1={xs(hr)} x2={xs(hr)} y1={t} y2={h - b} stroke="var(--ink-line)" />
          <text x={xs(hr)} y={h - 7} textAnchor="middle" className="svg-tick">{hr}:00</text>
        </g>
      ))}
      <line x1={l} x2={w - r} y1={ys(1)} y2={ys(1)} stroke="var(--on-ink-3)" strokeDasharray="5 4" />
      <text x={l - 6} y={ys(1) + 3} textAnchor="end" className="svg-tick">rating</text>
      <line x1={l} x2={w - r} y1={ys(TRIP)} y2={ys(TRIP)} stroke="var(--red-ink)" strokeDasharray="2 3" opacity={0.8} />
      <text x={l - 6} y={ys(TRIP) + 3} textAnchor="end" className="svg-tick" style={{ fill: "var(--red-ink)" }}>trip</text>
      {step >= 2 && <motion.path d={band} fill="var(--amber-ink)" initial={{ opacity: 0 }} animate={{ opacity: 0.13 }} transition={{ duration: 0.6 }} />}
      {step >= 4 && (
        <motion.rect x={xs(18.75)} width={xs(20.75) - xs(18.75)} y={t} height={h - t - b} fill="var(--blue-wash)"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.5 }} />
      )}
      {step >= 4 && <text x={xs(19.75)} y={t + 11} textAnchor="middle" className="svg-tick" style={{ fill: "var(--blue-ink)" }}>event slot</text>}
      {step >= 5 && <text x={xs(21.6)} y={ys(coord(21.5)) - 9} textAnchor="middle" className="svg-tick" style={{ fill: "var(--amber-ink)" }}>rebound</text>}
      <motion.path d={path(base)} fill="none" stroke="var(--base-ink)" strokeWidth={2}
        initial={{ pathLength: 0 }} animate={{ pathLength: step >= 1 ? 1 : 0.42 }} transition={{ duration: 1.1, ease: EASE }} />
      {step >= 4 && (
        <motion.path d={path(coord)} fill="none" stroke="var(--blue-ink)" strokeWidth={2.4}
          initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.2, ease: EASE }} />
      )}
    </svg>
  );
}

export function NetworkStory() {
  const reduce = useReducedMotion();
  const ref = useRef<HTMLDivElement>(null);
  const seen = useInView(ref, { once: true, amount: 0.35 });
  const [step, setStep] = useState(reduce ? 5 : 0);
  const [auto, setAuto] = useState(!reduce);

  useEffect(() => { if (reduce) { setStep(5); setAuto(false); } }, [reduce]);
  useEffect(() => {
    if (!auto || !seen) return;
    if (step >= STEPS.length - 1) { setAuto(false); return; }
    const id = window.setTimeout(() => setStep((s) => s + 1), step === 0 ? 1100 : 2100);
    return () => window.clearTimeout(id);
  }, [auto, seen, step]);

  const replay = () => { setStep(0); setAuto(true); };
  const go = (i: number) => { setAuto(false); setStep(i); };
  const coordinated = step >= 4;

  return (
    <div className="story" ref={ref}>
      <figure className="story-figure" aria-labelledby="story-cap">
        <div className="story-head">
          <span className="tag illus">Illustrative sequence</span>
          <div className="seg" role="group" aria-label="Compare the evening">
            <button type="button" aria-pressed={!coordinated && step > 0} onClick={() => go(2)}>No coordination</button>
            <button type="button" aria-pressed={coordinated} onClick={() => go(5)}>With UrjaSetu</button>
          </div>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} className="story-svg" role="img"
             aria-label="Schematic of an 11 kV feeder with four distribution transformers, each feeding twelve homes. In the evening two transformers run over their rating and one nears its trip level. Selected homes with qualifying batteries briefly run their lights and fans from their own battery, and the most stressed transformer eases slightly, just below its trip level.">
          <text x={10} y={18} className="svg-label">11 kV feeder</text>
          <text x={W - 10} y={18} textAnchor="end" className="svg-label dim">from 33/11 kV substation →</text>
          <line x1={10} x2={W - 10} y1={BUS} y2={BUS} stroke="var(--on-ink)" strokeWidth={3} strokeLinecap="round" />
          {DT.map((_, k) => <Transformer key={k} k={k} step={step} />)}
        </svg>
        <Curve step={step} />
        <figcaption className="story-legend xsmall">
          <span><i className="lg-batt" />inverter battery</span>
          <span><i className="lg-batt ok" />qualifies</span>
          <span><i className="lg-x" />excluded by a safety rule</span>
          <span><i className="lg-run" />running on its own battery</span>
          <span><i className="lg-line base" />no coordination</span>
          <span><i className="lg-line blue" />with UrjaSetu</span>
        </figcaption>
      </figure>
      <div className="story-steps">
        <ol className="story-ticks" aria-label="Sequence steps">
          {STEPS.map((s, i) => (
            <li key={s.t}>
              <button type="button" onClick={() => go(i)} aria-current={i === step ? "step" : undefined} className={i <= step ? "done" : ""}>
                <span className="num">{String(i + 1).padStart(2, "0")}</span><span className="lbl">{s.t}</span>
              </button>
            </li>
          ))}
        </ol>
        <div className="story-caption" id="story-cap" aria-live={auto ? "off" : "polite"}>
          <motion.p key={step} initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, ease: EASE }}>
            <strong>{STEPS[step].t}.</strong> {STEPS[step].d}
          </motion.p>
          {!auto && <button type="button" className="btn quiet sm" onClick={replay}>Replay sequence</button>}
        </div>
      </div>
    </div>
  );
}
