// UrjaSetu Reliability Investigation Workbench (/workbench), inv-1.0, docs/workbench/00 (ADR-W1).
// One workflow: dataset and as-of → coverage and quality → event-history queue with reasons and abstentions →
// a location's days, minutes and episodes → same-budget baselines → review → export. Every number comes from
// /api/investigate; every dataset served is SYNTHETIC, every list PROPOSED, and nothing is sent anywhere.
import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { n, pct } from "../format";
import { Link, navigate, useLocation } from "../router";
import { Brand } from "../ui/Brand";
import {
  ApiError, workbenchApi,
  type Code, type Coverage, type DayTrace, type Episode, type Evidence, type LocationDetail, type Meta, type Params,
  type QueueItem, type QueueResponse,
} from "./api";
import { COVERAGE_STATES, CoverageGrid, DayTraceChart, DayTraceTable, WindowStrip, dayLabel, hhmm } from "./charts";
import "../styles/workbench.css";

export const TABS = [
  { id: "queue", label: "Investigation queue" },
  { id: "coverage", label: "Coverage and quality" },
  { id: "baselines", label: "Baselines" },
  { id: "method", label: "Evidence, method and limits" },
] as const;
type TabId = (typeof TABS)[number]["id"];

const EV_CLASS: Record<Evidence, string> = {
  SYNTHETIC: "sim", ASSUMED: "assume", PROPOSED: "hypo", "REAL PUBLIC DATA": "illus",
  "DERIVED FROM REAL PUBLIC DATA": "illus", UNVERIFIED: "unver",
};
export function Ev({ k }: { k: Evidence | string }) {
  return <span className={`tag ${EV_CLASS[k as Evidence] ?? "assume"} ev`}>{k}</span>;
}

const STATUS_TONE: Record<string, string> = { INVESTIGATE: "inv", WATCH: "watch", NO_RECENT: "quiet", ABSTAIN: "abstain" };
function StatusChip({ status, label }: { status: string; label: string }) {
  return <span className={`wb-status ${STATUS_TONE[status]}`}><i aria-hidden="true" />{label}</span>;
}

const KIND_LABEL: Record<string, string> = { SUSTAINED: "Sustained", BRIEF: "Brief", AMBIGUOUS: "Ambiguous", DROPOUT: "Dropout", LOW_VOLTAGE: "Low voltage" };
const dayLong = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });

function useParams(meta: Meta | null): [Params | null, TabId, string | null, string | null, (u: Record<string, string | number | null>) => void] {
  const { search } = useLocation();
  const set = useCallback((u: Record<string, string | number | null>) => {
    const s = new URLSearchParams(window.location.search);
    for (const [k, v] of Object.entries(u)) { if (v === null || v === "") s.delete(k); else s.set(k, String(v)); }
    const qs = s.toString();
    navigate(`/workbench${qs ? `?${qs}` : ""}`, { replace: true, scroll: false });
  }, []);
  if (!meta) return [null, "queue", null, null, set];
  const d = meta.defaults;
  const num = (k: string, dv: number) => { const v = Number(search.get(k)); return Number.isFinite(v) && v > 0 ? v : dv; };
  const p: Params = {
    as_of: search.get("as_of") ?? d.as_of, lookback: num("lookback", d.lookback), budget: num("budget", d.budget),
    category: search.get("category"), connection: search.get("connection"), district: search.get("district"),
    q: search.get("q"), sort: search.get("sort") ?? d.sort,
  };
  const tab = (TABS.some((t) => t.id === search.get("tab")) ? search.get("tab") : "queue") as TabId;
  return [p, tab, search.get("loc"), search.get("day"), set];
}

function useFetch<T>(key: string | null, fn: () => Promise<T>): { data: T | null; last: T | null; error: ApiError | null; loading: boolean; retry: () => void } {
  const [state, setState] = useState<{ key: string | null; data: T | null; last: T | null; error: ApiError | null }>({ key: null, data: null, last: null, error: null });
  const [nonce, setNonce] = useState(0);
  const fnRef = useRef(fn);
  useEffect(() => { fnRef.current = fn; });
  const k = key === null ? null : `${key}#${nonce}`;
  useEffect(() => {
    if (k === null) return;
    let live = true;
    fnRef.current().then(
      (data) => { if (live) setState({ key: k, data, last: data, error: null }); },
      (e: unknown) => { if (live) setState((s) => ({ key: k, data: null, last: s.last, error: e instanceof ApiError ? e : new ApiError(0, "unknown", String(e)) })); },
    );
    return () => { live = false; };
  }, [k]);
  const fresh = state.key === k;
  return { data: fresh ? state.data : null, last: state.last, error: fresh ? state.error : null, loading: k !== null && !fresh, retry: () => setNonce((x) => x + 1) };
}

function Problem({ error, retry }: { error: ApiError; retry?: () => void }) {
  return (
    <div className="wb-problem" role="alert">
      <strong>{error.status === 409 ? "Not available" : "Could not load"}</strong>
      <p>{error.message}</p>
      {retry && <button type="button" className="wb-btn" onClick={retry}>Try again</button>}
    </div>
  );
}

function Skeleton({ label, rows = 4 }: { label: string; rows?: number }) {
  return (
    <div className="wb-skeleton" role="status" aria-live="polite">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, i) => <span key={i} style={{ width: `${92 - i * 9}%` }} />)}
    </div>
  );
}

function Section({ title, ev, aside, children, id }: { title: string; ev?: string[]; aside?: ReactNode; children: ReactNode; id?: string }) {
  return (
    <section className="wb-section" aria-labelledby={id ? `${id}-h` : undefined}>
      <header className="wb-section-h">
        <h3 id={id ? `${id}-h` : undefined}>{title}</h3>
        <div className="wb-section-aside">{aside}{ev?.map((e) => <Ev key={e} k={e} />)}</div>
      </header>
      {children}
    </section>
  );
}

// ------------------------------------------------------------------------------------------- top and controls

function TopBar({ meta, params, onReset, resetting }: { meta: Meta | null; params: Params | null; onReset: () => void; resetting: boolean }) {
  return (
    <header className="wb-top ink">
      <div className="wb-top-inner">
        <Brand to="/" sub="Reliability Investigation Workbench" />
        <div className="wb-top-actions">
          <span className="wb-mode" title={meta?.label}>SYNTHETIC DEMO DATA</span>
          {params && (
            <div className="wb-export" role="group" aria-label="Export this view">
              <a className="wb-btn ghost-ink" href={workbenchApi.reportUrl(params, "json")} download>Export report (JSON)</a>
              <a className="wb-btn ghost-ink" href={workbenchApi.reportUrl(params, "csv")} download>Queue (CSV)</a>
            </div>
          )}
          <button type="button" className="wb-btn ghost-ink" onClick={onReset} disabled={resetting}>{resetting ? "Resetting…" : "Reset demo"}</button>
        </div>
      </div>
    </header>
  );
}

function Banner({ meta }: { meta: Meta }) {
  return (
    <div className="wb-banner" role="note" aria-label="Evidence status">
      <Ev k="SYNTHETIC" />
      <p>
        <strong>Seeded demonstration data in the Prayas ESMI file layout.</strong> Not ESMI, not utility data, not any real premises.
        The queue is <strong>PROPOSED</strong>; nothing is sent to any utility, device or consumer. Real ESMI data: <strong>{meta.datasets[1]?.status.replaceAll("_", " ")}</strong>.
      </p>
      <Link to="/workbench?tab=method" className="wb-banner-link">What is real here</Link>
    </div>
  );
}

function Controls({ meta, p, set }: { meta: Meta; p: Params; set: (u: Record<string, string | number | null>) => void }) {
  const opt = meta.as_of_options.find((o) => o.as_of === p.as_of);
  const [q, setQ] = useState(p.q ?? "");
  const [seenQ, setSeenQ] = useState(p.q);
  if (seenQ !== p.q) { setSeenQ(p.q); setQ(p.q ?? ""); }
  useEffect(() => {
    const t = window.setTimeout(() => { if ((p.q ?? "") !== q) set({ q: q || null }); }, 250);
    return () => window.clearTimeout(t);
  }, [q, p.q, set]);
  const lbKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const avail = meta.lookbacks.filter((l) => !opt || l <= opt.max_lookback);
    const i = avail.indexOf(p.lookback);
    if (e.key === "ArrowRight" || e.key === "ArrowDown") { set({ lookback: avail[Math.min(avail.length - 1, i + 1)] }); e.preventDefault(); }
    if (e.key === "ArrowLeft" || e.key === "ArrowUp") { set({ lookback: avail[Math.max(0, i - 1)] }); e.preventDefault(); }
  };
  return (
    <form className="wb-controls" onSubmit={(e) => e.preventDefault()} aria-label="Workspace">
      <div className="wb-field">
        <span id="wb-ds">Dataset</span>
        <ul className="wb-datasets" aria-labelledby="wb-ds">
          {meta.datasets.map((d) => (
            <li key={d.id} className={d.status === "AVAILABLE" ? "on" : "off"}>
              <span>{d.title}</span> <b>{d.status === "AVAILABLE" ? "in use" : d.status.replaceAll("_", " ")}</b>
            </li>
          ))}
        </ul>
      </div>
      <label className="wb-field">
        <span>As of (decision time)</span>
        <select value={p.as_of} onChange={(e) => {
          const o = meta.as_of_options.find((x) => x.as_of === e.target.value);
          set({ as_of: e.target.value, lookback: o && p.lookback > o.max_lookback ? Math.max(...meta.lookbacks.filter((l) => l <= o.max_lookback)) : p.lookback, day: null });
        }}>
          {meta.as_of_options.map((o) => <option key={o.as_of} value={o.as_of}>{dayLong(o.as_of)}, 06:00 IST</option>)}
        </select>
      </label>
      <div className="wb-field">
        <span id="wb-lb">History window</span>
        <div className="wb-seg" role="radiogroup" aria-labelledby="wb-lb" onKeyDown={lbKey}>
          {meta.lookbacks.map((l) => {
            const ok = !opt || l <= opt.max_lookback;
            return (
              <button key={l} type="button" role="radio" aria-checked={p.lookback === l} tabIndex={p.lookback === l ? 0 : -1}
                disabled={!ok} title={ok ? undefined : "Reaches before the data period"} onClick={() => set({ lookback: l, day: null })}>{l} days</button>
            );
          })}
        </div>
      </div>
      <label className="wb-field narrow">
        <span>Crew budget</span>
        <span className="wb-stepper">
          <button type="button" aria-label="One fewer location" disabled={p.budget <= meta.budget.min} onClick={() => set({ budget: p.budget - 1 })}>−</button>
          <input type="number" inputMode="numeric" min={meta.budget.min} max={meta.budget.max} value={p.budget} aria-label="Locations the crew can look into this week"
            onChange={(e) => { const v = Number(e.target.value); if (v >= meta.budget.min && v <= meta.budget.max) set({ budget: v }); }} />
          <button type="button" aria-label="One more location" disabled={p.budget >= meta.budget.max} onClick={() => set({ budget: p.budget + 1 })}>+</button>
        </span>
      </label>
      {(["district", "category", "connection"] as const).map((k) => (
        <label className="wb-field" key={k}>
          <span>{k === "connection" ? "Connection type" : k[0].toUpperCase() + k.slice(1)}</span>
          <select value={p[k] ?? ""} onChange={(e) => set({ [k]: e.target.value || null, loc: null, day: null })}>
            <option value="">All</option>
            {meta.filters[k].map((v) => <option key={v} value={v}>{v}</option>)}
          </select>
        </label>
      ))}
      <label className="wb-field grow">
        <span>Search shown items</span>
        <input type="search" value={q} placeholder="Name or district" onChange={(e) => setQ(e.target.value)} />
      </label>
    </form>
  );
}

function Kpis({ q }: { q: QueueResponse }) {
  const all = [...q.queue.items, ...q.queue.abstentions];
  const sust = q.queue.items.reduce((s, i) => s + i.features.n_sustained, 0);
  const amb = all.reduce((s, i) => s + i.features.n_ambiguous, 0);
  const lb = q.queue.items.reduce((s, i) => s + i.features.n_lower_bound, 0);
  const trusted = all.length ? all.reduce((s, i) => s + i.features.trusted_share, 0) / all.length : 0;
  const tiles: [string, ReactNode, string][] = [
    ["Premises in scope", q.queue.in_scope, `${q.queue.eligible} eligible, ${q.queue.abstained} abstained`],
    ["Proposed this week", <>{q.queue.investigate}<small>/{q.queue.budget}</small></>, "event-history order, PROPOSED"],
    ["Sustained interruptions", sust, `eligible premises, ${q.queue.window.days} days; ${lb} with a lower-bound length`],
    ["Ambiguous no-supply runs", amb, "touch a data gap: brief or sustained unknown"],
    ["Minutes trusted", pct(trusted, 0), "mean over premises in scope"],
  ];
  return (
    <ul className="wb-kpis" aria-label="This view, SYNTHETIC">
      {tiles.map(([k, v, s]) => <li key={k}><span className="k">{k}</span><span className="v num">{v}</span><span className="s">{s}</span></li>)}
    </ul>
  );
}

// ------------------------------------------------------------------------------------------- queue

function CodeList({ codes, kind }: { codes: Code[]; kind: "reason" | "caveat" | "abstain" }) {
  if (!codes.length) return <p className="muted small">None.</p>;
  return (
    <ul className={`wb-codes ${kind}`}>
      {codes.map((c) => (
        <li key={c.code}>
          <span className="wb-code-h"><b>{c.label}</b>
            {kind === "reason" && <span className={`wb-use ${c.ordering ? "on" : ""}`}>{c.ordering ? "orders the queue" : "context only"}</span>}
            <code className="wb-code">{c.code}</code></span>
          <span className="small">{c.detail}</span>
          {c.next_step && <span className="small wb-next"><b>Next step (PROPOSED):</b> {c.next_step}</span>}
        </li>
      ))}
    </ul>
  );
}

function QueueRow({ it, on, onSelect }: { it: QueueItem; on: boolean; onSelect: () => void }) {
  const f = it.features;
  const chips = it.status === "ABSTAIN" ? it.abstentions : it.reasons;
  return (
    <li className={`wb-row ${STATUS_TONE[it.status]}${on ? " on" : ""}`}>
      <button type="button" onClick={onSelect} aria-current={on ? "true" : undefined} id={`loc-${it.location}`}>
        <span className="rank num" aria-label={it.rank ? `Rank ${it.rank}` : "Not ranked"}>{it.rank ?? "—"}</span>
        <span className="who">
          <b>{it.card.name}</b>
          <span className="small muted">{it.card.district} · {it.card.category} · {it.card.connection}</span>
          <span className="chips">{chips.slice(0, 2).map((c) => <span key={c.code} className="chip">{c.label}</span>)}{chips.length > 2 && <span className="chip more">+{chips.length - 2}</span>}</span>
        </span>
        <span className="nums">
          <span><b className="num">{f.n_sustained}</b><small>sustained</small></span>
          <span><b className="num">{n(f.sustained_min, 0)}</b><small>min</small></span>
          <span><b className="num">{pct(f.trusted_share, 0)}</b><small>trusted</small></span>
        </span>
        <span className="st"><StatusChip status={it.status} label={it.status === "INVESTIGATE" ? "Investigate" : it.status === "WATCH" ? "Watch" : it.status === "NO_RECENT" ? "No recent" : "Abstain"} />
          {it.review && <span className="wb-reviewed" title={it.review.decision_label}>Reviewed</span>}</span>
      </button>
    </li>
  );
}

function QueueList({ q, meta, selected, onSelect, p, set }: { q: QueueResponse; meta: Meta; selected: string | null; onSelect: (id: string) => void; p: Params; set: (u: Record<string, string | number | null>) => void }) {
  const items = q.queue.items;
  const lineAfter = p.sort === "priority" ? items.filter((i) => i.rank !== null && i.rank <= q.queue.budget).length : -1;
  return (
    <div className="wb-queue">
      <div className="wb-queue-h">
        <div>
          <h2 id="wb-queue-title">Investigation queue <Ev k="PROPOSED" /></h2>
          <p className="small muted">Ordered by event history in the {q.queue.window.days}-day window ({dayLabel(q.queue.window.from)} – {dayLabel(q.queue.window.to)}): sustained interruptions, then their minutes. Voltage is context and never moves an item.</p>
        </div>
        <label className="wb-field inline">
          <span>Sort shown items</span>
          <select value={p.sort} onChange={(e) => set({ sort: e.target.value })}>
            {meta.sorts.map((s) => <option key={s} value={s}>{s === "priority" ? "Queue order" : s === "evening" ? "Evening share" : s[0].toUpperCase() + s.slice(1)}</option>)}
          </select>
        </label>
      </div>
      {q.queue.budget_note && <p className="wb-note small" role="note">{q.queue.budget_note}</p>}
      {q.queue.hidden_by_search > 0 && <p className="small muted">{q.queue.hidden_by_search} ranked item(s) hidden by the search. Ranks are unchanged.</p>}
      <ol className="wb-list" aria-labelledby="wb-queue-title">
        {items.map((it, i) => (
          <QueueRowWithLine key={it.location} it={it} on={it.location === selected} onSelect={() => onSelect(it.location)} line={i === lineAfter - 1 && lineAfter > 0} budget={q.queue.budget} />
        ))}
      </ol>
      {items.length === 0 && <p className="wb-empty">No ranked premises match these filters and search.</p>}
      <h3 className="wb-abst-h">Abstained: evidence insufficient <span className="num">({q.queue.abstentions.length})</span></h3>
      <p className="small muted">Not ranked. UrjaSetu says why and what would resolve it, rather than guessing.</p>
      <ul className="wb-list abst">
        {q.queue.abstentions.map((it) => <QueueRow key={it.location} it={it} on={it.location === selected} onSelect={() => onSelect(it.location)} />)}
      </ul>
      {q.queue.abstentions.length === 0 && <p className="wb-empty">No abstentions in this view.</p>}
    </div>
  );
}

function QueueRowWithLine({ it, on, onSelect, line, budget }: { it: QueueItem; on: boolean; onSelect: () => void; line: boolean; budget: number }) {
  return (
    <>
      <QueueRow it={it} on={on} onSelect={onSelect} />
      {line && <li className="wb-budget-line" aria-label={`Crew budget: ${budget}. Items below the line are watched, not proposed.`}><span>Crew budget {budget} · below: watch</span></li>}
    </>
  );
}

function ReviewForm({ meta, item, p, onSaved }: { meta: Meta; item: { location: string; review: QueueItem["review"] }; p: Params; onSaved: () => void }) {
  const [decision, setDecision] = useState(item.review?.decision ?? "");
  const [note, setNote] = useState(item.review?.note ?? "");
  const [state, setState] = useState<{ s: "idle" | "saving" | "saved" | "error"; msg?: string }>({ s: "idle" });
  const save = async () => {
    if (!decision) { setState({ s: "error", msg: "Choose a decision first." }); return; }
    setState({ s: "saving" });
    try {
      await workbenchApi.review({ location: item.location, as_of: p.as_of, decision, note });
      setState({ s: "saved" });
      onSaved();
    } catch (e) { setState({ s: "error", msg: e instanceof Error ? e.message : String(e) }); }
  };
  return (
    <form className="wb-review" onSubmit={(e) => { e.preventDefault(); void save(); }} aria-label="Operator review">
      <fieldset>
        <legend>Your review for the week of {dayLabel(p.as_of)}</legend>
        {Object.entries(meta.decisions).map(([k, v]) => (
          <label key={k} className="wb-radio"><input type="radio" name="decision" value={k} checked={decision === k} onChange={() => setDecision(k)} />{v}</label>
        ))}
      </fieldset>
      <label className="wb-field"><span>Note (optional, 280 characters)</span>
        <textarea value={note} maxLength={280} rows={2} onChange={(e) => setNote(e.target.value)} /></label>
      <div className="wb-review-f">
        <button type="submit" className="wb-btn primary" disabled={state.s === "saving"}>{state.s === "saving" ? "Saving…" : "Save review"}</button>
        <span className="small muted" role="status">
          {state.s === "saved" ? "Saved in this session only. It appears in the export." : state.s === "error" ? state.msg : item.review ? `Last saved ${item.review.reviewed_at}` : "Kept in memory for this session; never sent anywhere."}
        </span>
      </div>
    </form>
  );
}

function bestDay(d: LocationDetail): string | null {
  if (!d.days.length) return null;
  let best = d.days[d.days.length - 1];
  for (const x of d.days) if (x.no_supply_min + (x.counts.AMBIGUOUS ?? 0) > best.no_supply_min + (best.counts.AMBIGUOUS ?? 0)) best = x;
  return best.day;
}

function LocationPanel({ meta, item, p, day, set, onReviewed }: { meta: Meta; item: QueueItem; p: Params; day: string | null; set: (u: Record<string, string | number | null>) => void; onReviewed: () => void }) {
  const key = `${item.location}|${p.as_of}|${p.lookback}`;
  const det = useFetch<LocationDetail>(key, () => workbenchApi.location(item.location, p));
  const shownDay = day ?? (det.data ? bestDay(det.data) : null);
  const tr = useFetch<DayTrace>(det.data && shownDay ? `${item.location}|${shownDay}|${p.as_of}` : null, () => workbenchApi.day(item.location, shownDay ?? "", p));
  const [view, setView] = useState<"chart" | "table">("chart");
  const [focusState, setFocusState] = useState<{ at: string; e: Episode } | null>(null);
  const at = `${item.location}|${shownDay}`;
  const focus = focusState?.at === at ? focusState.e : null;
  const setFocus = (e: Episode | null) => setFocusState(e ? { at, e } : null);
  const d = det.data;
  const dayEps = tr.data ? tr.data.episodes.filter((e) => e.day === shownDay) : [];
  return (
    <article className="wb-detail" aria-labelledby="wb-detail-h" key={item.location}>
      <header className="wb-detail-h">
        <div>
          <p className="eyebrow">Consumer premises · {item.rank ? `rank ${item.rank}` : "not ranked"}</p>
          <h2 id="wb-detail-h" tabIndex={-1}>{item.card.name}</h2>
          <p className="small muted">{item.card.district} · {item.card.state} · {item.card.category} · {item.card.connection}{item.card.listed_from ? ` · listed ${item.card.listed_from} to ${item.card.listed_to}` : ""}</p>
        </div>
        <div className="wb-detail-st"><StatusChip status={item.status} label={item.status_label} /><Ev k="SYNTHETIC" /></div>
      </header>
      <p className="wb-nomap small"><b>Transformer / feeder:</b> not available. These are consumer-premise readings, not asset telemetry; no mapping is inferred.</p>

      <div className="wb-cols2">
        {item.status === "ABSTAIN" ? (
          <Section title="Why UrjaSetu abstains" ev={["ASSUMED"]}><CodeList codes={item.abstentions} kind="abstain" /></Section>
        ) : (
          <Section title="Why it is in the queue" ev={["SYNTHETIC"]}><CodeList codes={item.reasons} kind="reason" /></Section>
        )}
        <Section title="Caveats on this evidence"><CodeList codes={item.caveats} kind="caveat" /></Section>
      </div>

      <Section title="Days in the window" ev={["SYNTHETIC"]} aside={<span className="small muted">minutes per day · choose a day</span>}>
        {det.error ? <Problem error={det.error} retry={det.retry} /> : !d ? <Skeleton label="Loading the window" rows={3} /> : (
          <WindowStrip days={d.days} selected={shownDay} onSelect={(x) => set({ day: x })} />
        )}
      </Section>

      <Section title={shownDay ? `Minute readings, ${dayLong(shownDay)}` : "Minute readings"} ev={["SYNTHETIC"]}
        aside={<div className="wb-seg small" role="radiogroup" aria-label="Show as">
          {(["chart", "table"] as const).map((v) => <button key={v} type="button" role="radio" aria-checked={view === v} onClick={() => setView(v)}>{v === "chart" ? "Chart" : "Table"}</button>)}
        </div>}>
        {tr.error ? <Problem error={tr.error} retry={tr.retry} /> : !tr.data ? <Skeleton label="Loading the minute readings" rows={5} /> : view === "chart" ? <DayTraceChart trace={tr.data} focus={focus} name={item.card.name} /> : <DayTraceTable trace={tr.data} />}
        <h4 className="wb-subh">Episodes starting this day <span className="num muted">({dayEps.length})</span></h4>
        {tr.data && dayEps.length === 0 && <p className="wb-empty small">No episodes start on this day.</p>}
        {dayEps.length > 0 && (
          <div className="wb-tablewrap">
            <table className="wb-table">
              <caption className="sr-only">Episodes on {shownDay}, with the rule that classified each (SYNTHETIC)</caption>
              <thead><tr><th scope="col">Class</th><th scope="col">Start–end (IST)</th><th scope="col">Minutes</th><th scope="col">Length known?</th><th scope="col">Evening min</th><th scope="col">Rule</th></tr></thead>
              <tbody>
                {dayEps.map((e) => (
                  <tr key={e.start + e.kind} className={focus === e ? "on" : ""}>
                    <th scope="row"><button type="button" className={`wb-kind k-${e.kind}`} onClick={() => setFocus(focus === e ? null : e)} aria-pressed={focus === e}>{KIND_LABEL[e.kind]}</button></th>
                    <td className="num">{hhmm(e.start_minute)}–{e.end.slice(11, 16)}{e.end.slice(0, 10) !== e.start.slice(0, 10) ? " (+1)" : ""}</td>
                    <td className="num">{e.minutes}{e.bridged_min ? <small> ({e.bridged_min} bridged)</small> : null}</td>
                    <td>{e.confidence === "complete" ? "Yes" : e.confidence === "lower bound" ? "At least this long" : "No: touches a gap"}{e.open_start ? " · start unseen" : ""}{e.open_end ? " · end unseen" : ""}</td>
                    <td className="num">{e.evening_minutes}</td>
                    <td className="small">{e.rule}{e.min_v !== undefined ? ` Min ${e.min_v} V, mean ${e.mean_v} V.` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <div className="wb-cols3">
        <Section title="Known"><ul className="wb-bul">{item.known.map((x) => <li key={x}>{x}</li>)}</ul></Section>
        <Section title="Unknown"><ul className="wb-bul">{item.unknown.map((x) => <li key={x}>{x}</li>)}</ul></Section>
        <Section title="Evidence needed"><ul className="wb-bul">{item.evidence_needed.map((x) => <li key={x}>{x}</li>)}</ul></Section>
      </div>

      <Section title="Safe next steps" ev={["PROPOSED"]}>
        <ol className="wb-steps">{item.next_steps.map((s) => <li key={s}>{s}</li>)}</ol>
        <ul className="wb-ladder" aria-label="Status of this item">
          <li className="on"><span>Recommendation</span><b>PROPOSED</b></li>
          <li><span>Sent to a utility</span><b>none</b></li>
          <li><span>Authorised</span><b>none</b></li>
          <li><span>Done in the field</span><b>none</b></li>
        </ul>
        <p className="small muted">UrjaSetu has no connection to any utility system, device or consumer. It cannot switch, control or message anything.</p>
      </Section>

      <Section title="Operator review" ev={["PROPOSED"]}>
        <ReviewForm key={`${item.location}|${p.as_of}|${item.review?.reviewed_at ?? ""}`} meta={meta} item={item} p={p} onSaved={onReviewed} />
      </Section>
    </article>
  );
}

// In the single-column layout the detail sits below the whole queue: bring it into view and move focus to its heading.
function revealDetail() {
  if (!window.matchMedia("(max-width: 1100px)").matches) return;
  window.setTimeout(() => {
    const h = document.getElementById("wb-detail-h");
    if (!h) return;
    h.focus({ preventScroll: true });
    h.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, 0);
}

function QueueTab({ meta, q, p, loc, day, set, onReviewed }: { meta: Meta; q: QueueResponse; p: Params; loc: string | null; day: string | null; set: (u: Record<string, string | number | null>) => void; onReviewed: () => void }) {
  const all = [...q.queue.items, ...q.queue.abstentions];
  const item = all.find((i) => i.location === loc) ?? q.queue.items[0] ?? q.queue.abstentions[0] ?? null;
  return (
    <div className="wb-split">
      <QueueList q={q} meta={meta} selected={item?.location ?? null} p={p} set={set} onSelect={(id) => { set({ loc: id, day: null }); revealDetail(); }} />
      {item ? <LocationPanel meta={meta} item={item} p={p} day={item.location === loc ? day : null} set={set} onReviewed={onReviewed} />
        : <div className="wb-detail wb-empty">Nothing to show for these filters.</div>}
    </div>
  );
}

// ------------------------------------------------------------------------------------------- coverage

function CoverageTab({ p, set }: { p: Params; set: (u: Record<string, string | number | null>) => void }) {
  const key = `${p.as_of}|${p.lookback}|${p.category}|${p.connection}|${p.district}`;
  const cov = useFetch<Coverage>(key, () => workbenchApi.coverage(p));
  const [view, setView] = useState<"chart" | "table">("chart");
  if (cov.error) return <Problem error={cov.error} retry={cov.retry} />;
  if (!cov.data) return <Skeleton label="Loading coverage" rows={8} />;
  const c = cov.data;
  const open = (id: string) => set({ tab: "queue", loc: id, day: null });
  return (
    <div className="wb-stack">
      <Section title="Coverage before the as-of cut" ev={["SYNTHETIC"]} id="wb-cov"
        aside={<div className="wb-seg small" role="radiogroup" aria-label="Show as">
          {(["chart", "table"] as const).map((v) => <button key={v} type="button" role="radio" aria-checked={view === v} onClick={() => setView(v)}>{v === "chart" ? "Grid" : "Table"}</button>)}
        </div>}>
        <p className="small muted">One row per monitored premises, one column per day from {dayLabel(c.days[0])} to {dayLabel(c.days[c.days.length - 1])}. Days after the cut are not shown: nothing after it is known at decision time. A blank is unknown, never an outage.</p>
        {view === "chart" ? <CoverageGrid rows={c.rows} days={c.days} windowFrom={c.window.from} onSelect={open} /> : (
          <div className="wb-tablewrap">
            <table className="wb-table compact">
              <caption className="sr-only">Coverage state per premises and day (SYNTHETIC)</caption>
              <thead><tr><th scope="col">Premises</th>{Object.keys(COVERAGE_STATES).map((s) => <th key={s} scope="col">{COVERAGE_STATES[s]}</th>)}</tr></thead>
              <tbody>{c.rows.map((r) => (
                <tr key={r.location}><th scope="row">{r.name}</th>{Object.keys(COVERAGE_STATES).map((s) => <td key={s} className="num">{r.days.filter((d) => d.state === s).length}</td>)}</tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Section>
      <Section title="Data-quality findings" ev={["SYNTHETIC"]} id="wb-q">
        <p className="small muted">Counted when the files were read. None of these is repaired silently: conflicting hours become unknown, implausible readings become unknown, rows with unreadable timestamps are dropped.</p>
        <div className="wb-tablewrap">
          <table className="wb-table">
            <caption className="sr-only">Quality counters per premises (SYNTHETIC)</caption>
            <thead><tr><th scope="col">Premises</th><th scope="col">Trusted in window</th><th scope="col">Rows read</th><th scope="col">Identical duplicates</th><th scope="col">Conflicting hours</th><th scope="col">Implausible minutes</th><th scope="col">Bad timestamps</th><th scope="col">Hours marked [Offline]</th></tr></thead>
            <tbody>{c.rows.map((r) => (
              <tr key={r.location}>
                <th scope="row"><button type="button" className="wb-linkbtn" onClick={() => open(r.location)}>{r.name}</button></th>
                <td className="num">{pct(r.window_trusted_share, 0)}</td><td className="num">{r.parse.rows}</td>
                <td className="num">{r.parse.duplicate_rows || "—"}</td><td className="num">{r.parse.conflict_hours || "—"}</td>
                <td className="num">{r.parse.implausible_min || "—"}</td><td className="num">{r.parse.bad_time_rows || "—"}</td>
                <td className="num">{r.parse.offline_marked_hours || "—"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <p className="small muted">File: {c.file.rows} rows; {c.file.bad_time_rows} with an unreadable date or hour; {c.file.outside_period_rows} outside the period.</p>
      </Section>
    </div>
  );
}

// ------------------------------------------------------------------------------------------- baselines

function BaselinesTab({ q }: { q: QueueResponse }) {
  const c = q.comparison;
  const r = q.research;
  const ci = (g: { lo: number | null; hi: number | null }) => (g.lo === null || g.hi === null ? "" : ` [${g.lo >= 0 ? "+" : "−"}${n(Math.abs(g.lo), 3)}, ${g.hi >= 0 ? "+" : "−"}${n(Math.abs(g.hi), 3)}]`);
  return (
    <div className="wb-stack">
      <Section title="Same budget, same premises: which list would have found next week's interruptions?" ev={["SYNTHETIC", "UNVERIFIED"]} id="wb-cmp">
        {!c.available ? <p className="wb-empty">{c.why}</p> : (
          <>
            <p className="small muted">Each method picks {c.methods[0]?.k} of the {c.eligible} eligible premises using only data before the cut. Scored on {dayLabel(c.outcome_week!.from)} – {dayLabel(c.outcome_week!.to)}: a sustained interruption in that week ({c.positives} of {c.outcome_known} premises with a known outcome). The queue never sees this week.</p>
            <div className="wb-tablewrap">
              <table className="wb-table">
                <caption className="sr-only">Retrospective comparison at the same budget (SYNTHETIC)</caption>
                <thead><tr><th scope="col">Method</th><th scope="col">Role</th><th scope="col">Evidence</th><th scope="col">Found</th><th scope="col">Precision</th><th scope="col">Picked</th></tr></thead>
                <tbody>{c.methods.map((m) => (
                  <tr key={m.method} className={m.method === "H" ? "ours" : ""}>
                    <th scope="row">{m.label}</th><td>{m.role}</td><td><Ev k={m.evidence} /></td>
                    <td className="num">{m.hits === null ? "—" : `${m.method === "R" ? n(m.hits, 2) : m.hits} of ${m.k}`}{m.unknown ? ` (${m.unknown} unknown)` : ""}</td>
                    <td className="num">{m.precision === null ? "—" : pct(m.precision, 0)}</td>
                    <td className="small">{m.method === "R" ? "expected value" : m.top.map((t) => t.replace("syn-site-", "Site ")).join(", ")}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            <p className="wb-note small" role="note">{c.note} Event history (H) and the voltage-informed order (V) share {c.overlap_H_V} of {c.methods[0]?.k} picks.</p>
            {c.weeks.length > 1 && (
              <div className="wb-tablewrap">
                <table className="wb-table compact">
                  <caption>Every week with a known next week, at this window and budget</caption>
                  <thead><tr><th scope="col">As of</th><th scope="col">Eligible</th><th scope="col">With an interruption next week</th><th scope="col">H</th><th scope="col">H-min</th><th scope="col">V</th><th scope="col">Random (expected)</th></tr></thead>
                  <tbody>{c.weeks.map((w) => (
                    <tr key={w.as_of}><th scope="row">{dayLabel(w.as_of)}</th><td className="num">{w.eligible}</td><td className="num">{w.positives} of {w.known}</td>
                      <td className="num">{w.hits.H}</td><td className="num">{w.hits.Hmin}</td><td className="num">{w.hits.V}</td><td className="num">{n(w.hits.R ?? 0, 2)}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </>
        )}
      </Section>
      <Section title="Why the queue is ordered by event history" ev={["SYNTHETIC"]} id="wb-why">
        <div className="wb-cols2">
          <div className="wb-card">
            <h4>Phase 5 Track S holdout <span className="muted small">(60 synthetic worlds)</span></h4>
            <p className="small">{r.track_s.reading}</p>
            <ul className="wb-gates">{r.track_s.gates.map((g) => (
              <li key={g.gate}><span className={`wb-verdict ${g.verdict === "PASS" ? "pass" : g.verdict === "FAIL" ? "fail" : "inc"}`}>{g.gate} · {g.verdict}</span>
                <span className="num">{g.mean === null ? "" : `${g.mean >= 0 ? "+" : "−"}${n(Math.abs(g.mean), 3)}`}{ci(g)}</span></li>
            ))}</ul>
            <p className="xsmall muted">{r.track_s.label} · <code>{r.track_s.source}</code></p>
          </div>
          <div className="wb-card">
            <h4>Phase 4 transformer ranking <span className="muted small">(synthetic subdivisions)</span></h4>
            <p className="small">{r.phase4.reading}</p>
            {r.phase4.u_minus_h.mean !== null && (
              <ul className="wb-gates"><li><span className="wb-verdict fail">UrjaSetu − event history</span>
                <span className="num">{n(r.phase4.u_minus_h.mean, 3)} [{n(r.phase4.u_minus_h.ci95?.[0] ?? 0, 3)}, {n(r.phase4.u_minus_h.ci95?.[1] ?? 0, 3)}] Precision@12</span></li></ul>
            )}
            <div className="wb-tablewrap">
              <table className="wb-table compact">
                <caption>Precision@12, primary context, every registered comparator</caption>
                <thead><tr><th scope="col">Method</th><th scope="col">Role</th><th scope="col" className="num">Precision@12</th></tr></thead>
                <tbody>{r.phase4.comparators.map((m) => (
                  <tr key={m.code} className={m.code === "H" ? "ours" : m.role.startsWith("oracle") ? "oracle" : ""}>
                    <th scope="row">{m.name} <span className="wb-code">{m.code}</span></th>
                    <td>{m.role}</td><td className="num">{n(m.p_at_12, 3)}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
            <p className="xsmall muted">Oracle rows read the simulated truth; they bound what any method could reach and are not methods.</p>
            <p className="xsmall muted">{r.phase4.label} · <code>{r.phase4.source}</code></p>
          </div>
        </div>
      </Section>
    </div>
  );
}

// ------------------------------------------------------------------------------------------- method and limits

function MethodTab({ meta, q }: { meta: Meta; q: QueueResponse | null }) {
  const pd = meta.product_decision;
  return (
    <div className="wb-stack">
      <Section title="Registered product decision" id="wb-pd" aside={<code className="wb-code">{pd.code}</code>}>
        <p><b>{pd.product.replaceAll("_", " ").toLowerCase().replace(/^./, (c) => c.toUpperCase())}.</b> {pd.meaning}</p>
        <p className="small muted">Track S: {pd.track_s_state} · Track P: {pd.track_p_state} · source <code>{pd.source}</code></p>
        <p className="small"><b>Next step:</b> {pd.next_step}</p>
      </Section>
      <Section title="Datasets" id="wb-ds">
        <div className="wb-cols2">
          {meta.datasets.map((d) => (
            <div key={d.id} className={`wb-card ds ${d.status === "AVAILABLE" ? "" : "blocked"}`}>
              <div className="wb-card-h"><h4>{d.title}</h4><Ev k={d.evidence} /></div>
              <p className="small"><b>Status:</b> {d.status.replaceAll("_", " ")} · <b>Period:</b> {d.period.from} to {d.period.to}{d.locations ? ` · ${d.locations} premises, ${d.rows} rows` : ""}</p>
              <p className="small">{d.note}</p>
              {d.data_sha256 && <p className="xsmall mono wb-hash">data sha256 {d.data_sha256}</p>}
            </div>
          ))}
        </div>
      </Section>
      {q && (
        <Section title="Four clocks, kept apart" id="wb-clock">
          <dl className="wb-dl">
            <dt>Observation time</dt><dd>{q.times.observation_period.from} to {q.times.observation_period.to} (IST minute of each reading)</dd>
            <dt>Availability (as of)</dt><dd>{q.times.as_of}; latest day used {q.times.latest_day_used}. {q.times.availability_rule} <Ev k="ASSUMED" /></dd>
            <dt>Ingestion</dt><dd>{q.times.ingested_at} (when this server loaded the fixture)</dd>
            <dt>Processing</dt><dd>{q.times.processed_at} (this view). Reports add their own generation time.</dd>
          </dl>
        </Section>
      )}
      <Section title="Thresholds and rules" id="wb-th">
        <div className="wb-tablewrap">
          <table className="wb-table compact">
            <caption className="sr-only">Thresholds with their basis</caption>
            <thead><tr><th scope="col">Rule</th><th scope="col">Value</th><th scope="col">Basis</th></tr></thead>
            <tbody>{meta.thresholds.map((t) => <tr key={t.name}><th scope="row">{t.name}</th><td>{t.value}</td><td>{t.basis.startsWith("ASSUMED") ? <Ev k="ASSUMED" /> : t.basis}</td></tr>)}</tbody>
          </table>
        </div>
        <dl className="wb-dl">{Object.entries(meta.classification_rules).map(([k, v]) => <Fragment key={k}><dt>{KIND_LABEL[k]}</dt><dd>{v}</dd></Fragment>)}</dl>
      </Section>
      <Section title="Evidence classes" id="wb-ev">
        <ul className="wb-evlist">{Object.entries(meta.evidence_classes).map(([k, v]) => <li key={k}><Ev k={k} /><span className="small">{v}</span></li>)}</ul>
      </Section>
      <div className="wb-cols2">
        <Section title="Limitations" id="wb-lim"><ul className="wb-bul">{meta.limitations.map((x) => <li key={x}>{x}</li>)}</ul></Section>
        <Section title="Never claimed" id="wb-nc"><ul className="wb-bul">{meta.never_claimed.map((x) => <li key={x}>{x}</li>)}</ul></Section>
      </div>
      <Section title="Provenance" id="wb-prov">
        <dl className="wb-dl mono small">
          <dt>Engine</dt><dd>{meta.provenance.engine}, code fingerprint {meta.provenance.code_fingerprint}</dd>
          <dt>Fixture</dt><dd>{meta.provenance.fixture_version}, seed {meta.provenance.seed}, {meta.provenance.generator}</dd>
          <dt>Data sha256</dt><dd className="wb-hash">{meta.provenance.data_sha256}</dd>
          <dt>Locations sha256</dt><dd className="wb-hash">{meta.provenance.locations_sha256}</dd>
          <dt>Integrations</dt><dd>{meta.integrations}</dd>
        </dl>
      </Section>
    </div>
  );
}

// ------------------------------------------------------------------------------------------- page

export function WorkbenchView() {
  useEffect(() => { document.title = "UrjaSetu · Reliability Investigation Workbench (SYNTHETIC)"; }, []);
  const [metaNonce, setMetaNonce] = useState(0);
  const meta = useFetch<Meta>(`meta${metaNonce}`, () => workbenchApi.meta());
  const [p, tab, loc, day, set] = useParams(meta.data);
  const [qNonce, setQNonce] = useState(0);
  const qKey = p ? JSON.stringify(p) + qNonce : null;
  const queue = useFetch<QueueResponse>(qKey, () => workbenchApi.queue(p!));
  const q = queue.data ?? queue.last;
  const [resetting, setResetting] = useState(false);
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const reset = async () => {
    setResetting(true);
    try { await workbenchApi.reset(); } finally {
      setResetting(false);
      navigate("/workbench", { replace: true, scroll: false });
      setQNonce((x) => x + 1);
      setMetaNonce((x) => x + 1);
    }
  };
  const tabKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const i = TABS.findIndex((t) => t.id === tab);
    const j = e.key === "ArrowRight" ? (i + 1) % TABS.length : e.key === "ArrowLeft" ? (i - 1 + TABS.length) % TABS.length : e.key === "Home" ? 0 : e.key === "End" ? TABS.length - 1 : -1;
    if (j < 0) return;
    e.preventDefault();
    set({ tab: TABS[j].id === "queue" ? null : TABS[j].id });
    tabRefs.current[TABS[j].id]?.focus();
  };
  const stale = queue.loading && !!queue.last;
  const summary = useMemo(() => (q && p ? `As of ${dayLong(p.as_of)} 06:00 IST · ${q.queue.window.days}-day window · crew budget ${q.queue.budget}` : ""), [q, p]);

  return (
    <div className="wb paper">
      <a href="#wb-main" className="skip">Skip to content</a>
      <TopBar meta={meta.data} params={p} onReset={() => void reset()} resetting={resetting} />
      <main id="wb-main" className="wb-main">
        {meta.error ? <Problem error={meta.error} retry={meta.retry} /> : !meta.data || !p ? <Skeleton label="Loading the workbench" rows={6} /> : (
          <>
            <div className="wb-head">
              <div>
                <p className="eyebrow">Distribution reliability · consumer-premise supply records</p>
                <h1 className="wb-title">Which supply problems should the crew look into first, and where is the data too poor to say?</h1>
              </div>
              <p className="wb-summary small" aria-live="polite">{summary}{stale ? " · updating…" : ""}</p>
            </div>
            <Banner meta={meta.data} />
            <Controls meta={meta.data} p={p} set={set} />
            {queue.error && !q ? <Problem error={queue.error} retry={queue.retry} /> : !q ? <Skeleton label="Loading the queue" rows={6} /> : (
              <>
                {queue.error && <Problem error={queue.error} retry={queue.retry} />}
                <Kpis q={q} />
                <div className="wb-tabs" role="tablist" aria-label="Workbench views" onKeyDown={tabKey}>
                  {TABS.map((t) => (
                    <button key={t.id} ref={(el) => { tabRefs.current[t.id] = el; }} type="button" role="tab" id={`tab-${t.id}`}
                      aria-selected={tab === t.id} aria-controls={`panel-${t.id}`} tabIndex={tab === t.id ? 0 : -1}
                      onClick={() => set({ tab: t.id === "queue" ? null : t.id })}>{t.label}</button>
                  ))}
                </div>
                <div className={`wb-panel${stale ? " stale" : ""}`} role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} aria-busy={stale}>
                  {tab === "queue" && <QueueTab meta={meta.data} q={q} p={p} loc={loc} day={day} set={set} onReviewed={() => setQNonce((x) => x + 1)} />}
                  {tab === "coverage" && <CoverageTab p={p} set={set} />}
                  {tab === "baselines" && <BaselinesTab q={q} />}
                  {tab === "method" && <MethodTab meta={meta.data} q={q} />}
                </div>
                <footer className="wb-foot small muted">
                  <span>{q.provenance.engine} · code {q.provenance.code_fingerprint} · data sha256 {q.provenance.data_sha256.slice(0, 16)}… · seed {q.provenance.seed}</span>
                  <span>SYNTHETIC · decision support only · localhost, no authentication · <Link to="/research">Research archive</Link></span>
                </footer>
              </>
            )}
          </>
        )}
      </main>
    </div>
  );
}
