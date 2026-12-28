import { useState } from "react";
import { Link, navigate } from "../../router";
import type { EventData, MessagesView, Network, Projection, Reply, Results } from "../api";
import { TimeChart } from "../charts";
import { useEvenings } from "../Evenings";
import { apart, clock, homeName, int, isStop, kw, kwh, LANGUAGE, num, openText, pct, plural, STATE, statusText, UNKNOWN } from "../format";
import { PhaseOutcome, PHASES_EXPLAINED } from "../Phases";
import { useVpp, useView } from "../store";
import { Empty, Facts, Go, Loading, PageHead, Section, Show, Step, Tag } from "../ui";
import { EstopNote } from "./EventPlan";

const REPLY: Record<Reply, string> = { accepted: "Yes", declined: "No", no_answer: "No answer" };

export function Dispatch() {
  const { event, estop, meta, offline } = useVpp();
  const live = event && event.state !== "cancelled" ? event : null;
  const ran = live?.state === "dispatched" || live?.state === "settled";
  return (
    <>
      <PageHead title="Dispatch"><p>Ask the chosen homes, run the evening, and see what it did to the feeder. The messages, the homes and the batteries are all simulated.</p></PageHead>
      {estop && <EstopNote />}
      {!meta ? !offline && <Loading what="the event" /> : !live ? <Empty title="No event to dispatch" action={<Go to="/operator/event">Plan an event</Go>}>Plan an event first. The homes it chooses will be listed here.</Empty> : (
        <>
          <Ask e={live} />
          <Run e={live} />
          {ran && <Outcome />}
        </>
      )}
    </>
  );
}

function Ask({ e }: { e: EventData }) {
  const { meta, act, busy } = useVpp();
  const single = meta?.scenario === "n40";
  const view = useView<MessagesView>(e.state === "planned" ? null : "/event/messages");
  const homes = e.decisions.filter((d) => d.status === "selected");
  const [all, setAll] = useState(false);
  const count = (r: Reply) => Object.values(e.replies).filter((x) => x === r).length;
  if (homes.length === 0) return <Section id="ask" title="Nobody can be asked" lede={<>{e.grid?.status === "refused" ? e.grid.summary : "No home that passes the checks fits this request."} {openText(e.still_short)}</>} aside={<Go to="/operator/event">Back to the plan</Go>} />;
  if (e.state === "planned") {
    return (
      <Section id="ask" title={`${plural(homes.length, "home")} to ask`} lede={`One call and one text each, in the family's language, between 08:00 and 21:00. A home that does not answer is not used.`}
        aside={<Step kind="notify" path="/event/notify">Simulate the messages</Step>}>
        <p>Nothing will leave this computer. No phone number is stored anywhere in the product.</p>
      </Section>
    );
  }
  const rows = all ? homes : homes.slice(0, 25);
  return (
    <Section id="ask" title={`${int(count("accepted"))} said yes, ${int(count("declined"))} no, ${int(count("no_answer"))} did not answer`}
      lede={e.state === "notified" ? "Play a family that changes its mind: turn a yes into a no and the home is out. Nobody can turn a no into a yes." : "These are the answers the event ran with."}>
      <div className="v-cols wide-left">
        <div className="v-tablewrap tall" tabIndex={0} role="group" aria-label="Homes asked and their answers">
          <table className="v-table">
            <thead><tr><th scope="col">Home</th><th scope="col">Slot</th><th scope="col">Answer</th></tr></thead>
            <tbody>{rows.map((d) => {
              const r = e.replies[d.id];
              return (
                <tr key={d.id}><th scope="row"><Link to={`/fleet?home=${d.id}`}>{homeName(d.id, single)}</Link></th><td>{d.slot?.start} to {d.slot?.end}</td>
                  <td><span className="v-answer">{r && <Tag tone={r === "accepted" ? "good" : "off"}>{REPLY[r]}</Tag>}
                    {e.state === "notified" && r === "accepted" && <button type="button" className="v-link" aria-label={`Change ${homeName(d.id, single)} to no`} disabled={busy !== null} onClick={() => void act("other", `/event/replies/${encodeURIComponent(d.id)}`, { reply: "declined" })}>Change to no</button>}</span></td></tr>
              );
            })}</tbody>
          </table>
          {homes.length > 25 && <button type="button" className="v-link pad" onClick={() => setAll((a) => !a)}>{all ? "Show fewer" : `Show all ${homes.length}`}</button>}
        </div>
        <Show of={view} what="the messages">{(m) => (
          <div className="v-msgs">
            <h3>What a family would receive</h3>
            {["hi", "mr", "en"].map((lang) => m.messages.find((x) => x.language === lang && x.channel === "text" && x.direction === "out")).filter((x) => x !== undefined).map((x) => (
              <blockquote key={x.language}><p lang={x.language}>{x.text}</p>{x.language !== "en" && x.english && <p className="v-hint">In English: {x.english}</p>}<footer>{LANGUAGE[x.language]}, to {homeName(x.household_id, single)}, simulated</footer></blockquote>
            ))}
            <p className="v-hint">{plural(m.messages.filter((x) => x.direction === "out" && x.channel === "text").length, "text")}, {plural(m.messages.filter((x) => x.direction === "out" && x.channel === "call").length, "call")} and {plural(m.messages.filter((x) => x.channel === "missed_call").length, "missed call")} back, all simulated. {m.note}</p>
          </div>
        )}</Show>
      </div>
    </Section>
  );
}

function Run({ e }: { e: EventData }) {
  const [stop, setStop] = useState("");
  const yes = Object.values(e.replies).filter((r) => r === "accepted").length;
  if (e.state === "planned") return null;
  if (e.state !== "notified") {
    return (
      <Section id="run" title="The evening has run" lede={e.estop_block !== null ? `The emergency stop was used at ${clock(e.estop_block)}. Homes with a plug or a maker's link went back to normal supply at once. Homes switched by hand were asked to switch back, which nobody can do for them.` : "This event was dispatched once. Asking again changes nothing."} aside={e.state === "dispatched" ? <Go to="/settlement">Go to settlement</Go> : <Go to="/settlement" ghost>See the settlement</Go>} />
    );
  }
  const a = e.need.start_block!, b = e.need.end_block!;
  return (
    <Section id="run" title={yes ? `Ready to run with ${plural(yes, "home")}` : "No home said yes, so there is nothing to run"} lede={!yes ? openText(e.open_after_answers ?? e.still_short) : "Each home is checked once more on a fresh reading as its slot starts. The evening is simulated twice from the same state, with and without the event."}>
      <div className="v-acts">
        <Step kind="dispatch" path="/event/dispatch" disabled={!yes} body={{ stop_at_block: stop === "" ? null : Number(stop) }}>Run the event</Step>
        <label className="v-inline-label">Use the emergency stop at<select value={stop} onChange={(x) => setStop(x.target.value)}><option value="">no time</option>{Array.from({ length: b - a - 1 }, (_, i) => a + 1 + i).map((t) => <option key={t} value={t}>{clock(t)}</option>)}</select></label>
        {!yes && <Step kind="cancel" path="/event/cancel" after={() => navigate("/operator/event")}>Close this event and plan another</Step>}
        <Step kind="estop" path="/emergency-stop" body={{ active: true }} ghost>Stop everything now</Step>
      </div>
      <p className="v-hint">"Stop everything now" cancels this event and blocks new ones until it is cleared.</p>
    </Section>
  );
}

const change = (before: number, after: number, show: (v: number) => string) =>
  show(before) === show(after) ? `stayed at ${show(after)}` : `${after < before ? "fell" : "rose"} from ${show(before)} to ${show(after)}`;

/** The energy given beside the request. Where part of the request is relief for one of several transformers, that is no share of cover. */
export function gaveText(gave: number, e: Pick<EventData, "summary" | "still_short" | "need">): string {
  const share = pct(gave / e.summary.requested_kwh);
  return e.still_short.over_rating.of > 1 && e.need.drivers.includes("transformer load")
    ? `The homes gave ${kwh(gave, 2)}, which equals ${share} of the energy requested. It does not mean that this share was covered: part of the request is relief for particular transformers, and homes on others cannot give that.`
    : `The homes gave ${share} of the energy requested.`;
}

/** The plan rests on two forecasts, of the street and of each circuit. Both are usually off, and the page says by how much. */
function AgainstPlan({ d, e }: { d: Results; e: EventData }) {
  const m = d.metrics, ran = d.outcomes.filter((o) => o.soc_start !== null), plan = ran.reduce((s, o) => s + o.planned_kwh, 0), gave = ran.reduce((s, o) => s + o.delivered_kwh, 0);
  const all = useEvenings()?.all, off = plan > 0 && Math.abs(gave / plan - 1) > 0.1, early = ran.some((o) => o.end !== o.planned_end);
  return (
    <>
      <TimeChart title="Requested, planned and given" from={68} to={92} min={0} digits={2} height={230}
        series={[
          { key: "r", label: "Requested", values: d.requested_kw, tone: "without", dash: true, step: true },
          { key: "p", label: "Planned, if all say yes", values: e.curves.planned, tone: "battery", step: true, dash: true },
          { key: "g", label: "Given", values: d.delivered_kw, tone: "battery", step: true, area: true },
        ]} />
      <p className="v-next short"><b>Against the plan.</b> The forecast expected the street to be {kwh(e.effect.short_kwh_without, 2)} short.{e.source === "forecast" && e.summary.requested_kwh - e.effect.short_kwh_without > 0.05 ? ` The request was ${kwh(e.summary.requested_kwh, 2)}, because it ${e.quantile === "p90" ? "was planned for the high end of demand" : "also covers load above the transformer's rating"}.` : ""} Without the event it really was {kwh(m.gap_kwh_without, 2)} short.
        {ran.length > 0 && e.summary.requested_kwh > 0 && <> {gaveText(gave, e)}</>}
        {off && <> {ran.length === 1 ? "The home that ran" : "The homes that ran"} gave {kwh(gave, 2)}, not the {kwh(plan, 2)} planned for {ran.length === 1 ? "it" : "them"}: a battery carries whatever its circuit really uses, and that was {gave > plan ? "more" : "less"} than the survey says{early ? ", and not every home stayed to the end" : ""}.{gave > plan ? " Part of this result is luck, not planning." : ""}</>}
        {all && <> In our runs {pct(all.gave_more_than_highest_likely)} of the homes that finished used more than the cautious estimate of their load.</>}</p>
    </>
  );
}

function Outcome() {
  const { meta, event } = useVpp();
  const single = meta?.scenario === "n40";
  const view = useView<Results>("/event/results");
  const kva = meta?.scenarios.find((s) => s.key === meta.scenario)?.kva ?? 63;
  return (
    <Show of={view} what="the results">{(d) => {
      const m = d.metrics, w = d.worst_transformer;
      const took = d.outcomes.filter((o) => o.soc_start !== null).length;
      return (
        <>
          <Section id="feeder" title={`${kwh(m.delivered_kwh, 2)} moved off the grid by ${plural(took, "home")}`}
            lede={<>The shortage {change(m.gap_kwh_without!, m.gap_kwh_with!, (v) => kwh(v, 2))} over the evening, refill included{m.gap_kwh_without! > 0.1 && Math.abs(1 - m.gap_kwh_with! / m.gap_kwh_without!) >= 0.005 ? `, which is ${pct(Math.abs(1 - m.gap_kwh_with! / m.gap_kwh_without!))} ${m.gap_kwh_with! < m.gap_kwh_without! ? "less" : "more"}` : ""}. The highest demand {change(m.peak_kw_without!, m.peak_kw_with!, kw)}.</>}>
            <TimeChart title="The whole neighbourhood" from={64} to={96} height={300} min={Math.floor((Math.min(...d.with.slice(64, 96), ...d.without.slice(64, 96)) * 0.85) / 10) * 10}
              note="Same homes, same weather and same behaviour in both runs. The scale does not start at zero."
              window={d.window_blocks} windowLabel="Event" shade={{ above: "with", of: "supply", label: "Still short, with the event" }}
              series={[{ key: "without", label: "Demand without the event", values: d.without, tone: "without", dash: true }, { key: "with", label: "Demand with the event", values: d.with, tone: "with" }, { key: "supply", label: "Power available", values: d.supply, tone: "supply" }]} />
            <TimeChart title={single ? "The transformer against its rating" : `Transformer ${w.number}, the busiest one, against its rating`} from={64} to={96} height={240}
              min={Math.floor((Math.min(...w.with.slice(64, 96), ...w.without.slice(64, 96)) * 0.85) / 10) * 10} note={`${kw(w.rating_kw)} is ${int(kva)} kVA at a power factor of 0.90. This adds the three phases together, so it can look fine while one phase is not.`} limit={{ value: w.rating_kw, label: `Rating, ${kw(w.rating_kw)}` }} window={d.window_blocks} windowLabel="Event"
              series={[{ key: "without", label: "Without the event", values: w.without, tone: "without", dash: true }, { key: "with", label: "With the event", values: w.with, tone: "with" }]} />
            <Facts items={[
              { label: "Average taken off during the event", value: kw(m.mean_reduction_kw, 2), hint: `Highest ${kw(m.max_reduction_kw, 2)}` },
              { label: "Total load over a transformer rating", value: `${int(m.overload_minutes_with)} minutes`, hint: `${int(m.overload_minutes_without)} without the event${single ? ". All three phases added together, so read it with the phases below" : ", all transformers added"}` },
              { label: "Homes taken below their reserve", value: int(m.reserve_breaches), tone: m.reserve_breaches ? "bad" : undefined, hint: m.reserve_breaches ? "The reading or the survey was wrong for these homes" : `Of ${int(took)} that took part` },
              { label: "Power sent back to the grid", value: kwh(m.export_kwh), hint: "Checked at every simulated meter, not assumed" },
            ]} />
            {event && <AgainstPlan d={d} e={event} />}
            {d.still_short.kwh > 0.05 && <p className="v-next short"><b>What is still short.</b> {kwh(d.still_short.kwh, 2)} over the evening, worst around {d.still_short.peak_time} at {kw(d.still_short.peak_kw)}. The operator has to find that elsewhere.{d.refill_adds ? <> The refill adds {kwh(d.refill_adds.kwh, 2)} of shortage of its own: around {d.refill_adds.time} the street is {kw(d.refill_adds.short_kw_with, 2)} short, not {kw(d.refill_adds.short_kw_without, 2)}.</> : null}</p>}
          </Section>
          <NetworkCheck single={single} />
          <Batteries d={d} single={single} />
          <Section id="rebound" title="After the event, the batteries refill" lede={<>They gave {kwh(m.delivered_kwh, 2)}{m.late_kwh! > 0.005 ? <>, and {kwh(m.late_kwh, 2)} more in homes that switched back late</> : null}, and take back {kwh(m.recharge_total_kwh, 2)}. The difference, {kwh(m.loss_kwh, 2)}, is lost in the batteries, inverters and chargers. {m.new_peak_created ? "The refill made a new highest demand for the evening." : "The refill did not make a new highest demand."}</>}>
            <TimeChart title="Battery power and extra charging" from={68} to={96} min={0} digits={2} height={230} window={d.window_blocks} windowLabel="Event"
              series={[{ key: "g", label: "Given by batteries", values: d.delivered_kw, tone: "battery", area: true, step: true }, { key: "r", label: "Extra charging, against the evening without the event", values: d.extra_recharge_kw.map((v) => Math.max(0, v)), tone: "refill", step: true }]} />
            <p>{m.evening_kwh_with! > m.evening_kwh_without! ? <>The event moves demand. It does not save energy. From 18:00 to 23:00 the street uses {kwh(m.evening_kwh_with! - m.evening_kwh_without!, 2)} more with the event than without it. </> : null}At worst the street draws {kw(m.rebound_kw_max, 2)} more than it would have, around {clock(m.rebound_block ?? 84)}. Homes whose inverter can wait hold back their refill. No inverter sold today is confirmed to accept that instruction, so this part depends on a maker's cooperation.</p>
          </Section>
          <Section title="Is the work shared fairly?" lede={`Over the last fifteen days, among the ${int(d.fairness.homes)} homes that could have been asked at least once.`}>
            <p>{pct(d.fairness.share_used)} of them have taken part, {num(d.fairness.mean_events, 1)} times on average. The home used most took part {plural(d.fairness.max_events ?? 0, "time")}. On a scale where 1 means everyone was used equally, this scores {num(d.fairness.jain, 2)} (the Jain index).</p>
          </Section>
        </>
      );
    }}</Show>
  );
}

/** Planning and start are two decisions, made hours apart on two readings. The page never merges them. */
function Batteries({ d, single }: { d: Results; single: boolean }) {
  const m = d.metrics, stops = d.outcomes.filter((o) => isStop(o.state)), took = d.outcomes.filter((o) => o.soc_start !== null).length;
  const said = (p: Projection | null | undefined, before: boolean) => (p ? <>{apart(p.end, p.floor).join(", must keep ")}<small>read {pct(p.reading)}{before ? " at 16:00" : ""}</small></> : before ? UNKNOWN : "did not get that far");
  return (
    <Section id="batteries" title={stops.length ? `${plural(stops.length, "home")} passed at planning and ${stops.length === 1 ? "was" : "were"} stopped at the start` : `What each battery did`}
      lede="Every home is checked twice. At 16:00 the check works from the reading of that hour and allows for its error. When a home's turn comes, the same rules run on a new reading. A home can pass the first and fail the second, and then its battery is not used.">
      <Facts items={[
        { label: "Approved at planning", value: int(d.outcomes.length), hint: "Passed all rules at 16:00" },
        { label: "Started", value: int(took), hint: "Said yes and passed all rules again" },
        { label: "Stopped by the second check", value: int(stops.length), hint: stops.length ? "The safety rule doing its work, not a fault" : "No home failed it this evening" },
        { label: "Backup lost in power cuts", value: `${num(m.backup_harm_h, 1)} h`, tone: m.backup_harm_h ? "bad" : undefined, hint: "Against the same evening without the event" },
      ]} />
      {stops.slice(0, 5).map((o) => (
        <div key={o.id} className="v-stop">
          <h3>{homeName(o.id, single)}, stopped at {o.start}</h3>
          <p>{o.explanation}</p>
        </div>
      ))}
      {stops.length > 5 && <p className="v-after">{int(stops.length - 5)} more stops are in the table.</p>}
      <div className="v-tablewrap tall" tabIndex={0} role="group" aria-label="Outcome by home">
        <table className="v-table">
          <thead><tr><th scope="col">Home</th><th scope="col">Result</th><th scope="col">Slot</th><th scope="col">Planning check: charge left</th><th scope="col">Start check: charge left</th><th scope="col" className="n">Charge, start to end</th><th scope="col" className="n">Planned</th><th scope="col" className="n">Given</th><th scope="col">Why</th></tr></thead>
          <tbody>{d.outcomes.map((o) => (
            <tr key={o.id}><th scope="row"><Link to={`/fleet?home=${o.id}`}>{homeName(o.id, single)}</Link></th><td><Tag tone={o.breach ? "bad" : o.state === "COMPLETED" ? "good" : isStop(o.state) ? "plain" : "off"}>{o.breach ? "Below its reserve" : STATE[o.state ?? ""] ?? statusText(o.status)}</Tag></td><td className="nw">{o.start} to {o.end ?? o.planned_end}</td>
              <td>{said(o.at_planning, true)}</td><td>{said(o.at_start, false)}</td><td className="n">{o.soc_start === null ? "not used" : `${pct(o.soc_start)} to ${pct(o.soc_end)}`}</td>
              <td className="n">{num(o.planned_kwh, 2)} kWh</td><td className="n">{num(o.delivered_kwh, 2)} kWh</td><td className="why">{isStop(o.state) ? o.detail : o.explanation ?? o.detail}</td></tr>
          ))}</tbody>
        </table>
      </div>
      <p className="v-after">"Charge left" is a cautious estimate, not a worst case: it allows for the reading's error and for a load one standard error above the survey. "Charge, start to end" is what the simulated battery really held. {took > 0 && <>{m.reserve_breaches ? `${plural(m.reserve_breaches ?? 0, "home")} ended below the charge it had to keep, because the reading or the survey was wrong there.` : "None of the homes that started went below the charge it had to keep."}</>}</p>
    </Section>
  );
}

function NetworkCheck({ single }: { single: boolean }) {
  const view = useView<Network>("/event/network");
  return (
    <Section id="network" title={single ? "Each phase, with and without the event" : "The network, with and without the event"} lede={single ? <>{PHASES_EXPLAINED} This is a power-flow run on an assumed network.</> : "A power-flow run on an assumed network, to see whether the event moves loading, voltage and losses the right way."}>
      <Show of={view} what="the power flow">{(n) => (
        <>
          <p className={`v-next${n.phases.some((p) => p.over_with > 0) || !n.phases_checked ? " short" : ""}`}>{n.summary}{n.phases_checked && n.phases.some((p) => p.over_with > 0) && <> In this model, balancing the phases would do more for the transformer than a battery event.</>}</p>
          <PhaseOutcome n={n} />
          <h3 className="v-h3">Voltage and losses at the moments that matter</h3>
          <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Power-flow results">
            <table className="v-table">
              <thead><tr><th scope="col">Moment</th><th scope="col">Time</th><th scope="col" className="n">{n.phases_checked ? "Busiest phase, without" : "Loading, without"}</th><th scope="col" className="n">with</th><th scope="col" className="n">Lowest voltage, without</th><th scope="col" className="n">with</th><th scope="col" className="n">Losses, without</th><th scope="col" className="n">with</th></tr></thead>
              <tbody>{n.rows.map((r) => {
                const g = (k: string) => r[k] as number | null | undefined;
                const volt = (k: string) => (g(`lowest_v_${k}`) !== undefined ? `${num(g(`lowest_v_${k}`), 1)} V` : "");
                const load = (k: string) => `${num(g(`loading_${k}`), 1)}%${r[`phase_${k}`] ? `, ${String(r[`phase_${k}`])}` : ""}`;
                return <tr key={String(r.moment)}><th scope="row">{String(r.moment).charAt(0).toUpperCase() + String(r.moment).slice(1)}</th><td>{String(r.time)}</td><td className="n">{load("without")}</td><td className="n">{load("with")}</td><td className="n">{volt("without")}</td><td className="n">{volt("with")}</td><td className="n">{kw(g("losses_kw_without"), 2)}</td><td className="n">{kw(g("losses_kw_with"), 2)}</td></tr>;
              })}</tbody>
            </table>
          </div>
          <p className="v-hint">{n.level}, solved with {n.solver}. {n.assumptions.join(". ")}. {n.note}{n.phases_checked ? " Homes sit on different phases, so taking load off one phase can lower the voltage on another by a fraction of a volt." : ""}</p>
        </>
      )}</Show>
    </Section>
  );
}
