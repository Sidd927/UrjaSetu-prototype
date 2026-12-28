import Tag from "./Tag.jsx";

const share = (value) => `${Math.round(value * 100)}%`;

function Row({ row }) {
  return (
    <tr>
      <td className="num">{row.rank}</td>
      <td>{row.location}{row.state ? `, ${row.state}` : ""}</td>
      <td className="num">{share(row.evening_outage_share)}</td>
      <td className="num">{share(row.evening_low_voltage_share)}</td>
      <td className="num">{share(row.outage_share)}</td>
      <td className="num">{share(row.low_voltage_share)}</td>
    </tr>
  );
}

export default function Targeting({ targeting }) {
  if (!targeting) return null;
  const limit = Math.round(targeting.low_voltage_limit_v);
  const bestPune = targeting.pune[0];
  return (
    <section id="targeting" className="panel" aria-labelledby="targeting-title">
      <header className="panel-head">
        <div>
          <h2 id="targeting-title">Where would this help most?</h2>
          <p className="note">
            {targeting.locations_ranked} monitored locations ranked by evening minutes with no supply or under {limit} V, {targeting.start} to {targeting.end}. The typical location spends {share(targeting.median.evening_poor_supply_share)} of its evening that way.{bestPune && ` Pune's best-ranked location, where the demo's load comes from, is only number ${bestPune.rank}.`}
          </p>
        </div>
      </header>
      <div className="table-wrap flat" tabIndex={0} role="region" aria-labelledby="targeting-title">
        <table>
          <thead>
            <tr>
              <th scope="col" className="num">Rank</th>
              <th scope="col">Location</th>
              <th scope="col" className="num">Evening, no supply</th>
              <th scope="col" className="num">Evening, under {limit} V</th>
              <th scope="col" className="num">All day, no supply</th>
              <th scope="col" className="num">All day, under {limit} V</th>
            </tr>
          </thead>
          <tbody>
            {targeting.top.map((row) => <Row key={row.location} row={row} />)}
            {targeting.pune.slice(0, 3).map((row) => <Row key={row.location} row={row} />)}
          </tbody>
        </table>
      </div>
      <p className="note small">
        The last three rows are the best-ranked Pune locations. These are real readings at single monitors placed by volunteers and partners, so they rank monitors and do not map a district. A monitor reading low almost all the time may need checking before it is believed. No location here has been assessed for a deployment.
      </p>
      <div className="tags"><span>Outages and voltage <Tag kind="real" /></span></div>
    </section>
  );
}
