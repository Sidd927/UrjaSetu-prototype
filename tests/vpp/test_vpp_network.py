"""Power flow and scale: the network moves the right way and the larger scenarios keep every limit."""

from __future__ import annotations

import json

import pytest

from urjasetu.vpp.service import Demo, scale_table


@pytest.fixture(scope="module", params=["n40", "n400"])
def network(request):
    d = Demo(request.param, 2026, grid_check=False)
    d.create()
    d.notify()
    d.dispatch()
    return d.network_view()


def test_less_import_means_less_loading_and_less_loss(network):
    row = next(r for r in network["rows"] if r["moment"] == "largest reduction")
    assert row["load_kw_with"] < row["load_kw_without"]
    assert row["loading_with"] < row["loading_without"]
    assert row["losses_kw_with"] < row["losses_kw_without"]
    # Homes sit on different phases. Taking load off one phase can move the neutral and lower another phase a little, so
    # "no lower voltage anywhere" would be a false claim. The change has to stay small.
    assert row["lowest_v_with"] >= row["lowest_v_without"] - 1.0


def test_the_rebound_is_shown_and_makes_things_worse(network):
    row = next(r for r in network["rows"] if r["moment"] == "largest rebound")
    assert row["load_kw_with"] > row["load_kw_without"]
    assert row["losses_kw_with"] > row["losses_kw_without"]


def test_time_over_the_rating_is_counted_on_the_busiest_phase():
    """Adding the three phases together hides the busiest one: the event shortens one figure and lengthens the other.

    This is the finding behind the grid check (tests/vpp/test_vpp_grid.py). The engine alone still shows it."""
    d = Demo("n40", 2026, grid_check=False)
    d.create()
    d.notify()
    d.dispatch()
    p, m = d.network_view()["busiest_phase"], d.event.metrics  # type: ignore[union-attr]
    assert m is not None
    assert p["minutes_over_without"] > m["overload_minutes_without"]
    assert (
        p["minutes_over_with"] >= p["minutes_over_without"]
        and m["overload_minutes_with"] < m["overload_minutes_without"]
    )
    assert len(p["times"]) == len(p["with"]) == 28


@pytest.mark.parametrize("scenario", ["n40", "n400"])
@pytest.mark.parametrize("check", [True, False])
def test_an_evening_in_which_nobody_takes_part_still_has_a_network_result(scenario, check):
    """Found while running new seeds: with no reduction anywhere, the page asked for a time before 17:00 and crashed."""
    d = Demo(scenario, 2026, grid_check=check)
    d.create()
    d.notify()
    assert d.event is not None
    for home, reply in d.event.replies.items():
        if reply == "accepted":
            d.set_reply(home, "declined")
    d.dispatch()
    assert [r["moment"] for r in d.network_view()["rows"]] == ["evening peak without the event"]


def test_the_network_says_it_is_assumed(network):
    assert "ASSUMED" in network["evidence"] and network["assumptions"]
    json.dumps(network, allow_nan=False)


def test_three_sizes_keep_the_limits_and_report_their_speed():
    rows = {r["key"]: r for r in scale_table()}
    assert {k: r["homes"] for k, r in rows.items()} == {"n40": 40, "n400": 400, "n2000": 2000}
    for r in rows.values():
        assert r["needed"] and r["asked"] <= r["eligible"] <= r["enrolled"] <= r["homes"]
        assert r["took_part"] <= r["asked"]
        assert 0 < r["delivered_kwh"] <= r["feasible_kwh"] * 1.2
        assert r["peak_cut_share"] < 0.10  # a small effect, and the product must not suggest otherwise
        assert r["loss_kwh"] > 0
    assert rows["n2000"]["plan_and_run_s"] < 30
