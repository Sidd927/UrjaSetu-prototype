import { Link } from "../../router";
import type { EventData, Evenings, ForecastView, Overview } from "../api";
import { TimeChart } from "../charts";
import { EVENINGS, EveningTable, HowChosen, useEvenings } from "../Evenings";
import { int, kw, kwh, needText, num, openText, pct, plural, shortDay } from "../format";
import { HeldBackList, PhaseForecast, PHASES_EXPLAINED, phaseTitle } from "../Phases";
import { useVpp, useView } from "../store";
import { mapState, Street, StreetLegend, TransformerTable, type HomeState } from "../Street";
import { Facts, PageHead, Section, Show, TodaysEvent } from "../ui";
import { EstopNote } from "./EventPlan";

export function Neighbourhood() {
  const { event, meta, estop } = useVpp();
  const evenings = useEvenings();
  const view = useView<Overview>("/overview");
  const fc = useView<ForecastView>("/forecast");
  return (
    <>
      <PageHead title="Neighbourhood this evening">
        <p>This page shows the view at 16:00. {meta?.scripted_day ?? ""} Fourteen earlier days were simulated with the same engine, before the grid check was added, so homes already have a history.</p>
      </PageHead>
      {estop && <EstopNote />}
      <Show of={view} what="the neighbourhood">{(d) => {
        const single = d.transformers.length === 1;
        const n = d.need, o = d.outlook, grid = event && event.state !== "cancelled" ? event.grid : o?.grid ?? null;
        return (
          <>
            <Section id="outlook" title={n.needed ? `${n.drivers.includes("supply gap") ? "Short" : "Transformer over its rating"} from ${n.start} to ${n.end}` : fc.data?.need_high.needed ? `The forecast asks for no event, unless demand runs high` : "The forecast asks for no event"}
              lede={n.needed ? <>The forecast shows demand passing {n.drivers.includes("supply gap") ? "the power available" : "a transformer's rating"}{n.drivers.length > 1 ? " and the transformer's rating" : ""}, by {kwh(n.requested_kwh)} in all.</> : <>The middle forecast shows no shortage large enough to plan for. {fc.data?.need_high.needed ? `If demand runs high: ${needText(fc.data.need_high)}, between ${fc.data.need_high.start} and ${fc.data.need_high.end}.` : "Demand can still run higher."}{fc.data && meta?.scenario === "n40" && evenings?.quiet ? quietRecord(evenings.quiet[fc.data.need_high.needed ? "high_end_short" : "high_end_clear"]) : ""} You can plan an event {fc.data?.need_high.needed ? "for that case, or " : ""}with your own window.</>}
              aside={<TodaysEvent />}>
              <WhatToDo o={o} event={event} />
              <Show of={fc} what="the forecast">{(f) => (<>
                {n.needed && f.wind.gap_kwh > 0.05 && f.wind.forecast_kw < 0.8 * f.wind.average_kw && <p className="v-next"><b>Why tonight.</b> Wind is expected to bring {kw(f.wind.forecast_kw)}, against {kw(f.wind.average_kw)} on an average evening, and rooftop solar is nearly gone. With average wind {f.wind.gap_kwh_with_average_wind < 0.05 ? "the supply gap would not be there" : <>the supply gap would be {kwh(f.wind.gap_kwh_with_average_wind)}, not {kwh(f.wind.gap_kwh)}</>}.</p>}
                <TimeChart title="Expected demand against power available" note="Middle forecast from noon. The forecast page shows its likely range and past errors."
                  from={48} to={96} min={0} series={[
                    { key: "d", label: "Expected demand", values: f.demand.p50, tone: "with" },
                    { key: "s", label: "Power available, including solar", values: f.supply, tone: "supply" },
                  ]} window={n.needed ? [n.start_block!, n.end_block!] : undefined} windowLabel="Short" shade={{ above: "d", of: "s", label: "Expected shortage" }} />
              </>)}</Show>
            </Section>

            <Section id="street" title={single ? "Forty homes on one transformer" : `${int(d.homes)} homes on ${d.transformers.length} transformers`}
              lede={<>{plural(d.inverter_homes, "home")} {d.inverter_homes === 1 ? "has" : "have"} an inverter battery and {int(d.enrolled)} joined the programme. For this evening's window, {int(d.eligible)} pass every check.</>}>
              {single && (
                <div className="v-panel">
                  <Street label="Homes on the transformer." homes={d.homes_map.map((h) => ({ id: h.id, state: mapState(h, event?.replies) }))} />
                  <StreetLegend states={(["grid", "chosen", "declined", "outside"] as HomeState[]).filter((s) => d.homes_map.some((h) => mapState(h, event?.replies) === s))} />
                </div>
              )}
              <Facts items={[
                { label: "Can shift this evening", value: kw(d.flexible_kw), hint: "All homes that pass, at the same moment" },
                { label: "Energy they can give", value: kwh(d.flexible_kwh), hint: "Before each reserve is reached" },
                { label: "Usable size of enrolled batteries", value: kwh(d.battery_kwh, 0), hint: "When full. Most of it stays as backup" },
                { label: "Rooftop solar on these lines", value: `${num(d.local_solar_kwp, 0)} kWp`, hint: "Nearly nothing by the time of an evening shortage" },
              ]} />
              <TransformerTable rows={d.transformers} />
            </Section>

            {grid && (
              <Section id="phases" title={phaseTitle(grid)} lede={<>{grid.phases_checked ? <>{PHASES_EXPLAINED} </> : null}{grid.summary}</>}>
                <PhaseForecast g={grid} />
                <HeldBackList g={grid} single={single} />
                <p className="v-after">Reserves come first and are not the reason here: every battery keeps at least half its charge, or more if the family asks. The grid check looks at the refill after the event. {grid.phases_checked ? <>Which phase each home is on is assumed, because no real street's wiring was available. The forecast treats the high end of demand as the case to be safe in.</> : null}</p>
              </Section>
            )}

            {meta?.scenario === "n40" && evenings && <Typical e={evenings} />}

            <Section title="Events in the last fourteen days" lede="These decide who has rested and who has been asked too often. They ran without the grid check, which is newer, so more homes were asked than would be now.">
              {d.past_events.length === 0 ? <p>No events so far.</p> : (
                <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Earlier events">
                  <table className="v-table">
                    <thead><tr><th scope="col">Day</th><th scope="col">Window</th><th scope="col">Why</th><th scope="col" className="n">Asked</th><th scope="col" className="n">Took part</th><th scope="col" className="n">Requested</th><th scope="col" className="n">Delivered</th></tr></thead>
                    <tbody>{d.past_events.map((p) => (
                      <tr key={p.day}><th scope="row">{shortDay(p.date)}</th><td>{p.window.join(" to ")}</td><td>{p.drivers.join(", ")}</td><td className="n">{p.asked}</td><td className="n">{p.took_part} ({pct(p.asked ? p.took_part / p.asked : null)})</td><td className="n">{kwh(p.requested_kwh)}</td><td className="n">{kwh(p.delivered_kwh)}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
              )}
              <p className="v-after">See <Link to="/fleet">every home</Link> or <Link to="/forecast">how the forecast is made</Link>.</p>
            </Section>
          </>
        );
      }}</Show>
    </>
  );
}

/** How often evenings with this kind of forecast ran short all the same. Counted at 40 homes only. */
const quietRecord = (q: { evenings: number; short: number }) => ` In our runs, ${int(q.short)} of ${int(q.evenings)} evenings with such a forecast ran short all the same.`;

/** One sentence on the next move, and it moves with the evening: before a plan, before the calls, before the start, after it. */
function WhatToDo({ o, event }: { o: Overview["outlook"]; event: EventData | null }) {
  const live = event && event.state !== "cancelled" ? event : null;
  if (live?.state === "dispatched" || live?.state === "settled") return <p className="v-next"><b>What to do.</b> The evening has run. <Link to="/dispatch">See what each home gave</Link> and what was still short{live.state === "dispatched" ? ", then settle the event" : ""}.</p>;
  if (live) {
    const chosen = live.decisions.filter((d) => d.status === "selected"), yes = chosen.filter((d) => live.replies[d.id] === "accepted");
    if (chosen.length === 0) return <p className="v-next short"><b>What to do.</b> Nobody can be asked for this event. {openText(live.still_short)} You can also cancel the plan and try another window.</p>;
    if (live.state === "planned") return <p className="v-next short"><b>What to do.</b> The plan is ready. Ask {chosen.length === 1 ? "the one home" : `the ${int(chosen.length)} homes`} next. {openText(live.still_short)}</p>;
    const kept = yes.reduce((s, d) => s + (d.slot?.planned_kwh ?? 0), 0);
    return <p className="v-next short"><b>What to do.</b> {int(yes.length)} of {plural(chosen.length, "home")} said yes, for about {kwh(kept, 2)}. {openText(live.open_after_answers ?? live.still_short)}</p>;
  }
  if (!o) return null;
  const held = o.grid?.held_back.length ?? 0, idle = o.eligible - held;
  if (o.asked) return <p className="v-next short"><b>What to do.</b> Asking {plural(o.asked, "home")} should bring about {kwh(o.expected_kwh)}. {openText(o.still_short)}{held > 0 ? <> {plural(held, "more home")} could help, but the refill would load the grid where it may already be full.</> : null}</p>;
  return <p className="v-next short"><b>What to do.</b> {o.eligible === 0 ? "No home passes every check for this window" : held === 0 ? "The homes that pass could cover too little of this request" : idle > 0 ? `The grid check holds back ${plural(held, "home")}, and the other ${int(idle)} could cover too little of this request` : `The grid check holds back ${held === 1 ? "the one home that passes" : `all ${int(held)} homes that pass`}`}. {openText(o.still_short)}</p>;
}

/** Says which of the three evenings is open, and how it compares. A single good evening would mislead. */
function Typical({ e }: { e: Evenings }) {
  const { meta, reset, busy } = useVpp();
  if (!meta) return null;
  const open = EVENINGS.find((k) => e.chosen[k].row.seed === meta.seed);
  return (
    <Section id="evenings" title={open ? `This is the ${open} evening` : "This evening is not one of the three we compare"} lede={open === "typical" ? "It is the one closest to the middle of the evenings we ran, so expect results of this size." : open === "favourable" ? "Most evenings go less well than this one. Do not judge the idea by it alone." : open === "adverse" ? "It shows the event doing more harm than good to the shortage. Such evenings are rare in our runs, but they happen." : undefined}>
      <EveningTable e={e} open={(k) => (k === open ? "Open now" : <button type="button" className="v-link" disabled={busy !== null} onClick={() => void reset("n40", e.chosen[k].row.seed)}>Open the {k} evening</button>)} />
      <HowChosen e={e} />
      <p className="v-after"><Link to="/scenarios">Compare the three in full</Link>.</p>
    </Section>
  );
}
