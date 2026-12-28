// The fifteen-step demonstration. It drives the same buttons an operator uses, so nothing in it is staged separately.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { navigate, useLocation } from "../router";
import type { EventData, Meta } from "./api";
import { int } from "./format";
import { useVpp, type Busy } from "./store";

type Todo = { label: string; kind: Exclude<Busy, null>; path: string; body?: unknown; done: (e: EventData | null) => boolean };
type GuideStep = { title: string; text: string | ((m: Meta) => string); to: string; at?: string; todo?: Todo };
const past = (...s: string[]) => (e: EventData | null) => !!e && s.includes(e.state);
export const STEPS: GuideStep[] = [
  { title: "Meet the street and its transformer", text: (m) => { const s = m.scenarios.find((x) => x.key === m.scenario); return `${int(s?.homes)} synthetic homes share ${s?.transformers === 1 ? "one" : int(s?.transformers)} ${s?.kva ?? ""} kVA transformer${s?.transformers === 1 ? "" : "s"}. It is 16:00 on a hot day with weak wind, and the evening is expected to run short.`; }, to: "/operator", at: "street" },
  { title: "Read the forecast", text: "Demand, solar and supply for each quarter hour, with the likely range and the errors on days the model never saw.", to: "/forecast", at: "demand" },
  { title: "Check the batteries", text: "Each home's charge, reserve and reading age. A home with a missing reading is left out, not guessed.", to: "/fleet", at: "fleet" },
  { title: "Count the homes that can help", text: "Most homes drop out along the way: no battery, not in the programme, or too little charge to spare. The street keeps only the few that pass every check.", to: "/fleet", at: "eligible" },
  { title: "See what the grid allows", text: "Every battery has to refill. The grid check holds a home back when its refill could overload its own phase. Over 93 simulated evenings that cut new overload from 330 to 45 minutes, and cost a third of the energy.", to: "/operator", at: "phases" },
  { title: "Create the event", text: "Use the forecast request. The planner chooses homes by rotation and need, from those the grid check leaves.", to: "/operator/event", at: "create", todo: { label: "Create the event", kind: "create", path: "/event", body: { operator: "Demo operator" }, done: past("planned", "notified", "dispatched", "settled") } },
  { title: "Check safety, independently", text: "Separate code tests every chosen home again. It can remove a home, never add one. The grid check and the reason for each home are below it.", to: "/operator/event", at: "safety" },
  { title: "Ask the homes", text: "Simulated calls and texts, with simulated answers. A home that says no is out at once.", to: "/dispatch", at: "ask", todo: { label: "Simulate the messages", kind: "notify", path: "/event/notify", done: past("notified", "dispatched", "settled") } },
  { title: "Run the evening", text: "The same evening is simulated twice, with and without the event, so the difference is due to the event alone.", to: "/dispatch", at: "run", todo: { label: "Run the event", kind: "dispatch", path: "/event/dispatch", done: past("dispatched", "settled") } },
  { title: "Read what was delivered", text: "What the event took off the evening, against the power available and the transformer's rating.", to: "/dispatch", at: "feeder" },
  { title: "Look at each phase", text: "The total can fall while one phase stays overloaded. This page shows both, and says when they disagree.", to: "/dispatch", at: "network" },
  { title: "See what each battery did", text: "Every home is checked at planning and again when its turn comes. A home can pass the first check and be stopped by the second.", to: "/dispatch", at: "batteries" },
  { title: "Watch the refill", text: "The batteries take back more energy than they gave. If they all refill at once they can make a second peak.", to: "/dispatch", at: "rebound" },
  { title: "Settle the money", text: "Operator, households and both together, to the paisa. At these illustrative prices the event loses money, and the page says so.", to: "/settlement", at: "value", todo: { label: "Settle the event", kind: "settle", path: "/event/settle", done: past("settled") } },
  { title: "Draw the conclusion", text: "What worked this evening, what did not, and what nobody has tested yet.", to: "/settlement", at: "verdict" },
];

type G = { on: boolean; n: number; start: () => void; stop: () => void; go: (n: number) => void };
const Ctx = createContext<G | null>(null);
const KEY = "urjasetu-vpp-guide";

export function show(id: string) {
  // The section may still be loading, so look for it for a short while.
  let left = 25;
  const look = () => {
    const el = document.getElementById(id);
    if (el) {
      const calm = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      el.scrollIntoView({ block: "start", behavior: calm ? "instant" : "smooth" });
    } else if (left-- > 0) setTimeout(look, 120);
  };
  setTimeout(look, 60);
}

export function GuideProvider({ children }: { children: ReactNode }) {
  const [n, setN] = useState<number>(() => Number(sessionStorage.getItem(KEY) ?? 0));
  const { meta, event, reset } = useVpp();
  useEffect(() => { sessionStorage.setItem(KEY, String(n)); }, [n]);
  const go = useCallback((k: number) => {
    const s = STEPS[k - 1];
    setN(k);
    if (!s) return;
    navigate(s.to);
    if (s.at) show(s.at);
  }, []);
  // The guide tells one evening from its beginning, so it starts from a clean demo: forty homes, the typical evening unless
  // another of the three was opened, and nothing planned yet.
  const start = useCallback(() => {
    const known = meta?.scenario === "n40" && meta.evenings.some((x) => x.seed === meta.seed);
    if (!meta || (!event && known)) go(1); else void reset("n40", known ? meta.seed : meta.demo_seed).then((ok) => { if (ok) go(1); });
  }, [meta, event, reset, go]);
  const v = useMemo<G>(() => ({ on: n > 0, n, go, start, stop: () => setN(0) }), [n, go, start]);
  return <Ctx.Provider value={v}>{children}</Ctx.Provider>;
}
export function useGuide(): G {
  const g = useContext(Ctx);
  if (!g) throw new Error("useGuide outside GuideProvider");
  return g;
}

export function Guide() {
  const { on, n, go, stop } = useGuide();
  const { event, act, busy, meta } = useVpp();
  const { path } = useLocation();
  const main = useRef<HTMLButtonElement>(null);
  const s = STEPS[n - 1];
  if (!on || !s) return null;
  const pending = s.todo && !s.todo.done(event) ? s.todo : null;
  const away = path !== s.to;
  const run = (t: Todo) => void act(t.kind, t.path, t.body).then((ok) => {
    if (ok && s.at) show(s.at);
    setTimeout(() => main.current?.focus({ preventScroll: true }), 60); // the button was off while the step ran, so the keyboard lost its place
  });
  return (
    <aside className="v-guide" aria-label="Guided demo">
      <div className="v-wrap">
        <div className="v-guide-t" aria-live="polite"><p className="v-guide-n">Simulation, step {n} of {STEPS.length}</p><h2>{s.title}</h2><p>{typeof s.text === "string" ? s.text : meta ? s.text(meta) : ""}</p></div>
        <div className="v-guide-b">
          <button type="button" className="v-btn ghost sm" disabled={n === 1 || busy !== null} onClick={() => go(n - 1)}>Back</button>
          {away ? <button type="button" ref={main} className="v-btn sm" onClick={() => go(n)}>Return to this step</button>
            : pending ? <button type="button" ref={main} className="v-btn sm" disabled={busy !== null} onClick={() => run(pending)}>{busy === pending.kind && <span className="spinner" aria-hidden="true" />}{pending.label}</button>
            : n < STEPS.length ? <button type="button" ref={main} className="v-btn sm" disabled={busy !== null} onClick={() => go(n + 1)}>Next: {STEPS[n]!.title.charAt(0).toLowerCase() + STEPS[n]!.title.slice(1)}</button>
            : <button type="button" ref={main} className="v-btn sm" onClick={stop}>Finish</button>}
          <button type="button" className="v-link" onClick={stop}>Close guide</button>
        </div>
      </div>
    </aside>
  );
}
