import { useEffect, useState } from "react";
import { get, type Evenings, type ScaleRow } from "../api";
import { EveningTable, HowChosen } from "../Evenings";
import { int, kw, kwh, num, pct } from "../format";
import { useVpp } from "../store";
import { Loading, Maturity, PageHead, Section } from "../ui";

export function Scale() {
  const { meta, reset, busy } = useVpp();
  const [s, set] = useState<{ rows: ScaleRow[] | null; error: string | null; seed: number | null }>({ rows: null, error: null, seed: null });
  const [tries, again] = useState(0);
  const seed = meta?.seed ?? null;
  useEffect(() => {
    if (seed === null) return;
    let live = true;
    get<ScaleRow[]>("/scenarios").then((rows) => live && set({ rows, error: null, seed })).catch((e: Error) => live && set({ rows: null, error: e.message, seed }));
    return () => { live = false; };
  }, [seed, tries]);
  const rows = s.rows;
  const n = (r: ScaleRow, k: string) => r[k] as number | undefined;
  const line = (name: string, f: (r: ScaleRow) => string, hint?: string) => (
    <tr key={name}><th scope="row">{name}{hint && <small>{hint}</small>}</th>{rows?.map((r) => <td key={r.key} className="n">{r.needed || !f(r).includes("unknown") ? f(r) : "no event"}</td>)}</tr>
  );
  return (
    <>
      <PageHead title="Three evenings, three sizes"><p>First the same street on an ordinary, a good and a bad evening. Then the open evening at 40, 400 and 2,000 homes. All of it is simulated.</p></PageHead>
      <ThreeEvenings />
      {s.error ? <div className="v-alert" role="alert"><p>{s.error}</p><button type="button" className="v-btn ghost" onClick={() => again((t) => t + 1)}>Try again</button></div>
        : !rows ? <Loading what="three neighbourhoods. The largest takes about five seconds" /> : (
          <>
            <Section id="sizes" title="From 40 homes to 2,000" lede="The same hot evening, planned and run at three sizes with the same code and the same seed. The two larger sizes repeat the same kind of street, so they test the software and the arithmetic, not a real network.">
              <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Three neighbourhood sizes">
                <table className="v-table">
                  <thead><tr><th scope="col">What</th>{rows.map((r) => <th key={r.key} scope="col" className="n">{int(r.homes)} homes<small>{r.transformers === 1 ? "one transformer" : `${r.transformers} transformers`}</small></th>)}</tr></thead>
                  <tbody>
                    {line("Event window", (r) => (Array.isArray(r.window) ? r.window.join(" to ") : "unknown"))}
                    {line("Homes in the programme", (r) => int(n(r, "enrolled")))}
                    {line("Homes that pass every check on the battery", (r) => int(n(r, "eligible")))}
                    {line("Held back by the grid check", (r) => int(n(r, "held_back")), "Phases are checked at 40 homes only. Larger sizes check transformer totals")}
                    {line("Asked, and took part", (r) => `${int(n(r, "asked"))}, ${int(n(r, "took_part"))}`)}
                    {line("Energy requested", (r) => kwh(n(r, "requested_kwh")))}
                    {line("Energy delivered", (r) => `${kwh(n(r, "delivered_kwh"), 2)} (${pct(n(r, "delivered_share"))})`)}
                    {line("Highest demand, before and after", (r) => `${num(n(r, "peak_kw_without"))} to ${kw(n(r, "peak_kw_with"))}`)}
                    {line("Evening shortage, before and after", (r) => `${num(n(r, "gap_kwh_without"))} to ${kwh(n(r, "gap_kwh_with"))}`)}
                    {line("Minutes short by more than 2%, before and after", (r) => `${int(n(r, "gap_minutes_without"))} to ${int(n(r, "gap_minutes_with"))}`, "The refill can make a shortage smaller and longer")}
                    {line("Minutes over a transformer rating", (r) => `${int(n(r, "overload_minutes_without"))} to ${int(n(r, "overload_minutes_with"))}`, "All transformers added together, three phases as one")}
                    {line("Largest rise during the refill", (r) => kw(n(r, "rebound_kw_max")))}
                    {line("Homes taken below their reserve", (r) => int(n(r, "reserve_breaches")), "The reading or the survey was wrong in these homes")}
                    {line("Time to make the forecast", (r) => `${num(n(r, "forecast_s"), 1)} s`, "On this computer")}
                    {line("Time to plan and run the evening", (r) => `${num(n(r, "plan_and_run_s"), 2)} s`, "On this computer")}
                  </tbody>
                </table>
              </div>
              <div className="v-acts v-gap">{meta?.scenarios.map((x) => <button key={x.key} type="button" className="v-btn ghost" disabled={busy !== null || meta.scenario === x.key} onClick={() => void reset(x.key, meta.seed)}>{meta.scenario === x.key ? `${int(x.homes)} homes is open now` : `Open the ${int(x.homes)}-home neighbourhood`}</button>)}</div>
              <p className="v-after">Opening another size starts a fresh demo and clears the current event.</p>
            </Section>
            <Section title="What these sizes do and do not show">
              <div className="v-tablewrap" tabIndex={0} role="group" aria-label="What has been shown at each size">
                <table className="v-table roomy">
                  <thead><tr><th scope="col">Question</th><th scope="col">Status</th><th scope="col">Detail</th></tr></thead>
                  <tbody>
                    <tr><th scope="row">Does the software keep up?</th><td><Maturity is="IMPLEMENTED AND TESTED" /></td><td>Yes, up to 2,000 homes on one laptop. Larger numbers were not tried</td></tr>
                    <tr><th scope="row">Is the plan electrically possible?</th><td><Maturity is="SIMULATED ONLY" /></td><td>Inside our model: one 63 kVA transformer solved phase by phase, and 4 or 20 transformers on one 11 kV line solved as balanced loads. Wire sizes and distances are assumed</td></tr>
                    <tr><th scope="row">Do the homes match real ones?</th><td><Maturity is="UNKNOWN" /></td><td>No real load, battery or outage data is used anywhere</td></tr>
                    <tr><th scope="row">Would a real feeder respond this way?</th><td><Maturity is="UNKNOWN" /></td><td>Nothing has been tested on a bench, in a home or on a line</td></tr>
                  </tbody>
                </table>
              </div>
            </Section>
          </>
        )}
    </>
  );
}

function ThreeEvenings() {
  const { meta, reset, busy } = useVpp();
  const [s, set] = useState<{ e: Evenings | null; error: string | null }>({ e: null, error: null });
  const [tries, again] = useState(0);
  useEffect(() => { let live = true; get<Evenings>("/evenings").then((e) => live && set({ e, error: null })).catch((x: Error) => live && set({ e: null, error: x.message })); return () => { live = false; }; }, [tries]);
  if (s.error) return <div className="v-alert" role="alert"><p>{s.error}</p><button type="button" className="v-btn ghost" onClick={() => again((t) => t + 1)}>Try again</button></div>;
  if (!s.e) return <Loading what="the three evenings" />;
  const e = s.e, w = e.totals.with_grid_check, b = e.totals.without_grid_check;
  return (
    <Section id="evenings" title="Typical, favourable and adverse" lede="The demo opens with the typical evening. The other two are here so that nobody has to guess how far it can swing.">
      <EveningTable e={e} full open={(k) => (meta?.scenario === "n40" && meta.seed === e.chosen[k].row.seed ? "Open now" : <button type="button" className="v-link" disabled={busy !== null || !meta} onClick={() => void reset("n40", e.chosen[k].row.seed)}>Open the {k} evening</button>)} />
      <HowChosen e={e} />
      <div className="v-prose v-gap">
        <p><b>How often it goes nowhere.</b> On {int(e.nobody_started)} of the {int(e.population)} evenings no home started: the grid check refused {int(e.refused_by_grid_check)} of them, and on the others the homes said no, did not answer, were stopped, or none fitted the request. On {int(e.made_worse)} the shortage grew.</p>
        <p><b>What the grid check costs and what it prevents.</b> Over the same {int(e.population)} evenings it asked {int(w.asked)} homes instead of {int(b.asked)} and gave {kwh(w.delivered_kwh)} instead of {kwh(b.delivered_kwh)}. It cut new phase overload from {int(b.phase_new_over_minutes)} to {int(w.phase_new_over_minutes)} minutes, and minutes in which an overloaded phase got heavier from {int(b.phase_worse_minutes)} to {int(w.phase_worse_minutes)}. It does not bring them to zero: a phase can carry more than the high end of its forecast, and the check leaves out changes under half a percent.</p>
      </div>
    </Section>
  );
}
