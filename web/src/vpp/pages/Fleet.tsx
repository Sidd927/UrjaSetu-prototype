import { useEffect, useMemo, useRef, useState } from "react";
import { navigate, useLocation } from "../../router";
import type { FleetRow, FleetView, HomeView } from "../api";
import { Bars, TimeChart } from "../charts";
import { homeName, int, kw, LANGUAGE, num, pct, plural, ROUTE, SENSING, shortDay, STATE, statusText, UNKNOWN } from "../format";
import { useVpp, useView } from "../store";
import { PageHead, Section, Show, Step, Tag } from "../ui";

type Filter = "all" | "can" | "cannot" | "asked" | "out";
type Sort = "id" | "soc" | "backed_kw" | "feasible_kwh" | "reading_age_min" | "events_7d";
const FILTERS: [Filter, string][] = [["all", "All homes"], ["can", "Can help"], ["cannot", "Cannot help today"], ["asked", "In today's plan"], ["out", "Not in the programme"]];
const PAGE = 50;
/** Held back by the grid check: in today's plan, or in the plan that would be made now. */
const held = (r: FleetRow) => r.plan === "held_back" || (r.plan === null && r.grid_reason !== null);
const helps = (r: FleetRow) => r.enrolled && r.eligible && !held(r);
const keep: Record<Filter, (r: FleetRow) => boolean> = {
  all: () => true, can: helps, cannot: (r) => r.enrolled && !helps(r), asked: (r) => r.plan === "selected", out: (r) => !r.enrolled,
};

export function Charge({ soc, reserve }: { soc: number | null; reserve: number | null }) {
  if (soc === null) return <span className="v-unknown">{UNKNOWN}</span>;
  return <span className="v-charge"><span className="bar"><i style={{ width: `${soc * 100}%` }} />{reserve !== null && <b style={{ left: `${Math.min(1, reserve) * 100}%` }} />}</span><span>{pct(soc)}</span></span>;
}

export function Fleet() {
  const { search } = useLocation();
  const open = search.get("home");
  const { meta } = useVpp();
  const single = meta?.scenario === "n40";
  const view = useView<FleetView>("/fleet");
  const [filter, setFilter] = useState<Filter>("all");
  const [find, setFind] = useState("");
  const [sort, setSort] = useState<{ by: Sort; up: boolean }>({ by: "id", up: true });
  const [page, setPage] = useState(0);
  useEffect(() => setPage(0), [filter, find, sort, meta?.scenario]);
  const choose = (id: string | null) => navigate(id ? `/fleet?home=${id}` : "/fleet", { scroll: false, replace: true });

  const rows = useMemo(() => {
    const q = find.trim().toLowerCase();
    const list = (view.data?.rows ?? []).filter((r) => keep[filter](r) && (!q || r.id.toLowerCase().includes(q) || homeName(r.id, single).toLowerCase().includes(q) || r.reason.toLowerCase().includes(q) || (r.chemistry ?? "").toLowerCase().includes(q)));
    const { by, up } = sort;
    return list.sort((a, b) => {
      const x = a[by], y = b[by];
      if (x === y) return a.id < b.id ? -1 : 1;
      if (x === null) return 1; // unknown values always last
      if (y === null) return -1;
      return (x < y ? -1 : 1) * (up ? 1 : -1);
    });
  }, [view.data, filter, find, sort, single]);
  const th = (by: Sort, label: string, n = true) => (
    <th scope="col" className={n ? "n" : undefined} aria-sort={sort.by === by ? (sort.up ? "ascending" : "descending") : undefined}>
      <button type="button" onClick={() => setSort((s) => ({ by, up: s.by === by ? !s.up : by === "id" || by === "reading_age_min" }))}>{label}<span aria-hidden="true">{sort.by === by ? (sort.up ? " ▲" : " ▼") : ""}</span></button>
    </th>
  );
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));

  return (
    <>
      <PageHead title="Homes and their batteries">
        <p>Every value is simulated. A missing reading is written as "unknown" and rules the home out for the day.</p>
      </PageHead>
      <Show of={view} what="the homes">{(d) => (
        <>
          <Section id="fleet" title={`${d.rows.some(helps) ? plural(d.rows.filter(helps).length, "home") : "No home"} can help from ${d.window[0]} to ${d.window[1]}`}
            lede={<>{d.rows.some(held) ? <>{plural(d.rows.filter(held).length, "more home")} {d.rows.filter(held).length === 1 ? "passes" : "pass"} every check on the battery, but the grid check holds {d.rows.filter(held).length === 1 ? "it" : "them"} back. </> : null}The black mark on a charge bar is the charge that home has to keep.</>}>
            <div className="v-filters">
              <div role="group" aria-label="Show" className="v-seg">{FILTERS.map(([k, t]) => <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}>{t} <span>{int(d.rows.filter(keep[k]).length)}</span></button>)}</div>
              <label>Find a home, battery type or reason<input type="search" value={find} onChange={(e) => setFind(e.target.value)} /></label>
            </div>
            <div className={`v-split${open ? " open" : ""}`}>
              <div>
                <div className="v-tablewrap tall" tabIndex={0} role="group" aria-label="Homes">
                  <table className="v-table homes">
                    <thead><tr>{th("id", "Home", false)}{th("soc", "Charge", false)}{th("backed_kw", "Backed-up load")}{th("feasible_kwh", "Can give")}{th("reading_age_min", "Last reading")}{th("events_7d", "Events, 7 days")}<th scope="col">Today</th></tr></thead>
                    <tbody>
                      {rows.slice(page * PAGE, (page + 1) * PAGE).map((r) => (
                        <tr key={r.id} className={open === r.id ? "on" : undefined}>
                          <th scope="row"><button type="button" id={`open-${r.id}`} className="v-link" onClick={() => choose(open === r.id ? null : r.id)} aria-expanded={open === r.id}>{homeName(r.id, single)}</button><small>{r.chemistry ?? (r.has_inverter ? "Battery type unknown" : "No inverter")}{r.phase ? `, phase ${r.phase}` : ""}</small></th>
                          <td>{r.has_inverter ? <Charge soc={r.soc} reserve={r.reserve} /> : <span className="v-unknown">none</span>}</td>
                          <td className="n">{r.has_inverter ? kw(r.backed_kw, 2) : ""}</td>
                          <td className="n">{r.eligible && r.enrolled ? <>{num(r.feasible_kwh, 2)} kWh<small>over {int(r.minutes)} minutes</small></> : ""}</td>
                          <td className="n">{!r.enrolled ? "" : r.reading_age_min === null ? UNKNOWN : `${int(r.reading_age_min)} min ago`}</td>
                          <td className="n">{r.enrolled ? r.events_7d : ""}</td>
                          <td className="why">{r.plan === "selected" ? <Tag tone="lamp">Chosen</Tag> : held(r) ? <Tag>Held back by the grid check</Tag> : r.eligible && r.enrolled ? <Tag tone="good">Can help</Tag> : <Tag tone="off">Left out</Tag>}<small>{held(r) ? (r.plan_reason ?? r.grid_reason)?.replace(/^Held back by the grid check: /, "").replace(/^./, (c) => c.toUpperCase()) : r.eligible && r.enrolled ? "" : r.reason.replace(/; (?=[A-Z])/g, ". ") || "Not in the programme"}</small></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {rows.length === 0 && <p className="v-none">No home matches. Clear the search or pick another filter.</p>}
                </div>
                {pages > 1 && <div className="v-pager"><button type="button" className="v-btn ghost sm" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous {PAGE}</button><p>Page {page + 1} of {pages}</p><button type="button" className="v-btn ghost sm" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next {PAGE}</button></div>}
              </div>
              {open && <HomePanel id={open} single={single} close={() => { choose(null); setTimeout(() => document.getElementById(`open-${open}`)?.focus(), 0); }} />}
            </div>
          </Section>
          <Eligible rows={d.rows} />
          <Section title="Limits by battery type" lede="How far an event may draw each battery down, and where the figure comes from.">
            <div className="v-tablewrap" tabIndex={0} role="group" aria-label="Battery limits">
              <table className="v-table"><thead><tr><th scope="col">Battery</th><th scope="col" className="n">Deepest draw in one event</th><th scope="col">Basis</th></tr></thead>
                <tbody>{Object.entries(d.chemistry).map(([k, c]) => <tr key={k}><th scope="row">{c.label}</th><td className="n">{pct(c.max_event_depth)} of the battery</td><td>{c.basis.max_event_depth}</td></tr>)}</tbody></table>
            </div>
          </Section>
        </>
      )}</Show>
    </>
  );
}

function fieldText(value: string | number | null, unit: string): string {
  if (value === null) return UNKNOWN;
  if (typeof value === "string") return value;
  if (unit === "share") return pct(value);
  if (unit === "minutes ago") return `${plural(Math.round(value), "minute")} ago`;
  return `${num(value, unit === "°C" ? 0 : 2)}${unit && unit !== "0 to 1" ? ` ${unit}` : ""}`;
}

function HomePanel({ id, single, close }: { id: string; single: boolean; close: () => void }) {
  const view = useView<HomeView>(`/fleet/${encodeURIComponent(id)}`);
  const { event } = useVpp();
  const h = useRef<HTMLHeadingElement>(null);
  useEffect(() => { h.current?.focus({ preventScroll: window.innerWidth > 1000 }); }, [id]);
  const closed = event?.state === "dispatched" || event?.state === "settled";
  return (
    <aside className="v-home" aria-labelledby="home-h" onKeyDown={(e) => { if (e.key === "Escape") close(); }}>
      <div className="v-home-h"><h3 id="home-h" ref={h} tabIndex={-1}>{homeName(id, single)}</h3><button type="button" className="v-link" onClick={close}>Close</button></div>
      <Show of={view} what="this home">{(d) => (
        <>
          <p>{d.decision && d.decision.status !== "excluded" ? `${statusText(d.decision.status)}. ${d.decision.reason}.` : d.eligible && d.enrolled ? "Passes every check on its battery for this evening's window. The grid check follows when the event is planned." : !d.enrolled ? "Not in the programme." : "Cannot help today:"}</p>
          {!d.eligible && d.enrolled && <ul className="v-reasons">{d.reasons.map((r) => <li key={r.code}>{r.text}</li>)}</ul>}
          {d.outcome && (
            <>
              <p><b>{statusText(d.outcome.status)}.</b> {d.outcome.journey?.explanation.replace(/\.$/, "") ?? d.outcome.detail}.{d.outcome.delivered_kwh > 0 ? ` Gave ${num(d.outcome.delivered_kwh, 2)} kWh.` : ""}</p>
              {d.outcome.journey && <ol className="v-journey">{d.outcome.journey.steps.map((s, i) => <li key={i} className={s.passed ? undefined : "no"}><span>{s.time}</span><b>{STATE[s.state] ?? s.state}</b><p>{s.text.replace(/\.$/, "")}.</p></li>)}</ol>}
              <TimeChart title="Charge through the evening" from={64} to={96} min={0} max={100} unit="%" digits={0} height={190} limit={d.outcome.reserve === null ? undefined : { value: d.outcome.reserve * 100, label: `Reserve, ${pct(d.outcome.reserve)}` }}
                series={[{ key: "soc", label: "With the event", values: d.outcome.soc.map((v) => v * 100), tone: "battery" }, ...(d.outcome.soc_without ? [{ key: "without", label: "Without it", values: d.outcome.soc_without.map((v) => v * 100), tone: "without" as const, dash: true }] : [])]} />
            </>
          )}
          <dl className="v-fields">
            {d.fields.map((f) => <div key={f.name}><dt>{f.name}</dt><dd>{fieldText(f.value, f.unit)}</dd><dd className="ev">{f.evidence.toLowerCase()}</dd></div>)}
            <div><dt>Phase it hangs on</dt><dd>{d.phase ?? UNKNOWN}</dd><dd className="ev">{d.phase ? "assumed" : "not modelled at this size"}</dd></div>
            <div><dt>How the event is started</dt><dd>{d.route ? ROUTE[d.route] ?? d.route : UNKNOWN}</dd><dd className="ev">assumed</dd></div>
            <div><dt>What measures it</dt><dd>{SENSING[d.sensing] ?? d.sensing}</dd><dd className="ev">assumed</dd></div>
            <div><dt>Backup if the power failed now</dt><dd>{d.backup_hours_now === null ? UNKNOWN : `${num(d.backup_hours_now)} hours of essentials`}</dd><dd className="ev">simulated</dd></div>
            <div><dt>Language for messages</dt><dd>{LANGUAGE[d.language] ?? d.language}</dd><dd className="ev">synthetic</dd></div>
            <div><dt>Earlier events</dt><dd>{d.past_events.length ? d.past_events.map(shortDay).join(", ") : "none"}</dd><dd className="ev">simulated</dd></div>
          </dl>
          {d.enrolled && (
            <div className="v-home-act">
              <Step kind="other" path={`/homes/${encodeURIComponent(id)}/opt-out`} body={{ opted_out: !d.opted_out }} ghost disabled={closed}>{d.opted_out ? "Opt this home back in" : "Opt this home out"}</Step>
              <p>{closed ? "The event has run. Reset the demo to try an opt-out." : d.opted_out ? "This home has opted out. It will not be asked." : "Stands in for the family's own choice. It takes effect at once, even in a planned event."}</p>
            </div>
          )}
        </>
      )}</Show>
    </aside>
  );
}

/** From all homes to the few that can help, one gate at a time. */
function Eligible({ rows }: { rows: FleetRow[] }) {
  const { event } = useVpp();
  const n = (f: (r: FleetRow) => boolean) => rows.filter(f).length;
  const inn = n((r) => r.enrolled), pass = n((r) => r.enrolled && r.eligible);
  const live = event && event.state !== "cancelled" ? event : null;
  return (
    <Section id="eligible" title={`${int(pass)} of the ${int(inn)} homes in the programme pass every check on the battery`} lede="Each gate removes homes, and none can be skipped. The reserve comes first: at least half the charge stays, and two hours of backup for the whole inverter circuit.">
      <Bars title="From the whole street to the homes that can help" unit={(v) => (v === 1 ? "home" : "homes")} digits={0} rows={[
        { label: "All homes", value: rows.length },
        { label: "Have an inverter battery", value: n((r) => r.has_inverter) },
        { label: "Joined the programme", value: inn },
        { label: "Pass every home check", value: pass, hint: "Charge, reserve, circuit, readings, rest, risk of a power cut" },
        { label: "Fit on the grid when they refill", value: n(helps), hint: "After the grid check" },
        ...(live ? [{ label: "Chosen for the event", value: live.summary.selected, tone: "battery" as const }] : []),
      ]} />
    </Section>
  );
}
