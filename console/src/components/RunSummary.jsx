import { reasonInfo, sourceTag } from "../lib/derive.js";
import Tag from "./Tag.jsx";

export default function RunSummary({ data }) {
  const { hours, exclusions, outage_metrics: om, safety, safety_gate: gate, assumptions, sources } = data;
  const delivered = hours.reduce((sum, h) => sum + h.delivered_kwh, 0);
  const asked = hours.reduce((sum, h) => sum + h.target_kwh, 0);
  const events = hours.reduce((sum, h) => sum + h.homes.filter((x) => x.selected).length, 0);
  const rows = Object.entries(exclusions).map(([reason, n]) => [reasonInfo(reason).group, n]);
  const widest = Math.max(1, ...rows.map(([, n]) => n));

  const sourceRows = [
    ["Household load", sources.load],
    ["Supply outages", sources.outages],
    ["Grid stress", sources.grid_stress],
    ["Homes, batteries, telemetry", sources.fleet],
    ["Dispatch", sources.dispatch],
    ...(sources.meters?.startsWith("REAL") ? [["Per-home load", sources.meters]] : []),
  ];

  return (
    <div className="summary">
      <section className="panel" aria-labelledby="run-title">
        <h2 id="run-title">Across the three days</h2>
        <p className="note">
          {delivered.toFixed(1)} of {asked.toFixed(1)} kWh planned, in {events} home events.
          {data.measurement && ` Real meters show homes were using enough for ${data.measurement.physically_possible_kwh.toFixed(1)} kWh.`}
        </p>
        <h3>Why homes were not called</h3>
        <ul className="bars">
          {rows.map(([group, n]) => (
            <li key={group}>
              <span>{group}</span>
              <span className="bar-track"><i style={{ width: `${(n / widest) * 100}%` }} /></span>
              <span className="num">{n}</span>
            </li>
          ))}
        </ul>
        <p className="note small">Counts are home-hours across dispatch rounds.</p>
      </section>

      <section className="panel" aria-labelledby="rules-title">
        <h2 id="rules-title">Safety rules and settings</h2>
        <ul className="rules">
          <li>Opted-out homes are never called</li>
          <li>Homes without supply keep their battery</li>
          <li>Homes above {Math.round(safety.max_outage_risk * 100)}% outage risk are held back</li>
          <li>Battery stays above {Math.round(safety.reserve_fraction * 100)}% charge, judged on a reading lowered by {Math.round(safety.soc_estimate_margin * 100)} points and after {Math.round((1 - safety.inverter_efficiency) * 100)}% inverter losses</li>
          <li>One event per home per day</li>
          <li>Battery readings older than {safety.max_telemetry_age_minutes} minutes are not trusted</li>
          <li>No home shifts more than its own load, so nothing is exported</li>
        </ul>
        {gate && (
          <>
            <h3>Independent safety gate</h3>
            <p className="note small">
              Every call is re-checked by separate code before it counts: {gate.approved_calls} approved, {gate.vetoes} blocked.{" "}
              {gate.reserve_breaches === 0
                ? "No call ended below the reserve on the simulated true charge."
                : `${gate.reserve_breaches} calls ended below the reserve on the simulated true charge (lowest ${Math.round(gate.worst_end_soc * 100)}%).`}
            </p>
          </>
        )}
        <h3>Set by hand <Tag kind="assumption" /></h3>
        <ul className="rules">
          <li>Shift {Math.round(assumptions.grid_shift_fraction * 100)}% of forecast load in a grid-stress hour</li>
          <li>{Math.round(assumptions.fleet_availability * 100)}% of opted-in homes assumed usable when planning</li>
        </ul>
        <h3>Risk model on real outages</h3>
        <p className="note small">Separates hours before a cut from other supply-on hours with AUC {om.auc_supply_on?.toFixed(2)} in this run's held-out period.</p>
      </section>

      <section id="sources" className="panel" aria-labelledby="sources-title">
        <h2 id="sources-title">What is real</h2>
        <ul className="sources">
          {sourceRows.map(([name, label]) => (
            <li key={name}>
              <div><strong>{name}</strong> <Tag kind={name === "Grid stress" && label.startsWith("REAL") ? "proxy" : sourceTag(label)} /></div>
              <p className="note small">{label.replace(/^(REAL|SYNTHETIC|SIMULATED:?)\s*/, "").replace(/^./, (c) => c.toUpperCase())}</p>
            </li>
          ))}
          <li>
            <div><strong>Calls and SMS, real payments, bench hardware, real feeder network data</strong> <Tag kind="roadmap" /></div>
          </li>
        </ul>
      </section>
    </div>
  );
}
