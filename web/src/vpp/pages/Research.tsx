import { useEffect, useState } from "react";
import { Link } from "../../router";
import { get, type ArmSummary, type Benchmark, type Evenings, type EvidenceView, type Interval, type Verdict } from "../api";
import { inr, inrPaise, int, kw, kwh, num, pct, plural } from "../format";
import { Loading, PageHead, Tag } from "../ui";

const ARMS = ["none", "fixed", "random", "rotation", "forecast", "forecast_rebound"];
const range = (i: Interval | undefined, d = 1) => (i ? `${num(i.mean, d)} (${num(i.low, d)} to ${num(i.high, d)})` : "unknown");

/** One sentence per finding, built from the published numbers. */
function finding(v: Verdict): string {
  const x = v.values as Record<string, number> & Record<string, Interval>;
  const cut = (k: string) => (v.values as Record<string, Record<string, number>>)[k];
  switch (v.id) {
    case "H1": return `${plural(x.breaches, "breach", "breaches")} in ${int(x.starts)} starts. With 95% confidence the rate is under ${pct(x.upper95, 2)}`;
    case "H2": case "H2b": return `${num(x.home_hours, 1)} home-hours of backup lost, in ${int(x.seeds_with_harm)} of the ${int(x.seeds)} neighbourhoods that had events${x.home_hours_gained ? `. ${num(x.home_hours_gained, 1)} home-hours gained, because events prevented some cuts` : ""}`;
    case "H2c": return ["75_minutes", "2_hours", "3_hours"].filter((k) => cut(k)).map((k) => `${k.replace("_", " ")}: ${num(cut(k)!.harm_home_hours, 1)} home-hours in ${int(cut(k)!.seeds_with_harm)} of ${int(cut(k)!.seeds)}`).join("; ");
    case "H3": return `${pct(x.share as number, 1)} of the evening shortage`;
    case "H4": return `${pct(x.share as number, 1)} lower on event days`;
    case "H5": return `${range(x.kw_lower)} kW lower after an event, counting neighbourhoods without events as zero`;
    case "H6": return `${pct(x.share as number, 1)} less load shedding, ${range(x.home_hours_avoided_per_season)} home-hours in four weeks. Cuts caused by faults are not counted`;
    case "H7": case "H11": return `${pct(x.share_of_gap as number, 1)} more of the shortage, ${range(x.kwh_more)} kWh in four weeks`;
    case "H8": return `Evenness index ${range(x.jain_higher, 3)} higher`;
    case "H9": return `${inr((x.inr_per_season as Interval).mean)} for each neighbourhood in four weeks`;
    case "H10": return `${range(x.kw_lower_error, 2)} kW less error, over the whole day`;
    case "H10b": return `Demand fell inside the range ${pct((x.coverage as Interval).mean, 1)} of the time`;
    default: return "";
  }
}

const ARCHIVE = [
  ["/research/workbench", "Reliability investigation workbench", "December 2026", "Ordering supply complaints by event history, and saying when the data is too poor", "Kept. It was the product before this one. Its data is synthetic"],
  ["/earlywarning", "Inspection-priority workbench", "Phase 5", "Voltage and history against history alone, on 60 held-out synthetic worlds", "Not shown. S-1 inconclusive, S-3a and S-5 failed"],
  ["/watchlist", "Transformer watch-list", "Phase 4", "A risk ranking against plain event history, at the same budget", "Event history won: −0.051 (−0.072 to −0.033) in precision at 12"],
  ["/flex", "Advisory flexibility lab", "Phase 2", "Coordinated inverter charging, then advice to households", "First version failed its backup test in 7 of 40 seeds. Second version: H1, H3, H4, H7 and H8 failed, H2 inconclusive"],
  ["/stage5m", "First household-battery prototype", "Stage 5M", "Four transformers with 100 homes each: dispatch, safety, fairness, costs", "Kept for reference. Its energy per call was too high until we corrected it"],
] as const;

export function Research() {
  const [d, set] = useState<EvidenceView | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { let live = true; get<EvidenceView>("/evidence").then((x) => live && set(x)).catch((e: Error) => live && setError(e.message)); return () => { live = false; }; }, []);
  const [e, setE] = useState<Evenings | null>(null);
  useEffect(() => { let live = true; get<Evenings>("/evenings").then((x) => live && setE(x)).catch(() => undefined); return () => { live = false; }; }, []);
  const main = d?.confirmatory ?? d?.development ?? null;
  return (
    <div className="v-wrap v-page">
      <PageHead title="Research: what held up, and what did not">
        <p>{d?.confirmatory ? "We wrote down each claim and its pass mark before the final test, then ran it once on neighbourhoods the engine had never seen. " : d ? "These are development results. The final test, on neighbourhoods the engine has never seen, has not been run yet. " : ""}Claims that failed are listed with the ones that held. Every result is simulated on synthetic homes.</p>
      </PageHead>
      {error && <div className="v-alert" role="alert"><p>{error}</p></div>}
      {!d && !error && <Loading what="the results" />}
      {d && !main && <p className="v-note">The experiment results have not been published in this copy yet.</p>}
      {main && <Results b={main} dev={d?.development ?? null} final={!!d?.confirmatory} />}
      {d?.sensitivity && (
        <section className="v-sec" aria-labelledby="sens-h">
          <div className="v-sec-h"><div><h2 id="sens-h">What happens when our assumptions are wrong</h2><p>One thing made worse at a time, on the {int(d.sensitivity.provenance.seeds[2])} development neighbourhoods. Compare each row with the first one, not with the {d.confirmatory ? "final test" : "tables"} above.</p></div></div>
          <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Sensitivity results">
            <table className="v-table">
              <thead><tr><th scope="col">Case</th><th scope="col" className="n">Shortage covered</th><th scope="col" className="n">Homes below their reserve</th><th scope="col" className="n">Rate</th><th scope="col" className="n">Backup lost in power cuts</th><th scope="col" className="n">Rise during the refill</th></tr></thead>
              <tbody>{Object.entries(d.sensitivity.cases).map(([k, c]) => <tr key={k}><th scope="row">{k}</th><td className="n">{pct(c.gap_reduction_share, 1)}</td><td className="n">{int(c.reserve_breaches)} of {int(c.started)}</td><td className="n">{pct(c.reserve_breach_rate, 2)}</td><td className="n">{num(c.harm_home_hours, 1)} home-hours</td><td className="n">{kw(c.mean_rebound_kw)}</td></tr>)}</tbody>
            </table>
          </div>
          <SurveyNote cases={d.sensitivity.cases} />
        </section>
      )}
      {d?.conditions && <Conditions c={d.conditions.conditions} seeds={d.conditions.provenance.seeds} />}
      {e && <GridCheck e={e} />}
      {d?.circuit_limit && <Correction c={d.circuit_limit} />}
      <section className="v-sec" aria-labelledby="arch-h">
        <div className="v-sec-h"><div><h2 id="arch-h">Earlier prototypes and what they found</h2><p>Each one still opens as it was, so its results can be checked. All of them use synthetic or simulated data.</p></div></div>
        <ul className="v-archive">
          {ARCHIVE.map(([to, t, when, what, found]) => <li key={to}><div><h3><Link to={to}>{t}</Link></h3><p>{when}</p></div><p>{what}{to === "/stage5m" && <>. Also its <Link to="/app">simulator</Link> and <a href="/console/">operator console</a></>}</p><p>{found}</p></li>)}
        </ul>
      </section>
    </div>
  );
}

function Results({ b, dev, final }: { b: Benchmark; dev: Benchmark | null; final: boolean }) {
  const arms = b.summary.faults, held = b.verdicts.filter((v) => v.result === "PASS").length;
  const [lo, hi, n] = b.provenance.seeds;
  const row = (name: string, f: (a: ArmSummary) => string, hint?: string) => <tr key={name}><th scope="row">{name}{hint && <small>{hint}</small>}</th>{ARMS.filter((a) => arms[a]).map((a) => <td key={a} className="n">{f(arms[a]!)}</td>)}</tr>;
  return (
    <>
      <section className="v-sec" aria-labelledby="ver-h">
        <div className="v-sec-h"><div><h2 id="ver-h">{final ? "The registered test" : "Development results, not the final test"}: {int(held)} of {int(b.verdicts.length)} claims held</h2>
          <p>{int(n)} neighbourhoods of 400 homes, {int(b.provenance.season_days)} days each. {final ? "Run once, after the claims were committed, with the engine alone and before the grid check existed." : "These neighbourhoods were also used to build the engine, so the figures are likely to be kind to it."}</p></div></div>
        <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Claims and results">
          <table className="v-table roomy">
            <thead><tr><th scope="col">Claim</th><th scope="col">Result</th><th scope="col">What we measured</th><th scope="col">{final ? "Pass mark set in advance" : "Pass mark"}</th></tr></thead>
            <tbody>{b.verdicts.map((v) => <tr key={v.id}><th scope="row">{v.claim}<small>{v.id}</small></th><td><Tag tone={v.result === "PASS" ? "good" : "bad"}>{v.result === "PASS" ? "Held" : "Did not hold"}</Tag></td><td>{finding(v)}</td><td>{v.rule}</td></tr>)}</tbody>
          </table>
        </div>
        {final && <BackupNote b={b} dev={dev} />}
        <p className="v-after">Seeds {lo} to {hi}. Engine {b.provenance.engine}, code fingerprint <code>{b.provenance.code_fingerprint.slice(0, 12)}</code>. Ranges in brackets come from resampling the neighbourhoods. An interval above 0 means the gain shows up in nearly every resample.</p>
      </section>
      <section className="v-sec" aria-labelledby="arms-h">
        <div className="v-sec-h"><div><h2 id="arms-h">Six ways to run the same evenings</h2><p>Every column faces the same homes, weather, faults and power cuts, so the differences come from the method alone.</p></div></div>
        <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Comparison of methods">
          <table className="v-table">
            <thead><tr><th scope="col">All neighbourhoods together</th>{ARMS.filter((a) => arms[a]).map((a) => <th key={a} scope="col" className="n">{arms[a]!.label}</th>)}</tr></thead>
            <tbody>
              {row("Homes asked", (a) => int(a.asked))}
              {row("Homes that took part", (a) => int(a.started))}
              {row("Energy delivered", (a) => `${int(a.delivered_kwh)} kWh`)}
              {row("Shortage covered", (a) => pct(a.gap_reduction_share, 1), "Refill counted")}
              {row("Highest demand cut", (a) => (a.peak_reduction_share_on_event_days === null ? "none" : pct(a.peak_reduction_share_on_event_days, 1)), "On event days")}
              {row("Rise during the refill", (a) => (a.mean_rebound_kw === null ? "none" : kw(a.mean_rebound_kw)))}
              {row("Evenings with a new, higher peak", (a) => (a.new_peak_day_share === null ? "none" : pct(a.new_peak_day_share, 1)), "Made by the refill. Share of event days")}
              {row("Homes below their reserve", (a) => int(a.reserve_breaches))}
              {row("Homes past the depth limit", (a) => int(a.starts_over_event_depth), "Late returns and wrong surveys. The limit protects battery life")}
              {row("Homes past the battery's power limit", (a) => int(a.starts_over_battery_rate), "The circuit drew more than the survey said")}
              {row("Backup lost in power cuts", (a) => `${num(a.harm_home_hours, 1)} h`, "Home-hours")}
              {row("Evenness of requests", (a) => (a.asked ? num(a.jain, 2) : "none"), "1 means every home equally (Jain index)")}
              {row("Net value over four weeks", (a) => inr(a.net_inr_per_season.mean), "Each neighbourhood, energy prices only")}
            </tbody>
          </table>
        </div>
        <ArmsNote b={b} />
      </section>
    </>
  );
}

/** The claim a family would care about most, and what changed since the development runs. */
function BackupNote({ b, dev }: { b: Benchmark; dev: Benchmark | null }) {
  const none = b.summary.faults.none, p = b.summary.faults.forecast_rebound, cut = b.summary.cut_after_every_event?.["2 hours"], h2 = b.verdicts.find((v) => v.id === "H2");
  const before = new Map(dev?.verdicts.map((v) => [v.id, v.result]));
  const lost = b.verdicts.filter((v) => v.result === "FAIL" && before.get(v.id) === "PASS").map((v) => v.id);
  const held = dev?.verdicts.filter((v) => v.result === "PASS").length;
  if (!none || !p || !h2) return null;
  return (
    <div className="v-prose v-gap">
      {h2.result === "FAIL" && cut && <p><b>Events did shorten backup.</b> Over {int(p.started)} battery runs, families lost {num(p.harm_home_hours, 1)} home-hours of backup. Every loss was in a power cut of nearly four hours or more, longer than the two hours we plan to keep. For scale, batteries ran short for {int(none.backup_short_home_hours)} home-hours in the same weeks with no event at all. The loss is small, but we said it should not happen in more than 5% of neighbourhoods, and it did. In the harder test, a two-hour cut right after every event, {num(cut.harm_home_hours, 2)} home-hours were lost in {int(cut.hours_without_supply_after_events)} hours of cuts, so the two hours are a plan and not a promise.</p>}
      {dev && lost.length > 0 && <p>On the development neighbourhoods {int(held)} of {int(dev.verdicts.length)} claims held. {lost.join(" and ")} held there and failed here, which is why the test on new neighbourhoods was needed.</p>}
    </div>
  );
}

/** What the table of methods says, in words, from its own numbers. */
function ArmsNote({ b }: { b: Benchmark }) {
  const f = b.summary.faults, s = b.summary.shedding;
  const p = f.forecast_rebound, plain = f.forecast, fixed = f.fixed, draw = f.random, sp = s?.forecast_rebound, sn = s?.forecast;
  if (!p || !plain || !fixed || !draw) return null;
  return (
    <div className="v-prose v-gap">
      <p>Who is asked hardly matters. Choosing by forecast covers {pct(plain.gap_reduction_share, 1)} of the shortage and a random draw covers {pct(draw.gap_reduction_share, 1)}, because most evenings need nearly every home that passes the checks. What the evening lacks is homes that qualify.</p>
      <p>Managing the refill matters more. It lifts the cover to {pct(p.gap_reduction_share, 1)} and lowers the rise afterwards from {kw(plain.mean_rebound_kw ?? 0)} to {kw(p.mean_rebound_kw ?? 0)}. The fixed list covers {pct(fixed.gap_reduction_share, 1)} with {pct(fixed.delivered_kwh / p.delivered_kwh - 1)} more energy from the batteries.{" "}
        {sp && sn && <>When the operator also cuts lines in turn, managing the refill did not help: {pct(sp.gap_reduction_share, 1)} with it, {pct(sn.gap_reduction_share, 1)} without, and the rise afterwards was {kw(sp.mean_rebound_kw ?? 0)} against {kw(sn.mean_rebound_kw ?? 0)}. </>}It also needs a function that no inverter maker has agreed to provide.</p>
      {fixed.jain > p.jain && <p>A fixed list was more even than our planner, {num(fixed.jain, 2)} against {num(p.jain, 2)}, and cost less backup, {num(fixed.harm_home_hours, 1)} home-hours against {num(p.harm_home_hours, 1)}. It also went past the depth limit {int(fixed.starts_over_event_depth)} times against {int(p.starts_over_event_depth)}, and its refill rose higher. We show only that rotation is more even than a random draw.</p>}
      {p.new_peak_day_share !== null && sp?.new_peak_day_share != null && <p>The refill can also raise the evening's highest demand. It did so on {pct(p.new_peak_day_share, 1)} of event days, and on {pct(sp.new_peak_day_share, 1)} when the operator also cuts lines in turn. With such cuts the gain in the shortage is {num(sp.gap_reduction_kwh_per_season.mean, 1)} kWh in four weeks, and the interval ({num(sp.gap_reduction_kwh_per_season.low, 1)} to {num(sp.gap_reduction_kwh_per_season.high, 1)}) includes zero.</p>}
    </div>
  );
}

function SurveyNote({ cases }: { cases: NonNullable<EvidenceView["sensitivity"]>["cases"] }) {
  const circuit = cases["Real circuit load 30% above the survey"], monitor = cases["Monitor reads 10 points too high"];
  if (!circuit || !monitor) return null;
  return <p className="v-after">The survey of the circuit protects families more than the battery reading does. If circuits draw 30% more than the survey says, {pct(circuit.reserve_breach_rate, 1)} of starts go below the reserve, which would fail our 1% mark. A monitor that reads 10 points too high gives {pct(monitor.reserve_breach_rate, 1)}. A pilot should measure circuits first.</p>;
}

function Conditions({ c, seeds }: { c: NonNullable<EvidenceView["conditions"]>["conditions"]; seeds: [number, number, number] }) {
  const table = (head: string, cols: string[], rows: [string, string[]][]) => (
    <table className="v-table"><thead><tr><th scope="col">{head}</th>{cols.map((x) => <th key={x} scope="col" className="n">{x}</th>)}</tr></thead><tbody>{rows.map(([k, v]) => <tr key={k}><th scope="row">{k}</th>{v.map((x, i) => <td key={i} className="n">{x}</td>)}</tr>)}</tbody></table>
  );
  return (
    <section className="v-sec" id="conditions" aria-labelledby="cond-h">
      <div className="v-sec-h"><div><h2 id="cond-h">When this works well, and when it does not</h2>
        <p>Best when the shortage lasts under two hours, on a street where many homes own a battery. We looked at this after the development runs on the same {int(seeds[2])} neighbourhoods, so treat it as a guide and not as a test.</p></div></div>
      <div className="v-cols three">
        <div className="v-tablewrap" tabIndex={0} role="group" aria-label="By length of the shortage">{table("Shortage lasts", ["Evenings", "Covered"], Object.entries(c.length_of_the_shortage).map(([k, x]) => [k.charAt(0).toUpperCase() + k.slice(1), [int(x.evenings), pct(x.shortage_covered)]]))}</div>
        <div className="v-tablewrap" tabIndex={0} role="group" aria-label="By share of homes with a battery">{table("Homes with an inverter", ["Covered"], Object.entries(c.homes_with_a_battery).map(([k, x]) => [`${pct(Number(k))} of homes`, [pct(x.shortage_covered, 1)]]))}</div>
        <div className="v-tablewrap" tabIndex={0} role="group" aria-label="By battery type">{table("Battery", ["Given each time", "Refill per kWh"], Object.entries(c.battery_type).map(([k, x]) => [k, [`${num(x.kwh_per_start, 2)} kWh`, `${num(x.refill_per_kwh_given, 1)} kWh`]]))}</div>
      </div>
      <p className="v-after">The refill figures follow from efficiencies we assumed. Weak wind explains {pct(c.shortage_due_to_weak_wind)} of the simulated shortage. The rest comes from demand that is higher than the supply plan expected.</p>
    </section>
  );
}

/** Added after the registered test, so it is reported on its own evenings and never mixed with that test's numbers. */
function GridCheck({ e }: { e: Evenings }) {
  const w = e.totals.with_grid_check, b = e.totals.without_grid_check;
  const row = (t: string, f: (x: typeof w) => string, hint?: string) => <tr key={t}><th scope="row">{t}{hint && <small>{hint}</small>}</th><td className="n">{f(b)}</td><td className="n">{f(w)}</td></tr>;
  return (
    <section className="v-sec" id="grid-check" aria-labelledby="grid-h">
      <div className="v-sec-h"><div><h2 id="grid-h">What we added after the test: a check for each phase</h2>
        <p>The engine looked at the transformer as a whole, so a refill could overload one phase without anyone noticing. The product now holds such homes back. This was measured on {int(e.population)} evenings on which the forecast asked for an event, from {int(e.evenings)} random starts. It is an exploration, not a registered test, and the results above were made without it.</p></div></div>
      <div className="v-tablewrap" tabIndex={0} role="group" aria-label="The same evenings with and without the grid check">
        <table className="v-table">
          <thead><tr><th scope="col">All {int(e.population)} evenings together</th><th scope="col" className="n">Without the grid check</th><th scope="col" className="n">With it</th></tr></thead>
          <tbody>
            {row("New overload of a phase", (x) => `${int(x.phase_new_over_minutes)} minutes`)}
            {row("An overloaded phase made heavier", (x) => `${int(x.phase_worse_minutes)} minutes`)}
            {row("Homes asked, homes that took part", (x) => `${int(x.asked)}, ${int(x.started)}`)}
            {row("Energy given", (x) => kwh(x.delivered_kwh))}
            {row("Shortage cut", (x) => kwh(x.shortage_cut_kwh), "Refill counted")}
            {row("Combined programme net", (x) => inrPaise(x.combined_net_inr), "Illustrative prices")}
          </tbody>
        </table>
      </div>
      <p className="v-after">The check costs {pct(1 - w.delivered_kwh / b.delivered_kwh)} of the energy and {pct(1 - w.shortage_cut_kwh / b.shortage_cut_kwh)} of the shortage cut. It does not remove every overload, because it works from a forecast, and the phases are assumed. The loss of money is smaller only because fewer homes take part.</p>
    </section>
  );
}

function Correction({ c }: { c: NonNullable<EvidenceView["circuit_limit"]> }) {
  const { old, corrected_same_target: same, current } = c.rows;
  return (
    <section className="v-sec" id="correction" aria-labelledby="corr-h">
      <div className="v-sec-h"><div><h2 id="corr-h">A mistake we found and corrected</h2>
        <p>Our earlier engine let a battery offset the whole home. A real inverter feeds only its own circuit. {int(old!.events_above_the_backed_up_load)} of {int(old!.events)} earlier events were physically impossible, and they overstated the energy {num(c.old_overstatement_factor, 1)} times.</p></div></div>
      <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Before and after the correction">
        <table className="v-table">
          <thead><tr><th scope="col">Version of the limit</th><th scope="col" className="n">Events</th><th scope="col" className="n">Energy delivered</th><th scope="col" className="n">Each event</th><th scope="col" className="n">Impossible events</th></tr></thead>
          <tbody>{([["Whole home, wrong", old], ["Inverter circuit, same request", same], ["Inverter circuit, request sized to match", current]] as const).map(([t, r]) => r && <tr key={t}><th scope="row">{t}</th><td className="n">{int(r.events)}</td><td className="n">{num(r.delivered_kwh, 2)} kWh</td><td className="n">{num(r.kwh_per_event, 2)} kWh</td><td className="n">{int(r.events_above_the_backed_up_load)}</td></tr>)}</tbody>
        </table>
      </div>
      <p className="v-after">{c.label} Older results on this site were not re-run and still carry the earlier assumption.</p>
    </section>
  );
}
