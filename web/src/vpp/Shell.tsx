import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useLocation } from "../router";
import { Mark } from "../ui/Brand";
import type { EventData, EventState, ScenarioKey } from "./api";
import { int, shortDay } from "./format";
import { Guide, useGuide } from "./Guide";
import { useVpp } from "./store";

const SITE = [["/platform", "How it works"], ["/operator", "Operator console"], ["/research", "Research"], ["/about", "About"]] as const;
export const CONSOLE = [
  ["/operator", "Neighbourhood"], ["/forecast", "Forecast"], ["/fleet", "Homes"], ["/operator/event", "Event plan"], ["/dispatch", "Dispatch"], ["/settlement", "Settlement"], ["/scenarios", "Compare"],
] as const;
const EVENT_TEXT: Record<EventState, string> = { planned: "Planned, nobody asked yet", notified: "Homes asked", dispatched: "Evening has run", settled: "Settled", cancelled: "Cancelled" };

const eventText = (e: EventData) => (e.state === "planned" && e.summary.selected === 0 ? "Planned, nobody can be asked" : EVENT_TEXT[e.state]);

function Header({ inConsole }: { inConsole: boolean }) {
  const { path } = useLocation();
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [path]);
  return (
    <header className="v-top">
      <div className="v-wrap v-top-in">
        <Link to="/" className="v-brand"><Mark size={28} /><span>UrjaSetu</span><span lang="hi">ऊर्जासेतु</span><span className="sr-only">, home page</span></Link>
        <button type="button" className="v-menu" aria-expanded={open} aria-controls="site-nav" onClick={() => setOpen((o) => !o)}>Menu</button>
        <nav id="site-nav" aria-label="Site" className={open ? "open" : ""}>
          {SITE.map(([to, t]) => <Link key={to} to={to} aria-current={path === to || (to === "/operator" && inConsole) ? "page" : undefined}>{t}</Link>)}
        </nav>
      </div>
    </header>
  );
}

function ConsoleBar() {
  const { path } = useLocation();
  const { meta, event, estop, reset, busy, offline, retry, failed, dismiss } = useVpp();
  const guide = useGuide();
  const tabs = useRef<HTMLElement>(null), alert = useRef<HTMLDivElement>(null);
  useEffect(() => { // the message can be a whole screen above the button that caused it
    if (!failed) return;
    alert.current?.scrollIntoView({ block: "center" });
    alert.current?.focus({ preventScroll: true });
  }, [failed]);
  useEffect(() => { // on a phone the row of pages scrolls sideways, so bring the open one into view
    const row = tabs.current, now = row?.querySelector<HTMLElement>("[aria-current]");
    if (row && now) row.scrollLeft = now.offsetLeft - row.offsetLeft - 60;
  }, [path]);
  return (
    <>
      <div className="v-console">
        <div className="v-wrap">
          <nav ref={tabs} aria-label="Operator console" className="v-tabs">{CONSOLE.map(([to, t]) => <Link key={to} to={to} aria-current={path === to ? "page" : undefined}>{t}</Link>)}</nav>
          <div className="v-status">
            {meta ? (
              <>
                <label>
                  <select aria-label="Neighbourhood" value={meta.scenario} disabled={busy !== null} onChange={(e) => void reset(e.target.value as ScenarioKey, meta.seed)}>
                    {meta.scenarios.map((s) => <option key={s.key} value={s.key}>{int(s.homes)} homes, {s.transformers === 1 ? "one transformer" : `${s.transformers} transformers`}</option>)}
                  </select>
                </label>
                {meta.scenario === "n40" && (
                  <label>Evening
                    <select value={meta.seed} disabled={busy !== null} onChange={(e) => void reset(meta.scenario, Number(e.target.value))}>
                      {meta.evenings.map((x) => <option key={x.key} value={x.seed}>{x.title.replace(" evening", "")}</option>)}
                      {!meta.evenings.some((x) => x.seed === meta.seed) && <option value={meta.seed}>Seed {meta.seed}</option>}
                    </select>
                  </label>
                )}
                <p><span>Simulated time</span>{shortDay(meta.date)}, {meta.ran ? "end of the evening" : meta.now}</p>
                <p><span>Event</span>{event ? eventText(event) : "None yet"}</p>
                {estop && <p className="stop"><span>Emergency stop</span>On</p>}
                <div className="v-status-act">
                  {!guide.on && <button type="button" className="v-link" onClick={guide.start}>Guided demo</button>}
                  <button type="button" className="v-btn ghost sm" disabled={busy !== null} onClick={() => (guide.on ? guide.start() : void reset(meta.scenario, meta.evenings.some((x) => x.seed === meta.seed) ? meta.seed : meta.demo_seed))}>
                    {busy === "reset" && <span className="spinner" aria-hidden="true" />}Reset demo
                  </button>
                </div>
              </>
            ) : <p>{offline ? "Not connected" : "Connecting to the demo"}</p>}
          </div>
        </div>
      </div>
      {offline && <div className="v-wrap"><div className="v-alert" role="alert"><p>{offline}</p><button type="button" className="v-btn ghost sm" onClick={retry}>Try again</button></div></div>}
      {failed && <div className="v-wrap"><div ref={alert} tabIndex={-1} className="v-alert" role="alert"><p>{failed}</p><button type="button" className="v-btn ghost sm" onClick={dismiss}>Close</button></div></div>}
    </>
  );
}

export function Shell({ children, console: inConsole = false }: { children: ReactNode; console?: boolean }) {
  const { on } = useGuide();
  return (
    <div className={`vpp${inConsole ? " is-console" : ""}${on && inConsole ? " guided" : ""}`}>
      <a href="#main" className="skip">Skip to content</a>
      <Header inConsole={inConsole} />
      {inConsole && <div className="v-sim" role="note"><div className="v-wrap"><b>Simulation.</b> <span className="long">Synthetic homes and simulated batteries.</span> No household, device, message or payment is real.</div></div>}
      {inConsole && <ConsoleBar />}
      <main id="main" tabIndex={-1} className={inConsole ? "v-wrap v-work" : undefined}>{children}</main>
      <footer className="v-foot">
        <div className="v-wrap">
          <p>UrjaSetu is a software prototype. Its homes, batteries, demand and results are synthetic or simulated. It is not connected to any DISCOM, inverter maker, message service or household. The local server has no login, so keep it on this computer.</p>
          <nav aria-label="Footer"><Link to="/platform">How it works</Link><Link to="/operator">Operator console</Link><Link to="/scenarios">Compare evenings and sizes</Link><Link to="/research">Research</Link><Link to="/about">About and limits</Link></nav>
        </div>
      </footer>
      {inConsole && <Guide />}
    </div>
  );
}
