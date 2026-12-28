export const clock = (block: number) => `${String(Math.floor(block / 4) % 24).padStart(2, "0")}:${String((block % 4) * 15).padStart(2, "0")}`;
export const n = (v: number | null | undefined, d = 1) =>
  v === null || v === undefined || Number.isNaN(v) ? "n/a" : v.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
export const signed = (v: number, d = 1) => (v > 0 ? "+" : v < 0 ? "−" : "±") + n(Math.abs(v), d);
export const inr = (v: number) => (v < 0 ? "−" : "") + "₹" + Math.abs(Math.round(v)).toLocaleString("en-IN");
export const pct = (v: number, d = 0) => `${n(v * 100, d)}%`;
export const MECH: Record<string, string> = {
  EP1: "Behavioural request", EP2: "Smart plug", EP3: "Plug + battery monitor", EP4: "OEM inverter (hypothetical)",
};
export const SEG: Record<string, string> = { LOW: "Lower income", MIDDLE: "Middle income", HIGHER: "Higher income" };
