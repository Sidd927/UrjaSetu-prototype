"""Power-flow check: do voltages and losses move the right way, and is anything outside limits? ASSUMED networks.

Two levels, because one model cannot honestly do both here:

* Low voltage, 40 homes. The three-phase unbalanced network from src/urjasetu/feeder_twin.py, with a 63 kVA transformer.
* 11 kV, 4 or 20 transformers in a line. Balanced power flow. Each transformer's low-voltage side is one lumped load.

The low-voltage result here belongs to engine vpp-1.0 and is kept to reproduce its published figures. It uses a power factor
of 0.95, while the transformer's kW rating uses 0.90, so it understates the loading of a phase. The product shows
``ops.grid.outcome_view`` instead, which uses one power factor throughout.

Assumed: conductor sizes, spacing, transformer losses, power factor and phase allocation. No DISCOM drawing was available.
The result shows feasibility inside this model. It is not a study of a real feeder.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandapower as pp

from urjasetu.feeder_twin import DECLARED_V, LOW_VOLTAGE_LIMIT_V, FeederDesign, build_network, solve

from .notifications import clock
from .twin import DayResult
from .world import World

ACSR_DOG = {"r_ohm_per_km": 0.31, "x_ohm_per_km": 0.33, "max_i_ka": 0.30}  # ASSUMED 100 mm2 class overhead conductor
SPACING_KM = 0.35
EVENING = 68  # 17:00
KVA_LOSSES = {63.0: (0.18, 1.85), 160.0: (0.38, 1.45)}  # no-load kW, load-loss % of rating; ASSUMED planning values


def moments(base: DayResult, ev: DayResult, window: tuple[int, int]) -> dict[str, int]:
    """The quarter hours worth looking at. An evening in which nobody took part has no reduction and no rebound."""
    diff = ev.total_load - base.total_load
    out = {"evening peak without the event": int(EVENING + np.argmax(base.total_load[EVENING:]))}
    if diff[EVENING:].min() < -0.001:
        out["largest reduction"] = int(EVENING + np.argmin(diff[EVENING:]))
    if window[1] < 96 and diff[window[1] :].max() > 0.001:
        out["largest rebound"] = int(window[1] + np.argmax(diff[window[1] :]))
    return out


def low_voltage(world: World, base: DayResult, ev: DayResult, window: tuple[int, int]) -> dict[str, Any]:
    sc = world.cfg.scenario
    fixed, copper = KVA_LOSSES[sc.transformer_kva]
    design = FeederDesign("vpp-40", sc.transformer_kva, copper, fixed, 25.0, 0.65, 0.33, 1.0)
    net = build_network(design, sc.homes_per_transformer)
    marks = moments(base, ev, window)
    cols = [b - EVENING for b in marks.values()]
    street = (
        sc.non_residential_kw / sc.homes_per_transformer
    )  # spread over the homes: the builder has no other load point
    # Every quarter hour from 17:00 to midnight, so that time over the rating is counted on the busiest phase.
    load_a, load_b = base.home_import[:, EVENING:] + street, ev.home_import[:, EVENING:] + street
    a = solve(net, load_a)
    b = solve(net, load_b, reuse=(load_a, a))
    rows = [
        {
            "moment": name,
            "time": clock(EVENING + i),
            "load_kw_without": float(base.total_load[EVENING + i]),
            "load_kw_with": float(ev.total_load[EVENING + i]),
            "loading_without": _num(a.loading_percent[i]),
            "loading_with": _num(b.loading_percent[i]),
            "lowest_v_without": _num(a.min_voltage_v[i]),
            "lowest_v_with": _num(b.min_voltage_v[i]),
            "homes_low_without": _num(a.homes_low[i]),
            "homes_low_with": _num(b.homes_low[i]),
            "losses_kw_without": _num(a.losses_kwh[i]),
            "losses_kw_with": _num(b.losses_kwh[i]),
        }
        for i, name in zip(cols, marks, strict=True)
    ]
    return {
        "level": "Low voltage, 40 homes, three-phase unbalanced",
        "solver": "pandapower runpp_3ph",
        "limit_v": LOW_VOLTAGE_LIMIT_V,
        "declared_v": DECLARED_V,
        "assumptions": [
            f"{sc.transformer_kva:.0f} kVA transformer, three lines of homes 25 m apart, 50 mm² conductor",
            "Homes spread in turn over three phases",
            "Power factor 0.95",
            "Loading is the worst phase, so it is higher than the three-phase average",
        ],
        "rows": rows,
        "busiest_phase": {
            "times": [clock(t) for t in range(EVENING, 96)],
            "without": [_num(x) for x in a.loading_percent],
            "with": [_num(x) for x in b.loading_percent],
            "minutes_over_without": int(np.sum(a.loading_percent > 100.0)) * 15,
            "minutes_over_with": int(np.sum(b.loading_percent > 100.0)) * 15,
        },
    }


def medium_voltage(world: World, base: DayResult, ev: DayResult, window: tuple[int, int]) -> dict[str, Any]:
    sc = world.cfg.scenario
    fixed, copper = KVA_LOSSES[sc.transformer_kva]
    net = pp.create_empty_network(sn_mva=1.0)
    src = pp.create_bus(net, 11.0)
    pp.create_ext_grid(net, src, vm_pu=1.0)
    prev = src
    lv = []
    for _ in range(sc.n_transformers):
        mv = pp.create_bus(net, 11.0)
        pp.create_line_from_parameters(net, prev, mv, length_km=SPACING_KM, c_nf_per_km=10, **ACSR_DOG)
        low = pp.create_bus(net, 0.433)
        pp.create_transformer_from_parameters(
            net,
            mv,
            low,
            sn_mva=sc.transformer_kva / 1000,
            vn_hv_kv=11.0,
            vn_lv_kv=0.433,
            vkr_percent=copper,
            vk_percent=4.5,
            pfe_kw=fixed,
            i0_percent=1.5,
        )
        pp.create_load(net, low, 0.0)
        lv.append(low)
        prev = mv
    tan = math.tan(math.acos(sc.power_factor))

    def run(day: DayResult, b: int) -> dict[str, Any]:
        p = day.dt_load[:, b] / 1000
        net.load["p_mw"], net.load["q_mvar"] = p, p * tan
        pp.runpp(net, numba=False)
        return {
            "line": float(net.res_line.loading_percent.max()),
            "dt": float(net.res_trafo.loading_percent.max()),
            "v": float(net.res_bus.vm_pu.loc[lv].min() * 250.0),
            "loss": float((net.res_ext_grid.p_mw.sum() - p.sum()) * 1000),
        }

    rows = []
    for name, b in moments(base, ev, window).items():
        x, y = run(base, b), run(ev, b)
        rows.append(
            {
                "moment": name,
                "time": clock(b),
                "load_kw_without": float(base.total_load[b]),
                "load_kw_with": float(ev.total_load[b]),
                "loading_without": x["dt"],
                "loading_with": y["dt"],
                "line_loading_without": x["line"],
                "line_loading_with": y["line"],
                "lowest_v_without": x["v"],
                "lowest_v_with": y["v"],
                "losses_kw_without": x["loss"],
                "losses_kw_with": y["loss"],
            }
        )
    return {
        "level": f"11 kV line with {sc.n_transformers} transformers, balanced",
        "solver": "pandapower runpp",
        "limit_v": LOW_VOLTAGE_LIMIT_V,
        "declared_v": DECLARED_V,
        "assumptions": [
            f"{sc.n_transformers} transformers of {sc.transformer_kva:.0f} kVA, {SPACING_KM * 1000:.0f} m apart",
            "One lumped load per transformer, so the drop along low-voltage lines is missing",
            f"Power factor {sc.power_factor:.2f}",
            "Voltage is at the transformer's low side, 250 V to neutral at no load",
        ],
        "rows": rows,
    }


def check(world: World, base: DayResult, ev: DayResult, window: tuple[int, int]) -> dict[str, Any]:
    out = (
        low_voltage(world, base, ev, window)
        if world.cfg.scenario.n_transformers == 1
        else medium_voltage(world, base, ev, window)
    )
    return {
        **out,
        "evidence": "SIMULATED on an ASSUMED network",
        "note": "Shows the direction and size of the effect inside this model only.",
    }


def _num(x: float) -> float | None:
    return None if not np.isfinite(x) else float(x)
