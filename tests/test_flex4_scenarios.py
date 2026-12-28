"""Section 13 scenario suite (flex-4.0, SIMULATED): what must and must not happen for six designed DTs.

S1 low renewable output with local stress; S2 low renewable output without local stress; S3 local stress outside the
gap windows; S4 daytime solar; S5 combined roster restoration and surge; S6 high missingness on a vulnerable DT.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from urjasetu.flex4.config import ActionConfig, DataConfig, TruthConfig, UrjaConfig
from urjasetu.flex4.data import observe
from urjasetu.flex4.protection import run_truth
from urjasetu.flex4.ranking import score_q, score_s, urja_ranking
from urjasetu.flex4.scenarios import SCENARIOS, scenario_world

ACFG = ActionConfig(k=4)


@pytest.fixture(scope="module")
def sc() -> dict[str, Any]:
    sw = scenario_world()
    w = sw.world
    truth = run_truth(w, TruthConfig())
    obs = observe(w, truth, DataConfig("D0"))
    _, um = urja_ranking(w, obs, UrjaConfig(), ACFG)
    _, ua = urja_ranking(w, obs, UrjaConfig(allhours=True), ACFG, name="U-allhours")
    return {"w": w, "dts": sw.dts, "truth": truth, "obs": obs, "u": um, "ua": ua}


def _hours(truth: Any, i: int, hist: bool = True) -> set[int]:
    events = truth.hist.events if hist else []
    return {(t % 96) // 4 for (d, _p, _c, t) in events if d == i}


def test_the_background_dts_cannot_interfere(sc: dict[str, Any]) -> None:
    w, truth = sc["w"], sc["truth"]
    others = [i for i in range(w.n) if i not in sc["dts"].values()]
    assert not truth.horizon.y_any[others].any() and not any(e[0] in others for e in truth.hist.events)
    assert w.shed[w.exempt_feeder].sum() == 0 and w.shed[1 - w.exempt_feeder].sum() > 0
    assert set(SCENARIOS) == {"S1", "S2", "S3", "S4", "S5", "S6"}


def test_s1_low_re_with_local_stress_is_flagged(sc: dict[str, Any]) -> None:
    i, b, u = sc["dts"]["S1"], sc["truth"].horizon, sc["u"]
    assert b.y_gap[i] and b.cih_gap[i] > 0
    assert _hours(sc["truth"], i) <= set(range(17, 24))         # the evening peak, inside the gap windows
    assert u.p_event[i] >= 0.5
    codes = {r.split(":")[0] for r in u.reasons[i]}
    assert "CIRCUIT_NEAR_SETTING" in codes or "UNEVEN_CIRCUITS" in codes


def test_s2_a_system_gap_alone_never_flags_a_dt(sc: dict[str, Any]) -> None:
    i, w, b, u = sc["dts"]["S2"], sc["w"], sc["truth"].horizon, sc["u"]
    assert w.gap.any()                                          # the system gap is there
    assert not b.y_any[i] and b.cih_all[i] == 0.0
    assert u.p_event[i] == 0.0 and u.consequence[i] == 0.0
    codes = {r.split(":")[0] for r in u.reasons[i]}
    assert not codes & {"CIRCUIT_NEAR_SETTING", "DT_NEAR_RATING", "PHASE_IMBALANCE", "GAP_COINCIDENT_PEAK"}
    assert u.decisions[i].kind == "watch"


def test_s3_local_stress_outside_the_gap_windows(sc: dict[str, Any]) -> None:
    i, b, u, ua = sc["dts"]["S3"], sc["truth"].horizon, sc["u"], sc["ua"]
    assert b.y_any[i] and b.cih_all[i] > 0
    assert b.cih_gap[i] < 0.25 * b.cih_all[i]                   # most of its interruption is outside W_ext
    assert any(10 <= h <= 15 for h in _hours(sc["truth"], i))   # solar-hours peak
    assert u.p_event[i] <= ua.p_any[i]                          # gap conditioning lowers its gap-window risk


def test_s4_daytime_solar_masks_midday_but_not_the_evening(sc: dict[str, Any]) -> None:
    i, w = sc["dts"]["S4"], sc["w"]
    assert w.pv_kwp[i] == 35.0
    d = w.demand[i].sum(axis=1)                                 # (3, T): phase current magnitude
    blk = np.arange(w.T) % 96
    midday = float(d[:, (blk >= 44) & (blk < 56)].mean())
    evening = float(d[:, (blk >= 80) & (blk < 88)].mean())
    assert midday < 0.5 * evening
    hours = _hours(sc["truth"], i)
    assert hours and min(hours) >= 17                           # stress only after sunset


def test_s5_roster_restoration_events_count_in_the_gap_window() -> None:
    sw = scenario_world()
    w = sw.world
    i = sw.dts["S5"]
    truth = run_truth(w, TruthConfig(surge="high"))
    f = int(w.feeder[i])
    assert f != w.exempt_feeder
    ends = [t for t in range(1, w.T) if w.shed[f, t - 1] and not w.shed[f, t]]
    after = {t for e in ends for t in range(e, e + 12)}
    ev = [t for (d, _p, _c, t) in truth.hist.events if d == i]
    assert ev and sum(t in after for t in ev) >= 0.5 * len(ev)  # most trips follow a roster restoration
    assert truth.horizon.cih_gap[i] > 0.0 and truth.horizon.cih_gap[i] >= 0.8 * truth.horizon.cih_all[i]
    none = run_truth(w, TruthConfig(surge="none"))
    assert none.horizon.n_events[i] < truth.horizon.n_events[i]  # the surge drives them
    obs = observe(w, truth, DataConfig("D0"))
    _, um = urja_ranking(w, obs, UrjaConfig(), ACFG)
    _, ua = urja_ranking(w, obs, UrjaConfig(allhours=True), ACFG, name="U-allhours")
    assert um.p_event[i] > ua.p_any[i]                          # roster and surge awareness is what finds it
    assert any(r.startswith("RESTORATION_SURGE_EXPOSURE") for r in um.reasons[i])


def test_s6_high_missingness_lowers_confidence_and_says_why(sc: dict[str, Any]) -> None:
    w, truth = sc["w"], sc["truth"]
    i = sc["dts"]["S6"]
    obs = observe(w, truth, DataConfig("D6"))
    miss = np.repeat(obs.meter_missing[i][None, :], 3, axis=0) | obs.supply_off[i]
    assert np.isnan(obs.meter[i][miss]).all() and not np.isnan(obs.meter[i][~miss]).any()
    _, um = urja_ranking(w, obs, UrjaConfig(), ACFG)
    assert um.confidence[i] < 2
    assert any(r.startswith(("DATA_GAPS", "NO_DT_METER")) for r in um.reasons[i])
    assert sc["truth"].horizon.y_gap[i]                         # it is still a vulnerable DT
    vs = obs.valid_share(28)
    q, _ = score_q(w, obs)
    s = score_s(w, obs)
    poor = obs.metered & (vs < 0.5)
    np.testing.assert_allclose(s[poor], q[poor])                # simple rules never use too little data
