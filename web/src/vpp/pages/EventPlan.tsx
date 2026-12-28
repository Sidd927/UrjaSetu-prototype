import { useMemo, useState } from "react";
import { Link } from "../../router";
import type { Decision, EventData, FleetView, ForecastView, Overview, Rule } from "../api";
import { Bars, TimeChart } from "../charts";
import { apart, clock, homeName, int, kw, kwh, num, openText, pct, plural, statusText, UNKNOWN } from "../format";
import { useEvenings } from "../Evenings";
import { HeldBackList, PhaseForecast, PHASES_EXPLAINED } from "../Phases";
import { useVpp, useView } from "../store";
import { Facts, Go, PageHead, Section, Show, Step, Tag } from "../ui";

const RULES: [Rule, string, string][] = [
  ["forecast", "Forecast-led rotation", "Homes that have rested longest first, matched to the shape of the shortage"],
  ["fair", "Rotation only", "Homes that have rested longest first"],
  ["random", "Random eligible homes", "A draw among homes that pass the checks"],
  ["fixed", "Fixed list", "The same homes each time, for comparison"],
];

export function EventPlan() {
  const { event, estop } = useVpp();
  const live = event && event.state !== "cancelled" ? event : null;
  return (
    <>
      <PageHead title={live ? "Event plan" : "Plan an event"}>
        <p>{live ? (live.state === "planned" ? "Check the plan before any home is asked. Nothing has been sent." : "The plan as it stood when the homes were asked.") : "Start from the forecast, or set your own window and target."}</p>
      </PageHead>
      {estop && <EstopNote />}
      {event?.state === "cancelled" && <p className="v-note">Event {event.id} was cancelled. You can plan another.</p>}
      {live ? <Plan e={live} /> : <Create />}
    </>
  );
}

export function EstopNote() {
  return <div className="v-alert" role="alert"><p>The emergency stop is on. No event can be planned or run until it is cleared.</p><Step kind="estop" path="/emergency-stop" body={{ active: false }} ghost>Clear the emergency stop</Step></div>;
}

function Create() {
  const view = useView<Overview>("/overview");
  const needHigh = useView<ForecastView>("/forecast").data?.need_high;
  const { estop, meta } = useVpp();
  const record = useEvenings()?.high_demand;
  const [rule, setRule] = useState<Rule>("forecast");
  const [own, setOwn] = useState(false);
  const [high, setHigh] = useState(false);
  const [rebound, setRebound] = useState(true);
  const [start, setStart] = useState(76), [minutes, setMinutes] = useState(90), [target, setTarget] = useState("3");
  const [operator, setOperator] = useState("Demo operator"), [note, setNote] = useState("");
  const kwTarget = Number(target);
  const bad = own && !(Number.isFinite(kwTarget) && kwTarget > 0);
  const body = { operator, note, rule, rebound_aware: rebound, quantile: high && !own ? "p90" : "p50", ...(own ? { start_block: start, minutes, target_kw: kwTarget } : {}) };
  return (
    <Section id="create" title="What should the homes cover?">
      <Show of={view} what="this evening's need">{(d) => (
        <form className="v-form" onSubmit={(e) => e.preventDefault()}>
          <fieldset>
            <legend>Request</legend>
            <label className="v-choice"><input type="radio" name="src" checked={!own} onChange={() => setOwn(false)} /><span><b>Use the forecast</b>{d.need.needed ? `${kwh(d.need.requested_kwh)} between ${d.need.start} and ${d.need.end}` : "The middle forecast shows no shortage large enough to plan for"}</span></label>
            {!own && needHigh?.needed && <label className="v-choice sub"><input type="checkbox" checked={high} onChange={(e) => setHigh(e.target.checked)} /><span><b>Plan for the high end of the range</b>{kwh(needHigh.requested_kwh)} between {needHigh.start} and {needHigh.end}, in case demand runs above the middle forecast</span></label>}
            {!own && high && !d.need.needed && meta?.scenario === "n40" && record && <p className="v-hint">In our runs this was tried on {int(record.evenings)} evenings with such a forecast. {int(record.short)} ran short, and the events covered {pct(record.shortage_cut_kwh / record.shortage_kwh)} of what was missing. On {int(record.shortage_grew.length)} the shortage grew: part of it came after the event and met the refill. On the other {int(record.not_short.evenings)} no more than 0.1 kWh was missing, and {int(record.not_short.asked)} requests went out for next to nothing.</p>}
            <label className="v-choice"><input type="radio" name="src" checked={own} onChange={() => setOwn(true)} /><span><b>Set my own window and target</b>For a request from the DISCOM's control room</span></label>
            {own && (
              <div className="v-inline">
                <label>Start<select value={start} onChange={(e) => setStart(Number(e.target.value))}>{Array.from({ length: 17 }, (_, i) => 72 + i).map((b) => <option key={b} value={b}>{clock(b)}</option>)}</select></label>
                <label>Length<select value={minutes} onChange={(e) => setMinutes(Number(e.target.value))}>{[30, 45, 60, 75, 90, 105, 120].map((m) => <option key={m} value={m}>{m} minutes</option>)}</select></label>
                <label>Target, kW<input type="number" min={0.1} step={0.1} inputMode="decimal" value={target} aria-invalid={bad} onChange={(e) => setTarget(e.target.value)} /></label>
              </div>
            )}
            {bad && <p className="v-field-err" role="alert">Give a target above zero.</p>}
          </fieldset>
          <fieldset>
            <legend>How homes are chosen</legend>
            {RULES.map(([k, t, x]) => <label key={k} className="v-choice"><input type="radio" name="rule" checked={rule === k} onChange={() => setRule(k)} /><span><b>{t}</b>{x}</span></label>)}
          </fieldset>
          <fieldset>
            <legend>After the event</legend>
            <label className="v-choice"><input type="checkbox" checked={rebound} onChange={(e) => setRebound(e.target.checked)} /><span><b>Spread out the refill</b>Homes whose inverter allows it wait, for two hours at most. All others start to refill when they reconnect</span></label>
            <div className="v-inline">
              <label className="name">Operator name<input type="text" maxLength={60} value={operator} onChange={(e) => setOperator(e.target.value)} /></label>
              <label className="wide">Note for the record<input type="text" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></label>
            </div>
            <p className="v-hint">The name is stored as typed. This demo has no login.</p>
          </fieldset>
          <Step kind="create" path="/event" body={body} disabled={estop || bad || (!own && !(high ? needHigh?.needed : d.need.needed))}>Create the event</Step>
        </form>
      )}</Show>
    </Section>
  );
}

/** What the plan leaves open, and after the answers what those leave open: first what to do about it, then why. */
export function StaysOpen({ e }: { e: EventData }) {
  const answers = e.open_after_answers, o = answers ?? e.still_short, todo = openText(o), over = e.state === "dispatched" || e.state === "settled";
  if (!todo) return null;
  const why = missingWhy(e), even = e.short_even_if_all_say_yes.kwh, all = `About ${kwh(o.kwh)} of the ${o.typed ? "target" : "request"} stays open`;
  const cause = e.summary.selected === 0 ? `${all}${why.includes(" because ") ? `: ${why}.` : `, because ${why}.`}`
    : !answers ? `${all}. ${even > 0.05 ? `${kwh(even)} of it stays open even if every chosen home says yes: ${why}. The rest allows for refusals and faults.` : "This allows for refusals and faults."}`
      : even <= 0.05 ? `${all}. A yes from every chosen home would have covered it.`
        : o.kwh - even > 0.05 ? `${all}. ${kwh(even)} of it would have stayed open even if every chosen home had said yes: ${why}.` : `${all}. No answer could have closed it: ${why}.`;
  return (
    <>
      <p className="v-next short"><b>{over ? "What the answers left open, before the event ran." : answers ? "What stays open after the answers." : "What stays open."}</b> {todo}</p>
      {o.kwh > 0.05 && <p className="v-next short"><b>Why.</b> {cause}</p>}
    </>
  );
}

function Plan({ e }: { e: EventData }) {
  const s = e.summary, n = e.need;
  const planned = e.state === "planned";
  const same = new Set(e.alternatives.map((a) => `${a.selected} ${a.planned_kwh.toFixed(2)}`)).size === 1;
  const fx = e.effect, hi = fx.high, bad = fx.worse ? fx : hi?.worse ? hi : null;
  const cover = s.requested_kwh ? 1 - e.still_short.kwh / s.requested_kwh : 0; // each home counted on its own transformer
  const held = s.held_back ?? 0, nobody = s.selected === 0;
  return (
    <>
      <Section id="create" title={`${n.start} to ${n.end}, ${kwh(s.requested_kwh)} requested`} lede={<>{e.source !== "forecast" ? "Request typed by the operator" : e.quantile === "p90" ? "Request taken from the high end of the forecast, in case demand runs high" : "Request taken from the forecast"}. Homes chosen by {e.rule_label.toLowerCase()}. Planned by {e.operator}{e.note ? `, who noted: ${e.note}` : ""}.</>}
        aside={planned ? <div className="v-acts">{!nobody && <Go to="/dispatch">Go to dispatch</Go>}<Step kind="cancel" path="/event/cancel" ghost>Cancel the event</Step></div> : <Go to={e.state === "settled" ? "/settlement" : "/dispatch"}>Go to {e.state === "settled" ? "settlement" : "dispatch"}</Go>}>
        <Facts items={[
          { label: "Homes to ask", value: int(s.selected), hint: `${int(s.eligible)} passed every home check, of ${int(s.enrolled)} in the programme${held ? `. The grid check held back ${int(held)}` : ""}` },
          { label: "Planned", value: kwh(s.planned_kwh), hint: "If every chosen home says yes" },
          { label: "Expected", value: kwh(s.expected_kwh), hint: "After the usual share of refusals and faults" },
          { label: "Expected to cover", value: pct(Math.min(1, cover)), hint: "Of the energy requested" },
        ]} />
        {nobody && <div className="v-alert" role="alert"><p><b>Nobody can be asked for this event.</b> {e.grid?.status === "refused" ? e.grid.summary : "No home that passes the checks fits this request."}</p></div>}
        {bad && planned && <div className="v-alert" role="alert"><p><b>This event is expected to make the evening worse{bad === fx ? "" : " if demand runs high"}.</b> The batteries refill while power is still short, so the shortage would go from {kwh(bad.short_kwh_without)} to {kwh(bad.short_kwh_with)}. Try a window that ends later.</p></div>}
        <StaysOpen e={e} />
        {!bad && !nobody && <p className="v-next"><b>With the refill counted.</b> The batteries are expected to take back {kwh(fx.refill_kwh)} by midnight. {hi ? <>If demand runs high as forecast, the evening's shortage goes from {kwh(hi.short_kwh_without)} to {kwh(hi.short_kwh_with)}. {fx.short_kwh_without < 0.05 ? "By the middle forecast there is nothing to relieve." : <>By the middle forecast it goes from {kwh(fx.short_kwh_without)} to {kwh(fx.short_kwh_with)}.</>} <b>It can also make the evening worse,</b> when the shortage comes after the event and meets the refill. This forecast cannot rule that out.</> : fx.short_kwh_without < 0.05 ? "The forecast shows no shortage of power this evening." : <>Over the whole evening, the forecast shortage goes from {kwh(fx.short_kwh_without)} to {kwh(fx.short_kwh_with)}.</>}</p>}
        <TimeChart title="Request and plan" from={68} to={92} min={0} digits={2} height={250}
          series={[
            { key: "r", label: "Requested", values: e.curves.requested, tone: "without", dash: true, step: true },
            { key: "p", label: "Planned, if all say yes", values: e.curves.planned, tone: "battery", step: true, dash: true },
            { key: "x", label: "Expected", values: e.curves.expected, tone: "battery", step: true, area: true },
          ]} />
      </Section>
      <SafetySection e={e} />
      {e.grid && <GridSection e={e} />}
      <Homes e={e} />
      <Section title="Would another way of choosing do better?" lede={same || nobody ? undefined : "The same request, planned four ways. Nothing here has been run."}>
        {nobody ? <p>No. Whatever the order, the checks leave nobody to ask.</p> : same ? <p>No. All four ways ask the same number of homes for the same energy this evening, because the request needs nearly every home that the checks leave. More homes would help; a different order would not.</p> : (
        <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Alternative plans">
          <table className="v-table">
            <thead><tr><th scope="col">Way of choosing</th><th scope="col" className="n">Homes in the plan</th><th scope="col" className="n">Planned</th><th scope="col" className="n">Expected</th><th scope="col" className="n">Expected to stay open</th><th scope="col" className="n">Asked again within 7 days</th></tr></thead>
            <tbody>{e.alternatives.map((a) => <tr key={a.rule} className={a.current ? "on" : undefined}><th scope="row">{a.label} {a.current && <Tag tone="good">This plan</Tag>}</th><td className="n">{int(a.selected)}</td><td className="n">{kwh(a.planned_kwh, 2)}</td><td className="n">{kwh(a.expected_kwh, 2)}</td><td className="n">{kwh(a.expected_unserved_kwh, 2)}</td><td className="n">{int(a.asked_again_this_week)}</td></tr>)}</tbody>
          </table>
        </div>)}
      </Section>
    </>
  );
}

/** Two causes that must not be mixed up: too few homes pass at all, and the grid check holds some back. */
export function missingWhy(e: Pick<EventData, "short_even_if_all_say_yes" | "summary" | "grid">): string {
  const grid = Math.min(e.grid?.costs_kwh ?? 0, e.short_even_if_all_say_yes.kwh), rest = e.short_even_if_all_say_yes.kwh - grid, held = e.summary.held_back ?? 0;
  const few = e.summary.selected + held < e.summary.eligible ? "the homes that pass cannot give more in those quarter hours" : "too few homes pass the checks";
  if (grid < 0.05) return few;
  const back = `the grid check held back ${plural(held, "home")}`;
  const tenth = (v: number) => Math.round(v * 10), digits = tenth(rest) + tenth(grid) === tenth(rest + grid) ? 1 : 2; // parts that visibly add up
  return rest < 0.05 ? back : `${kwh(rest, digits)} because ${few}, and ${kwh(grid, digits)} because ${back}`;
}

function SafetySection({ e }: { e: EventData }) {
  const fleet = useView<FleetView>("/fleet");
  const s = e.safety, p = fleet.data?.policy;
  return (
    <Section id="safety" title={s.refused ? `The safety check removed ${plural(s.refused, "home")}` : s.checked === 0 ? "No home was chosen, so there was nothing to check" : s.checked === 1 ? "The safety check passed the one chosen home" : s.checked === 2 ? "The safety check passed both chosen homes" : `The safety check passed all ${int(s.checked)} chosen homes`}
      lede={<>It runs {s.rules_per_home} rules on every chosen home, from the raw readings, in code the planner does not share. The same check runs again on a new reading at the moment each home starts, so a home that passes here can still be stopped then.</>}>
      <div className="v-cols">
        <Bars title="Why homes were left out" unit={(v) => (v === 1 ? "home" : "homes")} digits={0} note="The first reason found for each home. The table below gives it in full." rows={e.excluded_by_reason.map((x) => ({ label: x.label, value: x.count }))} />
        {p && (
          <div className="v-limits">
            <h3>Limits that applied</h3>
            <dl>
              <div><dt>Charge kept in reserve</dt><dd>{pct(p.min_floor_soc)} or more</dd></div>
              <div><dt>Backup left after the event</dt><dd>{int(p.min_backup_hours)} hours for the whole inverter circuit</dd></div>
              <div><dt>Allowance for a late switch back</dt><dd>{int(p.late_return_minutes)} minutes</dd></div>
              <div><dt>Oldest reading accepted</dt><dd>{int(p.max_reading_age_min)} minutes</dd></div>
              <div><dt>Battery temperature</dt><dd>{int(p.min_temp_c)} to {int(p.max_temp_c)} °C</dd></div>
              <div><dt>Length of one event</dt><dd>{int(p.min_event_minutes)} to {int(p.max_event_minutes)} minutes</dd></div>
              <div><dt>Events per home</dt><dd>{int(p.max_events_per_day)} a day, {int(p.max_events_per_week)} a week</dd></div>
              <div><dt>Highest accepted chance of a power cut</dt><dd>{pct(p.max_outage_risk)} in the next 4 hours</dd></div>
            </dl>
            <p className="v-hint">These are our own cautious choices, not a published standard. <Link to="/platform">Where each comes from</Link></p>
          </div>
        )}
      </div>
    </Section>
  );
}

/** What the plan would do to each phase, before anyone approves it. The refill decides this, not the event. */
function GridSection({ e }: { e: EventData }) {
  const { meta } = useVpp();
  const high = useEvenings()?.all?.phase_above_high_end;
  const g = e.grid!, single = meta?.scenario === "n40", n = g.held_back.length;
  const title = g.status === "refused" ? "The grid check refused this event" : n ? `The grid check held back ${plural(n, "home")}` : g.checked === 0 ? "No home was chosen, so there was nothing to check" : g.checked === 1 ? "The grid check passed the one home" : g.checked === 2 ? "The grid check passed both homes" : `The grid check passed all ${int(g.checked)} homes`;
  return (
    <Section id="grid" title={title} lede={<>{g.phases_checked ? <>{PHASES_EXPLAINED} </> : null}{g.summary}</>}>
      <PhaseForecast g={g} />
      <HeldBackList g={g} single={single} />
      {g.waits_for_maker.length > 0 && <p className="v-next"><b>Depends on a maker.</b> {plural(g.waits_for_maker.length, "home")} {g.waits_for_maker.length === 1 ? "fits" : "fit"} only because the inverter waits with its refill. No maker has agreed to that function.</p>}
      <p className="v-after">The rule: a home stays out when its refill would push its {g.phases_checked ? "phase or transformer" : "transformer"} over {int(g.limit)}% of the rating, or add more than half a percent of the rating where it is over already. It is tested against the high end of the demand forecast, as if every other home refilled too.{g.phases_checked && high !== undefined ? ` That high end is not a guarantee: in our runs a phase went above it in ${pct(high)} of the quarter hours between 18:00 and 22:00.` : ""} {g.phases_checked ? "The phases are assumed. " : ""}The check runs before approval. It does not steer the refill once the event has run.</p>
    </Section>
  );
}

const PARTS: Record<string, string> = { rotation: "rest since last event", backup: "backup left over", wear: "low battery wear", energy: "energy it can give", quality: "quality of its readings" };
function Homes({ e }: { e: EventData }) {
  const { meta } = useVpp();
  const single = meta?.scenario === "n40";
  const [show, setShow] = useState<"selected" | "excluded">("selected");
  const [all, setAll] = useState(false);
  const groups = useMemo(() => ({ selected: e.decisions.filter((d) => d.status === "selected").sort((a, b) => (b.score ?? 0) - (a.score ?? 0)), excluded: e.decisions.filter((d) => d.status !== "selected").sort((a, b) => Number(b.status === "held_back") - Number(a.status === "held_back")) }), [e]);
  const outside = e.summary.homes! - e.decisions.length;
  const list: Decision[] = groups[show], cut = all ? list : list.slice(0, 40);
  return (
    <Section id="homes" title={`${plural(groups.selected.length, "home")} chosen, ${int(groups.excluded.length)} not`} lede={<>Each home gets a reason it could be told.{show === "selected" ? " The sentence gives the circuit's average load over the whole event, the table gives it for the home's own slot." : ""}{outside > 0 ? ` ${int(outside)} homes outside the programme are not listed.` : ""}</>}>
      <div role="group" aria-label="Show" className="v-seg"><button type="button" aria-pressed={show === "selected"} onClick={() => setShow("selected")}>Chosen <span>{groups.selected.length}</span></button><button type="button" aria-pressed={show === "excluded"} onClick={() => setShow("excluded")}>Not chosen <span>{groups.excluded.length}</span></button></div>
      <div className="v-tablewrap tall" tabIndex={0} role="group" aria-label={show === "selected" ? "Homes chosen" : "Homes not chosen"}>
        <table className="v-table">
          {show === "selected" ? (
            <>
              <thead><tr><th scope="col">Home</th><th scope="col">Slot</th><th scope="col" className="n">Load moved</th><th scope="col" className="n">Energy</th><th scope="col">What sets the limit</th><th scope="col">Charge left, cautious estimate</th><th scope="col" className="wide">Why this home</th></tr></thead>
              <tbody>{cut.map((d) => {
                const best = d.score_parts ? Object.entries(d.score_parts).sort((a, b) => b[1] - a[1])[0] : null;
                return <tr key={d.id}><th scope="row"><Link to={`/fleet?home=${d.id}`}>{homeName(d.id, single)}</Link><small className="narrow">{d.reason}</small></th><td className="nw">{d.slot ? `${d.slot.start} to ${d.slot.end}` : ""}</td><td className="n">{kw(d.slot?.planned_kw, 2)}</td><td className="n">{kwh(d.slot?.planned_kwh, 2)}</td><td>{d.power_binding}; {d.energy_binding}</td><td>{d.precheck ? <>{apart(d.precheck.end, d.precheck.floor).join(", must keep ")}{d.close_to_reserve && <small>Little room: it may be stopped when its turn comes</small>}</> : UNKNOWN}</td><td className="why wide">{d.reason}{best ? <small>Strongest point: {PARTS[best[0]] ?? best[0]}, {num(best[1], 0)} of {num(d.score, 0)} points</small> : null}</td></tr>;
              })}</tbody>
            </>
          ) : (
            <>
              <thead><tr><th scope="col">Home</th><th scope="col">Result</th><th scope="col">Reason</th></tr></thead>
              <tbody>{cut.map((d) => <tr key={d.id}><th scope="row"><Link to={`/fleet?home=${d.id}`}>{homeName(d.id, single)}</Link></th><td><Tag tone={d.status === "refused" ? "bad" : d.status === "held_back" ? "plain" : "off"}>{statusText(d.status)}</Tag></td><td className="why">{d.reason}</td></tr>)}</tbody>
            </>
          )}
        </table>
      </div>
      {list.length > 40 && <button type="button" className="v-link" onClick={() => setAll((a) => !a)}>{all ? "Show fewer" : `Show all ${int(list.length)}`}</button>}
    </Section>
  );
}
