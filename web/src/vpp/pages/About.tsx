import { Link } from "../../router";
import { PageHead } from "../ui";

const LIMITS: [string, string][] = [
  ["The amounts are small", "A home gives about a fifth of a unit in an event. On our 40-home street that covers part of the shortage, and the highest demand falls by only about half a percent. On some evenings it rises."],
  ["Energy savings alone do not pay for it", "At the prices we used, refill losses and battery wear cost more than the evening energy saves. It needs a payment for being available, and nobody has agreed one."],
  ["We do not know which phase a home is on", "Power reaches a street on three wires, and a battery's refill can overload one of them while the transformer as a whole looks fine. In our 40-home street the phases are assumed. In the larger ones they are not modelled, so only transformer totals are checked. A real street needs its phases mapped first."],
  ["Most evenings are modest", "The demo opens with an ordinary evening, in which one home takes part. A good and a bad evening are one click away. Fewer homes are asked than could help, because the grid check holds some back."],
  ["The forecast misses many short evenings", "The demo asks for an event only when the middle forecast shows a shortage. In 200 simulated evenings it asked for nothing on 107, and 72 of those ran short all the same. Planning for the high end of demand would have asked on 65 of the 72, and also on 19 evenings with next to nothing missing. The operator can choose to. In our runs that covered 18% of the shortage on those 84 evenings and made it larger on 3 of them, without a warning."],
  ["Reading a battery's charge is the hard part", "The safety rules need the state of charge. A smart plug cannot show it. A monitor at the battery can, but costs more than the plug, and we have not built or tested one."],
  ["Few homes may have an inverter", "Surveys put ownership far lower in Maharashtra than in Uttar Pradesh. Our street assumes a neighbourhood where most homes have one."],
  ["Everything here is synthetic", "Homes, demand, weather, power cuts, answers and faults are drawn from rules we wrote. Real people may answer differently, and real batteries age differently."],
  ["A long power cut right after an event can still hurt", "The reserve is planned for two hours. In a longer cut a home that took part can run out earlier than it would have. Even two-hour cuts placed right after every event cost 12.75 hours of backup in 12,608 hours of cuts. Our final test found four such homes in 40 simulated neighbourhoods over four weeks. We had set a limit for this in advance, and the test failed it."],
];
const NEEDS: [string, string][] = [
  ["Bench test", "One inverter, one battery, one certified plug and a meter, with a qualified electrician. It would check that the circuit transfers cleanly and what the refill really draws."],
  ["Battery data", "A maker's figures for depth, temperature and life in partial discharge, in place of our assumed ones."],
  ["A DISCOM's agreement", "Transformer loading, permission to run a trial, and a price for capacity."],
  ["Families' consent", "Informed consent under the data protection rules, a person to call, and a way to leave at any time."],
  ["Message approval", "Registered sender and templates before any real call or text."],
  ["A supervised pilot", "About 40 homes on one transformer for one summer, compared with a similar street without events."],
];

export function About() {
  return (
    <div className="v-wrap v-page">
      <PageHead title="About UrjaSetu, and its limits">
        <p>UrjaSetu means "energy bridge". It is a student prototype for the Yuva Yodha Energy Tech Hackathon 2026, Challenge 03, on grid reliability and renewable intermittency. It runs on one computer, on made-up homes, and it controls nothing.</p>
      </PageHead>
      <section className="v-sec" aria-labelledby="lims-h">
        <div className="v-sec-h"><div><h2 id="lims-h">What you should know before believing any number</h2></div></div>
        <dl className="v-defs">{LIMITS.map(([a, b]) => <div key={a}><dt>{a}</dt><dd>{b}</dd></div>)}</dl>
      </section>
      <section className="v-sec" aria-labelledby="need-h">
        <div className="v-sec-h"><div><h2 id="need-h">What stands between this and a real street</h2><p>None of these has been arranged.</p></div></div>
        <ol className="v-needs">{NEEDS.map(([a, b]) => <li key={a}><b>{a}</b><span>{b}</span></li>)}</ol>
      </section>
      <section className="v-sec" aria-labelledby="priv-h">
        <div className="v-sec-h"><div><h2 id="priv-h">Privacy and security in this prototype</h2></div></div>
        <div className="v-prose">
          <p>There are no real people in the data, and no names, addresses or phone numbers. The page loads nothing from other websites.</p>
          <p>The local server has no login. The operator name is whatever you type. Do not put this server on a public network.</p>
        </div>
      </section>
      <section className="v-sec" aria-labelledby="who-h">
        <div className="v-sec-h"><div><h2 id="who-h">Who has endorsed it</h2></div></div>
        <div className="v-prose"><p>Nobody. No DISCOM, inverter maker, regulator or company has reviewed, tested or supported UrjaSetu. Where we name a product or a rule, we cite public documents. Our <Link to="/research">experiments and earlier attempts</Link>, including those that failed, are listed on the research page.</p></div>
      </section>
    </div>
  );
}
