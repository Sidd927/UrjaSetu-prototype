import { useEffect, useState } from "react";
import { Link } from "../../router";
import { get, type Interface } from "../api";
import { useGuide } from "../Guide";
import { Loading, Maturity, PageHead } from "../ui";
import { Wiring } from "./Landing";

const PARTS: { name: string; does: string; how: string; status: string; limit: string }[] = [
  { name: "Sense", status: "IMPLEMENTED BUT NOT FIELD-VALIDATED", does: "Keeps one record for each home: charge, battery health, the load on the inverter circuit, the family's reserve, and when each was last read.",
    how: "Charge carries its own uncertainty, and the checks use the low end of it. A missing value stays missing and rules the home out.", limit: "Every reading comes from a simulated sensor." },
  { name: "Forecast", status: "IMPLEMENTED BUT NOT FIELD-VALIDATED", does: "Predicts demand, rooftop solar and supply for each quarter hour of the day ahead, with a likely range.",
    how: "Five methods compete on validation days. The winner is scored once on later days. The result shows when power will be short and by how much.", limit: "Trained and scored on synthetic demand." },
  { name: "Decide", status: "IMPLEMENTED AND TESTED", does: "Chooses homes for the quarter hours that are short, resting those that helped recently.",
    how: "Each home's offer is the smaller of what its circuit draws and what its battery can spare. Then a separate safety check runs 38 rules and can only remove homes. It shares the limits with the planner, but none of its calculations. A grid check then holds back homes whose refill could overload their phase or transformer.", limit: "The limits are our own cautious choices. Which phase each home is on is assumed, and at 400 and 2,000 homes only transformer totals are checked." },
  { name: "Act", status: "SIMULATED ONLY", does: "Asks each family by call and text, honours the answer, checks each home again on a new reading when its turn comes, and runs the evening.",
    how: "The evening is simulated twice from the same state, with and without the event. Late returns, device faults, refusals and power cuts happen at set rates. The demo evening is scripted to be hot and still, with no transformer fault after 15:00.", limit: "No message is sent and no battery is switched." },
  { name: "Settle", status: "IMPLEMENTED AND TESTED", does: "Adds up energy requested, delivered and taken back, then shows operator, households and both together, to the paisa.",
    how: "Every step is written to a record in which each entry carries the fingerprint of the one before it. The report can be downloaded and checked.", limit: "Prices are illustrative and no one has agreed a tariff." },
];

const ROUTES: [string, string, string][] = [
  ["The family switches the inverter's socket off, and on again", "Nothing to start it. Our checks still need a battery reading, so a monitor", "Easy to forget. We allow an extra hour in every plan for that. Nobody can end it from outside"],
  ["A certified smart plug opens the inverter's feed for a set time", "A plug with BIS approval, 16 A", "Works only where the inverter has a plug. It cannot delay the refill"],
  ["The inverter maker's own battery mode", "The maker's cooperation", "The only way to delay the refill. No maker has agreed to anything"],
];

export function Platform() {
  const guide = useGuide();
  const [list, setList] = useState<Interface[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { let live = true; get<{ interfaces: Interface[] }>("/interfaces").then((d) => live && setList(d.interfaces)).catch((e: Error) => live && setError(e.message)); return () => { live = false; }; }, []);
  return (
    <div className="v-wrap v-page">
      <PageHead title="How it works" aside={<button type="button" className="v-btn" onClick={guide.start}>Run the demo evening</button>}>
        <p>A power company has too little power for one street between about seven and nine in the evening. Many homes there already have an inverter battery that sits full, waiting for a power cut. UrjaSetu finds out which of them can spare a little, asks, and keeps count.</p>
      </PageHead>

      <section className="v-sec" aria-labelledby="one-h">
        <div className="v-sec-h"><div><h2 id="one-h">What happens in one home</h2></div></div>
        <div className="v-twocol">
          <div className="v-prose">
            <p>When its feed stops, an inverter does what it does in any power cut: it runs the circuit wired to it from the battery. That circuit usually carries 100 to 400 watts of lights and fans.</p>
            <p>So the street's demand falls by that much, for as long as the feed stays off. The inverter does not share the load or push power out. It carries the whole circuit or none of it.</p>
            <p>When the feed returns, the inverter starts to refill the battery at once. It takes back about 1.7 times what it gave. That refill is part of the plan, not a footnote.</p>
          </div>
          <Wiring />
        </div>
        <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Ways to start an event">
          <table className="v-table roomy">
            <thead><tr><th scope="col">Way to start an event</th><th scope="col">What it needs</th><th scope="col">What to know</th></tr></thead>
            <tbody>{ROUTES.map(([a, b, c]) => <tr key={a}><th scope="row">{a}</th><td>{b}</td><td>{c}</td></tr>)}</tbody>
          </table>
        </div>
        <p className="v-after">We ruled out relays wired into household mains, and we ruled out sending power back to the street. Neither is safe or allowed with ordinary home inverters.</p>
      </section>

      <section className="v-sec" aria-labelledby="parts-h">
        <div className="v-sec-h"><div><h2 id="parts-h">The five parts</h2></div></div>
        <ol className="v-parts">
          {PARTS.map((p) => (
            <li key={p.name}><div><h3>{p.name}</h3><Maturity is={p.status} /></div><div><p className="h">{p.does}</p><p>{p.how}</p><p className="lim">{p.limit}</p></div></li>
          ))}
        </ol>
      </section>

      <section className="v-sec" aria-labelledby="lim-h">
        <div className="v-sec-h"><div><h2 id="lim-h">Where the safety limits come from</h2><p>We found no standard for this use of a home inverter battery. We chose limits that favour the family, and we say so.</p></div></div>
        <dl className="v-defs">
          <div><dt>Half the charge, or more, is never used</dt><dd>Our choice. A family can raise it. It never goes lower.</dd></div>
          <div><dt>Two hours of backup are planned for the whole inverter circuit</dt><dd>Our choice, using the surveyed load of the circuit plus one standard error. We first reserved only essential loads. A review showed that a fan left on would break the promise, so we changed it.</dd></div>
          <div><dt>One extra hour is allowed for a late switch back</dt><dd>Our choice, because a person has to remember.</dd></div>
          <div><dt>Each battery type has its own depth limit</dt><dd>30% of the battery for tubular lead-acid, 20% for flat-plate, 40% for lithium. No maker's data was found, so these are assumed and set low. They bind the plan. A family that switches back late can go past them, and <Link to="/research">we count how often</Link>.</dd></div>
          <div><dt>Readings older than 30 minutes do not count</dt><dd>Our choice. The check runs again as each home's slot starts.</dd></div>
          <div><dt>No event when a power cut is likely</dt><dd>Above a 5% chance in the next four hours, the home keeps its battery.</dd></div>
        </dl>
      </section>

      <section className="v-sec" aria-labelledby="con-h">
        <div className="v-sec-h"><div><h2 id="con-h">What it would connect to</h2><p>Nothing here is connected today. This is what each link could do, and what it could not.</p></div></div>
        {error ? <div className="v-alert" role="alert"><p>{error}</p></div> : !list ? <Loading what="the list" /> : (
          <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Possible connections">
            <table className="v-table roomy">
              <thead><tr><th scope="col">Link</th><th scope="col">Status</th><th scope="col">What it could do</th><th scope="col">What it could not do</th></tr></thead>
              <tbody>{list.map((i) => <tr key={i.key}><th scope="row">{i.name}</th><td><span className="v-st">{i.status}</span></td><td>{i.what_it_does}</td><td>{i.what_it_cannot_do}</td></tr>)}</tbody>
            </table>
          </div>
        )}
        <p className="v-after">Read <Link to="/about">what stands between this prototype and a real street</Link>.</p>
      </section>
    </div>
  );
}
