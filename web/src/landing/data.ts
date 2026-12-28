// Landing-page data: real engine runs and the seeded benchmark, via the local API.
// Requests are memoised per key so re-renders and StrictMode never start duplicate runs.
import { useEffect, useState } from "react";
import { api, describeProblem, type Bundle } from "../api";

/* eslint-disable @typescript-eslint/no-explicit-any */
export type Load<T> = { state: "loading" } | { state: "ready"; data: T } | { state: "error"; message: string };

const memo = new Map<string, Promise<unknown>>();
function once<T>(key: string, f: () => Promise<T>): Promise<T> {
  let p = memo.get(key) as Promise<T> | undefined;
  if (!p) {
    p = f();
    memo.set(key, p);
    p.catch(() => memo.delete(key)); // allow a retry after failure
  }
  return p;
}

function useLoad<T>(key: string | null, f: () => Promise<T>, nonce = 0): Load<T> {
  const [s, setS] = useState<Load<T>>({ state: "loading" });
  useEffect(() => {
    if (!key) return;
    let live = true;
    setS({ state: "loading" });
    once(key, f).then((data) => live && setS({ state: "ready", data }))
      .catch((e) => live && setS({ state: "error", message: describeProblem(e) }));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, nonce]);
  return s;
}

export interface BenchPreset {
  description: string; seeds: number[];
  stats: Record<string, { mean: number; p10: number; p50: number; p90: number; share_positive: number; ci95_mean?: [number, number] }>;
  verdicts: Record<string, number>;
}
export interface Benchmark { seeds_per_preset: number; note: string; presets: Record<string, BenchPreset> }

export const useBenchmark = (nonce = 0) => useLoad<Benchmark>("benchmark", () => api.benchmark() as Promise<Benchmark>, nonce);

/** Runs a preset through the real engine (cached server-side after the first run) and loads its bundle. */
export const usePresetRun = (preset: string, nonce = 0) =>
  useLoad<Bundle>(`run:${preset}`, async () => {
    const r = await api.run(preset);
    return api.bundle(r.run_id);
  }, nonce);

/** The evening with the largest paired difference: an avoided trip first, then the largest peak reduction. */
export function pickEvening(b: Bundle): { day: number; dt: number; reason: string } {
  const ts = b.timeseries, nDt: number = b.summary.transformers;
  const evDays: number[] = b.events.filter((e: any) => e.status === "EVENT" && e.selected > 0).map((e: any) => e.day);
  let best = { day: evDays[0] ?? 0, dt: 0, score: -Infinity, reason: "first evening of the season" };
  for (const d of evDays) {
    for (let k = 0; k < nDt; k++) {
      let outB = 0, outU = 0, pkB = 0, pkU = 0;
      for (let t = d * 96 + 64; t < d * 96 + 96; t++) {
        if (ts.baseline_cause[k][t] !== 0) outB++;
        if (ts.urjasetu_cause[k][t] !== 0) outU++;
        pkB = Math.max(pkB, ts.baseline_prospective_kw[k][t]);
        pkU = Math.max(pkU, ts.urjasetu_prospective_kw[k][t]);
      }
      const score = (outB - outU) * 100 + (pkB - pkU);
      if (score > best.score) {
        best = { day: d, dt: k, score, reason: outB > outU ? "the evening with the most outage time avoided" : "the evening with the largest peak reduction" };
      }
    }
  }
  return { day: best.day, dt: best.dt, reason: best.reason };
}

export function eventDays(b: Bundle): number[] {
  return b.events.filter((e: any) => e.status === "EVENT" && e.selected > 0).map((e: any) => e.day);
}

/* ---- real-data pipeline (top-level /api, served by the same server) ---- */
export interface PipelineOverview {
  sources: Record<string, string>;
  start: string; end: string; households: number; rounds: number; delivered_kwh: number; target_kwh: number; events: number;
  forecast_metrics: Record<string, number>;
  outage_metrics: Record<string, number | null>;
  safety_gate: { approved_calls: number; vetoes: number; reserve_breaches: number } | null;
}

async function getJson<T>(path: string): Promise<T> {
  let res: Response;
  try { res = await fetch(path); } catch { throw { title: "Cannot reach the local API", detail: "Start it with `make serve`.", code: "network", status: 0 }; }
  if (!res.ok) throw { title: `Request failed (${res.status})`, detail: res.statusText, code: "error", status: res.status };
  return res.json() as Promise<T>;
}

/** The pipeline's current run plus whether the year-long reliability study has been produced on this machine. */
export const usePipeline = (nonce = 0) =>
  useLoad<{ overview: PipelineOverview; reliability: unknown | null; twin: unknown | null }>("pipeline", async () => {
    const [overview, rel, twin] = await Promise.all([
      getJson<PipelineOverview>("/api/overview"),
      getJson<{ reliability: unknown | null }>("/api/reliability"),
      getJson<{ feeder_twin: unknown | null }>("/api/feeder-twin"),
    ]);
    return { overview, reliability: rel.reliability, twin: twin.feeder_twin };
  }, nonce);

/** "REAL", "SYNTHETIC", "SIMULATED" or "NONE" from a pipeline source label. */
export function sourceKind(label: string): "real" | "synthetic" | "simulated" | "none" {
  if (label.startsWith("REAL")) return "real";
  if (label.startsWith("SYNTHETIC")) return "synthetic";
  if (label.startsWith("SIMULATED")) return "simulated";
  return "none";
}
