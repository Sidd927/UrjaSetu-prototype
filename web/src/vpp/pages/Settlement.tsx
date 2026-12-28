import { useState } from "react";
import { Link } from "../../router";
import { download, type Accounts, type Economics, type Lessons, type Party, type PriceLine, type Report, type Settlement as S } from "../api";
import { Bars } from "../charts";
import { billTotal, homeName, inr, inrPaise, int, kwh, num, pct, statusText, UNKNOWN } from "../format";
import { useVpp, useView } from "../store";
import { Empty, Facts, Go, Loading, PageHead, Section, Show, Step, Tag } from "../ui";

export function Settlement() {
  const { event, meta, offline } = useVpp();
  const s = event?.state;
  return (
    <>
      <PageHead title="Settlement"><p>What was asked for, what was given, what it was worth, and a record anyone can check. The energy is simulated and the prices are illustrative. No payment is made or promised.</p></PageHead>
      {!meta ? !offline && <Loading what="the event" /> : !event || s === "cancelled" ? <Empty title="Nothing to settle" action={<Go to="/operator/event">Plan an event</Go>}>Plan and run an event first.</Empty>
        : s === "planned" || s === "notified" ? <Empty title="The event has not run yet" action={<Go to="/dispatch">Go to dispatch</Go>}>Run it on the dispatch page, then come back to settle it.</Empty>
        : s === "dispatched" ? <Empty title="Ready to settle" action={<Step kind="settle" path="/event/settle">Settle the event</Step>}>The evening has run. Settling adds up the energy and applies the illustrative prices.</Empty>
        : <Settled />}
    </>
  );
}

function Settled() {
  const { meta } = useVpp();
  const view = useView<S>("/event/settlement");
  const single = meta?.scenario === "n40";
  return (
    <Show of={view} what="the settlement">{(d) => {
      const e = d.energy, p = d.participation, net = d.accounts.net.combined, book = d.value.price_book, total = (k: "credit_inr" | "extra_bill_inr" | "wear_inr") => billTotal(d.rows.map((r) => r[k]));
      const took = p.started ?? 0;
      return (
        <>
          <Section id="energy" title={`${kwh(e.delivered_kwh, 2)} delivered, ${(e.delivered_kwh ?? 0) > (e.requested_kwh ?? 0) ? "against" : "of"} ${kwh(e.requested_kwh, 2)} requested`} lede={<>{int(took)} of {int(p.asked)} homes took part. Every figure is {d.unit}.</>}>
            <div className="v-cols">
              <Bars title="From request to delivery" unit="kWh" rows={[
                { label: "Requested", value: e.requested_kwh ?? null, hint: "What the event asked for" },
                { label: "Possible", value: e.feasible_kwh ?? null, hint: "The most every eligible home could give" },
                { label: "Planned", value: e.planned_kwh ?? null, hint: "If every chosen home took part" },
                { label: "Started", value: e.dispatched_kwh ?? null, hint: "Planned by the homes that did start" },
                { label: "Delivered", value: e.delivered_kwh ?? null, tone: "battery", hint: "Served from the simulated batteries" },
              ]} />
              <Bars title="What it cost the batteries" unit="kWh" rows={[
                { label: "Delivered at the sockets", value: e.delivered_kwh ?? null, tone: "battery" },
                { label: "Taken out of the batteries", value: e.battery_kwh ?? null, tone: "battery", hint: "After inverter and battery loss" },
                { label: "Needed to refill them", value: e.recharge_kwh ?? null, tone: "refill", hint: `${kwh(e.recharge_evening_kwh, 2)} of it before 23:00` },
              ]} />
            </div>
          </Section>

          <Section id="value" title={worth(net, p.asked ?? 0)}
            lede={<>{book.name}. {!p.asked ? "No home could be asked, so nothing was given, refilled or paid." : net === null ? "Choose a set of prices to see what the energy would be worth." : !took ? "No home took part, so nothing was given or refilled. What is left is the cost of the calls and texts." : net < 0 ? "The refill, the battery wear and the messages cost more than the evening energy saves. A capacity payment would have to cover the rest, and nobody has agreed one." : "This depends on the evening price. It is not a forecast of income."}</>} aside={<Prices current={d.price_key} />}>
            <AccountsTable a={d.accounts} />
            <PriceNote e={e} book={book} atCap={d.price_key === "high"} />
            <details className="v-more"><summary>Where each price comes from</summary>
              <dl className="v-fields">{Object.entries(book.basis).map(([k, t]) => <div key={k}><dt>{PRICE_NAME[k] ?? k}</dt><dd>{priceText(k, book[k] as number | null)}</dd><dd className="ev">{book[k] === null ? "Not supplied" : t}</dd></div>)}
                {d.accounts.other_prices.map((x) => <div key={x.key}><dt>{x.label}</dt><dd>{x.value}</dd><dd className="ev">{x.basis}. The same in every price set</dd></div>)}</dl>
            </details>
          </Section>

          <Section title="Home by home">
            <div className="v-tablewrap tall" tabIndex={0} role="group" aria-label="Settlement by home">
              <table className="v-table">
                <thead><tr><th scope="col">Home</th><th scope="col">Result</th><th scope="col" className="n">Planned</th><th scope="col" className="n">Measured</th><th scope="col" className="n">Credit</th><th scope="col" className="n">Extra bill</th><th scope="col" className="n">Wear</th><th scope="col" className="n">Household net</th><th scope="col" className="n">Backup left</th></tr></thead>
                <tbody>{d.rows.map((r) => (
                  <tr key={r.household_id}><th scope="row"><Link to={`/fleet?home=${r.household_id}`}>{homeName(r.household_id, single)}</Link></th><td><Tag tone={r.reserve_breach ? "bad" : r.status === "completed" ? "good" : "off"}>{statusText(r.status)}</Tag></td>
                    <td className="n">{num(r.planned_kwh, 2)} kWh</td><td className="n">{num(r.measured_kwh, 2)} kWh</td><td className="n">{inrPaise(r.credit_inr)}</td><td className="n">{inrPaise(r.extra_bill_inr)}</td><td className="n">{inrPaise(r.wear_inr)}</td><td className="n">{inrPaise(billTotal([r.credit_inr, neg(r.extra_bill_inr), neg(r.wear_inr)]))}</td><td className="n">{r.backup_hours_after === null ? "" : `${num(r.backup_hours_after)} h`}</td></tr>
                ))}</tbody>
                <tfoot><tr><th scope="row">All homes</th><td /><td className="n">{num(e.planned_kwh, 2)} kWh</td><td className="n">{num(e.measured_kwh, 2)} kWh</td><td className="n">{inrPaise(total("credit_inr"))}</td><td className="n">{inrPaise(total("extra_bill_inr"))}</td><td className="n">{inrPaise(total("wear_inr"))}</td><td className="n">{inrPaise(billTotal([total("credit_inr"), neg(total("extra_bill_inr")), neg(total("wear_inr"))]))}</td><td /></tr></tfoot>
              </table>
            </div>
            <p className="v-after">Measured is the simulated meter, which reads a little off, so it can differ from the energy given. Backup left is hours of essential load when the event ended. Every amount is rounded to the paisa once, on the server. This page, the downloaded report and the CSV file show the same figures, and the columns add up to the household figures above.</p>
          </Section>

          <Verdict />

          <Section title="How the delivery was measured" lede={d.measurement.note}>
            <Facts items={[
              { label: "Reading of the backed-up circuit", value: kwh(d.measurement.circuit_reading_kwh, 2), hint: "Used for credits, up to 120% of the plan" },
              { label: "Smart meter against earlier days", value: kwh(d.measurement.smart_meter_baseline_kwh, 2), hint: "What a DISCOM could do with its meters alone" },
              { label: "What the simulation really did", value: kwh(d.measurement.simulated_truth_kwh, 2), hint: "Known only because this is a simulation" },
            ]} />
          </Section>

          <Programme />
          <Audit />
        </>
      );
    }}</Show>
  );
}

const worth = (v: number | null, asked: number) => (!asked ? "Nobody was asked, so no money moved" : v === null ? "No prices supplied, so there is no value yet" : `At these prices the event ${v < 0 ? "loses" : "makes"} ${inrPaise(Math.abs(v))}`);
const neg = (v: number | null) => (v === null ? null : -v);
const PRICE_NAME: Record<string, string> = { evening_inr_per_kwh: "Evening energy", recharge_inr_per_kwh: "Energy after 23:00", retail_inr_per_kwh: "Household tariff", delivery_loss: "Network loss", credit_inr_per_event: "Credit for each event", credit_inr_per_kwh: "Credit for each kWh" };
const priceText = (k: string, v: number | null) => (v === null ? "awaiting input" : k === "delivery_loss" ? pct(v) : k === "credit_inr_per_event" ? inr(v) : `${inr(v, 2)} per kWh`);

const PARTIES: [Party, string, string][] = [["operator", "Operator", "Operator net"], ["households", "Households that took part", "Household net"], ["combined", "Combined programme", "Combined programme net"]];
/** Adds what is on screen, as a reader would, down every column and across the parties, and compares both with the server's
 *  own totals. Before 27 December 2026 the columns added up and the parties did not. */
export function accountsHold(a: Accounts): boolean {
  const down = PARTIES.every(([p]) => billTotal(a.lines.filter((l) => p in l.amounts).map((l) => l.amounts[p])) === a.net[p]);
  // A sum that waits for a price is not a wrong sum, so the parties are compared only when all three totals are known.
  const across = PARTIES.some(([p]) => a.net[p] === null) || billTotal([a.net.operator, a.net.households]) === a.net.combined;
  return down && across && a.check.equal !== false;
}
/** One table for all three views, so that a payment between two of them is seen on both sides. */
function AccountsTable({ a }: { a: Accounts }) {
  const line = (l: Accounts["lines"][number]) => (
    <tr key={l.key}><th scope="row">{l.label}</th>{PARTIES.map(([p]) => <td key={p} className="n">{p in l.amounts ? inrPaise(l.amounts[p]) : l.kind === "transfer" && p === "combined" ? "cancels out" : ""}</td>)}</tr>
  );
  const r = a.resources;
  return (
    <>
      <Facts items={[
        { label: "Operator net", value: inrPaise(a.net.operator), hint: "The DISCOM that asks for the event and runs the programme" },
        { label: "Household net", value: inrPaise(a.net.households), hint: "All homes that took part, together" },
        { label: "Combined programme net", value: inrPaise(a.net.combined), hint: "The two added, for the running costs of this one evening" },
        { label: "Resource impact", value: `${kwh(r.extra_kwh, 2)} more used`, hint: <>{kwh(r.evening_kwh_off_the_grid, 2)} left the evening, {kwh(r.refill_kwh, 2)} came back as refill</> },
      ]} />
      {!accountsHold(a) && <div className="v-alert" role="alert"><p>These amounts do not add up. Do not use this settlement. Reset the demo and tell the team.</p></div>}
      <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Who pays and who gains">
        <table className="v-table v-accounts">
          <thead><tr><th scope="col">Line</th>{PARTIES.map(([p, t]) => <th key={p} scope="col" className="n">{t}</th>)}</tr></thead>
          <tbody><tr className="sub"><th scope="rowgroup" colSpan={4}>Money that enters or leaves the programme</th></tr>{a.lines.filter((l) => l.kind === "outside").map(line)}</tbody>
          <tbody><tr className="sub"><th scope="rowgroup" colSpan={4}>Money that only moves between operator and households</th></tr>{a.lines.filter((l) => l.kind === "transfer").map(line)}</tbody>
          <tfoot><tr><th scope="row">Net</th>{PARTIES.map(([p, , t]) => <td key={p} className="n" aria-label={`${t}, ${inrPaise(a.net[p])}`}>{inrPaise(a.net[p])}</td>)}</tr></tfoot>
        </table>
      </div>
      <p className="v-after"><b>What this covers.</b> {a.boundary}</p>
      <p className="v-after">Credits and the extra electricity on household bills are paid by one side and received by the other, so they change who gains but not the combined result. {a.operator_without_bills !== null && a.net.operator !== null && a.operator_without_bills !== a.net.operator && <>Without the income from those bills the operator's net would be {inrPaise(a.operator_without_bills)}. This page counted it that way until 27 December 2026. </>}Battery wear is an estimate. The cycle life is a laboratory figure from sellers or our assumption, cut to 60% for heat.</p>
    </>
  );
}

/** Whether a higher evening price would help depends on how much of the refill lands in the evening too. */
function PriceNote({ e, book, atCap }: { e: S["energy"]; book: S["value"]["price_book"]; atCap: boolean }) {
  const back = e.recharge_evening_kwh, gave = e.measured_kwh;
  if (!gave || book.evening_inr_per_kwh === null) return null;
  const note = !back || !e.recharge_kwh || atCap ? null : back >= gave
    ? <> A higher evening price would not rescue it. The batteries took back {kwh(back, 2)} before 23:00, no less than the {kwh(gave, 2)} metered, and that refill is bought at the evening price too.</>
    : <> A higher evening price would help only a little. Of the {kwh(gave, 2)} metered, the refill took back {kwh(back, 2)} before 23:00 at the same price, so only {kwh(gave - back, 2)} would earn more.</>;
  return <p className="v-after">{book.credit_inr_per_event !== null && book.credit_inr_per_kwh !== null ? <>The credit is {inr(book.credit_inr_per_event as number)} for each event and {inr(book.credit_inr_per_kwh as number, 2)} for each kWh, a proposal and not an offer. </> : null}The meter read {kwh(gave, 2)}, and the batteries really gave {kwh(e.delivered_kwh, 2)}. The saving and the credits use the meter's reading, credits up to 120% of what each home planned. Bills and wear use the energy really given.{note}</p>;
}

function Verdict() {
  const view = useView<Lessons>("/event/lessons");
  const list = (title: string, x: string[]) => <div><h3>{title}</h3><ul className="v-reasons">{x.map((t) => <li key={t}>{t.replace(/\.$/, "")}.</li>)}</ul></div>;
  return (
    <Section id="verdict" title="What this evening shows" lede="Written from this evening's own figures. It changes when the evening changes.">
      <Show of={view} what="the conclusion">{(d) => <div className="v-cols three v-verdict">{list("What worked", d.worked)}{list("What did not", d.did_not)}{list("What nobody has tested", d.untested)}</div>}</Show>
    </Section>
  );
}

function Prices({ current }: { current: string }) {
  const { act, busy, meta } = useVpp();
  if (!meta) return null;
  return (
    <label className="v-inline-label">Prices<select value={current} disabled={busy !== null} onChange={(e) => void act("settle", "/event/settle", { price_book: e.target.value })}>{Object.entries(meta.price_books).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></label>
  );
}

const TIER_ORDER = ["phone", "plug", "monitor", "maker"];
function Programme() {
  const [events, setEvents] = useState(40);
  const view = useView<Economics>(`/economics?events_per_year=${events}`);
  const [tier, setTier] = useState("monitor");
  return (
    <Section id="programme" title="What a whole programme would need to earn" lede={view.data ? <>Yearly cost and value for one fitted home, for four ways of taking part. One kilowatt of average simulated contribution, not proven capacity, needs about {int(view.data.inputs.fitted_homes_per_kw)} fitted homes, chosen from about {int(view.data.inputs.enrolled_homes_per_kw)} that join, because only some pass every check on a given evening and only some of those answer. Operator and households are counted together here, so credits and bills are left out: they cancel.</> : undefined}
      aside={<label className="v-inline-label">Events a year<select value={events} onChange={(e) => setEvents(Number(e.target.value))}>{[10, 20, 40, 60].map((n) => <option key={n}>{n}</option>)}</select></label>}>
      <Show of={view} what="the programme costs">{(d) => (
        <>
          <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Programme economics">
            <table className="v-table">
              <thead><tr><th scope="col">Way of taking part</th><th scope="col" className="n">Set-up cost</th><th scope="col" className="n">Yearly cost</th><th scope="col" className="n">Energy value</th><th scope="col" className="n">Wear</th><th scope="col" className="n">Payment needed per kW and year</th><th scope="col">Enough data for the safety rules?</th></tr></thead>
              <tbody>{TIER_ORDER.map((k) => { const t = d.tiers[k]!; const { base: b, optimistic: lo, pessimistic: hi } = t.cases; return (
                <tr key={k}><th scope="row"><button type="button" className="v-link" aria-pressed={tier === k} onClick={() => setTier(k)}>{t.label}</button></th><td className="n">{inr(b.capex_inr)}<small>{inr(lo.capex_inr)} to {inr(hi.capex_inr)}</small></td><td className="n">{inr(b.cost_inr_year)}</td><td className="n">{inr(b.energy_value_inr_year)}</td><td className="n">{inr(b.wear_inr_year)}</td><td className="n">{inr(b.break_even_capacity_inr_per_kw_year)}<small>{inr(lo.break_even_capacity_inr_per_kw_year)} to {inr(hi.break_even_capacity_inr_per_kw_year)}</small></td><td>{k === "maker" ? <Tag tone="off">Only if a maker agrees</Tag> : t.usable_today ? <Tag tone="good">Yes</Tag> : <Tag tone="bad">No</Tag>}<small>{t.measures}</small></td></tr>
              ); })}</tbody>
            </table>
          </div>
          <p className="v-after"><b>Where this comes from.</b> {d.basis}.</p>
          <p>For comparison: {d.reference_capacity_values.map((r) => `${r.label.charAt(0).toLowerCase()}${r.label.slice(1)}, ${inr(r.inr_per_kw_year)} per kW and year (${r.note.replace(/\.$/, "")})`).join("; ")}.</p>
          <details className="v-more"><summary>Parts list: {d.tiers[tier]?.label.toLowerCase()}</summary>
            <p className="v-after">Codes such as S-40 point to the source list in docs/vpp/SOURCES.md.</p>
            <Lines lines={[...(d.tiers[tier]?.lines ?? []), ...d.yearly_lines]} />
          </details>
          <p className="v-after">Our Round 1 deck said {d.deck_claim.claim}. That covers {lower(d.deck_claim.covers)}. It does not cover {lower(d.deck_claim.does_not_cover)}.</p>
        </>
      )}</Show>
    </Section>
  );
}
const lower = (s: string | undefined) => (s ? s.charAt(0).toLowerCase() + s.slice(1) : "");

function Lines({ lines }: { lines: PriceLine[] }) {
  return (
    <div className="v-tablewrap tall" tabIndex={0} role="group" aria-label="Parts and prices">
      <table className="v-table">
        <thead><tr><th scope="col">Item</th><th scope="col" className="n">Low</th><th scope="col" className="n">Base</th><th scope="col" className="n">High</th><th scope="col">Per</th><th scope="col">Basis</th></tr></thead>
        <tbody>{lines.map((l) => <tr key={l.key}><th scope="row">{l.label}</th><td className="n">{inr(l.low)}</td><td className="n">{inr(l.base)}</td><td className="n">{inr(l.high)}</td><td>{l.per}</td><td>{l.basis.toLowerCase()}{l.source ? `: ${l.source}` : ""}</td></tr>)}</tbody>
      </table>
    </div>
  );
}

function Audit() {
  const view = useView<Report>("/event/report");
  const { event } = useVpp();
  const [err, setErr] = useState<string | null>(null);
  const save = (path: string, name: string) => { setErr(null); download(path, name).catch((e: Error) => setErr(e.message)); };
  return (
    <Section id="report" title="Event report" lede="Every step, in the order it was recorded. Each entry carries the fingerprint of the one before it, so a changed or removed entry breaks the chain."
      aside={<div className="v-acts"><button type="button" className="v-btn" onClick={() => save("/event/report", `urjasetu-${event?.id}-SIMULATED.json`)}>Download report</button><button type="button" className="v-btn ghost" onClick={() => save("/event/report.csv", `urjasetu-${event?.id}-SIMULATED.csv`)}>Download homes as CSV</button></div>}>
      {err && <p className="v-field-err" role="alert">{err}</p>}
      <Show of={view} what="the report">{(d) => (
        <>
          <Facts items={[
            { label: "Record", value: d.audit.verified ? "Chain intact" : `Broken at entry ${d.audit.first_bad}`, tone: d.audit.verified ? "good" : "bad", hint: `${d.audit.count} entries, checked just now` },
            { label: "To repeat this event", value: `Seed ${d.seed}`, hint: `${d.scenario}, product ${d.product}, engine ${d.engine}, ${d.grid_check ? `grid check ${d.grid_check}, ` : ""}safety rules ${d.safety}` },
            { label: "Report fingerprint", value: <code>{d.content_sha256.slice(0, 12)}</code>, hint: "First 12 characters of its SHA-256" },
          ]} />
          <div className="v-tablewrap tall" tabIndex={0} role="group" aria-label="Audit trail">
            <table className="v-table">
              <thead><tr><th scope="col">Time</th><th scope="col">Who</th><th scope="col">What</th><th scope="col">Detail</th><th scope="col">Fingerprint</th></tr></thead>
              <tbody>{d.audit.entries.map((e) => <tr key={e.seq}><th scope="row">{e.sim_time}</th><td>{e.actor}</td><td>{e.action}</td><td className="why">{detail(e.detail)}</td><td><code>{e.hash.slice(0, 10)}</code></td></tr>)}</tbody>
            </table>
          </div>
          <p className="v-after">{d.audit.note}</p>
        </>
      )}</Show>
    </Section>
  );
}

function detail(d: Record<string, unknown>): string {
  const show = (v: unknown): string => (v === null || v === undefined ? UNKNOWN : typeof v === "boolean" ? (v ? "yes" : "no") : typeof v === "number" && !Number.isInteger(v) ? num(v, 2) : Array.isArray(v) ? v.map(show).join(" to ") : typeof v === "object" ? Object.entries(v).map(([k, x]) => `${k.replace(/_/g, " ")} ${show(x)}`).join(", ") : String(v));
  return Object.entries(d).filter(([, v]) => v !== "").map(([k, v]) => `${k.replace(/_kwh$/, " kWh").replace(/_inr$/, " ₹").replace(/_/g, " ")}: ${show(v)}`).join("; ");
}
