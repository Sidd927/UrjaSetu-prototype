import type { Open } from "./api";

export const UNKNOWN = "unknown";
type N = number | null | undefined;
const ok = (v: N): v is number => v !== null && v !== undefined && Number.isFinite(v);
/** A missing value is written as "unknown". It never becomes zero. */
export const num = (v: N, d = 1) => (ok(v) ? v.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/^-(?=[0.,]*$)/, "").replace("-", "−") : UNKNOWN);
export const kw = (v: N, d = 1) => (ok(v) ? `${num(v, d)} kW` : UNKNOWN);
export const kwh = (v: N, d = 1) => (ok(v) ? `${num(v, d)} kWh` : UNKNOWN);
/** What an operator has to do about what the homes do not cover. Empty when nothing worth naming is left. */
export function openText(s: Open): string {
  const p = s.power, o = s.over_rating, out: string[] = [];
  if (s.typed && s.kwh > 0.05) out.push(`About ${kwh(s.kwh)} of the target you set stays open, up to ${kw(s.peak_kw)} around ${s.peak_time}.`);
  if (p.kwh > 0.05) out.push(`${s.typed ? "By the forecast, arrange" : "Arrange"} about ${kwh(p.kwh)} from somewhere else, up to ${kw(p.peak_kw)} around ${p.peak_time}.`);
  if (o.kwh > 0.05) {
    const one = o.on.length === 1, it = one ? "it" : "them", where = o.of === 1 ? "the transformer's rating" : one ? `the rating of transformer ${o.on[0]}` : `the rating of ${int(o.on.length)} transformers`;
    out.push(`${out.length ? "Also, about" : "About"} ${kwh(o.kwh)} of load stays above ${where}. Power from elsewhere would pass through the same transformer${one ? "" : "s"}. What helps there is less load behind ${it}, or power made behind ${it}.`);
    if (o.of > 1 && s.chosen) out.push(`${s.chosen_on ? int(s.chosen_on) : "None"} of the ${plural(s.chosen, "chosen home")} ${s.chosen_on === 1 ? "is" : "are"} on ${it}.`);
  }
  if (s.no_use > 0) out.push(`${int(s.no_use)} of the ${plural(s.chosen, "chosen home")} ${s.no_use === 1 ? "is" : "are"} on transformers that need no relief, and the forecast shows no power missing. By the forecast they are not needed.`);
  if (s.typed ? s.kwh > 0.05 && (p.kwh > 0.05 || o.kwh > 0.05) : s.overlap && p.kwh > 0.05 && o.kwh > 0.05) out.push(s.typed ? "Your target and the forecast are separate counts, so do not add them." : "The two overlap, so do not add them.");
  return out.join(" ");
}
/** What a request is made of. It also covers load above a transformer's rating, so not all of it is missing power. */
export function needText(n: { drivers: string[]; gap_kwh: number; requested_kwh: number }): string {
  const e = (v: number) => kwh(v, v < 1 ? 2 : 1), over = n.drivers.includes("transformer load");
  if (!n.drivers.includes("supply gap")) return `load above a transformer's rating by ${e(n.requested_kwh)}, but no power missing`;
  return over ? `${e(n.gap_kwh)} of power missing, and load above a transformer's rating, so a request for ${e(n.requested_kwh)}` : `${e(n.gap_kwh)} of power missing`;
}
export const pct = (v: N, d = 0) => (ok(v) ? `${num(v * 100, d)}%` : UNKNOWN);
/** Two shares side by side. They get a decimal or two only when they differ and whole percents would hide it. */
export const apart = (a: number, b: number): [string, string] => {
  const d = [0, 1, 2].find((k) => pct(a, k) !== pct(b, k)) ?? 0;
  return [pct(a, d), pct(b, d)];
};
export const inr = (v: N, d = 0) => (ok(v) ? `${v < 0 ? "−" : ""}₹${num(Math.abs(v), d)}` : "awaiting input");
const paise = (v: number) => Math.sign(v) * Math.round(Math.abs(v) * 100);
/** Rupees and paise, for lines that a reader may add up. */
export const inrPaise = (v: N) => inr(ok(v) ? paise(v) / 100 : null, 2);
/** Adds lines as a bill does: each is rounded to the paisa first, so a column on screen always adds up. One missing line leaves the total missing. */
export const billTotal = (lines: N[]) => (lines.every(ok) ? lines.reduce<number>((s, v) => s + paise(v as number), 0) / 100 : null);
export const int = (v: N) => num(v, 0);
export const clock = (block: number) => `${String(Math.floor(block / 4) % 24).padStart(2, "0")}:${String((block % 4) * 15).padStart(2, "0")}`;
export const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
export const shortDay = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
export const plural = (n: number, one: string, many = `${one}s`) => `${int(n)} ${n === 1 ? one : many}`;
/** "T01-H007" reads as "Home 7" in a one-transformer neighbourhood and as "T1, home 7" otherwise. */
export const homeName = (id: string, single: boolean) => {
  const m = /^T(\d+)-H(\d+)$/.exec(id);
  if (!m) return id;
  return single ? `Home ${Number(m[2])}` : `T${Number(m[1])}, home ${Number(m[2])}`;
};
export const ROUTE: Record<string, string> = {
  HOUSEHOLD_ACTION: "Household switches by hand", CERTIFIED_PLUG: "Certified smart plug", MAKER_MODE: "Maker's own mode",
};
export const SENSING: Record<string, string> = {
  NONE: "Nothing measured", PLUG_METER: "Plug meter only", BATTERY_MONITOR: "Battery monitor", MAKER_DATA: "Maker's data",
};
export const STATUS: Record<string, string> = {
  completed: "Took part", declined: "Declined", no_answer: "No answer", refused_at_start: "Stopped by the safety check at the start",
  device_failed: "Device failed", ended_early: "Ended early", power_cut: "Power cut during the event", stopped: "Stopped by the operator",
  selected: "Chosen", standby: "Standby", refused: "Removed by the safety check", excluded: "Left out", held_back: "Held back by the grid check",
};
export const statusText = (s: string | null) => (s ? STATUS[s] ?? s.replace(/_/g, " ") : "");
/** What a home's evening came to, in the order the checks happen. */
export const STATE: Record<string, string> = {
  ELIGIBILITY_APPROVED: "Can take part", SAFETY_PRECHECK_PASSED: "Passed the safety check", GRID_CHECK_PASSED: "Passed the grid check", DISPATCH_REQUESTED: "Asked to start",
  RUNTIME_RECHECK: "Checked again", COMPLETED: "Finished", PROTECTIVE_STOP: "Stopped to protect the battery", INSUFFICIENT_TELEMETRY: "Stopped, no usable reading", FAILED: "Device failed",
  ENDED_BY_HOUSEHOLD: "Ended by the family", EMERGENCY_STOP: "Emergency stop", POWER_CUT: "Power cut", DECLINED: "Said no", NO_ANSWER: "No answer",
};
/** Homes that were approved at planning and then did not start, or not for long, because a check said no. */
export const isStop = (state: string | undefined) => state === "PROTECTIVE_STOP" || state === "INSUFFICIENT_TELEMETRY";
export const LANGUAGE: Record<string, string> = { hi: "Hindi", mr: "Marathi", en: "English" };
