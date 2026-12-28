"""The money adds up to the paisa for every party, on every price set, in every place that shows it."""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from urjasetu.vpp.api import app
from urjasetu.vpp.ops import accounts
from urjasetu.vpp.service import Demo
from urjasetu.vpp.settlement import PRICE_BOOKS, PriceBook

D = lambda x: Decimal(str(x))  # noqa: E731


def settled(d: Demo, book: str = "base", custom: PriceBook | None = None) -> dict[str, Any]:
    if d.event is None:
        d.create()
        d.notify()
        d.dispatch()
    d.settle(book, custom)
    return d.settlement_view()


def adds_up(s: dict[str, Any]) -> None:
    a, rows = s["accounts"], s["rows"]
    amounts = {x["key"]: x["amounts"] for x in a["lines"]}
    for party, net in a["net"].items():
        assert sum(D(x[party]) for x in amounts.values() if party in x) == D(net), party
    assert D(a["net"]["operator"]) + D(a["net"]["households"]) == D(a["net"]["combined"])
    assert a["check"]["equal"] is True
    for r in rows:
        assert D(r["credit_inr"]) - D(r["extra_bill_inr"]) - D(r["wear_inr"]) == D(r["household_net_inr"])
    for column, line, sign in (("credit_inr", "credits", 1), ("extra_bill_inr", "bills", -1), ("wear_inr", "wear", -1)):
        assert sign * sum(D(r[column]) for r in rows) == D(amounts[line]["households"]), column
    assert sum(D(r["household_net_inr"]) for r in rows) == D(a["net"]["households"])


def test_operator_and_households_add_to_the_combined_net(engine: Demo):
    """The finding: −130.20 and +45.22 were shown next to −73.14, and 11.84 was nowhere. It is the bill homes pay."""
    s = settled(engine)
    adds_up(s)
    raw = engine.event.settlement["value"]  # type: ignore[index,union-attr]
    gap = raw["whole_system_net_inr"] - raw["operator_net_inr"] - raw["household_net_inr"]
    assert gap == pytest.approx(raw["household_extra_bill_inr"], abs=1e-9)
    assert gap == pytest.approx(11.84, abs=0.005)
    a = s["accounts"]
    assert a["net"]["combined"] == pytest.approx(raw["whole_system_net_inr"], abs=0.05)  # it was right all along
    assert a["operator_without_bills"] == pytest.approx(raw["operator_net_inr"], abs=0.01)
    assert D(a["net"]["operator"]) - D(a["operator_without_bills"]) == D(11.85)


def test_transfers_cancel_and_nothing_is_counted_twice(engine: Demo):
    a = settled(engine)["accounts"]
    kinds = {x["key"]: (x["kind"], set(x["amounts"])) for x in a["lines"]}
    assert len(kinds) == len(a["lines"])  # one line per item
    for key in ("credits", "bills"):
        kind, parties = kinds[key]
        x = next(x["amounts"] for x in a["lines"] if x["key"] == key)
        assert kind == "transfer" and parties == {"operator", "households"}
        assert D(x["operator"]) + D(x["households"]) == 0
    # Each outside cost sits with exactly one party, and once in the combined account.
    owner = {"avoided": "operator", "refill": "operator", "messages": "operator", "wear": "households"}
    for key, party in owner.items():
        kind, parties = kinds[key]
        x = next(x["amounts"] for x in a["lines"] if x["key"] == key)
        assert kind == "outside" and parties == {party, "combined"} and x[party] == x["combined"]


@pytest.mark.parametrize("scenario", ["n40", "n400"])
@pytest.mark.parametrize("book", ["low", "base", "high"])
def test_every_price_set_adds_up_with_few_homes_and_with_many(scenario, book):
    adds_up(settled(Demo(scenario, 2026, grid_check=scenario != "n40"), book))


@pytest.mark.parametrize("odd", [6.333, 7.777, 9.995])
def test_awkward_prices_add_up_too(engine: Demo, odd):
    book = PRICE_BOOKS["base"].model_copy(update={"evening_inr_per_kwh": odd, "retail_inr_per_kwh": odd / 1.1})
    adds_up(settled(engine, custom=book))


@pytest.mark.parametrize(
    ("missing", "unknown"),
    [
        ("evening_inr_per_kwh", {"operator", "combined"}),
        ("recharge_inr_per_kwh", {"operator", "combined"}),
        ("delivery_loss", {"operator", "combined"}),
        ("retail_inr_per_kwh", {"operator", "households"}),
        ("credit_inr_per_event", {"operator", "households"}),
        ("credit_inr_per_kwh", {"operator", "households"}),
    ],
)
def test_a_missing_price_leaves_its_totals_missing_and_never_zero(engine: Demo, missing, unknown):
    a = settled(engine, custom=PRICE_BOOKS["base"].model_copy(update={missing: None}))["accounts"]
    assert {k for k, v in a["net"].items() if v is None} == unknown
    assert a["check"]["equal"] is None  # it cannot be checked, which is not the same as fine
    for line in a["lines"]:
        assert all(v is None or v != 0 or line["key"] == "messages" for v in line["amounts"].values()), line


def test_no_prices_at_all_give_no_totals_and_no_credit(engine: Demo):
    s = settled(engine, "none")
    assert set(s["accounts"]["net"].values()) == {None}
    ran = [r for r in s["rows"] if r["delivered_kwh"] > 0]
    assert ran and all(r["credit_inr"] is None and r["household_net_inr"] is None for r in ran)


@pytest.mark.parametrize(
    ("x", "want"),
    [(1.005, "1.01"), (-1.005, "-1.01"), (2.675, "2.68"), (0.004999, "0.00"), (-0.001, "0.00"), (None, None)],
)
def test_rounding_is_decimal_and_goes_away_from_zero(x, want):
    got = accounts.paise(x)
    assert (None if got is None else str(got)) == want


def test_a_total_is_never_rounded_again():
    assert accounts.total([accounts.paise(0.005)] * 3) == Decimal("0.03")  # not 0.02, which is 0.015 rounded once
    assert accounts.total([]) == 0 and accounts.total([Decimal(1), None]) is None


def test_site_report_csv_and_message_show_the_same_amounts():
    c = TestClient(app, headers={"X-Demo-Session": "money"})
    c.post("/reset", json={"seed": 2026})
    for path in ("/event", "/event/notify", "/event/dispatch"):
        assert c.post(path, json={}).status_code < 300
    for book in ("base", "high", "low"):
        shown = c.post("/event/settle", json={"price_book": book}).json()["data"]
        adds_up(shown)
        report = c.get("/event/report").json()["data"]["settlement"]
        assert report["accounts"] == shown["accounts"] and report["rows"] == shown["rows"]
        assert set(report["value"]) == {"price_book", "status"}  # no second, unrounded figure to disagree with
        text = c.get("/event/report.csv").text
        rows = list(csv.DictReader(io.StringIO("\n".join(x for x in text.splitlines() if not x.startswith("#")))))
        for a, b in zip(rows, shown["rows"], strict=True):
            for k in ("credit_inr", "extra_bill_inr", "wear_inr", "household_net_inr"):
                assert a[k] == f"{b[k]:.2f}"
        for party, net in shown["accounts"]["net"].items():
            assert f"# {party} net: {net:.2f}" in text
    # The closing message is written again for every price set, and quotes the same credit to the paisa.
    c.post("/event/settle", json={"price_book": "base"})
    credit = {r["household_id"]: r["credit_inr"] for r in c.get("/event/settlement").json()["data"]["rows"]}
    thanks = [m for m in c.get("/event/messages").json()["data"]["messages"] if "₹" in m["text"]]
    assert thanks
    for m in thanks:
        assert f"₹{credit[m['household_id']]:.2f}" in m["text"]


def test_resources_follow_the_energy(engine: Demo):
    s = settled(engine)
    r, e = s["accounts"]["resources"], s["energy"]
    assert r["refill_kwh"] - r["evening_kwh_off_the_grid"] == pytest.approx(r["extra_kwh"])
    assert r["extra_kwh"] == pytest.approx(e["loss_kwh"]) and r["extra_kwh"] > 0


# --- found by the independent accounting review of 27 December 2026 ----------------------------------------------------


@pytest.mark.parametrize("scenario,seed", [("n40", 987002), ("n40", 987071), ("n400", 987071)])
def test_the_audit_trail_carries_the_same_credit_as_the_accounts(scenario: str, seed: int):
    """It used to round the unrounded sum, which gave 42.22 next to the 42.23 of the accounts on seed 987002."""
    d = Demo(scenario, seed)
    a = settled(d)["accounts"]
    credits = next(x["amounts"]["households"] for x in a["lines"] if x["key"] == "credits")
    entry = [e for e in d.report()["audit"]["entries"] if e["action"] == "settlement calculated"][-1]["detail"]
    assert entry["credits_inr"] == credits and entry["combined_net_inr"] == a["net"]["combined"]
    raw = d.event.settlement["value"]["credits_inr"]  # type: ignore[index,union-attr]
    if seed == 987002:
        assert D(entry["credits_inr"]) == D("42.23") != D(round(raw, 2))


def test_a_settlement_is_only_illustrative_when_every_total_is_known():
    d = Demo("n40", 987071)
    s = settled(d, custom=PriceBook(name="No refill price", recharge_inr_per_kwh=None))
    assert s["accounts"]["net"]["combined"] is None and s["accounts"]["net"]["operator"] is None
    assert s["accounts"]["status"] == s["value"]["status"] == "awaiting input"
    assert settled(d)["accounts"]["status"] == "illustrative"


def test_the_download_says_what_the_accounts_leave_out():
    c = TestClient(app, headers={"X-Demo-Session": "boundary"})
    for path in ("/event", "/event/notify", "/event/dispatch", "/event/settle"):
        assert c.post(path, json={}).status_code < 300
    said = c.get("/event/report").json()["data"]["settlement"]["accounts"]
    assert said["boundary"] == accounts.BOUNDARY and "equipment" in said["boundary"] and "staff" in said["boundary"]
    assert f"# {accounts.BOUNDARY}\n" in c.get("/event/report.csv").text
    # Two prices are fixed in code, so they are named next to the price set.
    assert {x["key"] for x in said["other_prices"]} == {"messages", "wear"}
    assert "₹2.00" in said["other_prices"][0]["value"] and "₹8,000" in said["other_prices"][1]["value"]


def test_the_closing_message_follows_the_prices():
    d = Demo("n40", 987071)
    first = settled(d)["rows"]
    paid = next(r for r in first if r["delivered_kwh"] > 0)
    texts = lambda: [m["text"] for m in d.messages_view()["messages"] if "₹" in m["text"]]  # noqa: E731
    before = texts()
    assert len(before) == 1 and f"₹{paid['credit_inr']:.2f}" in before[0]
    settled(d, custom=PriceBook(name="Higher credit", credit_inr_per_event=20.0))
    after = texts()
    assert len(after) == 1 and f"₹{paid['credit_inr'] + 10:.2f}" in after[0]


@pytest.mark.parametrize("seed,asked,said", [(987116, 0, "Nobody was asked, so no money moved."), (987114, 1, "lost")])
def test_an_evening_without_a_start_is_not_blamed_on_the_refill(seed: int, asked: int, said: str):
    d = Demo("n40", seed)
    s = settled(d)
    assert (len(s["rows"]) > 0) is bool(asked) and s["participation"]["started"] == 0
    told = d.lessons_view()
    assert any(said in x for x in told["did_not"])
    assert not any("made ₹0.00" in x for x in told["worked"])


def test_the_yearly_payment_says_which_test_it_comes_from():
    basis = Demo().economics_view()["basis"]
    assert "before the grid check was added" in basis and "probably higher" in basis
