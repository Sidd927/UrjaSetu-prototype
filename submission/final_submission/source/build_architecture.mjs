// Draws UrjaSetu_Solution_Architecture as SVG (editable), PDF and PNG. Usage: node build_architecture.mjs
import { createRequire } from "node:module";
import { readFileSync, writeFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
const here = dirname(fileURLToPath(import.meta.url)), web = join(here, "../../../web");
const { chromium } = createRequire(join(web, "package.json"))("@playwright/test");
const W = 1600, H = 1131, INK = "#16211c", SOFT = "#4b5a53", LEAF = "#1d6b54", AMBER = "#c77700", SAGE = "#e9f0ea", LINE = "#a9b7b0", VIOLET = "#5b4b9a", RED = "#b3352b";
const o = []; const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
const t = (x, y, s, { size = 16, w = 400, fill = INK, a = "start" } = {}) => o.push(`<text x="${x}" y="${y}" font-size="${size}" font-weight="${w}" fill="${fill}" text-anchor="${a}">${esc(s)}</text>`);
const rect = (x, y, w, h, fill, stroke, extra = "") => o.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="${stroke}" ${extra}/>`);
const path = (d, c, { w = 2.5, dash = "", start = false, end = true } = {}) => o.push(`<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" ${dash ? `stroke-dasharray="${dash}"` : ""} ${end ? `marker-end="url(#m${c.slice(1)})"` : ""} ${start ? `marker-start="url(#m${c.slice(1)})"` : ""}/>`);
const K = { built: ["Built", LEAF, "#fff"], sim: ["Simulated", "#f3d49a", INK], assumed: ["Assumed", "#f3d49a", INK], prop: ["Proposed", "#fff", SOFT] };
const tag = (x, y, k) => { const [s, f, c] = K[k], w = s.length * 7.4 + 14; rect(x - w, y, w, 20, f, k === "prop" ? SOFT : f, `rx="3" ${k === "prop" ? 'stroke-dasharray="4 3"' : ""}`); t(x - w / 2, y + 14.5, s, { size: 13.5, w: 600, fill: c, a: "middle" }); };
// A box with a name, up to three lines and its state.
const box = (x, y, w, h, name, lines, k) => {
  rect(x, y, w, h, "#fff", k === "prop" ? SOFT : k === "built" ? LEAF : AMBER, `stroke-width="1.6" ${k === "prop" ? 'stroke-dasharray="7 5"' : ""}`);
  t(x + 10, y + 23, name, { size: 17, w: 650 }); tag(x + w - 8, y + h - 27, k);
  lines.forEach((l, i) => t(x + 10, y + 43 + i * 18, l, { size: 14.5, fill: SOFT }));
};
rect(0, 0, W, H, "#fff", "none");
t(40, 52, "UrjaSetu v1.1: solution architecture", { size: 34, w: 700 });
t(40, 80, "A software prototype that runs on one laptop, offline. Every home, battery, message and payment is simulated. No utility or device is connected.", { size: 17, fill: SOFT });

// operator
box(557, 104, 736, 78, "Operator console, in the browser", ["Sees the forecast, every home and its reason. Approves the plan, can stop it, reads the account."], "built");
// engine
const X = [305, 557, 809, 1061, 1313], BW = 230, R = [292, 392, 492, 592], BH = 84;
rect(290, 212, 1268, 480, SAGE, "none");
t(40, 240, "Inputs", { size: 19, w: 700, fill: LEAF });
["SENSE", "FORECAST", "DECIDE", "ACT", "SETTLE"].forEach((s, i) => { rect(X[i], 224, BW, 34, LEAF, "none"); t(X[i] + BW / 2, 247, s, { size: 18, w: 700, fill: "#fff", a: "middle" }); });
["What can each battery spare?", "When will supply run short?", "Which homes, and is it safe?", "Will the family help?", "What was given, at what cost?"].forEach((s, i) => t(X[i] + BW / 2, 278, s, { size: 14.5, fill: SOFT, a: "middle" }));
const IN = [["Home and battery data", ["charge, load, age of reading"], "sim"], ["Power available", ["firm supply, wind, solar"], "assumed"], ["Demand and weather", ["past days and forecast"], "sim"], ["Transformer", ["rating, phase of each home"], "assumed"]];
IN.forEach(([n, l, k], i) => box(40, R[i], 220, BH, n, l, k));
box(X[0], R[0], BW, BH, "Household record", ["missing stays missing"], "built");
box(X[1], R[1], BW, BH, "Shortage window", ["when, how long, how much"], "built");
box(X[1], R[2], BW, BH, "Demand forecast", ["5 methods compete, by", "quarter hour"], "built");
box(X[2], R[0], BW, BH, "Eligibility and limits", ["keeps 50% charge and 2 hours", "of backup"], "built");
box(X[2], R[1], BW, BH, "Planner", ["turns, times, a reason for", "every home"], "built");
box(X[2], R[2], BW, BH, "Safety check", ["38 rules in separate code,", "can only say no"], "built");
box(X[2], R[3], BW, BH, "Grid check", ["refill tested on each phase", "and the transformer"], "built");
box(X[3], R[0], BW, BH, "Household request", ["drafted, not sent. A no", "is final"], "sim");
box(X[3], R[1], BW, BH, "Second safety check", ["same rules, new reading,", "at the start"], "built");
box(X[3], R[2], BW, BH, "Event run", ["same evening with and", "without the event"], "sim");
box(X[3], R[3], BW, BH, "Network evaluation", ["three-phase power flow,", "assumed wires"], "sim");
box(X[4], R[0], BW, BH, "Audit record", ["hash chain shows a change;", "JSON, CSV"], "built");
box(X[4], R[1], BW, BH, "Money account", ["operator, homes, both;", "example prices"], "built");
box(X[4], R[2], BW, BH, "Energy account", ["given, refill, losses,", "battery wear"], "built");
t(X[4] + 6, R[3] + 26, "Accounting and record are", { size: 14.5, fill: SOFT }); t(X[4] + 6, R[3] + 44, "real software, on simulated", { size: 14.5, fill: SOFT }); t(X[4] + 6, R[3] + 62, "energy.", { size: 14.5, fill: SOFT });
const mid = (r) => R[r] + BH / 2;
path(`M260 ${mid(0)} H${X[0] - 5}`, LEAF); path(`M260 ${mid(1)} H${X[1] - 5}`, LEAF); path(`M260 ${mid(2)} H${X[1] - 5}`, LEAF); path(`M260 ${mid(3)} H${X[2] - 5}`, LEAF);
path(`M${X[0] + BW} ${mid(0)} H${X[2] - 5}`, LEAF); path(`M${X[1] + 60} ${R[2]} V${R[1] + BH + 5}`, LEAF); path(`M${X[1] + BW} ${mid(1)} H${X[2] - 5}`, LEAF);
for (const r of [0, 1, 2]) { path(`M${X[2] + 60} ${R[r] + BH} V${R[r + 1] - 5}`, LEAF); path(`M${X[3] + 60} ${R[r] + BH} V${R[r + 1] - 5}`, LEAF); }
path(`M${X[2]} ${R[3] + 20} H${X[2] - 11} V${R[1] + 66} H${X[2] - 5}`, RED, { dash: "5 4", w: 2 });
t(X[1] + BW - 2, R[3] + 14, "home held back:", { size: 14, fill: RED, a: "end" }); t(X[1] + BW - 2, R[3] + 31, "plan again without it", { size: 14, fill: RED, a: "end" });
path(`M${X[2] + BW} ${mid(3)} H${X[3] - 11} V${mid(0)} H${X[3] - 5}`, LEAF);
path(`M${X[3] - 11} 182 V${mid(0)}`, LEAF, { end: false }); t(X[3] - 1, 203, "approve or stop", { size: 14.5, w: 600, fill: LEAF });
path(`M${X[3] + BW} ${mid(2)} H${X[4] - 5}`, LEAF); path(`M${X[4] + 60} ${R[2]} V${R[1] + BH + 5}`, LEAF); path(`M${X[4] + 60} ${R[1]} V${R[0] + BH + 5}`, LEAF);
path(`M${X[4] + BW} ${mid(0)} H1570 V130 H1298`, LEAF); t(1400, 122, "report", { size: 14.5, w: 600, fill: LEAF });

// street
rect(40, 722, 1518, 176, "#fff", LINE, 'stroke-width="1.4"');
t(56, 748, "The street, simulated: where electricity flows", { size: 19, w: 700, fill: AMBER });
const plain = (x, y, w, h, n, l) => { rect(x, y, w, h, "#fff", AMBER, 'stroke-width="1.6"'); t(x + 10, y + 23, n, { size: 16.5, w: 650 }); if (l) t(x + 10, y + 42, l, { size: 14.5, fill: SOFT }); };
plain(56, 788, 170, 56, "Grid supply", "limited in the evening"); plain(300, 788, 190, 56, "Transformer", "63 kVA, 40 homes");
rect(590, 736, 790, 150, "#fbf6ec", AMBER, 'stroke-width="1.2" stroke-dasharray="2 3"'); t(602, 757, "One home that said yes", { size: 15.5, w: 650 });
plain(700, 766, 240, 48, "Rest of the house", ""); t(710, 806, "always on the grid", { size: 14.5, fill: SOFT }); plain(700, 826, 240, 50, "Backed-up circuit", ""); t(710, 868, "fans, lights, a socket", { size: 14.5, fill: SOFT });
plain(1090, 826, 270, 50, "Its own inverter battery", ""); t(1100, 868, "refills from the grid after the event", { size: 14.5, fill: SOFT });
path("M226 816 H295", AMBER, { w: 5 }); path("M490 804 H640 V790 H695", AMBER, { w: 5 }); path("M640 804 V850 H695", AMBER, { w: 3, dash: "7 6" }); path("M1090 850 H946", AMBER, { w: 5 });
t(1018, 838, "during the event", { size: 14, fill: AMBER, w: 600, a: "middle" }); t(632, 846, "off in", { size: 14, fill: AMBER, w: 600, a: "end" }); t(632, 862, "event", { size: 14, fill: AMBER, w: 600, a: "end" });
t(975, 786, "No path from a battery to the grid or to another home.", { size: 15.5, w: 650, fill: RED }); t(975, 806, "In every simulated meter: 0.0 kWh exported.", { size: 14.5, fill: SOFT });
path(`M${X[3] + 170} 692 V731`, LEAF); t(X[3] + 182, 712, "simulated start and stop", { size: 14.5, w: 600, fill: LEAF });
path(`M${X[4] + BW} ${mid(1)} H1586 V850 H1366`, VIOLET, { dash: "7 5", start: false }); path(`M1586 ${mid(1)} V160 H1298`, VIOLET, { dash: "7 5" });
t(1392, 838, "credits and bills,", { size: 14.5, w: 600, fill: VIOLET }); t(1392, 872, "calculated only", { size: 14.5, w: 600, fill: VIOLET }); t(1400, 178, "operator’s net", { size: 14.5, w: 600, fill: VIOLET });

// pilot
rect(40, 914, 1518, 142, "#f6f7f6", SOFT, 'stroke-width="1.4" stroke-dasharray="7 5"');
t(56, 940, "Proposed for a physical pilot. Nothing here is built, bought, agreed or connected", { size: 19, w: 700, fill: SOFT });
[["Certified plug or battery mode", ["would replace the simulated", "start and stop"]], ["Battery monitor", ["would replace the simulated", "charge reading"]], ["DISCOM data", ["feeder load, outages, the", "phase of each home"]], ["Approved message sender", ["would send the request, with", "recorded consent"]], ["Availability payment", ["the event loses money", "without it"]]].forEach(([n, l], i) => {
  const x = 56 + i * 299; rect(x, 954, 286, 88, "#fff", SOFT, 'stroke-width="1.4" stroke-dasharray="7 5"'); t(x + 10, 978, n, { size: 16.5, w: 650 }); l.forEach((s, j) => t(x + 10, 999 + j * 18, s, { size: 14.5, fill: SOFT })); tag(x + 278, 1016, "prop");
});
// legend
const ly = 1088; let lx = 40;
for (const [c, s, w, d] of [[LEAF, "Information", 2.5, ""], [AMBER, "Electricity in the home, simulated", 5, ""], [VIOLET, "Money, calculated only", 2.5, "7 5"], [RED, "Sent back to the planner", 2, "5 4"]]) { path(`M${lx} ${ly} H${lx + 44}`, c, { w, dash: d }); t(lx + 58, ly + 5, s, { size: 15 }); lx += 58 + s.length * 6.9 + 22; }
for (const [k, s] of [["built", "and tested"], ["sim", "or assumed"], ["prop", "not built"]]) { const w = K[k][0].length * 7.4 + 14; tag(lx + w, ly - 10, k); t(lx + w + 8, ly + 5, s, { size: 15 }); lx += w + 8 + s.length * 7.2 + 24; }
t(40, 1117, "Yuva Yodha Energy Tech Hackathon 2026, Challenge 03. Release v1.1, 27 December 2026.", { size: 13.5, fill: SOFT });

const heads = [LEAF, AMBER, VIOLET, RED].map((c) => `<marker id="m${c.slice(1)}" viewBox="0 0 10 10" refX="7" refY="5" markerUnits="userSpaceOnUse" markerWidth="13" markerHeight="13" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="${c}"/></marker>`).join("");
const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" font-family="'Anek Latin Variable','Anek Latin',Calibri,Arial,sans-serif" role="img" aria-label="UrjaSetu v1.1 solution architecture"><defs>${heads}</defs>\n${o.join("\n")}\n</svg>\n`;
writeFileSync(join(here, "UrjaSetu_Solution_Architecture.svg"), svg);
const F = join(web, "node_modules/@fontsource-variable/anek-latin/files");
const face = ["latin", "latin-ext"].map((s) => `@font-face{font-family:'Anek Latin Variable';font-weight:100 800;src:url(data:font/woff2;base64,${readFileSync(join(F, `anek-latin-${s}-wght-normal.woff2`)).toString("base64")})${s === "latin" ? "" : ";unicode-range:U+0100-02FF,U+20A0-20CF"}}`).join("");
const b = await chromium.launch(), p = await b.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 2.5 });
await p.setContent(`<title>UrjaSetu v1.1 solution architecture</title><style>${face}@page{size:297mm 210mm;margin:0}*{margin:0}svg{display:block}@media print{svg{width:297mm;height:209.9mm}}</style>${svg}`); await p.evaluate(() => document.fonts.ready);
await p.screenshot({ path: join(here, "../UrjaSetu_Solution_Architecture.png") });
await p.pdf({ path: join(here, "../UrjaSetu_Solution_Architecture.pdf"), preferCSSPageSize: true, printBackground: true });
await b.close();
