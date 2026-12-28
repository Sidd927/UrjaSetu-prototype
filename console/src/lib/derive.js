// Pure helpers: turn API values into what the operator reads. No numbers are invented here.

const HOUR = new Intl.DateTimeFormat("en-IN", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const DAY = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short" });
const DAY_YEAR = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" });

export const fmtHour = (iso) => HOUR.format(new Date(iso));
export const fmtDay = (iso) => DAY.format(new Date(iso)); // short, for axes; anything read alone carries the year
export const fmtDayYear = (iso) => DAY_YEAR.format(new Date(iso));
export const fmtWhen = (iso) => `${fmtDayYear(iso)}, ${fmtHour(iso)}`;
export const homeName = (id) => `Home ${Number(id.replace(/\D/g, "")) + 1}`;
export const zoneName = (name) => name.replace(/- /g, ", ");

// Lamp is what the mimic draws. Group is why, in the operator's words.
export function reasonInfo(reason) {
  if (reason.startsWith("selected")) return { lamp: "supplying", group: "Called", why: "Battery is covering this home's load" };
  if (reason === "ready") return { lamp: "ready", group: "Ready", why: "Available, no dispatch planned this hour" };
  if (reason.startsWith("vetoed:")) {
    const rules = reason.replace("vetoed: ", "").split(" ")[0].replaceAll("_", " ").replaceAll(",", ", ");
    return { lamp: "held", group: "Blocked by safety gate", why: `The independent safety gate blocked this call (${rules})` };
  }
  const code = reason.replace("excluded: ", "").split(" ")[0];
  const detail = reason.match(/\((.*)\)/)?.[1] ?? "";
  switch (code) {
    case "target_shift_already_met":
      return { lamp: "ready", group: "Not needed", why: "Enough homes were already called this hour" };
    case "grid_outage_active":
      return { lamp: "outage", group: "No supply", why: "Supply is cut, so the battery stays for this home's own backup" };
    case "high_outage_risk": {
      const risk = detail.split(" ")[0];
      return { lamp: "held", group: "Outage risk", why: `A cut looks likely in the next 3 hours (${Math.round(Number(risk) * 100)}% risk), so the battery is kept full` };
    }
    case "opted_out":
      return { lamp: "held", group: "Opted out", why: "The household opted out" };
    case "declined_by_phone":
      return { lamp: "held", group: "Said no", why: "Pressed 2 on the call, so the next ready home was called instead" };
    case "no_answer":
      return { lamp: "held", group: "No answer", why: "Called, but pressed no key, so it is not counted: silence is not a yes" };
    case "stale_telemetry":
      return { lamp: "held", group: "Old reading", why: `Battery reading is too old (${detail.split(" ")[0].replace("min", " minutes")})` };
    case "low_confidence":
      return { lamp: "held", group: "Unsure reading", why: "Battery reading is not trustworthy enough" };
    case "daily_event_cap_reached":
      return { lamp: "held", group: "Used today", why: "Already called today; the limit is one event a day" };
    case "low_household_load":
      return { lamp: "held", group: "Low usage", why: "This home usually uses too little at this hour to shift anything" };
    case "insufficient_reserve_margin":
      return { lamp: "held", group: "Low battery", why: "Calling it would take the battery below its backup reserve" };
    case "outage_risk_unknown":
      return { lamp: "held", group: "Outage risk", why: "No outage-risk estimate for this home, so it is held back" };
    case "invalid_target":
      return { lamp: "held", group: "Held back", why: "The plan for this hour was invalid, so nobody was called" };
    default:
      return { lamp: "held", group: "Held back", why: reason };
  }
}

export function lampCounts(hour) {
  const counts = { supplying: 0, ready: 0, outage: 0, held: 0 };
  for (const home of hour.homes) counts[reasonInfo(home.reason).lamp] += 1;
  return counts;
}

export function reasonCounts(homes) {
  const counts = new Map();
  for (const home of homes) {
    const { group, lamp } = reasonInfo(home.reason);
    if (lamp === "supplying" || lamp === "ready") continue;
    counts.set(group, (counts.get(group) ?? 0) + 1);
  }
  return [...counts.entries()].sort((a, b) => b[1] - a[1]);
}

// Zones with every home in outage have lost supply: the fleet follows the zone's outage series.
export function zonesWithoutSupply(hour) {
  const down = new Set();
  for (const home of hour.homes) if (reasonInfo(home.reason).lamp === "outage") down.add(home.zone);
  return down;
}

export function sourceTag(label) {
  if (label.startsWith("REAL")) return "real";
  if (label.startsWith("SYNTHETIC")) return "synthetic";
  if (label.startsWith("SIMULATED")) return "simulated";
  return "missing";
}

export function hourSentence(hour) {
  if (hour.target_kwh === 0) {
    return hour.stress ? "Grid stress, but no fleet budget is left for this hour." : "No grid stress or feeder peak is forecast, so no homes are called.";
  }
  const grid = hour.drivers.includes("grid_stress");
  const feeder = hour.drivers.includes("feeder_peak");
  const why = grid && feeder ? "Grid stress and a feeder peak" : grid ? "Grid stress" : "A feeder peak";
  const called = hour.homes.filter((h) => h.selected).length;
  const short = hour.delivered_kwh < hour.target_kwh - 0.005 ? ` That falls short of the ${hour.target_kwh.toFixed(2)} kWh asked for.` : "";
  const covered = hour.possible_kwh ?? hour.delivered_kwh;
  const limited = covered < hour.delivered_kwh - 0.005 ? ` ${hour.delivered_kwh.toFixed(2)} kWh was planned, but real meters show they were using less.` : "";
  return `${why}. ${called} ${called === 1 ? "home covers" : "homes cover"} ${covered.toFixed(2)} kWh of their own load from battery.${limited}${short}`;
}

// Money with its sign, in whole rupees unless the amount is under Rs 10.
export function fmtRs(value) {
  const size = Math.abs(value);
  const text = size < 10 ? size.toFixed(2) : Math.round(size).toLocaleString("en-IN");
  return `${value < 0 ? "-" : ""}Rs ${text}`;
}

const STUDY_ROWS = [
  ["urjasetu_default", "UrjaSetu default: quiet-hours recharge, sooner if a cut looks likely"],
  ["urjasetu", "UrjaSetu, recharge straight after a call"],
  ["urjasetu_solar_recharge", "UrjaSetu, recharge from 10:00"],
  ["urjasetu_quiet_recharge", "UrjaSetu, recharge in quiet hours"],
  ["no_safety_rules", "Without the backup rules"],
];

// Scenario rows for one outage group, led by the no-coordination baseline every scenario was paired with.
export function reliabilityRows(group) {
  const first = group.scenarios.urjasetu;
  const base = {
    key: "no_coordination",
    name: "No coordination",
    served: first.backup_served_share_base.mean,
    worstHours: null,
    hoursOver: first.feeder_hours_over_before.mean,
    kwhOver: first.feeder_kwh_over_before.mean,
    relief: null,
  };
  const rows = STUDY_ROWS.filter(([key]) => group.scenarios[key]).map(([key, name]) => {
    const x = group.scenarios[key];
    return {
      key,
      name,
      served: x.backup_served_share.mean,
      worstHours: x.worst_home_extra_hours_per_year.mean,
      hoursOver: x.feeder_hours_over_after.mean,
      kwhOver: x.feeder_kwh_over_after.mean,
      relief: x.stress_relief_kwh.mean / x.stress_load_kwh.mean,
    };
  });
  return [base, ...rows];
}

const TWIN_ROWS = [
  ["no_coordination", "No coordination"],
  ["urjasetu", "UrjaSetu, recharge straight after a call"],
  ["urjasetu_default", "UrjaSetu default recharge"],
  ["backup_first", "Backup-first"],
];

const BACKUP_ROWS = [
  ["urjasetu_default", "UrjaSetu default recharge, no shedding", "None"],
  ["backup_first", "Backup-first, automatic switch", "Switch in each home"],
  ["backup_first_prompted", "Backup-first, half of homes act on a call or SMS", "None"],
  ["critical_shed_only", "Shedding alone, no peak calls", "Switch in each home"],
  ["extra_battery", "Bigger battery, no coordination", "More battery"],
];

// Critical-load rows for one outage group, baseline first. Gain ranges are across fleets on the same outages.
export function backupRows(group) {
  const first = group.scenarios.backup_first;
  if (!first) return [];
  const base = {
    key: "no_coordination",
    name: "No coordination",
    hardware: "None",
    critical: first.critical_served_share_base.mean,
    evening: first.evening_critical_served_share_base.mean,
    full: first.backup_served_share_base.mean,
    gain: null,
    gainLow: null,
    gainHigh: null,
  };
  const rows = BACKUP_ROWS.filter(([key]) => group.scenarios[key]).map(([key, name, hardware]) => {
    const x = group.scenarios[key];
    return {
      key,
      name,
      hardware,
      critical: x.critical_served_share.mean,
      evening: x.evening_critical_served_share.mean,
      full: x.backup_served_share.mean,
      gain: x.critical_hours_gained_per_home_year.mean,
      gainLow: x.critical_hours_gained_per_home_year.low,
      gainHigh: x.critical_hours_gained_per_home_year.high,
    };
  });
  return [base, ...rows];
}

// Scenario rows for one assumed feeder design, baseline first. Changes are paired with the baseline on the same fleet.
export function feederTwinRows(design) {
  return TWIN_ROWS.filter(([key]) => design.scenarios[key]).map(([key, name]) => {
    const x = design.scenarios[key];
    return {
      key,
      name,
      peakLoading: x.peak_loading_percent.mean,
      hoursOverRating: x.hours_over_rating.mean,
      lowestVoltage: x.lowest_voltage_v.mean,
      lowVoltageHomeHours: x.low_voltage_home_hours.mean,
      losses: x.losses_kwh.mean,
      lossesChange: x.losses_change_kwh.mean,
      lowVoltageChange: x.low_voltage_home_hours_change.mean,
      lowVoltageChangeLow: x.low_voltage_home_hours_change.low,
      lowVoltageChangeHigh: x.low_voltage_home_hours_change.high,
      stressLowVoltage: x.stress_low_voltage_home_hours.mean,
      stressLossesChange: x.stress_losses_change_kwh.mean,
      notConverged: x.hours_not_converged.high,
      deliveredChange: x.delivered_change_kwh?.mean ?? 0,
    };
  });
}

export const dispatchHours = (hours) => hours.filter((h) => h.target_kwh > 0);

// Hour of day with the highest mean actual load across the run.
export function peakLoadHour(hours) {
  const sums = new Map();
  for (const h of hours) {
    if (h.actual_kw == null) continue;
    const key = new Date(h.timestamp).getHours();
    const [sum, n] = sums.get(key) ?? [0, 0];
    sums.set(key, [sum + h.actual_kw, n + 1]);
  }
  let best = null;
  for (const [key, [sum, n]] of sums) if (best === null || sum / n > best.kw) best = { hour: key, kw: sum / n };
  return best;
}

const pad = (n) => String(n).padStart(2, "0");

// The guided tour. Every figure comes from this run, and stops that have no data are left out.
export function buildTour(data) {
  const { hours, forecast_metrics: fm, sources } = data;
  const rounds = dispatchHours(hours);
  const stressRounds = rounds.filter((h) => h.drivers.includes("grid_stress"));
  const focus = stressRounds[0] ?? rounds[0] ?? hours[0];
  const stops = [];

  const peak = peakLoadHour(hours);
  if (stressRounds.length && peak) {
    const stressHours = [...new Set(hours.filter((h) => h.stress).map((h) => new Date(h.timestamp).getHours()))].sort((a, b) => a - b);
    stops.push({
      title: "Homes and the grid peak at different times",
      body: `These homes use the most around ${pad(peak.hour)}:00. Market prices, a proxy for grid scarcity, spike at ${pad(stressHours[0])}:00 to ${pad(stressHours[stressHours.length - 1])}:00. Those shaded hours get the fleet first.`,
      step: focus.step,
      spotlight: "timeline",
    });
  }
  stops.push({
    title: "Tomorrow's load is forecast with a range",
    body: `The forecast misses by ${fm.mae_model_kw.toFixed(2)} kW on average, against ${fm.mae_baseline_kw.toFixed(2)} kW for assuming last week repeats. The upper edge of the band decides when a feeder needs help.`,
    step: focus.step,
    spotlight: "timeline",
  });
  const held = reasonCounts(focus.homes).reduce((sum, [, n]) => sum + n, 0);
  stops.push({
    title: "Every home gets a decision and a reason",
    body: `At ${fmtWhen(focus.timestamp)}, ${focus.homes.filter((h) => h.selected).length} homes are called and ${held} are held back. Select any lamp to see why.`,
    step: focus.step,
    spotlight: "mimic",
  });
  const outage = [...rounds].sort((a, b) => zonesWithoutSupply(b).size - zonesWithoutSupply(a).size)[0];
  if (outage && zonesWithoutSupply(outage).size) {
    const zones = zonesWithoutSupply(outage).size;
    stops.push({
      title: "Backup comes first",
      body: `At ${fmtWhen(outage.timestamp)}, ${zones} ${zones === 1 ? "zone has" : "zones have"} no supply in the real outage record. Those batteries are never called. Homes where a cut looks likely are held back too.`,
      step: outage.step,
      spotlight: "mimic",
    });
  }
  const { measurement: m, settlement: st } = data;
  if (m && st) {
    const run = m.run;
    const net = st.unit_economics.system_net_energy_only_rs;
    stops.push({
      title: "Could we prove the savings, and do they pay?",
      body: `Homes rotation left out are the control group. With a test response of ${m.injected_kwh_per_event.toFixed(2)} kWh added to real meters, it measures ${run.saved_kwh_per_event.toFixed(2)} kWh per event. Price spread alone ${net < 0 ? "does not pay for the programme" : "pays for the programme"} on these planning values.`,
      step: focus.step,
      spotlight: "settle",
    });
  }
  if (data.reliability) {
    const pune = reliabilityRows(data.reliability.groups.pune);
    const [base] = pune;
    const now = pune.find((row) => row.key === "urjasetu");
    const backup = backupRows(data.reliability.groups.pune).find((row) => row.key === "backup_first");
    const quiet = pune.find((row) => row.key === "urjasetu_quiet_recharge");
    stops.push({
      title: "Does it make supply more reliable?",
      body: `Not by preventing outages. Over a year of real Pune outages, batteries carry ${(base.served * 100).toFixed(1)}% of backup alone and ${(now.served * 100).toFixed(1)}% with UrjaSetu. Recharging straight after a call takes hours over the feeder threshold from ${Math.round(base.hoursOver)} to ${Math.round(now.hoursOver)}; waiting for quiet hours gets ${Math.round(quiet.hoursOver)}, at ${(quiet.served * 100).toFixed(1)}% backup.`,
      step: focus.step,
      spotlight: "reliability",
    });
    if (backup) {
      stops.push({
        title: "Backup-first keeps essentials on longer",
        body: `Dropping to an assumed critical load when a battery runs low serves essentials ${(backup.critical * 100).toFixed(1)}% of the time, up from ${(base.served * 100).toFixed(1)}%. The price is full-load backup, down to ${(backup.full * 100).toFixed(1)}%. It adds no supply, and shedding gives this gain, not the peak calls.`,
        step: focus.step,
        spotlight: "backup-first",
      });
    }
  }
  const twinGroup = data.feeder_twin?.groups?.pune;
  if (twinGroup) {
    const rows = feederTwinRows(twinGroup.designs.typical);
    const twinBase = rows[0];
    const twinNow = rows.find((row) => row.key === "urjasetu_default");
    stops.push({
      title: "What the wires see",
      body: `On an assumed ${twinGroup.designs.typical.design.transformer_kva} kVA feeder with real Pune supply voltage, peak transformer loading goes from ${Math.round(twinBase.peakLoading)}% to ${Math.round(twinNow.peakLoading)}%, and losses change by ${Math.round(twinNow.lossesChange)} kWh a year. Pick any hour to compare it with and without the calls.`,
      step: focus.step,
      spotlight: "feeder-twin",
    });
  }
  const real = Object.values(sources).filter((label) => label.startsWith("REAL")).length;
  stops.push({
    title: "What is real and what is not",
    body: `${real} data ${real === 1 ? "source is" : "sources are"} real. The homes, their batteries and dispatch are simulated, and calls, real payments and hardware are not built yet. Every figure here carries its tag.`,
    step: focus.step,
    spotlight: "sources",
  });
  return stops;
}
