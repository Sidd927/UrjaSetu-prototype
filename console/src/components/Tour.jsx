import { useEffect, useState } from "react";

const STOP_MS = 12000;

export default function Tour({ stops, onGo, onClose }) {
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const stop = stops[index];

  useEffect(() => {
    onGo(stop);
  }, [index]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (paused || index === stops.length - 1) return undefined;
    const timer = setTimeout(() => setIndex((i) => i + 1), STOP_MS);
    return () => clearTimeout(timer);
  }, [index, paused, stops.length]);

  return (
    <aside className="tour" aria-label="Guided tour" aria-live="polite">
      <div className="tour-text">
        <span className="tour-count">{index + 1} of {stops.length}</span>
        <h2>{stop.title}</h2>
        <p>{stop.body}</p>
      </div>
      <div className="tour-actions">
        <button type="button" className="button" disabled={index === 0} onClick={() => setIndex(index - 1)}>Back</button>
        <button type="button" className="button" disabled={index === stops.length - 1} onClick={() => setIndex(index + 1)}>Next</button>
        <button type="button" className="button" disabled={index === stops.length - 1} onClick={() => setPaused(!paused)}>{paused ? "Resume" : "Pause"}</button>
        <button type="button" className="button" onClick={onClose}>End tour</button>
      </div>
    </aside>
  );
}
