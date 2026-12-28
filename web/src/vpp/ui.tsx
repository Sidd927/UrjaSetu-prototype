import type { ReactNode } from "react";
import { Link } from "../router";
import { useVpp, type Busy, type Loaded } from "./store";

export function Loading({ what }: { what: string }) {
  return <p className="v-loading" role="status"><span className="spinner" aria-hidden="true" /> Loading {what}</p>;
}

/** Loading, error and data states for one view. `empty` is shown for the expected "not yet" answers. */
export function Show<T>({ of, what, empty, children }: { of: Loaded<T>; what: string; empty?: ReactNode; children: (d: T) => ReactNode }) {
  const { retry } = useVpp();
  if (of.data) return <>{children(of.data)}</>;
  if (of.error && empty && ["no_event", "not_dispatched", "not_settled"].includes(of.code ?? "")) return <>{empty}</>;
  if (of.error) return <div className="v-alert" role="alert"><p>{of.error}</p><button type="button" className="v-btn ghost" onClick={retry}>Try again</button></div>;
  return <Loading what={what} />;
}

export function Section({ id, title, lede, aside, children }: { id?: string; title: string; lede?: ReactNode; aside?: ReactNode; children?: ReactNode }) {
  const h = `${id ?? title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-h`;
  return (
    <section className="v-sec" id={id} aria-labelledby={h}>
      <div className="v-sec-h"><div><h2 id={h} tabIndex={-1}>{title}</h2>{lede && <p>{lede}</p>}</div>{aside}</div>
      {children}
    </section>
  );
}

export function PageHead({ title, children, aside }: { title: string; children?: ReactNode; aside?: ReactNode }) {
  return <header className="v-pagehead"><div><h1>{title}</h1>{children && <div className="v-lede">{children}</div>}</div>{aside}</header>;
}

/** A few named figures. `hint` says what the figure is, so no number stands alone. */
export function Facts({ items }: { items: { label: string; value: ReactNode; hint?: ReactNode; tone?: "good" | "bad" }[] }) {
  return <dl className="v-facts">{items.map((f) => <div key={f.label} className={f.tone}><dt>{f.label}</dt><dd>{f.value}</dd>{f.hint && <dd className="hint">{f.hint}</dd>}</div>)}</dl>;
}

export function Step({ kind, path, body, children, ghost, disabled, after }: { kind: Exclude<Busy, null>; path: string; body?: unknown; children: ReactNode; ghost?: boolean; disabled?: boolean; after?: () => void }) {
  const { act, busy } = useVpp();
  const run = (b: HTMLButtonElement) => {
    const home = b.closest("section")?.id;
    void act(kind, path, body).then((ok) => {
      if (ok) after?.();
      // The button is gone or was off while the step ran. Without this the keyboard starts again at the top of the page.
      if (ok) setTimeout(() => { if (document.activeElement === document.body) (document.getElementById(`${home}-h`) ?? document.getElementById("main"))?.focus({ preventScroll: true }); }, 60);
    });
  };
  return (
    <button type="button" className={`v-btn${ghost ? " ghost" : ""}`} disabled={disabled || busy !== null} onClick={(e) => run(e.currentTarget)}>
      {busy === kind && <span className="spinner" aria-hidden="true" />}{children}
    </button>
  );
}

export const Go = ({ to, children, ghost }: { to: string; children: ReactNode; ghost?: boolean }) => <Link to={to} className={`v-btn${ghost ? " ghost" : ""}`}>{children}</Link>;
/** Leads to wherever today's event stands, or to planning one. */
export function TodaysEvent() {
  const { event } = useVpp();
  if (!event || event.state === "cancelled") return <Go to="/operator/event">Plan an event</Go>;
  return <Go to={event.state === "planned" ? "/operator/event" : event.state === "settled" ? "/settlement" : "/dispatch"}>Open today's event</Go>;
}

export function Empty({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return <div className="v-empty"><h2>{title}</h2><p>{children}</p>{action}</div>;
}

const TONE: Record<string, string> = {
  "IMPLEMENTED AND TESTED": "yes", "SIMULATED ONLY": "sim", "IMPLEMENTED BUT NOT FIELD-VALIDATED": "sim", "PARTIALLY IMPLEMENTED": "part",
  PROPOSED: "no", "NOT IMPLEMENTED": "no", "EXTERNAL DEPENDENCY": "part", UNKNOWN: "no",
};
/** Shape and words carry the meaning; colour only repeats it. */
export function Maturity({ is }: { is: string }) {
  const words = is.charAt(0) + is.slice(1).toLowerCase();
  return <span className={`v-mat ${TONE[is.toUpperCase()] ?? "sim"}`}>{words}</span>;
}
export const Tag = ({ children, tone = "plain" }: { children: ReactNode; tone?: "plain" | "good" | "bad" | "near" | "lamp" | "off" }) => <span className={`v-tag ${tone}`}>{children}</span>;
