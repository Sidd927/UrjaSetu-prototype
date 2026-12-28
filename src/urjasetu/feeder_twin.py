"""Feeder twin: unbalanced power flow on one assumed low-voltage feeder, with and without UrjaSetu.

HONESTY NOTES
- The network is ASSUMED: no real feeder layout, transformer or conductor data was available. Designs are planning
  values, fixed before any scenario was run. Conductor and transformer figures are not checked against IS 398 or a
  DISCOM's records.
- The load is one real Pune meter per simulated home, so these homes never shared a transformer. Dispatch and recharge
  come from the simulated fleet in urjasetu.reliability.
- Hourly energy stands in for power, so short peaks inside an hour are not seen. Loading and voltage lean optimistic.
- The transformer serves only these homes. A real one usually has other customers, which would load it further.
- A home draws nothing while its own zone has an outage, but the rest of the feeder stays energised: ESMI outage
  locations are not on one physical feeder.
- Supply voltage is the real median across a group's ESMI locations. Those readings are at consumer sockets, so they
  already include some low-voltage drop that the network then adds again. Low-voltage counts lean pessimistic.
- A power flow that does not converge leaves that hour out. On the weak design this hits up to 9 heavily loaded or
  low-voltage hours a fleet, though heavier hours do solve. Its worst figures may lean optimistic, and the count can
  differ slightly between scenarios.
- Only low voltage is counted. The limit is a planning value to verify against the current supply code.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandapower as pp
import pandas as pd
from pandapower.auxiliary import LoadflowNotConverged
from pandapower.pf.runpp_3ph import runpp_3ph

LV_KV = 0.433
PHASE_BASE_V = LV_KV * 1000 / math.sqrt(3)
DECLARED_V = 230.0
LOW_VOLTAGE_LIMIT_V = DECLARED_V * 0.94
POWER_FACTOR = 0.95
OVERLOAD_WATCH_PERCENT = 80.0
PHASES = "abc"


@dataclass(frozen=True)
class FeederDesign:
    name: str
    transformer_kva: float
    vkr_percent: float  # transformer copper loss at rated load
    pfe_kw: float  # transformer no-load loss
    span_m: float  # distance between neighbouring homes along a lateral
    r_ohm_per_km: float
    x_ohm_per_km: float
    head_voltage_pu: float  # at the 11 kV side, used only when no real voltage series is given
    laterals: int = 3


# Smallest standard rating above the pre-study peak of about 22 kW, on 50 mm2 ACSR ("Rabbit") at rated 11 kV.
TYPICAL = FeederDesign("typical", 25.0, 2.0, 0.075, 30.0, 0.65, 0.33, 1.0)
# One standard size smaller, twice the spans, 20 mm2 ACSR ("Squirrel"), and the 11 kV side 5% low without real voltage.
WEAK = FeederDesign("weak", 16.0, 2.4, 0.06, 60.0, 1.6, 0.33, 0.95)


def design_summary(design: FeederDesign, n_homes: int) -> dict:
    return {**asdict(design), "lateral_length_m": design.span_m * math.ceil(n_homes / design.laterals)}


def build_network(design: FeederDesign, n_homes: int):
    """Transformer, then laterals with homes spaced evenly along them. Homes rotate through the three phases."""
    net = pp.create_empty_network(sn_mva=0.1)
    mv = pp.create_bus(net, 11.0)
    lv = pp.create_bus(net, LV_KV)
    pp.create_ext_grid(
        net, mv, vm_pu=design.head_voltage_pu, s_sc_max_mva=100, rx_max=0.4, x0x_max=1.0, r0x0_max=0.4,
        s_sc_min_mva=100, rx_min=0.4, x0x_min=1.0, r0x0_min=0.4,
    )
    pp.create_transformer_from_parameters(
        net, mv, lv, sn_mva=design.transformer_kva / 1000, vn_hv_kv=11.0, vn_lv_kv=LV_KV,
        vkr_percent=design.vkr_percent, vk_percent=4.5, pfe_kw=design.pfe_kw, i0_percent=2.0, vector_group="Dyn",
        vk0_percent=4.5, vkr0_percent=design.vkr_percent, mag0_percent=100, mag0_rx=0.4, si0_hv_partial=0.9,
    )
    net.trafo["tap_neutral"] = 0
    home_bus = []
    phase = []
    tips = [lv] * design.laterals
    for i in range(n_homes):
        lateral = i % design.laterals
        bus = pp.create_bus(net, LV_KV)
        pp.create_line_from_parameters(
            net, tips[lateral], bus, length_km=design.span_m / 1000, r_ohm_per_km=design.r_ohm_per_km,
            x_ohm_per_km=design.x_ohm_per_km, c_nf_per_km=10, max_i_ka=0.2,
            # Four-wire line with the neutral the same size as a phase.
            r0_ohm_per_km=4 * design.r_ohm_per_km, x0_ohm_per_km=3 * design.x_ohm_per_km, c0_nf_per_km=5,
        )
        pp.create_asymmetric_load(net, bus)
        home_bus.append(bus)
        # The offset makes each lateral rotate through the phases; plain i % 3 would put a whole lateral on one phase.
        phase.append((i + (i // design.laterals)) % 3)
        tips[lateral] = bus
    net.urjasetu_home_bus = np.array(home_bus)
    net.urjasetu_phase = np.array(phase)
    return net


@dataclass
class HourResults:
    """One value per hour; NaN where the power flow did not converge."""

    loading_percent: np.ndarray  # transformer, worst phase
    min_voltage_v: np.ndarray  # lowest home
    homes_low: np.ndarray  # homes under LOW_VOLTAGE_LIMIT_V
    losses_kwh: np.ndarray  # network and transformer, from the energy balance
    delivered_kwh: np.ndarray


def head_voltage(voltage: pd.DataFrame, locations: list[str], index: pd.DatetimeIndex) -> np.ndarray:
    """Hourly real supply voltage: the median of these locations, with gaps taken from that hour of day's median."""
    wanted = voltage[voltage["zone"].isin(locations)]
    median = wanted["mean_v"].groupby(wanted.index).median().reindex(index)
    usual = median.groupby(median.index.hour).transform("median")
    return median.fillna(usual).fillna(DECLARED_V).to_numpy()


def solve(
    net, load_kw: np.ndarray, head_v: np.ndarray | None = None, off: np.ndarray | None = None, reuse: tuple | None = None
) -> HourResults:
    """load_kw: homes x hours. head_v: real supply voltage per hour. off: homes in an outage, which are not counted as
    low voltage. reuse: (load_kw, HourResults) of a run with the same head_v and off; hours with identical load are
    copied, which saves most of a year's solves."""
    if (load_kw < 0).any():
        raise ValueError("negative home load: this model has no grid export")
    phase = net.urjasetu_phase
    home_bus = net.urjasetu_home_bus
    tan_phi = math.tan(math.acos(POWER_FACTOR))
    n_hours = load_kw.shape[1]
    out = HourResults(*(np.full(n_hours, np.nan) for _ in range(5)))
    same = np.zeros(n_hours, dtype=bool) if reuse is None else (load_kw == reuse[0]).all(axis=0)
    for t in range(n_hours):
        if same[t]:
            assert reuse is not None  # same[] is all False without a reuse run
            for field in out.__dataclass_fields__:
                getattr(out, field)[t] = getattr(reuse[1], field)[t]
            continue
        if head_v is not None:
            net.ext_grid["vm_pu"] = head_v[t] / PHASE_BASE_V
        p_mw = load_kw[:, t] / 1000
        for k, name in enumerate(PHASES):
            on_phase = np.where(phase == k, p_mw, 0.0)
            net.asymmetric_load[f"p_{name}_mw"] = on_phase
            net.asymmetric_load[f"q_{name}_mvar"] = on_phase * tan_phi
        try:
            runpp_3ph(net)
        except LoadflowNotConverged:
            continue
        vm = net.res_bus_3ph.loc[home_bus, [f"vm_{name}_pu" for name in PHASES]].to_numpy()
        volts = vm[np.arange(len(home_bus)), phase] * PHASE_BASE_V
        if off is not None:
            volts = volts[~off[:, t]]
        loading = net.res_trafo_3ph["loading_percent"].iloc[0]
        if np.isnan(loading) or np.isnan(volts).any():
            continue  # a collapse on a weak feeder can report convergence with no usable result: not a solved hour
        drawn = sum(net.res_ext_grid_3ph[f"p_{name}_mw"].sum() for name in PHASES) * 1000
        out.loading_percent[t] = loading
        out.min_voltage_v[t] = volts.min() if volts.size else np.nan
        out.homes_low[t] = (volts < LOW_VOLTAGE_LIMIT_V).sum()
        out.delivered_kwh[t] = load_kw[:, t].sum()
        out.losses_kwh[t] = drawn - out.delivered_kwh[t]
    return out


def home_loads(
    actual: np.ndarray, fallback_kw: np.ndarray, shifted: np.ndarray, charge: np.ndarray, base_charge: np.ndarray,
    off: np.ndarray | None = None,
) -> np.ndarray:
    """Each home's grid draw, homes x hours. A meter gap takes the feeder's mean home. Real meters already contain
    whatever charging those homes did, so only the change from no coordination is added. Floored at zero: a home that
    charges less than usual cannot export."""
    filled = np.where(np.isnan(actual), fallback_kw, actual)
    load = np.maximum(filled - shifted + charge - base_charge, 0.0)
    return load if off is None else np.where(off, 0.0, load)


def metrics(h: HourResults, stress: np.ndarray) -> dict:
    """Totals over the hours given. stress: boolean per hour, grid-stress hours by the study's price rule."""
    ok = ~np.isnan(h.losses_kwh)
    hot = stress & ok
    delivered = float(h.delivered_kwh[ok].sum())
    return {
        "hours_solved": int(ok.sum()),
        "hours_not_converged": int((~ok).sum()),
        "peak_loading_percent": float(h.loading_percent[ok].max()),
        "hours_over_rating": int((h.loading_percent[ok] > 100.0).sum()),
        "hours_over_watch": int((h.loading_percent[ok] > OVERLOAD_WATCH_PERCENT).sum()),
        "lowest_voltage_v": float(np.nanmin(h.min_voltage_v[ok])),
        "low_voltage_hours": int((h.homes_low[ok] > 0).sum()),
        "low_voltage_home_hours": int(h.homes_low[ok].sum()),
        "losses_kwh": float(h.losses_kwh[ok].sum()),
        "delivered_kwh": delivered,
        "loss_share": float(h.losses_kwh[ok].sum() / delivered),
        "stress_hours": int(hot.sum()),
        "stress_losses_kwh": float(h.losses_kwh[hot].sum()),
        "stress_low_voltage_home_hours": int(h.homes_low[hot].sum()),
        "stress_lowest_voltage_v": float(np.nanmin(h.min_voltage_v[hot])) if hot.any() else None,
        "stress_peak_loading_percent": float(h.loading_percent[hot].max()) if hot.any() else None,
    }


def changes(row: dict, base: dict) -> dict:
    """Paired change from no coordination on the same fleet, which is tighter than comparing ranges across fleets."""
    return {
        "losses_change_kwh": row["losses_kwh"] - base["losses_kwh"],
        "stress_losses_change_kwh": row["stress_losses_kwh"] - base["stress_losses_kwh"],
        "delivered_change_kwh": row["delivered_kwh"] - base["delivered_kwh"],
        "low_voltage_home_hours_change": row["low_voltage_home_hours"] - base["low_voltage_home_hours"],
        "hours_over_watch_change": row["hours_over_watch"] - base["hours_over_watch"],
    }


def hour_views(before: HourResults, after: HourResults) -> list[dict]:
    """Per hour, what the feeder looks like without and with this run's calls and recharge."""
    return [
        {
            "loading_before": float(before.loading_percent[t]),
            "loading_after": float(after.loading_percent[t]),
            "voltage_before": float(before.min_voltage_v[t]),
            "voltage_after": float(after.min_voltage_v[t]),
            "losses_before": float(before.losses_kwh[t]),
            "losses_after": float(after.losses_kwh[t]),
        }
        for t in range(len(before.loading_percent))
    ]
