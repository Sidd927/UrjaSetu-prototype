// Feeder mimic panel: single-line view of the simulated feeder for one evening, from real run data.
// Transformers are keyboard-focusable buttons; homes are drawn as status glyphs (shape + colour) and listed as
// buttons in the detail panel, so no information depends on pointing at a 5 px glyph.
import { useMemo, useState, type KeyboardEvent } from "react";
import type { Bundle } from "../api";
import { clock, MECH, n } from "../format";

/* eslint-disable @typescript-eslint/no-explicit-any */
export type Status = "selected" | "eligible" | "excluded" | "nonconsent" | "noinverter";
const ORDER: Status[] = ["selected", "eligible", "excluded", "nonconsent", "noinverter"];
export const STATUS_LABEL: Record<Status, string> = {
  selected: "Called this evening",
  eligible: "Eligible, not needed",
  excluded: "Excluded by a safety rule",
  nonconsent: "Inverter, not participating",
  noinverter: "No inverter battery",
};
const MECHS = ["EP1", "EP2", "EP3", "EP4"];

export function Glyph({ s, x, y, title, dim = false, asBaseline = false }: { s: Status; x: number; y: number; title?: string; dim?: boolean; asBaseline?: boolean }) {
  const st = asBaseline && s === "selected" ? "eligible" : s;
  const o = dim ? 0.35 : 1;
  const t = title ? <title>{title}</title> : null;
  switch (st) {
    case "selected": return <circle cx={x} cy={y} r={4.6} className="g-sel" opacity={o}>{t}</circle>;
    case "eligible": return <circle cx={x} cy={y} r={3.9} className="g-elig" opacity={o}>{t}</circle>;
    case "excluded": return <path d={`M${x},${y - 4.6} L${x + 4.6},${y} L${x},${y + 4.6} L${x - 4.6},${y} Z`} className="g-excl" opacity={o}>{t}</path>;
    case "nonconsent": return <rect x={x - 3} y={y - 3} width={6} height={6} className="g-non" opacity={o}>{t}</rect>;
    default: return <circle cx={x} cy={y} r={1.8} className="g-none" opacity={o}>{t}</circle>;
  }
}

export function LegendGlyph({ s }: { s: Status }) {
  return <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><Glyph s={s} x={6} y={6} /></svg>;
}

export function homeStatuses(bundle: Bundle, decisions: any[]) {
  const byHh = new Map(decisions.map((d) => [d.hh_id, d]));
  return bundle.households.map((h: any) => {
    const d = byHh.get(h.hh_id);
    const dec = d?.decision as string | undefined;
    const s: Status = !h.has_inverter ? "noinverter" : !h.participant ? "nonconsent"
      : dec === "SELECTED" ? "selected" : dec === "EXCLUDED" || dec === "VETOED" || dec === "BLOCKED" ? "excluded" : "eligible";
    return { h, s, d };
  });
}

function dtEvening(bundle: Bundle, day: number, k: number) {
  const ts = bundle.timeseries, s = day * 96 + 64, e = day * 96 + 96;
  let pkB = 0, pkU = 0, outB = 0, outU = 0;
  for (let t = s; t < e; t++) {
    pkB = Math.max(pkB, ts.baseline_prospective_kw[k][t]); pkU = Math.max(pkU, ts.urjasetu_prospective_kw[k][t]);
    if (ts.baseline_cause[k][t]) outB += 15;
    if (ts.urjasetu_cause[k][t]) outU += 15;
  }
  return { pkB: pkB / ts.rating_kw, pkU: pkU / ts.rating_kw, outB, outU };
}

export function FeederDiagram({ bundle, day, decisions, onInspect }: { bundle: Bundle; day: number; decisions: any[]; onInspect?: (hh: string) => void }) {
  const nDt: number = bundle.summary.transformers;
  const trip: number = bundle.config.grid.sustained_overload_ratio;
  const kva = bundle.timeseries.rating_kw / bundle.config.fleet.power_factor;
  const [mode, setMode] = useState<"baseline" | "urjasetu">("urjasetu");
  const [sel, setSel] = useState<number | null>(null);
  const [home, setHome] = useState<string | null>(null);
  const homes = useMemo(() => homeStatuses(bundle, decisions), [bundle, decisions]);
  const evs = useMemo(() => Array.from({ length: nDt }, (_, k) => dtEvening(bundle, day, k)), [bundle, day, nDt]);
  const ev = bundle.events.find((e: any) => e.day === day);
  const W = 1000, colW = W / nDt, H = 372;
  const scaleMax = Math.max(1.4, trip + 0.1, ...evs.map((x) => Math.max(x.pkB, x.pkU) + 0.05));
  const BW = 120;
  const bx = (cx: number, u: number) => cx - 58 + (Math.min(u, scaleMax) / scaleMax) * BW;
  const tone = (u: number) => (u >= trip ? "trip" : u > 1 ? "over" : "ok");
  const key = (k: number) => (e: KeyboardEvent<SVGGElement>) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSel(sel === k ? null : k); setHome(null); } };
  const selHomes = sel === null ? [] : homes.filter((x) => x.h.dt === sel);
  const homeRec = home ? homes.find((x) => x.h.hh_id === home) : null;

  return (
    <div className="mimic-wrap">
      <div className="mimic ink">
        <div className="mimic-bar">
          <span className="xsmall mimic-title">Evening of day {day} · 16:00–24:00 peak{ev?.status === "EVENT" && ev.window ? ` · event ${clock(ev.window[0])}–${clock(ev.window[1])}` : ""}</span>
          <div className="seg" role="group" aria-label="Show the feeder">
            <button type="button" aria-pressed={mode === "baseline"} onClick={() => setMode("baseline")}>Baseline</button>
            <button type="button" aria-pressed={mode === "urjasetu"} onClick={() => setMode("urjasetu")}>With UrjaSetu</button>
          </div>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} className="mimic-svg" role="group" aria-label={`Single-line view of the simulated feeder on day ${day}: ${nDt} transformers. Select a transformer for details.`}>
          <text x={20} y={22} className="m-label dim">11 kV feeder (simulated)</text>
          <line x1={20} x2={W - 20} y1={38} y2={38} className="m-bus" />
          {Array.from({ length: nDt }, (_, k) => {
            const cx = colW * k + colW / 2, e = evs[k], called = homes.filter((x) => x.h.dt === k && x.s === "selected").length;
            const active = sel === k, dim = sel !== null && !active;
            const show = mode === "baseline" ? e.pkB : e.pkU;
            return (
              <g key={k} className={`mimic-dt ${active ? "active" : ""}`} onClick={() => { setSel(active ? null : k); setHome(null); }}
                 opacity={dim ? 0.45 : 1}>
                {/* The keyboard and screen-reader control is this hit area: it covers the column and has no text of
                    its own, so its accessible name is exactly its label. The drawing below is presentation. */}
                <rect className="m-hit" x={cx - colW / 2 + 4} y={44} width={colW - 8} height={H - 48} fill="transparent"
                  role="button" tabIndex={0} aria-pressed={active} onKeyDown={key(k)}
                  aria-label={`DT${k}: baseline evening peak ${n(e.pkB * 100, 0)}% of rating, with UrjaSetu ${n(e.pkU * 100, 0)}%; ${called} homes called; outage ${e.outB} minutes baseline, ${e.outU} with UrjaSetu`} />
                <g aria-hidden="true">
                <line x1={cx} x2={cx} y1={38} y2={58} className="m-wire" />
                <g className={`m-xfmr ${tone(show)}`}>
                  <circle cx={cx - 7} cy={68} r={10} /><circle cx={cx + 7} cy={68} r={10} />
                </g>
                <rect x={cx - 104} y={88} width={208} height={98} rx={5} className="nameplate" />
                <text x={cx - 92} y={108} className="m-label strong">DT{k}</text>
                <text x={cx + 92} y={108} textAnchor="end" className="m-label dim">{n(kva, 0)} kVA</text>
                {([["Baseline", e.pkB, "b"], ["UrjaSetu", e.pkU, "u"]] as const).map(([lbl, u, c], i) => {
                  const y = 122 + i * 22, faded = (mode === "baseline" && c === "u");
                  return (
                    <g key={c} opacity={faded ? 0.4 : 1}>
                      <text x={cx - 92} y={y + 8} className="m-tick">{lbl === "Baseline" ? "base" : "urja"}</text>
                      <rect x={cx - 58} y={y} width={BW} height={9} rx={1.5} className="m-track" />
                      <rect x={cx - 58} y={y} width={bx(cx, u) - (cx - 58)} height={9} rx={1.5} className={`m-fill ${c} ${tone(u)}`} />
                      <text x={cx + 92} y={y + 8.5} textAnchor="end" className={`m-val ${tone(u)}`}>{n(u * 100, 0)}%</text>
                    </g>
                  );
                })}
                <line x1={bx(cx, 1)} x2={bx(cx, 1)} y1={117} y2={157} className="m-rating" />
                <line x1={bx(cx, trip)} x2={bx(cx, trip)} y1={117} y2={157} className="m-trip" />
                <text x={cx - 92} y={177} className="m-tick">
                  {called ? `${called} homes called` : "no homes called"} · outage {e.outB}→{e.outU} min
                </text>
                <line x1={cx} x2={cx} y1={186} y2={198} className="m-wire" />
                {homes.filter((x) => x.h.dt === k).sort((a, b) => ORDER.indexOf(a.s) - ORDER.indexOf(b.s)).map(({ h, s }, i) => (
                  <g key={h.hh_id} className="m-home" onClick={(e) => { e.stopPropagation(); setSel(k); setHome(h.hh_id); }}>
                    <rect x={cx - 80 + (i % 10) * 16} y={204 + Math.floor(i / 10) * 16} width={16} height={16} fill="transparent" />
                    <Glyph s={s} x={cx - 72 + (i % 10) * 16} y={212 + Math.floor(i / 10) * 16}
                      asBaseline={mode === "baseline"} dim={home !== null && home !== h.hh_id}
                      title={`${h.hh_id}: ${STATUS_LABEL[s]}`} />
                  </g>
                ))}
                </g>
              </g>
            );
          })}
        </svg>
        <div className="mimic-legend xsmall" aria-label="Legend">
          {ORDER.map((s) => <span key={s}><LegendGlyph s={s} />{STATUS_LABEL[s]}</span>)}
          <span><i className="lg-rating" />rating</span><span><i className="lg-trip" />sustained-trip level ({n(trip * 100, 0)}%)</span>
        </div>
      </div>
      <aside className="mimic-detail" aria-live="polite">
        {sel === null ? (
          <div className="mimic-empty">
            <p><b>Select a transformer</b> to see its evening, which homes were called and why others were not.</p>
            <ul className="mimic-dt-list">
              {evs.map((e, k) => (
                <li key={k}>
                  <button type="button" className="mimic-dt-btn" onClick={() => setSel(k)}>
                    <span className="num">DT{k}</span>
                    <span className={`chip ${e.outU < e.outB ? "benefit" : e.outU > e.outB ? "harm" : e.pkU < e.pkB - 0.005 ? "info" : "neutral"}`}>
                      {e.outU < e.outB ? `${e.outB - e.outU} min outage avoided` : e.outU > e.outB ? `${e.outU - e.outB} min more outage` : e.pkU < e.pkB - 0.005 ? `peak −${n((e.pkB - e.pkU) * 100, 1)} pts` : "no change"}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="mimic-sel">
            <div>
            <div className="mimic-detail-h">
              <h3>DT{sel}</h3>
              <button type="button" className="btn quiet sm" onClick={() => { setSel(null); setHome(null); }}>Close</button>
            </div>
            <dl className="kv">
              <div><dt>Evening peak, baseline</dt><dd className="num">{n(evs[sel].pkB * 100, 0)}% of rating</dd></div>
              <div><dt>Evening peak, with UrjaSetu</dt><dd className="num blue">{n(evs[sel].pkU * 100, 0)}% of rating</dd></div>
              <div><dt>De-energised this evening</dt><dd className="num">{evs[sel].outB} → {evs[sel].outU} min</dd></div>
              {ev?.status === "EVENT" && <div><dt>Relief planned / delivered peak</dt><dd className="num">{n(ev.dt_target_kw?.[sel] ?? 0, 1)} / {n(ev.dt_delivered_peak_kw?.[sel] ?? 0, 1)} kW</dd></div>}
            </dl>
            </div>
            <div>
            <div className="mimic-counts">
              {ORDER.map((s) => { const c = selHomes.filter((x) => x.s === s).length; return <span key={s}><LegendGlyph s={s} /><b className="num">{c}</b> {STATUS_LABEL[s].toLowerCase()}</span>; })}
            </div>
            </div>
            <div>
            {homeRec && (
              <div className="mimic-home">
                <b className="mono">{homeRec.h.hh_id}</b> · {STATUS_LABEL[homeRec.s]}
                {homeRec.d?.reasons?.[0] && <p className="small">{bundle.reference.reasons[homeRec.d.reasons[0].code]?.en ?? homeRec.d.reasons[0].code}</p>}
                {onInspect && homeRec.d && <button type="button" className="btn ghost sm" onClick={() => onInspect(homeRec.h.hh_id)}>Explain every rule for this home →</button>}
              </div>
            )}
            {(["selected", "excluded"] as Status[]).map((s) => {
              const list = selHomes.filter((x) => x.s === s);
              if (!list.length) return null;
              return (
                <div key={s} className="mimic-homes">
                  <h4 className="xsmall">{STATUS_LABEL[s]} ({list.length})</h4>
                  <div className="home-chips">
                    {list.map(({ h, d }) => (
                      <button key={h.hh_id} type="button" className={`home-chip ${s} ${home === h.hh_id ? "on" : ""}`} onClick={() => setHome(h.hh_id)}
                        title={d?.reasons?.[0] ? bundle.reference.reasons[d.reasons[0].code]?.en : undefined}>
                        <LegendGlyph s={s} />{h.hh_id.replace("hh_", "")}<span className="xsmall muted">{MECHS[d?.mechanism] ?? ""}</span>
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
            <p className="xsmall muted">Profiles: {Object.entries(MECH).map(([k, v]) => `${k} ${v}`).join(" · ")}.</p>
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
