import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { api, describeProblem, type Bundle, type Preset, type Problem, type Summary } from "./api";
import { n, signed } from "./format";
import { navigate, useLocation } from "./router";
import "./styles/app.css";
import { Brand } from "./ui/Brand";
import { Dispatch } from "./views/Dispatch";
import { Feeder, Forecast } from "./views/FeederForecast";
import { Economics, Fairness, Reliability } from "./views/Ledgers";
import { Overview } from "./views/Overview";
import { Assumptions, Exports, Faults, Lab } from "./views/Tools";

/* eslint-disable @typescript-eslint/no-explicit-any */
type ViewId = "overview" | "feeder" | "forecast" | "dispatch" | "reliability" | "economics" | "fairness" | "lab" | "faults" | "exports" | "assumptions";
const VIEWS: { id: ViewId; label: string; short: string; group: string; icon: string }[] = [
  { id: "overview", label: "Overview", short: "Overview", group: "Result", icon: "M3 13h4v4H3zM9 8h4v9H9zM15 3h4v14h-4z" },
  { id: "feeder", label: "Feeder and transformers", short: "Feeder", group: "Result", icon: "M2 4h18M6 4v4M16 4v4M4 8h4v3H4zM14 8h4v3h-4zM6 11v6M16 11v6" },
  { id: "forecast", label: "Forecast", short: "Forecast", group: "Result", icon: "M2 16c3-1 4-9 7-9s3 5 6 5 3-6 5-8" },
  { id: "dispatch", label: "Dispatch decisions", short: "Dispatch", group: "Result", icon: "M3 5h7M3 10h11M3 15h5M15 13l2 2 4-4" },
  { id: "reliability", label: "Reliability ledger", short: "Reliability", group: "Result", icon: "M3 4h16v14H3zM3 9h16M9 9v9" },
  { id: "economics", label: "Economics", short: "Economics", group: "Result", icon: "M11 2v18M15 6H9a2.5 2.5 0 0 0 0 5h4a2.5 2.5 0 0 1 0 5H7" },
  { id: "fairness", label: "Fairness", short: "Fairness", group: "Result", icon: "M11 3v16M4 7h14M4 7l-2 6h4zM18 7l-2 6h4z" },
  { id: "lab", label: "Scenario lab", short: "Lab", group: "Explore", icon: "M8 3h6M9 3v6l-5 9h14l-5-9V3" },
  { id: "faults", label: "Faults and failures", short: "Faults", group: "Explore", icon: "M12 2 4 12h6l-1 8 8-10h-6z" },
  { id: "exports", label: "Export and reproduce", short: "Export", group: "Explore", icon: "M11 3v11M6 9l5 5 5-5M4 18h14" },
  { id: "assumptions", label: "Assumptions and limits", short: "Limits", group: "Explore", icon: "M11 3a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM11 10v5M11 7v.5" },
];
const PRESET_GROUPS: [string, (name: string) => boolean][] = [
  ["Feeder conditions", (p) => ["normal", "weak_transformers", "frequent_shortfall", "optimistic", "pessimistic", "low_participation", "oem_solar_recharge", "no_eligible"].includes(p)],
  ["Faults and stress tests", (p) => p.startsWith("stress_") || p === "estop_demo"],
  ["Policy comparisons", (p) => ["asset_protection_policy", "capacity_greedy", "strict_safety"].includes(p)],
];

export type RunState =
  | { state: "idle" }
  | { state: "running"; label: string; started: number }
  | { state: "done"; seconds: number | null; cached: boolean }
  | { state: "error"; message: string; label: string };

/** Cross-view focus: lets one view open another at a specific evening or home. */
export type Focus = { day?: number; hh?: string; dt?: number };

export const verdictOf = (s: Summary) => {
  const h = s.headline;
  return h.verdict === "NET BENEFIT" ? { tone: "benefit", word: "Net benefit" } : h.verdict === "NET HARM" ? { tone: "harm", word: "Net harm" } : { tone: "neutral", word: "No material change" };
};

function Icon({ d }: { d: string }) {
  return <svg width="18" height="18" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>;
}

function Elapsed({ since }: { since: number }) {
  // The clock is read in the interval callback, not during render, so rendering stays pure.
  const [now, setNow] = useState(since);
  useEffect(() => { const id = window.setInterval(() => setNow(Date.now()), 250); return () => window.clearInterval(id); }, []);
  return <span className="num">{(Math.max(0, now - since) / 1000).toFixed(1)} s</span>;
}

export function RunStatus({ run, onCancel }: { run: RunState; onCancel: () => void }) {
  if (run.state === "running") return (
    <div className="runstatus running" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>Simulating <b>{run.label}</b>: season, baseline and UrjaSetu · <Elapsed since={run.started} /></span>
      <button type="button" className="btn quiet sm" onClick={onCancel}>Cancel</button>
    </div>
  );
  // role=status, not alert: the main view carries the alert with the details, so it is announced once.
  if (run.state === "error") return <div className="runstatus error" role="status"><span className="dot" aria-hidden="true" />Run failed: {run.label}</div>;
  if (run.state === "done") return (
    <div className="runstatus done" role="status"><span className="dot" aria-hidden="true" />
      {run.cached ? "Loaded from cache" : `Completed in ${run.seconds !== null ? n(run.seconds, 1) : "?"} s`}
    </div>
  );
  return null;
}

export function App() {
  const { path, search } = useLocation();
  const view = ((path.split("/")[2] || "overview") as ViewId);
  const known = VIEWS.some((v) => v.id === view);
  const [presets, setPresets] = useState<Preset[]>([]);
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [previous, setPrevious] = useState<Summary | null>(null);
  const [run, setRun] = useState<RunState>({ state: "idle" });
  const [error, setError] = useState<string | null>(null);
  const [audit, setAudit] = useState<any[] | null>(null);
  const [focus, setFocus] = useState<Focus>({});
  const abort = useRef<AbortController | null>(null);
  const runId = bundle?.meta.run_id;

  const go = useCallback((v: string, f: Focus = {}) => {
    setFocus(f);
    navigate(`/app/${v}${runId ? `?run=${runId}` : ""}`);
  }, [runId]);

  const adopt = useCallback((b: Bundle) => {
    setBundle((old) => { if (old && old.meta.run_id !== b.meta.run_id) setPrevious(old.summary); return b; });
    setAudit(null);
    api.audit(b.meta.run_id).then((a) => setAudit(a.entries)).catch(() => setAudit([]));
    const v = window.location.pathname.split("/")[2] || "overview";
    navigate(`/app/${v}?run=${b.meta.run_id}`, { replace: true, scroll: false });
  }, []);

  const runScenario = useCallback(async (preset: string, overrides: Record<string, unknown> = {}, seed?: number, label?: string) => {
    abort.current?.abort();
    const ctl = new AbortController();
    abort.current = ctl;
    const name = label ?? preset.replaceAll("_", " ");
    setRun({ state: "running", label: name, started: Date.now() }); setError(null);
    try {
      const r = await api.run(preset, overrides, seed, ctl.signal);
      const b = await api.bundle(r.run_id, ctl.signal);
      if (ctl.signal.aborted) return;
      adopt(b);
      setRun({ state: "done", seconds: r.cached ? null : (r.meta?.compute_seconds ?? null), cached: r.cached });
    } catch (e) {
      if ((e as Problem)?.code === "aborted") { setRun({ state: "idle" }); return; }
      setError(describeProblem(e));
      setRun({ state: "error", message: describeProblem(e), label: name });
    }
  }, [adopt]);

  const cancel = useCallback(() => { abort.current?.abort(); setRun({ state: "idle" }); }, []);

  // Boot: open the run named in the URL (e.g. from the landing preview), otherwise run the default preset.
  useEffect(() => {
    api.presets().then(setPresets).catch((e) => setError(describeProblem(e)));
    const wanted = new URLSearchParams(window.location.search).get("run");
    if (wanted) {
      setRun({ state: "running", label: "saved run", started: Date.now() });
      api.bundle(wanted).then((b) => { adopt(b); setRun({ state: "done", seconds: null, cached: true }); })
        .catch(() => runScenario("normal"));
    } else {
      runScenario("normal");
    }
    return () => abort.current?.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { document.title = `${VIEWS.find((v) => v.id === view)?.label ?? "Simulator"} · UrjaSetu simulator`; }, [view]);
  useEffect(() => { if (!known) navigate(`/app/overview${search.get("run") ? `?run=${search.get("run")}` : ""}`, { replace: true }); }, [known, search]);
  // Keep the active tab visible in the mobile tab strip.
  useEffect(() => { document.querySelector(".rail a[aria-current='page']")?.scrollIntoView({ block: "nearest", inline: "center" }); }, [view]);

  const busy = run.state === "running";
  const groups = [...new Set(VIEWS.map((v) => v.group))];
  const v = bundle ? verdictOf(bundle.summary) : null;
  const scenarioDesc = bundle ? presets.find((p) => p.name === bundle.meta.scenario)?.description ?? bundle.meta.description : "";
  let body: ReactNode = null;
  if (bundle) {
    const common = { bundle, onGo: go, focus };
    body = {
      overview: <Overview {...common} />,
      feeder: <Feeder {...common} />,
      forecast: <Forecast bundle={bundle} />,
      dispatch: <Dispatch {...common} />,
      reliability: <Reliability bundle={bundle} />,
      economics: <Economics bundle={bundle} />,
      fairness: <Fairness bundle={bundle} />,
      lab: <Lab bundle={bundle} presets={presets} run={run} previous={previous} onRun={runScenario} onGo={go} onCancel={cancel} />,
      faults: <Faults bundle={bundle} run={run} onRun={(p: string) => runScenario(p)} audit={audit} />,
      exports: <Exports bundle={bundle} />,
      assumptions: <Assumptions bundle={bundle} />,
    }[known ? view : "overview"];
  }

  return (
    <div className="app">
      <a href="#app-main" className="skip">Skip to content</a>
      <header className="topbar ink">
        <Brand to="/" sub="Simulator" />
        <div className="topbar-scenario">
          <label className="field">
            <span>Scenario</span>
            <select value={bundle?.meta.scenario ?? "normal"} disabled={busy} onChange={(e) => runScenario(e.target.value)} aria-describedby="scenario-desc">
              {PRESET_GROUPS.map(([g, f]) => (
                <optgroup key={g} label={g}>
                  {presets.filter((p) => f(p.name)).map((p) => <option key={p.name} value={p.name}>{p.name.replaceAll("_", " ")}</option>)}
                </optgroup>
              ))}
              {presets.filter((p) => !PRESET_GROUPS.some(([, f]) => f(p.name))).map((p) => <option key={p.name} value={p.name}>{p.name.replaceAll("_", " ")}</option>)}
              {bundle && !presets.some((p) => p.name === bundle.meta.scenario) && <option value={bundle.meta.scenario}>{bundle.meta.scenario} (custom)</option>}
            </select>
          </label>
          {bundle && v && (
            <div className="topbar-verdict">
              <span className={`chip ${v.tone}`}>{v.word}</span>
              <span className="num">{signed(bundle.summary.headline.avoided, 1)} h</span>
              <span className="xsmall">seed {bundle.meta.seed}</span>
            </div>
          )}
        </div>
        <RunStatus run={run} onCancel={cancel} />
        <span className="tag sim topbar-sim" title="No real homes, inverters, utility data or messages are involved. Commands are simulated; prices and costs are assumptions.">Simulation · synthetic data</span>
      </header>
      <nav className="rail ink" aria-label="Simulator views">
        {groups.map((g) => (
          <div key={g} className="rail-group">
            <div className="rail-h">{g}</div>
            {VIEWS.filter((x) => x.group === g).map((x) => (
              <a key={x.id} href={`/app/${x.id}${runId ? `?run=${runId}` : ""}`} aria-current={view === x.id ? "page" : undefined}
                 onClick={(e) => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); go(x.id); }}>
                <Icon d={x.icon} /><span className="rail-label">{x.label}</span><span className="rail-short">{x.short}</span>
              </a>
            ))}
          </div>
        ))}
        <div className="rail-group">
          <div className="rail-h">Real data</div>
          <a href="/console/"><Icon d="M3 4h16v11H3zM8 19h6M11 15v4" /><span className="rail-label">Operator console</span><span className="rail-short">Console</span></a>
        </div>
        <a href="/" className="rail-back" onClick={(e) => { e.preventDefault(); navigate("/"); }}>← About UrjaSetu</a>
      </nav>
      <main className="content" id="app-main">
        {bundle && <p className="scenario-line xsmall" id="scenario-desc"><b>{bundle.meta.scenario.replaceAll("_", " ")}</b> · {scenarioDesc}</p>}
        {error && (
          <div className="alert" role="alert">
            <strong>{bundle ? "The last run did not complete. The results below are from the previous run." : "Could not load a run."}</strong>
            <span>{error}</span>
            {!bundle && <button type="button" className="btn ghost sm" onClick={() => runScenario("normal")}>Retry the default scenario</button>}
          </div>
        )}
        {!bundle && !error && (
          <div className="boot-panel" role="status"><span className="spinner" aria-hidden="true" /> Simulating the default scenario: 30 days, baseline and UrjaSetu side by side.</div>
        )}
        {body && <div className={`view ${busy ? "is-stale" : ""}`} key={known ? view : "overview"}>{body}</div>}
      </main>
    </div>
  );
}
