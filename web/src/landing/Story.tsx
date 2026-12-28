// Landing sections 2 and 3: the problem, and the reframe (the real household mechanism).
import { motion, useInView, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { EASE, reveal, stagger } from "../ui/motion";

/* ---------- Section 2: the problem ---------- */
function EveningChart() {
  const w = 560, h = 260, l = 12, r = 12, t = 22, b = 30;
  const xs = (hr: number) => l + (hr / 24) * (w - l - r);
  const ys = (u: number) => t + (1 - u) * (h - t - b);
  const demand = (hr: number) => 0.34 + 0.12 * Math.exp(-((hr - 9) ** 2) / 8) + 0.5 * Math.exp(-((hr - 20.5) ** 2) / 6) + 0.06 * Math.exp(-((hr - 14) ** 2) / 10);
  const solar = (hr: number) => (hr > 6.2 && hr < 18.6 ? 0.78 * Math.sin(((hr - 6.2) / 12.4) * Math.PI) ** 1.3 : 0);
  const pts = Array.from({ length: 97 }, (_, i) => i / 4);
  const line = (f: (h: number) => number) => pts.map((hr, i) => `${i ? "L" : "M"}${xs(hr).toFixed(1)},${ys(f(hr)).toFixed(1)}`).join("");
  const area = (f: (h: number) => number) => `${line(f)}L${xs(24)},${ys(0)}L${xs(0)},${ys(0)}Z`;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="evening-chart" role="img"
         aria-label="Illustrative 24-hour shape: household demand peaks in the evening around 20:00 to 21:00, after solar output has fallen to zero.">
      <rect x={xs(18)} y={t - 8} width={xs(23) - xs(18)} height={h - t - b + 8} fill="var(--red-soft)" opacity={0.6} />
      <text x={xs(20.5)} y={t + 6} textAnchor="middle" className="svg-note" style={{ fill: "var(--red)" }}>evening stress window</text>
      {[0, 6, 12, 18, 24].map((hr) => (
        <g key={hr}>
          <line x1={xs(hr)} x2={xs(hr)} y1={h - b} y2={h - b + 4} stroke="var(--rule-2)" />
          <text x={xs(hr)} y={h - 10} textAnchor="middle" className="svg-tick-paper">{String(hr % 24).padStart(2, "0")}:00</text>
        </g>
      ))}
      <line x1={l} x2={w - r} y1={ys(0)} y2={ys(0)} stroke="var(--rule-2)" />
      <motion.path d={area(solar)} fill="var(--amber-mark)" initial={{ opacity: 0 }} whileInView={{ opacity: 0.22 }} viewport={{ once: true }} transition={{ duration: 0.8 }} />
      <motion.path d={line(solar)} fill="none" stroke="var(--amber-mark)" strokeWidth={2} strokeDasharray="5 4"
        initial={{ pathLength: 0 }} whileInView={{ pathLength: 1 }} viewport={{ once: true }} transition={{ duration: 1.2, ease: EASE }} />
      <motion.path d={line(demand)} fill="none" stroke="var(--text)" strokeWidth={2.4}
        initial={{ pathLength: 0 }} whileInView={{ pathLength: 1 }} viewport={{ once: true }} transition={{ duration: 1.4, ease: EASE, delay: 0.2 }} />
      <text x={xs(12)} y={ys(solar(12)) - 10} textAnchor="middle" className="svg-note" style={{ fill: "var(--amber)" }}>solar output</text>
      <text x={xs(19.6)} y={ys(demand(20.5)) - 12} textAnchor="end" className="svg-note strong">household demand</text>
    </svg>
  );
}

const CATCH = [
  { k: "It cannot export", d: "A standard home inverter has no path to push power back to the grid. Any benefit has to come from drawing less, never from exporting." },
  { k: "It has no dispatch interface", d: "It discharges only when it stops seeing mains at its input. There is no command to send it; a verified manufacturer interface does not exist." },
  { k: "The backup belongs to the household", d: "Families bought it for outages. Any use must leave enough charge for essential fans and lights if supply fails afterwards." },
  { k: "The battery is uncertain", d: "Age, health and charge are usually estimated, not measured. Decisions have to rest on a conservative lower bound." },
];

export function Problem() {
  return (
    <section className="l-section paper" id="problem" aria-labelledby="problem-h">
      <div className="l-wrap problem-grid">
        <motion.div {...reveal} className="problem-copy">
          <span className="eyebrow">The problem</span>
          <h2 id="problem-h" className="l-h2">The grid is weakest in the evening, and the flexibility that already exists sits unused.</h2>
          <p className="lede">
            In a heat wave, cooling demand peaks after sunset, just as solar output falls away. On a stressed peri-urban feeder,
            transformers run hot, supply is sometimes shed and protection can trip. Meanwhile many homes already own an inverter
            battery, charged and waiting for the next outage.
          </p>
          <p className="muted">Whether those batteries can help the neighbourhood <em>without</em> hurting the families who own them is a
            hypothesis, not a fact. UrjaSetu is built to test it.</p>
        </motion.div>
        <motion.figure {...stagger(1)} className="problem-figure">
          <EveningChart />
          <figcaption className="xsmall muted"><span className="tag illus">Illustrative shape</span> Not measured data; the simulated feeder's own profiles are in the simulator.</figcaption>
        </motion.figure>
      </div>
      <div className="l-wrap">
        <h3 className="catch-h">Why it is not simple</h3>
        <ol className="catch">
          {CATCH.map((c, i) => (
            <motion.li key={c.k} {...stagger(i)}>
              <span className="catch-n num">{String(i + 1).padStart(2, "0")}</span>
              <h4>{c.k}</h4>
              <p>{c.d}</p>
            </motion.li>
          ))}
        </ol>
      </div>
    </section>
  );
}

/* ---------- Section 3: the reframe ---------- */
function Circuit({ paused }: { paused: boolean }) {
  const blue = "var(--blue-ink)", live = "var(--on-ink)", dim = "rgba(176,208,214,0.25)";
  const t = { duration: 0.7, ease: EASE };
  return (
    <svg viewBox="0 46 620 258" className="circuit" role="img"
         aria-label={paused
           ? "Input paused: the switch on the inverter's input is open. Fans and lights run from the battery, which stays above the reserve kept for outages. The air conditioner and other unbacked loads stay on mains. The home draws less from the transformer; nothing is exported."
           : "Normal: mains supplies the inverter, which charges the battery and passes power through to fans and lights. Unbacked loads such as the air conditioner are on mains directly."}>
      {/* mains entry */}
      <text x={12} y={62} className="svg-label">From the transformer</text>
      <text x={12} y={77} className="svg-label dim">mains, 230 V</text>
      <line x1={12} x2={150} y1={110} y2={110} stroke={live} strokeWidth={2.4} />
      <motion.text x={12} y={100} className="svg-label num" animate={{ fill: paused ? "var(--blue-ink)" : "var(--on-ink-2)" }} transition={t}>
        {paused ? "home draws ≈ 0.1–0.3 kW less" : "home draws its full load"}
      </motion.text>
      <circle cx={150} cy={110} r={3.5} fill={live} />
      {/* unbacked branch: always on mains */}
      <line x1={150} x2={150} y1={110} y2={232} stroke={live} strokeWidth={2} />
      <line x1={150} x2={432} y1={232} y2={232} stroke={live} strokeWidth={2} />
      <rect x={432} y={210} width={176} height={44} rx={4} fill="rgba(255,255,255,0.04)" stroke="var(--ink-line-2)" />
      <text x={444} y={229} className="svg-label strong">Unbacked loads</text>
      <text x={444} y={245} className="svg-label dim">AC, fridge: stay on mains</text>
      {/* backed branch via the input switch (EP-2 smart plug) */}
      <motion.line x1={150} x2={196} y1={110} y2={110} strokeWidth={2.4} animate={{ stroke: paused ? dim : live }} transition={t} />
      <circle cx={198} cy={110} r={3} fill={live} />
      {/* switch blade hinged at (198,110): closed reaches the contact at 238; open is rotated 28° upwards */}
      <motion.line x1={198} y1={110} stroke={live} strokeWidth={2.4} strokeLinecap="round"
        initial={false} animate={{ x2: paused ? 233.3 : 238, y2: paused ? 91.2 : 110 }} transition={t} />
      <circle cx={240} cy={110} r={3} fill={live} />
      <text x={218} y={132} textAnchor="middle" className="svg-label dim">input switch</text>
      <motion.line x1={240} x2={290} y1={110} y2={110} strokeWidth={2.4} animate={{ stroke: paused ? dim : live }} transition={t} />
      {/* inverter */}
      <rect x={290} y={82} width={112} height={56} rx={4} fill="var(--ink-800)" stroke="var(--on-ink-2)" strokeWidth={1.4} />
      <text x={346} y={106} textAnchor="middle" className="svg-label strong">Inverter</text>
      <text x={346} y={122} textAnchor="middle" className="svg-label dim">charger + changeover</text>
      {/* battery */}
      <motion.line x1={346} x2={346} y1={138} y2={172} strokeWidth={2.2} animate={{ stroke: paused ? blue : live }} transition={t} />
      <rect x={316} y={172} width={60} height={34} rx={3} fill="none" stroke="var(--on-ink-2)" strokeWidth={1.4} />
      <rect x={340} y={168} width={12} height={4} fill="var(--on-ink-2)" />
      <motion.rect x={319} y={175} height={28} rx={1} animate={{ width: paused ? 54 * 0.68 : 54 * 0.88, fill: paused ? blue : "var(--green-ink)" }} transition={{ duration: 1.4, ease: EASE }} />
      <line x1={319 + 54 * 0.45} x2={319 + 54 * 0.45} y1={168} y2={210} stroke="var(--amber-ink)" strokeWidth={1.4} strokeDasharray="2 2" />
      <text x={388} y={186} className="svg-label">Battery</text>
      <text x={388} y={202} className="svg-label" style={{ fill: "var(--amber-ink)" }}>dashed: reserve kept for outages</text>
      {/* backed output */}
      <motion.line x1={402} x2={432} y1={110} y2={110} strokeWidth={2.4} animate={{ stroke: paused ? blue : live }} transition={t} />
      <motion.rect x={432} y={88} width={176} height={44} rx={4} strokeWidth={1.2}
        animate={{ fill: paused ? "rgba(108,149,255,0.14)" : "rgba(255,255,255,0.04)", stroke: paused ? blue : "var(--ink-line-2)" }} transition={t} />
      <text x={444} y={107} className="svg-label strong">Backed circuit</text>
      <motion.text x={444} y={123} className="svg-label" animate={{ fill: paused ? "var(--blue-ink)" : "var(--on-ink-2)" }} transition={t}>
        {paused ? "fans + lights, on the battery" : "fans + lights, via mains"}
      </motion.text>
      <text x={12} y={282} className="svg-label dim">As modelled for EP-2: a certified smart plug on the inverter input. Unverified and possibly unsafe; it needs a</text>
      <text x={12} y={296} className="svg-label dim">supervised bench test (S-1) and qualified electrical review first. Not a product feature.</text>
    </svg>
  );
}

const MECHS = [
  { k: "EP-1", t: "Behavioural request", d: "An SMS or IVR asks the household to switch the inverter's input off for the slot. Whether people act on it is uncertain. Not part of the Phase 2 advisory product, whose messages never ask anyone to switch an inverter.", tag: "sim" },
  { k: "EP-2", t: "Smart plug on the input", d: "A certified plug briefly interrupts the inverter's mains input. Unverified and possibly unsafe: needs a supervised bench test first.", tag: "hypo" },
  { k: "EP-3", t: "Plug + battery monitor", d: "As EP-2, with measured battery voltage for a tighter charge estimate.", tag: "hypo" },
  { k: "EP-4", t: "Manufacturer-controlled", d: "A flex-ready inverter that could defer recharge to solar hours. No such interface has been verified.", tag: "hypo" },
];

export function Reframe() {
  const ref = useRef<HTMLDivElement>(null);
  const seen = useInView(ref, { once: true, amount: 0.5 });
  const reduce = useReducedMotion();
  const [paused, setPaused] = useState(false);
  const [touched, setTouched] = useState(false);
  useEffect(() => {
    if (!seen || touched) return;
    if (reduce) { setPaused(true); return; }
    const id = window.setTimeout(() => setPaused(true), 900);
    return () => window.clearTimeout(id);
  }, [seen, touched, reduce]);
  return (
    <section className="l-section ink" id="reframe" aria-labelledby="reframe-h">
      <div className="l-wrap reframe-grid">
        <motion.div {...reveal} className="reframe-copy">
          <span className="eyebrow">The reframe</span>
          <h2 id="reframe-h" className="l-h2 serif">Don't push power back.<br /><em>Briefly stop pulling it.</em></h2>
          <p className="lede">
            A home inverter can't be dispatched like a power plant, and it never exports. The only way it can help the feeder is by
            carrying its own lights-and-fans circuit for a short while, so the home draws a little less from its transformer: roughly
            0.1 to 0.3 kW in the simulation.
          </p>
          <p>
            <strong>How a home would do that is the open question, and no route is a verified product.</strong> The simulation models
            four: the household switching the inverter's input off when asked, a certified smart plug interrupting it, the same plug
            with a battery monitor, and a manufacturer interface that has not been shown to exist. Interrupting an inverter's mains
            input to force changeover is unverified and may be unsafe. It must not be tried outside a supervised bench test with
            certified equipment and qualified electrical review.
          </p>
          <p>
            The lever that needs no switching at all is <em>backup-first</em>: during long cuts, homes shed non-critical load so the
            battery lasts longer for essentials. The real-data pipeline tests it on Pune outages.
          </p>
        </motion.div>
        <motion.div {...stagger(1)} className="reframe-visual" ref={ref}>
          <div className="reframe-controls">
            <span className="tag illus">Circuit diagram · modelled, not verified</span>
            <div className="seg" role="group" aria-label="Inverter input state">
              <button type="button" aria-pressed={!paused} onClick={() => { setTouched(true); setPaused(false); }}>Mains in</button>
              <button type="button" aria-pressed={paused} onClick={() => { setTouched(true); setPaused(true); }}>Input paused (modelled)</button>
            </div>
          </div>
          <Circuit paused={paused} />
        </motion.div>
      </div>
      <div className="l-wrap">
        <h3 className="mech-h">Four ways a home could take part, modelled separately</h3>
        <ul className="mechs">
          {MECHS.map((m, i) => (
            <motion.li key={m.k} {...stagger(i)}>
              <div className="mech-top"><span className="num mech-k">{m.k}</span>
                <span className={`tag ${m.tag}`}>{m.tag === "sim" ? "Simulated" : "Hypothetical"}</span></div>
              <h4>{m.t}</h4>
              <p>{m.d}</p>
            </motion.li>
          ))}
        </ul>
      </div>
    </section>
  );
}
