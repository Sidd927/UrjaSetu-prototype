// Charts drawn as plain SVG at real pixel size, so labels stay readable on a phone. Every chart has a hover and keyboard readout and
// a table with the same numbers. Colour follows the thing: amber is always household batteries, green load with the event, blue supply.
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { clock, num } from "./format";

export type Series = { key: string; label: string; values: (number | null)[]; tone: "with" | "without" | "supply" | "battery" | "solar" | "refill"; dash?: boolean; area?: boolean; step?: boolean };
type Band = { low: number[]; high: number[]; label: string; tone?: "solar" };
type Props = {
  title: string; note?: ReactNode; series: Series[]; from?: number; to?: number; unit?: string; band?: Band; min?: number; max?: number;
  window?: [number, number]; windowLabel?: string; limit?: { value: number; label: string }; height?: number; digits?: number; cursor?: number | null;
  shade?: { above: string; of: string; label: string }; bare?: boolean;
};

const pad = { l: 46, r: 14, t: 14, b: 30 };

export function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(720);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const set = () => setW(Math.max(260, Math.round(el.clientWidth)));
    set();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(set);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

export function ticks(lo: number, hi: number, n = 4): number[] {
  const raw = (hi - lo) / n, mag = 10 ** Math.floor(Math.log10(Math.max(raw, 1e-9)));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-6; v += step) out.push(Number(v.toFixed(6)));
  return out;
}
const tickText = (v: number) => (Number.isInteger(v) ? v.toLocaleString("en-IN") : String(Number(v.toFixed(2))));

export function TimeChart({ title, note, series, from = 64, to = 96, unit = "kW", band, min, max, window: win, windowLabel, limit, height = 260, digits = 1, cursor, shade, bare }: Props) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const id = useId();
  const at = hover ?? cursor ?? null;

  const { x, y, yt, lo } = useMemo(() => {
    const all = series.flatMap((s) => s.values.slice(from, to)).filter((v): v is number => v !== null);
    if (band) all.push(...band.low.slice(from, to), ...band.high.slice(from, to));
    if (limit) all.push(limit.value);
    const top = max ?? Math.max(...all, 0.1), bottom = min ?? Math.min(0, ...all);
    const room = (top - bottom) * (windowLabel ? 0.16 : 0.06); // the window label sits above the lines
    const t = ticks(bottom, top + room);
    const hi = Math.max(top + room, t[t.length - 1]!);
    return {
      lo: bottom, yt: t,
      x: (b: number) => pad.l + ((b - from) / (to - from)) * (w - pad.l - pad.r),
      y: (v: number) => pad.t + (1 - (v - bottom) / (hi - bottom)) * (height - pad.t - pad.b),
    };
  }, [series, band, limit, from, to, w, height, min, max, windowLabel]);

  const line = (v: (number | null)[], step?: boolean) => {
    let d = "", pen = false;
    for (let b = from; b < to; b++) {
      const val = v[b];
      if (val === null || val === undefined) { pen = false; continue; }
      d += `${pen ? "L" : "M"}${x(b).toFixed(1)} ${y(val).toFixed(1)}`;
      if (step || b === to - 1) d += `L${x(b + 1).toFixed(1)} ${y(val).toFixed(1)}`;
      pen = true;
    }
    return d;
  };
  const between = (a: (number | null)[], c: (number | null)[], onlyAbove = false) => {
    // One closed shape per quarter hour where the first series sits above the second.
    let d = "";
    for (let b = from; b < to; b++) {
      const hi = a[b], low = c[b];
      if (hi === null || low === null || hi === undefined || low === undefined || (onlyAbove && hi <= low)) continue;
      const hn = Math.max(onlyAbove ? (c[b + 1] ?? low) : -Infinity, a[b + 1] ?? hi), ln = c[b + 1] ?? low;
      d += `M${x(b)} ${y(hi)}L${x(b + 1)} ${y(b + 1 < to ? hn : hi)}L${x(b + 1)} ${y(b + 1 < to ? ln : low)}L${x(b)} ${y(low)}Z`;
    }
    return d;
  };
  const areaOf = (s: Series) => `${line(s.values, s.step)}L${x(to)} ${y(Math.max(0, lo))}L${x(from)} ${y(Math.max(0, lo))}Z`;

  const move = (e: PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const b = Math.floor(from + ((e.clientX - r.left - pad.l) / (w - pad.l - pad.r)) * (to - from));
    setHover(b >= from && b < to ? b : null);
  };
  const keys = (e: KeyboardEvent) => {
    const now = at ?? Math.round((from + to) / 2);
    const next = { ArrowLeft: now - 1, ArrowRight: now + 1, Home: from, End: to - 1 }[e.key];
    if (next === undefined) { if (e.key === "Escape") setHover(null); return; }
    e.preventDefault(); setHover(Math.min(to - 1, Math.max(from, next)));
  };
  const span = to - from, every = w < 480 ? (span > 60 ? 24 : span > 40 ? 12 : 8) : span > 40 ? 12 : 4;
  const above = shade && series.find((s) => s.key === shade.above), of = shade && series.find((s) => s.key === shade.of);
  const read = at === null ? null : series.map((s) => ({ ...s, v: s.values[at] }));
  const summary = `${title}. ${series.map((s) => { const v = s.values.slice(from, to).filter((q): q is number => q !== null); return `${s.label}: ${num(Math.min(...v), digits)} to ${num(Math.max(...v), digits)} ${unit}`; }).join("; ")}.`;

  return (
    <figure className={`v-chart${bare ? " bare" : ""}`} aria-labelledby={id}>
      <figcaption>
        <div><h3 id={id}>{title}</h3>{note && <p>{note}</p>}</div>
        {!bare && <button type="button" className="v-link" aria-pressed={table} onClick={() => setTable((t) => !t)}>{table ? "Show chart" : "Show table"}</button>}
      </figcaption>
      <ul className="v-legend">
        {series.map((s) => <li key={s.key}><i className={`k ${s.tone}${s.dash ? " dash" : ""}${s.area ? " area" : ""}`} />{s.label}</li>)}
        {band && <li><i className={`k band ${band.tone ?? ""}`} />{band.label}</li>}
        {shade && <li><i className="k short" />{shade.label}</li>}
        {limit && <li><i className="k limit" />{limit.label}</li>}
      </ul>
      {table ? (
        <div className="v-tablewrap short" tabIndex={0} role="group" aria-label={`${title}, table`}>
          <table className="v-table">
            <thead><tr><th scope="col">Time</th>{series.map((s) => <th scope="col" key={s.key} className="n">{s.label}, {unit}</th>)}{band && <th scope="col" className="n">{band.label}, {unit}</th>}</tr></thead>
            <tbody>{Array.from({ length: to - from }, (_, i) => from + i).map((b) => (
              <tr key={b}><th scope="row">{clock(b)}</th>{series.map((s) => <td key={s.key} className="n">{num(s.values[b], digits)}</td>)}{band && <td className="n">{num(band.low[b], digits)} to {num(band.high[b], digits)}</td>}</tr>
            ))}</tbody>
          </table>
        </div>
      ) : (
        <div ref={ref} className="v-plot">
          <svg width={w} height={height} viewBox={`0 0 ${w} ${height}`} role="img" aria-label={`${summary} Use the arrow keys to read values.`} tabIndex={0}
            onPointerMove={move} onPointerLeave={() => setHover(null)} onKeyDown={keys} onBlur={() => setHover(null)}>
            {win && <g className="win"><rect x={x(win[0])} width={Math.max(0, x(win[1]) - x(win[0]))} y={pad.t} height={height - pad.t - pad.b} />
              {windowLabel && x(win[1]) - x(win[0]) > 60 && <text x={x(win[0]) + 6} y={pad.t + 13}>{windowLabel}</text>}</g>}
            {yt.map((v) => <g key={v} className="grid"><line x1={pad.l} x2={w - pad.r} y1={y(v)} y2={y(v)} /><text x={pad.l - 8} y={y(v) + 4} textAnchor="end">{tickText(v)}</text></g>)}
            <text className="unit" x={4} y={pad.t - 3}>{unit}</text>
            {Array.from({ length: Math.floor((to - from) / every) + 1 }, (_, i) => from + i * every).map((b) => <text key={b} className="xt" x={x(b)} y={height - 9} textAnchor={b === from ? "start" : b >= to ? "end" : "middle"}>{b === 96 ? "24:00" : clock(b)}</text>)}
            {band && <path className={`band ${band.tone ?? ""}`} d={between(band.high, band.low)} />}
            {above && of && <path className="shortfall" d={between(above.values, of.values, true)} />}
            {limit && <line className="limit" x1={pad.l} x2={w - pad.r} y1={y(limit.value)} y2={y(limit.value)} />}
            {series.filter((s) => s.area).map((s) => <path key={`${s.key}-a`} className={`area ${s.tone}`} d={areaOf(s)} />)}
            {series.map((s) => <path key={s.key} className={`ln ${s.tone}${s.dash ? " dash" : ""}`} d={line(s.values, s.step)} />)}
            {at !== null && <g className="cur"><line x1={x(at)} x2={x(at)} y1={pad.t} y2={height - pad.b} />
              {read?.map((s) => s.v !== null && s.v !== undefined && <circle key={s.key} className={s.tone} r={4.5} cx={x(at)} cy={y(s.v)} />)}</g>}
          </svg>
          {hover !== null && read && (
            <div className="v-tip" style={x(hover) > w / 2 ? { right: w - x(hover) + 12 } : { left: x(hover) + 12 }}>
              <b>{clock(hover)}</b>
              {read.map((s) => <span key={s.key}><i className={`k ${s.tone}${s.dash ? " dash" : ""}`} /><strong>{num(s.v, digits)} {unit}</strong> {s.label}</span>)}
              {band && <span><i className={`k band ${band.tone ?? ""}`} /><strong>{num(band.low[hover], digits)} to {num(band.high[hover], digits)}</strong> {band.label}</span>}
            </div>
          )}
          <span className="sr-only" aria-live="polite">{hover !== null && read ? `${clock(hover)}: ${read.map((s) => `${s.label} ${num(s.v, digits)} ${unit}`).join(", ")}` : ""}</span>
        </div>
      )}
    </figure>
  );
}

/** Horizontal bars for a few named amounts in one unit, value at the tip. */
export function Bars({ title, note, rows, unit, digits = 2 }: { title: string; note?: ReactNode; rows: { label: string; value: number | null; tone?: Series["tone"]; hint?: string }[]; unit: string | ((v: number) => string); digits?: number }) {
  const id = useId();
  const top = Math.max(...rows.map((r) => r.value ?? 0), 1e-9);
  return (
    <figure className="v-chart" aria-labelledby={id}>
      <figcaption><div><h3 id={id}>{title}</h3>{note && <p>{note}</p>}</div></figcaption>
      <dl className="v-bars">
        {rows.map((r) => (
          <div key={r.label} title={r.hint}>
            <dt>{r.label}{r.hint && <small>{r.hint}</small>}</dt>
            <dd><i className={r.tone ?? "without"} style={{ width: `${r.value === null ? 0 : Math.max(0.6, (r.value / top) * 72)}%` }} /><span>{num(r.value, digits)} {r.value === null ? "" : typeof unit === "string" ? unit : unit(r.value)}</span></dd>
          </div>
        ))}
      </dl>
    </figure>
  );
}
