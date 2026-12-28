import { useState } from "react";
import { homeName, reasonInfo, zoneName } from "../lib/derive.js";
import Tag from "./Tag.jsx";

const FILTERS = { all: "All homes", called: "Called", held: "Not called" };

export default function DispatchTable({ data, hour, selected, onSelect }) {
  const [filter, setFilter] = useState("all");
  const rows = hour.homes
    .filter((h) => filter === "all" || (filter === "called") === h.selected)
    .sort((a, b) => Number(b.selected) - Number(a.selected) || a.id.localeCompare(b.id));

  return (
    <section id="decisions" className="panel" aria-labelledby="decisions-title">
      <header className="panel-head">
        <h2 id="decisions-title">Decision for each home</h2>
        <div className="segments" role="group" aria-label="Filter homes">
          {Object.entries(FILTERS).map(([key, text]) => (
            <button key={key} type="button" className="segment" aria-pressed={filter === key} onClick={() => setFilter(key)}>{text}</button>
          ))}
        </div>
      </header>
      <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="decisions-title">
        <table>
          <thead>
            <tr><th scope="col">Home</th><th scope="col">Zone</th><th scope="col">Decision</th><th scope="col">Why</th><th scope="col" className="num">Battery</th><th scope="col" className="num">Outage risk</th><th scope="col" className="num">kWh</th></tr>
          </thead>
          <tbody>
            {rows.map((home) => {
              const info = reasonInfo(home.reason);
              return (
                <tr key={home.id} className={home.id === selected ? "row-chosen" : ""} onClick={() => onSelect(home.id)}>
                  <td>{homeName(home.id)}</td>
                  <td>{zoneName(data.zones[home.zone])}</td>
                  <td>{info.group}</td>
                  <td>{info.why}</td>
                  <td className="num">{Math.round(home.soc * 100)}%</td>
                  <td className="num">{Math.round(home.outage_risk * 100)}%</td>
                  <td className="num">{home.selected ? home.kwh.toFixed(2) : ""}</td>
                </tr>
              );
            })}
            {rows.length === 0 && <tr><td colSpan={7}>No homes were called this hour. Use Next dispatch to move to one that has calls.</td></tr>}
          </tbody>
        </table>
      </div>
      <div className="tags"><span>Decisions <Tag kind="simulated" /></span></div>
    </section>
  );
}
