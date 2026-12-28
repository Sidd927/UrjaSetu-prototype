import { useLayoutEffect, useRef, useState } from "react";
import { fmtDay, fmtHour, fmtWhen, sourceTag } from "../lib/derive.js";
import Tag from "./Tag.jsx";

const LEFT = 46;
const RIGHT = 72;
const LOAD_H = 230;
const STRIP_H = 64;
const GAP = 30;

const linePath = (points) => {
  let d = "";
  let pen = false;
  for (const [x, y] of points) {
    if (y == null) {
      pen = false;
      continue;
    }
    d += `${pen ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`;
    pen = true;
  }
  return d;
};

function niceMax(value) {
  const step = value > 40 ? 10 : value > 16 ? 5 : 2;
  return Math.ceil(value / step) * step;
}

export default function Timeline({ data, step, setStep, playing, onPlay }) {
  const { hours, threshold_kw: threshold, forecast_metrics: fm, sources } = data;
  const box = useRef(null);
  const [width, setWidth] = useState(900);
  const [hover, setHover] = useState(null);

  useLayoutEffect(() => {
    const measure = () => setWidth(box.current.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const hasPrices = hours.some((h) => h.price_rs_kwh != null);
  const plotW = Math.max(width - LEFT - RIGHT, 120);
  const slot = plotW / hours.length;
  const x = (i) => LEFT + (i + 0.5) * slot;
  const narrow = width < 620;

  const loadMax = niceMax(Math.max(threshold, ...hours.flatMap((h) => [h.p90_kw, h.actual_kw ?? 0])) * 1.05);
  const yLoad = (v) => (v == null ? null : LOAD_H - (v / loadMax) * (LOAD_H - 12));

  const priceTop = LOAD_H + GAP;
  const priceMax = hasPrices ? Math.max(...hours.map((h) => h.price_rs_kwh ?? 0)) : 1;
  const dispatchTop = hasPrices ? priceTop + STRIP_H + GAP : priceTop;
  const dispatchMax = Math.max(0.5, ...hours.map((h) => h.target_kwh));
  const height = dispatchTop + STRIP_H + 26;

  const stepAt = (event) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const scale = rect.width / width;
    const i = Math.floor(((event.clientX - rect.left) / scale - LEFT) / slot);
    return Math.min(hours.length - 1, Math.max(0, i));
  };

  const band = `${hours.map((h, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${yLoad(h.p90_kw).toFixed(1)}`).join("")}${[...hours]
    .reverse()
    .map((h, i) => `L${x(hours.length - 1 - i).toFixed(1)} ${yLoad(h.p10_kw).toFixed(1)}`)
    .join("")}Z`;
  const last = hours[hours.length - 1];
  const shown = hours[hover ?? step];
  // Keep the two end labels apart when the lines finish close together.
  const labelY = { forecast: yLoad(last.p50_kw) + 4, actual: yLoad(last.actual_kw) + 4 };
  if (Math.abs(labelY.forecast - labelY.actual) < 14) {
    const lower = labelY.actual >= labelY.forecast ? "actual" : "forecast";
    labelY[lower] = labelY[lower === "actual" ? "forecast" : "actual"] + 14;
  }

  const ticks = [0, loadMax / 2, loadMax];
  const days = hours.filter((h) => new Date(h.timestamp).getHours() === 0);

  return (
    <section id="timeline" className="panel" aria-labelledby="timeline-title">
      <header className="panel-head">
        <div>
          <h2 id="timeline-title">Load, grid stress and dispatch</h2>
          <p className="note">
            Day-ahead forecast against what these homes used. It misses by {fm.mae_model_kw.toFixed(2)} kW on average, against{" "}
            {fm.mae_baseline_kw.toFixed(2)} kW for assuming last week repeats.
          </p>
        </div>
        <button type="button" className="button primary" onClick={onPlay}>
          {playing ? "Pause replay" : "Replay these 3 days"}
        </button>
      </header>

      <ul className="legend">
        <li><i className="key key-line key-forecast" />Forecast (P50)</li>
        <li><i className="key key-band" />P10 to P90 range</li>
        <li><i className="key key-line key-actual" />Actual load</li>
        <li><i className="key key-limit" />Feeder threshold</li>
        {hasPrices && <li><i className="key key-stress" />Grid-stress hour</li>}
      </ul>

      <div className="chart" ref={box}>
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label="Hourly load forecast, day-ahead price and dispatched energy over three days. The dispatch table lists the selected hour in full."
          onPointerDown={(e) => setStep(stepAt(e))}
          onPointerMove={(e) => {
            const i = stepAt(e);
            setHover(i);
            if (e.buttons === 1) setStep(i);
          }}
          onPointerLeave={() => setHover(null)}
        >
          {hours.map((h, i) => h.stress && (
            <rect key={h.step} className="stress-shade" x={LEFT + i * slot} y={0} width={slot} height={dispatchTop + STRIP_H} />
          ))}
          {days.map((h) => (
            <g key={h.step}>
              <line className="day-rule" x1={LEFT + h.step * slot} x2={LEFT + h.step * slot} y1={0} y2={dispatchTop + STRIP_H + 6} />
              <text className="axis" x={LEFT + h.step * slot + 4} y={height - 4}>{fmtDay(h.timestamp)}</text>
            </g>
          ))}

          {ticks.map((t) => (
            <g key={t}>
              <line className="grid" x1={LEFT} x2={LEFT + plotW} y1={yLoad(t)} y2={yLoad(t)} />
              <text className="axis" x={LEFT - 6} y={yLoad(t) + 4} textAnchor="end">{t}</text>
            </g>
          ))}
          <text className="axis" x={0} y={10}>kW</text>
          <path className="band" d={band} />
          <line className="limit" x1={LEFT} x2={LEFT + plotW} y1={yLoad(threshold)} y2={yLoad(threshold)} />
          <path className="line-forecast" d={linePath(hours.map((h, i) => [x(i), yLoad(h.p50_kw)]))} />
          <path className="line-actual" d={linePath(hours.map((h, i) => [x(i), yLoad(h.actual_kw)]))} />
          {!narrow && (
            <>
              <text className="direct" x={LEFT + plotW + 6} y={yLoad(threshold) + 4}>Threshold</text>
              <text className="direct" x={LEFT + plotW + 6} y={labelY.forecast}>Forecast</text>
              {last.actual_kw != null && <text className="direct" x={LEFT + plotW + 6} y={labelY.actual}>Actual</text>}
            </>
          )}

          {hasPrices && (
            <g>
              <text className="strip-title" x={LEFT} y={priceTop - 8}>Day-ahead price, Rs/kWh (all-India)</text>
              <line className="baseline" x1={LEFT} x2={LEFT + plotW} y1={priceTop + STRIP_H} y2={priceTop + STRIP_H} />
              {hours.map((h, i) => {
                if (h.price_rs_kwh == null) return null;
                const barH = Math.max(1, (h.price_rs_kwh / priceMax) * STRIP_H);
                return <rect key={h.step} className={h.stress ? "bar-stress" : "bar-quiet"} x={x(i) - Math.max(slot - 2, 1) / 2} y={priceTop + STRIP_H - barH} width={Math.max(slot - 2, 1)} height={barH} rx={1} />;
              })}
              <text className="axis" x={LEFT - 6} y={priceTop + 10} textAnchor="end">{priceMax.toFixed(1)}</text>
            </g>
          )}

          <text className="strip-title" x={LEFT} y={dispatchTop - 8}>Energy planned, kWh</text>
          <line className="baseline" x1={LEFT} x2={LEFT + plotW} y1={dispatchTop + STRIP_H} y2={dispatchTop + STRIP_H} />
          {hours.map((h, i) => {
            if (h.target_kwh === 0) return null;
            const barH = Math.max(1, (h.delivered_kwh / dispatchMax) * STRIP_H);
            return <rect key={h.step} className={h.drivers.includes("grid_stress") ? "bar-stress" : "bar-feeder"} x={x(i) - Math.max(slot - 2, 1) / 2} y={dispatchTop + STRIP_H - barH} width={Math.max(slot - 2, 1)} height={barH} rx={1} />;
          })}
          <text className="axis" x={LEFT - 6} y={dispatchTop + 10} textAnchor="end">{dispatchMax.toFixed(1)}</text>

          <line className="playhead" x1={x(step)} x2={x(step)} y1={0} y2={dispatchTop + STRIP_H} />
          {hover != null && hover !== step && <line className="crosshair" x1={x(hover)} x2={x(hover)} y1={0} y2={dispatchTop + STRIP_H} />}
          <rect x={LEFT} y={0} width={plotW} height={dispatchTop + STRIP_H} fill="transparent" />
        </svg>
        {hover != null && (
          <div className="tooltip" style={{ left: Math.min(x(hover) + 12, Math.max(width - 210, 0)), top: 8 }}>
            <strong>{fmtWhen(shown.timestamp)}</strong>
            <span>Forecast {shown.p50_kw.toFixed(1)} kW</span>
            {shown.actual_kw != null && <span>Actual {shown.actual_kw.toFixed(1)} kW</span>}
            {shown.price_rs_kwh != null && <span>Price Rs {shown.price_rs_kwh.toFixed(2)}{shown.stress ? ", grid stress" : ""}</span>}
            <span>{shown.delivered_kwh > 0 ? `Planned ${shown.delivered_kwh.toFixed(2)} kWh` : "No dispatch"}</span>
          </div>
        )}
      </div>

      <label className="scrub">
        <span>Hour shown: {fmtWhen(hours[step].timestamp)}</span>
        <input
          type="range"
          min={0}
          max={hours.length - 1}
          value={step}
          onChange={(e) => setStep(Number(e.target.value))}
          aria-valuetext={`${fmtDay(hours[step].timestamp)}, ${fmtHour(hours[step].timestamp)}`}
        />
      </label>

      <div className="tags">
        <span>Load <Tag kind={sourceTag(sources.load)} /></span>
        <span>Prices <Tag kind={hasPrices ? "proxy" : "missing"} /></span>
        <span>Dispatch <Tag kind="simulated" /></span>
      </div>
    </section>
  );
}
