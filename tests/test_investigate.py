"""Reliability investigation workbench (inv-1.0): fixture, minute classes, episodes, quality, point-in-time cut, the
event-history queue, abstention, the same-budget comparison, and the /api/investigate contract. SYNTHETIC only."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from urjasetu.di.esmi import sniff
from urjasetu.investigate import api as inv_api
from urjasetu.investigate import prioritise as pr
from urjasetu.investigate.engine import (
    LOW,
    NO_SUPPLY,
    NORMAL,
    SUSPECT,
    UNKNOWN,
    classify,
    episodes,
    load_esmi_layout,
)
from urjasetu.investigate.fixture import N_DAYS, PERIOD_START, PROFILES, build_fixture
from urjasetu.investigate.service import (
    LABEL,
    NEVER_CLAIMED,
    Workbench,
    code_fingerprint,
    product_decision,
    research_reference,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DATA_SHA256 = "eb2d04f27c16"  # first 12 hex of the seeded fixture; a change here is a change to the demo


@pytest.fixture(scope="module")
def wb() -> Workbench:
    return Workbench()


@pytest.fixture()
def client(wb: Workbench) -> Iterator[TestClient]:
    inv_api._wb = wb
    inv_api._meta = None
    wb.reset()
    yield TestClient(inv_api.app)
    wb.reset()


def kinds(v: list[float]) -> list[tuple[str, int, str]]:
    return [(e["kind"], e["minutes"], e["confidence"]) for e in episodes(np.array(v, float))]


# ------------------------------------------------------------------------------------------- fixture and layout

def test_fixture_is_deterministic_and_pinned() -> None:
    a, b = build_fixture(), build_fixture()
    assert a.data_csv == b.data_csv and a.locations_csv == b.locations_csv
    assert a.data_sha256.startswith(FIXTURE_DATA_SHA256)
    assert build_fixture(seed=1).data_sha256 != a.data_sha256


def test_fixture_is_visibly_synthetic_and_outside_the_esmi_period() -> None:
    fx = build_fixture()
    assert all(p.name.startswith("SYN Site ") for p in PROFILES)
    assert PERIOD_START.year == 2025                     # ESMI covers 2014-2019
    assert "Synthetic State" in fx.locations_csv and "Synthetic District" in fx.locations_csv
    assert "SYNTHETIC" in LABEL


def test_fixture_files_sniff_as_the_esmi_layout(tmp_path: Path) -> None:
    fx = build_fixture()
    (tmp_path / "data.csv").write_text(fx.data_csv)
    (tmp_path / "locations.csv").write_text(fx.locations_csv)
    assert sniff(tmp_path / "data.csv") == ("data", ",")
    assert sniff(tmp_path / "locations.csv") == ("locations", ",")


def test_loader_refuses_another_layout() -> None:
    fx = build_fixture()
    with pytest.raises(ValueError, match="minute-wise layout"):
        load_esmi_layout("a,b,c\n1,2,3\n", fx.locations_csv, PERIOD_START, N_DAYS)
    with pytest.raises(ValueError, match="locations layout"):
        load_esmi_layout(fx.data_csv, "x,y\n", PERIOD_START, N_DAYS)


def test_loader_counts_every_data_problem(wb: Workbench) -> None:
    st = wb.loaded.stats
    assert wb.loaded.file_stats["bad_time_rows"] == 12 and st["syn-site-16"]["bad_time_rows"] == 12
    assert st["syn-site-09"]["duplicate_rows"] == 6 and st["syn-site-09"]["conflict_hours"] == 4
    assert st["syn-site-13"]["implausible_min"] > 0
    assert np.nanmax(wb.loaded.minutes["syn-site-13"]) <= 400   # implausible readings became unknown
    assert 60 <= st["syn-site-06"]["offline_marked_hours"] <= 72     # three days, less dropped hours
    assert wb.loaded.locations["syn-site-06"].listed_offline


def test_conflicting_hours_become_unknown_not_one_of_the_two_readings() -> None:
    hdr = "Location name,Date,Hour," + ",".join(f"Min {i}" for i in range(60))
    a = "X,02-06-2025,5," + ",".join(["230"] * 60)
    b = "X,02-06-2025,5," + ",".join(["0"] * 60)
    locs = "Location name,From date,To date,District,State,Category,Connection type\nX,02-06-2025,02-06-2025,d,s,c,t\n"
    ld = load_esmi_layout("\n".join([hdr, a, b]) + "\n", locs, PERIOD_START, 1)
    assert np.isnan(ld.minutes["x"][300:360]).all() and ld.stats["x"]["conflict_hours"] == 1
    ld2 = load_esmi_layout("\n".join([hdr, a, a]) + "\n", locs, PERIOD_START, 1)
    assert (ld2.minutes["x"][300:360] == 230).all() and ld2.stats["x"]["duplicate_rows"] == 1


# ------------------------------------------------------------------------------------------- minute classes, episodes

def test_minute_class_boundaries_follow_the_registered_thresholds() -> None:
    c = classify(np.array([0, 130, 130.9, 131, 204, 205, 260, np.nan]))
    assert c.tolist() == [NO_SUPPLY, NO_SUPPLY, NO_SUPPLY, LOW, LOW, NORMAL, NORMAL, UNKNOWN]


def test_missing_is_never_an_outage() -> None:
    assert kinds([np.nan] * 500) == []
    assert kinds([230] * 10 + [np.nan] * 200 + [230] * 10) == []


@pytest.mark.parametrize(("series", "expected"), [
    ([230] * 10 + [0] * 20 + [230] * 10, [("SUSTAINED", 20, "complete")]),
    ([230] * 5 + [0] * 5 + [230] * 5, [("BRIEF", 5, "complete")]),
    ([230] * 5 + [0] + [230] * 5, [("DROPOUT", 1, "complete")]),
    ([np.nan] * 3 + [0] * 5 + [230] * 5, [("AMBIGUOUS", 5, "ambiguous")]),
    ([230] * 5 + [0] * 5 + [np.nan] * 3, [("AMBIGUOUS", 5, "ambiguous")]),
    ([230] * 5 + [0] * 20 + [np.nan], [("SUSTAINED", 20, "lower bound")]),
    ([230] * 5 + [0] * 20, [("SUSTAINED", 20, "lower bound")]),          # the series end is not an observed end
    ([230] + [0] * 8 + [np.nan] + [0] * 8 + [230], [("SUSTAINED", 17, "complete")]),     # one blank minute bridged
    ([230] + [0] * 8 + [np.nan] * 3 + [0] * 8 + [230], [("AMBIGUOUS", 8, "ambiguous"), ("AMBIGUOUS", 8, "ambiguous")]),
])
def test_episode_classification_is_ambiguity_aware(series: list[float], expected: list[tuple[str, int, str]]) -> None:
    assert kinds(series) == expected


def test_bridged_minutes_are_reported() -> None:
    e = episodes(np.array([230] + [0] * 8 + [np.nan] * 2 + [0] * 8 + [230], float))
    assert e[0]["bridged_min"] == 2 and e[0]["kind"] == "SUSTAINED"


def test_low_voltage_episode_needs_30_minutes() -> None:
    assert kinds([230] * 5 + [200] * 30 + [230] * 5) == [("LOW_VOLTAGE", 30, "complete")]
    assert kinds([230] * 5 + [200] * 29 + [230] * 5) == []


def test_stuck_sensor_minutes_are_suspect_and_open_an_interruption() -> None:
    v = np.array([0.0] * 20 + [228.0] * 600 + [230.0] * 5)
    c = classify(v)
    assert (c[20:620] == SUSPECT).all() and classify(np.array([228.0] * 599))[0] == NORMAL
    assert kinds(v.tolist()) == [("SUSTAINED", 20, "lower bound")]


# ------------------------------------------------------------------------------------------- point in time

def test_queue_ignores_every_minute_after_the_cut(wb: Workbench) -> None:
    rng = np.random.default_rng(7)
    for o in pr.as_of_options(wb.loaded):
        for lb in pr.LOOKBACKS:
            if lb > o["max_lookback"]:
                continue
            p = pr.Params(o["as_of"], lb, 3)
            base = pr.build_queue(wb.loaded, pr.snapshot(wb.loaded, o["cut_day"]), p)
            ld = load_esmi_layout(wb.fixture.data_csv, wb.fixture.locations_csv, PERIOD_START, N_DAYS)
            for v in ld.minutes.values():
                tail = v[o["cut_day"] * 1440:]
                tail[:] = rng.choice([0.0, np.nan, 228.0, 199.0], size=tail.shape)
            again = pr.build_queue(ld, pr.snapshot(ld, o["cut_day"]), p)
            assert json.dumps(again, sort_keys=True) == json.dumps(base, sort_keys=True)


def test_an_interruption_running_through_the_cut_is_open_at_the_cut(wb: Workbench) -> None:
    ld = load_esmi_layout(wb.fixture.data_csv, wb.fixture.locations_csv, PERIOD_START, N_DAYS)
    cut = 28
    v = ld.minutes["syn-site-01"]
    v[cut * 1440 - 10: cut * 1440 + 50] = 0.0               # 10 minutes before the cut, 50 after
    at_cut = [e for e in pr.snapshot(ld, cut).episodes["syn-site-01"] if e["end"] == cut * 1440]
    assert at_cut and at_cut[0]["kind"] == "AMBIGUOUS" and at_cut[0]["open_end"]
    later = [e for e in pr.snapshot(ld, cut + 1).episodes["syn-site-01"] if e["start"] == cut * 1440 - 10]
    assert later and later[0]["kind"] == "SUSTAINED"


def test_day_view_refuses_days_after_the_cut(wb: Workbench) -> None:
    p = pr.Params("2025-06-30", 28, 3)
    with pytest.raises(LookupError):
        wb.day("syn-site-01", "2025-06-30", p)
    assert len(wb.day("syn-site-01", "2025-06-29", p)["values"]) == 1440


# ------------------------------------------------------------------------------------------- queue

@pytest.fixture(scope="module")
def default_queue(wb: Workbench) -> dict[str, Any]:
    return wb.queue(pr.Params("2025-06-30", 28, 3))


def test_abstentions_name_their_reason_and_are_not_ranked(default_queue: dict[str, Any]) -> None:
    q = default_queue["queue"]
    held = {a["location"]: [x["code"] for x in a["abstentions"]] for a in q["abstentions"]}
    assert held == {"syn-site-06": ["A_OFFLINE_MARKED", "A_STALE"], "syn-site-07": ["A_STUCK_SENSOR"],
                    "syn-site-08": ["A_LOW_COVERAGE"], "syn-site-11": ["A_AMBIGUOUS_EVIDENCE"]}
    assert all(a["rank"] is None and a["status"] == "ABSTAIN" and a["next_steps"] for a in q["abstentions"])
    assert not set(held) & {it["location"] for it in q["items"]}
    assert [it["rank"] for it in q["items"]] == list(range(1, len(q["items"]) + 1))


def test_ambiguous_runs_are_caveated_and_never_counted(wb: Workbench, default_queue: dict[str, Any]) -> None:
    # Site 15's monitor sometimes stops logging mid-interruption: those runs are neither brief nor sustained.
    it = next(i for i in default_queue["queue"]["items"] if i["location"] == "syn-site-15")
    f = it["features"]
    assert f["n_ambiguous"] >= 1
    assert "C_AMBIGUOUS" in {c["code"] for c in it["caveats"]}
    win = [e for e in wb.snap(28).episodes["syn-site-15"] if e["start"] >= 0]
    amb = [e for e in win if e["kind"] == "AMBIGUOUS"]
    assert amb and all(e["open_end"] or e["open_start"] for e in amb)  # each touches a gap
    assert f["n_brief"] == sum(e["kind"] == "BRIEF" for e in win)       # not folded into brief ...
    assert f["n_sustained"] == sum(e["kind"] == "SUSTAINED" for e in win)  # ... nor into sustained


def test_order_is_event_history_and_budget_is_respected(default_queue: dict[str, Any]) -> None:
    items = default_queue["queue"]["items"]
    keys = [(-i["features"]["n_sustained"], -i["features"]["sustained_min"], -i["features"]["n_brief"], i["location"])
            for i in items]
    assert keys == sorted(keys)
    inv = [i for i in items if i["status"] == "INVESTIGATE"]
    assert len(inv) <= 3 and all(i["features"]["n_sustained"] >= 1 and i["rank"] <= 3 for i in inv)
    assert all(any(c["code"] == "C_NO_ASSET_MAP" for c in i["caveats"]) for i in items)
    assert all(i["card"]["asset_mapping"]["transformer"] is None for i in items)


def test_voltage_never_moves_an_item(wb: Workbench) -> None:
    ld = load_esmi_layout(wb.fixture.data_csv, wb.fixture.locations_csv, PERIOD_START, N_DAYS)
    p = pr.Params("2025-06-30", 28, 3)
    before = [(i["location"], i["rank"], i["status"]) for i in pr.build_queue(ld, pr.snapshot(ld, 28), p)["items"]]
    v = ld.minutes["syn-site-12"]
    high = (v >= 205) & ~np.isnan(v)
    v[high] = np.random.default_rng(3).integers(180, 200, int(high.sum()))  # every supplied minute low, not stuck
    q = pr.build_queue(ld, pr.snapshot(ld, 28), p)
    assert [(i["location"], i["rank"], i["status"]) for i in q["items"]] == before
    item = next(i for i in q["items"] if i["location"] == "syn-site-12")
    assert any(r["code"] == "X_LOW_VOLTAGE" and r["ordering"] is False for r in item["reasons"])


def test_unfilled_budget_is_said_not_padded(wb: Workbench) -> None:
    q = wb.queue(pr.Params("2025-06-30", 28, 8, category="Urban"))["queue"]
    assert q["investigate"] < 8 and "not filled" in q["budget_note"]


def test_filters_change_scope_search_and_sort_do_not_change_rank(wb: Workbench) -> None:
    full = {i["location"]: i["rank"] for i in wb.queue(pr.Params("2025-06-30", 28, 3))["queue"]["items"]}
    rural = wb.queue(pr.Params("2025-06-30", 28, 3, category="Rural"))["queue"]
    assert {i["card"]["category"] for i in rural["items"] + rural["abstentions"]} == {"Rural"}
    found = wb.queue(pr.Params("2025-06-30", 28, 3, q="site 1"))["queue"]
    assert found["hidden_by_search"] > 0
    assert all(full[i["location"]] == i["rank"] for i in found["items"])
    by_cov = wb.queue(pr.Params("2025-06-30", 28, 3, sort="coverage"))["queue"]["items"]
    shares = [i["features"]["trusted_share"] for i in by_cov]
    assert shares == sorted(shares) and {i["location"]: i["rank"] for i in by_cov} == full


def test_comparison_uses_the_same_budget_and_never_hides_a_method(default_queue: dict[str, Any]) -> None:
    c = default_queue["comparison"]
    assert c["available"] and [m["method"] for m in c["methods"]] == ["H", "Hmin", "V", "R"]
    assert {m["k"] for m in c["methods"]} == {3}
    r = c["methods"][-1]
    assert r["precision"] == pytest.approx(c["positives"] / c["outcome_known"], abs=1e-3)
    v = next(m for m in c["methods"] if m["method"] == "V")
    assert v["evidence"] == "UNVERIFIED" and "UNVALIDATED" in v["role"]
    assert "too small" in c["note"]


def test_no_comparison_when_the_next_week_is_outside_the_period(wb: Workbench) -> None:
    c = wb.queue(pr.Params("2025-07-07", 28, 3))["comparison"]
    assert c["available"] is False and c["methods"] == []


def test_research_reference_matches_the_published_summaries() -> None:
    r = research_reference()
    gates = {g["gate"]: g["verdict"] for g in r["track_s"]["gates"]}
    assert gates == {"S-1": "INCONCLUSIVE", "S-3a": "FAIL", "S-5": "FAIL"}
    p4 = r["phase4"]
    assert p4["precision_at_12"]["H"] > p4["precision_at_12"]["U"]  # event history beat the model
    assert p4["u_minus_h"]["ci95"][1] < 0
    rows = p4["comparators"]
    assert {c["code"] for c in rows} == set(p4["precision_at_12"])
    assert all(c["name"] != c["code"] for c in rows)                   # every registered comparator is named
    oracles = [c for c in rows if c["code"].startswith("O-")]
    assert oracles and all("not deployable" in c["role"] for c in oracles)
    assert rows[-len(oracles):] == oracles                              # listed after every real method


def test_product_decision_comes_from_the_registered_table() -> None:
    d = product_decision()
    table = json.loads((ROOT / "docs/phase5/results/p5_17_decision_table.json").read_text())
    rows = table["rows"] if isinstance(table, dict) and "rows" in table else table
    codes = {r["code"]: r for r in rows}
    assert d["code"] in codes and codes[d["code"]]["product"] == d["product"] == "EVENT_HISTORY_WORKBENCH"


def test_code_fingerprint_is_stable() -> None:
    assert code_fingerprint() == code_fingerprint() and len(code_fingerprint()) == 16


# ------------------------------------------------------------------------------------------- API

def test_meta_lists_real_dataset_status_and_never_claims(client: TestClient) -> None:
    m = client.get("/meta")
    assert m.status_code == 200 and m.headers["x-urjasetu-evidence"] == "SYNTHETIC"
    j = m.json()
    assert [(d["id"], d["evidence"]) for d in j["datasets"]] == [("syn-fixture", "SYNTHETIC"),
                                                                 ("esmi-v2", "REAL PUBLIC DATA")]
    assert j["datasets"][1]["status"] == "NOT_OBTAINED"
    assert set(j["evidence_classes"]) == {"REAL PUBLIC DATA", "DERIVED FROM REAL PUBLIC DATA", "SYNTHETIC",
                                          "ASSUMED", "PROPOSED", "UNVERIFIED"}
    assert any("predicts" in c for c in j["never_claimed"]) and list(NEVER_CLAIMED) == j["never_claimed"]


@pytest.mark.parametrize(("params", "status", "code"), [
    ({"dataset": "esmi-v2"}, 409, "dataset_unavailable"),
    ({"dataset": "other"}, 404, "unknown_dataset"),
    ({"lookback": 5}, 422, "invalid_request"),
    ({"as_of": "2025-06-09", "lookback": 28}, 422, "invalid_request"),
    ({"as_of": "2025-06-10"}, 422, "invalid_request"),
    ({"budget": 99}, 422, "invalid_request"),
    ({"sort": "random"}, 422, "invalid_request"),
    ({"as_of": "../../etc"}, 422, "invalid_request"),
])
def test_queue_errors_are_problem_json_without_paths(client: TestClient, params: dict[str, Any], status: int,
                                                     code: str) -> None:
    r = client.get("/queue", params=params)
    assert r.status_code == status and r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["code"] == code and "/home" not in r.text and "Traceback" not in r.text


def test_workbench_api_on_the_main_server_carries_security_and_evidence_headers() -> None:
    from urjasetu.server import app as main_app
    r = TestClient(main_app).get("/api/investigate/meta")
    assert r.status_code == 200
    h = r.headers
    assert (h["x-urjasetu-evidence"], h["cache-control"], h["x-content-type-options"]) == ("SYNTHETIC", "no-store",
                                                                                         "nosniff")
    assert h["x-frame-options"] == "DENY" and h["referrer-policy"] == "no-referrer"
    assert "default-src 'self'" in h["content-security-policy"]


def test_queue_contract(client: TestClient) -> None:
    j = client.get("/queue").json()
    assert j["evidence"] == "SYNTHETIC" and j["params"]["as_of"] == "2025-06-30"
    assert j["times"]["as_of"] == "2025-06-30T06:00+05:30" and j["times"]["latest_day_used"] == "2025-06-29"
    assert j["queue"]["window"] == {"from": "2025-06-02", "to": "2025-06-29", "days": 28}
    assert j["provenance"]["data_sha256"].startswith(FIXTURE_DATA_SHA256)
    assert all(i["status_label"] for i in j["queue"]["items"])


def test_location_and_day_endpoints(client: TestClient) -> None:
    loc = client.get("/locations/syn-site-16").json()
    assert loc["episodes"] and all(e["rule"] and e["start"].endswith("+05:30") for e in loc["episodes"])
    assert len(loc["days"]) == 28 and loc["card"]["asset_mapping"]["feeder"] is None
    day = client.get("/locations/syn-site-08/days/2025-06-20").json()
    assert len(day["values"]) == len(day["classes"]) == 1440 and "U" in day["classes"]
    assert client.get("/locations/syn-site-08/days/2025-06-30").json()["code"] == "after_cut"
    assert client.get("/locations/nowhere").status_code == 404


def test_coverage_shows_each_problem_state(client: TestClient) -> None:
    rows = {r["location"]: {d["state"] for d in r["days"]} for r in client.get("/coverage").json()["rows"]}
    assert "OFFLINE_MARKED" in rows["syn-site-06"] and "NOT_LISTED" in rows["syn-site-06"]
    assert "STUCK" in rows["syn-site-07"] and "PARTIAL" in rows["syn-site-08"]
    assert "NOT_LISTED" in rows["syn-site-14"] and rows["syn-site-12"] <= {"OBSERVED", "PARTIAL"}


def test_reviews_are_validated_kept_in_memory_and_reset(client: TestClient) -> None:
    body = {"location": "syn-site-16", "as_of": "2025-06-30", "decision": "confirm_field_check", "note": "check\x07 it"}
    r = client.post("/reviews", json=body)
    assert r.status_code == 201 and r.json()["note"] == "check it" and r.json()["evidence"] == "PROPOSED"
    assert client.post("/reviews", json={**body, "decision": "switch_off"}).status_code == 422
    assert client.post("/reviews", json={**body, "location": "nowhere"}).status_code == 404
    assert client.post("/reviews", json={**body, "as_of": "2025-06-10"}).status_code == 422
    assert client.post("/reviews", json={**body, "extra": 1}).status_code == 422
    assert client.post("/reviews", json={**body, "note": "x" * 281}).status_code == 422
    item = next(i for i in client.get("/queue").json()["queue"]["items"] if i["location"] == "syn-site-16")
    assert item["review"]["decision"] == "confirm_field_check"
    assert client.post("/reset").json()["cleared_reviews"] == 1
    assert client.get("/reviews").json()["reviews"] == []


def test_report_matches_the_visible_queue_and_hashes_deterministically(client: TestClient) -> None:
    params = {"as_of": "2025-06-23", "lookback": 14, "budget": 2, "q": "site 1", "sort": "minutes"}
    view = client.get("/queue", params=params).json()
    rep = client.get("/report", params=params)
    assert rep.headers["content-disposition"].endswith('SYNTHETIC-2025-06-23.json"')
    j = rep.json()
    assert j["queue"]["items"] == view["queue"]["items"] and j["params"] == view["params"]
    assert j["content_sha256"] == client.get("/report", params=params).json()["content_sha256"]
    assert j["content_sha256"] != client.get("/report").json()["content_sha256"]
    assert j["evidence"] == "SYNTHETIC" and j["limitations"] and j["thresholds"]
    assert "nothing was sent" in j["actions_taken"]
    csv = client.get("/report", params={**params, "format": "csv"})
    lines = csv.text.strip().split("\n")
    assert csv.headers["content-type"].startswith("text/csv")
    assert len(lines) - 1 == len(view["queue"]["items"]) + len(view["queue"]["abstentions"])
    assert all(line.startswith("SYNTHETIC,") for line in lines[1:])


def test_server_mounts_the_workbench_api(tmp_path: Path) -> None:
    from urjasetu.api import RunRequest
    from urjasetu.server import create_server
    srv = create_server(RunRequest(load="synthetic", outages="synthetic", prices="none"), warm_start=False,
                        web_dist=tmp_path / "w", console_dist=tmp_path / "c")
    r = TestClient(srv).get("/api/investigate/meta")
    assert r.status_code == 200 and r.json()["product"].startswith("UrjaSetu Reliability Investigation")
    assert "Content-Security-Policy" in r.headers


def test_offline_demo_writes_a_manifested_run_with_a_stable_content_hash(tmp_path: Path,
                                                                          capsys: pytest.CaptureFixture[str]) -> None:
    from urjasetu.investigate.cli import main

    hashes = []
    for _ in range(2):
        assert main(["demo", "--root", str(tmp_path)]) == 0
        out = json.loads(capsys.readouterr().out)
        run = Path(out["out"])
        assert {"report.json", "queue.csv", "MANIFEST.json"} <= {p.name for p in run.iterdir()}
        rep = json.loads((run / "report.json").read_text())
        assert rep["evidence"] == "SYNTHETIC" and rep["content_sha256"] == out["content_sha256"]
        assert out["queue"][0].startswith(" 1 syn-site-16 INVESTIGATE")
        hashes.append(out["content_sha256"])
    assert hashes[0] == hashes[1]                       # same inputs, same content
    assert len(list((tmp_path / "investigate").iterdir())) == 2   # never overwrites a run
    assert main(["demo", "--root", str(tmp_path), "--as-of", "2025-06-03"]) == 2  # not a Monday in the period
