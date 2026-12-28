import { useEffect, useState, type ReactNode } from "react";
import { api, type Bundle } from "../api";
import { inr, MECH, n, pct, SEG, signed } from "../format";

/* eslint-disable @typescript-eslint/no-explicit-any */
const REL_ROWS: [string, string, string, number][] = [
  ["critical_interruption_household_hours", "Critical-load interruption (headline)", "household-h", 2],
  ["critical_unserved_kwh", "Critical (essential) energy not served", "kWh", 2],
  ["unserved_kwh", "All energy not served", "kWh", 1],
  ["dt_trips", "Transformer overload trips", "count", 0],
  ["trip_outage_dt_hours", "Transformer-hours out after trips", "DT-h", 2],
  ["shed_dt_hours", "Transformer-hours shed in supply shortfall", "DT-h", 2],
  ["dt_overload_kwh_above_rating", "Energy carried above transformer rating", "kWh", 1],
  ["dt_overload_hours", "Transformer-hours above rating", "DT-h", 1],
  ["feeder_peak_kw", "Feeder peak demand served", "kW", 1],
  ["grid_import_kwh", "Energy imported by homes", "kWh", 0],
];
const NEUTRAL_ROWS = new Set(["grid_import_kwh", "feeder_peak_kw"]);

function tone(v: number) { return v > 1e-9 ? "benefit" : v < -1e-9 ? "harm" : "neutral"; }

/** Horizontal bars on one shared scale. */
function Bars({ rows, unit = "kWh" }: { rows: [string, number, string, string?][]; unit?: string }) {
  const max = Math.max(1e-9, ...rows.map((r) => Math.abs(r[1])));
  return (
    <div className="flowbars">
      {rows.map(([k, v, c, d]) => (
        <div key={k} className="fb-row">
          <span className="fb-k">{k}</span>
          <span className="fb-track"><span className={`fb-bar ${c}`} style={{ width: `${(Math.abs(v) / max) * 100}%` }} /></span>
          <span className="fb-v num">{c === "reb" ? "+" : ""}{n(v, 1)} {unit}</span>
          {d && <span className="fb-d xsmall muted">{d}</span>}
        </div>
      ))}
    </div>
  );
}

/** Diverging bars around zero: negative values extend left in red, positive right in green. */
function Diverging({ rows, fmt }: { rows: { k: string; v: number; sub?: string; extra?: ReactNode }[]; fmt: (v: number) => string }) {
  const max = Math.max(1, ...rows.map((r) => Math.abs(r.v)));
  return (
    <div className="diverge" role="table">
      {rows.map((r) => (
        <div key={r.k} className="dv-row" role="row">
          <span className="dv-k" role="cell">{r.k}{r.sub && <span className="xsmall muted">{r.sub}</span>}</span>
          <span className="dv-track" role="cell" aria-label={fmt(r.v)}>
            <span className="dv-zero" />
            <span className={`dv-bar ${r.v < 0 ? "neg" : "pos"}`} style={r.v < 0 ? { right: "50%", width: `${(Math.abs(r.v) / max) * 50}%` } : { left: "50%", width: `${(r.v / max) * 50}%` }} />
          </span>
          <span className={`dv-v num ${r.v < 0 ? "bad" : "good"}`} role="cell">{fmt(r.v)}</span>
          {r.extra && <span role="cell">{r.extra}</span>}
        </div>
      ))}
    </div>
  );
}

export function Reliability({ bundle }: { bundle: Bundle }) {
  const led = bundle.ledger, f = led.flexibility, risk = led.risk;
  const [bench, setBench] = useState<any | null>(null);
  const [benchErr, setBenchErr] = useState(false);
  useEffect(() => { api.benchmark().then(setBench).catch(() => setBenchErr(true)); }, []);
  const bp = bench?.presets?.[bundle.meta.scenario];
  const lostRows = Object.entries(f.lost_kwh_by_reason as Record<string, number>).sort((a, b) => b[1] - a[1]);
  const maxLost = Math.max(1e-9, ...lostRows.map((r) => r[1]));
  return (
    <>
      <section className="panel">
        <header className="panel-h">
          <div>
            <h2>Reliability ledger</h2>
            <p className="muted small">{led.definition.baseline}. Positive "avoided" favours UrjaSetu. Boundary: {led.definition.boundary.toLowerCase()}.</p>
          </div>
          <span className={`chip ${tone(led.avoided.critical_interruption_household_hours)} lg`}>{led.verdict}</span>
        </header>
        <div className="scroll"><table className="data ledger">
          <thead><tr><th>Quantity</th><th>Unit</th><th className="r">Baseline</th><th className="r">UrjaSetu</th><th className="pair-h">Paired</th><th className="r">Avoided</th></tr></thead>
          <tbody>{REL_ROWS.map(([k, label, unit, d]) => {
            const b = led.baseline[k], u = led.urjasetu[k], mx = Math.max(Math.abs(b), Math.abs(u), 1e-9);
            return (
              <tr key={k} className={k === "critical_interruption_household_hours" ? "headline" : ""}>
                <td>{label}</td><td className="xsmall muted">{unit}</td><td className="r num">{n(b, d)}</td><td className="r num">{n(u, d)}</td>
                <td className="pair"><span className="pairbar"><i className="b" style={{ width: `${(Math.abs(b) / mx) * 100}%` }} /><i className="u" style={{ width: `${(Math.abs(u) / mx) * 100}%` }} /></span></td>
                <td className="r"><span className={`chip ${NEUTRAL_ROWS.has(k) ? "neutral" : tone(led.avoided[k])}`}>{signed(led.avoided[k], d)}</span></td>
              </tr>
            );
          })}</tbody>
        </table></div>
        <p className="xsmall muted">Energy imported can rise with UrjaSetu: recharge losses, and homes that keep supply buy the energy they would otherwise have lost. That is accounted for once, here and in economics; it is not a separate benefit.</p>
      </section>
      <section className="grid2">
        <div className="panel">
          <header className="panel-h"><h3>Requested, delivered, lost, recovered</h3><span className="tag sim">Simulated</span></header>
          <Bars rows={[
            ["Requested", f.requested_kwh, "req", `${f.home_events_called} home-evenings`],
            ["Expected after response odds", f.expected_kwh, "exp"],
            ["Delivered", f.delivered_kwh, "del", `${pct(f.delivery_ratio)} of requested`],
            ["Failed at start", f.failed_kwh, "lost", "no response, comms, device, outage"],
            ["Curtailed during the event", f.curtailed_kwh, "lost", "outage, opt-out, reserve reached, e-stop"],
            ["Cancelled by re-validation", f.safety_cancelled_kwh ?? 0, "lost"],
            ["Recharge energy needed", f.recharge_energy_required_kwh, "exp"],
            ["Rebound: extra import outside events", f.rebound_extra_import_kwh, "reb", `largest feeder step ${n(f.rebound_peak_kw, 1)} kW`],
          ]} />
          <p className="xsmall muted">Rows are on one scale but are not a sum: delivered energy can differ from the plan when the real backed load differs from the planner's estimate.</p>
        </div>
        <div className="panel">
          <header className="panel-h"><h3>Where requested energy was lost</h3></header>
          {lostRows.length === 0 ? <p className="empty">Nothing was requested in this run.</p> : (
            <table className="data bars"><tbody>{lostRows.map(([k, v]) => (
              <tr key={k}><td className="small">{bundle.reference.outcomes[k] ?? k}</td><td className="r num">{n(v, 1)}</td>
                <td className="barcell"><div className="bar"><span className="amber" style={{ width: `${(v / maxLost) * 100}%` }} /></div></td></tr>
            ))}</tbody></table>
          )}
          <p className="xsmall muted">"Event ran to its planned end" can show loss when the planner's load estimate was higher than the real backed load.</p>
        </div>
      </section>
      <section className="grid2">
        <div className="panel">
          <header className="panel-h"><h3>Who benefits, who carries the risk</h3></header>
          <table className="data">
            <thead><tr><th>Group</th><th className="r">Homes</th><th className="r">Critical kWh avoided</th><th className="r">All unserved kWh avoided</th></tr></thead>
            <tbody>{Object.entries(led.by_group as Record<string, any>).map(([g, v]) => (
              <tr key={g}><td>{g.replaceAll("_", " ")}</td><td className="r num">{v.homes}</td>
                <td className={`r num ${v.critical_unserved_avoided_kwh < -1e-9 ? "bad" : v.critical_unserved_avoided_kwh > 1e-9 ? "good" : ""}`}>{signed(v.critical_unserved_avoided_kwh, 2)}</td>
                <td className="r num">{signed(v.unserved_avoided_kwh, 1)}</td></tr>
            ))}</tbody>
          </table>
          <p className="xsmall muted">Homes without an inverter gain only when shedding or trips are avoided; participants can lose backup if an outage follows an event.</p>
        </div>
        <div className="panel">
          <header className="panel-h"><h3>Reserve-related risk</h3></header>
          <table className="data"><tbody>
            <tr><td>Events ending below the household's true reserve</td><td className={`r num ${risk.reserve_breaches ? "bad" : ""}`}>{risk.reserve_breaches}</td></tr>
            <tr><td>Backed load left dark during events</td><td className="r num">{n(risk.event_caused_unserved_kwh, 2)} kWh</td></tr>
            <tr><td>Participants with more critical interruption than baseline</td><td className={`r num ${risk.participants_with_more_critical_unserved ? "bad" : ""}`}>{risk.participants_with_more_critical_unserved}</td></tr>
            <tr><td>Added critical energy not served for those participants</td><td className="r num">{n(risk.participant_added_critical_unserved_kwh, 2)} kWh</td></tr>
            <tr><td>Homes blocked by the safety gate</td><td className="r num">{risk.safety_vetoes}</td></tr>
          </tbody></table>
        </div>
      </section>
      <section className="panel">
        <header className="panel-h"><h3>Uncertainty across seeds for this preset</h3><span className="tag sim">Seeded benchmark</span></header>
        {benchErr && <p className="empty">The benchmark could not be loaded. Generate it with <code>make benchmark</code>.</p>}
        {!benchErr && bench && !bp && <p className="empty">No benchmark for "{bundle.meta.scenario}". Custom lab runs are single draws; one run is not a distribution.</p>}
        {bp && (
          <>
            <p className="small">{bench.seeds_per_preset} paired seeds ({bp.seeds[0]}–{bp.seeds[bp.seeds.length - 1]}). This run is seed {bundle.meta.seed}.
              {" "}<span className="chip benefit">{bp.verdicts["NET BENEFIT"] ?? 0} benefit</span> <span className="chip neutral">{bp.verdicts["NO MATERIAL CHANGE"] ?? 0} no change</span> <span className="chip harm">{bp.verdicts["NET HARM"] ?? 0} harm</span></p>
            <div className="scroll"><table className="data"><thead><tr><th>Quantity</th><th className="r">Mean</th><th className="r">P10</th><th className="r">P50</th><th className="r">P90</th><th className="r">Seeds positive</th></tr></thead>
              <tbody>{["avoided_critical_interruption_household_hours", "avoided_unserved_kwh", "avoided_dt_trips", "avoided_dt_overload_kwh_above_rating", "delivered_kwh", "rebound_extra_import_kwh", "resource_inr_per_year"].map((k) => (
                <tr key={k}><td>{k.replace("avoided_", "avoided: ").replaceAll("_", " ")}</td><td className="r num">{n(bp.stats[k].mean, 1)}</td><td className="r num">{n(bp.stats[k].p10, 1)}</td><td className="r num">{n(bp.stats[k].p50, 1)}</td><td className="r num">{n(bp.stats[k].p90, 1)}</td><td className="r num">{n(bp.stats[k].share_positive * 100, 0)}%</td></tr>
              ))}</tbody></table></div>
          </>
        )}
      </section>
    </>
  );
}

export function Economics({ bundle }: { bundle: Bundle }) {
  const eco = bundle.economics, b = eco.base;
  const [persp, setPersp] = useState<"resource" | "societal">("resource");
  const torn = (eco.tornado as any[]).slice(1);
  const ref = eco.tornado[0].reference;
  const refV = persp === "resource" ? ref.resource_trc_like : ref.societal;
  const lo = (t: any) => (persp === "resource" ? t.resource_low : t.societal_low);
  const hi = (t: any) => (persp === "resource" ? t.resource_high : t.societal_high);
  const sorted = [...torn].sort((a, c) => Math.abs(hi(c) - lo(c)) - Math.abs(hi(a) - lo(a)));
  const tMin = Math.min(refV, 0, ...torn.map((t) => Math.min(lo(t), hi(t)))), tMax = Math.max(refV, 0, ...torn.map((t) => Math.max(lo(t), hi(t))));
  const tx = (v: number) => ((v - tMin) / (tMax - tMin || 1)) * 100;
  const P: [string, string][] = [["resource_trc_like", "Resource (cost-effectiveness)"], ["societal", "Societal (adds assumed value of lost load)"], ["discom", "DISCOM (adds DFPO incentive, pays credits)"], ["participant", "Participating households"]];
  const maxLine = Math.max(1, ...b.lines.map((l: any) => Math.abs(l.inr_per_year)));
  return (
    <>
      <section className="panel">
        <header className="panel-h">
          <div>
            <h2>Annual economics for this feeder</h2>
            <p className="muted small">₹ per year, {b.participants} participants. Season results scaled by {n(b.annualisation_factor, 1)} (stress days per year ÷ simulated days). Every price and cost is an assumption.</p>
          </div>
          <span className="tag assume">Assumptions applied to simulated quantities</span>
        </header>
        <h3 className="sub-h">By perspective</h3>
        <Diverging fmt={inr} rows={P.map(([k, label]) => ({
          k: label, v: b.perspectives[k], sub: `${inr(b.per_participant[k])} per participant`,
          extra: <span className={`chip ${b.perspectives[k] > 0 ? "benefit" : "harm"}`}>{b.perspectives[k] > 0 ? "Viable" : "Not viable"}</span>,
        }))} />
        <h3 className="sub-h">Value streams</h3>
        <div className="scroll"><table className="data">
          <thead><tr><th>Stream</th><th>Kind</th><th className="r">₹/yr</th><th style={{ width: "28%" }}><span className="sr-only">Magnitude</span></th></tr></thead>
          <tbody>{b.lines.map((l: any) => (
            <tr key={l.stream}><td>{l.stream}</td><td className="xsmall muted">{l.kind}</td><td className={`r num ${l.inr_per_year < 0 ? "bad" : ""}`}>{inr(l.inr_per_year)}</td>
              <td className="barcell"><div className="bar"><span className={l.inr_per_year < 0 ? "red" : "green"} style={{ width: `${(Math.abs(l.inr_per_year) / maxLine) * 100}%` }} /></div></td></tr>
          ))}</tbody></table></div>
        <p className="xsmall muted">The DFPO incentive under RERC's 2026 regulations is paid to the DISCOM for meeting its own target. It is shown only in the DISCOM view and is never UrjaSetu revenue. Credits are transfers and do not count as a resource benefit.</p>
      </section>
      <section className="panel">
        <header className="panel-h">
          <div><h2>Sensitivity: which assumption moves the answer most</h2>
            <p className="muted small">Each bar spans the low-to-high setting of one assumption. Reference {inr(refV)} per year (dashed line); zero is the solid line.</p></div>
          <div className="seg" role="group" aria-label="Perspective">
            <button type="button" aria-pressed={persp === "resource"} onClick={() => setPersp("resource")}>Resource</button>
            <button type="button" aria-pressed={persp === "societal"} onClick={() => setPersp("societal")}>Societal</button>
          </div>
        </header>
        <div className="tornado">
          {sorted.map((t) => {
            const a = Math.min(lo(t), hi(t)), z = Math.max(lo(t), hi(t));
            return (
              <div key={t.parameter} className="tn-row">
                <span className="tn-k small">{t.parameter}</span>
                <span className="tn-track" role="img" aria-label={`${t.parameter}: low ${inr(lo(t))}, high ${inr(hi(t))}`}>
                  <span className="tn-zero" style={{ left: `${tx(0)}%` }} />
                  <span className="tn-ref" style={{ left: `${tx(refV)}%` }} />
                  <span className={`tn-bar ${z <= 0 ? "neg" : a >= 0 ? "pos" : "mix"}`} style={{ left: `${tx(a)}%`, width: `${Math.max(0.5, tx(z) - tx(a))}%` }} />
                </span>
                <span className="tn-v num xsmall">{inr(lo(t))} → {inr(hi(t))}</span>
              </div>
            );
          })}
        </div>
      </section>
      <section className="grid2">
        <div className="panel">
          <header className="panel-h"><h3>Pessimistic, base and optimistic cost assumptions</h3></header>
          <table className="data"><thead><tr><th>Case</th><th className="r">Resource</th><th className="r">Societal</th><th className="r">DISCOM</th></tr></thead>
            <tbody>{["pessimistic", "base", "optimistic"].map((c) => (
              <tr key={c}><td>{c}</td>{["resource_trc_like", "societal", "discom"].map((k) => { const v = eco.cases[c].perspectives[k]; return <td key={k} className={`r num ${v < 0 ? "bad" : "good"}`}>{inr(v)}</td>; })}</tr>
            ))}</tbody></table>
          <p className="xsmall muted">Cases change prices and costs on the same simulated physics. Physical optimism (participation, compliance) is a separate scenario preset.</p>
        </div>
        <div className="panel">
          <header className="panel-h"><h3>What would have to change to break even</h3></header>
          <table className="data"><tbody>
            <tr><td>Programme capex multiplier for resource value = 0</td><td className="r num">{b.break_even.capex_multiplier_for_resource_zero === null ? "n/a" : b.break_even.capex_multiplier_for_resource_zero < 0 ? "none (negative even at zero capex)" : `×${n(b.break_even.capex_multiplier_for_resource_zero, 2)}`}</td></tr>
            <tr><td>Energy value multiplier needed</td><td className="r num">{b.break_even.energy_value_multiplier_for_resource_zero === null ? "n/a (energy value ≤ 0)" : `×${n(b.break_even.energy_value_multiplier_for_resource_zero, 1)}`}</td></tr>
            <tr><td>Avoided capacity value needed (₹/kW-yr)</td><td className="r num">{b.break_even.avoided_capacity_inr_per_kw_year_for_resource_zero === null ? "n/a (no peak reduction)" : n(b.break_even.avoided_capacity_inr_per_kw_year_for_resource_zero, 0)}</td></tr>
            <tr><td>Value of lost load needed for societal = 0 (₹/kWh)</td><td className="r num">{b.break_even.voll_inr_per_kwh_for_societal_zero === null ? "n/a (no unserved energy avoided)" : n(b.break_even.voll_inr_per_kwh_for_societal_zero, 0)}</td></tr>
            <tr><td>Firm flexibility (P10 of event days)</td><td className="r num">{n(b.firm_kw, 2)} kW</td></tr>
          </tbody></table>
        </div>
      </section>
      <section className="panel">
        <header className="panel-h"><h3>By mechanism: when does the battery's energy pay for itself?</h3></header>
        <div className="scroll"><table className="data">
          <thead><tr><th>Mechanism</th><th className="r">Participants</th><th className="r">Delivered kWh/yr</th><th className="r">Event energy value ₹/yr</th><th className="r">Per participant ₹/yr</th><th className="r">Capex + opex per participant ₹/yr</th><th>Recharge timing</th></tr></thead>
          <tbody>{Object.entries(b.by_mechanism as Record<string, any>).map(([m, v]) => (
            <tr key={m}><td>{MECH[m]}{m === "EP4" && <span className="tag hypo" style={{ marginLeft: 6 }}>Hypothetical</span>}</td><td className="r num">{v.participants}</td><td className="r num">{n(v.delivered_kwh_per_year, 0)}</td>
              <td className={`r num ${v.event_energy_value_inr_per_year < 0 ? "bad" : ""}`}>{inr(v.event_energy_value_inr_per_year)}</td>
              <td className={`r num ${v.value_per_participant_inr_per_year < 0 ? "bad" : ""}`}>{inr(v.value_per_participant_inr_per_year)}</td><td className="r num">{inr(v.capex_plus_opex_per_participant_inr_per_year)}</td><td className="small">{v.recharge_timing}</td></tr>
          ))}</tbody>
        </table></div>
        <p className="xsmall muted">A standard inverter recharges as soon as it reconnects, at night prices similar to the evening peak, so its energy value is near zero or negative after losses. Only deferring recharge to solar hours (a hypothetical OEM capability) changes that.</p>
      </section>
    </>
  );
}

export function Fairness({ bundle }: { bundle: Bundle }) {
  const f = bundle.fairness;
  const g = f.groups as Record<string, any>;
  const groupRows = Object.entries(g).filter(([, v]) => v.homes > 0);
  const label = (k: string) => k.startsWith("segment_") ? SEG[k.slice(8)] : k.startsWith("mechanism_") ? MECH[k.slice(10)] : k.replace("battery_", "Battery ").replace("_", " ");
  const maxCalls = Math.max(1e-9, ...groupRows.map(([, v]) => v.events_per_home));
  const maxBurden = Math.max(1e-9, ...groupRows.map(([, v]) => v.capacity_normalised_burden));
  return (
    <>
      <section className="panel">
        <header className="panel-h"><h2>Who carries the dispatch burden</h2><span className="tag sim">Simulated</span></header>
        <div className="kpis">
          <div><span className="kpi-v num">{n(f.jain_events_called, 2)}</span><span className="kpi-k">Jain index, times called</span><span className="kpi-n xsmall">1 = perfectly equal</span></div>
          <div><span className="kpi-v num">{n(f.jain_capacity_normalised_burden, 2)}</span><span className="kpi-k">Jain index, discharge per kWh of battery</span><span className="kpi-n xsmall">1 = perfectly equal</span></div>
          <div><span className="kpi-v num">{n(f.gini_events_called, 2)}</span><span className="kpi-k">Gini of times called</span><span className="kpi-n xsmall">0 = perfectly equal</span></div>
          <div><span className="kpi-v num">{n(f.events_called_mean, 1)} / {f.events_called_max}</span><span className="kpi-k">Mean / max calls per eligible home</span></div>
          <div><span className="kpi-v num">{n(f.corr_events_vs_capacity, 2)}</span><span className="kpi-k">Correlation of calls with battery size</span></div>
        </div>
        <p className="xsmall muted">{f.metric_note} Jain's index ignores need and consent intensity, so read it with the group table below. Selection mode: <b>{bundle.config.dispatch.fairness_mode === "rotation" ? "rotation by recent burden" : "largest contribution first"}</b>.</p>
      </section>
      <section className="panel">
        <header className="panel-h"><h3>Burden by group (homes eligible at least once)</h3></header>
        <div className="scroll"><table className="data">
          <thead><tr><th>Group</th><th className="r">Homes</th><th>Calls per home</th><th className="r">Delivered kWh per home</th><th>Discharge per kWh of battery</th></tr></thead>
          <tbody>{groupRows.map(([k, v]) => (
            <tr key={k}><td>{label(k)}</td><td className="r num">{v.homes}</td>
              <td className="barcell labelled"><div className="bar"><span className="blue" style={{ width: `${(v.events_per_home / maxCalls) * 100}%` }} /></div><span className="num">{n(v.events_per_home, 1)}</span></td>
              <td className="r num">{n(v.delivered_kwh_per_home, 2)}</td>
              <td className="barcell labelled"><div className="bar"><span className="amber" style={{ width: `${(v.capacity_normalised_burden / maxBurden) * 100}%` }} /></div><span className="num">{n(v.capacity_normalised_burden, 3)}</span></td></tr>
          ))}</tbody></table></div>
        <p className="xsmall muted">Compare with the "capacity_greedy" preset to see the reliability-versus-fairness trade-off: larger batteries get called more, and burden concentrates.</p>
      </section>
    </>
  );
}
