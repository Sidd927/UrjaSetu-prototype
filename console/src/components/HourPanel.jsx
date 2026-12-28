import { dispatchHours, fmtRs, fmtWhen, hourSentence, reasonCounts } from "../lib/derive.js";

export default function HourPanel({ data, hour, setStep }) {
  const rounds = dispatchHours(data.hours);
  const previous = [...rounds].reverse().find((h) => h.step < hour.step);
  const next = rounds.find((h) => h.step > hour.step);
  const reasons = reasonCounts(hour.homes);

  return (
    <section className="hour" aria-labelledby="hour-title">
      <h2 id="hour-title">{fmtWhen(hour.timestamp)}</h2>
      <p className="hour-sentence">{hourSentence(hour)}</p>
      <dl className="hour-figures">
        <div><dt>Asked for</dt><dd>{hour.target_kwh.toFixed(2)} kWh</dd></div>
        <div><dt>Planned</dt><dd>{hour.delivered_kwh.toFixed(2)} kWh</dd></div>
        {data.measurement && <div><dt>Real load allowed</dt><dd>{hour.possible_kwh.toFixed(2)} kWh</dd></div>}
        {data.settlement && <div><dt>Indicative credits</dt><dd>{fmtRs(hour.homes.reduce((sum, h) => sum + (h.credit_rs ?? 0), 0))}</dd></div>}
        <div><dt>Forecast load</dt><dd>{hour.p50_kw.toFixed(1)} kW</dd></div>
        <div><dt>Day-ahead price</dt><dd>{hour.price_rs_kwh != null ? `Rs ${hour.price_rs_kwh.toFixed(2)}` : "No data"}</dd></div>
      </dl>
      {reasons.length > 0 && (
        <>
          <h3>Held back this hour</h3>
          <ul className="hour-reasons">
            {reasons.map(([group, n]) => <li key={group}><span>{group}</span><span>{n}</span></li>)}
          </ul>
        </>
      )}
      <div className="hour-nav">
        <button type="button" className="button" disabled={!previous} onClick={() => setStep(previous.step)}>Previous dispatch</button>
        <button type="button" className="button" disabled={!next} onClick={() => setStep(next.step)}>Next dispatch</button>
      </div>
    </section>
  );
}
