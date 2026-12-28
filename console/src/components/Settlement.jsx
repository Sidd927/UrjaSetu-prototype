import { useState } from "react";
import { fmtRs } from "../lib/derive.js";
import Tag from "./Tag.jsx";

const pct = (value) => `${Math.round(value * 100)}%`;

// One row per estimate, on a shared kWh axis: what was added to the meters against what the method measured.
function EstimatePlot({ run, injected }) {
  const top = Math.max(run.ci_high, injected, 0.05) * 1.15;
  const low = Math.min(run.ci_low, 0);
  const x = (value) => 12 + ((value - low) / (top - low)) * 576;
  return (
    <svg className="estimate" viewBox="0 0 600 74" role="img" aria-label={`Measured ${run.saved_kwh_per_event.toFixed(2)} kilowatt hours per event, 95% interval ${run.ci_low.toFixed(2)} to ${run.ci_high.toFixed(2)}. Added to the meters: ${injected.toFixed(2)}.`}>
      <line className="grid" x1={x(0)} x2={x(0)} y1={4} y2={52} />
      <text className="axis" x={x(0)} y={68} textAnchor="middle">0</text>
      <line className="interval" x1={x(run.ci_low)} x2={x(run.ci_high)} y1={28} y2={28} />
      <circle className="estimate-dot" cx={x(run.saved_kwh_per_event)} cy={28} r={6} />
      <path className="estimate-true" d={`M${x(injected)} 12v32`} />
      <text className="axis" x={x(run.ci_low)} y={68} textAnchor="middle">{run.ci_low.toFixed(2)}</text>
      <text className="axis" x={x(run.ci_high)} y={68} textAnchor="middle">{run.ci_high.toFixed(2)}</text>
    </svg>
  );
}

function Measurement({ m }) {
  const { run, validation } = m;
  return (
    <div>
      <h3>Can we measure a saving?</h3>
      <p className="note">
        Homes rotation left out are compared with called homes in the same hour. This run adds a test response of {m.injected_kwh_per_event.toFixed(2)} kWh to real meters and measures {run.saved_kwh_per_event.toFixed(2)} kWh per event. No household has actually responded yet, so this tests the method only.
      </p>
      <EstimatePlot run={run} injected={m.injected_kwh_per_event} />
      <ul className="legend">
        <li><i className="key key-dot" />Measured, 95% interval {run.ci_low.toFixed(2)} to {run.ci_high.toFixed(2)} kWh</li>
        <li><i className="key key-true" />Test response added</li>
      </ul>
      <p className="note small">{run.called_events} called events against {run.control_readings} control readings. Comparing against usual load alone gives {run.baseline_only_kwh_per_event.toFixed(2)} kWh.</p>
      {validation && (
        <>
          <h3>Tested on past days of real meters</h3>
          <div className="table-wrap flat" tabIndex={0} role="region" aria-label="Method test by study length">
            <table>
              <thead>
                <tr><th scope="col">Study length</th><th scope="col" className="num">False alarms</th><th scope="col" className="num">Finds {validation[0].injected_kwh} kWh</th><th scope="col" className="num">Interval holds truth</th><th scope="col" className="num">Margin</th></tr>
              </thead>
              <tbody>
                {validation.map((v) => (
                  <tr key={v.days}>
                    <td>{v.days} days</td>
                    <td className="num">{pct(v.false_alarm_rate)}</td>
                    <td className="num">{pct(v.detection_rate)}</td>
                    <td className="num">{pct(v.interval_contains_truth)}</td>
                    <td className="num">±{v.interval_half_width_kwh.toFixed(3)} kWh</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="note small">{validation[0].runs} random studies per length. A sound test has about 5% false alarms and 95% of intervals holding the truth.</p>
        </>
      )}
      <div className="tags"><span>Meters <Tag kind="real" /></span><span>Response <Tag kind="simulated" /></span></div>
    </div>
  );
}

function Economics({ st }) {
  const ue = st.unit_economics;
  const latest = st.yearly_spread?.[st.yearly_spread.length - 1];
  const rows = [
    ["Energy value, or credits to the home", ue.energy_value_rs, ue.credits_rs],
    ["Flexibility incentive, unverified, on fleet-average firm kW", ue.flexibility_incentive_rs, ue.flexibility_incentive_rs * st.assumptions.household_share],
    ["Battery losses, bought at retail", null, -ue.household_losses_rs],
    ["Retrofit and messaging", -(ue.retrofit_rs + ue.messaging_rs), null],
  ];
  return (
    <div>
      <h3>Do the credits add up?</h3>
      <p className="note">
        In these three days, {st.events} events earn {fmtRs(st.credits_rs)} in indicative credits, while the extra energy to recharge batteries costs those homes {fmtRs(st.household_loss_cost_rs)}. {st.events_with_negative_value} events lose money on price alone, and {st.negative_events_feeder_only} of those only ease a local feeder peak, which a market price cannot show.
      </p>
      <div className="table-wrap flat" tabIndex={0} role="region" aria-label="One home for one year">
        <table>
          <caption>One home for one year, roughly scaled from these 3 days</caption>
          <thead>
            <tr><th scope="col">Rs per year</th><th scope="col" className="num">Whole system</th><th scope="col" className="num">Household</th></tr>
          </thead>
          <tbody>
            {rows.map(([name, system, home]) => (
              <tr key={name}><td>{name}</td><td className="num">{system == null ? "" : fmtRs(system)}</td><td className="num">{home == null ? "" : fmtRs(home)}</td></tr>
            ))}
            <tr className="row-total"><td>Net on energy value alone</td><td className="num">{fmtRs(ue.system_net_energy_only_rs)}</td><td className="num">{fmtRs(ue.household_net_energy_only_rs)}</td></tr>
            <tr className="row-total"><td>Net with incentive, no battery wear</td><td className="num">{fmtRs(ue.system_net_with_incentive_low_wear_rs)}</td><td className="num">{fmtRs(ue.household_net_with_incentive_low_wear_rs)}</td></tr>
            <tr className="row-total"><td>Net with incentive, full battery wear</td><td className="num">{fmtRs(ue.system_net_with_incentive_high_wear_rs)}</td><td className="num">{fmtRs(ue.household_net_with_incentive_high_wear_rs)}</td></tr>
          </tbody>
        </table>
      </div>
      <p className="note small">
        A home needs a credit of at least {fmtRs(ue.break_even_credit_rs_per_kwh)} per kWh shifted just to pay for the extra electricity it buys to refill its battery; the scenario lab counts that cost the same way. The incentive is priced on {ue.firm_kw_per_home.toFixed(3)} kW of firm power per home, what the whole fleet relieves in an average event hour, since only some homes are called in any hour.
        {" "}Running the programme costs {fmtRs(ue.cost_per_kwh_shifted_rs)} per kWh shifted.
        {latest && ` In ${latest.year}, the latest year of price data, an average evening kWh was worth ${fmtRs(latest.value_rs_kwh)} after buying its replacement in solar hours with losses.`}
        {" "}Prices assume batteries recharge in solar hours, which needs recharge control. This table counts no value for backup kept or feeder upgrades avoided; the section below tests those.
      </p>
      <div className="tags"><span>Prices <Tag kind="proxy" /></span><span>Costs and shares <Tag kind="assumption" /></span></div>
    </div>
  );
}

const signed = (value) => `${value > 0 ? "+" : ""}${Math.round(value)}`;
const RECORDS = { pune: "Pune outages", harsh: "Harshest quarter of locations" };

function ValueStreams({ values }) {
  const [choice, setChoice] = useState("pune");
  const v = values[choice];
  const unit = v.cost_per_critical_hour;
  const lowVoltage = v.low_voltage_home_hours;
  const rows = [
    ["Energy price spread", v.streams.energy_value_rs, "Real prices, 3 demo days' value per kWh"],
    ["DISCOM flexibility payment", v.streams.flexibility_payment_rs, `Unverified rate, on ${v.firm_kw_per_home.toFixed(3)} kW firm per home`],
    ["Transformer upgrade put off", v.streams.deferred_upgrade_rs, v.peak_fall_kw_per_home > 0 ? "On the twin's fall in peak" : "Nothing: the twin finds no fall in peak"],
  ];
  return (
    <div className="subpanel">
      <header className="panel-head">
        <div>
          <h3>What might pay for it?</h3>
          <p className="note">Backup-first with an automatic switch, per home per year, from the year-long study. These are planning values to replace with real quotes.</p>
        </div>
        <div className="segments" role="group" aria-label="Choose outage record for value">
          {Object.keys(values).map((key) => (
            <button key={key} type="button" className="segment" aria-pressed={choice === key} onClick={() => setChoice(key)}>{RECORDS[key] ?? key}</button>
          ))}
        </div>
      </header>
      <div className="table-wrap flat" tabIndex={0} role="region" aria-label="Value streams">
        <table>
          <thead><tr><th scope="col">Stream</th><th scope="col" className="num">Rs per home per year</th><th scope="col">Basis</th></tr></thead>
          <tbody>
            {rows.map(([name, value, basis]) => <tr key={name}><td>{name}</td><td className="num">{fmtRs(value)}</td><td>{basis}</td></tr>)}
            <tr><td>Switch and messaging</td><td className="num">{fmtRs(-(v.costs.switch_rs + v.costs.messaging_rs))}</td><td>Planning values</td></tr>
            <tr><td>Battery wear, if counted in full</td><td className="num">{fmtRs(-v.costs.battery_wear_high_rs)}</td><td>Planning values</td></tr>
            <tr className="row-total"><td>Left to be paid, with full wear</td><td className="num">{fmtRs(v.gap_rs)}</td><td>{fmtRs(v.gap_no_wear_rs)} with no wear</td></tr>
            <tr><td>Backup value, if a critical hour is worth {fmtRs(v.assumptions.backup_value_low_rs_per_hour)} to {fmtRs(v.assumptions.backup_value_high_rs_per_hour)}</td><td className="num">{fmtRs(v.backup_value_low_rs)} to {fmtRs(v.backup_value_high_rs)}</td><td>On {Math.round(v.critical_hours_gained)} critical hours gained</td></tr>
          </tbody>
        </table>
      </div>
      <ul className="findings">
        {v.break_even_rs_per_hour != null && <li>The scheme breaks even if a critical hour gained is worth {fmtRs(v.break_even_rs_per_hour)} to someone. That is the price to test with households.</li>}
        {unit.automatic_switch_rs != null && unit.bigger_battery_rs != null && <li>Each critical hour gained costs about {fmtRs(unit.automatic_switch_rs)} with a switch and {fmtRs(unit.bigger_battery_rs)} with a bigger battery, which also keeps full load on.</li>}
        {unit.ask_by_call_or_sms_rs != null && <li>Asking by call or SMS costs about {fmtRs(unit.ask_by_call_or_sms_rs)} per critical hour gained, if half of homes act.</li>}
        {lowVoltage && <li>UrjaSetu does not replace reinforcement. Upgrading the weak feeder costs about {fmtRs(v.yearly_cost.reinforcement_rs)} per home per year and takes low-voltage home-hours from {Math.round(lowVoltage.weak_feeder)} to {Math.round(lowVoltage.after_reinforcement)}. Backup-first changes them by {signed(lowVoltage.with_backup_first_change_low)} to {signed(lowVoltage.with_backup_first_change_high)} across fleets. Reinforcement does nothing for cuts from upstream, which is what backup-first addresses.</li>}
      </ul>
      <p className="note small">The home also pays about {fmtRs(v.household_losses_rs)} a year at retail for battery losses on what it shifted. Those losses are already in the energy line, so they are not counted twice. Flexibility payments assume a programme that would accept this fleet.</p>
      <div className="tags"><span>Prices <Tag kind="proxy" /></span><span>Costs, rates and values <Tag kind="assumption" /></span><span>Hours gained <Tag kind="simulated" /></span></div>
    </div>
  );
}

export default function Settlement({ data }) {
  const { measurement: m, settlement: st, value_streams: values } = data;
  if (!m && !st) return null;
  return (
    <section id="settle" className="panel" aria-labelledby="settle-title">
      <header className="panel-head">
        <div>
          <h2 id="settle-title">Measure and settle</h2>
          <p className="note">Indicative figures. No money moves, and there is no real tariff or contract behind them.</p>
        </div>
      </header>
      <div className="settle-grid">
        {m && <Measurement m={m} />}
        {st && <Economics st={st} />}
      </div>
      {values && <ValueStreams values={values} />}
    </section>
  );
}
