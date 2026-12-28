import { homeName, lampCounts, reasonInfo, sourceTag, zoneName, zonesWithoutSupply } from "../lib/derive.js";
import Tag from "./Tag.jsx";

const LAMP_TEXT = { supplying: "Called, on battery", ready: "Ready", outage: "No supply", held: "Held back" };

export function Lamp({ kind }) {
  return (
    <svg className={`lamp lamp-${kind}`} viewBox="0 0 24 24" aria-hidden="true">
      <circle className="lamp-body" cx="12" cy="12" r="8" />
      {kind === "outage" && <path className="lamp-mark" d="M8 8l8 8M16 8l-8 8" />}
      {kind === "supplying" && <path className="lamp-mark" d="M13.5 6.5L9 13h3l-1.5 4.5L15 11h-3z" />}
    </svg>
  );
}

export default function Mimic({ data, hour, selected, onSelect }) {
  const zones = Object.keys(data.zones).sort();
  const counts = lampCounts(hour);
  const down = zonesWithoutSupply(hour);
  const chosen = hour.homes.find((h) => h.id === selected);
  const info = chosen && reasonInfo(chosen.reason);

  return (
    <section id="mimic" className="plate" aria-labelledby="mimic-title">
      <header className="plate-head">
        <h2 id="mimic-title">Neighbourhood feeders</h2>
        <div className="tags tags-on-plate">
          <span>Outages <Tag kind={sourceTag(data.sources.outages)} /></span>
          <span>Homes and batteries <Tag kind="simulated" /></span>
        </div>
      </header>

      <div className="bus" aria-hidden="true" />
      <div className="feeders">
        {zones.map((zone) => {
          const homes = hour.homes.filter((h) => h.zone === zone);
          const off = down.has(zone);
          return (
            <div key={zone} className={`feeder ${off ? "feeder-off" : ""}`} role="group" aria-label={`${zoneName(data.zones[zone])}${off ? ", no supply" : ""}`}>
              <div className="feeder-name">{zoneName(data.zones[zone])}</div>
              <div className="feeder-state">{off ? "No supply" : "Supply on"}</div>
              <div className="feeder-homes">
                {homes.map((home) => {
                  const lamp = reasonInfo(home.reason).lamp;
                  return (
                    <button
                      key={home.id}
                      type="button"
                      className={`home ${home.id === selected ? "home-chosen" : ""}`}
                      aria-pressed={home.id === selected}
                      aria-label={`${homeName(home.id)}: ${reasonInfo(home.reason).group}`}
                      title={`${homeName(home.id)}: ${reasonInfo(home.reason).group}`}
                      onClick={() => onSelect(home.id === selected ? null : home.id)}
                    >
                      <Lamp kind={lamp} />
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      <ul className="plate-legend">
        {Object.entries(LAMP_TEXT).map(([kind, text]) => (
          <li key={kind}><Lamp kind={kind} />{counts[kind]} {text.toLowerCase()}</li>
        ))}
      </ul>

      <p className="plate-detail" aria-live="polite">
        {chosen ? (
          <>
            <strong>{homeName(chosen.id)}, {zoneName(data.zones[chosen.zone])}.</strong> {info.why}. Battery {Math.round(chosen.soc * 100)}%, outage risk {Math.round(chosen.outage_risk * 100)}%
            {chosen.selected ? `, ${chosen.kwh.toFixed(2)} kWh this hour.` : "."}
          </>
        ) : (
          "Select a lamp to see why that home was or was not called."
        )}
      </p>
    </section>
  );
}
