"""Seeded, reproducible end-to-end demo: see urjasetu.pipeline for what runs and on which data.

Run:
    python scripts/run_demo.py
    python scripts/run_demo.py --load synthetic --outages synthetic --prices none
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu.notify import DryRunSender, Gate
from urjasetu.pipeline import ROOT, run_pipeline
from urjasetu.reporting import build_run_report, export_csv, export_json

OUT_DIR = Path(__file__).resolve().parent.parent / "out"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--load", choices=["auto", "synthetic", "emarc"], default="auto")
    ap.add_argument("--outages", choices=["auto", "synthetic", "esmi"], default="auto")
    ap.add_argument("--prices", choices=["auto", "none", "iex"], default="auto")
    args = ap.parse_args()
    r = run_pipeline(load=args.load, outages=args.outages, prices=args.prices)

    from urjasetu.lab.safe_io import unique_name, write_new_file

    run_dir = OUT_DIR / "demo" / unique_name()  # a NEW directory per run; every file exclusive, never overwritten
    export_csv(r.rounds, run_dir / "dispatch_run.csv")
    export_json(r.rounds, run_dir / "dispatch_run.json")
    fm, om = r.forecast_metrics, r.outage_metrics
    lines = [f"DEMO DAYS: {r.forecast.index[0].date()} to {r.forecast.index[-1].date()}. Fleet, batteries and dispatch are simulated."]
    lines += [f"SOURCE {name}: {label}" for name, label in r.sources.items()]
    lines += [
        f"FORECAST (time-ordered holdout of 14 days): MAE {fm['mae_model_kw']:.2f} kW vs seasonal-naive {fm['mae_baseline_kw']:.2f} kW; "
        f"evening MAE {fm['mae_evening_model_kw']:.2f} vs {fm['mae_evening_baseline_kw']:.2f}; "
        f"P10-P90 coverage {fm['coverage_p10_p90']:.0%} (nominal 80%). Feeder threshold {r.threshold_kw:.1f} kW.",
        f"OUTAGE RISK: AUC {om['auc']:.2f}, Brier {om['brier_model']:.3f} vs base-rate {om['brier_base_rate']:.3f}; "
        f"AUC with supply on {om['auc_supply_on']:.2f}; households with risk > {r.cfg.max_outage_risk:.2f} are excluded.",
        "TARGETS:",
    ]
    for t in r.targets:
        price = f", Rs {t.price_rs_kwh:.2f}/kWh" if t.price_rs_kwh is not None else ""
        lines.append(f"  {t.timestamp:%Y-%m-%d %H:%M}  {t.target_kwh:5.2f} kWh  {'+'.join(t.drivers)}{price}")
    if r.measurement:
        run, m = r.measurement["run"], r.measurement
        lines += [
            f"REAL LOAD LIMIT: {m['planned_kwh']:.2f} kWh planned; real meters show homes were using enough for {m['physically_possible_kwh']:.2f} kWh.",
            f"MEASUREMENT (real meters, INJECTED response, this tests the method and not household behaviour): saved {run['saved_kwh_per_event']:.3f} kWh/event, "
            f"95% interval {run['ci_low']:.3f} to {run['ci_high']:.3f}, against {m['injected_kwh_per_event']:.3f} injected.",
        ]
    if r.settlement:
        st, ue = r.settlement, r.settlement["unit_economics"]
        lines += [
            f"INDICATIVE SETTLEMENT (no money moves; prices real, other inputs are planning values): system value Rs {st['system_value_rs']:.2f}, "
            f"credits Rs {st['credits_rs']:.2f}, extra energy households buy Rs {st['household_loss_cost_rs']:.2f}.",
            f"PER HOME PER YEAR, rough scale from 3 days: system net Rs {ue['system_net_energy_only_rs']:.0f} on energy value alone, "
            f"Rs {ue['system_net_with_incentive_high_wear_rs']:.0f} to {ue['system_net_with_incentive_low_wear_rs']:.0f} with the unverified flexibility incentive.",
        ]
    if r.reliability:
        lines.append(f"RELIABILITY, one year of real outages replayed on simulated batteries, {r.reliability['start']} to {r.reliability['end']}, no outage is prevented:")
        for name, group in r.reliability["groups"].items():
            x = group["scenarios"]["urjasetu_default"]
            lines.append(
                f"  {name}, default recharge: backup served {x['backup_served_share_base']['mean']:.1%} -> {x['backup_served_share']['mean']:.1%}; "
                f"feeder hours over threshold {x['feeder_hours_over_before']['mean']:.0f} -> {x['feeder_hours_over_after']['mean']:.0f}; "
                f"worst home {x['worst_home_extra_hours_per_year']['mean']:.0f} extra hours a year without backup."
            )
            b = group["scenarios"]["backup_first"]
            lines.append(
                f"  {name}, backup-first (assumed critical share {r.reliability['shed']['critical_share']:.0%}, automatic switch): critical load served {b['critical_served_share_base']['mean']:.1%} -> {b['critical_served_share']['mean']:.1%}; "
                f"evening {b['evening_critical_served_share_base']['mean']:.1%} -> {b['evening_critical_served_share']['mean']:.1%}; full-load backup {b['backup_served_share_base']['mean']:.1%} -> {b['backup_served_share']['mean']:.1%}."
            )
    if r.feeder_twin:
        lines.append(f"FEEDER TWIN, power flow on an ASSUMED feeder, Pune meters, real supply voltage, simulated response, {r.feeder_twin['start']} to {r.feeder_twin['end']}:")
        for group, record in r.feeder_twin["groups"].items():
            for name, twin in record["designs"].items():
                base = twin["scenarios"]["no_coordination"]
                x = twin["scenarios"]["urjasetu_default"]
                lines.append(
                    f"  {group}, {name} ({twin['design']['transformer_kva']:.0f} kVA), default recharge: peak loading {base['peak_loading_percent']['mean']:.0f}% -> {x['peak_loading_percent']['mean']:.0f}%; "
                    f"low-voltage home-hours {base['low_voltage_home_hours']['mean']:.0f} -> {x['low_voltage_home_hours']['mean']:.0f}; "
                    f"losses {base['losses_kwh']['mean']:.0f} -> {x['losses_kwh']['mean']:.0f} kWh."
                )
    if r.value_streams:
        lines.append("WHAT MIGHT PAY FOR BACKUP-FIRST, Rs per home per year, planning values and no real contract:")
        for name, x in r.value_streams.items():
            lines.append(f"  {name}: costs {x['total_costs_rs']:.0f}, paid by energy, flexibility and deferred upgrades {x['total_paid_rs']:.0f}, gap {x['gap_rs']:.0f}; break-even {x['break_even_rs_per_hour']:.2f} per critical hour gained.")
    if r.messages:
        outcomes = DryRunSender(run_dir / "notifications.jsonl").deliver(r.messages, Gate.from_environment(ROOT / "data" / "notify" / "contacts.json"))
        kinds = {m.kind for m in r.messages}
        lines.append(
            f"NOTIFICATIONS, nothing sent: {len(outcomes)} messages planned ("
            + ", ".join(f"{sum(m.kind == k for m in r.messages)} {k}" for k in sorted(kinds))
            + "). Hindi and Marathi are drafts awaiting review."
        )
    report = "\n".join(lines) + "\n\n" + build_run_report(r.rounds)
    write_new_file(run_dir / "run_report.txt", report)
    print(report)
    print(f"\nExported to {run_dir}: dispatch_run.csv, dispatch_run.json, run_report.txt, notifications.jsonl "
          "(each with a SHA-256 manifest except the notification log)")


if __name__ == "__main__":
    main()
