import { useEffect, useState } from "react";
import { Link } from "../../router";
import { get, type Showcase } from "../api";
import { EveningTable, HowChosen } from "../Evenings";
import { useGuide } from "../Guide";
import { int, kw, kwh, num, pct, plural } from "../format";
import { Evening } from "../Street";
import { Maturity } from "../ui";

const STEPS = [
  ["Sense", "What each home can offer right now", "Battery charge, the size of the circuit wired to the inverter, the age of the last reading, and the family's own reserve. Missing readings stay missing.", "/fleet", "See the homes"],
  ["Forecast", "Where the evening will fall short", "Demand, solar and supply for each quarter hour, with a likely range. Five methods compete, and the one with the lowest error on validation days is used.", "/forecast", "See the forecast"],
  ["Decide", "Who to ask, for how long", "A planner picks homes that qualify and rests those that helped lately. A separate safety check can remove any of them, and a grid check holds back homes whose refill could overload their phase.", "/operator/event", "See the plan"],
  ["Act", "Ask, then run the evening", "A call or text in the family's language. A no is always honoured. In this prototype the calls and the batteries are simulated.", "/dispatch", "See the dispatch"],
  ["Settle", "What happened, and what it was worth", "Energy asked for, given and taken back, with losses, battery wear and a tamper-evident record of every step.", "/settlement", "See the settlement"],
] as const;

const REAL = [
  ["Planner, forecast, safety check, grid check, settlement, audit trail", "IMPLEMENTED AND TESTED", "Runs on this computer, on synthetic homes"],
  ["Homes, batteries, demand, weather, power cuts", "SIMULATED ONLY", "Drawn from a fixed random seed, so every run repeats"],
  ["Wires, phases and voltages", "SIMULATED ONLY", "Solved by power flow on a network we assumed. No real street's phases were available"],
  ["Calls, texts and replies", "SIMULATED ONLY", "Nothing is sent and no number is stored"],
  ["Effect on a real transformer or a real battery", "UNKNOWN", "Needs a bench test, then a supervised pilot"],
  ["Smart plug, battery monitor, inverter maker's mode", "PROPOSED", "Hardware is chosen on paper only. No device has been fitted"],
  ["Agreement with a DISCOM or an inverter maker", "NOT IMPLEMENTED", "None exists and none is implied"],
] as const;

function useShowcase() {
  const [s, set] = useState<{ data: Showcase | null; error: string | null }>({ data: null, error: null });
  const [tries, again] = useState(0);
  useEffect(() => {
    let live = true;
    get<Showcase>("/showcase").then((data) => live && set({ data, error: null })).catch((e: Error) => live && set({ data: null, error: e.message }));
    return () => { live = false; };
  }, [tries]);
  return { ...s, retry: () => again((n) => n + 1) };
}

export function Landing() {
  const { data, error, retry } = useShowcase();
  const guide = useGuide();
  const m = data?.metrics;
  const took = data?.homes.filter((h) => h.on_battery).length ?? 0;
  return (
    <>
      <section className="v-hero" aria-labelledby="hero-h">
        <div className="v-wrap">
          <h1 id="hero-h">The evening's spare power is already sitting in people's homes.</h1>
          <div className="v-hero-side">
            <p>UrjaSetu turns inverter batteries that families bought for power cuts into a small virtual power plant for their own street. When the evening runs short, it asks a few homes to run one circuit from their battery. Their own backup comes first.</p>
            <p className="v-cta">
              <button type="button" className="v-btn" onClick={guide.start}>Run the demo evening</button>
              <Link to="/platform" className="v-btn ghost">How it works</Link>
            </p>
          </div>
        </div>
      </section>

      <section className="v-night" aria-label="A simulated evening on one street">
        <div className="v-wrap">
          {data ? <Evening data={data} /> : error ? (
            <div className="v-alert dark" role="alert"><p>{error}</p><button type="button" className="v-btn ghost" onClick={retry}>Try again</button></div>
          ) : <div className="v-evening-wait" role="status"><span className="spinner" aria-hidden="true" /> Running the evening</div>}
        </div>
      </section>

      <section className="v-wrap v-band split" aria-labelledby="saw-h">
        <div>
          <h2 id="saw-h">What that evening shows</h2>
          <p>A battery event is useful and small. It narrows the shortage while it runs. Then the batteries refill and take back more than they gave. An honest plan has to count both.</p>
          {m && data && <p>This is an ordinary evening for our simulated street, not a good one. {plural(data.asked, "home was", "homes were")} asked and {int(took)} took part. {m.gap_kwh_with! < m.gap_kwh_without! ? `That covered ${pct(1 - m.gap_kwh_with! / m.gap_kwh_without!)} of the shortage` : "The shortage did not shrink"}. The day itself is scripted: 41 °C or more, weak wind, and no transformer fault after 15:00.</p>}
          {data?.average && <p>Over {data.average.neighbourhoods} simulated neighbourhoods and {data.average.days} days each, events covered {pct(data.average.gap_covered)} of the shortage. That test ran before we added the grid check, which asks fewer homes.</p>}
        </div>
        {m && data ? (
          <dl className="v-ledger">
            <div><dt>Homes that took part</dt><dd>{took} of {data.homes.length}</dd></div>
            <div><dt>Energy given during the event</dt><dd>{kwh(m.delivered_kwh, 2)}</dd></div>
            <div><dt>Energy taken back to refill</dt><dd>{kwh(m.recharge_total_kwh, 2)}</dd></div>
            <div><dt>Shortage over the evening</dt><dd>{num(m.gap_kwh_without, 2)} to {kwh(m.gap_kwh_with, 2)}</dd></div>
            <div><dt>Highest demand</dt><dd>{num(m.peak_kw_without)} to {kw(m.peak_kw_with)}</dd></div>
            <div><dt>Homes taken below their reserve</dt><dd>{plural(m.reserve_breaches ?? 0, "home")}</dd></div>
          </dl>
        ) : <p className="v-loading">These figures come from the simulated evening above.</p>}
      </section>

      {data?.evenings && (
        <section className="v-wrap v-band" aria-labelledby="three-h">
          <h2 id="three-h">An ordinary evening, a good one and a bad one</h2>
          <EveningTable e={data.evenings} />
          <p className="v-after">Checking each phase first matters. Over these {int(data.evenings.population)} evenings the grid check cut new overload of a phase from {int(data.evenings.totals.without_grid_check.phase_new_over_minutes)} to {int(data.evenings.totals.with_grid_check.phase_new_over_minutes)} minutes. It also gave up {pct(1 - data.evenings.totals.with_grid_check.delivered_kwh / data.evenings.totals.without_grid_check.delivered_kwh)} of the energy.</p>
          <HowChosen e={data.evenings} />
          <p className="v-after"><Link to="/scenarios">Compare the three in full</Link></p>
        </section>
      )}

      <section className="v-wrap v-band" aria-labelledby="flow-h">
        <h2 id="flow-h">From a warning at four o'clock to a settled account by midnight</h2>
        <ol className="v-flow">
          {STEPS.map(([name, head, text, to, link]) => (
            <li key={name}><h3>{name}</h3><p className="h">{head}</p><p>{text}</p><Link to={to}>{link}</Link></li>
          ))}
        </ol>
      </section>

      <section className="v-sage" aria-labelledby="circuit-h">
        <div className="v-wrap split">
          <div>
            <h2 id="circuit-h">One circuit, not the whole house</h2>
            <p>An inverter battery feeds only the circuit wired to it, usually lights, fans and a socket or two. In an event that circuit stops drawing from the grid. The rest of the house carries on as before, and nothing flows back into the network.</p>
            <p>So each home can give a few hundred watts, not a few kilowatts. Our own earlier version got this wrong and overstated the energy by 2.7 times. We corrected it, and <Link to="/research">the comparison is published</Link>.</p>
          </div>
          <Wiring />
        </div>
      </section>

      <section className="v-wrap v-band split" aria-labelledby="keep-h">
        <div>
          <h2 id="keep-h">The family's backup comes first</h2>
          <p>The battery was bought for power cuts. These limits are checked before a home is asked, and again when the event starts.</p>
          {data?.average && data.average.backup_lost_home_hours > 0 && <p>They lower the risk. They do not remove it. Over {data.average.neighbourhoods} simulated neighbourhoods and {data.average.days} days, events cost families {num(data.average.backup_lost_home_hours, 0)} hours of backup in all, in cuts of nearly four hours or more. With no event, batteries already ran short for {int(data.average.backup_short_without_home_hours)} hours.</p>}
          {data?.average && data.average.two_hour_cut.backup_lost_home_hours > 0 && <p>We also tried the worst moment, a two-hour cut right after every event. Families lost {num(data.average.two_hour_cut.backup_lost_home_hours, 1)} hours of backup in {int(data.average.two_hour_cut.home_hours)} hours of cuts. We had said this should almost never happen, and the claim failed.</p>}
        </div>
        <ul className="v-rules">
          <li><b>At least half the charge stays</b>, or more if the family asks for more.</li>
          <li><b>Two hours of backup are planned for</b>, for everything on the inverter circuit, with an extra hour in case someone forgets to switch back.</li>
          <li><b>No reading, no request.</b> An unknown charge, an old reading or an unknown circuit rules a home out.</li>
          <li><b>One event a day, three a week</b>, and never more than two days running.</li>
          <li><b>Homes with medical equipment are never asked.</b> Any home can leave at any time.</li>
        </ul>
      </section>

      <section className="v-wrap v-band" aria-labelledby="real-h">
        <h2 id="real-h">What is real, and what is not yet</h2>
        <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Status of each part">
          <table className="v-table roomy">
            <thead><tr><th scope="col">Part</th><th scope="col">Status</th><th scope="col">Detail</th></tr></thead>
            <tbody>{REAL.map(([a, b, c]) => <tr key={a}><th scope="row">{a}</th><td><Maturity is={b} /></td><td>{c}</td></tr>)}</tbody>
          </table>
        </div>
        <p className="v-after">Read the full list of <Link to="/about">limits and open questions</Link>, or <Link to="/research">what our experiments found</Link>, including the parts that failed.</p>
      </section>
    </>
  );
}

/** The house wiring that decides everything: the inverter feeds one circuit only. */
export function Wiring() {
  return (
    <figure className="v-wiring">
      <svg viewBox="0 0 560 300" role="img" aria-label="Supply enters the meter and the main board. The board feeds the rest of the house directly, and feeds the inverter through one socket. The inverter and its battery feed only the backed-up circuit.">
        <g className="w-line"><path d="M6 80H60M128 80H176M250 60H400M250 104H270V196H300" /></g>
        <g className="w-lamp"><path d="M384 196H424M342 226V250" /></g>
        <g className="w-box"><rect x={60} y={56} width={68} height={48} rx={3} /><rect x={176} y={40} width={74} height={80} rx={3} /><rect x={400} y={30} width={154} height={60} rx={3} /></g>
        <g className="w-box lamp"><rect x={300} y={166} width={84} height={60} rx={3} /><rect x={300} y={250} width={84} height={40} rx={3} /><rect x={424} y={166} width={130} height={60} rx={3} /></g>
        <g className="w-gap"><circle cx={270} cy={150} r={11} /><path d="M262 158L278 142" /></g>
        <g className="w-text">
          <text x={94} y={85} textAnchor="middle">Meter</text><text x={213} y={77} textAnchor="middle">Main</text><text x={213} y={94} textAnchor="middle">board</text>
          <text x={477} y={56} textAnchor="middle">Rest of the house</text><text x={477} y={74} textAnchor="middle" className="s">stays on the grid</text>
          <text x={342} y={201} textAnchor="middle">Inverter</text><text x={342} y={275} textAnchor="middle">Battery</text>
          <text x={489} y={192} textAnchor="middle">Backed-up circuit</text><text x={489} y={210} textAnchor="middle" className="s">lights, fans, a socket</text>
          <text x={6} y={66} className="s">Supply</text>
          <text x={254} y={146} textAnchor="end" className="s">In an event, only this</text><text x={254} y={162} textAnchor="end" className="s">feed stops</text>
        </g>
      </svg>
    </figure>
  );
}
