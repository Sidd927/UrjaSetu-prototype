// Charts for the reliability investigation workbench. SVG, no dependency. Every chart states its unit, period and
// evidence class, marks unknown and stuck minutes explicitly (hatched, labelled), and has a table view beside it.
import { useId, useMemo, useState, type KeyboardEvent, type MouseEvent } from "react";
import type { CoverageRow, DayTrace, Episode, LocationDay } from "./api";

export const hhmm = (m: number) => `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
export const dayLabel = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });

const CLASS_NAME: Record<string, string> = { U: "unknown", N: "no supply", L: "low voltage", O: "normal", S: "suspect (stuck sensor)" };

function runsOf(classes: string, letters: string): [number, number][] {
  const out: [number, number][] = [];
  let a = -1;
  for (let i = 0; i <= classes.length; i++) {
    const on = i < classes.length && letters.includes(classes[i]);
    if (on && a < 0) a = i;
    if (!on && a >= 0) { out.push([a, i]); a = -1; }
  }
  return out;
}

export function Hatch({ id, color }: { id: string; color: string }) {
  return (
    <pattern id={id} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="6" height="6" fill="var(--panel)" />
      <line x1="0" y1="0" x2="0" y2="6" stroke={color} strokeWidth="2" />
    </pattern>
  );
}

/** One day of minute readings at a consumer premises, with the class bands the engine assigned. */
export function DayTraceChart({ trace, focus, name }: { trace: DayTrace; focus?: Episode | null; name?: string }) {
  const uid = useId().replace(/:/g, "");
  const W = 960, H = 260, L = 44, R = 92, T = 26, B = 30;
  const pw = W - L - R, ph = H - T - B;
  const x = (m: number) => L + (m / 1440) * pw;
  const y = (v: number) => T + ph - (v / 300) * ph;
  const [hover, setHover] = useState<number | null>(null);

  const paths = useMemo(() => {
    const seg = (pred: (c: string) => boolean) => {
      let d = "";
      let pen = false;
      trace.values.forEach((v, i) => {
        if (v === null || !pred(trace.classes[i])) { pen = false; return; }
        d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(Math.min(v, 300)).toFixed(1)}`;
        pen = true;
      });
      return d;
    };
    return { all: seg((c) => c !== "U"), low: seg((c) => c === "L") };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [trace]);
  const unknown = runsOf(trace.classes, "U");
  const suspect = runsOf(trace.classes, "S");
  const nosupply = runsOf(trace.classes, "N");
  const known = trace.values.filter((v) => v !== null).length;
  const summary = `Supply voltage on ${dayLabel(trace.day)} ${trace.day.slice(0, 4)} at ${name ?? trace.location}, volts by minute (IST). ${known} of 1440 minutes known; ` +
    `${runsOf(trace.classes, "N").reduce((s, [a, b]) => s + b - a, 0)} minutes no supply, ` +
    `${runsOf(trace.classes, "L").reduce((s, [a, b]) => s + b - a, 0)} low voltage, ${unknown.reduce((s, [a, b]) => s + b - a, 0)} unknown, ` +
    `${suspect.reduce((s, [a, b]) => s + b - a, 0)} suspect. SYNTHETIC data.`;

  const move = (e: MouseEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const m = Math.round(((e.clientX - box.left) / box.width) * 1439);
    setHover(Math.max(0, Math.min(1439, m)));
  };
  const hv = hover === null ? null : trace.values[hover];
  const tipX = hover === null ? 0 : Math.min(x(hover) + 8, W - R - 150);

  return (
    <figure className="wb-figure">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={summary} className="wb-trace">
        <defs>
          <Hatch id={`u${uid}`} color="var(--rule-2)" />
          <Hatch id={`s${uid}`} color="var(--amber-mark)" />
        </defs>
        <rect x={x(1080)} y={T} width={x(1320) - x(1080)} height={ph} className="wb-evening" />
        <text x={x(1200)} y={T - 8} textAnchor="middle" className="wb-axis-note">18:00–22:00 evening window</text>
        {[0, 100, 200, 300].map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="wb-grid" />
            <text x={L - 6} y={y(v) + 4} textAnchor="end" className="wb-tick">{v}</text>
          </g>
        ))}
        <text x={L - 6} y={T - 8} textAnchor="end" className="wb-tick">V</text>
        {[0, 180, 360, 540, 720, 900, 1080, 1260, 1440].map((m) => (
          <text key={m} x={x(m)} y={H - 10} textAnchor="middle" className="wb-tick">{hhmm(m === 1440 ? 0 : m)}{m === 1440 ? "+1" : ""}</text>
        ))}
        {unknown.map(([a, b]) => <rect key={`u${a}`} x={x(a)} y={T} width={Math.max(1, x(b) - x(a))} height={ph} fill={`url(#u${uid})`} />)}
        {suspect.map(([a, b]) => <rect key={`s${a}`} x={x(a)} y={T} width={Math.max(1, x(b) - x(a))} height={ph} fill={`url(#s${uid})`} />)}
        {nosupply.map(([a, b]) => <rect key={`n${a}`} x={x(a)} y={y(131)} width={Math.max(1.5, x(b) - x(a))} height={y(0) - y(131)} className="wb-nosupply" />)}
        {focus && focus.day === trace.day && (
          <rect x={x(focus.start_minute)} y={T} width={Math.max(2, x(Math.min(1440, focus.start_minute + focus.minutes)) - x(focus.start_minute))} height={ph} className="wb-focus" />
        )}
        {[[205, "low voltage below 205 V"], [131, "no supply below 131 V"]].map(([v, lab]) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(Number(v))} y2={y(Number(v))} className="wb-ref" />
            <text x={W - R + 6} y={y(Number(v)) + 4} className="wb-ref-label">{String(lab).split(" below ")[0]}</text>
            <text x={W - R + 6} y={y(Number(v)) + 16} className="wb-ref-label num">&lt; {v} V</text>
          </g>
        ))}
        <path d={paths.all} className="wb-line" />
        <path d={paths.low} className="wb-line-low" />
        {hover !== null && (
          <g pointerEvents="none">
            <line x1={x(hover)} x2={x(hover)} y1={T} y2={T + ph} className="wb-cross" />
            {hv !== null && <circle cx={x(hover)} cy={y(Math.min(hv, 300))} r={4} className="wb-dot" />}
            <g transform={`translate(${tipX},${T + 6})`}>
              <rect width="142" height="40" rx="4" className="wb-tip" />
              <text x="8" y="16" className="wb-tip-t num">{hhmm(hover)} IST · {hv === null ? "—" : `${hv} V`}</text>
              <text x="8" y="31" className="wb-tip-s">{CLASS_NAME[trace.classes[hover]]}</text>
            </g>
          </g>
        )}
        <rect x={L} y={T} width={pw} height={ph} fill="transparent" onMouseMove={move} onMouseLeave={() => setHover(null)} />
      </svg>
      <figcaption className="wb-legend" aria-hidden="true">
        <span><i className="sw line" /> supply voltage</span>
        <span><i className="sw low" /> low voltage (131 to &lt; 205 V)</span>
        <span><i className="sw nosupply" /> no supply (&lt; 131 V)</span>
        <span><i className="sw unknown" /> unknown (blank, conflicting or implausible)</span>
        <span><i className="sw suspect" /> suspect (stuck sensor)</span>
        <span><i className="sw evening" /> evening window</span>
      </figcaption>
    </figure>
  );
}

/** Hourly table view of a day trace: the text equivalent of the chart. */
export function DayTraceTable({ trace }: { trace: DayTrace }) {
  const rows = Array.from({ length: 24 }, (_, h) => {
    const cls = trace.classes.slice(h * 60, h * 60 + 60);
    const vals = trace.values.slice(h * 60, h * 60 + 60).filter((v): v is number => v !== null && v >= 131);
    const count = (c: string) => [...cls].filter((x) => x === c).length;
    return { h, n: count("N"), l: count("L"), u: count("U"), s: count("S"), mean: vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : null, flags: trace.hour_flags[h] };
  });
  return (
    <div className="wb-tablewrap">
      <table className="wb-table compact">
        <caption className="sr-only">Hourly minute counts by class, {trace.location}, {trace.day} (SYNTHETIC)</caption>
        <thead><tr><th scope="col">Hour (IST)</th><th scope="col">No supply</th><th scope="col">Low</th><th scope="col">Unknown</th><th scope="col">Suspect</th><th scope="col">Mean supplied V</th><th scope="col">Row flags</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.h}><th scope="row" className="num">{hhmm(r.h * 60)}</th><td className="num">{r.n}</td><td className="num">{r.l}</td><td className="num">{r.u}</td><td className="num">{r.s}</td><td className="num">{r.mean ?? "—"}</td><td>{r.flags.join(", ") || "—"}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The window, one column per day: no-supply minutes, low-voltage minutes and trusted coverage, each on its own scale. */
export function WindowStrip({ days, selected, onSelect }: { days: LocationDay[]; selected: string | null; onSelect: (d: string) => void }) {
  const maxN = Math.max(60, ...days.map((d) => d.no_supply_min));
  const maxL = Math.max(60, ...days.map((d) => d.low_min));
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const i = days.findIndex((d) => d.day === selected);
    const j = Math.max(0, Math.min(days.length - 1, (i < 0 ? 0 : i) + (e.key === "ArrowRight" ? 1 : -1)));
    onSelect(days[j].day);
    e.preventDefault();
  };
  return (
    <div className="wb-strip" role="group" aria-label="Days in the window: choose one to see its minute readings" onKeyDown={onKey}>
      <div className="wb-strip-axis" aria-hidden="true">
        <span>No supply<br /><b className="num">0–{maxN} min</b></span>
        <span>Low voltage<br /><b className="num">0–{maxL} min</b></span>
        <span>Trusted<br /><b className="num">0–100%</b></span>
      </div>
      <div className="wb-strip-days">
        {days.map((d) => {
          const on = d.day === selected;
          const ints = (d.counts.SUSTAINED ?? 0) + (d.counts.BRIEF ?? 0);
          const label = `${dayLabel(d.day)}: ${d.no_supply_min} min no supply (${d.counts.SUSTAINED ?? 0} sustained, ${d.counts.BRIEF ?? 0} brief, ${d.counts.AMBIGUOUS ?? 0} ambiguous), ${d.low_min} min low voltage, ${Math.round(d.trusted_share * 100)}% trusted${d.suspect_min ? ", stuck sensor" : ""}`;
          return (
            <button key={d.day} type="button" className={`wb-daycol${on ? " on" : ""}`} aria-pressed={on} aria-label={label} title={label}
              tabIndex={on || (!selected && d === days[days.length - 1]) ? 0 : -1} onClick={() => onSelect(d.day)}>
              <span className="bar n"><i style={{ height: `${(d.no_supply_min / maxN) * 100}%` }} /></span>
              <span className="bar l"><i style={{ height: `${(d.low_min / maxL) * 100}%` }} /></span>
              <span className={`cov${d.suspect_min ? " stuck" : ""}`} style={{ ["--cov" as string]: d.trusted_share }} />
              <span className="dlab num">{new Date(`${d.day}T00:00:00`).getDate()}</span>
              {ints > 0 && <span className="sr-only">{ints} interruptions</span>}
            </button>
          );
        })}
      </div>
    </div>
  );
}

const STATE_LABEL: Record<string, string> = {
  OBSERVED: "Observed (80%+ trusted)", PARTIAL: "Partial", MISSING: "Missing (no trusted minute)", STUCK: "Stuck sensor",
  OFFLINE_MARKED: "Marked [Offline] by source", NOT_LISTED: "Outside listed period",
};
export const COVERAGE_STATES = STATE_LABEL;

/** Location × day coverage before the as-of cut. Window days are framed; each state has its own fill and text label. */
export function CoverageGrid({ rows, days, windowFrom, onSelect }: { rows: CoverageRow[]; days: string[]; windowFrom: string; onSelect: (id: string) => void }) {
  const uid = useId().replace(/:/g, "");
  const cw = 18, ch = 22, lw = 118, top = 34;
  const W = lw + days.length * cw + 8, H = top + rows.length * ch + 8;
  const wi = days.indexOf(windowFrom);
  const fill = (s: string, share: number) =>
    s === "OBSERVED" ? "var(--wb-cov-hi)" : s === "PARTIAL" ? (share >= 0.4 ? "var(--wb-cov-mid)" : "var(--wb-cov-lo)")
      : s === "STUCK" ? `url(#st${uid})` : s === "OFFLINE_MARKED" ? `url(#of${uid})` : s === "MISSING" ? "var(--panel)" : "transparent";
  return (
    <figure className="wb-figure">
      <div className="wb-scroll">
        <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="group" className="wb-cov"
          aria-label={`Coverage of ${rows.length} SYNTHETIC monitored premises over ${days.length} days before the as-of cut; each name opens that premises, and the table view lists every state.`}>
          <defs>
            <Hatch id={`st${uid}`} color="var(--amber-mark)" />
            <pattern id={`of${uid}`} width="6" height="6" patternUnits="userSpaceOnUse">
              <rect width="6" height="6" fill="var(--red-soft)" /><path d="M0 0L6 6M6 0L0 6" stroke="var(--red)" strokeWidth="1" />
            </pattern>
          </defs>
          {wi >= 0 && <rect x={lw + wi * cw - 2} y={top - 6} width={(days.length - wi) * cw + 2} height={rows.length * ch + 10} className="wb-win" aria-hidden="true" />}
          {wi >= 0 && <text x={lw + wi * cw} y={12} className="wb-axis-note" aria-hidden="true">window</text>}
          {days.map((d, i) => (new Date(`${d}T00:00:00`).getDay() === 1 ? (
            <text key={d} x={lw + i * cw + 1} y={top - 12} className="wb-tick" aria-hidden="true">{new Date(`${d}T00:00:00`).getDate()}/{new Date(`${d}T00:00:00`).getMonth() + 1}</text>
          ) : null))}
          {rows.map((r, j) => (
            <g key={r.location}>
              <text x={0} y={top + j * ch + 15} className="wb-rowlab"><a href={`#loc-${r.location}`} onClick={(e) => { e.preventDefault(); onSelect(r.location); }}>{r.name}</a></text>
              {r.days.map((d, i) => (
                <rect key={d.day} x={lw + i * cw} y={top + j * ch} width={cw - 2} height={ch - 4} rx={2} aria-hidden="true"
                  fill={fill(d.state, d.trusted_share)} className={`wb-cell s-${d.state}`}>
                  <title>{`${r.name}, ${d.day}: ${STATE_LABEL[d.state]}, ${Math.round(d.trusted_share * 100)}% trusted${d.flags.length ? `; ${d.flags.join(", ")}` : ""}`}</title>
                </rect>
              ))}
            </g>
          ))}
        </svg>
      </div>
      <figcaption className="wb-legend">
        <span><i className="sw cov-hi" /> {STATE_LABEL.OBSERVED}</span>
        <span><i className="sw cov-mid" /> Partial, 40–79%</span>
        <span><i className="sw cov-lo" /> Partial, under 40%</span>
        <span><i className="sw missing" /> {STATE_LABEL.MISSING}</span>
        <span><i className="sw suspect" /> {STATE_LABEL.STUCK}</span>
        <span><i className="sw offline" /> {STATE_LABEL.OFFLINE_MARKED}</span>
        <span><i className="sw notlisted" /> {STATE_LABEL.NOT_LISTED}</span>
      </figcaption>
    </figure>
  );
}
