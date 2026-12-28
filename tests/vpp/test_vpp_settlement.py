"""Settlement and economics: units, missing prices, credits, reconciliation, and results that do not flatter."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from urjasetu.vpp.economics import MONITOR, PLUG, SEASON, TIERS, YEARLY, annuity, programme
from urjasetu.vpp.service import Demo
from urjasetu.vpp.settlement import PRICE_BOOKS, PriceBook, add, mul

RESULTS = Path(__file__).parents[2] / "docs" / "vpp" / "results"


@pytest.fixture(params=[True, False], ids=["product", "engine alone"])
def demo(request) -> Demo:
    """The physics and the money have to hold with the grid check and without it."""
    return Demo("n40", 2026, grid_check=request.param)


def test_missing_is_never_zero():
    assert mul(2.0, None) is None and add(1.0, None) is None
    assert mul(2.0, 3.0) == 6.0 and add(1.0, 2.0) == 3.0 and add() == 0.0


def test_without_prices_the_money_is_awaiting_input_and_the_energy_is_still_there(demo: Demo):
    demo.create()
    demo.notify()
    demo.dispatch()
    s = demo.settle("none").settlement
    assert s is not None
    v = s["value"]
    assert v["status"] == "awaiting input"
    for key in (
        "avoided_evening_inr",
        "refill_cost_inr",
        "operator_net_inr",
        "household_net_inr",
        "whole_system_net_inr",
    ):
        assert v[key] is None, key
    assert s["energy"]["delivered_kwh"] > 0


def test_one_missing_price_blanks_only_what_depends_on_it(finished: Demo):
    book = PriceBook(name="No evening price", evening_inr_per_kwh=None)
    v = finished.settle(custom=book).settlement["value"]  # type: ignore[index]
    assert v["avoided_evening_inr"] is None and v["operator_net_inr"] is None
    assert v["credits_inr"] is not None and v["household_net_inr"] is not None


def test_rows_add_up_to_the_totals(finished: Demo):
    s = finished.event.settlement  # type: ignore[union-attr]
    assert s is not None
    rows, e, v, p = s["rows"], s["energy"], s["value"], s["participation"]
    for total, col in (
        ("delivered_kwh", "delivered_kwh"),
        ("battery_kwh", "battery_kwh"),
        ("recharge_kwh", "recharge_kwh"),
        ("measured_kwh", "measured_kwh"),
    ):
        assert e[total] == pytest.approx(sum(r[col] for r in rows))
    assert v["credits_inr"] == pytest.approx(sum(r["credit_inr"] for r in rows))
    assert v["wear_inr"] == pytest.approx(sum(r["wear_inr"] for r in rows))
    assert p["asked"] == len(rows) == p["accepted"] + p["declined"] + p["no_answer"]
    assert p["accepted"] == p["started"] + p["refused_at_start"] + p["failed"] + (
        p["stopped"] if not p["started"] else 0
    )
    assert e["loss_kwh"] == pytest.approx(e["recharge_kwh"] - e["delivered_kwh"] - e["overrun_kwh"])


def test_settlement_agrees_with_the_simulation(finished: Demo):
    ev = finished.event
    assert ev is not None and ev.settlement is not None and ev.metrics is not None
    e, m = ev.settlement["energy"], ev.metrics
    assert e["delivered_kwh"] == pytest.approx(m["delivered_kwh"])  # one figure for "delivered" everywhere
    assert e["overrun_kwh"] == pytest.approx(m["late_kwh"])
    assert e["recharge_kwh"] == pytest.approx(m["recharge_total_kwh"], rel=1e-6)
    assert e["dispatched_kwh"] <= e["planned_kwh"] + 1e-9


def test_a_home_that_did_not_take_part_gets_nothing_and_pays_nothing(engine: Demo):
    engine.create()
    engine.notify()
    engine.dispatch()
    rows = engine.settle().settlement["rows"]  # type: ignore[index]
    idle = [r for r in rows if r["delivered_kwh"] == 0]
    assert idle
    for r in idle:
        assert r["credit_inr"] == 0 and r["wear_inr"] == 0 and r["payable_kwh"] == 0


def test_credits_are_capped_at_120_percent_of_the_plan(finished: Demo):
    for r in finished.event.settlement["rows"]:  # type: ignore[index,union-attr]
        assert r["payable_kwh"] <= 1.2 * r["planned_kwh"] + 1e-9


def test_changing_prices_changes_money_only(finished: Demo):
    ev = finished.event
    assert ev is not None and ev.settlement is not None
    before = ev.settlement
    after = finished.settle("high").settlement
    assert after is not None
    assert after["energy"] == before["energy"]
    assert after["value"]["avoided_evening_inr"] > before["value"]["avoided_evening_inr"]
    assert set(PRICE_BOOKS) == {"low", "base", "high", "none"}


def test_energy_alone_does_not_pay_and_the_product_says_so():
    p = programme()
    for tier in p["tiers"].values():
        for case in tier["cases"].values():
            assert case["net_without_capacity_inr_year"] < 0
            assert case["break_even_capacity_inr_per_kw_year"] > 0


def test_a_capacity_payment_at_break_even_gives_zero():
    base = programme()["tiers"]["maker"]["cases"]["base"]
    at = programme(capacity_inr_per_kw_year=base["break_even_capacity_inr_per_kw_year"])
    assert at["tiers"]["maker"]["cases"]["base"]["net_with_capacity_inr_year"] == pytest.approx(0, abs=1e-6)


def test_the_cost_uses_the_published_season_averages():
    """One lucky evening must not set the price. The averages come from the one-time experiment and must match it."""
    x = json.loads((RESULTS / "benchmark_confirmatory.json").read_text(encoding="utf-8"))["summary"]["faults"]
    x = x["forecast_rebound"]
    pairs = {
        "kw_per_home": x["kw_per_home_event"],
        "kwh_per_event": x["kwh_per_home_event"],
        "recharge_per_kwh": x["recharge_per_delivered"],
        "recharge_evening_share": x["recharge_before_23_share"],
        "wear_inr_per_kwh": x["wear_inr_per_kwh"],
        "response": x["started"] / x["asked"],
        "ready_share": x["eligible_share_of_ever_eligible"],
        "qualify_share": x["ever_eligible_share_of_enrolled"],
    }
    for name, value in pairs.items():
        assert getattr(SEASON, name) == pytest.approx(value, rel=0.01), name


def test_a_dependable_kilowatt_counts_homes_that_cannot_help_today():
    """Green-team work, own finding: cost was counted for every fitted home, but power only for homes that were asked."""
    i = programme()["inputs"]
    assert i["dependable_kw_per_fitted_home"] == pytest.approx(
        SEASON.kw_per_home * SEASON.ready_share * SEASON.response
    )
    assert i["fitted_homes_per_kw"] > 1 / SEASON.kw_per_home
    assert i["enrolled_homes_per_kw"] > i["fitted_homes_per_kw"]


def test_every_cost_line_is_ordered_and_says_where_it_comes_from():
    for line in (*PLUG, *MONITOR, *YEARLY):
        assert line.low <= line.base <= line.high
        assert line.basis in ("SOURCED", "DERIVED", "ASSUMED")
        assert line.basis == "ASSUMED" or line.source


def test_the_round_one_hardware_price_is_checked_not_repeated():
    c = programme()["deck_claim"]
    assert "900" in str(c) and "1,200" in str(c)
    assert TIERS["phone"]["usable_today"] is False and TIERS["plug"]["usable_today"] is False


def test_the_yearly_cost_uses_a_standard_annuity():
    assert annuity(0.10, 5) == pytest.approx(0.2638, abs=1e-4)


def test_a_refill_before_2300_is_priced_as_evening_power(finished: Demo):
    """Engineering review, finding 5: pricing the whole refill at the night price flattered the result."""
    ev = finished.event
    assert ev is not None and ev.settlement is not None
    e, v = ev.settlement["energy"], ev.settlement["value"]
    assert 0 < e["recharge_evening_kwh"] < e["recharge_kwh"]
    book, up = v["price_book"], 1 / 0.85
    night = e["recharge_kwh"] - e["recharge_evening_kwh"]
    want = (e["recharge_evening_kwh"] * book["evening_inr_per_kwh"] + night * book["recharge_inr_per_kwh"]) * up
    assert v["refill_cost_inr"] == pytest.approx(want)
    assert v["refill_cost_inr"] > e["recharge_kwh"] * book["recharge_inr_per_kwh"] * up


def test_export_is_measured_and_is_zero(finished: Demo):
    ev = finished.event
    assert ev is not None and ev.settlement is not None and ev.metrics is not None
    assert ev.settlement["energy"]["exported_kwh"] == 0 and ev.metrics["export_kwh"] == 0
    # The measurement must be able to find export, or zero would mean nothing.
    from urjasetu.vpp.metrics import compare

    assert ev.base is not None and ev.result is not None
    ev.result.home_import[0, 76] -= 1.0
    assert compare(finished.setting.world, ev.base, ev.result, ev.plan.window)["export_kwh"] > 0


def test_the_smart_meter_method_uses_what_the_meters_recorded(finished: Demo):
    """Recharging and power cuts are in the metered days, so the method's real weakness shows."""
    s = finished.setting
    assert s.imports.shape == (s.today, s.world.fleet.n, 96)
    assert not np.allclose(s.imports, s.world.total[: s.today])
