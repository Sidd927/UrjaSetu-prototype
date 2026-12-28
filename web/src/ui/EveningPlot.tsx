// Evening load on one transformer from a real run bundle: baseline vs UrjaSetu (prospective demand),
// rating and sustained-trip level, event window, and supply-status lanes showing when each run was de-energised.
// Pointer or arrow keys move a readout; values are always available as text, not only on hover.
import { useMemo, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { Bundle } from "../api";
import "../styles/plot.css";
import { clock, n } from "../format";

/* eslint-disable @typescript-eslint/no-explicit-any */
const CAUSE = ["energised", "fault outage", "supply shed", "overload trip"];

export function eveningSeries(b: Bundle, day: number, dt: number, from = 64, to = 96) {
  const ts = b.timeseries, o = day * 96;
  const rows = [];
  for (let blk = from; blk < to; blk++) {
    const t = o + blk;
    rows.push({ blk, base: ts.baseline_prospective_kw[dt][t] as number, urja: ts.urjasetu_prospective_kw[dt][t] as number,
      bc: ts.baseline_cause[dt][t] as number, uc: ts.urjasetu_cause[dt][t] as number, del: ts.delivered_kw[dt][t] as number });
  }
  const rating: number = ts.rating_kw;
  const trip = rating * b.config.grid.sustained_overload_ratio;
  const ev = b.events.find((e: any) => e.day === day && e.status === "EVENT" && e.window);
  return { rows, rating, trip, window: ev?.window as [number, number] | undefined };
}

function lanes(rows: { bc: number; uc: number }[], key: "bc" | "uc") {
  const out: { s: number; e: number; c: number }[] = [];
  rows.forEach((r, i) => {
    const c = r[key];
    const last = out[out.length - 1];
    if (c !== 0 && last && last.c === c && last.e === i) last.e = i + 1;
    else if (c !== 0) out.push({ s: i, e: i + 1, c });
  });
  return out;
}

export function EveningPlot({ bundle, day, dt, tone = "paper", height = 300, width = 720 }: { bundle: Bundle; day: number; dt: number; tone?: "paper" | "ink"; height?: number; width?: number }) {
  const { rows, rating, trip, window } = useMemo(() => eveningSeries(bundle, day, dt), [bundle, day, dt]);
  const peakI = rows.reduce((a, r, i) => (r.base > rows[a].base ? i : a), 0);
  const [cur, setCur] = useState<number | null>(null);
  const i = cur ?? peakI;
  const W = width, L = 50, R = 70, T = 18, laneH = 12, gap = 30;
  const plotH = height - T - gap - laneH * 2 - 14;
  const lo = Math.min(...rows.map((r) => Math.min(r.base, r.urja)), rating * 0.8);
  const top = Math.max(...rows.map((r) => Math.max(r.base, r.urja)), trip) * 1.04;
  const rough = (top - lo * 0.95) / 4;
  const step = [5, 10, 20, 25, 50, 100, 200].find((x) => x >= rough) ?? 500;
  const ymin = Math.floor((lo * 0.95) / step) * step;
  const hi = Math.ceil(top / step) * step;
  const xs = (k: number) => L + (k / (rows.length - 1)) * (W - L - R);
  const bw = (W - L - R) / (rows.length - 1);
  const ys = (v: number) => T + (1 - (v - ymin) / (hi - ymin)) * plotH;
  const path = (key: "base" | "urja") => rows.map((r, k) => `${k ? "L" : "M"}${xs(k).toFixed(1)},${ys(r[key]).toFixed(1)}`).join("");
  const ticks = Array.from({ length: Math.round((hi - ymin) / step) + 1 }, (_, k) => ymin + k * step);
  const laneY = T + plotH + gap;
  const r = rows[i];
  const ink = tone === "ink";
  const C = ink
    ? { base: "var(--base-ink)", urja: "var(--blue-ink)", red: "var(--red-ink)", grid: "var(--ink-line)", txt: "var(--on-ink-3)", win: "var(--blue-wash)", lane: "rgba(255,255,255,0.05)" }
    : { base: "var(--base)", urja: "var(--blue)", red: "var(--red)", grid: "var(--rule)", txt: "var(--text-3)", win: "var(--blue-soft)", lane: "var(--paper-2)" };

  const onMove = (e: PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - box.left) / box.width) * W;
    setCur(Math.max(0, Math.min(rows.length - 1, Math.round((x - L) / bw))));
  };
  const onKey = (e: KeyboardEvent<SVGSVGElement>) => {
    if (e.key === "ArrowRight") { setCur(Math.min(rows.length - 1, i + 1)); e.preventDefault(); }
    if (e.key === "ArrowLeft") { setCur(Math.max(0, i - 1)); e.preventDefault(); }
  };
  const bLanes = lanes(rows, "bc"), uLanes = lanes(rows, "uc");
  const summary = `Transformer DT${dt}, day ${day}, 16:00 to 24:00. Baseline evening peak ${n(Math.max(...rows.map((x) => x.base)), 1)} kW, with UrjaSetu ${n(Math.max(...rows.map((x) => x.urja)), 1)} kW, against a rating of ${n(rating, 0)} kW and a sustained-trip level of ${n(trip, 0)} kW. ` +
    `Baseline de-energised for ${bLanes.reduce((a, s) => a + s.e - s.s, 0) * 15} minutes, with UrjaSetu ${uLanes.reduce((a, s) => a + s.e - s.s, 0) * 15} minutes.`;

  return (
    <div className={`eplot ${tone}`}>
      <div className="eplot-readout" aria-live="polite">
        <span className="num eplot-time">{clock(r.blk)}</span>
        <span><i className="sw" style={{ background: C.base }} />Baseline <b className="num">{n(r.base, 1)} kW</b>{r.bc ? <em className="out"> · {CAUSE[r.bc]}</em> : null}</span>
        <span><i className="sw" style={{ background: C.urja }} />With UrjaSetu <b className="num">{n(r.urja, 1)} kW</b>{r.uc ? <em className="out"> · {CAUSE[r.uc]}</em> : null}</span>
        {r.del > 0.001 && <span className="muted">battery-served {n(r.del, 1)} kW</span>}
      </div>
      <svg viewBox={`0 0 ${W} ${height}`} className="eplot-svg" tabIndex={0} role="img" aria-label={summary}
           onPointerMove={onMove} onPointerLeave={() => setCur(null)} onKeyDown={onKey}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={ys(v)} y2={ys(v)} stroke={C.grid} />
            <text x={L - 8} y={ys(v) + 4} textAnchor="end" className="eplot-tick" fill={C.txt}>{n(v, 0)}</text>
          </g>
        ))}
        <text x={L} y={T - 6} className="eplot-tick" fill={C.txt}>kW</text>
        {window && window[1] > 64 && (() => {
          const s = Math.max(0, window[0] - 64), e = Math.min(rows.length - 1, window[1] - 64);
          return <g>
            <rect x={xs(s)} y={T} width={xs(e) - xs(s)} height={plotH} fill={C.win} />
            <text x={xs(s) + 6} y={T + 14} className="eplot-tick" fill={C.urja}>event window</text>
          </g>;
        })()}
        <line x1={L} x2={W - R} y1={ys(rating)} y2={ys(rating)} stroke={C.red} strokeDasharray="6 4" />
        <text x={W - R + 6} y={ys(rating) + 4} className="eplot-tick" fill={C.red}>rating</text>
        <line x1={L} x2={W - R} y1={ys(trip)} y2={ys(trip)} stroke={C.red} strokeDasharray="2 3" />
        <text x={W - R + 6} y={ys(trip) + 4} className="eplot-tick" fill={C.red}>trip level</text>
        <path d={path("base")} fill="none" stroke={C.base} strokeWidth={2.2} />
        <path d={path("urja")} fill="none" stroke={C.urja} strokeWidth={2.4} />
        {[0, 8, 16, 24, 31].map((k) => <text key={k} x={xs(k)} y={T + plotH + 16} textAnchor="middle" className="eplot-tick" fill={C.txt}>{clock(rows[k].blk)}</text>)}
        {/* supply-status lanes */}
        {(["Baseline", "UrjaSetu"] as const).map((name, li) => {
          const y = laneY + li * (laneH + 6), segs = li ? uLanes : bLanes;
          return (
            <g key={name}>
              <text x={L - 8} y={y + laneH - 2} textAnchor="end" className="eplot-tick" fill={C.txt}>{name}</text>
              <rect x={L} y={y} width={W - L - R} height={laneH} fill={C.lane} rx={2} />
              {segs.map((s) => (
                <g key={s.s}>
                  <rect x={xs(s.s) - bw / 2} y={y} width={(s.e - s.s) * bw} height={laneH} rx={2} fill={C.red} opacity={0.85} />
                  {(s.e - s.s) * bw > 60 && <text x={xs(s.s) - bw / 2 + 5} y={y + laneH - 2.5} className="eplot-lane" fill="#fff">{CAUSE[s.c]}</text>}
                </g>
              ))}
            </g>
          );
        })}
        <text x={W - R + 6} y={laneY + laneH - 2} className="eplot-tick" fill={C.txt}>supply</text>
        <line x1={xs(i)} x2={xs(i)} y1={T} y2={laneY + laneH * 2 + 6} stroke={ink ? "var(--on-ink-2)" : "var(--text-2)"} strokeWidth={1} opacity={0.6} />
        <circle cx={xs(i)} cy={ys(r.base)} r={3.5} fill={C.base} />
        <circle cx={xs(i)} cy={ys(r.urja)} r={3.5} fill={C.urja} />
      </svg>
    </div>
  );
}
