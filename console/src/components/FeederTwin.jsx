import { useState } from "react";
import { feederTwinRows, fmtWhen } from "../lib/derive.js";
import Tag from "./Tag.jsx";

const signed = (value) => `${value > 0 ? "+" : ""}${Math.round(value)}`;

const GROUPS = { pune: "Pune outages and voltage", harsh: "Harshest quarter of locations" };

export default function FeederTwin({ twin, hour }) {
  const [choice, setChoice] = useState("typical");
  const [groupKey, setGroupKey] = useState("pune");
  if (!twin) return null;
  const record = twin.groups[groupKey];
  const { design } = record.designs[choice];
  const rows = feederTwinRows(record.designs[choice]);
  const view = hour?.twin?.[choice];
  const [base] = rows;
  const noLowVoltage = rows.every((row) => row.lowVoltageHomeHours === 0);
  const best = rows.slice(1).reduce((a, b) => (b.lowVoltageHomeHours < a.lowVoltageHomeHours ? b : a));
  // Only a change that holds on every fleet counts as a change.
  const bestHolds = best.lowVoltageChangeHigh < 0;
  const quiet = rows.find((row) => row.key === "urjasetu_default");
  const backupFirst = rows.find((row) => row.key === "backup_first");
  const notConverged = Math.max(...rows.map((row) => row.notConverged));
  const lossesUp = rows.slice(1).every((row) => row.lossesChange > 0);
  const loading = rows.slice(1).every((row) => row.peakLoading >= base.peakLoading);

  return (
    <section id="feeder-twin" className="panel" aria-labelledby="twin-title">
      <header className="panel-head">
        <div>
          <h2 id="twin-title">What would the wires see?</h2>
          {twin.partial_hours && <p className="note"><strong>Quick check only: {twin.partial_hours} hours on {twin.fleets} fleet. Do not quote these figures.</strong></p>}
          <p className="note">
            A power flow for every hour from {twin.start} to {twin.end}, phase by phase, averaged over {twin.fleets} random simulated fleets of {twin.homes} homes. The feeder is assumed: {design.transformer_kva} kVA transformer, {design.lateral_length_m} m laterals. Supply voltage is real, a median of {Math.round(record.median_supply_voltage_v)} V at these locations.
          </p>
        </div>
        <div className="segments" role="group" aria-label="Choose assumed feeder">
          {Object.keys(record.designs).map((key) => (
            <button key={key} type="button" className="segment" aria-pressed={choice === key} onClick={() => setChoice(key)}>
              {key === "typical" ? "Typical feeder" : "Weak feeder"}
            </button>
          ))}
        </div>
        <div className="segments" role="group" aria-label="Choose outage and voltage record">
          {Object.entries(GROUPS).map(([key, text]) => (
            <button key={key} type="button" className="segment" aria-pressed={groupKey === key} onClick={() => setGroupKey(key)}>{text}</button>
          ))}
        </div>
      </header>

      <div className="table-wrap flat" tabIndex={0} role="region" aria-labelledby="twin-title">
        <table>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col" className="num">Peak transformer loading, worst phase</th>
              <th scope="col" className="num">Hours over rating</th>
              <th scope="col" className="num">Lowest home voltage</th>
              <th scope="col" className="num">Home-hours under {Math.round(twin.low_voltage_limit_v)} V</th>
              <th scope="col" className="num">Losses, kWh a year</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.key} className={row.key === "no_coordination" ? "row-total" : ""}>
                <td>{row.name}</td>
                <td className="num">{Math.round(row.peakLoading)}%</td>
                <td className="num">{Math.round(row.hoursOverRating)}</td>
                <td className="num">{row.lowestVoltage.toFixed(1)} V</td>
                <td className="num">{Math.round(row.lowVoltageHomeHours)}{row.key !== "no_coordination" && ` (${signed(row.lowVoltageChange)})`}</td>
                <td className="num">{Math.round(row.losses)}{row.key !== "no_coordination" && ` (${signed(row.lossesChange)})`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {view && (
        <dl className="hour-figures twin-hour" aria-label="Selected hour without and with calls">
          <div><dt>{fmtWhen(hour.timestamp)}, this run, Pune: transformer loading</dt><dd>{Math.round(view.loading_before)}% without calls, {Math.round(view.loading_after)}% with</dd></div>
          <div><dt>Lowest home voltage</dt><dd>{view.voltage_before.toFixed(1)} V without, {view.voltage_after.toFixed(1)} V with</dd></div>
          <div><dt>Losses this hour</dt><dd>{view.losses_before.toFixed(3)} kWh without, {view.losses_after.toFixed(3)} kWh with</dd></div>
        </dl>
      )}

      <ul className="findings">
        {noLowVoltage
          ? <li>On this feeder no home falls under the limit in any case, so there is no voltage problem for UrjaSetu to solve.</li>
          : bestHolds
            ? <li>Over the year, "{best.name}" reduces low-voltage home-hours on every fleet, from {Math.round(base.lowVoltageHomeHours)} to {Math.round(best.lowVoltageHomeHours)}.</li>
            : <li>Over the year, no case reliably reduces low-voltage home-hours. The closest, "{best.name}", ranges from {signed(best.lowVoltageChangeLow)} to {signed(best.lowVoltageChangeHigh)} across fleets, against {Math.round(base.lowVoltageHomeHours)} with no coordination.</li>}
        {!noLowVoltage && quiet && quiet.stressLowVoltage < base.stressLowVoltage && <li>In grid-stress hours alone, the default recharge takes low-voltage home-hours from {Math.round(base.stressLowVoltage)} to {Math.round(quiet.stressLowVoltage)}.{quiet.lowVoltageChange > 0 && " Over the whole year they rise, so this relief is paid back in other hours."}</li>}
        {backupFirst && backupFirst.deliveredChange < 0 && (backupFirst.lowVoltageChange < 0 || backupFirst.lossesChange < 0) && <li>Backup-first's lower figures are not an efficiency gain. The feeder delivers {Math.abs(Math.round(backupFirst.deliveredChange))} kWh a year less, because shed loads went unserved and batteries need less recharge.</li>}
        {lossesUp && <li>Losses rise in every case. Each call returns its energy plus battery losses, so the wires carry more in total.</li>}
        {loading && <li>The single worst hour gets no better in any case: recharge can land on an hour that is already heavily loaded.</li>}
      </ul>
      <p className="note small">
        The limit is {Math.round(twin.low_voltage_limit_v)} V, 6% under the declared {twin.declared_v} V, a planning value to verify against the current supply code. Hourly energy hides shorter peaks, these meters never shared a transformer, and a real transformer usually has other customers. A home draws nothing during its own zone's outage, and the rest of the feeder stays on. Supply voltages come from consumer sockets, so low-voltage counts lean pessimistic.{notConverged > 0 && ` The power flow gave no usable result in up to ${notConverged} hours on a fleet, on this weak feeder. Those hours are left out, so the worst figures may lean optimistic.`}
      </p>
      <div className="tags">
        <span>Load and supply voltage <Tag kind="real" /></span>
        <span>Feeder and transformer <Tag kind="assumption" /></span>
        <span>Homes' response and recharge <Tag kind="simulated" /></span>
      </div>
    </section>
  );
}
