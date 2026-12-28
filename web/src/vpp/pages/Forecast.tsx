import type { ForecastView, Scores } from "../api";
import { TimeChart } from "../charts";
import { int, kw, needText, num, pct } from "../format";
import { useView } from "../store";
import { Facts, PageHead, Section, Show, Tag, TodaysEvent } from "../ui";

function ScoreTable({ test, used, labels, caption }: { test: Record<string, Scores>; used: string; labels: Record<string, string>; caption: string }) {
  const evening = Object.values(test).some((s) => s.evening_mae !== undefined);
  return (
    <div className="v-tablewrap" tabIndex={0} role="group" aria-label={caption}>
      <table className="v-table">
        <caption className="sr-only">{caption}</caption>
        <thead><tr><th scope="col">Method</th><th scope="col" className="n">Average error</th><th scope="col" className="n">Error with large misses counted more</th>{evening && <th scope="col" className="n">Average error, evening</th>}</tr></thead>
        <tbody>{Object.entries(test).sort((a, b) => a[1].mae - b[1].mae).map(([k, s]) => (
          <tr key={k} className={k === used ? "on" : undefined}><th scope="row">{labels[k] ?? k.replace(/_/g, " ")} {k === used && <Tag tone="good">In use</Tag>}</th>
            <td className="n">{kw(s.mae, 2)}</td><td className="n">{kw(s.rmse, 2)}</td>{evening && <td className="n">{kw(s.evening_mae, 2)}</td>}</tr>
        ))}</tbody>
      </table>
    </div>
  );
}

export function Forecast() {
  const view = useView<ForecastView>("/forecast");
  return (
    <>
      <PageHead title="Forecast for today"><p>Made at the end of yesterday, from past readings and the weather forecast issued then. All readings and weather are synthetic.</p></PageHead>
      <Show of={view} what="the forecast">{(d) => {
        const m = d.metrics, best = m.test[m.method], n = d.need, h = d.need_high;
        const touches = d.demand.p50.some((x, i) => x - d.supply[i]! > 0.005);
        return (
          <>
            <Section id="demand" title={!n.needed ? (touches ? "Demand is expected to pass supply only slightly" : "Demand is expected to stay under supply") : n.drivers.includes("supply gap") ? `Demand is expected to pass supply from ${n.start} to ${n.end}` : `Load is expected to pass the transformer's rating from ${n.start} to ${n.end}`} aside={<TodaysEvent />}
              lede={<>{n.needed ? <>Middle forecast: {needText(n)}. The worst quarter hour needs {kw(n.peak_kw)}.</> : "Middle forecast: nothing large enough to plan an event for."}{h.needed ? <> If demand runs high: {needText(h)}, from {h.start} to {h.end}.</> : null}</>}>
              <TimeChart title="Demand and supply" from={0} to={96} min={0} height={320}
                note={d.actual ? "The event has run, so what really happened in the simulation is shown too." : d.actual_note}
                band={{ low: d.demand.p10, high: d.demand.p90, label: "Likely range of demand" }}
                window={n.needed ? [n.start_block!, n.end_block!] : undefined} windowLabel="Short"
                series={[
                  { key: "p50", label: "Demand, middle forecast", values: d.demand.p50, tone: "with" },
                  { key: "supply", label: "Power available, including solar", values: d.supply, tone: "supply" },
                  ...(d.actual ? [{ key: "actual", label: "Demand that happened, without the event", values: d.actual, tone: "without" as const, dash: true }] : [{ key: "mean", label: "Average of the last 7 days", values: d.last_7_days_mean, tone: "without" as const, dash: true }]),
                ]} />
              <p className="v-after">No real supply plan was available, so the power available is our assumption: a firm {kw(d.firm_kw)}, which is {num(d.firm_ratio, 2)} times this street's usual evening peak, plus wind and rooftop solar. The forecast reads what the transformer meters recorded, recharging and earlier events included. A power cut counts as a missing reading, not as low demand.</p>
            </Section>
            <Section title="Sun and wind" lede={<>Solar on these lines is nearly gone when an evening shortage starts. Wind is expected to add {kw(d.wind_kw)}, against {kw(d.wind_average_kw)} on an average day.</>}>
              <TimeChart title="Rooftop solar on this neighbourhood" note="Forecast from cloud and season, with its range." from={20} to={80} min={0} height={210} digits={2}
                band={{ low: d.solar.low, high: d.solar.high, label: "Likely range of solar", tone: "solar" }}
                series={[{ key: "solar", label: "Solar, middle forecast", values: d.solar.p50, tone: "solar" }]} />
            </Section>
            <Section title="How good is this forecast?" lede={<>Five methods were tried. The choice was made on {m.split.validation_days} validation days, and the errors below come from {m.split.test_days} later days that played no part in it.</>}>
              <Facts items={[
                { label: "Average error", value: kw(best?.mae, 2), hint: "Whole neighbourhood, 15-minute average" },
                { label: "Average evening demand", value: kw(m.mean_evening_kw), hint: "For scale" },
                { label: "Error in the evening peak", value: kw(m.peak_error_kw, 2), hint: `Average over ${int(m.peak_error_days)} evenings` },
                { label: "Demand inside the likely range", value: pct(m.coverage_p10_p90), hint: d.many_neighbourhoods ? `This street only. The range aims for 80%. Over ${int(d.many_neighbourhoods.neighbourhoods)} neighbourhoods it held ${pct(d.many_neighbourhoods.coverage, 1)}${d.many_neighbourhoods.result === "FAIL" ? ", below our mark" : ""}` : "The range aims for 80%" },
              ]} />
              <h3 className="v-h3">Demand</h3>
              <ScoreTable test={m.test} used={m.method} labels={d.method_labels} caption="Demand forecast errors by method" />
              <h3 className="v-h3">Solar, in daylight</h3>
              <ScoreTable test={m.solar.test} used={m.solar.method} labels={{ yesterday: "Same time yesterday", clear_sky: "Clear sky", weather_forecast: "Weather forecast" }} caption="Solar forecast errors by method" />
              <p className="v-after">{num(m.missing_readings * 100, 1)}% of past readings are missing. {m.missing_rule} These errors describe a synthetic neighbourhood. They say nothing about a real one.</p>
            </Section>
          </>
        );
      }}</Show>
    </>
  );
}
