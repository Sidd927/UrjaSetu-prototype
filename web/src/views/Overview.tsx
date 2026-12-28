import { motion, useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";
import { api, type Bundle } from "../api";
import type { Focus } from "../App";
import { FeederDiagram } from "../components/FeederDiagram";
import { clock, inr, n, pct, signed } from "../format";
import { useBenchmark } from "../landing/data";
import { EASE } from "../ui/motion";
import { seedSpread, spreadSentence, spreadTone, verdictCounts } from "../ui/SeedSpread";

/* eslint-disable @typescript-eslint/no-explicit-any */
export function featuredDay(b: Bundle): number {
  const evs = b.events.filter((e) => e.status === "EVENT" && e.selected > 0);
  if (!evs.length) return 0;
  return evs.reduce((a, e) => (e.delivered_kwh > a.delivered_kwh ? e : a)).day;
}

export function verdictSentence(b: Bundle): { text: string; tone: "benefit" | "harm" | "neutral" } {
  const h = b.summary.headline;
  if (h.verdict === "NET BENEFIT") return { text: `Critical-load interruptions fell by ${n(h.avoided, 1)} household-hours`, tone: "benefit" };
  if (h.verdict === "NET HARM") return { text: `Critical-load interruptions rose by ${n(-h.avoided, 1)} household-hours`, tone: "harm" };
  return { text: "No material change in critical-load interruptions", tone: "neutral" };
}

/** Event-day selector shared by the evening views: event evenings as chips, every day in a select. */
export function DayPicker({ bundle, day, setDay, label = "Evening" }: { bundle: Bundle; day: number; setDay: (d: number) => void; label?: string }) {
  const evDays: number[] = bundle.events.filter((e) => e.status === "EVENT" && e.selected > 0).map((e) => e.day);
  return (
    <div className="daypicker">
      <span className="xsmall muted">{label}</span>
      {evDays.length > 0 && (
        <div className="seg" role="group" aria-label="Event evenings">
          {evDays.slice(0, 12).map((d) => <button key={d} type="button" aria-pressed={d === day} onClick={() => setDay(d)}>Day {d}</button>)}
        </div>
      )}
      <select aria-label={`${label}: any day`} value={day} onChange={(e) => setDay(Number(e.target.value))}>
        {Array.from({ length: bundle.summary.season_days }, (_, d) => <option key={d} value={d}>Day {d}{evDays.includes(d) ? " · event" : ""}</option>)}
      </select>
    </div>
  );
}

function anatomy(b: Bundle, day: number, decisions: any[]) {
  const ts = b.timeseries, rating: number = ts.rating_kw, cfg = b.config.dispatch;
  const ev = b.events.find((e: any) => e.day === day);
  const nDt: number = b.summary.transformers;
  let pkB = 0, pkU = 0, outB = 0, outU = 0, rebound = 0;
  const wEnd = ev?.window?.[1] ?? 96;
  for (let k = 0; k < nDt; k++) {
    for (let t = day * 96 + 64; t < day * 96 + 96; t++) {
      pkB = Math.max(pkB, ts.baseline_prospective_kw[k][t]); pkU = Math.max(pkU, ts.urjasetu_prospective_kw[k][t]);
      if (ts.baseline_cause[k][t]) outB += 15;
      if (ts.urjasetu_cause[k][t]) outU += 15;
      if (t % 96 >= wEnd) rebound += Math.max(0, ts.urjasetu_prospective_kw[k][t] - ts.baseline_prospective_kw[k][t]) * 0.25;
    }
  }
  const c = (d: string) => decisions.filter((x) => x.decision === d).length;
  const excl = c("EXCLUDED") + c("VETOED") + c("BLOCKED");
  const passed = c("SELECTED") + c("ELIGIBLE_NOT_SELECTED");
  const reasonCount: Record<string, number> = {};
  decisions.filter((x) => x.decision === "EXCLUDED").forEach((x) => { const r = x.reasons?.[0]?.code; if (r && r !== "EXCL_NO_CONSENT") reasonCount[r] = (reasonCount[r] ?? 0) + 1; });
  const topReason = Object.entries(reasonCount).sort((a, b2) => b2[1] - a[1])[0];
  const fPeak = ev?.forecast_peak_kw ? Math.max(...ev.forecast_peak_kw) / rating : null;
  const flagged = ev?.dt_required_kw ? ev.dt_required_kw.filter((x: number) => x > 0).length : 0;
  return { ev, fPeak, trig: cfg.trigger_loading, flagged, nDt, checked: decisions.length, passed, excl, topReason, pkB: pkB / rating, pkU: pkU / rating, outB, outU, rebound };
}

function Anatomy({ b, day, decisions }: { b: Bundle; day: number; decisions: any[] | null }) {
  const reduce = useReducedMotion();
  if (!decisions) return <div className="skeleton" style={{ height: 156 }} aria-label="Loading the evening" />;
  const a = anatomy(b, day, decisions);
  const isEvent = a.ev?.status === "EVENT";
  const outDelta = a.outB - a.outU;
  const steps = [
    { k: "Forecast", tone: "amber", v: a.fPeak !== null ? `${n(a.fPeak * 100, 0)}%` : "n/a", d: `highest day-ahead forecast peak, as a share of rating. Events are considered above ${n(a.trig * 100, 0)}%.`, tag: "forecast" },
    { k: "Stress", tone: a.flagged ? "red" : "neutral", v: `${a.flagged} of ${a.nDt}`, d: a.ev?.shortfall_announced ? "transformers need relief; a supply shortfall was also announced." : "transformers flagged as needing relief.", tag: "sim" },
    { k: "Safety gates", tone: "neutral", v: `${a.passed} of ${a.checked}`, d: `inverter homes passed every rule. ${a.excl} were excluded${a.topReason ? `; most often: ${(b.reference.reasons[a.topReason[0]]?.en ?? a.topReason[0]).replace(/\.$/, "").toLowerCase()}` : ""}.`, tag: "sim" },
    { k: "Selected", tone: "blue", v: isEvent ? `${a.ev.selected}` : "0", d: isEvent ? `homes called, in staggered slots ${clock(a.ev.window[0])}–${clock(a.ev.window[1])}; ${a.ev.vetoes} blocked by the gate.` : `${a.ev?.status_reason ?? "No event"}.`, tag: "sim" },
    { k: "Intervention", tone: "blue", v: isEvent ? `${n(a.ev.delivered_kwh, 1)} kWh` : "0 kWh", d: isEvent && a.ev.outcomes ? Object.entries(a.ev.outcomes as Record<string, number>).map(([o, x]) => `${x} ${(b.reference.outcomes[o] ?? o).toLowerCase()}`).join(" · ") : "nothing was dispatched.", tag: "sim" },
    { k: "Result", tone: outDelta > 0 ? "green" : outDelta < 0 ? "red" : a.pkU < a.pkB - 0.003 ? "blue" : "neutral",
      v: outDelta ? `${outDelta > 0 ? "−" : "+"}${Math.abs(outDelta)} min` : `${n(a.pkB * 100, 0)}→${n(a.pkU * 100, 0)}%`,
      d: outDelta ? `transformer outage time this evening (${a.outB} → ${a.outU} DT-minutes). Rebound after the window: ${n(a.rebound, 1)} kWh.` : `highest evening loading, baseline → UrjaSetu; no change in outage time. Rebound after the window: ${n(a.rebound, 1)} kWh.`, tag: "sim" },
  ];
  return (
    <ol className="anatomy" aria-label={`Anatomy of day ${day}`}>
      {steps.map((s, i) => (
        <motion.li key={`${day}-${s.k}`} className={`anat ${s.tone}`} initial={reduce ? false : { opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, ease: EASE, delay: reduce ? 0 : i * 0.09 }}>
          <span className="anat-n num">{String(i + 1).padStart(2, "0")} · {s.k}</span>
          <span className="anat-v num">{s.v}</span>
          <span className="anat-d">{s.d}</span>
        </motion.li>
      ))}
    </ol>
  );
}

export function Overview({ bundle, onGo, focus }: { bundle: Bundle; onGo: (v: string, f?: Focus) => void; focus: Focus }) {
  const s = bundle.summary, led = bundle.ledger, f = led.flexibility;
  const [day, setDay] = useState(focus.day ?? featuredDay(bundle));
  const [decisions, setDecisions] = useState<any[] | null>(null);
  useEffect(() => { setDay(focus.day ?? featuredDay(bundle)); }, [bundle, focus.day]);
  useEffect(() => {
    let live = true;
    setDecisions(null);
    api.decisions(bundle.meta.run_id, day).then((d) => live && setDecisions(d)).catch(() => live && setDecisions([]));
    return () => { live = false; };
  }, [bundle, day]);
  const v = verdictSentence(bundle);
  const bench = useBenchmark();
  const spread = seedSpread(bench.state === "ready" ? bench.data : null, bundle.meta.scenario);
  const lost = f.failed_kwh + f.curtailed_kwh + (f.safety_cancelled_kwh ?? 0);
  const eligibleOnce = bundle.fairness.population.eligible_at_least_once;
  const rows: [string, number, number, number, string][] = [
    ["Critical-load household-hours", led.baseline.critical_interruption_household_hours, led.urjasetu.critical_interruption_household_hours, 1, "h"],
    ["Transformer overload trips", led.baseline.dt_trips, led.urjasetu.dt_trips, 0, ""],
    ["Supply shed (transformer-hours)", led.baseline.shed_dt_hours, led.urjasetu.shed_dt_hours, 1, "DT-h"],
    ["Energy above rating", led.baseline.dt_overload_kwh_above_rating, led.urjasetu.dt_overload_kwh_above_rating, 0, "kWh"],
  ];
  const maxFlow = Math.max(f.requested_kwh, f.rebound_extra_import_kwh, 1e-9);

  return (
    <>
      <section className="verdict ink" aria-labelledby="verdict-h">
        <div className="verdict-main">
          {spread && (
            <div className={`verdict-spread ${spreadTone(spread)}`}>
              <span className="tag sim">Simulated · {spread.seeds}-seed benchmark of “{bundle.meta.scenario.replaceAll("_", " ")}” at its default settings</span>
              <p className="verdict-spread-line">{spreadSentence(spread)}</p>
              <p className="xsmall">{verdictCounts(spread)}. One seed is one draw, and the run below is a single draw.</p>
            </div>
          )}
          <span className="tag sim">{spread ? "This run" : "Simulated result"} · synthetic feeder · seed {bundle.meta.seed}</span>
          <h1 id="verdict-h" className={`verdict-line ${v.tone}`}>{v.text}</h1>
          <p className="verdict-sub">
            {s.season_days} heat-wave days, paired against the same feeder with no coordination: same weather, outages and household
            behaviour. The headline counts hours in which a home's essential fans and lights had no supply.
          </p>

          {s.headline.verdict !== "NET BENEFIT" && (
            <p className="verdict-why">
              <b>Why:</b> {s.headline.verdict === "NET HARM"
                ? "typical causes are an outage soon after an event, which finds participants' batteries lower than in the baseline, and recharge rebound adding load. The ledger shows which applied here."
                : `most interruptions in this run come from fault outages and whole-transformer shedding, which a ${n(f.delivered_kwh, 0)} kWh battery contribution cannot prevent.`}
              {" "}<button type="button" className="btn quiet sm" onClick={() => onGo("reliability")}>Read the ledger →</button>
            </p>
          )}
        </div>
        <div className="verdict-cmp">
          <div className="cmp-h" aria-hidden="true"><span /><span>Baseline</span><span>UrjaSetu</span></div>
          <dl aria-label="Baseline against UrjaSetu, whole season">
          {rows.map(([k, b, u, d, unit]) => {
            const better = u < b - 1e-9, worse = u > b + 1e-9;
            return (
              <div key={k} className="cmp-row">
                <dt>{k}</dt>
                <dd className="num base"><span className="sr-only">Baseline: </span>{n(b, d)}</dd>
                <dd className={`num ${better ? "good" : worse ? "bad" : ""}`}><span className="sr-only">UrjaSetu: </span>{n(u, d)}<small> {unit}</small>
                  <span className="sr-only">{better ? " (lower than baseline)" : worse ? " (higher than baseline)" : " (unchanged)"}</span></dd>
              </div>
            );
          })}
          <div className="cmp-row"><dt>Reserve breaches</dt><dd className="num base"><span className="sr-only">Baseline: </span>–</dd><dd className={`num ${s.reserve_breaches ? "bad" : ""}`}><span className="sr-only">UrjaSetu: </span>{s.reserve_breaches}</dd></div>
          </dl>
        </div>
      </section>

      <section className="panel" aria-labelledby="anat-h">
        <header className="panel-h">
          <div>
            <h2 id="anat-h">Anatomy of an evening</h2>
            <p className="muted small">The six stages for one evening, from this run's own forecast, decisions and outcomes.</p>
          </div>
          <DayPicker bundle={bundle} day={day} setDay={setDay} />
        </header>
        <Anatomy b={bundle} day={day} decisions={decisions} />
      </section>

      <section className="panel" aria-labelledby="feeder-h">
        <header className="panel-h">
          <div>
            <h2 id="feeder-h">Who can actually help</h2>
            <p className="muted small">{s.simulated_homes} homes · {s.inverter_homes} own an inverter · {s.participating_homes} consented · {eligibleOnce} passed every safety rule on at least one evening.</p>
          </div>
          <button type="button" className="btn ghost sm" onClick={() => onGo("dispatch", { day })}>Inspect every decision for day {day} →</button>
        </header>
        <FeederDiagram bundle={bundle} day={day} decisions={decisions ?? []} onInspect={(hh) => onGo("dispatch", { day, hh })} />
      </section>

      <section className="panel" aria-labelledby="flow-h">
        <header className="panel-h">
          <div><h2 id="flow-h">From request to outcome, whole season</h2>
            <p className="muted small">Energy in kWh, all to the same scale. Delivered energy is grid import displaced during events.</p></div>
          <span className="tag sim">Simulated</span>
        </header>
        <div className="flowbars">
          {([
            ["Requested", f.requested_kwh, "req", `from ${f.home_events_called} home-evenings`],
            ["Delivered", f.delivered_kwh, "del", `${pct(f.delivery_ratio)} of requested`],
            ["Not delivered", lost, "lost", "no response, comms, devices, outages, safety cancels"],
            ["Recharge rebound", f.rebound_extra_import_kwh, "reb", "extra import afterwards as batteries recharge"],
          ] as [string, number, string, string][]).map(([k, val, c, d]) => (
            <div key={k} className="fb-row">
              <span className="fb-k">{k}</span>
              <span className="fb-track"><motion.span className={`fb-bar ${c}`} initial={{ width: 0 }} animate={{ width: `${(val / maxFlow) * 100}%` }} transition={{ duration: 0.7, ease: EASE }} /></span>
              <span className="fb-v num">{c === "reb" ? "+" : ""}{n(val, 0)} kWh</span>
              <span className="fb-d xsmall muted">{d}</span>
            </div>
          ))}
        </div>
        <div className="flow-net">
          <div><span className="xsmall muted">Net change in energy bought for the feeder</span><b className="num">{signed(f.net_import_change_kwh, 0)} kWh</b></div>
          <div><span className="xsmall muted">Critical household-hours avoided, net of failures and rebound</span><b className={`num ${v.tone}`}>{signed(s.headline.avoided, 1)} h</b></div>
        </div>
      </section>

      <section className="grid2">
        <div className="panel">
          <header className="panel-h"><h3>Safety record in this run</h3><span className="tag sim">Simulated</span></header>
          <table className="data"><tbody>
            <tr><td>Homes blocked by the independent safety gate</td><td className="r num">{s.safety_vetoes}</td></tr>
            <tr><td>Events that ended below a household's reserve</td><td className={`r num ${s.reserve_breaches ? "bad" : ""}`}>{s.reserve_breaches}</td></tr>
            <tr><td>Backed load left dark during events (cut-off reached)</td><td className="r num">{n(led.risk.event_caused_unserved_kwh, 2)} kWh</td></tr>
            <tr><td>Participants with more critical interruption than baseline</td><td className={`r num ${led.risk.participants_with_more_critical_unserved ? "bad" : ""}`}>{led.risk.participants_with_more_critical_unserved}</td></tr>
            <tr><td>Emergency stop used</td><td className="r">{s.estop_triggered ? "Yes" : "No"}</td></tr>
          </tbody></table>
          <p className="xsmall muted">Software policy checks inside a simulation, not certified electrical protection.</p>
        </div>
        <div className="panel">
          <header className="panel-h"><h3>Does it pay?</h3><span className="tag assume">Assumptions</span></header>
          <table className="data"><tbody>
            <tr><td>Resource value (costs vs avoided purchase), per year</td><td className={`r num ${s.resource_value_inr_per_year < 0 ? "bad" : "good"}`}>{inr(s.resource_value_inr_per_year)}</td></tr>
            <tr><td>Including assumed value of lost load</td><td className={`r num ${s.societal_value_inr_per_year < 0 ? "bad" : "good"}`}>{inr(s.societal_value_inr_per_year)}</td></tr>
            <tr><td>Forecast model used for dispatch</td><td className="r">{s.forecast_model}</td></tr>
            <tr><td>Typical forecast evening peak</td><td className="r num">{clock(s.forecast_peak_block_mode)}</td></tr>
          </tbody></table>
          <p className="xsmall muted">Prices and costs are assumptions. <button type="button" className="btn quiet sm" onClick={() => onGo("economics")}>See the economics →</button></p>
        </div>
      </section>
    </>
  );
}
