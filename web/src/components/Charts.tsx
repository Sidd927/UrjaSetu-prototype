import { Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Bundle } from "../api";
import { n } from "../format";

/* eslint-disable @typescript-eslint/no-explicit-any */
// Recharts theming from the design tokens.
export const AXIS = { tick: { fontSize: 11, fill: "var(--text-3)", fontFamily: "var(--font-num)" }, stroke: "var(--rule-2)", tickLine: false } as const;
export const TOOLTIP = {
  contentStyle: { background: "var(--panel)", border: "1px solid var(--rule-2)", borderRadius: 6, fontSize: 12, boxShadow: "var(--shadow-2)" },
  labelStyle: { fontWeight: 600, color: "var(--text)" },
  cursor: { fill: "rgba(19,32,38,0.05)" },
} as const;

export function SeasonPeaks({ bundle, dt, onPick }: { bundle: Bundle; dt: number; onPick?: (day: number) => void }) {
  const ts = bundle.timeseries;
  const rating = ts.rating_kw as number;
  const trip = bundle.config.grid.sustained_overload_ratio * 100;
  const days = bundle.summary.season_days;
  const data = Array.from({ length: days }, (_, d) => {
    const s = d * 96 + 64, e = d * 96 + 96;
    return {
      day: d,
      baseline: Math.max(...ts.baseline_prospective_kw[dt].slice(s, e)) / rating * 100,
      urjasetu: Math.max(...ts.urjasetu_prospective_kw[dt].slice(s, e)) / rating * 100,
    };
  });
  const over = data.filter((d) => d.baseline > 100).length;
  return (
    <div role="img" aria-label={`Evening peak loading of DT${dt} for each of ${days} days: the baseline exceeds rating on ${over} evenings.`}>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={data} margin={{ top: 8, right: 92, left: 0, bottom: 0 }} barGap={0}
          onClick={(s: any) => { const d = s?.activePayload?.[0]?.payload?.day ?? s?.activeLabel; if (onPick && d !== undefined) onPick(Number(d)); }}>
          <CartesianGrid stroke="var(--rule)" vertical={false} />
          <XAxis dataKey="day" {...AXIS} />
          <YAxis {...AXIS} unit="%" width={48} domain={[50, "auto"]} />
          <Tooltip {...TOOLTIP} formatter={(v: any, name: any) => [`${n(v, 0)}% of rating`, name]} labelFormatter={(d) => `Day ${d}`} />
          <ReferenceLine y={100} stroke="var(--red)" strokeDasharray="6 3" label={{ value: "rating", position: "right", fontSize: 11, fill: "var(--red)" }} />
          <ReferenceLine y={trip} stroke="var(--red)" strokeDasharray="2 3" label={{ value: "sustained trip", position: "right", fontSize: 11, fill: "var(--red)" }} />
          <Bar dataKey="baseline" name="Baseline evening peak" fill="var(--base)" isAnimationActive={false} cursor={onPick ? "pointer" : undefined} />
          <Bar dataKey="urjasetu" name="With UrjaSetu" fill="var(--blue)" isAnimationActive={false} cursor={onPick ? "pointer" : undefined} />
          <Legend wrapperStyle={{ fontSize: 12 }} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
