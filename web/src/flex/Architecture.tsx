// Advisory-first architecture (mission §11.4): inputs, UrjaSetu core, simulated household pathway, the gated
// research comparator, measurement and the operator view, with the data, energy and money boundaries drawn apart.
// Inline SVG so every label is real text (screen readers, search, export to PNG/PDF from the same source).

type Tone = "input" | "core" | "home" | "gated" | "measure";

function Box({ x, y, w, h, title, lines, tag, tone }: {
  x: number; y: number; w: number; h: number; title: string; lines: string[]; tag?: string; tone: Tone;
}) {
  return (
    <g className={`arch-box ${tone}`}>
      <rect x={x} y={y} width={w} height={h} rx={8} />
      <text x={x + 12} y={y + 22} className="arch-title">{title}</text>
      {lines.map((l, i) => <text key={i} x={x + 12} y={y + 42 + i * 16} className="arch-body">{l}</text>)}
      {tag && <text x={x + w - 10} y={y + h - 10} className="arch-tag" textAnchor="end">{tag}</text>}
    </g>
  );
}

const Arrow = ({ d, kind = "data" }: { d: string; kind?: "data" | "energy" | "gated" | "behaviour" }) =>
  <path d={d} className={`arch-flow ${kind}`} markerEnd={`url(#arch-head-${kind})`} />;

export function Architecture() {
  return (
    <svg className="arch" viewBox="0 0 1200 830" role="img" aria-labelledby="arch-title arch-desc">
      <title id="arch-title">UrjaSetu Phase 2 advisory-first architecture (simulation-first prototype)</title>
      <desc id="arch-desc">
        Inputs: a calibrated synthetic system context, the utility shedding regime and a synthetic feeder and
        transformer model. The UrjaSetu core forecasts stress, applies a safety, consent and override gate and composes
        voluntary advice. A simulated household pathway delivers it by SMS or IVR and models understanding, engagement,
        curtailment, rebound and optional critical-load-first battery use. Coordinated inverter charging is a gated
        research comparator only. Paired measurement feeds the operator dashboard and a reproducible report. The data
        boundary is one local machine with no external feeds or personal data; UrjaSetu is never in the energy path;
        no money moves in the prototype.
      </desc>
      <defs>
        {(["data", "energy", "gated", "behaviour"] as const).map((k) => (
          <marker key={k} id={`arch-head-${k}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0 L10 5 L0 10 z" className={`arch-head ${k}`} />
          </marker>
        ))}
      </defs>

      <rect x={8} y={44} width={1184} height={642} rx={14} className="arch-boundary data" />
      <text x={22} y={66} className="arch-bound-label data">DATA BOUNDARY: one local machine · synthetic households · no external feed, personal data or live SMS/IVR/OEM/utility link</text>

      <text x={30} y={92} className="arch-col">1 · Inputs</text>
      <Box x={30} y={102} w={310} h={104} tone="input" title="System context" tag="CALIBRATED SYNTHETIC"
           lines={["Scenario generator calibrated to MSLDC", "Sep-2026 monthly statistics: demand, solar,", "wind, firm supply → deficit, SLDC curtailment"]} />
      <Box x={30} y={218} w={310} h={104} tone="input" title="Utility shedding regime" tag="SOURCED SHAPE · HYPOTHESIS"
           lines={["Fixed roster (default, exogenous) ·", "Circular 56 DCL clock slots · quota", "credit only as a labelled hypothesis"]} />
      <Box x={30} y={334} w={310} h={104} tone="input" title="Feeder / transformer model" tag="SYNTHETIC"
           lines={["4 DTs × 100 homes · rating, protection", "trips, faults · the shedding schedule is", "fixed before any household acts"]} />

      <text x={372} y={92} className="arch-col">2 · UrjaSetu core (simulated)</text>
      <Box x={372} y={102} w={330} h={104} tone="core" title="Stress forecast & event planner" tag="FORECAST DATA ONLY"
           lines={["Day-ahead deficit outlook → advisory day", "and window (message budget ~8 days/month);", "DT loading forecast → local alert"]} />
      <Box x={372} y={218} w={330} h={120} tone="core" title="Safety, consent & override gate" tag="POLICY"
           lines={["Medical homes never asked to curtail", "Caps 3 per 7 days, 8 per 30 days · STOP opt-out", "Unsafe-phrase filter · bad forecast → no advice", "No device control in advisory arms"]} />
      <Box x={372} y={350} w={330} h={88} tone="core" title="Advice composer"
           lines={["A: cut discretionary use in the window", "B: keep the inverter for essentials · C: both"]} />

      <text x={734} y={92} className="arch-col">3 · Household pathway (simulated)</text>
      <Box x={734} y={102} w={436} h={120} tone="home" title="Message delivery & household response" tag="EVERY PROBABILITY IS AN ASSUMPTION"
           lines={["SMS / IVR / no channel → delivered → understood → engaged → acts", "Acting homes cut 5–35% of curtailable load (never critical", "load or refrigeration); delays, fatigue, opt-out; 30% rebound"]} />
      <Box x={734} y={234} w={436} h={96} tone="home" title="Battery-resilience model (optional, arm B)"
           lines={["During an outage: essentials only on the inverter → backup", "lasts longer. It cannot prevent or shorten the outage."]} />
      <Box x={734} y={342} w={436} h={96} tone="gated" title="Gated research comparator (arm F)" tag="RESEARCH ONLY · H2 FAILED"
           lines={["Simulated OEM charging control (v1 engine, unchanged).", "Backup-safety test failed in the v1 holdout: not offered."]} />

      <Arrow d="M340 154 H372" />
      <Arrow d="M340 386 C356 386 356 170 370 170" />
      <Arrow d="M185 322 V334" />
      <Arrow d="M537 206 V218" />
      <Arrow d="M537 338 V350" />
      <Arrow d="M702 394 C718 394 718 162 732 162" />
      <Arrow d="M952 222 V234" />

      <rect x={22} y={458} width={1156} height={102} rx={10} className="arch-boundary energy" />
      <text x={36} y={478} className="arch-bound-label energy">ENERGY BOUNDARY: power flows only from the grid to homes. UrjaSetu is never in the power path: no switching, no export, no grid discharge.</text>
      {[
        { x: 40, t: "Grid supply (SLDC / DISCOM)" }, { x: 300, t: "11 kV feeder" }, { x: 520, t: "Distribution transformer" },
        { x: 790, t: "Homes (mains)" }, { x: 1000, t: "Inverter battery (backup)" },
      ].map((b, i, a) => (
        <g key={b.t}>
          <rect x={b.x} y={494} width={i === 2 ? 220 : 170} height={44} rx={6} className="arch-energy-node" />
          <text x={b.x + 10} y={521} className="arch-body strong">{b.t}</text>
          {i < a.length - 1 && <Arrow kind="energy" d={`M${b.x + (i === 2 ? 220 : 170)} 516 H${a[i + 1].x}`} />}
        </g>
      ))}
      <Arrow kind="behaviour" d="M734 200 H720 V449 H875 V492" />
      <text x={884} y={452} className="arch-note">household choices change demand</text>

      <text x={30} y={588} className="arch-col">4 · Measurement & operator view</text>
      <Box x={30} y={596} w={560} h={80} tone="measure" title="Paired measurement (same weather, faults and homes)"
           lines={["CLHI-RG, critical kWh, kW reduction, gross benefit/harm, fairness,", "attribution by mechanism · 95% seed-level bootstrap intervals"]} />
      <Box x={610} y={596} w={560} h={80} tone="measure" title="Operator dashboard (/flex) and reproducible report"
           lines={["12-step journey · run ID, commit, model versions · JSON export", "No live status: every number is labelled SIMULATED"]} />
      <Arrow d="M310 560 V596" />
      <Arrow d="M590 636 H610" />

      <rect x={8} y={702} width={1184} height={118} rx={14} className="arch-boundary money" />
      <text x={22} y={726} className="arch-bound-label money">MONEY BOUNDARY: no money moves in the prototype</text>
      <text x={22} y={750} className="arch-body">Economics model flex-econ-1.1 (all prices are assumptions): messages (SMS ₹0.20, IVR call ₹1.00) + platform ₹100 per programme home-year; an OEM fee only</text>
      <text x={22} y={768} className="arch-body">for device-enrolled homes (arm F only). DISCOM, household and societal views are kept apart; bill savings are transfers, not societal gains.</text>
      <text x={22} y={786} className="arch-body">No payer is confirmed: no DISCOM, OEM, regulator or household has been contacted. Prototype, pilot and scale costs are reported separately.</text>

      <g className="arch-legend" transform="translate(860 18)">
        <path d="M0 0 H34" className="arch-flow data" markerEnd="url(#arch-head-data)" /><text x={40} y={4} className="arch-note">data</text>
        <path d="M92 0 H126" className="arch-flow energy" markerEnd="url(#arch-head-energy)" /><text x={132} y={4} className="arch-note">energy</text>
        <path d="M196 0 H230" className="arch-flow behaviour" markerEnd="url(#arch-head-behaviour)" /><text x={236} y={4} className="arch-note">behaviour</text>
      </g>
    </svg>
  );
}
