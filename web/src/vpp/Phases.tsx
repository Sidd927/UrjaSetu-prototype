// The three phases of one transformer, before the event by forecast and after it by power flow.
// One phase can be overloaded while the three together are not, so the total never stands here alone.
import type { Grid, Level, Network, PhasePlan } from "./api";
import { TimeChart } from "./charts";
import { homeName, int, num, plural } from "./format";
import { Tag } from "./ui";

export const PHASES_EXPLAINED = "Power reaches the street on three wires, called phases, and each home hangs on one of them. One phase can be over its rating while the three together are not.";
const share = (v: number | null | undefined, d = 0) => (v === null || v === undefined ? "unknown" : `${num(v, d)}%`);
const list = (x: string[]) => (x.length < 2 ? x.join("") : `${x.slice(0, -1).join(", ")} and ${x[x.length - 1]}`);

/** Words first: no phase is ever called fine only because its box is green. */
export function LevelTag({ level, forecast }: { level: Level; forecast?: PhasePlan }) {
  if (level === "over") return (forecast && forecast.peak < 100 ? <Tag tone="near">Could pass its rating</Tag> : <Tag tone="bad">Over its rating</Tag>);
  return <Tag tone={level === "near" ? "near" : "off"}>{level === "near" ? "Close to its rating" : "Within its rating"}</Tag>;
}

/** The heading an operator needs first. */
export function phaseTitle(g: Grid): string {
  if (!g.phases_checked) return "The phases are not known here";
  const sure = g.phases.filter((p) => p.peak >= 100).map((p) => p.phase), high = g.phases.filter((p) => p.peak < 100 && p.peak_high >= 100).map((p) => p.phase);
  if (sure.length) return `Phase${sure.length > 1 ? "s" : ""} ${list(sure)} ${sure.length > 1 ? "are" : "is"} forecast to pass ${sure.length > 1 ? "their" : "its"} rating`;
  if (high.length) return `Phase${high.length > 1 ? "s" : ""} ${list(high)} could pass ${high.length > 1 ? "their" : "its"} rating if demand runs high`;
  return "No phase is forecast to pass its rating";
}

const axis = (v: (number | null)[]) => [...Array<null>(68).fill(null), ...v];
const floorOf = (rows: (number | null)[][]) => Math.min(80, Math.floor(Math.min(...rows.flat().filter((v): v is number => v !== null)) / 10) * 10);
const ceilOf = (rows: (number | null)[][]) => Math.max(110, Math.max(...rows.flat().filter((v): v is number => v !== null)));

/** House numbers of one street, in order: "6, 35". */
const numbers = (ids: string[]) => (ids.length ? ids.map((h) => Number(h.split("-H")[1])).sort((a, b) => a - b).join(", ") : "none");

/** Before anyone is asked: each phase by forecast, with the homes on it and what the grid check did. */
export function PhaseForecast({ g }: { g: Grid }) {
  if (!g.phases_checked) return <NotChecked missing={g.missing} />;
  const all = g.phases.flatMap((p) => [p.high, p.without]), lo = floorOf(all), hi = ceilOf(all);
  return (
    <>
      <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Phases by forecast">
        <table className="v-table v-phases">
          <thead><tr><th scope="col">Phase</th><th scope="col">Forecast</th><th scope="col" className="n">Highest load, share of rating</th><th scope="col" className="n">If demand runs high</th><th scope="col" className="n">Minutes over, if it runs high</th><th scope="col" className="n">Homes in the programme</th><th scope="col">In the plan</th><th scope="col">Homes held back</th></tr></thead>
          <tbody>{g.phases.map((p) => (
            <tr key={p.phase}><th scope="row">{p.phase}</th><td><LevelTag level={p.level} forecast={p} /></td><td className="n">{share(p.peak, 1)}<small>at {p.peak_time}</small></td><td className="n">{share(p.peak_high, 1)}</td>
              <td className="n">{int(p.high_forecast.over_without)}{p.chosen.length > 0 && <small>{int(p.high_forecast.over_with)} with this plan</small>}</td>
              <td className="n">{int(p.enrolled)} of {int(p.homes.length)}</td><td>{numbers(p.chosen)}</td><td>{numbers(p.held_back)}</td></tr>
          ))}</tbody>
        </table>
      </div>
      <div className="v-cols three">
        {g.phases.map((p) => (
          <TimeChart key={p.phase} title={`Phase ${p.phase}, forecast`} from={68} to={96} min={lo} max={hi} unit="%" digits={0} height={210} limit={{ value: 100, label: "Rating" }}
            band={{ low: axis(p.without) as number[], high: axis(p.high) as number[], label: "Up to here if demand runs high" }}
            series={[{ key: "mid", label: "Expected, no event", values: axis(p.without), tone: "without", dash: true }, { key: "with", label: "Expected, with the event", values: axis(p.with), tone: "with" }]} />
        ))}
      </div>
    </>
  );
}

/** After the evening: each phase by power flow, with and without the event. */
export function PhaseOutcome({ n }: { n: Network }) {
  if (!n.phases_checked || n.phases.length === 0) return <NotChecked missing={n.missing} />;
  const all = n.phases.flatMap((p) => [p.without, p.with]), lo = floorOf(all), hi = ceilOf(all);
  return (
    <>
      <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Phases with and without the event">
        <table className="v-table v-phases">
          <thead><tr><th scope="col">Phase</th><th scope="col">With the event</th><th scope="col" className="n">Highest load, without</th><th scope="col" className="n">with</th><th scope="col" className="n">Minutes over, without</th><th scope="col" className="n">with</th><th scope="col">What the event changed</th><th scope="col" className="n">Took part</th></tr></thead>
          <tbody>{n.phases.map((p) => (
            <tr key={p.phase}><th scope="row">{p.phase}</th><td><LevelTag level={p.level} /></td><td className="n">{share(p.peak_without, 1)}</td><td className="n">{share(p.peak_with, 1)}</td><td className="n">{int(p.over_without)}</td><td className="n">{int(p.over_with)}</td>
              <td className="why">{whatChanged(p)}</td><td className="n">{int(p.took_part)} of {int(p.homes)}</td></tr>
          ))}</tbody>
        </table>
      </div>
      <div className="v-cols three">
        {n.phases.map((p) => (
          <TimeChart key={p.phase} title={`Phase ${p.phase}`} from={68} to={96} min={lo} max={hi} unit="%" digits={1} height={210} limit={{ value: 100, label: "Rating" }}
            series={[{ key: "without", label: "Without the event", values: axis(p.without), tone: "without", dash: true }, { key: "with", label: "With the event", values: axis(p.with), tone: "with" }]} />
        ))}
      </div>
    </>
  );
}

/** An old overload, a new one, and one that got worse are three different things. */
export function whatChanged(p: Pick<Network["phases"][number], "over_without" | "over_with" | "new_over" | "relieved" | "worse_while_over" | "better_while_over" | "not_solved">): string {
  const min = (v: number) => `${int(v)} minutes`;
  const parts = [
    p.new_over ? `${min(p.new_over)} of new overload` : "", p.worse_while_over ? `heavier for ${min(p.worse_while_over)} while already over` : "",
    p.relieved ? `${min(p.relieved)} of overload removed` : "", p.better_while_over ? `lighter for ${min(p.better_while_over)} while over` : "", p.not_solved ? `${min(p.not_solved)} could not be solved` : "",
  ].filter(Boolean).join("; ");
  if (parts) return parts.charAt(0).toUpperCase() + parts.slice(1);
  return p.over_without ? "Overloaded before, and no different with the event" : "Not over its rating, with or without the event";
}

export function NotChecked({ missing }: { missing: string[] }) {
  return <p className="v-next"><b>Phases not checked.</b> {missing.length ? `${missing.join(". ")}. ` : ""}Only the total of each transformer is compared with its rating, so a phase could be over without showing here.</p>;
}

/** Homes that were ready to help and are not asked, with the reason each could be told. */
export function HeldBackList({ g, single }: { g: Grid; single: boolean }) {
  if (g.held_back.length === 0) return null;
  const shown = g.held_back.slice(0, 40);
  return (
    <div className="v-tablewrap tall" tabIndex={0} role="group" aria-label="Homes held back by the grid check">
      <table className="v-table">
        <thead><tr><th scope="col">Held back</th><th scope="col">Where</th><th scope="col">When</th><th scope="col" className="n">Load there, if demand runs high</th><th scope="col" className="n">with its refill</th><th scope="col" className="n">Energy not used</th></tr></thead>
        <tbody>{shown.map((h) => <tr key={h.id}><th scope="row">{homeName(h.id, single)}</th><td>{h.phase ? `Phase ${h.phase}` : `Transformer ${h.transformer}`}</td><td>{h.time}</td><td className="n">{share(h.before, 1)}</td><td className="n">{share(h.after, 1)}</td><td className="n">{num(h.energy_kwh, 2)} kWh</td></tr>)}</tbody>
      </table>
      {g.held_back.length > shown.length && <p className="v-none">And {plural(g.held_back.length - shown.length, "more home")}.</p>}
    </div>
  );
}
