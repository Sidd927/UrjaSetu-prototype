"""Configuration validation (FR-CFG-01, TM-15) and deterministic synthetic data (FR-FLT-01)."""

from __future__ import annotations

import numpy as np
import pytest
from pydantic import ValidationError

from urjasetu.lab.config import ScenarioConfig, list_presets, load_preset
from urjasetu.lab.synth import make_population, make_world, stream


def test_defaults_valid_and_hash_stable() -> None:
    a, b = ScenarioConfig(), ScenarioConfig()
    assert a.config_hash() == b.config_hash()
    assert a.n_homes == 400


@pytest.mark.parametrize("bad", [
    {"fleet": {"segment_mix": {"LOW": 0.5, "MIDDLE": 0.2, "HIGHER": 0.1}}},
    {"fleet": {"mechanism_mix": {"EP1": 1.2, "EP2": -0.2, "EP3": 0.0, "EP4": 0.0}}},
    {"safety": {"max_dod_lead_acid": 0.6}},        # above hard ceiling
    {"safety": {"min_soc_floor": 0.1}},            # below hard floor
    {"safety": {"max_events_per_day": 2}},         # SI-04 cannot be relaxed
    {"name": "../../etc/passwd"},
    {"faults": {"forced_outages": [[9, 0, 0, 4]]}},  # DT out of range
    {"dispatch": {"window_start_block": 80, "window_end_block": 70}},
    {"unknown_section": 1},
])
def test_invalid_configs_rejected(bad: dict) -> None:
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(bad)


def test_all_presets_load() -> None:
    names = list_presets()
    assert {"normal", "no_eligible", "estop_demo", "stress_comms_failure"} <= set(names)
    for n in names:
        assert load_preset(n).description


@pytest.mark.parametrize("name", ["../normal", "normal/../../x", "does_not_exist"])
def test_preset_path_traversal_and_unknown(name: str) -> None:
    with pytest.raises((ValueError, FileNotFoundError)):
        load_preset(name)


def test_streams_are_deterministic_and_independent() -> None:
    a1 = stream(1, "x").random(5)
    a2 = stream(1, "x").random(5)
    b = stream(1, "y").random(5)
    assert np.array_equal(a1, a2)
    assert not np.array_equal(a1, b)


def test_world_deterministic(cfg: ScenarioConfig) -> None:
    w1, w2 = make_world(cfg), make_world(cfg)
    for f in ("dt_underlying_kw", "season_total_kw", "exo_outage", "comm_ok", "u_compliance", "temp_fc"):
        assert np.array_equal(getattr(w1, f), getattr(w2, f)), f
    assert w1.pop.hh_id == w2.pop.hh_id
    w3 = make_world(cfg.model_copy(update={"seed": cfg.seed + 1}))
    assert not np.array_equal(w1.season_total_kw, w3.season_total_kw)


def test_population_constraints(cfg: ScenarioConfig, world) -> None:  # type: ignore[no-untyped-def]
    p = world.pop
    assert np.all(~p.participant | p.has_inverter), "participants must own an inverter"
    ep23 = (p.mechanism == 1) | (p.mechanism == 2)
    assert np.all(~ep23 | p.plug_connected), "EP-2/EP-3 require a plug-connected inverter input"
    assert np.all((p.mechanism >= 0) == p.participant)
    assert np.all(p.nominal_kwh[~p.has_inverter] == 0)
    assert len(set(p.hh_id)) == p.n and all(i.startswith("hh_") and len(i) == 11 for i in p.hh_id)


def test_demand_backed_within_total(world) -> None:  # type: ignore[no-untyped-def]
    assert np.all(world.season_backed_kw <= world.season_total_kw + 1e-12)
    assert np.all(world.season_backed_kw[:, ~world.pop.has_inverter, :] == 0)
    assert np.all(world.season_total_kw > 0)


def test_participation_change_does_not_change_demand(cfg: ScenarioConfig) -> None:
    """Forecast cache relies on this: consent/mechanism draws must not perturb demand."""
    other = cfg.model_copy(update={"fleet": cfg.fleet.model_copy(update={"participation_rate": 0.2})})
    assert np.array_equal(make_population(cfg).segment, make_population(other).segment)
    assert np.array_equal(make_world(cfg).dt_underlying_kw, make_world(other).dt_underlying_kw)
