// Three evenings side by side, picked by a rule written down before any of them was run. One good evening proves little on its own.
import { useEffect, useState, type ReactNode } from "react";
import { get, type AllEvenings, type Evenings, type EveningKey, type EveningRow } from "./api";
import { clock, inrPaise, int, kw, kwh, num, pct, plural } from "./format";

export const EVENINGS: EveningKey[] = ["typical", "favourable", "adverse"];
type Row = [name: string, f: (r: EveningRow, k: EveningKey, e: Evenings) => ReactNode, hint?: string, spread?: [keyof EveningRow, (v: number) => string]];

/** The published comparison. It never changes with the demo, so one read is enough. */
export function useEvenings(): Evenings | null {
  const [e, set] = useState<Evenings | null>(null);
  useEffect(() => { let live = true; get<Evenings>("/evenings").then((x) => live && set(x)).catch(() => undefined); return () => { live = false; }; }, []);
  return e;
}

/** The outcome in words, from the figures, so that a word can never disagree with its column. */
export function inWords(r: EveningRow, median: number): string {
  if (r.shortage_cut_kwh < 0) return "The shortage grew a little";
  if (r.shortage_cut_kwh === 0) return "Nothing changed";
  return r.shortage_cut_kwh > 2 * median ? "Helped more than most" : "Helped a little";
}
/** New overload and more load on an old overload never fall in the same quarter hour of one phase, so they add. */
export function phaseMinutes(r: EveningRow, relieved: Record<string, number>): string {
  const worse = r.phase_new_over_minutes + r.phase_worse_minutes, less = Object.entries(relieved);
  return `${int(r.phase_minutes_without)} to ${int(r.phase_minutes_with)}${worse ? `, with ${int(worse)} new or heavier` : ""}${less.length ? `, with ${less.map(([p, m]) => `${int(m)} fewer on phase ${p}`).join(" and ")}` : ""}`;
}

const SHORT: Row[] = [
  ["In short", (r, _k, e) => inWords(r, e.median)],
  ["Homes that took part", (r) => `${int(r.started)} of ${int(r.asked)} asked`, undefined, ["started", int]],
  ["Energy given", (r) => `${kwh(r.delivered_kwh, 2)}, ${pct(r.delivered_share)} of the request`, undefined, ["delivered_kwh", (v) => kwh(v, 2)]],
  ["Shortage over the evening", (r) => `${num(r.shortage_kwh, 2)} to ${kwh(r.shortage_kwh - r.shortage_cut_kwh, 2)}`, "Without the event, then with it. The refill counts", ["shortage_cut_kwh", (v) => `cut by ${kwh(v, 2)}`]],
  ["Minutes with a phase over its rating", (r, k, e) => phaseMinutes(r, e.relieved[k]), "Without the event, then with it", ["phase_minutes_with", int]],
  ["Combined programme net", (r) => inrPaise(r.combined_net_inr), "Illustrative prices, operator and households together", ["combined_net_inr", (v) => inrPaise(v)]],
];
const FULL: Row[] = [
  SHORT[0]!,
  ["Seed", (r) => String(r.seed), "Repeats the evening exactly"],
  ["Shortage expected", (r) => `${clock(r.window_blocks[0])} to ${clock(r.window_blocks[1])}`],
  ["Homes on the street", (r) => int(r.homes)],
  ["In the programme", (r) => int(r.enrolled), "Homes with an inverter battery that joined", ["enrolled", int]],
  ["Pass every home check", (r) => int(r.eligible), undefined, ["eligible", int]],
  ["Held back by the grid check", (r) => int(r.held_back), "Their refill could overload a phase", ["held_back", int]],
  SHORT[1]!,
  ["Energy requested", (r) => kwh(r.requested_kwh, 2), undefined, ["requested_kwh", (v) => kwh(v, 2)]],
  ["Energy the homes could give", (r) => kwh(r.feasible_kwh, 2), "All that pass the home checks", ["feasible_kwh", (v) => kwh(v, 2)]],
  SHORT[2]!,
  SHORT[3]!,
  ["Highest demand", (r) => `${num(r.peak_kw_without)} to ${kw(r.peak_kw_with)}`, "Without the event, then with it"],
  SHORT[4]!,
  ["Busiest phase at its worst", (r) => `${int(r.phase_peak_without)}% to ${int(r.phase_peak_with)}%`, "Share of its rating", ["phase_peak_with", (v) => `${int(v)}%`]],
  ["Energy taken back to refill", (r) => kwh(r.refill_kwh, 2), undefined, ["refill_kwh", (v) => kwh(v, 2)]],
  ["Largest rise during the refill", (r) => kw(r.rebound_kw_max, 2), undefined, ["rebound_kw_max", (v) => kw(v, 2)]],
  ["Backup lost, homes below their reserve", (r) => `${num(r.backup_harm_h, 1)} h, ${int(r.reserve_breaches)}`, "In power cuts on that evening"],
  ["Operator net", (r) => inrPaise(r.operator_net_inr), undefined, ["operator_net_inr", (v) => inrPaise(v)]],
  ["Household net", (r) => inrPaise(r.households_net_inr), undefined, ["households_net_inr", (v) => inrPaise(v)]],
  SHORT[5]!,
];

export function EveningTable({ e, full, open }: { e: Evenings; full?: boolean; open?: (k: EveningKey) => ReactNode }) {
  const range = (r: Row) => {
    const s = r[3] && e.spread[r[3][0]];
    return s ? <>{r[3]![1](s.median)}<small>{full ? `${r[3]![1](s.p10).replace("cut by ", "")} to ${r[3]![1](s.p90).replace("cut by ", "")}` : ""}</small></> : "";
  };
  return (
    <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Three evenings compared">
      <table className="v-table evenings">
        <thead><tr><th scope="col">{full ? "What" : ""}{!full && <span className="sr-only">What</span>}</th>{EVENINGS.map((k) => <th key={k} scope="col">{e.titles[k].title}{full && <small>{e.titles[k].text}</small>}</th>)}<th scope="col">Middle of {int(e.population)} evenings{full && <small>Below it, the range that holds 8 in 10</small>}</th></tr></thead>
        <tbody>
          {(full ? FULL : SHORT).map((r) => <tr key={r[0]}><th scope="row">{r[0]}{r[2] && <small>{r[2]}</small>}</th>{EVENINGS.map((k) => <td key={k}>{r[1](e.chosen[k].row, k, e)}</td>)}<td>{range(r)}</td></tr>)}
          {open && <tr><th scope="row">Open it in the demo</th>{EVENINGS.map((k) => <td key={k}>{open(k)}</td>)}<td /></tr>}
        </tbody>
      </table>
    </div>
  );
}

/** How the three were picked, so nobody has to take "typical" on trust. */
export function HowChosen({ e }: { e: Evenings }) {
  return (
    <>
      <p className="v-after">We wrote the rule first, then ran {int(e.evenings)} random evenings on a street of 40 homes and kept the {int(e.population)} on which the forecast asked for an event. Typical is the one closest to the middle for shortage cut. Favourable is the evening this demo used to open with, and only {plural(e.better_than_favourable, "evening")} did better. Adverse is the one on which the shortage grew most. The grid check refused {int(e.population - e.settled)} events, so the middle figures for phases, refill and money cover the other {int(e.settled)}.</p>
      {e.all && <p className="v-after"><b>What this leaves out.</b> {leftOut(e.all)}</p>}
      <p className="v-after">At these prices more energy moved means a larger loss, so a smaller loss is not a better evening. All of this is simulated, and it was an exploration, not a registered test.</p>
    </>
  );
}

export const leftOut = (a: AllEvenings) => `On the other ${int(a.without_event.evenings)} evenings the forecast asked for nothing, and ${int(a.without_event.short)} of them ran short all the same, by ${kwh(a.without_event.shortage_kwh, 0)} together. Counting every evening that ran short, the middle result is ${a.median_cut_on_short_evenings_kwh < 0.005 ? "no change at all" : `a cut of ${kwh(a.median_cut_on_short_evenings_kwh, 2)}`}, and the events cut ${pct(a.share_of_all_shortage_cut)} of all the shortage.`;
