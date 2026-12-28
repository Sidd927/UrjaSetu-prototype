// The neighbourhood, drawn. Flat-roofed houses with a water tank hang off the low-voltage lines of one transformer.
// Each house has two windows: the large one is the circuit wired to its inverter. Only that window turns amber in an event,
// because only that circuit moves to the battery. Everything else in the house stays on the grid.
import { useEffect, useMemo, useRef, useState } from "react";
import { useReducedMotion } from "motion/react";
import type { MapHome, Showcase, TransformerRow } from "./api";
import { TimeChart, useWidth } from "./charts";
import { clock, kw, num, plural } from "./format";

export type HomeState = "outside" | "grid" | "battery" | "refill" | "chosen" | "declined";
export const STATE_TEXT: Record<HomeState, string> = {
  outside: "Not in the programme, or no inverter", grid: "In the programme, on the grid", battery: "Inverter circuit on its own battery",
  refill: "Battery refilling", chosen: "Asked for this event", declined: "Said no",
};

export function House({ x, y, state, scale = 1 }: { x: number; y: number; state: HomeState; scale?: number }) {
  return (
    <g className={`house ${state}`} transform={`translate(${x} ${y}) scale(${scale})`}>
      <rect className="tank" x={21} y={-5} width={7} height={5} rx={1} />
      <path className="wall" d="M1 0H33V26H1Z" />
      <rect className="w1" x={5} y={6} width={14} height={11} />
      <rect className="w2" x={23} y={6} width={6} height={7} />
      {state === "refill" && <path className="mark" d="M12 15V8M8.5 11.2L12 7.6L15.5 11.2" />}
      {state === "declined" && <path className="mark" d="M8 8L16 15M16 8L8 15" />}
    </g>
  );
}

/** One transformer and its homes. */
export function Street({ homes, label }: { homes: { id: string; state: HomeState }[]; label: string }) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const wide = w >= 900, left = w < 560 ? 8 : 104, step = w < 560 ? 40 : wide ? 62 : 44, k = w < 560 ? 0.92 : wide ? 1.42 : 1;
  const per = Math.max(5, Math.floor((w - left - 6) / step)), rows = Math.ceil(homes.length / per);
  const gap = wide ? 82 : 62, top = 34, h = top + rows * gap - (wide ? 16 : 6);
  const wire = (r: number) => top + r * gap - 14 * Math.max(1, k * 0.9);
  const counts = homes.reduce<Partial<Record<HomeState, number>>>((a, x) => ({ ...a, [x.state]: (a[x.state] ?? 0) + 1 }), {});
  const text = `${label} ${(Object.keys(counts) as HomeState[]).map((s) => `${counts[s]}: ${STATE_TEXT[s].toLowerCase()}`).join("; ")}.`;
  return (
    <div ref={ref} className="v-street">
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={text}>
        {left > 20 && (
          <g className="dt">
            <path d={`M34 ${h - 4}V8M74 ${h - 4}V8M26 14H82M28 48H80`} />
            <rect x={38} y={24} width={32} height={24} rx={2} /><path d="M44 24V18M54 24V18M64 24V18M44 30V42M54 30V42M64 30V42" />
            <path d={`M82 14H${left - 6}V${wire(rows - 1)}`} />
          </g>
        )}
        {Array.from({ length: rows }, (_, r) => <path key={r} className="wire" d={`M${left - (left > 20 ? 6 : 0)} ${wire(r)}H${left + Math.min(per, homes.length - r * per) * step - (wide ? 20 : 12)}`} />)}
        {homes.map((q, i) => {
          const c = i % per, r = Math.floor(i / per), x = left + c * step;
          return <g key={q.id}><path className="drop" d={`M${x + 8 * k} ${wire(r)}V${top + r * gap}`} /><House x={x} y={top + r * gap} state={q.state} scale={k} /></g>;
        })}
      </svg>
    </div>
  );
}

export function StreetLegend({ states }: { states: HomeState[] }) {
  return (
    <ul className="v-legend street">
      {states.map((s) => <li key={s}><svg width={26} height={26} viewBox="-1 -7 36 35" aria-hidden="true"><House x={0} y={0} state={s} /></svg>{STATE_TEXT[s]}</li>)}
    </ul>
  );
}

export function mapState(h: MapHome, replies?: Record<string, string>): HomeState {
  if (h.kind === "no_inverter" || h.kind === "not_enrolled") return "outside";
  const r = replies?.[h.id];
  if (r === "declined" || r === "no_answer") return "declined";
  return h.plan === "selected" ? "chosen" : "grid";
}

/** Many transformers: one row each, with its forecast loading and how many of its homes could help. */
export function TransformerTable({ rows }: { rows: TransformerRow[] }) {
  const [all, setAll] = useState(false);
  const list = useMemo(() => [...rows].sort((a, b) => b.loading - a.loading), [rows]);
  const shown = all ? list : list.slice(0, 10);
  return (
    <>
      <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Transformers, busiest first">
        <table className="v-table">
          <caption className="sr-only">Transformers with the highest forecast loading this evening</caption>
          <thead><tr><th scope="col">Transformer</th><th scope="col">Forecast peak against its rating</th><th scope="col" className="n">Peak time</th><th scope="col" className="n">In the programme</th><th scope="col" className="n">Able to help</th><th scope="col" className="n">Can shift</th></tr></thead>
          <tbody>
            {shown.map((t) => (
              <tr key={t.transformer}>
                <th scope="row">{t.transformer}, {num(t.kva, 0)} kVA</th>
                <td><span className={`v-meter${t.loading >= 1 ? " over" : ""}`}><i style={{ width: `${Math.min(100, (t.loading / 1.3) * 100)}%` }} /><b style={{ left: `${100 / 1.3}%` }} /></span>
                  <span className="v-meter-t">{num(t.loading * 100, 1)}%{rows.length === 1 ? ", three phases together" : ""}{t.loading >= 1 ? ", over its rating" : t.loading_high >= 1 ? ", over it if demand runs high" : ""}</span></td>
                <td className="n">{t.forecast_peak_time}</td><td className="n">{t.enrolled} of {t.homes}</td><td className="n">{t.eligible}</td><td className="n">{kw(t.feasible_kw)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > 10 && <button type="button" className="v-link" onClick={() => setAll((a) => !a)}>{all ? "Show the 10 busiest" : `Show all ${rows.length} transformers`}</button>}
    </>
  );
}

/** The front page's evening: scrub or play 16:00 to midnight. Plays once by itself, unless the visitor prefers less motion. */
export function Evening({ data }: { data: Showcase }) {
  const reduce = useReducedMotion();
  const last = 95, first = data.first_block;
  const rest = Math.min(data.window_blocks[1] - 2, last);
  const [t, setT] = useState(rest);
  const [play, setPlay] = useState(false);
  const started = useRef(false), box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (reduce || started.current || !box.current || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([e]) => {
      if (!e?.isIntersecting || started.current) return;
      started.current = true; setT(data.window_blocks[0] - 5); setPlay(true); io.disconnect();
    }, { threshold: 0.35 });
    io.observe(box.current);
    return () => io.disconnect();
  }, [reduce, data]);
  useEffect(() => {
    if (!play) return;
    const id = setInterval(() => setT((v) => { if (v >= last) { setPlay(false); return v; } return v + 1; }), 620);
    return () => clearInterval(id);
  }, [play]);

  const homes = data.homes.map((h) => {
    const inside = (r: [number, number] | null) => !!r && t >= r[0] && t < r[1];
    const state: HomeState = h.kind === "no_inverter" || h.kind === "not_enrolled" ? "outside" : inside(h.on_battery) ? "battery" : inside(h.recharging) ? "refill" : "grid";
    return { id: h.id, state };
  });
  const on = homes.filter((h) => h.state === "battery").length, fill = homes.filter((h) => h.state === "refill").length;
  const a = data.without[t] ?? 0, b = data.with[t] ?? 0, s = data.supply[t] ?? 0;
  const line = on ? `${plural(on, "home")} ${on === 1 ? "is" : "are"} running the inverter circuit from the battery. The street draws ${kw(a - b)} less from the grid.`
    : fill && b > a + 0.05 ? `${plural(fill, "battery is", "batteries are")} refilling. The street draws ${kw(b - a)} more than it would have.`
    : a > s ? `Demand is ${kw(a - s)} above the power this neighbourhood was given.` : "The grid carries the whole street.";

  return (
    <div className="v-evening" ref={box}>
      <div className="v-evening-top">
        <p className="v-clock"><span>{clock(t)}</span></p>
        <p className="v-line" aria-live={play ? "off" : "polite"}>{line}</p>
        <p className="v-stamp">Simulated evening, synthetic homes</p>
      </div>
      <Street homes={homes} label={`${clock(t)}. Homes on one transformer.`} />
      <StreetLegend states={["battery", "refill", "grid", "outside"]} />
      <div className="v-scrub">
        <button type="button" className="v-btn lamp" onClick={() => { if (t >= last) setT(first); setPlay((p) => !p); }}>{play ? "Pause" : t >= last ? "Play again" : "Play the evening"}</button>
        <label><span className="sr-only">Time of the evening</span>
          <input type="range" min={first} max={last} value={t} aria-valuetext={`${clock(t)}. ${line}`} onChange={(e) => { setPlay(false); started.current = true; setT(Number(e.target.value)); }} /></label>
      </div>
      <TimeChart title="What the street draws, and what it was given" from={first} to={96} min={20} height={230} cursor={t}
        note={`Each point is a 15-minute average. The scale starts at 20 kW. Shortage without the event: ${num(data.metrics.gap_kwh_without)} kWh. With it: ${num(data.metrics.gap_kwh_with)} kWh.`}
        window={data.window_blocks} windowLabel="Event" shade={{ above: "with", of: "supply", label: "Still short, with the event" }}
        series={[
          { key: "without", label: "Demand without the event", values: data.without, tone: "without", dash: true },
          { key: "with", label: "Demand with the event", values: data.with, tone: "with" },
          { key: "supply", label: "Power available", values: data.supply, tone: "supply" },
        ]} />
    </div>
  );
}
