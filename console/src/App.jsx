import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { buildTour, dispatchHours, fmtDay, fmtDayYear } from "./lib/derive.js";
import DispatchTable from "./components/DispatchTable.jsx";
import FeederTwin from "./components/FeederTwin.jsx";
import HourPanel from "./components/HourPanel.jsx";
import Mimic from "./components/Mimic.jsx";
import PhonePreview from "./components/PhonePreview.jsx";
import Reliability from "./components/Reliability.jsx";
import RunSummary from "./components/RunSummary.jsx";
import Settlement from "./components/Settlement.jsx";
import Targeting from "./components/Targeting.jsx";
import Timeline from "./components/Timeline.jsx";
import Tour from "./components/Tour.jsx";

const REPLAY_MS = 450;
const REPLY_POLL_MS = 5000; // a reply from a live call reruns dispatch on the server; this picks up the new run

export default function App() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [selected, setSelected] = useState(null);
  const [touring, setTouring] = useState(false);
  const [spotlight, setSpotlight] = useState(null);
  const [runVersion, setRunVersion] = useState(0);
  const seenVersion = useRef(0);

  // Fetch the run again in place, keeping the hour and home in view.
  const reload = useCallback(
    () =>
      fetch("/api/timeline")
        .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`The API answered ${res.status}.`))))
        .then((body) => setData(body)),
    [],
  );

  useEffect(() => {
    const timer = setInterval(() => {
      fetch("/api/notify/replies")
        .then((res) => (res.ok ? res.json() : null))
        .then((body) => {
          if (!body || body.run_version === seenVersion.current) return;
          seenVersion.current = body.run_version;
          reload().then(() => setRunVersion(body.run_version));
        })
        .catch(() => {});
    }, REPLY_POLL_MS);
    return () => clearInterval(timer);
  }, [reload]);

  useEffect(() => {
    let live = true;
    fetch("/api/timeline")
      .then((res) => {
        if (!res.ok) throw new Error(`The API answered ${res.status}.`);
        return res.json();
      })
      .then((body) => {
        if (!live) return;
        setData(body);
        // Open on the first grid-stress dispatch: the hour that explains the product.
        const rounds = dispatchHours(body.hours);
        const first = rounds.find((h) => h.drivers.includes("grid_stress")) ?? rounds[0];
        if (first) setStep(first.step);
      })
      .catch((err) => {
        // Browsers word network failures differently, and a proxy can answer with a non-JSON page.
        const down = err instanceof TypeError || err instanceof SyntaxError;
        if (live) setError(down ? "The API is not responding." : err.message);
      });
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    if (!playing || !data) return undefined;
    const timer = setInterval(() => {
      setStep((s) => {
        if (s >= data.hours.length - 1) {
          setPlaying(false);
          return s;
        }
        return s + 1;
      });
    }, REPLAY_MS);
    return () => clearInterval(timer);
  }, [playing, data]);

  const stops = useMemo(() => (data ? buildTour(data) : []), [data]);

  if (error) {
    return (
      <main className="message">
        <h1>Can't load the run</h1>
        <p>{error} Start it with <code>python scripts/run_api.py</code>, then reload this page.</p>
      </main>
    );
  }
  if (!data) {
    return <main className="message"><h1>UrjaSetu</h1><p>Loading the run. The first one takes about 15 seconds.</p></main>;
  }

  const hour = data.hours[step];
  const place = data.sources.load.includes("Pune") ? "Pune" : "Synthetic neighbourhood";
  const manualStep = (value) => {
    setPlaying(false);
    setStep(value);
  };
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  return (
    <div className={`page ${touring ? "page-touring" : ""}`} data-spotlight={spotlight ?? ""}>
      <nav className="sitenav" aria-label="UrjaSetu">
        <a href="/">About UrjaSetu</a>
        <a href="/app">Scenario simulator</a>
        <a href="/console/" aria-current="page">Operator console</a>
      </nav>
      <header className="masthead">
        <div>
          <h1>UrjaSetu operator console</h1>
          <p>
            {place}, {fmtDay(data.hours[0].timestamp)} to {fmtDayYear(data.hours[data.hours.length - 1].timestamp)}. Home batteries covering their own load when the grid is short.
          </p>
        </div>
        {!touring && (
          <button
            type="button"
            className="button primary"
            onClick={() => {
              setPlaying(false);
              setTouring(true);
            }}
          >
            Start guided tour
          </button>
        )}
      </header>

      <main>
        <Timeline data={data} step={step} setStep={manualStep} playing={playing} onPlay={() => setPlaying(!playing)} />
        <div className="control">
          <Mimic data={data} hour={hour} selected={selected} onSelect={setSelected} />
          <HourPanel data={data} hour={hour} setStep={manualStep} />
        </div>
        <DispatchTable data={data} hour={hour} selected={selected} onSelect={setSelected} />
        <PhonePreview
          hour={hour}
          selected={selected}
          runVersion={runVersion}
          onReplied={(householdId) =>
            fetch("/api/notify/replies")
              .then((res) => res.json())
              .then((body) => {
                seenVersion.current = body.run_version;
                setSelected(householdId); // keep the home that answered in view, though it may no longer be called
                return reload().then(() => setRunVersion(body.run_version));
              })
          }
        />
        <Reliability study={data.reliability} />
        <FeederTwin twin={data.feeder_twin} hour={hour} />
        <Targeting targeting={data.targeting} />
        <Settlement data={data} />
        <RunSummary data={data} />
      </main>

      {touring && (
        <Tour
          stops={stops}
          onGo={(stop) => {
            setStep(stop.step);
            setSpotlight(stop.spotlight);
            document.getElementById(stop.spotlight)?.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "center" });
          }}
          onClose={() => {
            setTouring(false);
            setSpotlight(null);
          }}
        />
      )}
    </div>
  );
}
