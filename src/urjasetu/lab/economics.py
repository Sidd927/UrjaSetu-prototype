"""Transparent economics on simulated outcomes (docs/ECONOMICS.md). Currency INR (₹), per year.

Perspectives (after RERC DF/DSM Regulations 2026 cost-effectiveness tests, C-014):
* Resource (TRC-like): net avoided power purchase (incl. rebound, losses, and the extra energy that is
  purchased because fewer outages occur) + avoided capacity - programme capex/opex - battery wear.
  Credits and the DFPO incentive are TRANSFERS and are excluded.
* Societal: Resource + value of lost load avoided (VoLL is an ASSUMPTION).
* DISCOM: avoided purchase + avoided capacity + DFPO incentive (only if a programme exists) - programme
  costs it funds - credits it pays. The DFPO incentive accrues to the DISCOM, never to UrjaSetu (C-011).
* Participant: credits received - the extra electricity bought at the retail tariff to refill the battery after
  events (round-trip losses) - battery wear borne. The real-data settlement (settlement.py) defines the household
  view the same way, so the two engines differ only in the credit they assume.
Annualisation: season totals x (stress_days_per_year / season_days). Every figure is an estimate on
SIMULATED quantities and ASSUMED prices; none is verified revenue.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .config import BLOCKS_PER_DAY, DT_H, EconomicsConfig, ScenarioConfig
from .domain import MECH_NAMES
from .engine import RunResult
from .synth import World


def price_by_block(e: EconomicsConfig) -> np.ndarray:
    prices = np.zeros(BLOCKS_PER_DAY)
    steps = sorted(e.price_profile_inr_per_kwh)
    for i, (start, p) in enumerate(steps):
        end = steps[i + 1][0] if i + 1 < len(steps) else BLOCKS_PER_DAY
        prices[start:end] = p
    return prices


def crf(r: float, n: float) -> float:
    return r / (1 - (1 + r) ** -n) if r > 0 else 1.0 / n


def cycle_life(dod: float, curve: list[tuple[float, float]], derate: float) -> float:
    xs, ys = zip(*sorted(curve), strict=True)
    return float(np.interp(dod, xs, ys)) * derate


def wear_cost_inr(world: World, urja: RunResult, e: EconomicsConfig) -> np.ndarray:
    """Incremental battery wear per home from event discharges (₹, season)."""
    pop = world.pop
    w = np.zeros(pop.n)
    for o in urja.outcomes:
        h = o["h"]
        cap = pop.nominal_kwh[h] * pop.soh[h]
        if o["discharge_dc_kwh"] <= 0 or cap <= 0:
            continue
        dod = min(o["discharge_dc_kwh"] / cap, 1.0)
        lfp = bool(pop.lfp[h])
        n = cycle_life(max(dod, 0.05), e.cycle_life_lfp if lfp else e.cycle_life_lead_acid, e.cycle_life_derate)
        price = e.battery_price_inr_per_kwh["LFP" if lfp else "LEAD_ACID"] * pop.nominal_kwh[h]
        # damage = (dod-weighted) fraction of life consumed: equivalent cycles at this depth / N(depth)
        w[h] += price / n
    return w


def refill_losses_inr(world: World, urja: RunResult, e: EconomicsConfig) -> float:
    """What participants pay at the retail tariff for the round-trip losses of their events (₹, season).
    Each kWh delivered is refilled as 1 / (inverter x charging efficiency) kWh from the grid, so the extra bought is
    delivered x (1 / round trip - 1), the same rule as the real-data settlement."""
    pop = world.pop
    extra = sum(o["delivered_kwh"] * (1.0 / (float(pop.eta_inv[o["h"]]) * float(pop.eta_chg[o["h"]])) - 1.0)
                for o in urja.outcomes if o["delivered_kwh"] > 1e-9)
    return float(extra) * e.retail_tariff_inr_per_kwh


def outcome_energy_value(cfg: ScenarioConfig, world: World, urja: RunResult) -> dict[str, dict[str, float]]:
    """Per-mechanism event energy value: displaced import at event prices minus recharge at the price of
    the hours in which that mechanism actually recharges (immediate vs deferred to solar hours)."""
    e = cfg.economics
    price = price_by_block(e)
    loss = 1.0 / ((1 - e.transmission_loss) * (1 - e.distribution_loss))
    pop = world.pop
    out = {m: {"delivered_kwh": 0.0, "recharge_kwh": 0.0, "value_inr": 0.0, "events": 0.0} for m in MECH_NAMES}
    for o in urja.outcomes:
        if o["delivered_kwh"] <= 0:
            continue
        m = MECH_NAMES[o["mechanism"]]
        h = o["h"]
        start_b = o["start_t"] % BLOCKS_PER_DAY
        end_b = max(start_b + 1, (o["actual_end_t"] or o["planned_end_t"]) % BLOCKS_PER_DAY or BLOCKS_PER_DAY)
        p_event = float(price[start_b:end_b].mean())
        recharge = o["discharge_dc_kwh"] / float(pop.eta_chg[h])
        if m == "EP4" and cfg.dispatch.ep4_charge_defer_to_solar:
            p_rc = float(price[cfg.dispatch.solar_window_start_block:cfg.dispatch.solar_window_end_block].mean())
        else:
            rc0 = end_b % BLOCKS_PER_DAY
            p_rc = float(np.take(price, np.arange(rc0, rc0 + 16), mode="wrap").mean())  # next 4 h
        out[m]["delivered_kwh"] += o["delivered_kwh"]
        out[m]["recharge_kwh"] += recharge
        out[m]["value_inr"] += (o["delivered_kwh"] * p_event - recharge * p_rc) * loss
        out[m]["events"] += 1
    return out


def _season_streams(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult,
                    ledger: dict[str, Any]) -> dict[str, float]:
    e = cfg.economics
    price = price_by_block(e)
    loss = 1.0 / ((1 - e.transmission_loss) * (1 - e.distribution_loss))
    T = base.dt_load_kw.shape[0]
    p_t = np.tile(price, T // BLOCKS_PER_DAY)
    d_import_kwh = (base.dt_load_kw - urja.dt_load_kw).sum(axis=1) * DT_H  # + = less purchased with UrjaSetu
    energy = float((d_import_kwh * p_t).sum() * loss)
    av = ledger["avoided"]
    crit = av["critical_unserved_kwh"]
    noncrit = av["unserved_kwh"] - crit
    voll = noncrit * e.voll_inr_per_kwh + crit * e.voll_inr_per_kwh * e.critical_voll_multiplier
    wear = float(wear_cost_inr(world, urja, e).sum())
    credits = sum(e.credit_inr_per_event + e.credit_inr_per_kwh * o["delivered_kwh"]
                  for o in urja.outcomes if o["delivered_kwh"] > 1e-9)
    refill = refill_losses_inr(world, urja, e)
    # firm kW: 10th percentile across event days of mean delivered kW during that day's event blocks
    deliv = urja.dt_delivered_kwh.sum(axis=1).reshape(-1, BLOCKS_PER_DAY)
    per_day = [row[row > 1e-9].mean() / DT_H for row in deliv if (row > 1e-9).any()]
    firm_kw = float(np.percentile(per_day, 10)) if per_day else 0.0
    peak_reduction = max(ledger["baseline"]["feeder_peak_kw"] - ledger["urjasetu"]["feeder_peak_kw"], 0.0)
    return {"energy": energy, "voll": voll, "wear": wear, "credits": credits, "refill": refill, "firm_kw": firm_kw,
            "peak_reduction_kw": peak_reduction, "d_import_kwh": float(d_import_kwh.sum())}


def evaluate(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult, ledger: dict[str, Any],
             e: EconomicsConfig | None = None) -> dict[str, Any]:
    e = e or cfg.economics
    cfg_e = cfg.model_copy(update={"economics": e})
    st = _season_streams(cfg_e, world, base, urja, ledger)
    A = e.stress_days_per_year / cfg.season_days
    pop = world.pop
    counts = {m: int(((pop.mechanism == i) & pop.participant).sum()) for i, m in enumerate(MECH_NAMES)}
    n_part = sum(counts.values())
    k = crf(e.wacc, e.device_life_years)
    capex_once = sum(counts[m] * e.capex_inr[m] for m in MECH_NAMES)
    capex_ann = capex_once * k
    opex = sum(counts[m] * e.opex_inr_per_year[m] for m in MECH_NAMES)
    energy, voll, wear, credits = st["energy"] * A, st["voll"] * A, st["wear"] * A, st["credits"] * A
    refill = st["refill"] * A
    dfpo = st["firm_kw"] * e.dfpo_inr_per_kw_year
    avoided_cap = st["peak_reduction_kw"] * e.avoided_capacity_inr_per_kw_year
    resource = energy + avoided_cap - capex_ann - opex - wear
    societal = resource + voll
    discom = energy + avoided_cap + dfpo - capex_ann - opex - credits
    participant = credits - refill - wear
    lines = [
        {"stream": "Net avoided power purchase (incl. rebound, losses, extra served energy)", "inr_per_year": energy,
         "basis": "ENERGY_BLOCK", "perspectives": ["resource", "societal", "discom"], "kind": "benefit"},
        {"stream": "Avoided network/capacity cost", "inr_per_year": avoided_cap, "basis": "NETWORK_DEFERRAL",
         "perspectives": ["resource", "societal", "discom"], "kind": "benefit"},
        {"stream": "DFPO incentive / avoided penalty (DISCOM-side, only if a programme exists)", "inr_per_year": dfpo,
         "basis": "CAPACITY_MW_YEAR", "perspectives": ["discom"], "kind": "transfer"},
        {"stream": "Value of lost load avoided (assumed VoLL)", "inr_per_year": voll, "basis": "RELIABILITY",
         "perspectives": ["societal"], "kind": "benefit"},
        {"stream": "Programme capex (annualised)", "inr_per_year": -capex_ann, "basis": "COST",
         "perspectives": ["resource", "societal", "discom"], "kind": "cost"},
        {"stream": "Programme opex (comms, platform, support)", "inr_per_year": -opex, "basis": "COST",
         "perspectives": ["resource", "societal", "discom"], "kind": "cost"},
        {"stream": "Battery wear (incremental, from events)", "inr_per_year": -wear, "basis": "COST",
         "perspectives": ["resource", "societal", "participant"], "kind": "cost"},
        {"stream": "Participant credits", "inr_per_year": credits, "basis": "TRANSFER",
         "perspectives": ["participant(+)", "discom(-)"], "kind": "transfer"},
        {"stream": "Extra electricity participants buy to refill (round-trip losses at the retail tariff)",
         "inr_per_year": -refill, "basis": "COST", "perspectives": ["participant"], "kind": "cost"},
    ]
    # break-even thresholds (all else equal)
    other = energy + avoided_cap - opex - wear
    be = {
        "capex_multiplier_for_resource_zero": (other / capex_ann) if capex_ann > 0 else None,
        "avoided_capacity_inr_per_kw_year_for_resource_zero": (
            (capex_ann + opex + wear - energy) / st["peak_reduction_kw"] if st["peak_reduction_kw"] > 1e-6 else None),
        "voll_inr_per_kwh_for_societal_zero": None,
        "energy_value_multiplier_for_resource_zero": ((capex_ann + opex + wear - avoided_cap) / energy
                                                      if energy > 1e-9 else None),
    }
    weighted_uns = (ledger["avoided"]["unserved_kwh"] - ledger["avoided"]["critical_unserved_kwh"]
                    + ledger["avoided"]["critical_unserved_kwh"] * e.critical_voll_multiplier) * A
    if weighted_uns > 1e-9:
        be["voll_inr_per_kwh_for_societal_zero"] = max(-resource / weighted_uns, 0.0)
    mech_val = outcome_energy_value(cfg_e, world, urja)
    per_mech = {}
    for m in MECH_NAMES:
        n = counts[m]
        v = mech_val[m]
        ann_value = v["value_inr"] * A
        per_mech[m] = {
            "participants": n, "delivered_kwh_per_year": v["delivered_kwh"] * A,
            "event_energy_value_inr_per_year": ann_value,
            "value_per_participant_inr_per_year": ann_value / n if n else 0.0,
            "capex_plus_opex_per_participant_inr_per_year": e.capex_inr[m] * k + e.opex_inr_per_year[m],
            "recharge_timing": ("deferred to solar hours" if m == "EP4" and cfg.dispatch.ep4_charge_defer_to_solar
                                else "immediate on reconnection"),
        }
    return {
        "currency": "INR", "period": "per year (season x annualisation factor)",
        "annualisation_factor": A, "participants": n_part, "participants_by_mechanism": counts,
        "lines": lines,
        "perspectives": {"resource_trc_like": resource, "societal": societal, "discom": discom, "participant": participant},
        "per_participant": {k2: (v / n_part if n_part else 0.0) for k2, v in
                            {"resource_trc_like": resource, "societal": societal, "discom": discom,
                             "participant": participant}.items()},
        "firm_kw": st["firm_kw"], "peak_reduction_kw": st["peak_reduction_kw"],
        "season_net_import_reduction_kwh": st["d_import_kwh"],
        "break_even": be, "by_mechanism": per_mech,
        "viable": {"resource": resource > 0, "societal": societal > 0, "discom": discom > 0, "participant": participant > 0},
        "provenance": "ASSUMED prices/costs applied to SIMULATED quantities; not verified revenue",
    }


def economic_cases(cfg: ScenarioConfig) -> dict[str, EconomicsConfig]:
    e = cfg.economics
    pess = e.model_copy(update={
        "capex_inr": {k: v * 1.5 for k, v in e.capex_inr.items()},
        "opex_inr_per_year": {k: v * 1.5 for k, v in e.opex_inr_per_year.items()},
        "cycle_life_derate": 0.4, "voll_inr_per_kwh": 30.0, "credit_inr_per_event": 15.0,
        "stress_days_per_year": 90.0,
    })
    opt = e.model_copy(update={
        "capex_inr": {k: v * 0.6 for k, v in e.capex_inr.items()},
        "opex_inr_per_year": {k: v * 0.5 for k, v in e.opex_inr_per_year.items()},
        "cycle_life_derate": 1.0, "voll_inr_per_kwh": 100.0, "avoided_capacity_inr_per_kw_year": 1500.0,
        "stress_days_per_year": 150.0,
    })
    return {"pessimistic": pess, "base": e, "optimistic": opt}


TORNADO_PARAMS: list[tuple[str, str, float, float]] = [
    ("capex_inr", "Programme capex", 0.5, 1.5),
    ("opex_inr_per_year", "Programme opex", 0.5, 1.5),
    ("cycle_life_derate", "Battery cycle life", 0.4 / 0.6, 1.0 / 0.6),
    ("voll_inr_per_kwh", "Value of lost load", 0.5, 2.0),
    ("stress_days_per_year", "Stress days per year", 0.75, 1.25),
    ("avoided_capacity_inr_per_kw_year", "Avoided capacity ₹/kW-yr (0 → 1,500)", 0.0, 0.0),
    ("price_profile_inr_per_kwh", "Peak/solar price spread", 0.7, 1.3),
]


def tornado(cfg: ScenarioConfig, world: World, base: RunResult, urja: RunResult, ledger: dict[str, Any]) -> list[dict[str, Any]]:
    e = cfg.economics
    ref = evaluate(cfg, world, base, urja, ledger)["perspectives"]
    rows: list[dict[str, Any]] = []
    for field, label, lo, hi in TORNADO_PARAMS:
        vals: list[dict[str, float]] = []
        for f in (lo, hi):
            cur = getattr(e, field)
            if field == "avoided_capacity_inr_per_kw_year":
                new: Any = 0.0 if f == lo and len(vals) == 0 else 1500.0
            elif isinstance(cur, dict):
                new = {k: v * f for k, v in cur.items()}
            elif field == "price_profile_inr_per_kwh":
                mean = float(np.mean([p for _, p in cur]))
                new = [(b, mean + (p - mean) * f) for b, p in cur]
            else:
                new = cur * f
            ee = e.model_copy(update={field: new})
            vals.append(evaluate(cfg, world, base, urja, ledger, ee)["perspectives"])
        rows.append({"parameter": label, "field": field,
                     "resource_low": vals[0]["resource_trc_like"], "resource_high": vals[1]["resource_trc_like"],
                     "societal_low": vals[0]["societal"], "societal_high": vals[1]["societal"],
                     "swing_resource": abs(vals[1]["resource_trc_like"] - vals[0]["resource_trc_like"]),
                     "swing_societal": abs(vals[1]["societal"] - vals[0]["societal"])})
    rows.sort(key=lambda r: -max(r["swing_resource"], r["swing_societal"]))
    return [{"reference": ref}, *rows]
