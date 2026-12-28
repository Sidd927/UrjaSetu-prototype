import { useState } from "react";
import { backupRows, reliabilityRows } from "../lib/derive.js";
import Tag from "./Tag.jsx";

const GROUPS = { pune: "Pune outages", harsh: "Harshest quarter of locations" };
const share = (value) => `${(value * 100).toFixed(1)}%`;

export default function Reliability({ study }) {
  const [choice, setChoice] = useState("pune");
  if (!study) return null;
  const group = study.groups[choice];
  const rows = reliabilityRows(group);
  const hard = group.scenarios.urjasetu_hard_case;
  const sample = group.scenarios.urjasetu;
  const stressRate = sample.outage_rate_stress_hours?.mean;
  const otherRate = sample.outage_rate_other_hours?.mean;
  const [base] = rows;
  const immediate = rows.find((row) => row.key === "urjasetu");
  const backup = backupRows(group);
  const firstBackup = backup.find((row) => row.key === "backup_first");
  const shedOnly = backup.find((row) => row.key === "critical_shed_only");
  const asked = backup.find((row) => row.key === "backup_first_prompted");
  const battery = backup.find((row) => row.key === "extra_battery");
  const defaultRecharge = rows.find((row) => row.key === "urjasetu_default");
  const low = group.scenarios.backup_first_critical_25;
  const high = group.scenarios.backup_first_critical_60;
  const hardBackup = group.scenarios.backup_first_hard_case;
  const quiet = rows.find((row) => row.key === "urjasetu_quiet_recharge");
  const fmtHour = (hour) => `${String(hour).padStart(2, "0")}:00`;

  return (
    <section id="reliability" className="panel" aria-labelledby="reliability-title">
      <header className="panel-head">
        <div>
          <h2 id="reliability-title">Does it make supply more reliable?</h2>
          <p className="note">
            Not by preventing outages: nothing here shows peak relief causing fewer cuts. A year of real outages, {study.start} to {study.end}, replayed against {study.fleets} random simulated fleets of {study.homes} homes, shows what the feeder gains and what home backup pays.
          </p>
        </div>
        <div className="segments" role="group" aria-label="Choose outage record">
          {Object.entries(GROUPS).map(([key, text]) => (
            <button key={key} type="button" className="segment" aria-pressed={choice === key} onClick={() => setChoice(key)}>{text}</button>
          ))}
        </div>
      </header>

      <div className="table-wrap flat" tabIndex={0} role="region" aria-labelledby="reliability-title">
        <table>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col" className="num">Backup served</th>
              <th scope="col" className="num">Worst home, extra hours a year without backup</th>
              <th scope="col" className="num">Feeder hours over threshold</th>
              <th scope="col" className="num">Energy over threshold, kWh</th>
              <th scope="col" className="num">Stress-hour load relieved</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.key} className={row.key === "no_coordination" ? "row-total" : ""}>
                <td>{row.name}</td>
                <td className="num">{share(row.served)}</td>
                <td className="num">{row.worstHours == null ? "Baseline" : Math.round(row.worstHours)}</td>
                <td className="num">{Math.round(row.hoursOver)}</td>
                <td className="num">{Math.round(row.kwhOver)}</td>
                <td className="num">{row.relief == null ? "Baseline" : share(row.relief)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ul className="findings">
        {immediate.kwhOver > base.kwhOver && <li>Recharging straight after a call returns the energy, plus battery losses, in the next hours, so the feeder ends up worse than with no scheme.</li>}
        {quiet && quiet.kwhOver < base.kwhOver && quiet.served < immediate.served && <li>Holding the recharge until quiet hours ({fmtHour(study.quiet_hours[0])} to {fmtHour(study.quiet_hours[study.quiet_hours.length - 1] + 1)}, chosen from earlier load) is what relieves the feeder, and leaving batteries lower for longer is what costs the backup.</li>}
        {hard && <li>If homes back up {study.hard_case.load_factor} times the assumed load on batteries aged to {Math.round(study.hard_case.capacity_factor * 100)}% of capacity, batteries alone serve {share(hard.backup_served_share_base.mean)} of backup, and {share(hard.backup_served_share.mean)} with UrjaSetu.</li>}
        {stressRate != null && <li>Cuts happen in {share(stressRate)} of grid-stress hours and {share(otherRate)} of other hours at these locations, which alone does not show that stress causes them.</li>}
      </ul>
      <p className="note small">
        An hour counts as a full hour of outage if any minute had no supply, so backup shortfalls lean pessimistic. The threshold is the 85th percentile of past load, not a transformer rating. The harsher record puts Pune load and homes on other locations' real outages, on the same dates.
      </p>
      <div className="tags">
        <span>Outages and load <Tag kind="real" /></span>
        <span>Prices <Tag kind="proxy" /></span>
        <span>Homes, batteries and their response <Tag kind="simulated" /></span>
      </div>

      {firstBackup && (
        <div id="backup-first" className="subpanel">
          <h3>Keeping essentials on: backup-first</h3>
          <p className="note">
            When a battery falls below half its usable charge during a cut, the home keeps only its critical load, assumed to be {Math.round(study.shed.critical_share * 100)}% of backed-up load: lights, phones and a fan. Outages stay the same. The same battery lasts longer for less.
          </p>
          <div className="table-wrap flat" tabIndex={0} role="region" aria-label="Critical load served">
            <table>
              <thead>
                <tr>
                  <th scope="col">Case</th>
                  <th scope="col" className="num">Critical load served</th>
                  <th scope="col" className="num">In the evening, 18:00 to 23:00</th>
                  <th scope="col" className="num">Full load served</th>
                  <th scope="col" className="num">Critical hours gained a year, range across fleets</th>
                  <th scope="col">Needs</th>
                </tr>
              </thead>
              <tbody>
                {backup.map((row) => (
                  <tr key={row.key} className={row.key === "no_coordination" ? "row-total" : ""}>
                    <td>{row.name}</td>
                    <td className="num">{share(row.critical)}</td>
                    <td className="num">{share(row.evening)}</td>
                    <td className="num">{share(row.full)}</td>
                    <td className="num">{row.gain == null ? "Baseline" : `${Math.round(row.gain)} (${Math.round(row.gainLow)} to ${Math.round(row.gainHigh)})`}</td>
                    <td>{row.hardware}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="findings">
            <li>Essentials gain because other loads lose. Full-load backup falls from {share(base.served)} to {share(firstBackup.full)}, and a household may not accept that trade.</li>
            {shedOnly && shedOnly.gain >= firstBackup.gain && <li>Shedding produces this gain, not the peak calls: shedding alone gains {Math.round(shedOnly.gain)} hours against {Math.round(firstBackup.gain)} with calls.</li>}
            {asked && <li>Asking by call or SMS needs no hardware. If half of homes act, the gain is {Math.round(asked.gain)} hours. That half is a planning value, and nobody has measured it.</li>}
            {battery && <li>Half as much battery again gains {Math.round(battery.gain)} hours and keeps full load on, at a far higher cost. See "What might pay for it".</li>}
            {low && high && <li>If the critical share is {Math.round(study.shed.critical_shares[0] * 100)}% or {Math.round(study.shed.critical_shares[1] * 100)}% instead, critical load served is {share(low.critical_served_share.mean)} or {share(high.critical_served_share.mean)}.</li>}
            {hardBackup && <li>On the hard case, critical load served goes from {share(hardBackup.critical_served_share_base.mean)} to {share(hardBackup.critical_served_share.mean)}.</li>}
            {defaultRecharge && immediate && <li>The default recharge now waits for quiet hours and starts early if the risk model flags a home. It recovers part of what waiting costs: {share(defaultRecharge.served)} backup against {share(quiet.served)} when always waiting. Charging ahead cannot beat no coordination here, because those homes already charge whenever supply is on.</li>}
          </ul>
          <div className="tags">
            <span>Outages <Tag kind="real" /></span>
            <span>Critical share and compliance <Tag kind="assumption" /></span>
            <span>Batteries and shedding <Tag kind="simulated" /></span>
          </div>
        </div>
      )}
    </section>
  );
}
